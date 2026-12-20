import uuid
import logging
from typing import List, Optional
from app.core.db import get_connection, commit
from app.models.internet_schedules import DeviceBlockScheduleCreate, DeviceBlockScheduleUpdate, DeviceBlockScheduleRead
from datetime import datetime

logger = logging.getLogger(__name__)

async def _update_device_has_schedule(device_id: str):
    conn = get_connection()
    try:
        # Check if there are any ENABLED schedules for this device
        count = conn.execute("SELECT count(*) FROM device_block_schedules WHERE device_id = ? AND enabled = TRUE", [device_id]).fetchone()[0]
        conn.execute("UPDATE devices SET has_schedule = ? WHERE id = ?", [count > 0, device_id])
        from app.core.db import commit
        commit()
    finally:
        conn.close()

async def create_schedule(schedule: DeviceBlockScheduleCreate) -> DeviceBlockScheduleRead:
    conn = get_connection()
    try:
        schedule_id = str(uuid.uuid4())
        conn.execute(
            """
            INSERT INTO device_block_schedules (id, device_id, name, start_time, end_time, days, enabled)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [schedule_id, schedule.device_id, schedule.name, schedule.start_time, schedule.end_time, schedule.days, schedule.enabled]
        )
        commit()
        await _update_device_has_schedule(schedule.device_id)
        return await get_schedule(schedule_id)
    finally:
        conn.close()

async def get_schedule(schedule_id: str) -> Optional[DeviceBlockScheduleRead]:
    conn = get_connection()
    try:
        row = conn.execute("SELECT id, device_id, name, start_time, end_time, days, enabled, created_at FROM device_block_schedules WHERE id = ?", [schedule_id]).fetchone()
        if not row:
            return None
        return DeviceBlockScheduleRead(
            id=row[0], device_id=row[1], name=row[2], start_time=row[3], end_time=row[4], days=row[5], enabled=row[6], created_at=row[7]
        )
    finally:
        conn.close()

async def get_device_schedules(device_id: str) -> List[DeviceBlockScheduleRead]:
    conn = get_connection()
    try:
        rows = conn.execute("SELECT id, device_id, name, start_time, end_time, days, enabled, created_at FROM device_block_schedules WHERE device_id = ?", [device_id]).fetchall()
        return [
            DeviceBlockScheduleRead(
                id=r[0], device_id=r[1], name=r[2], start_time=r[3], end_time=r[4], days=r[5], enabled=r[6], created_at=r[7]
            ) for r in rows
        ]
    finally:
        conn.close()

async def update_schedule(schedule_id: str, update: DeviceBlockScheduleUpdate) -> Optional[DeviceBlockScheduleRead]:
    conn = get_connection()
    try:
        fields = update.model_dump(exclude_unset=True)
        if not fields:
            return await get_schedule(schedule_id)
        
        query = "UPDATE device_block_schedules SET "
        params = []
        for k, v in fields.items():
            query += f"{k} = ?, "
            params.append(v)
        query = query.rstrip(", ") + " WHERE id = ?"
        params.append(schedule_id)
        
        conn.execute(query, params)
        commit()
        
        # We need the device_id to update the flag
        row = conn.execute("SELECT device_id FROM device_block_schedules WHERE id = ?", [schedule_id]).fetchone()
        if row:
            await _update_device_has_schedule(row[0])
            
        return await get_schedule(schedule_id)
    finally:
        conn.close()

async def delete_schedule(schedule_id: str) -> bool:
    conn = get_connection()
    try:
        row = conn.execute("SELECT device_id FROM device_block_schedules WHERE id = ?", [schedule_id]).fetchone()
        if not row:
            return False
        device_id = row[0]
        conn.execute("DELETE FROM device_block_schedules WHERE id = ?", [schedule_id])
        commit()
        await _update_device_has_schedule(device_id)
        return True
    finally:
        conn.close()

# --- Scheduler Logic ---
import asyncio
import json
from app.services.integrations.openwrt import OpenWRTClient
from app.core.task_logger import log_task_event

# Keep track of previous window state in memory
# { device_id: bool }
_last_window_state = {}

def _to_minutes(hhmm: str) -> int:
    parts = hhmm.strip().split(":")
    return int(parts[0]) * 60 + int(parts[1])


def is_time_in_range(start: str, end: str, current: str) -> bool:
    """Check if current HH:MM is within start and end HH:MM. Equal start==end means full 24h."""
    s, e, c = _to_minutes(start), _to_minutes(end), _to_minutes(current)
    if s == e:
        return True
    if s < e:
        return s <= c < e
    # Overnight window (e.g. 22:00 to 06:00)
    return c >= s or c < e


def is_schedule_active(start: str, end: str, days: str, now: datetime) -> bool:
    """Check whether a schedule window is active at `now`, handling 24h and overnight day rollover."""
    active_days = {d.strip() for d in days.split(",") if d.strip()}
    s, e = _to_minutes(start), _to_minutes(end)
    c = now.hour * 60 + now.minute
    current_day = str(now.weekday())
    if s == e:
        return current_day in active_days
    if s < e:
        return current_day in active_days and s <= c < e
    # Overnight window (e.g. 22:00 -> 06:00):
    # Evening portion belongs to `current_day`; post-midnight portion belongs to previous day.
    prev_day = str((now.weekday() - 1) % 7)
    return (current_day in active_days and c >= s) or (
        prev_day in active_days and c < e
    )

def _get_schedule_now(conn) -> datetime:
    """Resolve current local time for schedule evaluation using configured timezone if available."""
    import os
    from datetime import timezone as _tz
    try:
        from zoneinfo import ZoneInfo
    except ImportError:
        ZoneInfo = None

    tz_name = None
    if ZoneInfo is not None:
        try:
            row = conn.execute("SELECT value FROM config WHERE key = 'timezone'").fetchone()
            if row and row[0] and str(row[0]).strip():
                tz_name = str(row[0]).strip()
        except Exception:
            pass
        if not tz_name:
            tz_name = (os.environ.get("TZ") or "").strip() or None
        if tz_name:
            try:
                return datetime.now(_tz.utc).astimezone(ZoneInfo(tz_name))
            except Exception:
                logger.warning(f"[Scheduler] Invalid timezone '{tz_name}'; falling back to system local time")
    return datetime.now()


async def check_and_apply_schedules():
    from app.core.db import get_connection

    def _collect_window_states():
        conn = get_connection()
        try:
            ow_row = conn.execute("SELECT config FROM integrations WHERE name = 'openwrt'").fetchone()
            if not ow_row:
                return None

            try:
                ow_config = json.loads(ow_row[0])
            except Exception:
                return None

            if not ow_config.get("enabled", True) or not ow_config.get("url") or not ow_config.get("username"):
                return None

            now = _get_schedule_now(conn)

            devices_to_check = conn.execute("""
                SELECT DISTINCT d.id, d.is_scheduled_block, d.display_name, d.mac
                FROM devices d
                LEFT JOIN device_block_schedules s ON d.id = s.device_id AND s.enabled = TRUE
                WHERE d.is_scheduled_block = TRUE OR s.id IS NOT NULL
            """).fetchall()

            devices_in_window = {}
            for device_id, db_is_scheduled, name, mac in devices_to_check:
                schedules = conn.execute("""
                    SELECT start_time, end_time, days 
                    FROM device_block_schedules 
                    WHERE device_id = ? AND enabled = TRUE
                """, [device_id]).fetchall()

                in_window = any(is_schedule_active(start, end, days, now) for start, end, days in schedules)
                devices_in_window[device_id] = (in_window, db_is_scheduled, name, mac)
            return devices_in_window
        finally:
            conn.close()

    try:
        devices_in_window = await asyncio.to_thread(_collect_window_states)
        if not devices_in_window:
            return

        from app.services.policy import update_policy_flags
        for device_id, (in_window, db_is_scheduled, name, mac) in devices_in_window.items():
            prev_in_window = _last_window_state.get(device_id)

            if prev_in_window is None:
                prev_in_window = bool(db_is_scheduled)
                _last_window_state[device_id] = prev_in_window

            if in_window != prev_in_window:
                action = "entering" if in_window else "leaving"
                logger.info(f"[Scheduler] Device {name or mac} is {action} a scheduled block window")

                try:
                    applied = await update_policy_flags(device_id, {
                        "is_scheduled_block": in_window,
                        "is_manual_unblock": False
                    })
                    if applied:
                        log_task_event(
                            task_type="internet_schedule",
                            event_type="completed",
                            message=f"Schedule window {'started' if in_window else 'ended'} for {name or mac}",
                            level="INFO",
                            target=device_id
                        )
                        _last_window_state[device_id] = in_window
                    else:
                        logger.warning(f"[Scheduler] Policy apply deferred for {name or mac}; will retry next tick")

                except Exception as e:
                    logger.error(f"[Scheduler] Failed to apply schedule policy for {device_id}: {e}")
                    log_task_event(
                        task_type="internet_schedule",
                        event_type="failed",
                        message=f"Failed to update schedule policy for {name or mac}: {str(e)}",
                        level="ERROR",
                        target=device_id
                    )

    except Exception as e:
        logger.error(f"Error in check_and_apply_schedules: {e}")
