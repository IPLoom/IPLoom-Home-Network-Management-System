import asyncio
import logging
import time
from datetime import datetime, timedelta

from app.core.date_utils import get_system_now
from app.core.db import get_connection
from app.core.task_logger import log_task_event
from app.services.maintenance.compaction import InsufficientDiskSpaceError, compact_databases
from app.services.maintenance.locks import maintenance_lock
from app.services.maintenance.retention import run_retention_prune

logger = logging.getLogger(__name__)


def seconds_until_next_midnight(now_local: datetime | None = None) -> float:
    """Return seconds from `now_local` (default: configured system timezone) until next 00:00:00."""
    current = now_local or get_system_now()
    next_midnight = (current + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(1.0, (next_midnight - current).total_seconds())


def _has_running_scans() -> bool:
    conn = get_connection()
    try:
        row = conn.execute("SELECT COUNT(*) FROM scans WHERE status IN ('running', 'queued')").fetchone()
        return bool(row and row[0] > 0)
    finally:
        conn.close()


def _format_bytes(num_bytes: int) -> str:
    if num_bytes >= 1048576:
        return f"{num_bytes / 1048576:.2f} MB"
    return f"{num_bytes / 1024:.1f} KB"


def run_nightly_maintenance() -> dict:
    """
    Run nightly maintenance strictly in sequence:
      1. Hourly rollup + retention prune + WAL checkpoint
      2. Database compaction (only for DBs with deleted rows; skipped if a scan is running)
    Logs every step to both system logs and task events.
    """
    with maintenance_lock:
        return _run_nightly_maintenance_locked()


def _run_nightly_maintenance_locked() -> dict:
    logger.info("Starting nightly maintenance sequence (rollup/prune -> compact)...")

    # Step 1: Rollup + prune + post-prune checkpoint
    t0 = time.monotonic()
    deleted = run_retention_prune()
    prune_ms = int((time.monotonic() - t0) * 1000)
    dns_keys = ("dns_logs", "dns_device_hourly", "dns_domains")
    dns_deleted = sum(deleted.get(k, 0) for k in dns_keys)
    main_deleted = sum(v for k, v in deleted.items() if k not in dns_keys)
    total_deleted = main_deleted + dns_deleted
    prune_msg = (
        f"Nightly retention prune removed {total_deleted} expired records."
        if total_deleted > 0
        else "Nightly retention prune completed: no expired records."
    )
    logger.info(f"{prune_msg} ({prune_ms} ms)")
    log_task_event(
        task_type="maintenance",
        event_type="retention_prune",
        message=prune_msg,
        target="database",
        details=deleted,
        duration_ms=prune_ms,
        level="INFO",
    )

    # Step 2: Compact only the DB(s) that had rows pruned (skip on quiet nights or active scan)
    if total_deleted == 0:
        skip_msg = "Nightly DB compaction skipped: no expired records pruned."
        logger.info(skip_msg)
        log_task_event(
            task_type="maintenance",
            event_type="db_compact_skipped",
            message=skip_msg,
            target="database",
            level="INFO",
        )
        return {"prune": deleted, "compact": None, "compact_skipped": True, "skip_reason": "no_rows_pruned"}

    if _has_running_scans():
        skip_msg = "Nightly DB compaction skipped: active scan in progress."
        logger.warning(skip_msg)
        log_task_event(
            task_type="maintenance",
            event_type="db_compact_skipped",
            message=skip_msg,
            target="database",
            level="WARNING",
        )
        return {"prune": deleted, "compact": None, "compact_skipped": True, "skip_reason": "scan_running"}

    t1 = time.monotonic()
    try:
        compact_stats = compact_databases(include_main=main_deleted > 0, include_dns=dns_deleted > 0)
    except InsufficientDiskSpaceError as e:
        skip_msg = f"Nightly DB compaction skipped: {e}"
        logger.warning(skip_msg)
        log_task_event(
            task_type="maintenance",
            event_type="db_compact_skipped",
            message=skip_msg,
            target="database",
            level="WARNING",
        )
        return {"prune": deleted, "compact": None, "compact_skipped": True, "skip_reason": "low_disk_space"}
    compact_ms = int((time.monotonic() - t1) * 1000)
    main_reclaimed = (compact_stats.get("main") or {}).get("reclaimed_bytes", 0)
    dns_reclaimed = (compact_stats.get("dns") or {}).get("reclaimed_bytes", 0)
    total_reclaimed = main_reclaimed + dns_reclaimed
    compact_msg = f"Nightly DB compaction completed: reclaimed {_format_bytes(total_reclaimed)}."
    logger.info(f"{compact_msg} ({compact_ms} ms)")
    log_task_event(
        task_type="maintenance",
        event_type="db_compact",
        message=compact_msg,
        target="database",
        details=compact_stats,
        duration_ms=compact_ms,
        level="INFO",
    )

    return {"prune": deleted, "compact": compact_stats, "compact_skipped": False, "skip_reason": None}


_reschedule_event: asyncio.Event | None = None


def reschedule_nightly_maintenance() -> None:
    """Wake the nightly maintenance sleep loop so a new timezone takes effect immediately."""
    if _reschedule_event is not None:
        _reschedule_event.set()


async def nightly_maintenance_loop():
    """Background task that runs `run_nightly_maintenance()` every night at local 00:00."""
    global _reschedule_event
    _reschedule_event = asyncio.Event()
    while True:
        _reschedule_event.clear()
        delay = seconds_until_next_midnight()
        logger.info(f"Next nightly maintenance scheduled in {delay / 3600:.2f}h (local midnight).")
        try:
            try:
                await asyncio.wait_for(_reschedule_event.wait(), timeout=delay)
                logger.info("Nightly maintenance rescheduled due to timezone change.")
                continue
            except asyncio.TimeoutError:
                pass
            await asyncio.to_thread(run_nightly_maintenance)
            try:
                from app.services.maintenance.offsite_backup import run_offsite_backup
                res = await asyncio.to_thread(run_offsite_backup, False)
                if res.get("status") == "success":
                    log_task_event(
                        task_type="maintenance",
                        event_type="offsite_backup",
                        message=f"Nightly off-site backup uploaded ({res.get('provider')}: {res.get('filename')})",
                        target="database",
                        level="INFO",
                    )
            except Exception as ob_err:
                logger.warning(f"Nightly off-site backup failed: {ob_err}")
                log_task_event(
                    task_type="maintenance",
                    event_type="offsite_backup_failed",
                    message=f"Nightly off-site backup failed: {ob_err}",
                    target="database",
                    level="WARNING",
                )
            try:
                from app.services.dns_threat_feed import refresh_threat_feed
                await asyncio.to_thread(refresh_threat_feed)
            except Exception as tf_err:
                logger.warning(f"Nightly DNS threat-feed refresh failed: {tf_err}")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            err_msg = f"Nightly maintenance failed: {e}"
            logger.error(err_msg)
            log_task_event(
                task_type="maintenance",
                event_type="error",
                message=err_msg,
                target="database",
                level="ERROR",
            )
