"""Sanitized 30-day uptime status page aggregation (WAN + Homelab Service Monitors)."""

from datetime import timedelta
from typing import Any, Dict, List

from app.core.date_utils import now as utc_now
from app.core.db import commit, get_connection, get_db_lock


def is_status_page_public() -> bool:
    conn = get_connection()
    try:
        row = conn.execute("SELECT value FROM config WHERE key = 'status_page_public'").fetchone()
        if row and row[0] is not None:
            return str(row[0]).strip().lower() in ("true", "1", "yes", "on")
    except Exception:
        pass
    finally:
        conn.close()
    return False


def set_status_page_public(enabled: bool) -> bool:
    with get_db_lock():
        conn = get_connection()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO config (key, value, updated_at) VALUES ('status_page_public', ?, CURRENT_TIMESTAMP)",
                ["true" if enabled else "false"],
            )
            commit(conn)
        finally:
            conn.close()
    return enabled


def _build_daily_bars(rows_by_day: Dict[str, tuple], today_date, days: int = 30) -> List[Dict[str, Any]]:
    bars: List[Dict[str, Any]] = []
    for offset in range(days - 1, -1, -1):
        d = (today_date - timedelta(days=offset)).isoformat()
        if d not in rows_by_day:
            bars.append({"date": d, "uptime_pct": None, "status": "unknown"})
            continue
        total, up_cnt = rows_by_day[d]
        pct = round((up_cnt / total) * 100.0, 1) if total > 0 else None
        if pct is None:
            st = "unknown"
        elif pct >= 99.0:
            st = "up"
        elif pct >= 90.0:
            st = "degraded"
        else:
            st = "down"
        bars.append({"date": d, "uptime_pct": pct, "status": st})
    return bars


def build_status_page_payload(days: int = 30, include_targets: bool = False) -> Dict[str, Any]:
    """Build sanitized status payload. Hides internal target URLs/IPs unless include_targets=True."""
    now_dt = utc_now().replace(tzinfo=None)
    since_dt = now_dt - timedelta(days=days)
    today_date = now_dt.date()

    conn = get_connection()
    try:
        # WAN 30d daily rollup
        wan_rows = conn.execute(
            """
            SELECT CAST(timestamp AS DATE) AS d,
                   COUNT(*) AS total,
                   COUNT(*) FILTER (WHERE reachable = TRUE) AS up_cnt
            FROM wan_health_history
            WHERE target_type = 'wan' AND timestamp >= ?
            GROUP BY 1
            """,
            [since_dt],
        ).fetchall()
        wan_by_day = {str(r[0]): (int(r[1]), int(r[2])) for r in wan_rows}
        wan_total = sum(v[0] for v in wan_by_day.values())
        wan_up_cnt = sum(v[1] for v in wan_by_day.values())

        latest_wan = conn.execute(
            """
            SELECT reachable, latency_ms, timestamp, target
            FROM wan_health_history
            WHERE target_type = 'wan'
            ORDER BY timestamp DESC LIMIT 1
            """
        ).fetchone()
        wan_item: Dict[str, Any] = {
            "label": "Internet (WAN)",
            "up": bool(latest_wan[0]) if latest_wan else None,
            "latency_ms": latest_wan[1] if latest_wan else None,
            "last_checked": latest_wan[2].isoformat() if latest_wan and latest_wan[2] else None,
            "uptime_30d_pct": round((wan_up_cnt / wan_total) * 100.0, 2) if wan_total > 0 else None,
            "daily_bars": _build_daily_bars(wan_by_day, today_date, days),
        }
        if include_targets and latest_wan:
            wan_item["target"] = latest_wan[3]

        # Service monitors 30d daily rollup
        mon_rows = conn.execute(
            "SELECT id, name, kind, target FROM service_monitors WHERE enabled = TRUE ORDER BY name ASC"
        ).fetchall()
        services: List[Dict[str, Any]] = []
        for mid, name, kind, target in mon_rows:
            s_rows = conn.execute(
                """
                SELECT CAST(timestamp AS DATE) AS d,
                       COUNT(*) AS total,
                       COUNT(*) FILTER (WHERE up = TRUE) AS up_cnt
                FROM service_monitor_history
                WHERE monitor_id = ? AND timestamp >= ?
                GROUP BY 1
                """,
                [mid, since_dt],
            ).fetchall()
            s_by_day = {str(r[0]): (int(r[1]), int(r[2])) for r in s_rows}
            s_total = sum(v[0] for v in s_by_day.values())
            s_up_cnt = sum(v[1] for v in s_by_day.values())
            latest = conn.execute(
                """
                SELECT up, latency_ms, cert_days_left, timestamp
                FROM service_monitor_history
                WHERE monitor_id = ?
                ORDER BY timestamp DESC LIMIT 1
                """,
                [mid],
            ).fetchone()
            entry: Dict[str, Any] = {
                "id": mid,
                "name": name,
                "kind": kind,
                "up": bool(latest[0]) if latest else None,
                "latency_ms": latest[1] if latest else None,
                "cert_days_left": latest[2] if latest else None,
                "last_checked": latest[3].isoformat() if latest and latest[3] else None,
                "uptime_30d_pct": round((s_up_cnt / s_total) * 100.0, 2) if s_total > 0 else None,
                "daily_bars": _build_daily_bars(s_by_day, today_date, days),
            }
            if include_targets:
                entry["target"] = target
            services.append(entry)
    finally:
        conn.close()

    statuses = [wan_item["up"], *[s["up"] for s in services]]
    known = [s for s in statuses if s is not None]
    if not known:
        overall = "unknown"
    elif all(known):
        overall = "operational"
    elif any(known):
        overall = "degraded"
    else:
        overall = "outage"

    return {
        "overall": overall,
        "generated_at": now_dt.isoformat(),
        "wan": wan_item,
        "services": services,
    }
