"""Official mcp v2 (MCPServer) read-only Streamable HTTP server for IPLoom."""

import asyncio
import json
import logging
from datetime import timedelta
from typing import Any, Dict, List, Optional

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from app.core.api_keys import is_mcp_enabled, verify_api_key
from app.core.date_utils import now as utc_now
from app.core.db import get_connection
from app.core.dns_db import get_dns_connection

logger = logging.getLogger(__name__)

mcp_server = MCPServer(
    name="iploom",
    version="1.0.0",
    instructions=(
        "IPLoom read-only home network monitoring server. "
        "Query devices, connectivity status, offline grace queue, WAN health/speedtests, "
        "service monitors, traffic/DNS summaries, security score, and scans. "
        "No write actions, SSH, or secrets are exposed."
    ),
)


@mcp_server.tool()
def get_network_overview() -> Dict[str, Any]:
    """Return high-level network snapshot: device counts, trust summary, pending offline queue, and latest WAN status."""
    from app.services.devices import get_pending_offline

    conn = get_connection()
    try:
        counts = conn.execute(
            """
            SELECT
                COUNT(*),
                COUNT(*) FILTER (WHERE status = 'online'),
                COUNT(*) FILTER (WHERE status = 'offline'),
                COUNT(*) FILTER (WHERE is_trusted = TRUE),
                COUNT(*) FILTER (WHERE is_trusted = FALSE AND status = 'online')
            FROM devices
            """
        ).fetchone()
        latest_wan = conn.execute(
            """
            SELECT target, reachable, latency_ms, packet_loss_pct, public_ip, timestamp
            FROM wan_health_history
            WHERE target_type = 'wan'
            ORDER BY timestamp DESC LIMIT 1
            """
        ).fetchone()
        return {
            "devices": {
                "total": counts[0] or 0,
                "online": counts[1] or 0,
                "offline": counts[2] or 0,
                "trusted": counts[3] or 0,
                "untrusted_online": counts[4] or 0,
            },
            "pending_offline_count": len(get_pending_offline()),
            "wan": {
                "target": latest_wan[0],
                "reachable": bool(latest_wan[1]),
                "latency_ms": latest_wan[2],
                "packet_loss_pct": latest_wan[3],
                "public_ip": latest_wan[4],
                "timestamp": latest_wan[5].isoformat() if latest_wan[5] else None,
            } if latest_wan else None,
        }
    finally:
        conn.close()


@mcp_server.tool()
def list_devices(
    status: Optional[str] = None,
    device_type: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 50,
) -> Dict[str, Any]:
    """List discovered network devices with optional filters (status: 'online'|'offline', device_type, search)."""
    safe_limit = max(1, min(200, int(limit)))
    clauses = ["1=1"]
    params: List[Any] = []
    if status in ("online", "offline"):
        clauses.append("status = ?")
        params.append(status)
    if device_type:
        clauses.append("device_type = ?")
        params.append(device_type)
    if search:
        like = f"%{search.strip()}%"
        clauses.append("(display_name ILIKE ? OR name ILIKE ? OR ip ILIKE ? OR mac ILIKE ? OR vendor ILIKE ?)")
        params.extend([like, like, like, like, like])

    conn = get_connection()
    try:
        where_sql = " AND ".join(clauses)
        total = conn.execute(f"SELECT COUNT(*) FROM devices WHERE {where_sql}", params).fetchone()[0]
        rows = conn.execute(
            f"""
            SELECT id, ip, mac, display_name, name, device_type, vendor, status, is_trusted, last_seen
            FROM devices
            WHERE {where_sql}
            ORDER BY last_seen DESC NULLS LAST
            LIMIT ?
            """,
            [*params, safe_limit],
        ).fetchall()
        return {
            "total": total,
            "items": [
                {
                    "id": r[0],
                    "ip": r[1],
                    "mac": r[2],
                    "name": r[3] or r[4] or r[1] or r[0],
                    "device_type": r[5],
                    "vendor": r[6],
                    "status": r[7],
                    "is_trusted": bool(r[8]) if r[8] is not None else False,
                    "last_seen": r[9].isoformat() if r[9] else None,
                }
                for r in rows
            ],
        }
    finally:
        conn.close()


@mcp_server.tool()
def get_device(device_id: str) -> Dict[str, Any]:
    """Return detailed metadata, open ports, discovery sources, and recent connectivity transitions for one device."""
    conn = get_connection()
    try:
        r = conn.execute(
            """
            SELECT id, ip, mac, display_name, name, device_type, vendor, status, is_trusted,
                   open_ports, first_seen, last_seen, ip_type, notes
            FROM devices WHERE id = ?
            """,
            [device_id],
        ).fetchone()
        if not r:
            return {"error": "Device not found", "device_id": device_id}
        sources = conn.execute(
            "SELECT source, status, last_seen FROM device_discovery_sources WHERE device_id = ?",
            [device_id],
        ).fetchall()
        events = conn.execute(
            "SELECT status, changed_at FROM device_status_history WHERE device_id = ? ORDER BY changed_at DESC LIMIT 10",
            [device_id],
        ).fetchall()
        return {
            "id": r[0],
            "ip": r[1],
            "mac": r[2],
            "display_name": r[3],
            "name": r[4],
            "device_type": r[5],
            "vendor": r[6],
            "status": r[7],
            "is_trusted": bool(r[8]) if r[8] is not None else False,
            "open_ports": json.loads(r[9]) if r[9] else [],
            "first_seen": r[10].isoformat() if r[10] else None,
            "last_seen": r[11].isoformat() if r[11] else None,
            "ip_type": r[12],
            "notes": r[13],
            "sources": [
                {"source": s[0], "status": s[1], "last_seen": s[2].isoformat() if s[2] else None}
                for s in sources
            ],
            "recent_events": [
                {"status": e[0], "changed_at": e[1].isoformat() if e[1] else None}
                for e in events
            ],
        }
    finally:
        conn.close()


@mcp_server.tool()
def get_pending_offline() -> Dict[str, Any]:
    """Return devices currently buffered in the in-memory offline grace queue awaiting confirmation."""
    from app.services.devices import get_offline_grace_minutes, get_pending_offline as _get_pending

    pending = _get_pending()
    if not pending:
        return {"grace_minutes": get_offline_grace_minutes(), "items": []}

    conn = get_connection()
    try:
        grace_minutes = get_offline_grace_minutes(conn)
        grace_seconds = grace_minutes * 60
        now_dt = utc_now().replace(tzinfo=None)
        ids = list(pending.keys())
        ph = ",".join(["?"] * len(ids))
        rows = conn.execute(f"SELECT id, display_name, name, ip FROM devices WHERE id IN ({ph})", ids).fetchall()
        meta = {r[0]: {"name": r[1] or r[2] or r[3] or r[0], "ip": r[3]} for r in rows}
        items = []
        for did, first_ts in pending.items():
            if did not in meta:
                continue
            elapsed = max(0, int((now_dt - first_ts).total_seconds()))
            items.append({
                "device_id": did,
                "name": meta[did]["name"],
                "ip": meta[did]["ip"],
                "first_seen_offline": first_ts.isoformat(),
                "elapsed_seconds": elapsed,
                "remaining_seconds": max(0, grace_seconds - elapsed),
            })
        return {"grace_minutes": grace_minutes, "items": items}
    finally:
        conn.close()


@mcp_server.tool()
def get_wan_status() -> Dict[str, Any]:
    """Return latest WAN & gateway probe status, 24h uptime %, p95 latency, and public IPv4."""
    from app.routers.wan import get_wan_status as _get_wan_status

    return _get_wan_status()


@mcp_server.tool()
def get_wan_speedtests(limit: int = 10) -> List[Dict[str, Any]]:
    """Return recent WAN speedtest runs (download/upload Mbps, idle/loaded latency, jitter)."""
    from app.routers.wan import list_wan_speedtests

    return list_wan_speedtests(limit=max(1, min(100, int(limit))))


@mcp_server.tool()
def list_service_monitors() -> List[Dict[str, Any]]:
    """List local HTTP(S), TCP port, and TLS certificate monitors with latest status and 24h uptime."""
    from app.routers.monitors import list_monitors

    return list_monitors(device_id=None)


@mcp_server.tool()
def get_security_score() -> Dict[str, Any]:
    """Return the live Network Health Score (0-100, grade A-D) and remediation counts."""
    from app.routers.analytics import get_security_health_score

    return get_security_health_score()


def _fmt_bytes(num: float) -> str:
    n = float(num or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024.0 or unit == "TB":
            return f"{n:.2f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024.0
    return f"{n:.2f} TB"


@mcp_server.tool()
def get_traffic_summary(range: str = "24h", limit: int = 10) -> Dict[str, Any]:
    """Return total download/upload bytes (delta-accurate, matching Analytics UI), avg per active device, peak hour, and top consumers for range ('24h', '7d', '30d', 'ytd', 'all')."""
    from app.routers.analytics import _TRAFFIC_UNION_CTE, get_date_range

    safe_limit = max(1, min(50, int(limit)))
    start_dt, end_dt, *_ = get_date_range(range)
    bounds = [start_dt, end_dt, start_dt, end_dt]
    conn = get_connection()
    try:
        totals = conn.execute(
            f"""
            {_TRAFFIC_UNION_CTE}
            SELECT COALESCE(SUM(down_rate), 0), COALESCE(SUM(up_rate), 0), COUNT(DISTINCT device_id)
            FROM traffic_all
            """,
            bounds,
        ).fetchone()
        dl = int(totals[0] or 0)
        ul = int(totals[1] or 0)
        active = int(totals[2] or 0)
        top_rows = conn.execute(
            f"""
            {_TRAFFIC_UNION_CTE}
            SELECT h.device_id, COALESCE(d.display_name, d.name, d.ip, h.device_id),
                   COALESCE(SUM(h.down_rate), 0), COALESCE(SUM(h.up_rate), 0)
            FROM traffic_all h
            LEFT JOIN devices d ON d.id = h.device_id
            GROUP BY h.device_id, d.display_name, d.name, d.ip
            ORDER BY (COALESCE(SUM(h.down_rate), 0) + COALESCE(SUM(h.up_rate), 0)) DESC
            LIMIT ?
            """,
            [*bounds, safe_limit],
        ).fetchall()
        peak_row = conn.execute(
            f"""
            {_TRAFFIC_UNION_CTE}
            SELECT date_trunc('hour', timestamp) AS hr,
                   COALESCE(SUM(down_rate), 0) + COALESCE(SUM(up_rate), 0) AS total_bytes
            FROM traffic_all
            GROUP BY hr
            ORDER BY total_bytes DESC
            LIMIT 1
            """,
            bounds,
        ).fetchone()
        avg_bytes = round((dl + ul) / active, 1) if active > 0 else 0
        return {
            "range": range,
            "download_bytes": dl,
            "upload_bytes": ul,
            "total_bytes": dl + ul,
            "download": _fmt_bytes(dl),
            "upload": _fmt_bytes(ul),
            "total": _fmt_bytes(dl + ul),
            "active_devices": active,
            "avg_bytes_per_active_device": avg_bytes,
            "avg_per_active_device": _fmt_bytes(avg_bytes),
            "peak_hour": {
                "timestamp": peak_row[0].isoformat() if peak_row and peak_row[0] else None,
                "total_bytes": int(peak_row[1]) if peak_row else 0,
                "total": _fmt_bytes(peak_row[1]) if peak_row else "0 B",
            } if peak_row else None,
            "top_consumers": [
                {
                    "device_id": r[0],
                    "name": r[1],
                    "download_bytes": int(r[2]),
                    "upload_bytes": int(r[3]),
                    "total_bytes": int(r[2]) + int(r[3]),
                    "download": _fmt_bytes(r[2]),
                    "upload": _fmt_bytes(r[3]),
                    "total": _fmt_bytes(int(r[2]) + int(r[3])),
                }
                for r in top_rows
            ],
        }
    finally:
        conn.close()


def _resolve_device_labels(device_ids: List[str]) -> Dict[str, Dict[str, Optional[str]]]:
    if not device_ids:
        return {}
    conn = get_connection()
    try:
        ph = ",".join(["?"] * len(device_ids))
        rows = conn.execute(
            f"SELECT id, COALESCE(display_name, name, ip, id), ip FROM devices WHERE id IN ({ph})",
            device_ids,
        ).fetchall()
        return {r[0]: {"name": r[1], "ip": r[2]} for r in rows}
    finally:
        conn.close()


@mcp_server.tool()
def get_dns_summary(range: str = "24h", limit: int = 5) -> Dict[str, Any]:
    """Return DNS totals, block rate, avg latency, top queried & top blocked sites (with who called them most), and top DNS clients."""
    from app.routers.analytics import get_date_range

    safe_limit = max(1, min(25, int(limit)))
    start_dt, end_dt, *_ = get_date_range(range)
    conn = get_dns_connection()
    try:
        totals = conn.execute(
            """
            SELECT
                COUNT(*),
                COUNT(*) FILTER (WHERE is_blocked = TRUE),
                COALESCE(AVG(response_time), 0)
            FROM dns_logs
            WHERE timestamp >= ? AND timestamp <= ?
            """,
            [start_dt, end_dt],
        ).fetchone()
        total = int(totals[0] or 0)
        blocked = int(totals[1] or 0)

        def _top_domains(only_blocked: bool):
            extra = "AND l.is_blocked = TRUE" if only_blocked else ""
            rows = conn.execute(
                f"""
                WITH counts AS (
                    SELECT dom.domain, l.device_id, l.client_ip, COUNT(*) AS cnt
                    FROM dns_logs l
                    JOIN dns_domains dom ON dom.id = l.domain_id
                    WHERE l.timestamp >= ? AND l.timestamp <= ? {extra}
                    GROUP BY dom.domain, l.device_id, l.client_ip
                ),
                dom_totals AS (
                    SELECT domain, SUM(cnt) AS total_cnt
                    FROM counts
                    GROUP BY domain
                    ORDER BY total_cnt DESC
                    LIMIT ?
                ),
                top_caller AS (
                    SELECT domain, device_id, client_ip, cnt,
                           ROW_NUMBER() OVER (PARTITION BY domain ORDER BY cnt DESC) AS rn
                    FROM counts
                )
                SELECT t.domain, t.total_cnt, c.device_id, c.client_ip, c.cnt
                FROM dom_totals t
                LEFT JOIN top_caller c ON c.domain = t.domain AND c.rn = 1
                ORDER BY t.total_cnt DESC
                """,
                [start_dt, end_dt, safe_limit],
            ).fetchall()
            return rows

        queried_rows = _top_domains(False)
        blocked_rows = _top_domains(True)
        client_rows = conn.execute(
            """
            SELECT device_id, client_ip, COUNT(*) AS total_cnt,
                   COUNT(*) FILTER (WHERE is_blocked = TRUE) AS blocked_cnt
            FROM dns_logs
            WHERE timestamp >= ? AND timestamp <= ?
            GROUP BY device_id, client_ip
            ORDER BY total_cnt DESC
            LIMIT ?
            """,
            [start_dt, end_dt, safe_limit],
        ).fetchall()

        ids = list({
            r[2] for r in (*queried_rows, *blocked_rows) if r[2]
        } | {r[0] for r in client_rows if r[0]})
        labels = _resolve_device_labels(ids)

        def _fmt_domain(r):
            dev = labels.get(r[2]) if r[2] else None
            return {
                "domain": r[0],
                "count": int(r[1]),
                "top_client_name": dev["name"] if dev else (r[3] or "unknown"),
                "top_client_ip": (dev["ip"] if dev else None) or r[3],
                "top_client_count": int(r[4] or 0),
            }

        return {
            "range": range,
            "total_queries": total,
            "blocked_queries": blocked,
            "block_percentage": round((blocked / total) * 100.0, 2) if total > 0 else 0.0,
            "avg_response_ms": round(float(totals[2] or 0), 2),
            "top_queried": [_fmt_domain(r) for r in queried_rows],
            "top_blocked": [_fmt_domain(r) for r in blocked_rows],
            "top_clients": [
                {
                    "device_id": r[0],
                    "name": labels[r[0]]["name"] if r[0] in labels else (r[1] or "unknown"),
                    "ip": (labels[r[0]]["ip"] if r[0] in labels else None) or r[1],
                    "total_queries": int(r[2]),
                    "blocked_queries": int(r[3]),
                }
                for r in client_rows
            ],
        }
    finally:
        conn.close()


@mcp_server.tool()
def get_device_policies(device_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Return access schedules, data quotas, current usage, and manual block flags for one device or all devices with policies."""
    conn = get_connection()
    try:
        where_sql = "WHERE d.id = ?" if device_id else """
            WHERE d.is_manual_block = TRUE
               OR d.is_manual_unblock = TRUE
               OR EXISTS (SELECT 1 FROM device_block_schedules s WHERE s.device_id = d.id)
               OR EXISTS (SELECT 1 FROM device_quotas q WHERE q.device_id = d.id)
        """
        params = [device_id] if device_id else []
        rows = conn.execute(
            f"""
            SELECT d.id, COALESCE(d.display_name, d.name, d.ip, d.id), d.ip, d.status,
                   d.is_manual_block, d.is_manual_unblock, d.group_id,
                   q.limit_bytes, q.current_usage, q.enabled, q.period_hours, q.is_exceeded
            FROM devices d
            LEFT JOIN device_quotas q ON q.device_id = d.id
            {where_sql}
            LIMIT 100
            """,
            params,
        ).fetchall()

        results = []
        for r in rows:
            did = r[0]
            sched_rows = conn.execute(
                "SELECT id, name, start_time, end_time, days, enabled FROM device_block_schedules WHERE device_id = ?",
                [did],
            ).fetchall()
            results.append({
                "device_id": did,
                "name": r[1],
                "ip": r[2],
                "status": r[3],
                "is_manual_block": bool(r[4]),
                "is_manual_unblock": bool(r[5]),
                "group_id": r[6],
                "quota": {
                    "limit_bytes": int(r[7] or 0),
                    "used_bytes": int(r[8] or 0),
                    "percent_used": round((float(r[8] or 0) / float(r[7])) * 100.0, 1) if r[7] else 0.0,
                    "enabled": bool(r[9]),
                    "period_hours": int(r[10]) if r[10] is not None else 24,
                    "is_exceeded": bool(r[11]),
                } if r[7] is not None else None,
                "schedules": [
                    {
                        "id": s[0],
                        "name": s[1],
                        "start_time": s[2],
                        "end_time": s[3],
                        "days": s[4],
                        "enabled": bool(s[5]),
                    }
                    for s in sched_rows
                ],
            })
        return results
    finally:
        conn.close()


@mcp_server.tool()
def list_groups() -> List[Dict[str, Any]]:
    """List household/logical device groups with member counts, online counts, and group schedules/quotas."""
    from app.routers.groups import list_groups as _list_groups

    return _list_groups()


@mcp_server.tool()
def get_dns_anomalies(range: str = "24h") -> Dict[str, Any]:
    """Return active DNS threat & behavior anomalies (NXDOMAIN/DGA, tunneling, beaconing, DoH bypass, volume spikes)."""
    from app.routers.dns_analytics import get_dns_anomalies as _get_anomalies

    return _get_anomalies(range=range)


@mcp_server.tool()
def get_usage_peak_hours(kind: str = "traffic", range: str = "7d", tz_offset: int = 0) -> Dict[str, Any]:
    """Return top peak day×hour slots for 'traffic', 'dns', or 'flaps' (uses rolled-up hourly + live data)."""
    if kind == "dns":
        from app.routers.dns_analytics import get_dns_heatmap

        hm = get_dns_heatmap(time_range=range, tz_offset=tz_offset, mode="total", include_baseline=True)
    elif kind == "flaps":
        from app.routers.analytics import get_status_flap_heatmap

        hm = get_status_flap_heatmap(time_range=range, tz_offset=tz_offset)
    else:
        from app.routers.analytics import get_traffic_heatmap

        hm = get_traffic_heatmap(time_range=range, tz_offset=tz_offset, include_baseline=True)

    series = hm.get("series", []) if isinstance(hm, dict) else hm
    cells = []
    for row in series or []:
        day = row.get("name")
        for pt in row.get("data", []):
            val = float(pt.get("y") or 0)
            if val > 0:
                cells.append({
                    "day": day,
                    "hour": pt.get("x"),
                    "value": val,
                    "anomaly": bool(pt.get("anomaly", False)),
                    "ratio": pt.get("ratio"),
                    "top": pt.get("top", []),
                })
    cells.sort(key=lambda c: c["value"], reverse=True)
    return {"kind": kind, "range": range, "peak_slots": cells[:10]}


@mcp_server.tool()
def compare_devices(device_ids: List[str], metric: str = "traffic", range: str = "7d") -> Dict[str, Any]:
    """Compare hourly 'traffic' or 'dns' usage across up to 3 devices."""
    from app.routers.analytics import compare_devices as _compare

    ids_csv = ",".join([d.strip() for d in device_ids[:3] if d and d.strip()])
    return _compare(device_ids=ids_csv, metric=metric, time_range=range)


@mcp_server.tool()
def get_integration_health() -> List[Dict[str, Any]]:
    """Return enabled/verified/last_sync/last_run status for configured integrations (openwrt, adguard, pihole, deco, tailscale)."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT key, value FROM config
            WHERE key LIKE 'openwrt_%' OR key LIKE 'adguard_%' OR key LIKE 'pihole_%'
               OR key LIKE 'deco_%' OR key LIKE 'tailscale_%'
            """
        ).fetchall()
        cfg = {r[0]: r[1] for r in rows}
    finally:
        conn.close()

    def _is_true(v: Optional[str]) -> bool:
        return str(v or "").strip().lower() in ("true", "1", "yes", "on")

    out = []
    for name in ("openwrt", "adguard", "pihole", "deco", "tailscale"):
        configured = bool(cfg.get(f"{name}_url") or cfg.get(f"{name}_host") or cfg.get(f"{name}_tailnet") or cfg.get(f"{name}_enabled") is not None)
        interval_raw = cfg.get(f"{name}_interval")
        try:
            interval = int(interval_raw) if interval_raw is not None and str(interval_raw).strip() != "" else None
        except Exception:
            interval = None
        out.append({
            "integration": name,
            "configured": configured,
            "enabled": _is_true(cfg.get(f"{name}_enabled")),
            "verified": _is_true(cfg.get(f"{name}_verified")),
            "interval_seconds": interval,
            "last_sync": cfg.get(f"{name}_last_sync"),
            "last_run": cfg.get(f"{name}_last_run"),
        })
    return out


@mcp_server.tool()
def get_connectivity_events(device_id: Optional[str] = None, limit: int = 30) -> List[Dict[str, Any]]:
    """Return recent device online/offline status transitions (optionally filtered by device_id)."""
    safe_limit = max(1, min(100, int(limit)))
    conn = get_connection()
    try:
        if device_id:
            rows = conn.execute(
                """
                SELECT h.device_id, COALESCE(d.display_name, d.name, d.ip, h.device_id), h.status, h.changed_at
                FROM device_status_history h
                LEFT JOIN devices d ON d.id = h.device_id
                WHERE h.device_id = ?
                ORDER BY h.changed_at DESC
                LIMIT ?
                """,
                [device_id, safe_limit],
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT h.device_id, COALESCE(d.display_name, d.name, d.ip, h.device_id), h.status, h.changed_at
                FROM device_status_history h
                LEFT JOIN devices d ON d.id = h.device_id
                ORDER BY h.changed_at DESC
                LIMIT ?
                """,
                [safe_limit],
            ).fetchall()
        return [
            {
                "device_id": r[0],
                "name": r[1],
                "status": r[2],
                "changed_at": r[3].isoformat() if r[3] else None,
            }
            for r in rows
        ]
    finally:
        conn.close()


@mcp_server.tool()
def list_scans(limit: int = 15) -> List[Dict[str, Any]]:
    """Return recent network discovery scans and their status."""
    safe_limit = max(1, min(100, int(limit)))
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT id, target, scan_type, status, started_at, finished_at
            FROM scans
            ORDER BY started_at DESC NULLS LAST
            LIMIT ?
            """,
            [safe_limit],
        ).fetchall()
        return [
            {
                "id": r[0],
                "target": r[1],
                "scan_type": r[2],
                "status": r[3],
                "started_at": r[4].isoformat() if r[4] else None,
                "finished_at": r[5].isoformat() if r[5] else None,
            }
            for r in rows
        ]
    finally:
        conn.close()


@mcp_server.tool()
def get_app_data_usage(
    range: str = "24h",
    device_id: Optional[str] = None,
    group_id: Optional[str] = None,
    limit: int = 12,
) -> Dict[str, Any]:
    """Return per-app / per-website real byte totals from OpenWrt flowd/conntrack, DNS/CDN attribution coverage, unmapped bytes, and nlbwmon parity %."""
    from app.routers.analytics import get_date_range
    from app.services.conntrack_usage import get_app_byte_usage

    start_dt, end_dt, *_ = get_date_range(range)
    data = get_app_byte_usage(
        start_dt=start_dt,
        end_dt=end_dt,
        device_id=device_id,
        group_id=group_id,
        limit=max(1, min(30, int(limit))),
    )
    apps = [
        {
            **a,
            "download": _fmt_bytes(a.get("rx_bytes", 0)),
            "upload": _fmt_bytes(a.get("tx_bytes", 0)),
            "total": _fmt_bytes(a.get("total_bytes", 0)),
        }
        for a in data.get("apps", [])
    ]
    return {
        "range": range,
        "has_data": data.get("has_data", False),
        "total_bytes": data.get("total_bytes", 0),
        "total": _fmt_bytes(data.get("total_bytes", 0)),
        "mapped_bytes": data.get("mapped_bytes", 0),
        "mapped": _fmt_bytes(data.get("mapped_bytes", 0)),
        "unmapped_bytes": data.get("unmapped_bytes", 0),
        "unmapped": _fmt_bytes(data.get("unmapped_bytes", 0)),
        "coverage_pct": data.get("coverage_pct", 0.0),
        "nlbw_total_bytes": data.get("nlbw_total_bytes", 0),
        "nlbw_total": _fmt_bytes(data.get("nlbw_total_bytes", 0)),
        "nlbw_parity_pct": data.get("nlbw_parity_pct"),
        "apps": apps,
    }


READ_TOOL_NAMES: List[str] = [
    "get_network_overview",
    "list_devices",
    "get_device",
    "get_pending_offline",
    "get_device_policies",
    "list_groups",
    "get_wan_status",
    "get_wan_speedtests",
    "list_service_monitors",
    "get_security_score",
    "get_traffic_summary",
    "get_app_data_usage",
    "get_dns_summary",
    "get_dns_anomalies",
    "get_usage_peak_hours",
    "compare_devices",
    "get_integration_health",
    "get_connectivity_events",
    "list_scans",
]


class _McpApiKeyAuthMiddleware:
    """ASGI middleware enforcing global mcp_enabled toggle + scoped Bearer/X-API-Key auth."""

    def __init__(self, app):
        self.app = app

    async def _send_json_error(self, send, status_code: int, message: str):
        body = json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32001, "message": message}}).encode("utf-8")
        await send({
            "type": "http.response.start",
            "status": status_code,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode("ascii")),
            ],
        })
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        enabled = await asyncio.to_thread(is_mcp_enabled)
        if not enabled:
            await self._send_json_error(send, 403, "MCP server is disabled in Settings")
            return

        headers = {k.decode("latin1").lower(): v.decode("latin1") for k, v in scope.get("headers", [])}
        raw_key = None
        auth_header = headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            raw_key = auth_header[7:].strip()
        elif headers.get("x-api-key"):
            raw_key = headers["x-api-key"].strip()

        key_info = await asyncio.to_thread(verify_api_key, raw_key)
        if not key_info:
            await self._send_json_error(send, 401, "Invalid, missing, expired, or revoked MCP API key")
            return

        await self.app(scope, receive, send)


def create_mcp_asgi_app():
    """Build the stateless Streamable HTTP ASGI app wrapped in API-key auth middleware."""
    inner = mcp_server.streamable_http_app(
        streamable_http_path="/",
        json_response=True,
        stateless_http=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    return _McpApiKeyAuthMiddleware(inner), inner
