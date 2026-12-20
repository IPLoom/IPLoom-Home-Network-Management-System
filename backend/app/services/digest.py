"""Scheduled Daily / Weekly Network Digest builder and dispatcher."""

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from app.core.date_utils import get_system_now, now as utc_now
from app.core.db import get_connection, commit

logger = logging.getLogger(__name__)

_DEFAULT_DIGEST_CONFIG: Dict[str, Any] = {
    "enabled": False,
    "frequency": "daily",  # "daily" | "weekly"
    "hour": 8,             # 0..23 local time
    "day_of_week": 0,      # 0=Monday .. 6=Sunday (weekly only)
    "last_sent_at": None,
}


def get_digest_config() -> Dict[str, Any]:
    conn = get_connection()
    try:
        row = conn.execute("SELECT value FROM config WHERE key = 'network_digest_config'").fetchone()
        if row and row[0]:
            stored = json.loads(row[0])
            return {**_DEFAULT_DIGEST_CONFIG, **stored}
    except Exception:
        pass
    finally:
        conn.close()
    return dict(_DEFAULT_DIGEST_CONFIG)


def save_digest_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    existing = get_digest_config()
    freq = str(cfg.get("frequency", existing["frequency"])).lower()
    if freq not in ("daily", "weekly"):
        freq = "daily"
    merged = {
        "enabled": bool(cfg.get("enabled", existing["enabled"])),
        "frequency": freq,
        "hour": max(0, min(23, int(cfg.get("hour", existing["hour"])))),
        "day_of_week": max(0, min(6, int(cfg.get("day_of_week", existing["day_of_week"])))),
        "last_sent_at": cfg.get("last_sent_at", existing.get("last_sent_at")),
    }
    conn = get_connection()
    try:
        conn.execute(
            "INSERT OR REPLACE INTO config (key, value, updated_at) VALUES ('network_digest_config', ?, CURRENT_TIMESTAMP)",
            [json.dumps(merged)],
        )
        commit(conn)
    finally:
        conn.close()
    return merged


def _fmt_bytes(num: int) -> str:
    n = float(num or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024.0:
            return f"{n:.1f} {unit}"
        n /= 1024.0
    return f"{n:.1f} PB"


def build_network_digest(period_hours: int = 24) -> Dict[str, Any]:
    """Build a bounded human-readable and machine-structured network digest."""
    now_dt = utc_now()
    since_dt = now_dt - timedelta(hours=max(1, period_hours))
    label = "Daily" if period_hours <= 24 else "Weekly"

    conn = get_connection()
    try:
        # Stale threshold
        stale_days = 20
        try:
            s_row = conn.execute("SELECT value FROM config WHERE key = 'stale_device_days'").fetchone()
            if s_row and s_row[0] is not None and str(s_row[0]).strip() != "":
                stale_days = max(0, int(str(s_row[0]).strip()))
        except Exception:
            pass
        stale_cutoff = now_dt - timedelta(days=stale_days) if stale_days > 0 else None

        dev_row = conn.execute("""
            SELECT
                COUNT(*),
                COUNT(*) FILTER (WHERE status = 'online'),
                COUNT(*) FILTER (WHERE status = 'offline'),
                COUNT(*) FILTER (WHERE is_trusted = FALSE),
                COUNT(*) FILTER (WHERE first_seen >= ?),
                CASE
                    WHEN ? IS NULL THEN 0
                    ELSE COUNT(*) FILTER (WHERE status = 'offline' AND last_seen IS NOT NULL AND last_seen <= ?)
                END
            FROM devices
        """, [since_dt, stale_cutoff, stale_cutoff]).fetchone()

        devices_summary = {
            "total": int(dev_row[0] or 0),
            "online": int(dev_row[1] or 0),
            "offline": int(dev_row[2] or 0),
            "untrusted": int(dev_row[3] or 0),
            "new_in_period": int(dev_row[4] or 0),
            "stale_count": int(dev_row[5] or 0),
            "stale_days": stale_days,
        }

        # WAN uptime & latency
        wan_row = conn.execute("""
            SELECT
                COUNT(*),
                COUNT(*) FILTER (WHERE reachable = TRUE),
                AVG(latency_ms) FILTER (WHERE reachable = TRUE)
            FROM wan_health_history
            WHERE target_type = 'wan' AND timestamp >= ?
        """, [since_dt]).fetchone()
        wan_samples = int(wan_row[0] or 0)
        wan_up = int(wan_row[1] or 0)
        wan_summary = {
            "samples": wan_samples,
            "uptime_pct": round((wan_up / wan_samples) * 100.0, 2) if wan_samples > 0 else None,
            "avg_latency_ms": round(float(wan_row[2]), 1) if wan_row[2] is not None else None,
        }

        # Top 3 traffic devices in period
        top_traffic_rows = conn.execute("""
            SELECT d.id, COALESCE(d.display_name, d.name, d.ip) AS label,
                   SUM(COALESCE(h.rx_bytes, 0) + COALESCE(h.tx_bytes, 0)) AS total_bytes
            FROM device_traffic_history h
            JOIN devices d ON d.id = h.device_id
            WHERE h.timestamp >= ?
            GROUP BY d.id, label
            ORDER BY total_bytes DESC
            LIMIT 3
        """, [since_dt]).fetchall()
        top_traffic = [
            {"id": r[0], "name": r[1], "bytes": int(r[2] or 0)}
            for r in top_traffic_rows
            if (r[2] or 0) > 0
        ]

        # Port drift count in period
        drift_row = conn.execute(
            "SELECT COUNT(*) FROM notifications WHERE event_type = 'port_drift' AND created_at >= ?",
            [since_dt],
        ).fetchone()
        port_drift_count = int(drift_row[0] or 0)
    finally:
        conn.close()

    # Optional DNS summary (only if dns_logs.duckdb is initialized)
    dns_summary = {"total_queries": 0, "blocked_queries": 0, "block_pct": 0.0}
    try:
        from app.core.dns_db import get_dns_connection, is_dns_connection_open
        if is_dns_connection_open():
            c_dns = get_dns_connection()
            try:
                d_row = c_dns.execute("""
                    SELECT COUNT(*), COUNT(*) FILTER (WHERE is_blocked = TRUE)
                    FROM dns_logs
                    WHERE timestamp >= ?
                """, [since_dt]).fetchone()
                tot_q = int(d_row[0] or 0)
                blk_q = int(d_row[1] or 0)
                dns_summary = {
                    "total_queries": tot_q,
                    "blocked_queries": blk_q,
                    "block_pct": round((blk_q / tot_q) * 100.0, 1) if tot_q > 0 else 0.0,
                }
            finally:
                c_dns.close()
    except Exception:
        pass

    lines = [
        f"Devices: {devices_summary['online']}/{devices_summary['total']} online · {devices_summary['new_in_period']} new · {devices_summary['stale_count']} stale",
    ]
    if wan_summary["uptime_pct"] is not None:
        lines.append(f"WAN: {wan_summary['uptime_pct']}% uptime · avg {wan_summary['avg_latency_ms']} ms")
    if dns_summary["total_queries"] > 0:
        lines.append(f"DNS: {dns_summary['total_queries']} queries · {dns_summary['block_pct']}% blocked")
    if top_traffic:
        top_str = ", ".join(f"{t['name']} ({_fmt_bytes(t['bytes'])})" for t in top_traffic)
        lines.append(f"Top traffic: {top_str}")
    if port_drift_count > 0:
        lines.append(f"Security: {port_drift_count} port-drift event(s)")

    details = {
        "period_hours": period_hours,
        "generated_at": now_dt.isoformat(),
        "devices": devices_summary,
        "wan": wan_summary,
        "dns": dns_summary,
        "top_traffic": top_traffic,
        "port_drift_count": port_drift_count,
    }
    return {
        "title": f"IPLoom {label} Network Digest",
        "message": "\n".join(lines),
        "severity": "WARNING" if port_drift_count > 0 else "INFO",
        "details": details,
    }


async def send_network_digest(period_hours: Optional[int] = None) -> Dict[str, Any]:
    """Build and dispatch a network_digest alert to all subscribed channels."""
    cfg = await asyncio.to_thread(get_digest_config)
    hours = period_hours if period_hours is not None else (168 if cfg.get("frequency") == "weekly" else 24)
    digest = await asyncio.to_thread(build_network_digest, hours)

    from app.services.alerting import dispatch_alert
    sent = await dispatch_alert(
        event_type="network_digest",
        title=digest["title"],
        message=digest["message"],
        target="iploom",
        severity=digest["severity"],
        details=digest["details"],
    )
    await asyncio.to_thread(save_digest_config, {**cfg, "last_sent_at": utc_now().isoformat()})
    return {"sent_channels": sent, "digest": digest}


def should_send_scheduled_digest(cfg: Dict[str, Any], now_local: Optional[datetime] = None) -> bool:
    """Return True if the scheduled digest is due now and hasn't already been sent for this window."""
    if not cfg.get("enabled"):
        return False
    current = now_local or get_system_now()
    if current.hour != int(cfg.get("hour", 8)):
        return False
    freq = cfg.get("frequency", "daily")
    if freq == "weekly" and current.weekday() != int(cfg.get("day_of_week", 0)):
        return False

    last_raw = cfg.get("last_sent_at")
    if last_raw:
        try:
            last_dt = datetime.fromisoformat(str(last_raw).replace("Z", "+00:00"))
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=timezone.utc)
            last_local = last_dt.astimezone(current.tzinfo) if current.tzinfo else last_dt
            if last_local.date() == current.date():
                return False
        except Exception:
            pass
    return True
