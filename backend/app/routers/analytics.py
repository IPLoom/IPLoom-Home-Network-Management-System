from fastapi import APIRouter, HTTPException, Query
from typing import List, Dict, Any, Optional
from app.core.db import get_connection
from app.core.dns_db import get_dns_connection
from datetime import datetime, timedelta, timezone
from app.core.date_utils import now as utc_now
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

_TRAFFIC_UNION_CTE = """
    WITH traffic_all AS (
        SELECT device_id, hour AS timestamp, down_rate, up_rate
        FROM device_traffic_hourly
        WHERE hour >= ? AND hour <= ?
        UNION ALL
        SELECT device_id, timestamp, down_rate, up_rate
        FROM device_traffic_history
        WHERE timestamp >= ? AND timestamp <= ?
    )
"""


@router.get("/traffic")
def get_traffic_analytics(range: str = "24h"):
    """
    Returns time-series traffic data aggregated by time buckets.
    range: 24h, yesterday, 7d, 30d, 3m, mtd, last_month, ytd, 1y, all
    """
    conn = get_connection()
    try:
        now = utc_now()
        start_time, end_time, bucket_size, trunc_arg = get_date_range(range, now)
        bounds = [start_time, end_time, start_time, end_time]

        sql = f"""
            {_TRAFFIC_UNION_CTE}
            SELECT 
                date_trunc('{trunc_arg}', timestamp) as bucket,
                SUM(down_rate) as download,
                SUM(up_rate) as upload
            FROM traffic_all
            GROUP BY bucket
            ORDER BY bucket ASC
        """
        
        rows = conn.execute(sql, bounds).fetchall()
        
        # Format response
        series = []
        for r in rows:
            series.append({
                "timestamp": r[0],
                "download": r[1],
                "upload": r[2]
            })
            
        # Calculate totals for the period
        totals_row = conn.execute(f"""
            {_TRAFFIC_UNION_CTE}
            SELECT 
                SUM(down_rate), 
                SUM(up_rate),
                COUNT(DISTINCT device_id)
            FROM traffic_all
        """, bounds).fetchone()
        
        return {
            "series": series,
            "totals": {
                "download": totals_row[0] or 0,
                "upload": totals_row[1] or 0,
                "active_devices": totals_row[2] or 0
            }
        }
    finally:
        conn.close()

@router.get("/top-devices")
def get_top_devices(range: str = "24h", limit: int = Query(5, ge=1, le=100)):
    """
    Returns top consumers by total usage in the time window.
    """
    conn = get_connection()
    try:
        start_time, end_time, _, _ = get_date_range(range)
        
        sql = f"""
            {_TRAFFIC_UNION_CTE}
            SELECT 
                d.id, d.name, d.display_name, d.ip, d.icon, d.vendor,
                SUM(h.down_rate) as total_down,
                SUM(h.up_rate) as total_up,
                (SUM(h.down_rate) + SUM(h.up_rate)) as total_usage
            FROM traffic_all h
            JOIN devices d ON h.device_id = d.id
            GROUP BY d.id, d.name, d.display_name, d.ip, d.icon, d.vendor
            ORDER BY total_usage DESC
            LIMIT ?
        """
        
        rows = conn.execute(sql, [start_time, end_time, start_time, end_time, limit]).fetchall()
        
        items = []
        for r in rows:
            items.append({
                "id": r[0],
                "name": r[2] or r[1],
                "ip": r[3],
                "icon": r[4],
                "vendor": r[5],
                "download": r[6],
                "upload": r[7],
                "total": r[8]
            })
            
        return items
    finally:
        conn.close()

@router.get("/usage-details")
def get_usage_details(range: str = "24h", page: int = Query(1, ge=1), limit: int = Query(10, ge=1, le=200)):
    """
    Returns paginated device usage details.
    """
    conn = get_connection()
    try:
        start_time, end_time, _, _ = get_date_range(range)
        bounds = [start_time, end_time, start_time, end_time]

        offset = (page - 1) * limit

        # Base Query
        base_query = """
            FROM traffic_all h
            JOIN devices d ON h.device_id = d.id
        """

        # Total Count
        count_sql = f"{_TRAFFIC_UNION_CTE} SELECT COUNT(DISTINCT d.id) {base_query}"
        total_items = conn.execute(count_sql, bounds).fetchone()[0]
        total_pages = (total_items + limit - 1) // limit

        # Paginated Data
        data_sql = f"""
            {_TRAFFIC_UNION_CTE}
            SELECT 
                d.id, d.name, d.display_name, d.ip, d.icon, d.vendor, d.mac,
                SUM(h.down_rate) as total_down,
                SUM(h.up_rate) as total_up,
                (SUM(h.down_rate) + SUM(h.up_rate)) as total_usage,
                MAX(h.timestamp) as last_seen
            {base_query}
            GROUP BY d.id, d.name, d.display_name, d.ip, d.icon, d.vendor, d.mac
            ORDER BY total_usage DESC
            LIMIT ? OFFSET ?
        """
        
        rows = conn.execute(data_sql, [*bounds, limit, offset]).fetchall()
        
        items = []
        for r in rows:
            items.append({
                "id": r[0],
                "name": r[2] or r[1],
                "ip": r[3],
                "icon": r[4],
                "vendor": r[5],
                "mac": r[6],
                "download": r[7],
                "upload": r[8],
                "total": r[9],
                "last_seen": r[10]
            })
            
        return {
            "items": items,
            "total": total_items,
            "page": page,
            "pages": total_pages
        }
    finally:
        conn.close()

@router.get("/distribution")
def get_device_distribution():
    """
    Returns breakdown of devices by Vendor and Type.
    """
    conn = get_connection()
    try:
        # Vendor Distribution (Top 5 + Others)
        vendor_rows = conn.execute("""
            SELECT vendor, COUNT(*) as count
            FROM devices
            WHERE vendor IS NOT NULL AND vendor != '' AND vendor != 'Unknown'
            GROUP BY vendor
            ORDER BY count DESC
        """).fetchall()
        
        vendors = []
        other_count = 0
        for i, r in enumerate(vendor_rows):
            if i < 5:
                vendors.append({"label": r[0], "value": r[1]})
            else:
                other_count += r[1]
                
        if other_count > 0:
            vendors.append({"label": "Others", "value": other_count})
            
        # Device Type Distribution
        type_rows = conn.execute("""
            SELECT device_type, COUNT(*) as count
            FROM devices
            WHERE device_type IS NOT NULL AND device_type != ''
            GROUP BY device_type
            ORDER BY count DESC
        """).fetchall()
        
        types = [{"label": r[0].capitalize(), "value": r[1]} for r in type_rows]
        
        return {
            "vendors": vendors,
            "types": types
        }
    finally:
        conn.close()

@router.get("/category-usage")
def get_category_usage(range: str = "24h"):
    """
    Returns total traffic volume aggregated by device type.
    """
    conn = get_connection()
    try:
        start_time, end_time, _, _ = get_date_range(range)
        
        sql = f"""
            {_TRAFFIC_UNION_CTE}
            SELECT 
                d.device_type,
                SUM(h.down_rate) as total_down,
                SUM(h.up_rate) as total_up,
                (SUM(h.down_rate) + SUM(h.up_rate)) as total_usage
            FROM traffic_all h
            JOIN devices d ON h.device_id = d.id
            WHERE d.device_type IS NOT NULL AND d.device_type != ''
            GROUP BY d.device_type
            ORDER BY total_usage DESC
        """
        
        rows = conn.execute(sql, [start_time, end_time, start_time, end_time]).fetchall()
        
        items = []
        for r in rows:
            items.append({
                "label": r[0].capitalize(),
                "download": r[1],
                "upload": r[2],
                "total": r[3]
            })
            
        return items
    finally:
        conn.close()

@router.get("/heatmap")
def get_traffic_heatmap(
    time_range: str = Query("24h", alias="range"),
    tz_offset: int = Query(0, ge=-840, le=840),
    include_baseline: bool = Query(True),
):
    """
    Returns aggregated traffic volume by Day of Week and Hour of Day,
    including top 3 devices contributing to each bucket.
    `tz_offset` shifts UTC timestamps by N minutes before bucketing (supports half-hour TZs like +05:30).
    """
    conn = get_connection()
    try:
        start_time, end_time, _, _ = get_date_range(time_range)
        
        # Optimized Fetch: Group by Dow, Hour, AND Device
        # This lets us calculate totals AND find top contributors in one pass
        sql = f"""
            {_TRAFFIC_UNION_CTE}
            SELECT 
                extract('isodow' from (h.timestamp + (CAST(? AS INTEGER) * INTERVAL '1 minute'))) as dow,
                extract('hour' from (h.timestamp + (CAST(? AS INTEGER) * INTERVAL '1 minute'))) as h,
                h.device_id,
                d.name,
                d.display_name,
                SUM(h.down_rate + h.up_rate) as total
            FROM traffic_all h
            LEFT JOIN devices d ON h.device_id = d.id
            GROUP BY 1, 2, 3, 4, 5
        """
        
        rows = conn.execute(
            sql,
            [start_time, end_time, start_time, end_time, tz_offset, tz_offset],
        ).fetchall()
        
        # Python Aggregation
        # matrix[d][h] = { total: 0, devices: [] }
        matrix = [[{"total": 0, "devices": []} for _ in range(24)] for _ in range(7)]
        
        # Temp storage to aggregate per bucket before sorting
        # bucket_map[(d, h)] = [ {name, val}, ... ]
        bucket_devices = {}

        for r in rows:
            if r[0] is not None and r[1] is not None:
                d_idx = int(r[0]) - 1 # 0-6
                h_idx = int(r[1])     # 0-23
                if 0 <= d_idx <= 6 and 0 <= h_idx <= 23:
                    val = r[5] or 0
                    device_name = r[4] or r[3] or "Unknown"
                    
                    # Add to total
                    matrix[d_idx][h_idx]["total"] += val
                    
                    # Add to device list
                    key = (d_idx, h_idx)
                    if key not in bucket_devices: bucket_devices[key] = []
                    bucket_devices[key].append({"id": r[2], "name": device_name, "value": val})

        # Sort and pick top 3 for each bucket
        for (d, h), devices in bucket_devices.items():
            # Sort by value desc
            devices.sort(key=lambda x: x["value"], reverse=True)
            matrix[d][h]["devices"] = devices[:3]

        hour_avg = [0.0] * 24
        if include_baseline:
            for h_idx in range(24):
                vals = [matrix[d_idx][h_idx]["total"] for d_idx in range(7)]
                nonzero = [v for v in vals if v > 0]
                hour_avg[h_idx] = (sum(nonzero) / len(nonzero)) if nonzero else 0.0

        noise_floor = 10 * 1024 * 1024  # 10 MB minimum before flagging spike
        days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        series = []
        
        for i, day in enumerate(days):
            data_points = []
            for h in range(24):
                cell = matrix[i][h]
                val = cell["total"]
                avg = hour_avg[h]
                is_anomaly = bool(
                    include_baseline and avg > 0 and val >= noise_floor and val > 2.0 * avg
                )
                data_points.append({
                    "x": f"{h:02d}:00", 
                    "y": val,
                    "top": cell["devices"],
                    "baseline": round(avg) if include_baseline else None,
                    "ratio": round(val / avg, 1) if (include_baseline and avg > 0) else None,
                    "anomaly": is_anomaly,
                })
            series.append({"name": day, "data": data_points})
            
        return series
    finally:
        conn.close()


@router.get("/status/heatmap")
def get_status_flap_heatmap(
    time_range: str = Query("7d", alias="range"),
    tz_offset: int = Query(0, ge=-840, le=840),
):
    """Day-of-week x hour-of-day offline transition (flap) heatmap from device_status_history."""
    conn = get_connection()
    try:
        start_time, end_time, _, _ = get_date_range(time_range)
        rows = conn.execute(
            """
            SELECT
                extract('isodow' FROM (h.changed_at + (CAST(? AS INTEGER) * INTERVAL '1 minute'))) AS dow,
                extract('hour' FROM (h.changed_at + (CAST(? AS INTEGER) * INTERVAL '1 minute'))) AS hr,
                h.device_id,
                d.name,
                d.display_name,
                COUNT(*) AS cnt
            FROM device_status_history h
            LEFT JOIN devices d ON h.device_id = d.id
            WHERE h.status = 'offline'
              AND h.changed_at >= ? AND h.changed_at <= ?
            GROUP BY 1, 2, 3, 4, 5
            """,
            [tz_offset, tz_offset, start_time, end_time],
        ).fetchall()

        matrix = [[{"total": 0, "devices": []} for _ in range(24)] for _ in range(7)]
        bucket_devices = {}
        for dow, hr, dev_id, name, display_name, cnt in rows:
            if dow is None or hr is None:
                continue
            d_idx, h_idx = int(dow) - 1, int(hr)
            if 0 <= d_idx <= 6 and 0 <= h_idx <= 23:
                c = int(cnt or 0)
                matrix[d_idx][h_idx]["total"] += c
                key = (d_idx, h_idx)
                bucket_devices.setdefault(key, []).append(
                    {"id": dev_id, "name": display_name or name or "Unknown", "value": c}
                )
        for (d_idx, h_idx), devs in bucket_devices.items():
            devs.sort(key=lambda x: x["value"], reverse=True)
            matrix[d_idx][h_idx]["devices"] = devs[:3]

        days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        return [
            {
                "name": day,
                "data": [
                    {"x": f"{h:02d}:00", "y": matrix[i][h]["total"], "top": matrix[i][h]["devices"]}
                    for h in range(24)
                ],
            }
            for i, day in enumerate(days)
        ]
    finally:
        conn.close()


@router.get("/compare")
def compare_devices(
    device_ids: str = Query(..., description="Comma-separated device IDs (max 3)"),
    metric: str = Query("traffic", pattern="^(traffic|dns)$"),
    time_range: str = Query("24h", alias="range"),
):
    """Compare hourly traffic bytes or DNS query volume for up to 3 devices."""
    ids = [d.strip() for d in device_ids.split(",") if d.strip()][:3]
    if not ids:
        return {"metric": metric, "range": time_range, "series": []}

    start_time, end_time, _, trunc_arg = get_date_range(time_range)
    conn_main = get_connection()
    try:
        placeholders = ",".join(["?"] * len(ids))
        dev_rows = conn_main.execute(
            f"SELECT id, name, display_name, ip FROM devices WHERE id IN ({placeholders})",
            ids,
        ).fetchall()
        name_map = {r[0]: (r[2] or r[1] or r[3] or r[0]) for r in dev_rows}

        if metric == "traffic":
            rows = conn_main.execute(
                f"""
                {_TRAFFIC_UNION_CTE}
                SELECT device_id,
                       date_trunc('{trunc_arg}', timestamp) AS bucket,
                       SUM(down_rate + up_rate) AS total
                FROM traffic_all
                WHERE device_id IN ({placeholders})
                GROUP BY 1, 2
                ORDER BY 2 ASC
                """,
                [start_time, end_time, start_time, end_time, *ids],
            ).fetchall()
            grouped = {d: [] for d in ids}
            for dev_id, bucket, total_val in rows:
                grouped.setdefault(dev_id, []).append(
                    {"timestamp": bucket, "value": int(total_val or 0)}
                )
            return {
                "metric": metric,
                "range": time_range,
                "series": [
                    {"device_id": d, "name": name_map.get(d, d), "data": grouped.get(d, [])}
                    for d in ids
                ],
            }
    finally:
        conn_main.close()

    # metric == "dns"
    conn_dns = get_dns_connection()
    try:
        placeholders = ",".join(["?"] * len(ids))
        rows = conn_dns.execute(
            f"""
            WITH dns_all AS (
                SELECT hour AS timestamp, device_id, total_queries
                FROM dns_device_hourly
                WHERE hour >= ? AND hour <= ? AND device_id IN ({placeholders})
                UNION ALL
                SELECT timestamp, device_id, 1 AS total_queries
                FROM dns_logs
                WHERE timestamp >= ? AND timestamp <= ? AND device_id IN ({placeholders})
            )
            SELECT device_id,
                   date_trunc('{trunc_arg}', timestamp) AS bucket,
                   SUM(total_queries) AS total
            FROM dns_all
            GROUP BY 1, 2
            ORDER BY 2 ASC
            """,
            [start_time, end_time, *ids, start_time, end_time, *ids],
        ).fetchall()
        grouped = {d: [] for d in ids}
        for dev_id, bucket, total_val in rows:
            grouped.setdefault(dev_id, []).append(
                {"timestamp": bucket, "value": int(total_val or 0)}
            )
        return {
            "metric": metric,
            "range": time_range,
            "series": [
                {"device_id": d, "name": name_map.get(d, d), "data": grouped.get(d, [])}
                for d in ids
            ],
        }
    finally:
        conn_dns.close()

# --- DNS Analytics ---

@router.get("/dns/stats")
def get_dns_global_stats(range: str = "24h"):
    """
    Returns KPIs: Total Queries, Blocked, Block %, Avg Response Time
    """
    conn = get_dns_connection()
    start_time, end_time, _, _ = get_date_range(range)
    
    try:
        # Total & Blocked (hourly rollups + recent raw; exclude NULL response_time from avg)
        row = conn.execute("""
            WITH dns_all AS (
                SELECT
                    total_queries,
                    blocked_queries,
                    CASE WHEN avg_response_ms IS NOT NULL THEN avg_response_ms * total_queries ELSE 0 END AS ms_sum,
                    CASE WHEN avg_response_ms IS NOT NULL THEN total_queries ELSE 0 END AS ms_count
                FROM dns_device_hourly
                WHERE hour >= ? AND hour <= ?
                UNION ALL
                SELECT
                    1 AS total_queries,
                    CASE WHEN is_blocked = TRUE THEN 1 ELSE 0 END AS blocked_queries,
                    COALESCE(response_time, 0) AS ms_sum,
                    CASE WHEN response_time IS NOT NULL THEN 1 ELSE 0 END AS ms_count
                FROM dns_logs
                WHERE timestamp >= ? AND timestamp <= ?
            )
            SELECT 
                COALESCE(SUM(total_queries), 0), 
                COALESCE(SUM(blocked_queries), 0),
                COALESCE(SUM(ms_sum) / NULLIF(SUM(ms_count), 0), 0)
            FROM dns_all
        """, [start_time, end_time, start_time, end_time]).fetchone()
        
        total = row[0] or 0
        blocked = row[1] or 0
        avg_time = row[2] or 0
        
        block_pct = (blocked / total * 100) if total > 0 else 0
        
        return {
            "total_queries": total,
            "blocked_queries": blocked,
            "block_percentage": round(block_pct, 2),
            "avg_response_time": round(avg_time, 2)
        }
    except Exception as e:
        logger.error(f"DNS Stats Error: {e}")
        return {"total_queries": 0, "blocked_queries": 0, "block_percentage": 0, "avg_response_time": 0}
    finally:
        conn.close()

@router.get("/dns/traffic")
def get_dns_traffic_chart(range: str = "24h"):
    """
    Time series of Queries vs Blocked
    """
    conn = get_dns_connection()
    start_time, end_time, _, trunc = get_date_range(range)
    
    try:
        rows = conn.execute(f"""
            WITH dns_all AS (
                SELECT hour AS timestamp, total_queries, blocked_queries
                FROM dns_device_hourly
                WHERE hour >= ? AND hour <= ?
                UNION ALL
                SELECT timestamp,
                       1 AS total_queries,
                       CASE WHEN is_blocked = TRUE THEN 1 ELSE 0 END AS blocked_queries
                FROM dns_logs
                WHERE timestamp >= ? AND timestamp <= ?
            )
            SELECT 
                date_trunc('{trunc}', timestamp) as bucket,
                SUM(total_queries) as total,
                SUM(blocked_queries) as blocked
            FROM dns_all
            GROUP BY bucket
            ORDER BY bucket ASC
        """, [start_time, end_time, start_time, end_time]).fetchall()
        
        series = []
        for r in rows:
            series.append({
                "timestamp": r[0],
                "total": r[1],
                "blocked": r[2]
            })
            
        return series
    except Exception as e:
        logger.error(f"DNS Chart Error: {e}")
        return []
    finally:
        conn.close()

@router.get("/dns/top-domains")
def get_dns_top_domains(range: str = "24h", limit: int = Query(10, ge=1, le=200), offset: int = Query(0, ge=0), type: str = "all"):
    """
    Top queried domains. type: 'all', 'blocked', 'allowed'
    """
    conn = get_dns_connection()
    start_time, end_time, _, _ = get_date_range(range)
    
    where_clause = "WHERE l.timestamp >= ? AND l.timestamp <= ?"
    if type == "blocked":
        where_clause += " AND l.is_blocked = TRUE"
    elif type == "allowed":
        where_clause += " AND l.is_blocked = FALSE"
        
    try:
        rows = conn.execute(f"""
            SELECT 
                d.domain,
                d.category,
                COUNT(*) as count,
                MODE(l.device_id) as top_device_id
            FROM dns_logs l
            JOIN dns_domains d ON l.domain_id = d.id
            {where_clause}
            GROUP BY d.domain, d.category
            ORDER BY count DESC
            LIMIT ? OFFSET ?
        """, [start_time, end_time, limit, offset]).fetchall()
        
        # Resolve names for top devices
        device_ids = list(set(r[3] for r in rows if r[3]))
        device_map = {}
        if device_ids:
            conn_main = get_connection()
            try:
                dev_rows = conn_main.execute(f"SELECT id, name, display_name, icon, device_type FROM devices WHERE id IN ({','.join(['?']*len(device_ids))})", device_ids).fetchall()
                for dr in dev_rows:
                    device_map[dr[0]] = {
                        "name": dr[2] or dr[1],
                        "icon": dr[3],
                        "type": dr[4]
                    }
            finally:
                conn_main.close()

        return [{
            "domain": r[0], 
            "category": r[1], 
            "count": r[2],
            "top_client_id": r[3],
            "top_client_name": device_map.get(r[3], {}).get("name", "Unknown Device"),
            "top_client_icon": device_map.get(r[3], {}).get("icon"),
            "top_client_type": device_map.get(r[3], {}).get("type")
        } for r in rows]
    except Exception as e:
        logger.error(f"DNS Top Domains Error: {e}")
        return []
    finally:
        conn.close()

@router.get("/dns/top-clients")
def get_dns_top_clients(range: str = "24h", limit: int = Query(10, ge=1, le=200), offset: int = Query(0, ge=0)):
    """
    Top clients by query volume.
    """
    # map device_id to names using Main DB is best, but we are in shared connection mode.
    # Option: Return device_ids and let frontend resolve names from store?
    # Or fetch device mapping from main DB here? 
    # Let's fetch map from main DB.
    
    conn_dns = get_dns_connection()
    conn_main = get_connection()
    start_time, end_time, _, _ = get_date_range(range)
    
    try:
        # Union hourly rollups + recent raw logs so ranges > retention_dns_days remain accurate
        rows = conn_dns.execute("""
            WITH dns_all AS (
                SELECT NULLIF(device_id, '') AS device_id, NULL AS client_ip, total_queries AS cnt
                FROM dns_device_hourly
                WHERE hour >= ? AND hour <= ?
                UNION ALL
                SELECT device_id, client_ip, 1 AS cnt
                FROM dns_logs
                WHERE timestamp >= ? AND timestamp <= ?
            )
            SELECT device_id, MAX(client_ip) AS client_ip, SUM(cnt) AS count
            FROM dns_all
            GROUP BY COALESCE(device_id, client_ip), device_id
            ORDER BY count DESC
            LIMIT ? OFFSET ?
        """, [start_time, end_time, start_time, end_time, limit, offset]).fetchall()
        
        # Batch-resolve device names and IPs (avoid N+1 queries)
        dev_ids = list({r[0] for r in rows if r[0]})
        device_cache = {}
        if dev_ids:
            placeholders = ",".join(["?"] * len(dev_ids))
            d_rows = conn_main.execute(
                f"SELECT id, name, display_name, ip FROM devices WHERE id IN ({placeholders})",
                dev_ids,
            ).fetchall()
            for dr in d_rows:
                device_cache[dr[0]] = {"name": dr[2] or dr[1], "ip": dr[3]}

        results = []
        for r in rows:
            dev_id, ip, count = r[0], r[1], r[2]
            info = device_cache.get(dev_id) or {}
            resolved_ip = info.get("ip") or ip
            name = info.get("name") or resolved_ip
            results.append({"name": name, "ip": resolved_ip, "count": count, "device_id": dev_id})
            
        return results
    except Exception as e:
        logger.error(f"DNS Top Clients Error: {e}")
        return []
    finally:
        conn_dns.close()
        conn_main.close()

def get_date_range(range_str: str, now: Optional[datetime] = None):
    if now is None:
        from app.core.date_utils import get_system_now
        local_now = get_system_now()
        now = local_now.astimezone(timezone.utc) if local_now.tzinfo else utc_now()
        cal_now = local_now if local_now.tzinfo else now
    else:
        cal_now = now
    
    # Defaults
    start = now - timedelta(hours=24)
    end = now
    bucket = "1 hour"
    trunc = "hour"

    if range_str == "24h":
        start = now - timedelta(hours=24)
        bucket = "1 hour"
        trunc = "hour"
    elif range_str == "yesterday":
        yesterday = cal_now - timedelta(days=1)
        start = yesterday.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
        end = yesterday.replace(hour=23, minute=59, second=59, microsecond=999999).astimezone(timezone.utc)
        bucket = "1 hour"
        trunc = "hour"
    elif range_str == "7d":
        start = now - timedelta(days=7)
        bucket = "6 hours"
        trunc = "hour"
    elif range_str == "30d":
        start = now - timedelta(days=30)
        bucket = "1 day"
        trunc = "day"
    elif range_str == "3m":
        start = now - timedelta(days=90)
        bucket = "1 week"
        trunc = "week" # DuckDB supports week? Yes uses isodow or similar, but date_trunc('week',...) works usually
    elif range_str == "mtd":
        start = cal_now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
        bucket = "1 day"
        trunc = "day"
    elif range_str == "last_month":
        # First day of this month in local/calendar TZ
        this_month_first = cal_now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        # Last day of prev month
        prev_month_end = this_month_first - timedelta(seconds=1)
        # First day of prev month
        prev_month_start = prev_month_end.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        start = prev_month_start.astimezone(timezone.utc)
        end = prev_month_end.astimezone(timezone.utc)
        bucket = "1 day"
        trunc = "day"
    elif range_str == "ytd":
        start = cal_now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
        bucket = "1 month"
        trunc = "month" # date_trunc('month',...)
    elif range_str == "1y":
        start = now - timedelta(days=365)
        bucket = "1 month"
        trunc = "month"
    elif range_str == "all":
        start = datetime(2020, 1, 1, tzinfo=timezone.utc) # Arbitrary old date
        bucket = "1 month"
        trunc = "month"
    elif isinstance(range_str, str) and range_str.startswith("custom:"):
        try:
            raw = range_str[len("custom:"):]
            s_str, e_str = raw.split(",", 1)
            def _parse_bound(val: str, is_end: bool) -> datetime:
                val = val.strip()
                if len(val) == 10:  # YYYY-MM-DD
                    dt = datetime.strptime(val, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                    return dt.replace(hour=23, minute=59, second=59, microsecond=999999) if is_end else dt
                dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
                return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

            s_dt = _parse_bound(s_str, False)
            e_dt = _parse_bound(e_str, True)
            if s_dt > e_dt:
                s_dt, e_dt = e_dt, s_dt
            start, end = s_dt, e_dt
            span_days = (end - start).total_seconds() / 86400.0
            if span_days <= 3:
                bucket, trunc = "1 hour", "hour"
            elif span_days <= 90:
                bucket, trunc = "1 day", "day"
            else:
                bucket, trunc = "1 month", "month"
        except Exception:
            pass

    return start, end, bucket, trunc

@router.get("/dns/stats/{device_id}")
def get_device_dns_stats(device_id: str, range: str = "24h"):
    """
    Returns KPIs for a specific device.
    """
    logger.debug(f"Fetching DNS stats for device: {device_id} (range: {range})")
    conn = get_dns_connection()
    start_time, end_time, _, _ = get_date_range(range)
    
    # Get the device IP for fallback matching (incase device_id was NULL during sync)
    conn_main = get_connection()
    dev_row = conn_main.execute("SELECT ip FROM devices WHERE id = ?", [device_id]).fetchone()
    device_ip = dev_row[0] if dev_row else None
    
    where_clause = "(device_id = ?"
    params = [device_id]
    if device_ip:
        where_clause += " OR client_ip = ?"
        params.append(device_ip)
    where_clause += ")"

    try:
        # 1. Total & Blocked (union hourly rollups + recent raw logs)
        res = conn.execute(f"""
            WITH dns_all AS (
                SELECT
                    total_queries,
                    blocked_queries,
                    CASE WHEN avg_response_ms IS NOT NULL THEN avg_response_ms * total_queries ELSE 0 END AS ms_sum,
                    CASE WHEN avg_response_ms IS NOT NULL THEN total_queries ELSE 0 END AS ms_count
                FROM dns_device_hourly
                WHERE device_id = ? AND hour >= ? AND hour <= ?
                UNION ALL
                SELECT
                    1 AS total_queries,
                    CASE WHEN is_blocked = TRUE THEN 1 ELSE 0 END AS blocked_queries,
                    COALESCE(response_time, 0) AS ms_sum,
                    CASE WHEN response_time IS NOT NULL THEN 1 ELSE 0 END AS ms_count
                FROM dns_logs
                WHERE {where_clause} AND timestamp >= ? AND timestamp <= ?
            )
            SELECT 
                COALESCE(SUM(total_queries), 0) as total,
                COALESCE(SUM(blocked_queries), 0) as blocked,
                COALESCE(SUM(ms_sum) / NULLIF(SUM(ms_count), 0), 0) as avg_latency
            FROM dns_all
        """, [device_id, start_time, end_time] + params + [start_time, end_time]).fetchone()
        
        total = res[0] or 0
        blocked = res[1] or 0
        avg_latency = float(res[2] or 0)
        
        return {
            "total": total,
            "blocked": blocked,
            "block_rate": round((blocked / total * 100), 1) if total > 0 else 0,
            "avg_latency": round(avg_latency, 1)
        }
    except Exception as e:
        logger.error(f"Device DNS Stats Error: {e}")
        return {
            "total": 0,
            "blocked": 0,
            "block_rate": 0,
            "avg_latency": 0
        }
    finally:
        conn.close()
        conn_main.close()

@router.get("/dns/logs/{device_id}/count")
def get_device_dns_logs_count(device_id: str):
    """
    Returns total count of DNS logs for a specific device.
    """
    conn = get_dns_connection()
    conn_main = get_connection()
    dev_row = conn_main.execute("SELECT ip FROM devices WHERE id = ?", [device_id]).fetchone()
    device_ip = dev_row[0] if dev_row else None

    where_clause = "(device_id = ?"
    params = [device_id]
    if device_ip:
        where_clause += " OR client_ip = ?"
        params.append(device_ip)
    where_clause += ")"

    try:
        res = conn.execute(f"SELECT COUNT(*) FROM dns_logs WHERE {where_clause}", params).fetchone()
        return {"total": res[0] or 0}
    except Exception as e:
        logger.error(f"Error fetching DNS logs count: {e}")
        return {"total": 0}
    finally:
        conn.close()
        conn_main.close()

@router.get("/dns/logs/{device_id}")
def get_device_dns_logs(device_id: str, limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0)):
    """
    Returns recent DNS queries for a specific device.
    """
    logger.debug(f"Fetching DNS logs for device: {device_id} (limit: {limit})")
    conn = get_dns_connection()
    # Fallback IP matching
    conn_main = get_connection()
    dev_row = conn_main.execute("SELECT ip FROM devices WHERE id = ?", [device_id]).fetchone()
    device_ip = dev_row[0] if dev_row else None

    where_clause = "(device_id = ?"
    params = [device_id]
    if device_ip:
        where_clause += " OR client_ip = ?"
        params.append(device_ip)
    where_clause += ")"

    try:
        # Get logs joined with domains
        rows = conn.execute(f"""
            SELECT 
                l.timestamp,
                d.domain,
                l.status,
                l.response_time,
                l.is_blocked,
                d.category
            FROM dns_logs l
            JOIN dns_domains d ON l.domain_id = d.id
            WHERE {where_clause}
            ORDER BY l.timestamp DESC
            LIMIT ? OFFSET ?
        """, params + [limit, offset]).fetchall()
        
        return [{
            "timestamp": r[0],
            "domain": r[1],
            "status": r[2],
            "response_time": r[3],
            "is_blocked": bool(r[4]),
            "category": r[5]
        } for r in rows]
    except Exception as e:
        logger.error(f"Device DNS Logs Error: {e}")
        return []
    finally:
        conn.close()
        conn_main.close()

@router.get("/dns/query-types")
def get_dns_query_types(range: str = "24h"):
    """
    Returns breakdown of DNS queries by type (A, AAAA, PTR, etc.)
    """
    conn = get_dns_connection()
    start_time, end_time, _, _ = get_date_range(range)
    try:
        rows = conn.execute("""
            SELECT query_type, COUNT(*) as count
            FROM dns_logs
            WHERE timestamp >= ? AND timestamp <= ? AND query_type IS NOT NULL
            GROUP BY query_type
            ORDER BY count DESC
        """, [start_time, end_time]).fetchall()
        
        return [{"label": r[0], "value": r[1]} for r in rows]
    except Exception as e:
        logger.error(f"DNS Query Types Error: {e}")
        return []
    finally:
        conn.close()

@router.get("/dns/risky-devices")
def get_dns_risky_devices(range: str = "24h", limit: int = Query(5, ge=1, le=100)):
    """
    Returns devices with the highest DNS block rates.
    """
    conn_dns = get_dns_connection()
    conn_main = get_connection()
    start_time, end_time, _, _ = get_date_range(range)
    try:
        # Get devices with at least 10 queries to avoid noise (hourly rollups + recent raw)
        rows = conn_dns.execute("""
            WITH dns_all AS (
                SELECT device_id, total_queries, blocked_queries
                FROM dns_device_hourly
                WHERE hour >= ? AND hour <= ? AND device_id != ''
                UNION ALL
                SELECT device_id,
                       1 AS total_queries,
                       CASE WHEN is_blocked = TRUE THEN 1 ELSE 0 END AS blocked_queries
                FROM dns_logs
                WHERE timestamp >= ? AND timestamp <= ? AND device_id IS NOT NULL
            )
            SELECT 
                device_id,
                SUM(total_queries) as total,
                SUM(blocked_queries) as blocked
            FROM dns_all
            GROUP BY device_id
            HAVING SUM(total_queries) >= 10
            ORDER BY (CAST(SUM(blocked_queries) AS FLOAT) / SUM(total_queries)) DESC
            LIMIT ?
        """, [start_time, end_time, start_time, end_time, limit]).fetchall()
        
        dev_ids = list({r[0] for r in rows if r[0]})
        dev_map = {}
        if dev_ids:
            placeholders = ",".join(["?"] * len(dev_ids))
            d_rows = conn_main.execute(
                f"SELECT id, name, display_name, icon, ip FROM devices WHERE id IN ({placeholders})",
                dev_ids,
            ).fetchall()
            for dr in d_rows:
                dev_map[dr[0]] = (dr[2] or dr[1], dr[3], dr[4])

        results = []
        for r in rows:
            dev_id, total, blocked = r
            info = dev_map.get(dev_id)
            if info:
                results.append({
                    "id": dev_id,
                    "name": info[0],
                    "icon": info[1],
                    "ip": info[2],
                    "total": total,
                    "blocked": blocked,
                    "block_rate": round((blocked / total * 100), 1) if total > 0 else 0
                })
        return results
    except Exception as e:
        logger.error(f"DNS Risky Devices Error: {e}")
        return []
    finally:
        conn_dns.close()
        conn_main.close()

@router.get("/summary")
def get_analytics_summary():
    """
    Consolidated summary for the Dashboard (24h default)
    """
    conn_main = get_connection()
    conn_dns = get_dns_connection()
    
    now = utc_now()
    start_24h = now - timedelta(hours=24)
    
    try:
        # 1. Traffic Totals (raw + hourly rollups)
        traffic_row = conn_main.execute("""
            SELECT SUM(down_rate), SUM(up_rate)
            FROM (
                SELECT down_rate, up_rate FROM device_traffic_hourly WHERE hour >= ?
                UNION ALL
                SELECT down_rate, up_rate FROM device_traffic_history WHERE timestamp >= ?
            ) t
        """, [start_24h, start_24h]).fetchone()
        
        # 2. DNS Totals (raw + hourly rollups)
        dns_row = conn_dns.execute("""
            SELECT COALESCE(SUM(total_queries), 0), COALESCE(SUM(blocked_queries), 0)
            FROM (
                SELECT total_queries, blocked_queries FROM dns_device_hourly WHERE hour >= ?
                UNION ALL
                SELECT 1 AS total_queries, CASE WHEN is_blocked = TRUE THEN 1 ELSE 0 END AS blocked_queries
                FROM dns_logs WHERE timestamp >= ?
            ) d
        """, [start_24h, start_24h]).fetchone()

        top_client_row = conn_dns.execute("""
            SELECT device_id
            FROM (
                SELECT device_id, total_queries AS cnt FROM dns_device_hourly WHERE hour >= ? AND device_id IS NOT NULL AND device_id != ''
                UNION ALL
                SELECT device_id, 1 AS cnt FROM dns_logs WHERE timestamp >= ? AND device_id IS NOT NULL AND device_id != ''
            ) c
            GROUP BY device_id
            ORDER BY SUM(cnt) DESC
            LIMIT 1
        """, [start_24h, start_24h]).fetchone()
        
        total_queries = dns_row[0] or 0
        blocked_queries = dns_row[1] or 0
        top_client_id = top_client_row[0] if top_client_row else None
        
        top_client_name = "None"
        if top_client_id:
            c_row = conn_main.execute("SELECT name, display_name FROM devices WHERE id = ?", [top_client_id]).fetchone()
            if c_row:
                top_client_name = c_row[1] or c_row[0]

        return {
            "traffic": {
                "download": traffic_row[0] or 0,
                "upload": traffic_row[1] or 0
            },
            "dns": {
                "total": total_queries,
                "blocked": blocked_queries,
                "block_rate": round((blocked_queries / total_queries * 100), 1) if total_queries > 0 else 0,
                "top_client": top_client_name
            }
        }
    except Exception as e:
        logger.error(f"Summary Error: {e}")
        return {}
    finally:
        conn_dns.close()
        conn_main.close()

@router.get("/dns/logs")
def get_global_dns_logs(limit: int = Query(50, ge=1, le=500), page: int = Query(1, ge=1), search: Optional[str] = None, is_blocked: Optional[bool] = None):
    """
    Returns paginated global DNS query logs.
    """
    conn_dns = get_dns_connection()
    conn_main = get_connection()
    try:
        offset = (page - 1) * limit
        where_clauses = []
        params = []

        if search:
            where_clauses.append("d.domain LIKE ?")
            params.append(f"%{search.lower()}%")

        if is_blocked is not None:
            where_clauses.append("l.is_blocked = ?")
            params.append(is_blocked)

        where_str = ""
        if where_clauses:
            where_str = "WHERE " + " AND ".join(where_clauses)

        # Get total count
        count_sql = f"""
            SELECT COUNT(*) 
            FROM dns_logs l
            JOIN dns_domains d ON l.domain_id = d.id
            {where_str}
        """
        total_count = conn_dns.execute(count_sql, params).fetchone()[0]
        total_pages = (total_count + limit - 1) // limit

        # Get paginated data
        data_sql = f"""
            SELECT 
                l.timestamp,
                d.domain,
                l.status,
                l.response_time,
                l.is_blocked,
                d.category,
                l.client_ip,
                l.device_id
            FROM dns_logs l
            JOIN dns_domains d ON l.domain_id = d.id
            {where_str}
            ORDER BY l.timestamp DESC
            LIMIT ? OFFSET ?
        """
        rows = conn_dns.execute(data_sql, params + [limit, offset]).fetchall()

        # Cache device mapping for names
        device_ids = list(set(r[7] for r in rows if r[7]))
        device_map = {}
        if device_ids:
            dev_rows = conn_main.execute(
                f"SELECT id, name, display_name FROM devices WHERE id IN ({','.join(['?']*len(device_ids))})", 
                device_ids
            ).fetchall()
            for dr in dev_rows:
                device_map[dr[0]] = dr[2] or dr[1]

        items = []
        for r in rows:
            items.append({
                "timestamp": r[0].isoformat() if r[0] else None,
                "domain": r[1],
                "status": r[2],
                "response_time": r[3],
                "is_blocked": bool(r[4]),
                "category": r[5],
                "client_ip": r[6],
                "device_id": r[7],
                "device_name": device_map.get(r[7]) if r[7] else None
            })

        return {
            "items": items,
            "total": total_count,
            "page": page,
            "total_pages": total_pages
        }
    except Exception as e:
        logger.error(f"Global DNS Logs Error: {e}")
        return {
            "items": [],
            "total": 0,
            "page": page,
            "total_pages": 1
        }
    finally:
        conn_dns.close()
        conn_main.close()

@router.get("/security/untrusted")
def get_security_untrusted(page: int = Query(1, ge=1), limit: int = Query(10, ge=1, le=200)):
    conn = get_connection()
    try:
        offset = (page - 1) * limit
        count = conn.execute("SELECT COUNT(*) FROM devices WHERE is_trusted = FALSE AND status = 'online'").fetchone()[0]
        
        rows = conn.execute("""
            SELECT id, ip, mac, name, display_name, vendor, icon, device_type, brand, brand_icon, last_seen
            FROM devices 
            WHERE is_trusted = FALSE AND status = 'online'
            ORDER BY last_seen DESC
            LIMIT ? OFFSET ?
        """, [limit, offset]).fetchall()
        
        keys = ["id", "ip", "mac", "name", "display_name", "vendor", "icon", "device_type", "brand", "brand_icon", "last_seen"]
        items = [dict(zip(keys, r)) for r in rows]
        
        return { "items": items, "total": count, "page": page, "pages": (count + limit - 1) // limit }
    finally:
        conn.close()

@router.get("/security/blocked")
def get_security_blocked(page: int = Query(1, ge=1), limit: int = Query(10, ge=1, le=200)):
    conn = get_connection()
    try:
        offset = (page - 1) * limit
        base_where = "WHERE is_blocked = TRUE OR is_manual_block = TRUE OR is_scheduled_block = TRUE OR is_quota_exceeded = TRUE"
        count = conn.execute(f"SELECT COUNT(*) FROM devices {base_where}").fetchone()[0]
        
        rows = conn.execute(f"""
            SELECT id, ip, mac, name, display_name, vendor, icon, device_type, brand, brand_icon, 
                   is_manual_block, is_scheduled_block, is_quota_exceeded, is_blocked
            FROM devices 
            {base_where}
            ORDER BY last_seen DESC
            LIMIT ? OFFSET ?
        """, [limit, offset]).fetchall()
        
        keys = ["id", "ip", "mac", "name", "display_name", "vendor", "icon", "device_type", "brand", "brand_icon", "is_manual_block", "is_scheduled_block", "is_quota_exceeded", "is_blocked"]
        items = [dict(zip(keys, r)) for r in rows]
        
        return { "items": items, "total": count, "page": page, "pages": (count + limit - 1) // limit }
    finally:
        conn.close()

@router.get("/security/new-devices")
def get_security_new_devices(page: int = Query(1, ge=1), limit: int = Query(10, ge=1, le=200)):
    conn = get_connection()
    try:
        offset = (page - 1) * limit
        import datetime
        seven_days_ago = utc_now() - datetime.timedelta(days=7)
        
        count = conn.execute("SELECT COUNT(*) FROM devices WHERE first_seen >= ?", [seven_days_ago]).fetchone()[0]
        
        rows = conn.execute("""
            SELECT id, ip, mac, name, display_name, vendor, icon, device_type, brand, brand_icon, first_seen
            FROM devices 
            WHERE first_seen >= ?
            ORDER BY first_seen DESC
            LIMIT ? OFFSET ?
        """, [seven_days_ago, limit, offset]).fetchall()
        
        keys = ["id", "ip", "mac", "name", "display_name", "vendor", "icon", "device_type", "brand", "brand_icon", "first_seen"]
        items = [dict(zip(keys, r)) for r in rows]
        
        return { "items": items, "total": count, "page": page, "pages": (count + limit - 1) // limit }
    finally:
        conn.close()

@router.get("/security/risky-ports")
def get_security_risky_ports(page: int = Query(1, ge=1), limit: int = Query(10, ge=1, le=200)):
    conn = get_connection()
    try:
        offset = (page - 1) * limit
        risky_ports_list = [21, 22, 23, 135, 139, 445, 3389]
        placeholders = ','.join(['?'] * len(risky_ports_list))
        
        count = conn.execute(f"SELECT COUNT(*) FROM device_ports WHERE port IN ({placeholders})", risky_ports_list).fetchone()[0]
        
        params = risky_ports_list + [limit, offset]
        rows = conn.execute(f"""
            SELECT d.id, d.ip, d.name, d.display_name, d.icon, d.vendor, p.port, p.protocol, p.service
            FROM device_ports p
            JOIN devices d ON p.device_id = d.id
            WHERE p.port IN ({placeholders})
            ORDER BY d.ip, p.port
            LIMIT ? OFFSET ?
        """, params).fetchall()
        
        keys = ["id", "ip", "name", "display_name", "icon", "vendor", "port", "protocol", "service"]
        items = [dict(zip(keys, r)) for r in rows]
        
        return { "items": items, "total": count, "page": page, "pages": (count + limit - 1) // limit }
    finally:
        conn.close()


@router.get("/security/exposures")
def get_security_exposures_endpoint():
    """Return live OpenWrt WAN→LAN port forwards and firewall rules correlated with LAN devices."""
    from app.services.exposure import get_security_exposures
    return get_security_exposures()


@router.get("/security/score")
def get_security_health_score():
    """Compute a deterministic 0–100 Network Health Score with prioritized remediation items."""
    conn = get_connection()
    try:
        untrusted_online = int(conn.execute(
            "SELECT COUNT(*) FROM devices WHERE status = 'online' AND is_trusted = FALSE"
        ).fetchone()[0] or 0)
        risky_ports = int(conn.execute(
            "SELECT COUNT(*) FROM device_ports WHERE port IN (21, 23, 135, 139, 445, 3389)"
        ).fetchone()[0] or 0)
        port_drift_7d = int(conn.execute(
            "SELECT COUNT(*) FROM notifications WHERE event_type = 'port_drift' AND created_at >= now() - INTERVAL '7 days'"
        ).fetchone()[0] or 0)

        stale_days = 20
        try:
            s_row = conn.execute("SELECT value FROM config WHERE key = 'stale_device_days'").fetchone()
            if s_row and s_row[0] is not None and str(s_row[0]).strip() != "":
                stale_days = max(0, int(str(s_row[0]).strip()))
        except Exception:
            pass
        stale_count = 0
        if stale_days > 0:
            stale_count = int(conn.execute(
                "SELECT COUNT(*) FROM devices WHERE status = 'offline' AND last_seen IS NOT NULL AND last_seen <= now() - (? * INTERVAL '1 day')",
                [stale_days],
            ).fetchone()[0] or 0)

        down_monitors = 0
        try:
            down_monitors = int(conn.execute("""
                SELECT COUNT(*) FROM (
                    SELECT monitor_id, up,
                           ROW_NUMBER() OVER (PARTITION BY monitor_id ORDER BY timestamp DESC) AS rn
                    FROM service_monitor_history
                ) t WHERE rn = 1 AND up = FALSE
            """).fetchone()[0] or 0)
        except Exception:
            pass

        score = 100
        deductions = []

        if untrusted_online > 0:
            pen = min(25, untrusted_online * 5)
            score -= pen
            deductions.append({
                "id": "untrusted_online",
                "label": f"{untrusted_online} untrusted online device(s)",
                "penalty": pen,
                "severity": "medium",
                "route": "/security",
            })
        if risky_ports > 0:
            pen = min(25, risky_ports * 6)
            score -= pen
            deductions.append({
                "id": "risky_ports",
                "label": f"{risky_ports} risky open port(s) exposed (Telnet/FTP/SMB/RDP)",
                "penalty": pen,
                "severity": "high",
                "route": "/security",
            })
        if port_drift_7d > 0:
            pen = min(20, port_drift_7d * 10)
            score -= pen
            deductions.append({
                "id": "port_drift",
                "label": f"{port_drift_7d} port-drift event(s) in last 7 days",
                "penalty": pen,
                "severity": "high",
                "route": "/logs?tab=connectivity",
            })
        if down_monitors > 0:
            pen = min(20, down_monitors * 10)
            score -= pen
            deductions.append({
                "id": "service_down",
                "label": f"{down_monitors} monitored homelab service(s) down",
                "penalty": pen,
                "severity": "high",
                "route": "/analytics?tab=traffic",
            })
        if stale_count > 0:
            pen = min(10, stale_count * 2)
            score -= pen
            deductions.append({
                "id": "stale_devices",
                "label": f"{stale_count} stale offline device(s) (≥ {stale_days}d)",
                "penalty": pen,
                "severity": "low",
                "route": "/devices/lifecycle?tab=stale",
            })

        score = max(0, min(100, score))
        grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
        return {
            "score": score,
            "grade": grade,
            "deductions": deductions,
        }
    finally:
        conn.close()
