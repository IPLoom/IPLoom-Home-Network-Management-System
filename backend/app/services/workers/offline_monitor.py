"""Lightweight in-memory offline grace queue monitor worker (ARP + ping parity with scans.py)."""

import asyncio
import logging
from datetime import timedelta

from app.core.date_utils import now as utc_now
from app.core.db import commit, get_connection, get_db_lock
from app.core.task_logger import log_task_event

logger = logging.getLogger(__name__)


async def _probe_ip_alive(ip: str) -> bool:
    """Probe a single IP using the same ARPScanner + PingScanner used in subnet discovery."""
    if not ip:
        return False
    from app.services.scanners import ARPScanner, PingScanner

    try:
        arp_res = await ARPScanner().scan(ip)
        if arp_res:
            return True
    except Exception:
        pass
    try:
        ping_res = await PingScanner().scan(ip)
        if ping_res:
            return True
    except Exception:
        pass
    return False


async def process_pending_offline_once() -> dict:
    """Run one check pass over the in-memory offline grace queue. Returns summary counts."""
    from app.services.devices import (
        clear_pending_offline,
        get_offline_grace_minutes,
        get_pending_offline,
        publish_device_offline,
        recalculate_device_status,
    )

    pending = get_pending_offline()
    if not pending:
        return {"checked": 0, "recovered": 0, "confirmed_offline": 0, "dropped": 0}

    now = utc_now().replace(tzinfo=None)
    grace_minutes = await asyncio.to_thread(get_offline_grace_minutes)
    recovered = 0
    confirmed_offline = 0
    dropped = 0
    offline_to_publish = []

    for device_id, first_ts in pending.items():
        # Fetch current IP/status from DB (never rely on cached IP; drop deleted/merged IDs)
        def _load_device():
            conn = get_connection()
            try:
                dev = conn.execute(
                    "SELECT ip, mac, display_name, vendor, icon, status FROM devices WHERE id = ?",
                    [device_id],
                ).fetchone()
                if not dev:
                    return None, None
                src = conn.execute(
                    "SELECT status FROM device_discovery_sources WHERE device_id = ? AND source = 'ping_scan'",
                    [device_id],
                ).fetchone()
                return dev, (src[0] if src else None)
            finally:
                conn.close()

        dev, ping_status = await asyncio.to_thread(_load_device)
        if not dev or dev[5] != 'online' or ping_status == 'online':
            clear_pending_offline(device_id)
            dropped += 1
            continue

        ip, mac, name, vendor, icon, _status = dev
        alive = await _probe_ip_alive(ip)

        if alive:
            def _mark_recovered():
                with get_db_lock():
                    conn = get_connection()
                    try:
                        conn.execute(
                            """
                            INSERT OR REPLACE INTO device_discovery_sources (device_id, source, last_seen, status, attributes)
                            VALUES (?, 'ping_scan', ?, 'online', '{}')
                            """,
                            [device_id, utc_now()],
                        )
                        recalculate_device_status(conn, device_id, grace_minutes=grace_minutes)
                        commit(conn)
                    finally:
                        conn.close()

            await asyncio.to_thread(_mark_recovered)
            recovered += 1
            continue

        # Still unreachable — confirm offline only after grace period expires
        if (now - first_ts) >= timedelta(minutes=grace_minutes):
            def _confirm_offline():
                with get_db_lock():
                    conn = get_connection()
                    try:
                        outcome = recalculate_device_status(conn, device_id, grace_minutes=grace_minutes)
                        commit(conn)
                        return outcome
                    finally:
                        conn.close()

            outcome = await asyncio.to_thread(_confirm_offline)
            if outcome == 'offline':
                confirmed_offline += 1
                offline_to_publish.append((device_id, ip, mac, name, vendor, icon))

    for d_id, d_ip, d_mac, d_name, d_vendor, d_icon in offline_to_publish:
        try:
            await asyncio.to_thread(
                publish_device_offline,
                {
                    "id": d_id,
                    "ip": d_ip,
                    "mac": d_mac,
                    "hostname": d_name,
                    "vendor": d_vendor,
                    "icon": d_icon,
                    "status": "offline",
                    "timestamp": utc_now().isoformat(),
                },
            )
        except Exception as e:
            logger.warning(f"Failed publishing MQTT offline for {d_id}: {e}")
        log_task_event(
            "discovery",
            "status_changed",
            f"Device went offline: {d_name or d_ip}",
            target=d_id,
            details={"ip": d_ip, "mac": d_mac, "status": "offline"},
        )

    return {
        "checked": len(pending),
        "recovered": recovered,
        "confirmed_offline": confirmed_offline,
        "dropped": dropped,
    }


async def offline_monitor_loop(interval_seconds: int = 30):
    """Background loop checking queued offline-pending devices every `interval_seconds` (idle when empty)."""
    await asyncio.sleep(5)
    while True:
        try:
            await process_pending_offline_once()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning(f"Offline grace monitor cycle failed: {e}")
        await asyncio.sleep(interval_seconds)
