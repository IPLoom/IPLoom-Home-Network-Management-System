"""Bounded DNS App-Usage & active-window breakdown service."""

from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.core.app_classifier import classify_app
from app.core.db import get_connection
from app.core.dns_db import get_dns_connection


def _resolve_device_ids_for_group(group_id: str) -> List[str]:
    conn = get_connection()
    try:
        rows = conn.execute("SELECT id FROM devices WHERE group_id = ?", [group_id]).fetchall()
        return [r[0] for r in rows]
    finally:
        conn.close()


def _resolve_device_names(device_ids: List[str]) -> Dict[str, str]:
    if not device_ids:
        return {}
    conn = get_connection()
    try:
        ph = ",".join(["?"] * len(device_ids))
        rows = conn.execute(
            f"SELECT id, COALESCE(display_name, name, ip, id) FROM devices WHERE id IN ({ph})",
            device_ids,
        ).fetchall()
        return {r[0]: r[1] for r in rows}
    finally:
        conn.close()


def get_dns_app_usage(
    start_dt: datetime,
    end_dt: datetime,
    device_id: Optional[str] = None,
    group_id: Optional[str] = None,
    limit: int = 12,
    tz_offset: int = 0,
) -> Dict[str, Any]:
    """Aggregate dns_logs into friendly app buckets with 5-minute active-window estimates."""
    safe_limit = max(1, min(30, int(limit)))
    clauses = ["l.timestamp >= ?", "l.timestamp <= ?"]
    params: List[Any] = [start_dt, end_dt]

    if device_id:
        clauses.append("l.device_id = ?")
        params.append(device_id)
    elif group_id:
        g_ids = _resolve_device_ids_for_group(group_id)
        if not g_ids:
            return {"apps": [], "daily": [], "total_classified_queries": 0}
        ph = ",".join(["?"] * len(g_ids))
        clauses.append(f"l.device_id IN ({ph})")
        params.extend(g_ids)

    where_sql = " AND ".join(clauses)
    conn = get_dns_connection()
    try:
        # Aggregate at (domain, device_id, 5-min bucket) so row count stays bounded & fast on RPi
        rows = conn.execute(
            f"""
            SELECT
                dom.domain,
                l.device_id,
                l.client_ip,
                CAST(FLOOR(epoch(l.timestamp + (CAST(? AS INTEGER) * INTERVAL '1 minute')) / 300) AS BIGINT) AS b5,
                CAST((l.timestamp + (CAST(? AS INTEGER) * INTERVAL '1 minute')) AS DATE) AS day_key,
                COUNT(*) AS cnt,
                COUNT(*) FILTER (WHERE l.is_blocked = TRUE) AS blk
            FROM dns_logs l
            JOIN dns_domains dom ON dom.id = l.domain_id
            WHERE {where_sql}
            GROUP BY 1, 2, 3, 4, 5
            """,
            [tz_offset, tz_offset, *params],
        ).fetchall()
    finally:
        conn.close()

    app_stats: Dict[str, Dict[str, Any]] = {}
    daily_counts: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    total_classified = 0

    for domain, dev_id, client_ip, b5, day_key, cnt, blk in rows:
        info = classify_app(domain)
        if not info:
            continue
        app_name = info["app"]
        total_classified += int(cnt)
        st = app_stats.get(app_name)
        if not st:
            st = {
                "app": app_name,
                "category": info["category"],
                "queries": 0,
                "blocked": 0,
                "buckets": set(),
                "clients": defaultdict(int),
            }
            app_stats[app_name] = st
        st["queries"] += int(cnt)
        st["blocked"] += int(blk)
        st["buckets"].add(b5)
        st["clients"][dev_id or client_ip or "unknown"] += int(cnt)
        daily_counts[str(day_key)][app_name] += int(cnt)

    ranked = sorted(app_stats.values(), key=lambda x: x["queries"], reverse=True)[:safe_limit]
    top_client_keys = list({
        max(st["clients"].items(), key=lambda kv: kv[1])[0]
        for st in ranked if st["clients"]
    })
    dev_names = _resolve_device_names(top_client_keys)

    apps_out = []
    for st in ranked:
        top_key = max(st["clients"].items(), key=lambda kv: kv[1])[0] if st["clients"] else None
        active_min = len(st["buckets"]) * 5
        apps_out.append({
            "app": st["app"],
            "category": st["category"],
            "queries": st["queries"],
            "blocked": st["blocked"],
            "active_minutes_est": active_min,
            "top_client_id": top_key if top_key in dev_names else None,
            "top_client_name": dev_names.get(top_key, top_key or "unknown"),
        })

    top5_names = [a["app"] for a in apps_out[:5]]
    days_sorted = sorted(daily_counts.keys())
    daily_series = [
        {
            "name": name,
            "data": [{"x": day, "y": daily_counts[day].get(name, 0)} for day in days_sorted],
        }
        for name in top5_names
    ]

    return {
        "apps": apps_out,
        "daily": daily_series,
        "total_classified_queries": total_classified,
    }
