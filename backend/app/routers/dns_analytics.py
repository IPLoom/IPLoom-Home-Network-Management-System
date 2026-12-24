"""Deep DNS analytics endpoints: resolver health, NOD, eTLD+1 rollups, and threat/behavior anomalies."""

import logging
from datetime import timedelta
from typing import Dict, Any, List, Optional

from fastapi import APIRouter, Query

from app.core.date_utils import now as utc_now
from app.core.db import get_connection
from app.core.dns_db import get_dns_connection
from app.routers.analytics import get_date_range
from app.services.dns_analysis import (
    DOH_BYPASS_DOMAINS,
    classify_domain_category,
    extract_etld1,
    leftmost_label,
    shannon_entropy,
)

logger = logging.getLogger(__name__)

router = APIRouter()


def _resolve_device_map(device_ids: List[str]) -> Dict[str, Dict[str, Any]]:
    ids = list({d for d in device_ids if d})
    if not ids:
        return {}
    conn_main = get_connection()
    try:
        placeholders = ",".join(["?"] * len(ids))
        rows = conn_main.execute(
            f"SELECT id, name, display_name, icon, ip, device_type FROM devices WHERE id IN ({placeholders})",
            ids,
        ).fetchall()
        return {
            r[0]: {
                "id": r[0],
                "name": r[2] or r[1] or r[4] or "Unknown",
                "icon": r[3],
                "ip": r[4],
                "device_type": r[5],
            }
            for r in rows
        }
    finally:
        conn_main.close()


@router.get("/health")
def get_dns_health(range: str = "24h"):
    """Resolver health: cache hit %, latency percentiles (p50/p95/p99), rcodes, upstreams, protocols, categories."""
    conn = get_dns_connection()
    start_time, end_time, _, _ = get_date_range(range)
    try:
        # 1. Latency percentiles & cache hit rate from raw logs
        perf = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                COUNT(CASE WHEN cached = TRUE THEN 1 END) AS cached_cnt,
                AVG(response_time) AS avg_ms,
                quantile_cont(response_time, 0.50) AS p50_ms,
                quantile_cont(response_time, 0.95) AS p95_ms,
                quantile_cont(response_time, 0.99) AS p99_ms
            FROM dns_logs
            WHERE timestamp >= ? AND timestamp <= ?
            """,
            [start_time, end_time],
        ).fetchone()

        total = int(perf[0] or 0)
        cached_cnt = int(perf[1] or 0)
        cache_hit_rate = round((cached_cnt / total * 100), 1) if total > 0 else 0.0

        # 2. Rcode breakdown
        rcode_rows = conn.execute(
            """
            SELECT
                COALESCE(
                    NULLIF(UPPER(rcode), ''),
                    CASE
                        WHEN UPPER(COALESCE(status, '')) LIKE '%NXDOMAIN%' THEN 'NXDOMAIN'
                        WHEN UPPER(COALESCE(status, '')) LIKE '%SERVFAIL%' THEN 'SERVFAIL'
                        WHEN UPPER(COALESCE(status, '')) LIKE '%REFUSED%' THEN 'REFUSED'
                        ELSE 'NOERROR'
                    END
                ) AS rc,
                COUNT(*) AS cnt
            FROM dns_logs
            WHERE timestamp >= ? AND timestamp <= ?
            GROUP BY rc
            ORDER BY cnt DESC
            LIMIT 10
            """,
            [start_time, end_time],
        ).fetchall()
        rcodes = [
            {
                "label": r[0],
                "count": int(r[1]),
                "percentage": round((r[1] / total * 100), 1) if total > 0 else 0.0,
            }
            for r in rcode_rows
        ]

        # 3. Upstream breakdown
        upstream_rows = conn.execute(
            """
            SELECT
                COALESCE(NULLIF(upstream, ''), CASE WHEN cached = TRUE THEN 'cache' ELSE 'local / unknown' END) AS up,
                COUNT(*) AS cnt,
                AVG(response_time) AS avg_ms,
                quantile_cont(response_time, 0.95) AS p95_ms
            FROM dns_logs
            WHERE timestamp >= ? AND timestamp <= ?
            GROUP BY up
            ORDER BY cnt DESC
            LIMIT 10
            """,
            [start_time, end_time],
        ).fetchall()
        upstreams = [
            {
                "upstream": r[0],
                "count": int(r[1]),
                "avg_ms": round(float(r[2] or 0), 1),
                "p95_ms": round(float(r[3] or 0), 1),
            }
            for r in upstream_rows
        ]

        # 4. Client protocol breakdown (plain vs DoH/DoT/DoQ)
        proto_rows = conn.execute(
            """
            SELECT COALESCE(NULLIF(LOWER(client_proto), ''), 'plain') AS proto, COUNT(*) AS cnt
            FROM dns_logs
            WHERE timestamp >= ? AND timestamp <= ?
            GROUP BY proto
            ORDER BY cnt DESC
            """,
            [start_time, end_time],
        ).fetchall()
        protocols = [{"label": r[0].upper(), "count": int(r[1])} for r in proto_rows]

        # 5. Category breakdown
        cat_rows = conn.execute(
            """
            SELECT
                COALESCE(NULLIF(d.category, ''), 'General') AS cat,
                COUNT(*) AS cnt,
                COUNT(CASE WHEN l.is_blocked = TRUE THEN 1 END) AS blocked_cnt
            FROM dns_logs l
            JOIN dns_domains d ON l.domain_id = d.id
            WHERE l.timestamp >= ? AND l.timestamp <= ?
            GROUP BY cat
            ORDER BY cnt DESC
            LIMIT 12
            """,
            [start_time, end_time],
        ).fetchall()
        cat_agg: Dict[str, Dict[str, int]] = {}
        for raw_cat, cnt, blk in cat_rows:
            clean_cat = classify_domain_category(None, fallback=raw_cat)
            bucket = cat_agg.setdefault(clean_cat, {"label": clean_cat, "count": 0, "blocked": 0})
            bucket["count"] += int(cnt)
            bucket["blocked"] += int(blk)
        categories = sorted(cat_agg.values(), key=lambda x: x["count"], reverse=True)[:12]

        return {
            "total_queries": total,
            "cached_queries": cached_cnt,
            "cache_hit_rate": cache_hit_rate,
            "latency_ms": {
                "avg": round(float(perf[2] or 0), 1),
                "p50": round(float(perf[3] or 0), 1),
                "p95": round(float(perf[4] or 0), 1),
                "p99": round(float(perf[5] or 0), 1),
            },
            "rcodes": rcodes,
            "upstreams": upstreams,
            "protocols": protocols,
            "categories": categories,
        }
    except Exception as e:
        logger.error(f"DNS Health Error: {e}")
        return {
            "total_queries": 0,
            "cached_queries": 0,
            "cache_hit_rate": 0.0,
            "latency_ms": {"avg": 0.0, "p50": 0.0, "p95": 0.0, "p99": 0.0},
            "rcodes": [],
            "upstreams": [],
            "protocols": [],
            "categories": [],
        }
    finally:
        conn.close()


@router.get("/new-domains")
def get_new_domains(range: str = "24h", limit: int = Query(50, ge=1, le=200)):
    """Newly Observed Domains (NOD): domains whose first_seen falls inside the selected window."""
    conn = get_dns_connection()
    start_time, end_time, _, _ = get_date_range(range)
    try:
        rows = conn.execute(
            """
            SELECT
                d.domain,
                d.etld1,
                d.category,
                d.is_blocked,
                d.first_seen,
                COUNT(l.timestamp) AS query_count,
                COUNT(DISTINCT COALESCE(l.device_id, l.client_ip)) AS device_count,
                MODE(l.device_id) AS top_device_id,
                MODE(l.client_ip) AS top_client_ip
            FROM dns_domains d
            JOIN dns_logs l ON l.domain_id = d.id
            WHERE d.first_seen >= ? AND d.first_seen <= ?
              AND l.timestamp >= ? AND l.timestamp <= ?
            GROUP BY d.domain, d.etld1, d.category, d.is_blocked, d.first_seen
            ORDER BY d.first_seen DESC
            LIMIT ?
            """,
            [start_time, end_time, start_time, end_time, limit],
        ).fetchall()

        dev_map = _resolve_device_map([r[7] for r in rows if r[7]])
        items = []
        for r in rows:
            domain, etld1, cat, is_blocked, first_seen, q_cnt, d_cnt, top_dev_id, top_ip = r
            dev = dev_map.get(top_dev_id, {})
            items.append({
                "domain": domain,
                "etld1": etld1 or extract_etld1(domain),
                "category": classify_domain_category(domain, fallback=cat, is_blocked=bool(is_blocked)),
                "is_blocked": bool(is_blocked),
                "first_seen": first_seen.isoformat() if first_seen else None,
                "query_count": int(q_cnt),
                "device_count": int(d_cnt),
                "top_device_id": top_dev_id,
                "top_device_name": dev.get("name") or top_ip or "Unknown",
                "top_device_icon": dev.get("icon"),
                "top_client_ip": top_ip,
            })
        return items
    except Exception as e:
        logger.error(f"DNS New Domains Error: {e}")
        return []
    finally:
        conn.close()


@router.get("/root-domains")
def get_root_domains(
    range: str = "24h",
    type: str = "all",
    limit: int = Query(25, ge=1, le=200),
):
    """Aggregate queries by registered root domain (eTLD+1) with subdomain & client counts."""
    conn = get_dns_connection()
    start_time, end_time, _, _ = get_date_range(range)
    where_clause = "WHERE l.timestamp >= ? AND l.timestamp <= ?"
    if type == "blocked":
        where_clause += " AND l.is_blocked = TRUE"
    elif type == "allowed":
        where_clause += " AND l.is_blocked = FALSE"

    try:
        rows = conn.execute(
            f"""
            SELECT
                COALESCE(NULLIF(d.etld1, ''), d.domain) AS root_domain,
                COUNT(*) AS total_queries,
                COUNT(CASE WHEN l.is_blocked = TRUE THEN 1 END) AS blocked_queries,
                COUNT(DISTINCT d.domain) AS unique_subdomains,
                COUNT(DISTINCT COALESCE(l.device_id, l.client_ip)) AS unique_devices,
                MODE(d.category) AS category,
                MODE(l.device_id) AS top_device_id,
                MODE(l.client_ip) AS top_client_ip
            FROM dns_logs l
            JOIN dns_domains d ON l.domain_id = d.id
            {where_clause}
            GROUP BY root_domain
            ORDER BY total_queries DESC
            LIMIT ?
            """,
            [start_time, end_time, limit],
        ).fetchall()

        dev_map = _resolve_device_map([r[6] for r in rows if r[6]])
        results = []
        for r in rows:
            root_dom, total_q, blocked_q, uniq_sub, uniq_dev, cat, top_dev_id, top_ip = r
            dev = dev_map.get(top_dev_id, {})
            results.append({
                "root_domain": root_dom,
                "total_queries": int(total_q),
                "blocked_queries": int(blocked_q),
                "block_rate": round((blocked_q / total_q * 100), 1) if total_q > 0 else 0.0,
                "unique_subdomains": int(uniq_sub),
                "unique_devices": int(uniq_dev),
                "category": classify_domain_category(root_dom, fallback=cat, is_blocked=(blocked_q > 0 and blocked_q == total_q)),
                "top_device_id": top_dev_id,
                "top_device_name": dev.get("name") or top_ip or "Unknown",
                "top_device_icon": dev.get("icon"),
            })
        return results
    except Exception as e:
        logger.error(f"DNS Root Domains Error: {e}")
        return []
    finally:
        conn.close()


@router.get("/apps")
def get_dns_apps_endpoint(
    time_range: str = Query("7d", alias="range"),
    device_id: Optional[str] = Query(default=None),
    group_id: Optional[str] = Query(default=None),
    limit: int = Query(12, ge=1, le=30),
    tz_offset: int = Query(0, ge=-840, le=840),
):
    """Aggregate dns_logs into friendly app buckets with 5-min active-window estimates."""
    from app.routers.analytics import get_date_range
    from app.services.dns_apps import get_dns_app_usage

    start_dt, end_dt, *_ = get_date_range(time_range)
    return get_dns_app_usage(
        start_dt=start_dt,
        end_dt=end_dt,
        device_id=device_id,
        group_id=group_id,
        limit=limit,
        tz_offset=tz_offset,
    )


@router.get("/anomalies")
def get_dns_anomalies(range: str = "24h"):
    """Detect high-signal DNS anomalies: NXDOMAIN/DGA spikes, tunneling, beaconing, DoH bypass, volume spikes."""
    conn = get_dns_connection()
    now = utc_now()
    start_time, end_time, _, _ = get_date_range(range, now)

    nxdomain_spikes: List[Dict[str, Any]] = []
    tunneling_suspects: List[Dict[str, Any]] = []
    beaconing: List[Dict[str, Any]] = []
    doh_bypass: List[Dict[str, Any]] = []
    volume_spikes: List[Dict[str, Any]] = []
    all_dev_ids: List[str] = []

    try:
        # 1. High NXDOMAIN ratio per device (DGA / misconfigured app)
        nx_rows = conn.execute(
            """
            SELECT
                l.device_id,
                MAX(l.client_ip) AS client_ip,
                COUNT(*) AS total,
                COUNT(CASE WHEN UPPER(COALESCE(l.rcode, l.status, '')) LIKE '%NXDOMAIN%' THEN 1 END) AS nx_cnt,
                COUNT(DISTINCT CASE WHEN UPPER(COALESCE(l.rcode, l.status, '')) LIKE '%NXDOMAIN%' THEN d.domain END) AS uniq_nx
            FROM dns_logs l
            JOIN dns_domains d ON l.domain_id = d.id
            WHERE l.timestamp >= ? AND l.timestamp <= ?
            GROUP BY l.device_id
            HAVING COUNT(*) >= 20
               AND (CAST(COUNT(CASE WHEN UPPER(COALESCE(l.rcode, l.status, '')) LIKE '%NXDOMAIN%' THEN 1 END) AS DOUBLE) / COUNT(*)) >= 0.20
            ORDER BY nx_cnt DESC
            LIMIT 10
            """,
            [start_time, end_time],
        ).fetchall()
        for dev_id, ip, total, nx_cnt, uniq_nx in nx_rows:
            if dev_id:
                all_dev_ids.append(dev_id)
            rate = round((nx_cnt / total * 100), 1)
            nxdomain_spikes.append({
                "device_id": dev_id,
                "client_ip": ip,
                "total_queries": int(total),
                "nxdomain_queries": int(nx_cnt),
                "unique_nxdomains": int(uniq_nx),
                "nxdomain_rate": rate,
                "severity": "high" if (rate >= 40 and uniq_nx >= 15) else "medium",
            })

        # 2. Tunneling / Exfiltration heuristics
        # 2a. Long or deep domains -> evaluate leftmost-label Shannon entropy
        cand_rows = conn.execute(
            """
            SELECT
                d.domain,
                COALESCE(NULLIF(d.etld1, ''), d.domain) AS root_domain,
                COUNT(*) AS cnt,
                MODE(l.device_id) AS top_device_id,
                MODE(l.client_ip) AS top_client_ip
            FROM dns_logs l
            JOIN dns_domains d ON l.domain_id = d.id
            WHERE l.timestamp >= ? AND l.timestamp <= ?
              AND (LENGTH(d.domain) >= 45 OR COALESCE(d.subdomain_depth, 0) >= 3)
              AND d.domain NOT LIKE '%.arpa'
              AND d.domain NOT LIKE '%.local'
            GROUP BY d.domain, root_domain
            ORDER BY LENGTH(d.domain) DESC, cnt DESC
            LIMIT 200
            """,
            [start_time, end_time],
        ).fetchall()
        seen_tunnel_keys = set()
        for domain, etld1, cnt, dev_id, ip in cand_rows:
            lbl = leftmost_label(domain)
            ent = round(shannon_entropy(lbl), 2)
            is_long = len(domain) >= 60
            is_high_ent = len(lbl) >= 16 and ent >= 3.8
            if is_long or is_high_ent:
                if dev_id:
                    all_dev_ids.append(dev_id)
                key = (domain, dev_id)
                if key not in seen_tunnel_keys:
                    seen_tunnel_keys.add(key)
                    tunneling_suspects.append({
                        "domain": domain,
                        "etld1": etld1,
                        "reason": "High-entropy label" if is_high_ent else "Excessive length",
                        "entropy": ent,
                        "domain_len": len(domain),
                        "query_count": int(cnt),
                        "device_id": dev_id,
                        "client_ip": ip,
                        "severity": "high" if (is_high_ent and is_long) else "medium",
                    })
                if len(tunneling_suspects) >= 10:
                    break

        # 2b. High unique subdomains per eTLD+1
        sub_burst_rows = conn.execute(
            """
            SELECT
                COALESCE(NULLIF(d.etld1, ''), d.domain) AS root_domain,
                COUNT(DISTINCT d.domain) AS uniq_subs,
                COUNT(*) AS cnt,
                MODE(l.device_id) AS top_device_id,
                MODE(l.client_ip) AS top_client_ip
            FROM dns_logs l
            JOIN dns_domains d ON l.domain_id = d.id
            WHERE l.timestamp >= ? AND l.timestamp <= ?
              AND d.domain NOT LIKE '%.arpa'
              AND d.domain NOT LIKE '%.local'
            GROUP BY root_domain
            HAVING COUNT(DISTINCT d.domain) >= 25
            ORDER BY uniq_subs DESC
            LIMIT 5
            """,
            [start_time, end_time],
        ).fetchall()
        for etld1, uniq_subs, cnt, dev_id, ip in sub_burst_rows:
            if dev_id:
                all_dev_ids.append(dev_id)
            tunneling_suspects.append({
                "domain": f"*.{etld1}",
                "etld1": etld1,
                "reason": f"{int(uniq_subs)} unique subdomains",
                "entropy": None,
                "domain_len": len(etld1),
                "query_count": int(cnt),
                "device_id": dev_id,
                "client_ip": ip,
                "severity": "high" if uniq_subs >= 60 else "medium",
            })

        # 3. Beaconing / periodic polling (low inter-arrival jitter)
        beacon_rows = conn.execute(
            """
            WITH ordered AS (
                SELECT
                    l.device_id,
                    l.client_ip,
                    COALESCE(NULLIF(d.etld1, ''), d.domain) AS etld1,
                    EPOCH(l.timestamp) - EPOCH(LAG(l.timestamp) OVER (
                        PARTITION BY COALESCE(l.device_id, l.client_ip), COALESCE(NULLIF(d.etld1, ''), d.domain)
                        ORDER BY l.timestamp
                    )) AS delta_s
                FROM dns_logs l
                JOIN dns_domains d ON l.domain_id = d.id
                WHERE l.timestamp >= ? AND l.timestamp <= ?
                  AND d.domain NOT LIKE '%.arpa'
                  AND d.domain NOT LIKE '%.local'
            )
            SELECT
                device_id,
                MAX(client_ip) AS client_ip,
                etld1,
                COUNT(*) + 1 AS query_count,
                AVG(delta_s) AS avg_interval_s,
                STDDEV_POP(delta_s) AS std_interval_s
            FROM ordered
            WHERE delta_s IS NOT NULL AND delta_s > 0
            GROUP BY device_id, etld1
            HAVING COUNT(*) >= 19
               AND AVG(delta_s) >= 5
               AND (STDDEV_POP(delta_s) / NULLIF(AVG(delta_s), 0)) <= 0.15
            ORDER BY query_count DESC
            LIMIT 10
            """,
            [start_time, end_time],
        ).fetchall()
        for dev_id, ip, etld1, q_cnt, avg_s, std_s in beacon_rows:
            if dev_id:
                all_dev_ids.append(dev_id)
            jitter_cv = round(float((std_s or 0) / avg_s), 3) if avg_s else 0.0
            beaconing.append({
                "device_id": dev_id,
                "client_ip": ip,
                "etld1": etld1,
                "query_count": int(q_cnt),
                "avg_interval_s": round(float(avg_s), 1),
                "jitter_cv": jitter_cv,
                "severity": "medium" if jitter_cv <= 0.08 else "low",
            })

        # 4. DoH / DoT bypass attempts
        doh_list = sorted(DOH_BYPASS_DOMAINS)
        placeholders = ",".join(["?"] * len(doh_list))
        doh_rows = conn.execute(
            f"""
            SELECT
                l.device_id,
                MAX(l.client_ip) AS client_ip,
                d.domain,
                COUNT(*) AS cnt,
                BOOL_OR(l.is_blocked) AS any_blocked
            FROM dns_logs l
            JOIN dns_domains d ON l.domain_id = d.id
            WHERE l.timestamp >= ? AND l.timestamp <= ?
              AND (LOWER(d.domain) IN ({placeholders}) OR LOWER(COALESCE(d.etld1, '')) IN ({placeholders}))
            GROUP BY l.device_id, d.domain
            ORDER BY cnt DESC
            LIMIT 15
            """,
            [start_time, end_time, *doh_list, *doh_list],
        ).fetchall()
        for dev_id, ip, domain, cnt, any_blocked in doh_rows:
            if dev_id:
                all_dev_ids.append(dev_id)
            doh_bypass.append({
                "device_id": dev_id,
                "client_ip": ip,
                "domain": domain,
                "query_count": int(cnt),
                "is_blocked": bool(any_blocked),
                "severity": "medium" if not any_blocked else "low",
            })

        # 5. Per-device last-hour volume spikes vs 7-day hourly baseline
        one_hour_ago = now - timedelta(hours=1)
        seven_days_ago = now - timedelta(days=7)
        spike_rows = conn.execute(
            """
            WITH recent AS (
                SELECT device_id, COUNT(*) AS last_hour_cnt
                FROM dns_logs
                WHERE timestamp >= ? AND device_id IS NOT NULL AND device_id != ''
                GROUP BY device_id
                HAVING COUNT(*) >= 100
            ),
            hourly_all AS (
                SELECT device_id, hour, total_queries AS cnt
                FROM dns_device_hourly
                WHERE hour >= ? AND hour < ? AND device_id != ''
                UNION ALL
                SELECT device_id, date_trunc('hour', timestamp) AS hour, COUNT(*) AS cnt
                FROM dns_logs
                WHERE timestamp >= ? AND timestamp < ? AND device_id IS NOT NULL AND device_id != ''
                GROUP BY device_id, date_trunc('hour', timestamp)
            ),
            baseline AS (
                SELECT device_id, AVG(cnt) AS avg_hourly, COUNT(*) AS active_hours
                FROM hourly_all
                GROUP BY device_id
                HAVING COUNT(*) >= 3
            )
            SELECT
                r.device_id,
                r.last_hour_cnt,
                b.avg_hourly,
                (CAST(r.last_hour_cnt AS DOUBLE) / NULLIF(b.avg_hourly, 0)) AS ratio
            FROM recent r
            JOIN baseline b ON r.device_id = b.device_id
            WHERE (CAST(r.last_hour_cnt AS DOUBLE) / NULLIF(b.avg_hourly, 0)) >= 3.0
            ORDER BY ratio DESC
            LIMIT 10
            """,
            [one_hour_ago, seven_days_ago, one_hour_ago, seven_days_ago, one_hour_ago],
        ).fetchall()
        for dev_id, last_cnt, avg_h, ratio in spike_rows:
            if dev_id:
                all_dev_ids.append(dev_id)
            ratio_f = round(float(ratio or 0), 1)
            volume_spikes.append({
                "device_id": dev_id,
                "last_hour_queries": int(last_cnt),
                "baseline_hourly_avg": round(float(avg_h or 0), 1),
                "spike_ratio": ratio_f,
                "severity": "high" if ratio_f >= 6.0 else "medium",
            })

        # Enrich device names in one batch
        dev_map = _resolve_device_map(all_dev_ids)
        for bucket in (nxdomain_spikes, tunneling_suspects, beaconing, doh_bypass, volume_spikes):
            for item in bucket:
                did = item.get("device_id")
                info = dev_map.get(did, {}) if did else {}
                item["device_name"] = info.get("name") or item.get("client_ip") or "Unknown"
                item["device_icon"] = info.get("icon")

        from app.services.dns_threat_feed import get_threat_matches
        threat_feed_matches = get_threat_matches()

        all_items = nxdomain_spikes + tunneling_suspects + beaconing + doh_bypass + volume_spikes + threat_feed_matches
        return {
            "summary": {
                "total_findings": len(all_items),
                "high": sum(1 for x in all_items if x.get("severity") == "high"),
                "medium": sum(1 for x in all_items if x.get("severity") == "medium"),
                "low": sum(1 for x in all_items if x.get("severity") == "low"),
            },
            "anomalies": all_items,
            "nxdomain_spikes": nxdomain_spikes,
            "tunneling_suspects": tunneling_suspects,
            "beaconing": beaconing,
            "doh_bypass": doh_bypass,
            "volume_spikes": volume_spikes,
            "threat_feed_matches": threat_feed_matches,
        }
    except Exception as e:
        logger.error(f"DNS Anomalies Error: {e}")
        return {
            "summary": {"total_findings": 0, "high": 0, "medium": 0, "low": 0},
            "anomalies": [],
            "nxdomain_spikes": [],
            "tunneling_suspects": [],
            "beaconing": [],
            "doh_bypass": [],
            "volume_spikes": [],
            "threat_feed_matches": [],
        }
    finally:
        conn.close()


@router.post("/threat-feed/refresh")
def refresh_dns_threat_feed():
    from app.services.dns_threat_feed import refresh_threat_feed
    return refresh_threat_feed()


@router.get("/heatmap")
def get_dns_heatmap(
    time_range: str = Query("7d", alias="range"),
    tz_offset: int = Query(0, ge=-840, le=840),
    mode: str = Query("total", pattern="^(total|blocked|block_rate)$"),
    include_baseline: bool = Query(True),
):
    """Day-of-week x hour-of-day DNS heatmap unioning dns_device_hourly + raw dns_logs."""
    conn = get_dns_connection()
    start_time, end_time, _, _ = get_date_range(time_range)
    try:
        rows = conn.execute(
            """
            WITH dns_all AS (
                SELECT hour AS timestamp, device_id, total_queries, blocked_queries
                FROM dns_device_hourly
                WHERE hour >= ? AND hour <= ?
                UNION ALL
                SELECT timestamp,
                       device_id,
                       1 AS total_queries,
                       CASE WHEN is_blocked = TRUE THEN 1 ELSE 0 END AS blocked_queries
                FROM dns_logs
                WHERE timestamp >= ? AND timestamp <= ?
            )
            SELECT
                extract('isodow' FROM (timestamp + (CAST(? AS INTEGER) * INTERVAL '1 minute'))) AS dow,
                extract('hour' FROM (timestamp + (CAST(? AS INTEGER) * INTERVAL '1 minute'))) AS h,
                device_id,
                SUM(total_queries) AS total,
                SUM(blocked_queries) AS blocked
            FROM dns_all
            GROUP BY 1, 2, 3
            """,
            [start_time, end_time, start_time, end_time, tz_offset, tz_offset],
        ).fetchall()

        matrix = [
            [{"total": 0, "blocked": 0, "devices": []} for _ in range(24)]
            for _ in range(7)
        ]
        bucket_devices: Dict[tuple, List[Dict[str, Any]]] = {}
        all_dev_ids: List[str] = []
        for dow, hr, dev_id, total_q, blocked_q in rows:
            if dow is None or hr is None:
                continue
            d_idx = int(dow) - 1
            h_idx = int(hr)
            if not (0 <= d_idx <= 6 and 0 <= h_idx <= 23):
                continue
            tq = int(total_q or 0)
            bq = int(blocked_q or 0)
            matrix[d_idx][h_idx]["total"] += tq
            matrix[d_idx][h_idx]["blocked"] += bq
            if dev_id:
                all_dev_ids.append(dev_id)
                key = (d_idx, h_idx)
                bucket_devices.setdefault(key, []).append(
                    {"id": dev_id, "total": tq, "blocked": bq}
                )

        dev_map = _resolve_device_map(all_dev_ids)
        for (d_idx, h_idx), items in bucket_devices.items():
            sort_key = "blocked" if mode == "blocked" else "total"
            items.sort(key=lambda x: x[sort_key], reverse=True)
            matrix[d_idx][h_idx]["devices"] = [
                {
                    "id": it["id"],
                    "name": dev_map.get(it["id"], {}).get("name", "Unknown"),
                    "value": it[sort_key],
                }
                for it in items[:3]
            ]

        def _cell_value(cell):
            if mode == "blocked":
                return cell["blocked"]
            if mode == "block_rate":
                return round((cell["blocked"] / cell["total"]) * 100, 1) if cell["total"] > 0 else 0.0
            return cell["total"]

        # Compute per-hour-of-day baseline across days with activity
        hour_avg = [0.0] * 24
        if include_baseline:
            for h_idx in range(24):
                vals = [_cell_value(matrix[d_idx][h_idx]) for d_idx in range(7)]
                nonzero = [v for v in vals if v > 0]
                hour_avg[h_idx] = (sum(nonzero) / len(nonzero)) if nonzero else 0.0

        noise_floor = 5.0 if mode == "blocked" else (10.0 if mode == "total" else 25.0)
        days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        series = []
        for i, day in enumerate(days):
            data_points = []
            for h in range(24):
                cell = matrix[i][h]
                val = _cell_value(cell)
                avg = hour_avg[h]
                is_anomaly = bool(
                    include_baseline and avg > 0 and val >= noise_floor and val > 2.0 * avg
                )
                data_points.append({
                    "x": f"{h:02d}:00",
                    "y": val,
                    "total": cell["total"],
                    "blocked": cell["blocked"],
                    "block_rate": round((cell["blocked"] / cell["total"]) * 100, 1) if cell["total"] > 0 else 0.0,
                    "top": cell["devices"],
                    "baseline": round(avg, 1) if include_baseline else None,
                    "ratio": round(val / avg, 1) if (include_baseline and avg > 0) else None,
                    "anomaly": is_anomaly,
                })
            series.append({"name": day, "data": data_points})
        return series
    except Exception as e:
        logger.error(f"DNS Heatmap Error: {e}")
        return []
    finally:
        conn.close()


@router.get("/app-bytes")
def get_dns_app_bytes(
    range: str = "24h",
    device_id: Optional[str] = None,
    group_id: Optional[str] = None,
    limit: int = Query(12, ge=1, le=30),
):
    """Per-app / per-website real byte totals from OpenWrt conntrack + DNS-answer IP cache."""
    from app.services.conntrack_usage import get_app_byte_usage

    start_time, end_time, _, _ = get_date_range(range)
    return get_app_byte_usage(
        start_dt=start_time,
        end_dt=end_time,
        device_id=device_id,
        group_id=group_id,
        limit=limit,
    )
