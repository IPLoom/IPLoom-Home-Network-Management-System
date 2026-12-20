CREATE TABLE IF NOT EXISTS config (
    key         TEXT PRIMARY KEY,
    value       TEXT,
    updated_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- users
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    hashed_password TEXT NOT NULL,
    full_name TEXT,
    region TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- scans
CREATE TABLE IF NOT EXISTS scans (
    id           TEXT PRIMARY KEY,
    target       TEXT NOT NULL,
    scan_type    TEXT NOT NULL,
    options      TEXT,
    status       TEXT NOT NULL,
    created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    started_at   TIMESTAMP,
    finished_at  TIMESTAMP,
    error_message TEXT
);

-- scan_results
CREATE TABLE IF NOT EXISTS scan_results (
    id          TEXT PRIMARY KEY,
    scan_id     TEXT NOT NULL,
    ip          TEXT NOT NULL,
    mac         TEXT,
    hostname    TEXT,
    open_ports  TEXT,
    os          TEXT,
    first_seen  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_seen   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- devices
CREATE TABLE IF NOT EXISTS devices (
    id            TEXT PRIMARY KEY,
    ip            TEXT NOT NULL,
    mac           TEXT,
    name          TEXT,
    display_name  TEXT,
    device_type   TEXT,
    first_seen    TIMESTAMP,
    last_seen     TIMESTAMP,
    internet_path TEXT,
    vendor        TEXT,
    icon          TEXT,
    is_trusted    BOOLEAN DEFAULT FALSE,
    status TEXT DEFAULT 'unknown',
    missing_count INTEGER DEFAULT 0,
    ip_type       TEXT,
    open_ports    TEXT,
    attributes    TEXT,
    parent_id     TEXT,
    is_blocked    BOOLEAN DEFAULT FALSE,
    has_schedule  BOOLEAN DEFAULT FALSE,
    is_manual_block BOOLEAN DEFAULT FALSE,
    is_scheduled_block BOOLEAN DEFAULT FALSE,
    is_quota_exceeded BOOLEAN DEFAULT FALSE,
    is_manual_unblock BOOLEAN DEFAULT FALSE,
    watch_uptime  BOOLEAN DEFAULT FALSE,
    dns_stats     TEXT,
    brand         TEXT,
    brand_icon    TEXT,
    notes         TEXT,
    tags          TEXT,
    group_id      TEXT
);

-- device_quotas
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
);

CREATE TABLE IF NOT EXISTS device_status_history (
    id TEXT PRIMARY KEY,
    device_id TEXT NOT NULL,
    status TEXT NOT NULL,
    changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- device_upstream_history (transition-only roaming / upstream log)
CREATE TABLE IF NOT EXISTS device_upstream_history (
    id              TEXT PRIMARY KEY,
    device_id       TEXT NOT NULL,
    from_parent_id  TEXT,
    to_parent_id    TEXT,
    connection_type TEXT,
    band            TEXT,
    rssi            INTEGER,
    source          TEXT,
    changed_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- device_ports
CREATE TABLE IF NOT EXISTS device_ports (
    device_id  TEXT NOT NULL,
    port       INTEGER NOT NULL,
    protocol   TEXT NOT NULL,
    service    TEXT,
    banner     TEXT,
    last_seen  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(device_id, port, protocol)
);

-- scan_schedules
CREATE TABLE IF NOT EXISTS scan_schedules (
    id               TEXT PRIMARY KEY,
    name             TEXT NOT NULL,
    scan_type        TEXT NOT NULL,
    target           TEXT NOT NULL,
    interval_seconds INTEGER NOT NULL,
    enabled          BOOLEAN NOT NULL DEFAULT TRUE,
    last_run_at      TIMESTAMP,
    next_run_at      TIMESTAMP
);

-- classification_rules
CREATE TABLE IF NOT EXISTS classification_rules (
    id               TEXT PRIMARY KEY,
    name             TEXT NOT NULL,
    pattern_hostname TEXT,
    pattern_vendor   TEXT,
    ports            TEXT, -- Store as JSON array string
    device_type      TEXT NOT NULL,
    icon             TEXT NOT NULL,
    priority         INTEGER NOT NULL DEFAULT 100,
    is_builtin       BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- device_traffic_history
CREATE TABLE IF NOT EXISTS device_traffic_history (
    id          TEXT PRIMARY KEY,
    device_id   TEXT NOT NULL,
    timestamp   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    rx_bytes    BIGINT NOT NULL DEFAULT 0,
    tx_bytes    BIGINT NOT NULL DEFAULT 0,
    down_rate   BIGINT DEFAULT 0, -- Bytes since last sync / check 
    up_rate     BIGINT DEFAULT 0
);

-- device_block_schedules
CREATE TABLE IF NOT EXISTS device_block_schedules (
    id               TEXT PRIMARY KEY,
    device_id        TEXT NOT NULL,
    name             TEXT,
    start_time       TEXT NOT NULL, -- HH:MM (Local Time)
    end_time         TEXT NOT NULL, -- HH:MM (Local Time)
    days             TEXT NOT NULL, -- "0,1,2,3,4,5,6" (0=Monday)
    enabled          BOOLEAN DEFAULT TRUE,
    created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- device_discovery_sources
CREATE TABLE IF NOT EXISTS device_discovery_sources (
    device_id    TEXT NOT NULL,
    source       TEXT NOT NULL, -- 'openwrt', 'adguard', 'deco', 'ping_scan', 'arp'
    last_seen    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    status       TEXT NOT NULL DEFAULT 'online', -- 'online' / 'offline'
    attributes   TEXT, -- Source-specific properties stored as JSON (e.g., RSSI, band, leases, query counts)
    PRIMARY KEY (device_id, source)
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_history_device_id ON device_status_history(device_id);
CREATE INDEX IF NOT EXISTS idx_history_changed_at ON device_status_history(changed_at);
CREATE INDEX IF NOT EXISTS idx_traffic_device_id ON device_traffic_history(device_id);
CREATE INDEX IF NOT EXISTS idx_traffic_timestamp ON device_traffic_history(timestamp);
CREATE INDEX IF NOT EXISTS idx_scan_results_scan_id ON scan_results(scan_id);
CREATE INDEX IF NOT EXISTS idx_scan_results_mac ON scan_results(mac);
CREATE INDEX IF NOT EXISTS idx_scan_results_ip ON scan_results(ip);
CREATE INDEX IF NOT EXISTS idx_devices_last_seen ON devices(last_seen);
CREATE INDEX IF NOT EXISTS idx_scans_finished_at ON scans(finished_at);
CREATE INDEX IF NOT EXISTS idx_block_schedules_device_id ON device_block_schedules(device_id);

-- vpn_nodes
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
);

-- integrations
CREATE TABLE IF NOT EXISTS integrations (
    name        TEXT PRIMARY KEY,
    config      TEXT,
    updated_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- wifi_signal_history
CREATE TABLE IF NOT EXISTS wifi_signal_history (
    id          TEXT PRIMARY KEY,
    device_id   TEXT NOT NULL,
    rssi        INTEGER,
    band        TEXT,
    mesh_node   TEXT,
    source      TEXT DEFAULT 'deco',
    timestamp   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Hourly rollup tables
CREATE TABLE IF NOT EXISTS device_traffic_hourly (
    hour        TIMESTAMP NOT NULL,
    device_id   TEXT NOT NULL,
    rx_bytes    BIGINT NOT NULL DEFAULT 0,
    tx_bytes    BIGINT NOT NULL DEFAULT 0,
    down_rate   BIGINT NOT NULL DEFAULT 0,
    up_rate     BIGINT NOT NULL DEFAULT 0,
    samples     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (device_id, hour)
);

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
);

-- notifications
CREATE TABLE IF NOT EXISTS notifications (
    id          TEXT PRIMARY KEY,
    type        TEXT NOT NULL,
    task_type   TEXT,
    event_type  TEXT,
    message     TEXT NOT NULL,
    level       TEXT NOT NULL,
    target      TEXT,
    details     JSON,
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    read_at     TIMESTAMP
);

-- custom_assets
CREATE TABLE IF NOT EXISTS custom_assets (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    type        TEXT NOT NULL, -- 'brand' or 'device'
    path        TEXT NOT NULL,
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ssh_keys: reusable private keys (+ optional OpenSSH certificate); secrets Fernet-encrypted
CREATE TABLE IF NOT EXISTS ssh_keys (
    id              TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    key_type        TEXT,
    fingerprint     TEXT,
    private_key_enc TEXT NOT NULL,
    passphrase_enc  TEXT,
    certificate     TEXT,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ssh_profiles: optional saved per-host SSH credentials
CREATE TABLE IF NOT EXISTS ssh_profiles (
    id           TEXT PRIMARY KEY,
    ip           TEXT NOT NULL,
    port         INTEGER NOT NULL DEFAULT 22,
    username     TEXT NOT NULL,
    auth_type    TEXT NOT NULL, -- 'password' or 'key'
    password_enc TEXT,
    key_id       TEXT,
    created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (ip, port)
);

-- ssh_snippets: user-saved quick shell commands for the SSH workspace
CREATE TABLE IF NOT EXISTS ssh_snippets (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    command     TEXT NOT NULL,
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- alert_channels: outbound notification channels (webhook, ntfy, discord, telegram)
CREATE TABLE IF NOT EXISTS alert_channels (
    id               TEXT PRIMARY KEY,
    name             TEXT NOT NULL,
    channel_type     TEXT NOT NULL, -- 'webhook', 'ntfy', 'discord', 'telegram'
    config           TEXT NOT NULL, -- JSON (url, token, chat_id, topic, secret, etc.)
    events           TEXT NOT NULL, -- JSON list of subscribed event types
    cooldown_seconds INTEGER NOT NULL DEFAULT 300,
    enabled          BOOLEAN NOT NULL DEFAULT TRUE,
    created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- wan_health_history: gateway & external WAN latency / reachability / public IP samples
CREATE TABLE IF NOT EXISTS wan_health_history (
    timestamp       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    target          TEXT NOT NULL,
    target_type     TEXT NOT NULL, -- 'gateway' or 'wan'
    reachable       BOOLEAN NOT NULL DEFAULT FALSE,
    latency_ms      DOUBLE,
    packet_loss_pct DOUBLE DEFAULT 0,
    public_ip       TEXT
);

-- device_groups: household people or logical device groups
CREATE TABLE IF NOT EXISTS device_groups (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    kind        TEXT NOT NULL DEFAULT 'group', -- 'group' or 'person'
    icon        TEXT,
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- group_block_schedules: shared access schedules applied to all devices in a group
CREATE TABLE IF NOT EXISTS group_block_schedules (
    id          TEXT PRIMARY KEY,
    group_id    TEXT NOT NULL,
    name        TEXT,
    start_time  TEXT NOT NULL,
    end_time    TEXT NOT NULL,
    days        TEXT NOT NULL,
    enabled     BOOLEAN DEFAULT TRUE,
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- group_quotas: shared data caps summed across all devices in a group
CREATE TABLE IF NOT EXISTS group_quotas (
    id            TEXT PRIMARY KEY,
    group_id      TEXT NOT NULL UNIQUE,
    limit_bytes   BIGINT NOT NULL,
    period_hours  INTEGER NOT NULL DEFAULT 24,
    current_usage BIGINT DEFAULT 0,
    last_reset_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_exceeded   BOOLEAN DEFAULT FALSE,
    enabled       BOOLEAN DEFAULT TRUE
);

-- service_monitors: homelab HTTP/TCP/TLS uptime & certificate monitors
CREATE TABLE IF NOT EXISTS service_monitors (
    id               TEXT PRIMARY KEY,
    device_id        TEXT,
    name             TEXT NOT NULL,
    kind             TEXT NOT NULL, -- 'http', 'tcp', 'tls'
    target           TEXT NOT NULL,
    interval_seconds INTEGER NOT NULL DEFAULT 60,
    expected_status  INTEGER DEFAULT 200,
    enabled          BOOLEAN NOT NULL DEFAULT TRUE,
    created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS service_monitor_history (
    timestamp      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    monitor_id     TEXT NOT NULL,
    up             BOOLEAN NOT NULL DEFAULT FALSE,
    latency_ms     DOUBLE,
    status_code    INTEGER,
    cert_days_left INTEGER,
    error          TEXT
);

-- wan_speedtests: scheduled/manual WAN throughput & bufferbloat history
CREATE TABLE IF NOT EXISTS wan_speedtests (
    id          TEXT PRIMARY KEY,
    timestamp   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    down_mbps   DOUBLE,
    up_mbps     DOUBLE,
    idle_ms     DOUBLE,
    loaded_ms   DOUBLE,
    jitter_ms   DOUBLE
);

-- wol_schedules: scheduled Wake-on-LAN jobs
CREATE TABLE IF NOT EXISTS wol_schedules (
    id          TEXT PRIMARY KEY,
    device_id   TEXT,
    name        TEXT NOT NULL,
    mac         TEXT NOT NULL,
    broadcast   TEXT NOT NULL DEFAULT '255.255.255.255',
    port        INTEGER NOT NULL DEFAULT 9,
    time_hhmm   TEXT NOT NULL,
    days        TEXT NOT NULL,
    enabled     BOOLEAN NOT NULL DEFAULT TRUE,
    last_run_at TIMESTAMP,
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Additional indexes (idx_devices_mac_unique & idx_vpn_nodes_device_id are created in migrate_db() after legacy upgrade/dedup)
CREATE INDEX IF NOT EXISTS idx_traffic_hourly_hour ON device_traffic_hourly(hour);
CREATE INDEX IF NOT EXISTS idx_wifi_hourly_hour ON wifi_signal_hourly(hour);
CREATE INDEX IF NOT EXISTS idx_wifi_signal_device_id ON wifi_signal_history(device_id);
CREATE INDEX IF NOT EXISTS idx_wifi_signal_timestamp ON wifi_signal_history(timestamp);
CREATE INDEX IF NOT EXISTS idx_notifications_created_at ON notifications(created_at);
CREATE INDEX IF NOT EXISTS idx_notifications_read_at ON notifications(read_at);
CREATE INDEX IF NOT EXISTS idx_upstream_history_device_id ON device_upstream_history(device_id);
CREATE INDEX IF NOT EXISTS idx_upstream_history_changed_at ON device_upstream_history(changed_at);
CREATE INDEX IF NOT EXISTS idx_wan_health_timestamp ON wan_health_history(timestamp);
CREATE INDEX IF NOT EXISTS idx_wan_health_target_type ON wan_health_history(target_type);
CREATE INDEX IF NOT EXISTS idx_service_monitor_history_mid ON service_monitor_history(monitor_id);
CREATE INDEX IF NOT EXISTS idx_service_monitor_history_ts ON service_monitor_history(timestamp);
CREATE INDEX IF NOT EXISTS idx_wan_speedtests_ts ON wan_speedtests(timestamp);
