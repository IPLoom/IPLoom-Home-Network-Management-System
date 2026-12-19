import logging
import os
import shutil
from pathlib import Path

import duckdb

from app.core.config import get_settings
from app.core.db import close_shared_connection, get_connection, get_db_lock
from app.core.dns_db import close_dns_connection, get_dns_connection, get_dns_db_lock
from app.services.maintenance.locks import maintenance_lock

logger = logging.getLogger(__name__)


class InsufficientDiskSpaceError(RuntimeError):
    """Raised when free disk space is too low to safely compact a DuckDB file."""


def _file_with_wal_bytes(db_path: Path) -> int:
    if not db_path.exists():
        return 0
    wal_path = Path(f"{db_path}.wal")
    return db_path.stat().st_size + (wal_path.stat().st_size if wal_path.exists() else 0)


def get_storage_stats() -> dict[str, int]:
    """Return current main DB, DNS DB, and free disk sizes in bytes."""
    main_path = Path(get_settings().db_path)
    dns_path = main_path.parent / "dns_logs.duckdb"
    parent = main_path.parent if main_path.parent.exists() else Path(".")
    free_bytes = shutil.disk_usage(parent).free
    return {
        "main_bytes": _file_with_wal_bytes(main_path),
        "dns_bytes": _file_with_wal_bytes(dns_path),
        "free_bytes": free_bytes,
    }


def _sql_quote_path(path: Path) -> str:
    return str(path).replace("'", "''")


def _unlink_if_exists(path: Path) -> None:
    try:
        if path.exists():
            path.unlink()
    except OSError:
        pass


def _drain_notification_worker() -> None:
    """Wait for any queued notification DB inserts before closing the shared connection."""
    try:
        from app.core.task_logger import _worker
        if _worker and _worker.is_alive():
            _worker.queue.join()
    except Exception:
        pass


def _compact_single_db(db_path: Path, lock, get_conn_fn, close_conn_fn, drain_notifications: bool = False) -> dict[str, int]:
    """
    Reclaim unused disk pages from a DuckDB file using COPY FROM DATABASE into a
    sibling temp file followed by an atomic os.replace swap.
    """
    settings = get_settings()
    threads = max(1, int(settings.duckdb_threads))
    wal_path = Path(f"{db_path}.wal")
    tmp_path = db_path.with_name(f".{db_path.name}.compact.tmp")
    tmp_wal_path = Path(f"{tmp_path}.wal")

    if drain_notifications:
        _drain_notification_worker()

    with lock:
        conn = get_conn_fn()
        try:
            conn.execute("CHECKPOINT")
        finally:
            conn.close()
        close_conn_fn()

        before_bytes = _file_with_wal_bytes(db_path)
        required_bytes = int(before_bytes * 1.1)
        free_bytes = shutil.disk_usage(db_path.parent).free
        if free_bytes < required_bytes:
            raise InsufficientDiskSpaceError(
                f"Insufficient free disk space to compact {db_path.name}: "
                f"need ~{required_bytes} bytes, only {free_bytes} bytes free."
            )

        _unlink_if_exists(tmp_path)
        _unlink_if_exists(tmp_wal_path)

        mem = duckdb.connect(":memory:")
        try:
            mem.execute(f"SET threads TO {threads}")
            mem.execute(f"ATTACH '{_sql_quote_path(db_path)}' AS src_db (READ_ONLY)")
            mem.execute(f"ATTACH '{_sql_quote_path(tmp_path)}' AS dst_db")
            mem.execute("COPY FROM DATABASE src_db TO dst_db")
            mem.execute("CHECKPOINT dst_db")
            mem.execute("DETACH dst_db")
            mem.execute("DETACH src_db")
        except Exception:
            mem.close()
            _unlink_if_exists(tmp_path)
            _unlink_if_exists(tmp_wal_path)
            raise
        else:
            mem.close()

        _unlink_if_exists(tmp_wal_path)
        os.replace(tmp_path, db_path)
        _unlink_if_exists(wal_path)

        after_bytes = db_path.stat().st_size
        return {
            "before_bytes": before_bytes,
            "after_bytes": after_bytes,
            "reclaimed_bytes": max(0, before_bytes - after_bytes),
        }


def compact_databases(include_main: bool = True, include_dns: bool = True) -> dict[str, dict[str, int] | None]:
    """Compact main DuckDB and/or dns_logs.duckdb to reclaim disk space."""
    with maintenance_lock:
        main_path = Path(get_settings().db_path)
        if include_main and not main_path.exists():
            raise FileNotFoundError(f"Database file not found at {main_path}")

        result: dict[str, dict[str, int] | None] = {"main": None, "dns": None}

        if include_main:
            result["main"] = _compact_single_db(
                main_path, get_db_lock(), get_connection, close_shared_connection, drain_notifications=True
            )

        dns_path = main_path.parent / "dns_logs.duckdb"
        if include_dns and dns_path.exists():
            result["dns"] = _compact_single_db(
                dns_path, get_dns_db_lock(), get_dns_connection, close_dns_connection
            )

        logger.info(f"Database compaction complete: {result}")
        return result
