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


def _rollup_traffic_chunk(conn, batch_end, hourly_cutoff) -> None:
    if batch_end <= hourly_cutoff:
        return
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
        [batch_end, hourly_cutoff],
    )


def _rollup_wifi_chunk(conn, batch_end, hourly_cutoff) -> None:
    if batch_end <= hourly_cutoff:
        return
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
            avg_rssi = CASE
                WHEN wifi_signal_hourly.avg_rssi IS NULL THEN EXCLUDED.avg_rssi
                WHEN EXCLUDED.avg_rssi IS NULL THEN wifi_signal_hourly.avg_rssi
                ELSE (
                    (wifi_signal_hourly.avg_rssi * wifi_signal_hourly.samples)
                    + (EXCLUDED.avg_rssi * EXCLUDED.samples)
                ) / NULLIF(wifi_signal_hourly.samples + EXCLUDED.samples, 0)
            END,
            band = COALESCE(EXCLUDED.band, wifi_signal_hourly.band),
            mesh_node = COALESCE(EXCLUDED.mesh_node, wifi_signal_hourly.mesh_node),
            source = COALESCE(EXCLUDED.source, wifi_signal_hourly.source),
            samples = wifi_signal_hourly.samples + EXCLUDED.samples
        """,
        [batch_end, hourly_cutoff],
    )


def _delete_in_day_batches(
    conn,
    table: str,
    ts_col: str,
    cutoff,
    commit_fn=None,
    on_progress=None,
    before_delete=None,
) -> int:
    """Delete expired rows in 1-day timestamp chunks atomically to keep DuckDB WAL/memory bounded."""
    row = conn.execute(
        f"SELECT MIN({ts_col}), CAST(? AS TIMESTAMP) FROM {table} WHERE {ts_col} < ?",
        [cutoff, cutoff],
    ).fetchone()
    if not row or row[0] is None:
        return 0

    cursor, end_ts = row[0], row[1]
    total = 0
    while cursor < end_ts:
        batch_end = min(cursor + timedelta(days=1), end_ts)
        conn.execute("BEGIN TRANSACTION")
        try:
            if before_delete is not None:
                before_delete(batch_end)
            batch_del = _delete_count(
                conn,
                f"DELETE FROM {table} WHERE {ts_col} < ?",
                [batch_end],
            )
            conn.execute("COMMIT")
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            raise
        if batch_del > 0:
            total += batch_del
            if on_progress is not None:
                on_progress(table, batch_del)
        cursor = batch_end
    return total


def rollup_and_prune_dns(
    conn_dns,
    dns_days: int,
    now=None,
    commit_each_batch: bool = False,
    on_progress=None,
) -> tuple[int, int, int]:
    """
    Roll expired dns_logs into dns_device_hourly (completed hours within hourly retention),
    delete expired raw dns_logs in 1-day batches, prune old dns_device_hourly rows, and
    remove orphan dns_domains no longer referenced by dns_logs.
    Returns (deleted_raw_logs, deleted_hourly_rows, deleted_orphan_domains).
    """
    if dns_days <= 0:
        return (0, 0, 0)
    with maintenance_lock:
        now = now or utc_now()
        raw_cutoff = _sql_hour_cutoff(conn_dns, now - timedelta(days=dns_days))
        hourly_cutoff = _sql_hour_cutoff(conn_dns, now - timedelta(days=max(HOURLY_DNS_MIN_DAYS, dns_days)))

        min_row = conn_dns.execute(
            "SELECT MIN(timestamp) FROM dns_logs WHERE timestamp < ?",
            [raw_cutoff],
        ).fetchone()
        raw_deleted = 0
        if min_row and min_row[0] is not None:
            cursor = min_row[0]
            while cursor < raw_cutoff:
                batch_end = min(cursor + timedelta(days=1), raw_cutoff)
                conn_dns.execute("BEGIN TRANSACTION")
                try:
                    if batch_end > hourly_cutoff:
                        conn_dns.execute(
                            """
                            INSERT INTO dns_device_hourly (
                                hour, device_id, total_queries, blocked_queries, avg_response_ms,
                                nxdomain_queries, cached_queries
                            )
                            SELECT
                                date_trunc('hour', timestamp) AS hour,
                                COALESCE(device_id, '') AS device_id,
                                COUNT(*) AS total_queries,
                                COUNT(CASE WHEN is_blocked = TRUE THEN 1 END) AS blocked_queries,
                                AVG(response_time) AS avg_response_ms,
                                COUNT(CASE WHEN UPPER(COALESCE(rcode, status, '')) LIKE '%NXDOMAIN%' THEN 1 END) AS nxdomain_queries,
                                COUNT(CASE WHEN cached = TRUE THEN 1 END) AS cached_queries
                            FROM dns_logs
                            WHERE timestamp < ? AND timestamp >= ?
                            GROUP BY COALESCE(device_id, ''), date_trunc('hour', timestamp)
                            ON CONFLICT (device_id, hour) DO UPDATE SET
                                avg_response_ms = CASE
                                    WHEN dns_device_hourly.avg_response_ms IS NULL THEN EXCLUDED.avg_response_ms
                                    WHEN EXCLUDED.avg_response_ms IS NULL THEN dns_device_hourly.avg_response_ms
                                    ELSE (
                                        (dns_device_hourly.avg_response_ms * dns_device_hourly.total_queries)
                                        + (EXCLUDED.avg_response_ms * EXCLUDED.total_queries)
                                    ) / NULLIF(dns_device_hourly.total_queries + EXCLUDED.total_queries, 0)
                                END,
                                total_queries = dns_device_hourly.total_queries + EXCLUDED.total_queries,
                                blocked_queries = dns_device_hourly.blocked_queries + EXCLUDED.blocked_queries,
                                nxdomain_queries = COALESCE(dns_device_hourly.nxdomain_queries, 0) + EXCLUDED.nxdomain_queries,
                                cached_queries = COALESCE(dns_device_hourly.cached_queries, 0) + EXCLUDED.cached_queries
                            """,
                            [batch_end, hourly_cutoff],
                        )
                    batch_del = _delete_count(
                        conn_dns, "DELETE FROM dns_logs WHERE timestamp < ?", [batch_end]
                    )
                    conn_dns.execute("COMMIT")
                except Exception:
                    try:
                        conn_dns.execute("ROLLBACK")
                    except Exception:
                        pass
                    raise
                if batch_del > 0:
                    raw_deleted += batch_del
                    if on_progress is not None:
                        on_progress("dns_logs", batch_del)
                cursor = batch_end

        hourly_deleted = _delete_count(
            conn_dns, "DELETE FROM dns_device_hourly WHERE hour < ?", [hourly_cutoff]
        )
        if hourly_deleted > 0 and on_progress is not None:
            on_progress("dns_device_hourly", hourly_deleted)
        try:
            flow_deleted = _delete_count(
                conn_dns, "DELETE FROM app_flow_usage WHERE hour < ?", [hourly_cutoff]
            )
            if flow_deleted > 0:
                hourly_deleted += flow_deleted
                if on_progress is not None:
                    on_progress("app_flow_usage", flow_deleted)
        except Exception:
            pass
        try:
            cache_deleted = _delete_count(
                conn_dns, "DELETE FROM dns_ip_cache WHERE last_seen < ?", [raw_cutoff]
            )
            if cache_deleted > 0 and on_progress is not None:
                on_progress("dns_ip_cache", cache_deleted)
        except Exception:
            pass
        orphan_domains = 0
        if raw_deleted > 0:
            orphan_domains = _delete_count(
                conn_dns,
                """
                DELETE FROM dns_domains
                WHERE NOT EXISTS (
                    SELECT 1 FROM dns_logs WHERE dns_logs.domain_id = dns_domains.id
                )
                """,
                [],
            )
            if orphan_domains > 0 and on_progress is not None:
                on_progress("dns_domains", orphan_domains)
        return (raw_deleted, hourly_deleted, orphan_domains)


def _estimate_expired_total(conn, cfg: dict[str, int], now) -> int:
    """Fast vectorized count of expired rows across main + DNS DBs for progress %."""
    total = 0
    if cfg["retention_scans_days"] > 0:
        cutoff = now - timedelta(days=cfg["retention_scans_days"])
        total += _delete_count(
            conn,
            "SELECT COUNT(*) FROM scan_results WHERE scan_id IN (SELECT id FROM scans WHERE status NOT IN ('running', 'queued') AND COALESCE(finished_at, created_at) < ?)",
            [cutoff],
        )
        total += _delete_count(
            conn,
            "SELECT COUNT(*) FROM scans WHERE status NOT IN ('running', 'queued') AND COALESCE(finished_at, created_at) < ?",
            [cutoff],
        )
    if cfg["retention_status_history_days"] > 0:
        cutoff = now - timedelta(days=cfg["retention_status_history_days"])
        total += _delete_count(conn, "SELECT COUNT(*) FROM device_status_history WHERE changed_at < ?", [cutoff])
        total += _delete_count(conn, "SELECT COUNT(*) FROM device_upstream_history WHERE changed_at < ?", [cutoff])
    if cfg["retention_history_days"] > 0:
        hourly_cutoff = _sql_hour_cutoff(conn, now - timedelta(days=cfg["retention_history_days"]))
        raw_cutoff = (
            _sql_hour_cutoff(conn, now - timedelta(days=RAW_TELEMETRY_ROLLUP_DAYS))
            if cfg["retention_history_days"] > RAW_TELEMETRY_ROLLUP_DAYS
            else hourly_cutoff
        )
        total += _delete_count(conn, "SELECT COUNT(*) FROM device_traffic_history WHERE timestamp < ?", [raw_cutoff])
        total += _delete_count(conn, "SELECT COUNT(*) FROM wifi_signal_history WHERE timestamp < ?", [raw_cutoff])
        total += _delete_count(conn, "SELECT COUNT(*) FROM device_traffic_hourly WHERE hour < ?", [hourly_cutoff])
        total += _delete_count(conn, "SELECT COUNT(*) FROM wifi_signal_hourly WHERE hour < ?", [hourly_cutoff])
    if cfg["retention_notifications_days"] > 0:
        cutoff = now - timedelta(days=cfg["retention_notifications_days"])
        total += _delete_count(conn, "SELECT COUNT(*) FROM notifications WHERE created_at < ?", [cutoff])

    dns_days = cfg["retention_dns_days"]
    dns_db_path = Path(get_settings().db_path).parent / "dns_logs.duckdb"
    if dns_days > 0 and dns_db_path.exists():
        conn_dns = get_dns_connection()
        try:
            raw_cutoff = _sql_hour_cutoff(conn_dns, now - timedelta(days=dns_days))
            hourly_cutoff = _sql_hour_cutoff(conn_dns, now - timedelta(days=max(HOURLY_DNS_MIN_DAYS, dns_days)))
            total += _delete_count(conn_dns, "SELECT COUNT(*) FROM dns_logs WHERE timestamp < ?", [raw_cutoff])
            total += _delete_count(conn_dns, "SELECT COUNT(*) FROM dns_device_hourly WHERE hour < ?", [hourly_cutoff])
        finally:
            conn_dns.close()
    return total


def run_retention_prune(on_progress=None, on_total=None) -> dict[str, int]:
    """
    Roll up telemetry & DNS logs into hourly buckets and prune expired records
    across scans, status history, telemetry, notifications, and DNS logs in daily batches.
    Runs CHECKPOINT on modified DBs. A retention value of 0 disables pruning
    for that category. Returns deleted row counts per table.
    """
    with maintenance_lock:
        return _run_retention_prune_locked(on_progress=on_progress, on_total=on_total)


def _run_retention_prune_locked(on_progress=None, on_total=None) -> dict[str, int]:
    deleted = {
        "scans": 0,
        "scan_results": 0,
        "device_traffic_history": 0,
        "device_traffic_hourly": 0,
        "device_status_history": 0,
        "device_upstream_history": 0,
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
        if on_total is not None:
            on_total(_estimate_expired_total(conn, cfg, now))

        def _notify(tbl: str, count: int) -> None:
            if count > 0 and on_progress is not None:
                on_progress(tbl, count)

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
            _notify("scan_results", deleted["scan_results"])
            deleted["scans"] = _delete_count(
                conn,
                """
                DELETE FROM scans
                WHERE status NOT IN ('running', 'queued')
                  AND COALESCE(finished_at, created_at) < ?
                """,
                [cutoff],
            )
            _notify("scans", deleted["scans"])

        status_days = cfg["retention_status_history_days"]
        if status_days > 0:
            cutoff = now - timedelta(days=status_days)
            deleted["device_status_history"] = _delete_in_day_batches(
                conn, "device_status_history", "changed_at", cutoff, commit_fn=commit, on_progress=on_progress
            )
            deleted["device_upstream_history"] = _delete_in_day_batches(
                conn, "device_upstream_history", "changed_at", cutoff, commit_fn=commit, on_progress=on_progress
            )

        history_days = cfg["retention_history_days"]
        if history_days > 0:
            hourly_cutoff = _sql_hour_cutoff(conn, now - timedelta(days=history_days))
            do_rollup = history_days > RAW_TELEMETRY_ROLLUP_DAYS
            raw_cutoff = (
                _sql_hour_cutoff(conn, now - timedelta(days=RAW_TELEMETRY_ROLLUP_DAYS))
                if do_rollup
                else hourly_cutoff
            )

            deleted["device_traffic_history"] = _delete_in_day_batches(
                conn,
                "device_traffic_history",
                "timestamp",
                raw_cutoff,
                commit_fn=commit,
                on_progress=on_progress,
                before_delete=(lambda end_ts: _rollup_traffic_chunk(conn, end_ts, hourly_cutoff)) if do_rollup else None,
            )
            deleted["wifi_signal_history"] = _delete_in_day_batches(
                conn,
                "wifi_signal_history",
                "timestamp",
                raw_cutoff,
                commit_fn=commit,
                on_progress=on_progress,
                before_delete=(lambda end_ts: _rollup_wifi_chunk(conn, end_ts, hourly_cutoff)) if do_rollup else None,
            )
            deleted["device_traffic_hourly"] = _delete_count(
                conn, "DELETE FROM device_traffic_hourly WHERE hour < ?", [hourly_cutoff]
            )
            _notify("device_traffic_hourly", deleted["device_traffic_hourly"])
            deleted["wifi_signal_hourly"] = _delete_count(
                conn, "DELETE FROM wifi_signal_hourly WHERE hour < ?", [hourly_cutoff]
            )
            _notify("wifi_signal_hourly", deleted["wifi_signal_hourly"])
            try:
                deleted["service_monitor_history"] = _delete_count(
                    conn, "DELETE FROM service_monitor_history WHERE timestamp < ?", [hourly_cutoff]
                )
            except Exception:
                pass
            try:
                deleted["wan_speedtests"] = _delete_count(
                    conn, "DELETE FROM wan_speedtests WHERE timestamp < ?", [hourly_cutoff]
                )
            except Exception:
                pass

        notif_days = cfg["retention_notifications_days"]
        if notif_days > 0:
            cutoff = now - timedelta(days=notif_days)
            deleted["notifications"] = _delete_count(
                conn, "DELETE FROM notifications WHERE created_at < ?", [cutoff]
            )
            _notify("notifications", deleted["notifications"])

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
            raw_del, hourly_del, domain_del = rollup_and_prune_dns(
                conn_dns,
                dns_days,
                now=now,
                commit_each_batch=True,
                on_progress=on_progress,
            )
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
