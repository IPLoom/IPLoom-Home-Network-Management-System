import duckdb
import os
import shutil
import json
import uuid
import time
from pathlib import Path
from app.core.config import get_settings
import logging
import threading

logger = logging.getLogger(__name__)

_shared_conn: duckdb.DuckDBPyConnection = None
_db_lock = threading.RLock()
_write_lock = _db_lock  # single lock prevents AB-BA deadlock with _cursor_cond/_release_cursor
_cursor_cond = threading.Condition(_db_lock)
_active_cursors = 0
_closing = False

_WRITE_PREFIXES = ("INSERT", "UPDATE", "DELETE", "REPLACE", "ALTER", "CREATE", "DROP", "VACUUM", "CHECKPOINT")


_FATAL_MARKERS = ("database has been invalidated", "FATAL Error")
_restart_scheduled = False


def _schedule_restart(reason: str):
    """Exit the process shortly so supervisord (autorestart=true) brings up a fresh DuckDB instance."""
    global _restart_scheduled
    if _restart_scheduled:
        return
    _restart_scheduled = True
    logger.critical(f"DuckDB is invalidated ({reason}); restarting process to recover.")
    timer = threading.Timer(2.0, lambda: os._exit(1))
    timer.daemon = True
    timer.start()


def _check_fatal(exc: Exception):
    """A DuckDB FATAL error poisons the whole instance until restart; self-heal instead of staying down."""
    msg = str(exc)
    if any(m in msg for m in _FATAL_MARKERS) and get_settings().app_env != "development":
        _schedule_restart(msg.splitlines()[0][:160])


class _ManagedCursor:
    """Thin cursor proxy that tracks active cursor count for safe shared-connection close."""

    __slots__ = ("_cursor", "_on_close", "_write_lock", "_closed")

    def __init__(self, cursor: duckdb.DuckDBPyConnection, on_close, write_lock=None):
        self._cursor = cursor
        self._on_close = on_close
        self._write_lock = write_lock
        self._closed = False

    def execute(self, query, *args, **kwargs):
        is_write = (
            self._write_lock is not None
            and isinstance(query, str)
            and query.lstrip().upper().startswith(_WRITE_PREFIXES)
        )
        try:
            if is_write:
                with self._write_lock:
                    return self._cursor.execute(query, *args, **kwargs)
            return self._cursor.execute(query, *args, **kwargs)
        except Exception as e:
            _check_fatal(e)
            raise

    def close(self):
        if not self._closed:
            self._closed = True
            try:
                self._cursor.close()
            finally:
                self._on_close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False

    def __getattr__(self, name):
        return getattr(self._cursor, name)

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


def _release_cursor():
    global _active_cursors
    with _cursor_cond:
        if _active_cursors > 0:
            _active_cursors -= 1
        if _active_cursors == 0:
            _cursor_cond.notify_all()


def get_db_lock():
    """Returns the global database lock for maintenance operations."""
    return _db_lock

def get_connection() -> duckdb.DuckDBPyConnection:
    """
    Returns a managed cursor from a shared DuckDB connection.
    Tracks active cursors so close_shared_connection() can drain in-flight queries safely.
    """
    global _shared_conn, _active_cursors
    with _cursor_cond:
        while _closing:
            _cursor_cond.wait()
        if _shared_conn is None:
            settings = get_settings()
            db_path = Path(settings.db_path)
            db_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Pass DuckDB settings at connect() time so WAL replay uses temp_directory & low RAM
            threads = max(1, int(settings.duckdb_threads))
            temp_dir = db_path.parent / ".duckdb_tmp"
            temp_dir.mkdir(parents=True, exist_ok=True)
            base_cfg = {
                "threads": threads,
                "preserve_insertion_order": False,
                "temp_directory": str(temp_dir),
                "checkpoint_threshold": "10MB",
            }
            wal_path = Path(f"{db_path}.wal")
            mem_limit = settings.duckdb_memory_limit
            if wal_path.exists() and wal_path.stat().st_size > 0:
                # Replaying any non-empty WAL under a tight memory_limit can trigger C++ FatalException
                # when ART indexes are loaded. Replay with spilling enabled, CHECKPOINT, close, then reopen capped.
                wal_mb = wal_path.stat().st_size / (1024 * 1024)
                logger.warning(
                    f"Pending WAL detected ({wal_mb:.2f} MB) for {db_path.name}; "
                    f"checkpointing before applying {mem_limit} memory_limit"
                )
                recovery_conn = duckdb.connect(str(db_path), config=base_cfg)
                try:
                    recovery_conn.execute("CHECKPOINT")
                finally:
                    recovery_conn.close()

            _shared_conn = duckdb.connect(
                str(db_path),
                config={**base_cfg, "memory_limit": mem_limit},
            )
            _shared_conn.execute("SET GLOBAL TimeZone='UTC'")
        
        cursor = _shared_conn.cursor()
        _active_cursors += 1
        return _ManagedCursor(cursor, _release_cursor, write_lock=_write_lock)

def close_shared_connection(drain_timeout: float = 10.0):
    """Drains active cursors (up to drain_timeout) and closes the global shared connection."""
    global _shared_conn, _closing
    with _cursor_cond:
        _closing = True
        try:
            deadline = time.monotonic() + drain_timeout
            while _active_cursors > 0:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    logger.warning(
                        f"Timed out waiting for {_active_cursors} active DB cursor(s) to close; forcing close."
                    )
                    break
                _cursor_cond.wait(timeout=remaining)

            if _shared_conn:
                try:
                    _shared_conn.close()
                    logger.info("Shared database connection closed.")
                except Exception as e:
                    logger.error(f"Error closing shared connection: {e}")
                _shared_conn = None
        finally:
            _closing = False
            _cursor_cond.notify_all()

def commit(conn=None) -> None:
    """
    Commits the provided cursor (if given) or the global shared connection under _db_lock.
    """
    global _shared_conn
    with _db_lock:
        if conn is not None:
            conn.commit()
        elif _shared_conn:
            _shared_conn.commit()

def init_db() -> None:
    settings = get_settings()
    print(f"Initializing database at {settings.db_path}...")
    
    conn = get_connection()
    try:
        if settings.db_init_mode == "recreate":
            print("Recreating database tables...")
            conn.execute("""
                DROP TABLE IF EXISTS custom_assets;
                DROP TABLE IF EXISTS notifications;
                DROP TABLE IF EXISTS wifi_survey_samples;
                DROP TABLE IF EXISTS wifi_survey_sessions;
                DROP TABLE IF EXISTS wifi_device_pins;
                DROP TABLE IF EXISTS wifi_known_aps;
                DROP TABLE IF EXISTS wifi_floors;
                DROP TABLE IF EXISTS wifi_signal_hourly;
                DROP TABLE IF EXISTS device_traffic_hourly;
                DROP TABLE IF EXISTS wifi_signal_history;
                DROP TABLE IF EXISTS integrations;
                DROP TABLE IF EXISTS vpn_nodes;
                DROP TABLE IF EXISTS device_discovery_sources;
                DROP TABLE IF EXISTS device_block_schedules;
                DROP TABLE IF EXISTS device_traffic_history;
                DROP TABLE IF EXISTS device_status_history;
                DROP TABLE IF EXISTS device_upstream_history;
                DROP TABLE IF EXISTS device_quotas;
                DROP TABLE IF EXISTS scan_schedules;
                DROP TABLE IF EXISTS device_ports;
                DROP TABLE IF EXISTS devices;
                DROP TABLE IF EXISTS scan_results;
                DROP TABLE IF EXISTS scans;
                DROP TABLE IF EXISTS config;
                DROP TABLE IF EXISTS classification_rules;
                DROP TABLE IF EXISTS users;
            """)

        print(f"Loading schema from {settings.db_schema_path}...")
        schema_sql = Path(settings.db_schema_path).read_text(encoding="utf-8")
        conn.execute(schema_sql)
        
        # Migrations
        migrate_db(conn)
        
        # Seeding
        seed_classification_rules(conn)
        
        print("Database initialized successfully.")
        commit()
    except Exception as e:
        print(f"ERROR during database initialization: {e}")
        raise e
    finally:
        conn.close()

def migrate_db(conn: duckdb.DuckDBPyConnection) -> None:
    """Adds missing columns to existing tables."""
    settings = get_settings()
    # Check if vendor/icon exist in devices
    cols = conn.execute("PRAGMA table_info('devices')").fetchall()
    col_names = [c[1] for c in cols]
    
    if 'vendor' not in col_names:
        print("Migration: Adding 'vendor' column to 'devices'")
        conn.execute("ALTER TABLE devices ADD COLUMN vendor TEXT")
    
    if 'icon' not in col_names:
        print("Migration: Adding 'icon' column to 'devices'")
        conn.execute("ALTER TABLE devices ADD COLUMN icon TEXT")

    if 'open_ports' not in col_names:
        print("Migration: Adding 'open_ports' column to 'devices'")
        conn.execute("ALTER TABLE devices ADD COLUMN open_ports TEXT")

    if 'status' not in col_names:
        print("Migration: Adding 'status' column to 'devices'")
        conn.execute("ALTER TABLE devices ADD COLUMN status TEXT DEFAULT 'unknown'")

    if 'ip_type' not in col_names:
        print("Migration: Adding 'ip_type' column to 'devices'")
        conn.execute("ALTER TABLE devices ADD COLUMN ip_type TEXT")

    if 'is_trusted' not in col_names:
        print("Migration: Adding 'is_trusted' column to 'devices'")
        conn.execute("ALTER TABLE devices ADD COLUMN is_trusted BOOLEAN DEFAULT FALSE")

    if 'parent_id' not in col_names:
        print("Migration: Adding 'parent_id' column to 'devices'")
        conn.execute("ALTER TABLE devices ADD COLUMN parent_id TEXT")

    if 'dns_stats' not in col_names:
        print("Migration: Adding 'dns_stats' column to 'devices'")
        conn.execute("ALTER TABLE devices ADD COLUMN dns_stats JSON")

    if 'missing_count' not in col_names:
        print("Migration: Adding 'missing_count' column to 'devices'")
        conn.execute("ALTER TABLE devices ADD COLUMN missing_count INTEGER DEFAULT 0")

    if 'is_blocked' not in col_names:
        print("Migration: Adding 'is_blocked' column to 'devices'")
        conn.execute("ALTER TABLE devices ADD COLUMN is_blocked BOOLEAN DEFAULT FALSE")

    if 'has_schedule' not in col_names:
        print("Migration: Adding 'has_schedule' column to 'devices'")
        conn.execute("ALTER TABLE devices ADD COLUMN has_schedule BOOLEAN DEFAULT FALSE")

    if 'is_manual_block' not in col_names:
        print("Migration: Adding 'is_manual_block' column to 'devices'")
        conn.execute("ALTER TABLE devices ADD COLUMN is_manual_block BOOLEAN DEFAULT FALSE")

    if 'watch_uptime' not in col_names:
        conn.execute("ALTER TABLE devices ADD COLUMN watch_uptime BOOLEAN DEFAULT FALSE")

    # Tailscale / VPN extended metadata columns on vpn_nodes
    try:
        vpn_cols = {c[1] for c in conn.execute("PRAGMA table_info('vpn_nodes')").fetchall()}
        for col_name, col_def in [
            ("key_expiry", "TIMESTAMP"),
            ("key_expiry_disabled", "BOOLEAN DEFAULT FALSE"),
            ("advertised_routes", "TEXT"),
            ("enabled_routes", "TEXT"),
            ("is_exit_node", "BOOLEAN DEFAULT FALSE"),
            ("update_available", "BOOLEAN DEFAULT FALSE"),
        ]:
            if col_name not in vpn_cols:
                conn.execute(f"ALTER TABLE vpn_nodes ADD COLUMN {col_name} {col_def}")
    except Exception:
        pass

    if 'is_scheduled_block' not in col_names:
        print("Migration: Adding 'is_scheduled_block' column to 'devices'")
        conn.execute("ALTER TABLE devices ADD COLUMN is_scheduled_block BOOLEAN DEFAULT FALSE")

    if 'is_quota_exceeded' not in col_names:
        print("Migration: Adding 'is_quota_exceeded' column to 'devices'")
        conn.execute("ALTER TABLE devices ADD COLUMN is_quota_exceeded BOOLEAN DEFAULT FALSE")

    if 'is_manual_unblock' not in col_names:
        print("Migration: Adding 'is_manual_unblock' column to 'devices'")
        conn.execute("ALTER TABLE devices ADD COLUMN is_manual_unblock BOOLEAN DEFAULT FALSE")

    # Ensure device_quotas table exists
    conn.execute("""
        CREATE TABLE IF NOT EXISTS device_quotas (
            id               TEXT PRIMARY KEY,
            device_id        TEXT NOT NULL,
            limit_bytes      BIGINT NOT NULL,
            period_hours     INTEGER NOT NULL DEFAULT 24,
            current_usage    BIGINT DEFAULT 0,
            last_reset_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            is_exceeded      BOOLEAN DEFAULT FALSE,
            enabled          BOOLEAN DEFAULT TRUE,
            UNIQUE(device_id)
        )
    """)

    # Ensure integrations table exists
    conn.execute("""
        CREATE TABLE IF NOT EXISTS integrations (
            name   TEXT PRIMARY KEY,
            config TEXT
        )
    """)

    # Ensure device_status_history table exists
    conn.execute("""
        CREATE TABLE IF NOT EXISTS device_status_history (
            id TEXT PRIMARY KEY,
            device_id TEXT NOT NULL,
            status TEXT NOT NULL,
            changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Ensure device_traffic_history table exists
    conn.execute("""
        CREATE TABLE IF NOT EXISTS device_traffic_history (
            id          TEXT PRIMARY KEY,
            device_id   TEXT NOT NULL,
            timestamp   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            rx_bytes    BIGINT NOT NULL DEFAULT 0,
            tx_bytes    BIGINT NOT NULL DEFAULT 0,
            down_rate   BIGINT DEFAULT 0, 
            up_rate     BIGINT DEFAULT 0
        )
    """)

    # Ensure wifi_signal_history table exists (vendor-agnostic — Deco, OpenWRT, etc.)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS wifi_signal_history (
            id          TEXT PRIMARY KEY,
            device_id   TEXT NOT NULL,
            rssi        INTEGER,
            band        TEXT,
            mesh_node   TEXT,
            source      TEXT DEFAULT 'deco',
            timestamp   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Hourly rollup tables (populated by retention service before raw telemetry pruning)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS device_traffic_hourly (
            hour        TIMESTAMP NOT NULL,
            device_id   TEXT NOT NULL,
            rx_bytes    BIGINT NOT NULL DEFAULT 0,
            tx_bytes    BIGINT NOT NULL DEFAULT 0,
            down_rate   BIGINT NOT NULL DEFAULT 0,
            up_rate     BIGINT NOT NULL DEFAULT 0,
            samples     INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (device_id, hour)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_traffic_hourly_hour ON device_traffic_hourly(hour)")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS wifi_signal_hourly (
            hour        TIMESTAMP NOT NULL,
            device_id   TEXT NOT NULL,
            min_rssi    INTEGER,
            avg_rssi    DOUBLE,
            max_rssi    INTEGER,
            band        TEXT,
            mesh_node   TEXT,
            source      TEXT,
            samples     INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (device_id, hour)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_wifi_hourly_hour ON wifi_signal_hourly(hour)")

    # Ensure device_discovery_sources table exists
    conn.execute("""
        CREATE TABLE IF NOT EXISTS device_discovery_sources (
            device_id    TEXT NOT NULL,
            source       TEXT NOT NULL,
            last_seen    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            status       TEXT NOT NULL DEFAULT 'online',
            attributes   TEXT,
            PRIMARY KEY (device_id, source)
        )
    """)
    try:
        conn.execute("CREATE INDEX IF NOT EXISTS idx_wifi_signal_device_id ON wifi_signal_history(device_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_wifi_signal_timestamp ON wifi_signal_history(timestamp)")
    except Exception:
        pass

    # Ensure Wi-Fi Signal Mapping tables exist (single default floor for v1, multi-floor ready)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS wifi_floors (
            id                    TEXT PRIMARY KEY,
            name                  TEXT NOT NULL DEFAULT 'Main Floor',
            floor_index           INTEGER NOT NULL DEFAULT 0,
            image_path            TEXT,
            width_px              INTEGER,
            height_px             INTEGER,
            scale_meters_per_unit DOUBLE,
            updated_at            TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        INSERT OR IGNORE INTO wifi_floors (id, name, floor_index)
        VALUES ('default', 'Main Floor', 0)
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS wifi_known_aps (
            id          TEXT PRIMARY KEY,
            floor_id    TEXT NOT NULL DEFAULT 'default',
            device_id   TEXT,
            name        TEXT NOT NULL,
            bssids      TEXT NOT NULL DEFAULT '[]',
            ssids       TEXT NOT NULL DEFAULT '[]',
            x           DOUBLE,
            y           DOUBLE,
            confirmed   BOOLEAN NOT NULL DEFAULT TRUE,
            created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS wifi_device_pins (
            device_id   TEXT NOT NULL,
            floor_id    TEXT NOT NULL DEFAULT 'default',
            x           DOUBLE NOT NULL,
            y           DOUBLE NOT NULL,
            PRIMARY KEY (device_id, floor_id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS wifi_survey_sessions (
            id            TEXT PRIMARY KEY,
            floor_id      TEXT NOT NULL DEFAULT 'default',
            label         TEXT NOT NULL,
            notes         TEXT,
            device_model  TEXT,
            created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS wifi_survey_samples (
            id               TEXT PRIMARY KEY,
            session_id       TEXT NOT NULL,
            x                DOUBLE NOT NULL,
            y                DOUBLE NOT NULL,
            bssid            TEXT,
            ap_id            TEXT,
            ssid             TEXT,
            band             TEXT,
            frequency_mhz    INTEGER,
            rssi_avg         DOUBLE,
            rssi_min         INTEGER,
            rssi_max         INTEGER,
            link_speed_mbps  INTEGER,
            latency_ms       DOUBLE,
            jitter_ms        DOUBLE,
            packet_loss_pct  DOUBLE,
            is_known_ap      BOOLEAN NOT NULL DEFAULT FALSE,
            scan_results     TEXT DEFAULT '[]',
            sampled_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    try:
        ws_cols = [c[1] for c in conn.execute("PRAGMA table_info('wifi_survey_samples')").fetchall()]
        if "scan_results" not in ws_cols:
            conn.execute("ALTER TABLE wifi_survey_samples ADD COLUMN scan_results TEXT DEFAULT '[]'")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_wifi_samples_session ON wifi_survey_samples(session_id)")
    except Exception:
        pass

    # Ensure vpn_nodes table exists
    conn.execute("""
        CREATE TABLE IF NOT EXISTS vpn_nodes (
            id               TEXT PRIMARY KEY,
            provider         TEXT NOT NULL,
            node_id          TEXT NOT NULL,
            device_id        TEXT,
            ip               TEXT NOT NULL,
            hostname         TEXT,
            os               TEXT,
            client_version   TEXT,
            last_seen        TIMESTAMP,
            status           TEXT DEFAULT 'offline',
            is_trusted       BOOLEAN DEFAULT FALSE
        )
    """)
    try:
        vpn_cols = [c[1] for c in conn.execute("PRAGMA table_info('vpn_nodes')").fetchall()]
        if "device_id" not in vpn_cols:
            conn.execute("ALTER TABLE vpn_nodes ADD COLUMN device_id TEXT")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_vpn_nodes_device_id ON vpn_nodes(device_id)")
    except Exception as e:
        print(f"Migration error (vpn_nodes.device_id): {e}")

    # Migrate VPN devices from devices table to vpn_nodes table
    try:
        import json
        vpn_devices = conn.execute("SELECT id, ip, name, last_seen, attributes FROM devices").fetchall()
        for dev in vpn_devices:
            dev_id, ip, name, last_seen, attrs_str = dev
            if attrs_str:
                try:
                    attrs = json.loads(attrs_str)
                    if attrs.get("connection_type") == "vpn" or "ts_node_id" in attrs:
                        # Found a VPN node! Migrate it.
                        node_id = attrs.get("ts_node_id", "")
                        os_val = attrs.get("ts_os", "")
                        client_version = attrs.get("ts_version", "")
                        provider = "tailscale"
                        
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO vpn_nodes (id, provider, node_id, ip, hostname, os, client_version, last_seen, status, is_trusted)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'offline', FALSE)
                            """,
                            [dev_id, provider, node_id, ip, name, os_val, client_version, last_seen]
                        )
                        
                        # Cleanup main tables
                        conn.execute("DELETE FROM device_discovery_sources WHERE device_id = ?", [dev_id])
                        conn.execute("DELETE FROM device_ports WHERE device_id = ?", [dev_id])
                        conn.execute("DELETE FROM device_status_history WHERE device_id = ?", [dev_id])
                        conn.execute("DELETE FROM devices WHERE id = ?", [dev_id])
                        print(f"Migrated Tailscale VPN node {name} ({ip}) to vpn_nodes table.")
                except Exception as e:
                    print(f"Migration error for device {dev_id}: {e}")
    except Exception as e:
        print(f"VPN Migration error: {e}")

    # Migration for device_ports UNIQUE constraint
    # DuckDB doesn't allow adding UNIQUE to existing tables.
    # We check if it exists by looking at indexes or trying a dummy insert (or just check table_info if supported)
    # Safer: check if we've already run this migration using a config key or checking schema
    # PRAGMA table_info doesn't show UNIQUE easily, but we can check the table definition
    master = conn.execute("SELECT sql FROM sqlite_master WHERE name = 'device_ports'").fetchone()
    if master and "UNIQUE" not in master[0]:
        print("Migration: Adding UNIQUE constraint to 'device_ports'")
        # Ensure we start fresh
        conn.execute("DROP TABLE IF EXISTS device_ports_new")
        conn.execute("""
            CREATE TABLE device_ports_new (
                device_id  TEXT NOT NULL,
                port       INTEGER NOT NULL,
                protocol   TEXT NOT NULL,
                service    TEXT,
                banner     TEXT,
                last_seen  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(device_id, port, protocol)
            );
        """)
        # De-duplicate: Keep the most recent last_seen and any service/banner
        conn.execute("""
            INSERT INTO device_ports_new (device_id, port, protocol, service, banner, last_seen)
            SELECT device_id, port, protocol, arg_max(service, last_seen), arg_max(banner, last_seen), MAX(last_seen)
            FROM device_ports
            GROUP BY device_id, port, protocol
        """)
        conn.execute("DROP TABLE device_ports")
        conn.execute("ALTER TABLE device_ports_new RENAME TO device_ports")
    
    # 3. Normalize protocol to lowercase and deduplicate
    try:
        current_data = conn.execute("SELECT device_id, port, protocol FROM device_ports").fetchall()
        has_uppercase = any(d[2] != d[2].lower() for d in current_data)
        
        if has_uppercase:
            print("Migration: Normalizing protocols to lowercase and deduplicating...")
            # We'll use a temporary table to deduplicate
            conn.execute("CREATE TABLE device_ports_dedup (device_id TEXT, port INTEGER, protocol TEXT, service TEXT, banner TEXT, last_seen TIMESTAMP, UNIQUE(device_id, port, protocol))")
            
            # Insert with REPLACE to keep the latest service name/time for the lowercase version
            conn.execute("""
                INSERT OR REPLACE INTO device_ports_dedup (device_id, port, protocol, service, banner, last_seen)
                SELECT device_id, port, LOWER(protocol), service, banner, last_seen
                FROM device_ports
                ORDER BY last_seen ASC
            """)
            
            conn.execute("DROP TABLE device_ports")
            conn.execute("ALTER TABLE device_ports_dedup RENAME TO device_ports")
            print("Migration: Protocols normalized successfully.")
    except Exception as e:
        print(f"Migration error (normalization): {e}")

    # 4. Indexes for Performance (Idempotent)
    # DuckDB CREATE INDEX IF NOT EXISTS is supported in newer versions, checking explicitly or using try/except block is safer if unsure of version match
    try:
        print("Migration: Checking/Creating indexes...")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_history_device_id ON device_status_history(device_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_history_changed_at ON device_status_history(changed_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_traffic_device_id ON device_traffic_history(device_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_traffic_timestamp ON device_traffic_history(timestamp)")
        
        # Scan Results Indexes (for Fidelity / History)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_scan_results_scan_id ON scan_results(scan_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_scan_results_mac ON scan_results(mac)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_scan_results_ip ON scan_results(ip)")

        # Also index devices table for faster lookups if not primary key (id is PK, so indexed)
        # conn.execute("CREATE INDEX IF NOT EXISTS idx_devices_mac ON devices(mac)") # mac is part of logic but often via ID.
    except Exception as e:
        print(f"Migration error (indexes): {e}")

    # 5. Ensure classification_rules table exists (added redundantly to schema.sql)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS classification_rules (
            id               TEXT PRIMARY KEY,
            name             TEXT NOT NULL,
            pattern_hostname TEXT,
            pattern_vendor   TEXT,
            ports            TEXT,
            device_type      TEXT NOT NULL,
            icon             TEXT NOT NULL,
            priority         INTEGER NOT NULL DEFAULT 100,
            is_builtin       BOOLEAN NOT NULL DEFAULT FALSE,
            updated_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 6. Ensure users table exists
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            username TEXT UNIQUE NOT NULL,
            hashed_password TEXT NOT NULL,
            full_name TEXT,
            region TEXT,
            is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 7. Unified Notifications Table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS notifications (
            id TEXT PRIMARY KEY,
            type TEXT NOT NULL,
            task_type TEXT,
            event_type TEXT,
            message TEXT NOT NULL,
            level TEXT NOT NULL,
            target TEXT,
            details JSON,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            read_at TIMESTAMP
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_notifications_created_at ON notifications(created_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_notifications_read_at ON notifications(read_at)")
    
    # Ensure custom_assets table exists
    conn.execute("""
        CREATE TABLE IF NOT EXISTS custom_assets (
            id          TEXT PRIMARY KEY,
            name        TEXT NOT NULL,
            type        TEXT NOT NULL, -- 'brand' or 'device'
            path        TEXT NOT NULL,
            created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Add brand & metadata columns to devices if they don't exist
    for col_sql in (
        "ALTER TABLE devices ADD COLUMN brand TEXT",
        "ALTER TABLE devices ADD COLUMN brand_icon TEXT",
        "ALTER TABLE devices ADD COLUMN notes TEXT",
        "ALTER TABLE devices ADD COLUMN tags TEXT",
        "ALTER TABLE devices ADD COLUMN group_id TEXT",
    ):
        try:
            conn.execute(col_sql)
        except Exception:
            pass

    # Ensure roadmap tables exist on upgraded databases
    for ddl in (
        """CREATE TABLE IF NOT EXISTS device_groups (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'group',
            icon TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS group_block_schedules (
            id TEXT PRIMARY KEY, group_id TEXT NOT NULL, name TEXT,
            start_time TEXT NOT NULL, end_time TEXT NOT NULL, days TEXT NOT NULL,
            enabled BOOLEAN DEFAULT TRUE, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS group_quotas (
            id TEXT PRIMARY KEY, group_id TEXT NOT NULL UNIQUE, limit_bytes BIGINT NOT NULL,
            period_hours INTEGER NOT NULL DEFAULT 24, current_usage BIGINT DEFAULT 0,
            last_reset_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, is_exceeded BOOLEAN DEFAULT FALSE,
            enabled BOOLEAN DEFAULT TRUE
        )""",
        """CREATE TABLE IF NOT EXISTS service_monitors (
            id TEXT PRIMARY KEY, device_id TEXT, name TEXT NOT NULL, kind TEXT NOT NULL,
            target TEXT NOT NULL, interval_seconds INTEGER NOT NULL DEFAULT 60,
            expected_status INTEGER DEFAULT 200, enabled BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS service_monitor_history (
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP, monitor_id TEXT NOT NULL,
            up BOOLEAN NOT NULL DEFAULT FALSE, latency_ms DOUBLE, status_code INTEGER,
            cert_days_left INTEGER, error TEXT
        )""",
        """CREATE TABLE IF NOT EXISTS wan_speedtests (
            id TEXT PRIMARY KEY, timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            down_mbps DOUBLE, up_mbps DOUBLE, idle_ms DOUBLE, loaded_ms DOUBLE, jitter_ms DOUBLE
        )""",
        """CREATE TABLE IF NOT EXISTS wol_schedules (
            id TEXT PRIMARY KEY, device_id TEXT, name TEXT NOT NULL, mac TEXT NOT NULL,
            broadcast TEXT NOT NULL DEFAULT '255.255.255.255', port INTEGER NOT NULL DEFAULT 9,
            time_hhmm TEXT NOT NULL, days TEXT NOT NULL, enabled BOOLEAN NOT NULL DEFAULT TRUE,
            last_run_at TIMESTAMP, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS api_keys (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, prefix TEXT NOT NULL,
            key_hash TEXT NOT NULL, scopes TEXT NOT NULL DEFAULT '["read"]',
            created_by TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            expires_at TIMESTAMP, last_used_at TIMESTAMP, is_active BOOLEAN NOT NULL DEFAULT TRUE
        )""",
    ):
        try:
            conn.execute(ddl)
        except Exception:
            pass

    # Ensure asset directories exist
    assets_dir = Path(settings.assets_dir)
    (assets_dir / "brand_icons").mkdir(parents=True, exist_ok=True)
    (assets_dir / "device_icons").mkdir(parents=True, exist_ok=True)

    # Clean up "unknown" or empty MAC addresses to be NULL so COALESCE works correctly
    # Also delete stale devices that have NULL MAC address and are offline
    try:
        print("Migration: Cleaning up 'unknown' and empty MAC addresses to NULL...")
        conn.execute("UPDATE devices SET mac = NULL WHERE mac IS NULL OR LOWER(mac) = 'unknown' OR TRIM(mac) = ''")
        conn.execute("UPDATE scan_results SET mac = NULL WHERE mac IS NULL OR LOWER(mac) = 'unknown' OR TRIM(mac) = ''")
        conn.execute("UPDATE devices SET mac = LOWER(TRIM(mac)) WHERE mac IS NOT NULL AND mac != LOWER(TRIM(mac))")
        conn.execute("UPDATE scan_results SET mac = LOWER(TRIM(mac)) WHERE mac IS NOT NULL AND mac != LOWER(TRIM(mac))")

        # Deduplicate any pre-existing duplicate MACs before enforcing UNIQUE index
        dup_macs = conn.execute("""
            SELECT mac FROM devices
            WHERE mac IS NOT NULL
            GROUP BY mac
            HAVING COUNT(*) > 1
        """).fetchall()
        for (dup_mac,) in dup_macs:
            rows = conn.execute("""
                SELECT id FROM devices
                WHERE mac = ?
                ORDER BY is_trusted DESC, last_seen DESC NULLS LAST, first_seen ASC NULLS LAST
            """, [dup_mac]).fetchall()
            keep_id = rows[0][0]
            for (drop_id,) in rows[1:]:
                conn.execute("UPDATE device_status_history SET device_id = ? WHERE device_id = ?", [keep_id, drop_id])
                conn.execute("UPDATE device_traffic_history SET device_id = ? WHERE device_id = ?", [keep_id, drop_id])
                conn.execute("UPDATE wifi_signal_history SET device_id = ? WHERE device_id = ?", [keep_id, drop_id])
                conn.execute("UPDATE device_block_schedules SET device_id = ? WHERE device_id = ?", [keep_id, drop_id])
                conn.execute("UPDATE vpn_nodes SET device_id = ? WHERE device_id = ?", [keep_id, drop_id])
                conn.execute("UPDATE devices SET parent_id = ? WHERE parent_id = ? AND id != ?", [keep_id, drop_id, keep_id])
                conn.execute("DELETE FROM device_ports WHERE device_id = ?", [drop_id])
                conn.execute("DELETE FROM device_discovery_sources WHERE device_id = ?", [drop_id])
                conn.execute("DELETE FROM device_traffic_hourly WHERE device_id = ?", [drop_id])
                conn.execute("DELETE FROM wifi_signal_hourly WHERE device_id = ?", [drop_id])
                conn.execute("DELETE FROM device_quotas WHERE device_id = ?", [drop_id])
                conn.execute("DELETE FROM devices WHERE id = ?", [drop_id])

        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_devices_mac_unique ON devices(mac)")
        
        conn.execute("DELETE FROM device_discovery_sources WHERE device_id NOT IN (SELECT id FROM devices)")
        conn.execute("DELETE FROM device_ports WHERE device_id NOT IN (SELECT id FROM devices)")
        conn.execute("DELETE FROM device_status_history WHERE device_id NOT IN (SELECT id FROM devices)")
        conn.execute("UPDATE vpn_nodes SET device_id = NULL WHERE device_id IS NOT NULL AND device_id NOT IN (SELECT id FROM devices)")
        
        commit()
    except Exception as e:
        print(f"Migration error (MAC cleanup and stale deletion): {e}")

    seed_custom_assets(conn)
    commit()

def seed_custom_assets(conn: duckdb.DuckDBPyConnection) -> None:
    """Seeds the custom_assets table with default brand mappings and copies files."""
    try:
        settings = get_settings()
        assets_dir = Path(settings.assets_dir)
        brand_dir = assets_dir / "brand_icons"
        brand_dir.mkdir(parents=True, exist_ok=True)

        # Source directory for seed icons.
        # In Docker: baked into image at /app/seed/brand (primary)
        # In development: relative path from source tree (fallback)
        docker_seed_path = Path("/app/seed/brand")
        dev_seed_path = Path(__file__).parent.parent.parent.parent / "ui" / "public" / "brand"
        seed_dir = docker_seed_path if docker_seed_path.exists() else dev_seed_path
        print(f"Brand icon seed source: {seed_dir}")

        # Format: (id, name, type) - filename is resolved by searching for any supported extension
        initial_brands = [
            ("adguard",      "AdGuard Home",    "brand"),
            ("openwrt",      "OpenWrt",          "brand"),
            ("mqtt",         "MQTT",             "brand"),
            ("apple",        "Apple",            "brand"),
            ("google",       "Google",           "brand"),
            ("amazon",       "Amazon",           "brand"),
            ("microsoft",    "Microsoft",        "brand"),
            ("raspberry",    "Raspberry Pi",     "brand"),
            ("ubiquiti",     "Ubiquiti / UniFi", "brand"),
            ("synology",     "Synology",         "brand"),
            ("tplink",       "TP-Link",          "brand"),
            ("philips",      "Philips Hue",      "brand"),
            ("esphome",      "ESPHome",          "brand"),
            ("tasmota",      "Tasmota",          "brand"),
            ("homeassistant","Home Assistant",   "brand"),
            ("sonos",        "Sonos",            "brand"),
            ("sonoff",       "Sonoff",           "brand"),
            ("shelly",       "Shelly",           "brand"),
        ]
        
        for asset_id, name, asset_type in initial_brands:
            # Check if already seeded in DB
            exists = conn.execute("SELECT path FROM custom_assets WHERE id = ?", [asset_id]).fetchone()
            if exists:
                # Also verify the file exists on disk
                db_path = exists[0]
                filename = db_path.split('/')[-1]
                if (brand_dir / filename).exists():
                    continue

            # Search for the icon file by asset_id with any supported extension
            src = None
            found_ext = None
            for ext in [".svg", ".png", ".jpg", ".jpeg"]:
                candidate = seed_dir / (asset_id + ext)
                if candidate.exists():
                    src = candidate
                    found_ext = ext
                    break

            if not src:
                print(f"Skipping seed for '{name}': No icon found in {seed_dir}")
                continue

            # Copy to persistent storage (Docker volume)
            dest_filename = f"{asset_id}{found_ext}"
            dest = brand_dir / dest_filename
            shutil.copy2(src, dest)

            path = f"/static/brand_icons/{dest_filename}"
            conn.execute(
                "INSERT OR REPLACE INTO custom_assets (id, name, type, path) VALUES (?, ?, ?, ?)",
                [asset_id, name, asset_type, path]
            )
            print(f"Seeded brand icon: {name} ({dest_filename})")

    except Exception as e:
        print(f"Error seeding assets: {e}")

def seed_classification_rules(conn: duckdb.DuckDBPyConnection) -> None:
    """Seeds the classification_rules table from initial_rules.json if empty."""
    try:
        count = conn.execute("SELECT count(*) FROM classification_rules").fetchone()[0]
        if count > 0:
            return

        print("Seeding initial classification rules...")
        
        rules_path = Path(__file__).parent.parent / "core" / "initial_rules.json"
        if not rules_path.exists():
            print(f"Warning: {rules_path} not found. Skipping seeding.")
            return
            
        rules_data = json.loads(rules_path.read_text(encoding="utf-8"))
        for rule in rules_data:
            conn.execute(
                """
                INSERT INTO classification_rules (id, name, pattern_hostname, pattern_vendor, ports, device_type, icon, priority, is_builtin)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    str(uuid.uuid4()),
                    rule["name"],
                    rule.get("pattern_hostname"),
                    rule.get("pattern_vendor"),
                    json.dumps(rule.get("ports", [])),
                    rule["device_type"],
                    rule["icon"],
                    rule.get("priority", 100),
                    True # is_builtin
                ]
            )
        commit()
        print(f"Successfully seeded {len(rules_data)} classification rules.")
    except Exception as e:
        print(f"Error seeding classification rules: {e}")
