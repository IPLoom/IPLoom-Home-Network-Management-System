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
    conn = get_connection()
    try:
        now = utc_now()
        
        # 1. Reset expired quotas
        # Using epoch comparison or standard timestamp math
        expired_quotas = conn.execute("""
            SELECT id, device_id, last_reset_at, period_hours, is_exceeded, current_usage
            FROM device_quotas
            WHERE enabled = TRUE
        """).fetchall()
        
        for q_id, dev_id, last_reset, period, exceeded, usage in expired_quotas:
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

                    # Re-evaluate policy and clear any manual override
                    await update_policy_flags(dev_id, {
                        "is_quota_exceeded": False,
                        "is_manual_unblock": False
                    })
                    continue

                # Refresh data in case OpenWrt sync just updated usage or user updated limit
                row = conn.execute("SELECT current_usage, limit_bytes FROM device_quotas WHERE id = ?", [q_id]).fetchone()
                if not row:
                    continue
                cur_usage = row[0] or 0
                limit = row[1] or 0

                if not exceeded and limit > 0 and cur_usage >= limit:
                    logger.info(f"[Quota] Quota EXCEEDED for device {dev_id} ({cur_usage} >= {limit})")
                    applied = await update_policy_flag(dev_id, "is_quota_exceeded", True)
                    if applied:
                        conn.execute("UPDATE device_quotas SET is_exceeded = TRUE WHERE id = ?", [q_id])
                        commit(conn)
                elif exceeded and (limit <= 0 or cur_usage < limit):
                    logger.info(f"[Quota] Quota no longer exceeded for device {dev_id} ({cur_usage} < {limit}); unblocking")
                    applied = await update_policy_flag(dev_id, "is_quota_exceeded", False)
                    if applied:
                        conn.execute("UPDATE device_quotas SET is_exceeded = FALSE WHERE id = ?", [q_id])
                        commit(conn)
            except Exception as row_err:
                logger.error(f"[Quota] Error processing quota {q_id} for device {dev_id}: {row_err}")
                        
    except Exception as e:
        logger.error(f"[Quota] Error in check_and_apply_quotas: {e}", exc_info=True)
    finally:
        conn.close()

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
