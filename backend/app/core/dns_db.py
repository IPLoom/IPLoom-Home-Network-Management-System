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
_write_lock = _db_lock  # single lock prevents AB-BA deadlock with _cursor_cond/_release_dns_cursor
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
                try:
                    recovery_conn = duckdb.connect(str(dns_db_path), config=base_cfg)
                    try:
                        recovery_conn.execute("CHECKPOINT")
                    finally:
                        recovery_conn.close()
                except duckdb.Error as wal_err:
                    quarantine = wal_path.with_name(f"{wal_path.name}.corrupt.{int(time.time())}")
                    logger.error(
                        f"WAL replay failed for {dns_db_path.name} ({wal_err}); "
                        f"quarantining unreplayable WAL to {quarantine.name} and opening last checkpoint."
                    )
                    try:
                        wal_path.rename(quarantine)
                    except OSError as ren_err:
                        logger.error(f"Failed to quarantine WAL {wal_path}: {ren_err}")
                        raise wal_err

            _shared_conn = duckdb.connect(
                str(dns_db_path),
                config={**base_cfg, "memory_limit": mem_limit},
            )
            _shared_conn.execute("SET GLOBAL TimeZone='UTC'")
            
            _init_schema(_shared_conn)
        
        cursor = _shared_conn.cursor()
        _active_cursors += 1
        return _ManagedCursor(cursor, _release_dns_cursor, write_lock=_write_lock)

def _init_schema(conn: duckdb.DuckDBPyConnection):
    """Initializes the DNS database schema."""
    try:
        # Table: dns_domains (Lookup)
        conn.execute("""
            CREATE SEQUENCE IF NOT EXISTS seq_domain_id START 1;
            
            CREATE TABLE IF NOT EXISTS dns_domains (
                id              INTEGER PRIMARY KEY DEFAULT nextval('seq_domain_id'),
                domain          TEXT UNIQUE NOT NULL,
                category        TEXT,
                is_blocked      BOOLEAN DEFAULT FALSE,
                first_seen      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_seen       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                etld1           TEXT,
                subdomain_depth INTEGER DEFAULT 0,
                domain_len      INTEGER DEFAULT 0
            );
            
            CREATE INDEX IF NOT EXISTS idx_domain_name ON dns_domains(domain);
        """)
        
        # Table: dns_logs (Time-series)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS dns_logs (
                timestamp     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                device_id     TEXT,
                domain_id     INTEGER,
                status        TEXT,    -- 'NOERROR', 'NXDOMAIN', 'Blocked', etc.
                query_type    TEXT,    -- 'A', 'AAAA', 'PTR', etc.
                client_ip     TEXT,    -- Original IP for reference
                response_time INTEGER, -- ms
                is_blocked    BOOLEAN DEFAULT FALSE,
                rcode         TEXT,
                cached        BOOLEAN DEFAULT FALSE,
                upstream      TEXT,
                client_proto  TEXT,
                filter_rule   TEXT,
                FOREIGN KEY (domain_id) REFERENCES dns_domains(id)
            );
            
            CREATE INDEX IF NOT EXISTS idx_logs_timestamp ON dns_logs(timestamp);
            CREATE INDEX IF NOT EXISTS idx_logs_device_id ON dns_logs(device_id);
            CREATE INDEX IF NOT EXISTS idx_logs_domain_id ON dns_logs(domain_id);

            CREATE TABLE IF NOT EXISTS dns_device_hourly (
                hour             TIMESTAMP NOT NULL,
                device_id        TEXT NOT NULL,
                total_queries    BIGINT NOT NULL DEFAULT 0,
                blocked_queries  BIGINT NOT NULL DEFAULT 0,
                avg_response_ms  DOUBLE,
                nxdomain_queries BIGINT NOT NULL DEFAULT 0,
                cached_queries   BIGINT NOT NULL DEFAULT 0,
                PRIMARY KEY (device_id, hour)
            );
            CREATE INDEX IF NOT EXISTS idx_dns_hourly_hour ON dns_device_hourly(hour);

            CREATE TABLE IF NOT EXISTS dns_ip_cache (
                ip        TEXT PRIMARY KEY,
                domain    TEXT NOT NULL,
                last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_dns_ip_cache_seen ON dns_ip_cache(last_seen);

            CREATE TABLE IF NOT EXISTS app_flow_usage (
                hour      TIMESTAMP NOT NULL,
                device_id TEXT NOT NULL,
                domain    TEXT NOT NULL,
                rx_bytes  BIGINT NOT NULL DEFAULT 0,
                tx_bytes  BIGINT NOT NULL DEFAULT 0,
                PRIMARY KEY (hour, device_id, domain)
            );
            CREATE INDEX IF NOT EXISTS idx_app_flow_hour ON app_flow_usage(hour);
            CREATE INDEX IF NOT EXISTS idx_app_flow_device ON app_flow_usage(device_id);
        """)
        
        # Migrations for existing DBs
        migrated = False
        try:
            log_cols = {c[0] for c in conn.execute("DESCRIBE dns_logs").fetchall()}
            if 'is_blocked' not in log_cols:
                logger.info("Migrating dns_logs: adding is_blocked column")
                conn.execute("ALTER TABLE dns_logs ADD COLUMN is_blocked BOOLEAN DEFAULT FALSE")
                migrated = True
                try:
                    conn.execute("""
                        UPDATE dns_logs 
                        SET is_blocked = TRUE 
                        WHERE status IN ('FilteredBlackList', 'SafeBrowsing', 'ParentalControl', 'Blocked') 
                           OR status LIKE 'Filtered%'
                    """)
                except Exception as e:
                    logger.warning(f"Failed to backfill is_blocked: {e}")

            for col_name, col_def in [
                ("query_type", "TEXT"),
                ("rcode", "TEXT"),
                ("cached", "BOOLEAN DEFAULT FALSE"),
                ("upstream", "TEXT"),
                ("client_proto", "TEXT"),
                ("filter_rule", "TEXT"),
            ]:
                if col_name not in log_cols:
                    logger.info(f"Migrating dns_logs: adding {col_name} column")
                    conn.execute(f"ALTER TABLE dns_logs ADD COLUMN {col_name} {col_def}")
                    migrated = True
        except Exception as e:
            logger.warning(f"dns_logs migration check failed: {e}")

        try:
            dom_cols = {c[0] for c in conn.execute("DESCRIBE dns_domains").fetchall()}
            added_first_seen = False
            for col_name, col_def in [
                ("first_seen", "TIMESTAMP"),
                ("etld1", "TEXT"),
                ("subdomain_depth", "INTEGER DEFAULT 0"),
                ("domain_len", "INTEGER DEFAULT 0"),
            ]:
                if col_name not in dom_cols:
                    logger.info(f"Migrating dns_domains: adding {col_name} column")
                    conn.execute(f"ALTER TABLE dns_domains ADD COLUMN {col_name} {col_def}")
                    migrated = True
                    if col_name == "first_seen":
                        added_first_seen = True
            if added_first_seen:
                try:
                    conn.execute("""
                        UPDATE dns_domains d
                        SET first_seen = COALESCE(
                            (SELECT MIN(l.timestamp) FROM dns_logs l WHERE l.domain_id = d.id),
                            d.last_seen,
                            CURRENT_TIMESTAMP
                        )
                        WHERE d.first_seen IS NULL
                    """)
                except Exception as e:
                    logger.warning(f"Failed to backfill dns_domains.first_seen: {e}")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_domain_etld1 ON dns_domains(etld1)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_domain_first_seen ON dns_domains(first_seen)")
        except Exception as e:
            logger.warning(f"dns_domains migration check failed: {e}")

        try:
            hourly_cols = {c[0] for c in conn.execute("DESCRIBE dns_device_hourly").fetchall()}
            for col_name, col_def in [
                ("nxdomain_queries", "BIGINT DEFAULT 0"),
                ("cached_queries", "BIGINT DEFAULT 0"),
            ]:
                if col_name not in hourly_cols:
                    logger.info(f"Migrating dns_device_hourly: adding {col_name} column")
                    conn.execute(f"ALTER TABLE dns_device_hourly ADD COLUMN {col_name} {col_def}")
                    migrated = True
        except Exception as e:
            logger.warning(f"dns_device_hourly migration check failed: {e}")

        if migrated:
            # Flush DDL/ALTER TABLE out of WAL immediately to avoid DuckDB WAL replay bugs on restart
            try:
                conn.execute("CHECKPOINT")
            except Exception as e:
                logger.warning(f"Post-migration CHECKPOINT failed for dns_logs.duckdb: {e}")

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
