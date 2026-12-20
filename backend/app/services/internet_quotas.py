import asyncio
import logging
from datetime import datetime, timedelta
from app.core.db import get_connection, commit
from app.services.policy import update_policy_flag, update_policy_flags
from app.core.date_utils import now as utc_now
import json

logger = logging.getLogger(__name__)

async def check_and_apply_quotas():
    """
    Periodic task to:
    1. Reset quotas that have expired.
    2. Check if remaining active quotas are exceeded.
    """
    def _evaluate_quotas():
        conn = get_connection()
        actions = []  # list of (action_type, q_id, dev_id)
        try:
            now = utc_now()
            rows = conn.execute("""
                SELECT id, device_id, last_reset_at, period_hours, is_exceeded, current_usage, limit_bytes
                FROM device_quotas
                WHERE enabled = TRUE
            """).fetchall()

            for q_id, dev_id, last_reset, period, exceeded, usage, limit in rows:
                try:
                    period = period if (period is not None and period > 0) else 24
                    if last_reset is None:
                        last_reset = now
                    elif isinstance(last_reset, str):
                        last_reset = datetime.fromisoformat(last_reset.replace('Z', '+00:00'))

                    if last_reset.tzinfo is None:
                        from datetime import timezone
                        last_reset = last_reset.replace(tzinfo=timezone.utc)

                    reset_time = last_reset + timedelta(hours=period)
                    if now >= reset_time:
                        logger.info(f"[Quota] Resetting quota for device {dev_id}")
                        conn.execute("""
                            UPDATE device_quotas
                            SET current_usage = 0, last_reset_at = ?, is_exceeded = FALSE
                            WHERE id = ?
                        """, [now, q_id])
                        commit(conn)
                        actions.append(("reset", q_id, dev_id))
                        continue

                    cur_usage = usage or 0
                    lim = limit or 0
                    if not exceeded and lim > 0 and cur_usage >= lim:
                        logger.info(f"[Quota] Quota EXCEEDED for device {dev_id} ({cur_usage} >= {lim})")
                        actions.append(("exceed", q_id, dev_id))
                    elif exceeded and (lim <= 0 or cur_usage < lim):
                        logger.info(f"[Quota] Quota no longer exceeded for device {dev_id} ({cur_usage} < {lim}); unblocking")
                        actions.append(("unexceed", q_id, dev_id))
                except Exception as row_err:
                    logger.error(f"[Quota] Error processing quota {q_id} for device {dev_id}: {row_err}")

            # Shared Group Quotas: sum traffic across all devices in each group
            g_rows = conn.execute("""
                SELECT id, group_id, last_reset_at, period_hours, is_exceeded, limit_bytes
                FROM group_quotas
                WHERE enabled = TRUE
            """).fetchall()
            for gq_id, grp_id, last_reset, period, exceeded, limit in g_rows:
                try:
                    period = period if (period is not None and period > 0) else 24
                    if last_reset is None:
                        last_reset = now
                    elif isinstance(last_reset, str):
                        last_reset = datetime.fromisoformat(last_reset.replace("Z", "+00:00"))
                    if last_reset.tzinfo is None:
                        from datetime import timezone
                        last_reset = last_reset.replace(tzinfo=timezone.utc)

                    member_ids = [r[0] for r in conn.execute("SELECT id FROM devices WHERE group_id = ?", [grp_id]).fetchall()]
                    if not member_ids:
                        continue

                    if now >= last_reset + timedelta(hours=period):
                        conn.execute(
                            "UPDATE group_quotas SET current_usage = 0, last_reset_at = ?, is_exceeded = FALSE WHERE id = ?",
                            [now, gq_id],
                        )
                        commit(conn)
                        for mid in member_ids:
                            actions.append(("group_reset", gq_id, mid))
                        continue

                    placeholders = ",".join(["?"] * len(member_ids))
                    u_row = conn.execute(
                        f"""SELECT COALESCE(SUM(COALESCE(rx_bytes, 0) + COALESCE(tx_bytes, 0)), 0)
                            FROM device_traffic_history
                            WHERE device_id IN ({placeholders}) AND timestamp >= ?""",
                        [*member_ids, last_reset],
                    ).fetchone()
                    total_usage = int(u_row[0] or 0)
                    conn.execute("UPDATE group_quotas SET current_usage = ? WHERE id = ?", [total_usage, gq_id])
                    commit(conn)

                    lim = limit or 0
                    if not exceeded and lim > 0 and total_usage >= lim:
                        actions.append(("group_exceed", gq_id, member_ids))
                    elif exceeded and (lim <= 0 or total_usage < lim):
                        actions.append(("group_unexceed", gq_id, member_ids))
                except Exception as g_err:
                    logger.error(f"[Quota] Error processing group quota {gq_id}: {g_err}")

            return actions
        finally:
            conn.close()

    def _set_exceeded(q_id: str, value: bool, is_group: bool = False):
        conn = get_connection()
        try:
            tbl = "group_quotas" if is_group else "device_quotas"
            conn.execute(f"UPDATE {tbl} SET is_exceeded = ? WHERE id = ?", [value, q_id])
            commit(conn)
        finally:
            conn.close()

    try:
        actions = await asyncio.to_thread(_evaluate_quotas)
        for action_type, q_id, dev_id in actions:
            try:
                if action_type in ("reset", "group_reset"):
                    await update_policy_flags(dev_id, {
                        "is_quota_exceeded": False,
                        "is_manual_unblock": False,
                    })
                elif action_type == "exceed":
                    applied = await update_policy_flag(dev_id, "is_quota_exceeded", True)
                    if applied:
                        await asyncio.to_thread(_set_exceeded, q_id, True)
                        from app.services.alerting import dispatch_alert_fire_and_forget
                        dispatch_alert_fire_and_forget(
                            event_type="quota_exceeded",
                            title="Device Data Quota Exceeded",
                            message=f"Device {dev_id} reached its data quota and was blocked.",
                            target=dev_id,
                            severity="WARNING",
                        )
                elif action_type == "unexceed":
                    applied = await update_policy_flag(dev_id, "is_quota_exceeded", False)
                    if applied:
                        await asyncio.to_thread(_set_exceeded, q_id, False)
                elif action_type == "group_exceed":
                    all_ok = True
                    for mid in dev_id:
                        if not await update_policy_flag(mid, "is_quota_exceeded", True):
                            all_ok = False
                    if all_ok:
                        await asyncio.to_thread(_set_exceeded, q_id, True, True)
                        from app.services.alerting import dispatch_alert_fire_and_forget
                        dispatch_alert_fire_and_forget(
                            event_type="quota_exceeded",
                            title="Group Shared Data Quota Exceeded",
                            message=f"Shared group quota ({q_id}) reached its limit; {len(dev_id)} device(s) blocked.",
                            target=q_id,
                            severity="WARNING",
                        )
                elif action_type == "group_unexceed":
                    all_ok = True
                    for mid in dev_id:
                        if not await update_policy_flag(mid, "is_quota_exceeded", False):
                            all_ok = False
                    if all_ok:
                        await asyncio.to_thread(_set_exceeded, q_id, False, True)
            except Exception as act_err:
                logger.error(f"[Quota] Error applying quota action {action_type} for {dev_id}: {act_err}")
    except Exception as e:
        logger.error(f"[Quota] Error in check_and_apply_quotas: {e}", exc_info=True)

def get_quota_status(device_id: str):
    """Returns detailed quota status for a device."""
    conn = get_connection()
    try:
        # Get device first to see if it exists
        dev = conn.execute("SELECT is_manual_block, is_scheduled_block, is_manual_unblock FROM devices WHERE id = ?", [device_id]).fetchone()
        if not dev:
            return None
        
        manual, scheduled, manual_unblock = dev
        
        row = conn.execute("""
            SELECT limit_bytes, current_usage, is_exceeded, last_reset_at, period_hours
            FROM device_quotas
            WHERE device_id = ?
        """, [device_id]).fetchone()
        
        if not row:
            # Return default status when no quota is set
            return {
                "device_id": device_id,
                "limit_bytes": 0,
                "current_usage": 0,
                "percent_used": 0,
                "is_exceeded": False,
                "last_reset_at": utc_now(),
                "next_reset_at": utc_now() + timedelta(hours=24),
                "is_manual_block": bool(manual),
                "is_scheduled_block": bool(scheduled),
                "is_manual_unblock": bool(manual_unblock),
                "has_quota": False
            }
            
        limit, usage, exceeded, last_reset, period = row
        limit = limit or 0
        usage = usage or 0
        period = period if (period is not None and period > 0) else 24

        if last_reset is None:
            last_reset = utc_now()
        elif isinstance(last_reset, str):
            last_reset = datetime.fromisoformat(last_reset.replace('Z', '+00:00'))

        return {
            "device_id": device_id,
            "limit_bytes": limit,
            "current_usage": usage,
            "percent_used": round((usage / limit * 100) if limit > 0 else 0, 2),
            "is_exceeded": bool(exceeded),
            "last_reset_at": last_reset,
            "next_reset_at": last_reset + timedelta(hours=period),
            "is_manual_block": bool(manual),
            "is_scheduled_block": bool(scheduled),
            "is_manual_unblock": bool(manual_unblock),
            "has_quota": True
        }
    finally:
        conn.close()
