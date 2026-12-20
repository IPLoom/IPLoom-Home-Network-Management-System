import duckdb
import time
from pathlib import Path
from app.core.config import get_settings
from app.core.db import _ManagedCursor
import logging
import threading

logger = logging.getLogger(__name__)

_shared_conn: duckdb.DuckDBPyConnection = None
_db_lock = threading.RLock()
_cursor_cond = threading.Condition(_db_lock)
_active_cursors = 0
_closing = False


def _release_dns_cursor():
    global _active_cursors
    with _cursor_cond:
        if _active_cursors > 0:
            _active_cursors -= 1
        if _active_cursors == 0:
            _cursor_cond.notify_all()


def is_dns_connection_open() -> bool:
    """Returns True if the shared DNS DB connection is currently open."""
    with _db_lock:
        return _shared_conn is not None


def get_dns_db_lock():
    """Returns the global database lock for DNS DB operations."""
    return _db_lock

def get_dns_connection() -> duckdb.DuckDBPyConnection:
    """
    Returns a managed cursor from a shared DuckDB connection for the DNS logs database.
    Target DB: backend/data/dns_logs.duckdb
    """
    global _shared_conn, _active_cursors
    with _cursor_cond:
        while _closing:
            _cursor_cond.wait()
        if _shared_conn is None:
            settings = get_settings()
            # Construct path relative to the main DB path or explicit setting
            # We assume it lives next to the main DB
            main_db_path = Path(settings.db_path)
            dns_db_path = main_db_path.parent / "dns_logs.duckdb"
            dns_db_path.parent.mkdir(parents=True, exist_ok=True)
            
            logger.info(f"Opening DNS database at {dns_db_path}")
            # Pass DuckDB settings at connect() time so WAL replay uses temp_directory & low RAM
            threads = max(1, int(settings.duckdb_threads))
            temp_dir = dns_db_path.parent / ".duckdb_dns_tmp"
            temp_dir.mkdir(parents=True, exist_ok=True)
            base_cfg = {
                "threads": threads,
                "preserve_insertion_order": False,
                "temp_directory": str(temp_dir),
                "checkpoint_threshold": "10MB",
            }
            wal_path = Path(f"{dns_db_path}.wal")
            mem_limit = settings.duckdb_dns_memory_limit
            if wal_path.exists() and wal_path.stat().st_size > 0:
                wal_mb = wal_path.stat().st_size / (1024 * 1024)
                logger.warning(
                    f"Pending WAL detected ({wal_mb:.2f} MB) for {dns_db_path.name}; "
                    f"checkpointing before applying {mem_limit} memory_limit"
                )
                recovery_conn = duckdb.connect(str(dns_db_path), config=base_cfg)
                try:
                    recovery_conn.execute("CHECKPOINT")
                finally:
                    recovery_conn.close()

            _shared_conn = duckdb.connect(
                str(dns_db_path),
                config={**base_cfg, "memory_limit": mem_limit},
            )
            _shared_conn.execute("SET TimeZone='UTC'")
            
            _init_schema(_shared_conn)
        
        cursor = _shared_conn.cursor()
        _active_cursors += 1
        return _ManagedCursor(cursor, _release_dns_cursor)

def _init_schema(conn: duckdb.DuckDBPyConnection):
    """Initializes the DNS database schema."""
    try:
        # Table: dns_domains (Lookup)
        conn.execute("""
            CREATE SEQUENCE IF NOT EXISTS seq_domain_id START 1;
            
            CREATE TABLE IF NOT EXISTS dns_domains (
                id          INTEGER PRIMARY KEY DEFAULT nextval('seq_domain_id'),
                domain      TEXT UNIQUE NOT NULL,
                category    TEXT,
                is_blocked  BOOLEAN DEFAULT FALSE,
                last_seen   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            
            CREATE INDEX IF NOT EXISTS idx_domain_name ON dns_domains(domain);
        """)
        
        # Table: dns_logs (Time-series)
        # Table: dns_logs (Time-series)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS dns_logs (
                timestamp   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                device_id   TEXT,
                domain_id   INTEGER,
                status      TEXT,    -- 'Blocked', 'OK', 'Rewritten'
                query_type  TEXT,    -- 'A', 'AAAA', 'PTR', etc.
                client_ip   TEXT,    -- Original IP for reference
                response_time INTEGER, -- ms
                is_blocked  BOOLEAN DEFAULT FALSE,
                FOREIGN KEY (domain_id) REFERENCES dns_domains(id)
            );
            
            CREATE INDEX IF NOT EXISTS idx_logs_timestamp ON dns_logs(timestamp);
            CREATE INDEX IF NOT EXISTS idx_logs_device_id ON dns_logs(device_id);
            CREATE INDEX IF NOT EXISTS idx_logs_domain_id ON dns_logs(domain_id);

            CREATE TABLE IF NOT EXISTS dns_device_hourly (
                hour            TIMESTAMP NOT NULL,
                device_id       TEXT NOT NULL,
                total_queries   BIGINT NOT NULL DEFAULT 0,
                blocked_queries BIGINT NOT NULL DEFAULT 0,
                avg_response_ms DOUBLE,
                PRIMARY KEY (device_id, hour)
            );
            CREATE INDEX IF NOT EXISTS idx_dns_hourly_hour ON dns_device_hourly(hour);
        """)
        
        # Migration: Check if is_blocked exists in dns_logs (for existing DBs)
        try:
            # Describe returns: column_name, column_type, null, key, default, extra
            cols = conn.execute("DESCRIBE dns_logs").fetchall()
            col_names = [c[0] for c in cols]
            if 'is_blocked' not in col_names:
                logger.info("Migrating dns_logs: adding is_blocked column")
                conn.execute("ALTER TABLE dns_logs ADD COLUMN is_blocked BOOLEAN DEFAULT FALSE")
                
                # Try to backfill based on status (best effort)
                try:
                    conn.execute("""
                        UPDATE dns_logs 
                        SET is_blocked = TRUE 
                        WHERE status IN ('FilteredBlackList', 'SafeBrowsing', 'ParentalControl', 'Blocked') 
                           OR status LIKE 'Filtered%'
                    """)
                except Exception as e:
                    logger.warning(f"Failed to backfill is_blocked: {e}")
                    
        except Exception as e:
            logger.warning(f"Migration check failed (table might be empty/new): {e}")

        # Migration: Add query_type if missing
        try:
            cols = conn.execute("DESCRIBE dns_logs").fetchall()
            col_names = [c[0] for c in cols]
            if 'query_type' not in col_names:
                logger.info("Migrating dns_logs: adding query_type column")
                conn.execute("ALTER TABLE dns_logs ADD COLUMN query_type TEXT")
        except Exception as e:
            logger.warning(f"Query type migration check failed: {e}")

    except Exception as e:
        logger.error(f"Failed to initialize DNS DB schema: {e}")
        raise e

def close_dns_connection(drain_timeout: float = 10.0):
    global _shared_conn, _closing
    with _cursor_cond:
        _closing = True
        try:
            deadline = time.monotonic() + drain_timeout
            while _active_cursors > 0:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    logger.warning(
                        f"Timed out waiting for {_active_cursors} active DNS DB cursor(s) to close; forcing close."
                    )
                    break
                _cursor_cond.wait(timeout=remaining)

            if _shared_conn:
                try:
                    _shared_conn.close()
                    logger.info("DNS database connection closed.")
                except Exception as e:
                    logger.error(f"Error closing DNS connection: {e}")
                _shared_conn = None
        finally:
            _closing = False
            _cursor_cond.notify_all()

def commit_dns(conn=None):
    global _shared_conn
    with _db_lock:
        if conn is not None:
            conn.commit()
        elif _shared_conn:
            _shared_conn.commit()
