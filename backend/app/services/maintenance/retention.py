import logging
from datetime import timedelta
from pathlib import Path

from app.core.config import get_settings
from app.core.date_utils import now as utc_now
from app.core.db import commit, get_connection, get_db_lock
from app.core.dns_db import commit_dns, get_dns_connection, get_dns_db_lock
from app.services.maintenance.locks import maintenance_lock

logger = logging.getLogger(__name__)

RETENTION_DEFAULTS: dict[str, int] = {
    "retention_scans_days": 30,
    "retention_status_history_days": 90,
    "retention_history_days": 30,
    "retention_dns_days": 10,
    "retention_notifications_days": 30,
}

# Raw telemetry older than this (when retention_history_days > RAW_TELEMETRY_ROLLUP_DAYS)
# is rolled into hourly buckets before raw deletion.
RAW_TELEMETRY_ROLLUP_DAYS = 7
# Minimum retention for hourly DNS rollups even when raw dns_logs are pruned earlier.
HOURLY_DNS_MIN_DAYS = 90


def _parse_days(raw: str | None, default: int) -> int:
    if raw is None or str(raw).strip() == "":
        return default
    try:
        return max(0, int(str(raw).strip()))
    except (ValueError, TypeError):
        return default


def get_retention_config(conn) -> dict[str, int]:
    """Read the 5 retention settings (days; 0 = keep forever) from config."""
    keys = list(RETENTION_DEFAULTS.keys())
    placeholders = ", ".join(["?"] * len(keys))
    rows = conn.execute(
        f"SELECT key, value FROM config WHERE key IN ({placeholders})",
        keys,
    ).fetchall()
    stored = {r[0]: r[1] for r in rows}
    return {k: _parse_days(stored.get(k), default) for k, default in RETENTION_DEFAULTS.items()}


def get_retention_days(conn, key: str) -> int:
    default = RETENTION_DEFAULTS[key]
    row = conn.execute("SELECT value FROM config WHERE key = ?", [key]).fetchone()
    return _parse_days(row[0] if row else None, default)


def _delete_count(conn, sql: str, params: list) -> int:
    row = conn.execute(sql, params).fetchone()
    return int(row[0]) if row and row[0] is not None else 0


def _sql_hour_cutoff(conn, dt) -> object:
    """Truncate cutoff inside DuckDB so it always aligns with date_trunc('hour', timestamp)."""
    return conn.execute("SELECT date_trunc('hour', CAST(? AS TIMESTAMP))", [dt]).fetchone()[0]


def _rollup_telemetry_hourly(conn, raw_cutoff, hourly_cutoff) -> None:
    conn.execute(
        """
        INSERT INTO device_traffic_hourly (hour, device_id, rx_bytes, tx_bytes, down_rate, up_rate, samples)
        SELECT
            date_trunc('hour', timestamp) AS hour,
            device_id,
            MAX(rx_bytes) AS rx_bytes,
            MAX(tx_bytes) AS tx_bytes,
            COALESCE(SUM(down_rate), 0) AS down_rate,
            COALESCE(SUM(up_rate), 0) AS up_rate,
            COUNT(*) AS samples
        FROM device_traffic_history
        WHERE timestamp < ? AND timestamp >= ?
        GROUP BY device_id, date_trunc('hour', timestamp)
        ON CONFLICT (device_id, hour) DO UPDATE SET
            rx_bytes = GREATEST(device_traffic_hourly.rx_bytes, EXCLUDED.rx_bytes),
            tx_bytes = GREATEST(device_traffic_hourly.tx_bytes, EXCLUDED.tx_bytes),
            down_rate = device_traffic_hourly.down_rate + EXCLUDED.down_rate,
            up_rate = device_traffic_hourly.up_rate + EXCLUDED.up_rate,
            samples = device_traffic_hourly.samples + EXCLUDED.samples
        """,
        [raw_cutoff, hourly_cutoff],
    )
    conn.execute(
        """
        INSERT INTO wifi_signal_hourly (hour, device_id, min_rssi, avg_rssi, max_rssi, band, mesh_node, source, samples)
        SELECT
            date_trunc('hour', timestamp) AS hour,
            device_id,
            MIN(rssi) AS min_rssi,
            AVG(rssi) AS avg_rssi,
            MAX(rssi) AS max_rssi,
            ANY_VALUE(band) AS band,
            ANY_VALUE(mesh_node) AS mesh_node,
            ANY_VALUE(source) AS source,
            COUNT(*) AS samples
        FROM wifi_signal_history
        WHERE timestamp < ? AND timestamp >= ?
        GROUP BY device_id, date_trunc('hour', timestamp)
        ON CONFLICT (device_id, hour) DO UPDATE SET
            min_rssi = LEAST(wifi_signal_hourly.min_rssi, EXCLUDED.min_rssi),
            max_rssi = GREATEST(wifi_signal_hourly.max_rssi, EXCLUDED.max_rssi),
            avg_rssi = (
                (COALESCE(wifi_signal_hourly.avg_rssi, 0) * wifi_signal_hourly.samples)
                + (COALESCE(EXCLUDED.avg_rssi, 0) * EXCLUDED.samples)
            ) / NULLIF(wifi_signal_hourly.samples + EXCLUDED.samples, 0),
            band = COALESCE(EXCLUDED.band, wifi_signal_hourly.band),
            mesh_node = COALESCE(EXCLUDED.mesh_node, wifi_signal_hourly.mesh_node),
            source = COALESCE(EXCLUDED.source, wifi_signal_hourly.source),
            samples = wifi_signal_hourly.samples + EXCLUDED.samples
        """,
        [raw_cutoff, hourly_cutoff],
    )


def rollup_and_prune_dns(conn_dns, dns_days: int, now=None) -> tuple[int, int, int]:
    """
    Roll expired dns_logs into dns_device_hourly (completed hours within hourly retention),
    delete expired raw dns_logs, prune old dns_device_hourly rows, and remove orphan
    dns_domains no longer referenced by dns_logs.
    Returns (deleted_raw_logs, deleted_hourly_rows, deleted_orphan_domains).
    """
    if dns_days <= 0:
        return (0, 0, 0)
    with maintenance_lock:
        now = now or utc_now()
        raw_cutoff = _sql_hour_cutoff(conn_dns, now - timedelta(days=dns_days))
        hourly_cutoff = _sql_hour_cutoff(conn_dns, now - timedelta(days=max(HOURLY_DNS_MIN_DAYS, dns_days)))

        conn_dns.execute(
            """
            INSERT INTO dns_device_hourly (hour, device_id, total_queries, blocked_queries, avg_response_ms)
            SELECT
                date_trunc('hour', timestamp) AS hour,
                COALESCE(device_id, '') AS device_id,
                COUNT(*) AS total_queries,
                COUNT(CASE WHEN is_blocked = TRUE THEN 1 END) AS blocked_queries,
                AVG(response_time) AS avg_response_ms
            FROM dns_logs
            WHERE timestamp < ? AND timestamp >= ?
            GROUP BY COALESCE(device_id, ''), date_trunc('hour', timestamp)
            ON CONFLICT (device_id, hour) DO UPDATE SET
                avg_response_ms = (
                    (COALESCE(dns_device_hourly.avg_response_ms, 0) * dns_device_hourly.total_queries)
                    + (COALESCE(EXCLUDED.avg_response_ms, 0) * EXCLUDED.total_queries)
                ) / NULLIF(dns_device_hourly.total_queries + EXCLUDED.total_queries, 0),
                total_queries = dns_device_hourly.total_queries + EXCLUDED.total_queries,
                blocked_queries = dns_device_hourly.blocked_queries + EXCLUDED.blocked_queries
            """,
            [raw_cutoff, hourly_cutoff],
        )
        raw_deleted = _delete_count(conn_dns, "DELETE FROM dns_logs WHERE timestamp < ?", [raw_cutoff])
        hourly_deleted = _delete_count(
            conn_dns, "DELETE FROM dns_device_hourly WHERE hour < ?", [hourly_cutoff]
        )
        orphan_domains = 0
        if raw_deleted > 0:
            orphan_domains = _delete_count(
                conn_dns,
                "DELETE FROM dns_domains WHERE id NOT IN (SELECT DISTINCT domain_id FROM dns_logs WHERE domain_id IS NOT NULL)",
                [],
            )
        return (raw_deleted, hourly_deleted, orphan_domains)


def run_retention_prune() -> dict[str, int]:
    """
    Roll up telemetry & DNS logs into hourly buckets and prune expired records
    across scans, status history, telemetry, notifications, and DNS logs.
    Runs CHECKPOINT on modified DBs. A retention value of 0 disables pruning
    for that category. Returns deleted row counts per table.
    """
    with maintenance_lock:
        return _run_retention_prune_locked()


def _run_retention_prune_locked() -> dict[str, int]:
    deleted = {
        "scans": 0,
        "scan_results": 0,
        "device_traffic_history": 0,
        "device_traffic_hourly": 0,
        "device_status_history": 0,
        "wifi_signal_history": 0,
        "wifi_signal_hourly": 0,
        "notifications": 0,
        "dns_logs": 0,
        "dns_device_hourly": 0,
        "dns_domains": 0,
    }
    now = utc_now()

    conn = get_connection()
    try:
        cfg = get_retention_config(conn)

        scans_days = cfg["retention_scans_days"]
        if scans_days > 0:
            cutoff = now - timedelta(days=scans_days)
            deleted["scan_results"] = _delete_count(
                conn,
                """
                DELETE FROM scan_results
                WHERE scan_id IN (
                    SELECT id FROM scans
                    WHERE status NOT IN ('running', 'queued')
                      AND COALESCE(finished_at, created_at) < ?
                )
                """,
                [cutoff],
            )
            deleted["scans"] = _delete_count(
                conn,
                """
                DELETE FROM scans
                WHERE status NOT IN ('running', 'queued')
                  AND COALESCE(finished_at, created_at) < ?
                """,
                [cutoff],
            )

        status_days = cfg["retention_status_history_days"]
        if status_days > 0:
            cutoff = now - timedelta(days=status_days)
            deleted["device_status_history"] = _delete_count(
                conn, "DELETE FROM device_status_history WHERE changed_at < ?", [cutoff]
            )

        history_days = cfg["retention_history_days"]
        if history_days > 0:
            hourly_cutoff = _sql_hour_cutoff(conn, now - timedelta(days=history_days))
            if history_days > RAW_TELEMETRY_ROLLUP_DAYS:
                raw_cutoff = _sql_hour_cutoff(conn, now - timedelta(days=RAW_TELEMETRY_ROLLUP_DAYS))
                _rollup_telemetry_hourly(conn, raw_cutoff, hourly_cutoff)
            else:
                raw_cutoff = hourly_cutoff

            deleted["device_traffic_history"] = _delete_count(
                conn, "DELETE FROM device_traffic_history WHERE timestamp < ?", [raw_cutoff]
            )
            deleted["wifi_signal_history"] = _delete_count(
                conn, "DELETE FROM wifi_signal_history WHERE timestamp < ?", [raw_cutoff]
            )
            deleted["device_traffic_hourly"] = _delete_count(
                conn, "DELETE FROM device_traffic_hourly WHERE hour < ?", [hourly_cutoff]
            )
            deleted["wifi_signal_hourly"] = _delete_count(
                conn, "DELETE FROM wifi_signal_hourly WHERE hour < ?", [hourly_cutoff]
            )

        notif_days = cfg["retention_notifications_days"]
        if notif_days > 0:
            cutoff = now - timedelta(days=notif_days)
            deleted["notifications"] = _delete_count(
                conn, "DELETE FROM notifications WHERE created_at < ?", [cutoff]
            )

        main_deleted = sum(
            v for k, v in deleted.items() if k not in ("dns_logs", "dns_device_hourly", "dns_domains")
        )
        if main_deleted > 0:
            commit()
    finally:
        conn.close()

    if main_deleted > 0:
        with get_db_lock():
            ckpt_conn = get_connection()
            try:
                ckpt_conn.execute("CHECKPOINT")
            finally:
                ckpt_conn.close()

    dns_days = cfg["retention_dns_days"]
    dns_db_path = Path(get_settings().db_path).parent / "dns_logs.duckdb"
    if dns_days > 0 and dns_db_path.exists():
        conn_dns = get_dns_connection()
        try:
            raw_del, hourly_del, domain_del = rollup_and_prune_dns(conn_dns, dns_days, now=now)
            deleted["dns_logs"] = raw_del
            deleted["dns_device_hourly"] = hourly_del
            deleted["dns_domains"] = domain_del
            if raw_del > 0 or hourly_del > 0 or domain_del > 0:
                commit_dns()
        except Exception as e:
            logger.error(f"Error pruning DNS logs: {e}")
        finally:
            conn_dns.close()

        if deleted["dns_logs"] > 0 or deleted["dns_device_hourly"] > 0 or deleted["dns_domains"] > 0:
            try:
                with get_dns_db_lock():
                    ckpt_dns = get_dns_connection()
                    try:
                        ckpt_dns.execute("CHECKPOINT")
                    finally:
                        ckpt_dns.close()
            except Exception as e:
                logger.error(f"Error checkpointing DNS DB after prune: {e}")

    total = sum(deleted.values())
    if total > 0:
        logger.info(f"Retention prune removed {total} rows: {deleted}")
    return deleted
