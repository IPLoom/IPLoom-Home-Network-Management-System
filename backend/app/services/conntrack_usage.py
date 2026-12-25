"""Per-app / per-website byte tracking via OpenWrt conntrack + DNS-answer IP cache."""

from __future__ import annotations

import ipaddress
import json
import logging
import os
import re
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

from app.core.app_classifier import classify_app
from app.core.config import get_settings
from app.core.db import get_connection
from app.core.dns_db import commit_dns, get_dns_connection
from app.services.dns_analysis import extract_etld1

logger = logging.getLogger(__name__)

UNMAPPED_DOMAIN = "_unmapped_"
CDN_PREFIX = "cdn:"
MAX_TRACKED_FLOWS = 8000  # Bound JSON delta file size on RPi
MAX_ASN_LOOKUPS_PER_SYNC = 50
_ASN_MISS_TTL_SEC = 6 * 3600
_ASN_MISS_MAX = 2000
_asn_miss_cache: Dict[str, float] = {}

_ASN_PROVIDER_RULES: Tuple[Tuple[Tuple[str, ...], str], ...] = (
    (("as32934", "meta platforms", "facebook"), "Meta"),
    (("as15169", "as396982", "google"), "Google"),
    (("as13335", "cloudflare"), "Cloudflare"),
    (("as2906", "netflix"), "Netflix"),
    (("as54113", "fastly"), "Fastly CDN"),
    (("as20940", "as16625", "akamai"), "Akamai CDN"),
    (("as16509", "as14618", "cloudfront", "amazon"), "AWS"),
    (("as8075", "microsoft"), "Microsoft"),
    (("as714", "apple"), "Apple"),
    (("as63949", "linode"), "Linode"),
    (("as14061", "digitalocean"), "DigitalOcean"),
    (("as24940", "hetzner"), "Hetzner"),
    (("as55836", "reliance jio", "jio "), "Jio"),
    (("as24560", "as9498", "bharti airtel", "airtel"), "Airtel"),
)

_TOKEN_RE = re.compile(r"\b(src|dst|sport|dport|bytes)=(\S+)")


def _state_path() -> Path:
    return Path(get_settings().db_path).parent / "conntrack_state.json"


def _is_private_lan_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
        return ip.is_private and not ip.is_loopback and not ip.is_link_local and not ip.is_multicast
    except ValueError:
        return False


def _is_public_ip(ip_str: str) -> bool:
    try:
        return ipaddress.ip_address(ip_str).is_global
    except ValueError:
        return False


def parse_conntrack_output(stdout: str) -> List[Dict[str, Any]]:
    """Parse `conntrack -L` output into outbound LAN->Internet flows with byte counters.

    Each line typically contains two sets of (src, dst, ..., bytes):
    - First set (original direction): client -> remote (``tx_bytes``)
    - Second set (reply direction): remote -> client (``rx_bytes``)
    """
    flows: List[Dict[str, Any]] = []
    if not stdout:
        return flows

    for raw_line in stdout.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        parts = line.split()
        proto = parts[0].lower() if parts else ""
        if proto not in ("tcp", "udp", "icmp", "icmpv6"):
            continue

        srcs: List[str] = []
        dsts: List[str] = []
        sports: List[str] = []
        dports: List[str] = []
        byte_counts: List[int] = []

        for key, val in _TOKEN_RE.findall(line):
            if key == "src":
                srcs.append(val)
            elif key == "dst":
                dsts.append(val)
            elif key == "sport":
                sports.append(val)
            elif key == "dport":
                dports.append(val)
            elif key == "bytes":
                try:
                    byte_counts.append(int(val))
                except ValueError:
                    pass

        if not srcs or not dsts or not byte_counts:
            continue

        client_ip = srcs[0]
        remote_ip = dsts[0]

        # Only track outbound LAN device -> public internet flows
        if not _is_private_lan_ip(client_ip) or not _is_public_ip(remote_ip):
            continue
        # Canonicalize IPv4/IPv6 text so uncompressed conntrack IPv6 matches dns_ip_cache
        client_ip = str(ipaddress.ip_address(client_ip))
        remote_ip = str(ipaddress.ip_address(remote_ip))

        tx_bytes = byte_counts[0] if len(byte_counts) >= 1 else 0
        rx_bytes = byte_counts[1] if len(byte_counts) >= 2 else 0
        if tx_bytes <= 0 and rx_bytes <= 0:
            continue

        sport = sports[0] if sports else "0"
        dport = dports[0] if dports else "0"
        flows.append({
            "key": f"{proto}|{client_ip}|{remote_ip}|{sport}|{dport}",
            "client_ip": client_ip,
            "remote_ip": remote_ip,
            "proto": proto,
            "dport": dport,
            "tx_bytes": tx_bytes,
            "rx_bytes": rx_bytes,
        })

    if len(flows) > MAX_TRACKED_FLOWS:
        # Keep highest-byte flows so heavy streams are never dropped in hash-bucket order
        flows.sort(key=lambda x: x["rx_bytes"] + x["tx_bytes"], reverse=True)
        flows = flows[:MAX_TRACKED_FLOWS]

    return flows


def _load_state() -> Dict[str, List[int]]:
    path = _state_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_state(state: Dict[str, List[int]]) -> None:
    path = _state_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, path)
    except Exception as e:
        logger.debug(f"Failed to save conntrack delta state: {e}")


def parse_drained_flows(stdout: str) -> List[Tuple[str, str, int, int]]:
    """Parse aggregated output from ``/usr/bin/iploom-flow-drain``.

    Each line format: ``<client_ip> <remote_ip> <tx_bytes> <rx_bytes>``.
    Returns list of ``(client_ip, remote_ip, rx_bytes, tx_bytes)`` tuples.
    """
    results: List[Tuple[str, str, int, int]] = []
    if not stdout:
        return results
    for raw_line in stdout.splitlines():
        parts = raw_line.strip().split()
        if len(parts) < 4:
            continue
        client_ip, remote_ip = parts[0], parts[1]
        if not _is_private_lan_ip(client_ip) or not _is_public_ip(remote_ip):
            continue
        # Canonicalize IPv4/IPv6 text so uncompressed conntrack IPv6 matches dns_ip_cache
        client_ip = str(ipaddress.ip_address(client_ip))
        remote_ip = str(ipaddress.ip_address(remote_ip))
        try:
            tx_b = int(float(parts[2]))
            rx_b = int(float(parts[3]))
        except ValueError:
            continue
        if tx_b > 0 or rx_b > 0:
            results.append((client_ip, remote_ip, rx_b, tx_b))
    return results


def _normalize_asn_provider(org: str, isp: str, as_str: str) -> Optional[str]:
    as_token = as_str.strip().split()[0].lower() if as_str and as_str.strip() else ""
    text_blob = f"{org} {isp}".lower()
    for needles, label in _ASN_PROVIDER_RULES:
        for n in needles:
            if n.startswith("as") and n[2:].isdigit():
                if as_token == n:
                    return label
            elif n in text_blob:
                return label
    raw = (org or isp or "").strip()
    if raw:
        return raw[:32].strip()
    return None


def _lookup_asn_providers(ips: List[str]) -> Dict[str, str]:
    """Batch-resolve unknown public IPs to CDN/provider tags via ip-api.com (bounded for RPi)."""
    if not ips:
        return {}
    now_m = time.monotonic()
    # Prune expired negative cache entries lazily when growing
    if len(_asn_miss_cache) > _ASN_MISS_MAX:
        cutoff = now_m - _ASN_MISS_TTL_SEC
        for k in [ip for ip, ts in _asn_miss_cache.items() if ts < cutoff]:
            _asn_miss_cache.pop(k, None)

    batch = [
        ip for ip in ips
        if ip not in _asn_miss_cache or (now_m - _asn_miss_cache[ip]) >= _ASN_MISS_TTL_SEC
    ][:MAX_ASN_LOOKUPS_PER_SYNC]
    if not batch:
        return {}

    resolved: Dict[str, str] = {}
    try:
        resp = requests.post(
            "http://ip-api.com/batch?fields=query,status,org,isp,as",
            json=batch,
            timeout=4,
        )
        if not resp.ok:
            return {}
        data = resp.json()
        if not isinstance(data, list):
            return {}
        seen = set()
        for item in data:
            if not isinstance(item, dict):
                continue
            q_ip = str(item.get("query") or "").strip()
            if not q_ip:
                continue
            seen.add(q_ip)
            if item.get("status") != "success":
                _asn_miss_cache[q_ip] = now_m
                continue
            provider = _normalize_asn_provider(
                str(item.get("org") or ""),
                str(item.get("isp") or ""),
                str(item.get("as") or ""),
            )
            if provider:
                resolved[q_ip] = f"{CDN_PREFIX}{provider}"
            else:
                _asn_miss_cache[q_ip] = now_m
        for ip in batch:
            if ip not in seen:
                _asn_miss_cache[ip] = now_m
    except Exception as e:
        logger.debug(f"ASN fallback lookup skipped: {e}")
    return resolved


def _upsert_flow_deltas(
    deltas: List[Tuple[str, str, int, int]],
    now_utc: Optional[datetime] = None,
) -> Dict[str, int]:
    """Map ``(client_ip, remote_ip, rx_delta, tx_delta)`` to devices/domains and upsert hourly."""
    if not deltas:
        return {"mapped_bytes": 0, "unmapped_bytes": 0}

    now = now_utc or datetime.now(timezone.utc)
    hour_bucket = now.replace(minute=0, second=0, microsecond=0, tzinfo=None)

    # Resolve client_ip -> device_id from main DB (including linked VPN node IPs)
    ip_to_device: Dict[str, str] = {}
    conn_main = get_connection()
    try:
        rows = conn_main.execute("SELECT id, ip FROM devices WHERE ip IS NOT NULL").fetchall()
        for dev_id, ip in rows:
            if ip:
                ip_to_device[str(ip).strip()] = dev_id
        try:
            vpn_rows = conn_main.execute(
                "SELECT ip, device_id FROM vpn_nodes WHERE device_id IS NOT NULL AND ip IS NOT NULL"
            ).fetchall()
            for vpn_ip, dev_id in vpn_rows:
                if vpn_ip:
                    ip_to_device[str(vpn_ip).strip()] = dev_id
        except Exception:
            pass
    finally:
        conn_main.close()

    # Resolve remote_ip -> domain from dns_ip_cache in DNS DB
    remote_ips = list({r_ip for _, r_ip, _, _ in deltas})
    ip_to_domain: Dict[str, str] = {}
    conn_dns = get_dns_connection()
    try:
        # Chunk IN-clause to stay tidy on DuckDB
        for i in range(0, len(remote_ips), 500):
            chunk = remote_ips[i : i + 500]
            ph = ",".join(["?"] * len(chunk))
            rows = conn_dns.execute(
                f"SELECT ip, domain FROM dns_ip_cache WHERE ip IN ({ph})",
                chunk,
            ).fetchall()
            for ip_k, dom_v in rows:
                ip_to_domain[ip_k] = dom_v

        # Fallback: tag highest-byte unknown public IPs by CDN/ASN provider without overwriting real DNS
        missing_bytes: Dict[str, int] = defaultdict(int)
        for _, r_ip, rx_d, tx_d in deltas:
            if r_ip not in ip_to_domain:
                missing_bytes[r_ip] += rx_d + tx_d
        missing_ips = [
            ip for ip, _ in sorted(missing_bytes.items(), key=lambda kv: kv[1], reverse=True)
        ]
        if missing_ips:
            asn_tags = _lookup_asn_providers(missing_ips)
            if asn_tags:
                ip_to_domain.update(asn_tags)
                try:
                    now_naive = (
                        now.astimezone(timezone.utc).replace(tzinfo=None)
                        if now.tzinfo is not None
                        else now
                    )
                    conn_dns.executemany(
                        """
                        INSERT INTO dns_ip_cache (ip, domain, last_seen)
                        VALUES (?, ?, ?)
                        ON CONFLICT (ip) DO NOTHING
                        """,
                        [(ip_k, tag_v, now_naive) for ip_k, tag_v in asn_tags.items()],
                    )
                except Exception as e:
                    logger.debug(f"Failed to cache ASN fallback tags: {e}")

        agg: Dict[Tuple[str, str], List[int]] = defaultdict(lambda: [0, 0])
        mapped_bytes = 0
        unmapped_bytes = 0
        for client_ip, remote_ip, rx_d, tx_d in deltas:
            device_id = ip_to_device.get(client_ip) or client_ip
            domain = ip_to_domain.get(remote_ip) or UNMAPPED_DOMAIN
            agg[(device_id, domain)][0] += rx_d
            agg[(device_id, domain)][1] += tx_d
            if domain == UNMAPPED_DOMAIN:
                unmapped_bytes += rx_d + tx_d
            else:
                mapped_bytes += rx_d + tx_d

        conn_dns.executemany(
            """
            INSERT INTO app_flow_usage (hour, device_id, domain, rx_bytes, tx_bytes)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (hour, device_id, domain) DO UPDATE SET
                rx_bytes = app_flow_usage.rx_bytes + excluded.rx_bytes,
                tx_bytes = app_flow_usage.tx_bytes + excluded.tx_bytes
            """,
            [(hour_bucket, dev_id, dom, vals[0], vals[1]) for (dev_id, dom), vals in agg.items()],
        )
        commit_dns(conn_dns)
        return {"mapped_bytes": mapped_bytes, "unmapped_bytes": unmapped_bytes}
    except Exception as e:
        logger.warning(f"Failed to record conntrack app flow usage: {e}")
        return {"mapped_bytes": 0, "unmapped_bytes": 0}
    finally:
        conn_dns.close()


def record_drained_flows(
    deltas: List[Tuple[str, str, int, int]],
    now_utc: Optional[datetime] = None,
) -> Dict[str, int]:
    """Record closed-flow aggregates from ``iploom-flow-drain`` (nlbwmon-parity DESTROY stream)."""
    stats = _upsert_flow_deltas(deltas, now_utc=now_utc)
    return {"flows": len(deltas), **stats}


def record_conntrack_flows(flows: List[Dict[str, Any]], now_utc: Optional[datetime] = None) -> Dict[str, int]:
    """Compute per-flow byte deltas, map remote IPs via dns_ip_cache, and upsert hourly app_flow_usage."""
    if not flows:
        return {"flows": 0, "mapped_bytes": 0, "unmapped_bytes": 0}

    prev_state = _load_state()
    new_state: Dict[str, List[int]] = {}
    deltas: List[Tuple[str, str, int, int]] = []  # (client_ip, remote_ip, rx_delta, tx_delta)

    for f in flows:
        key = f["key"]
        tx = int(f["tx_bytes"])
        rx = int(f["rx_bytes"])
        new_state[key] = [tx, rx]

        prev = prev_state.get(key)
        if prev and len(prev) == 2:
            prev_tx, prev_rx = int(prev[0]), int(prev[1])
            tx_delta = tx - prev_tx if tx >= prev_tx else tx
            rx_delta = rx - prev_rx if rx >= prev_rx else rx
        else:
            # First time seeing this flow: skip initial baseline on very first run
            if not prev_state:
                continue
            tx_delta = tx
            rx_delta = rx

        if tx_delta > 0 or rx_delta > 0:
            deltas.append((f["client_ip"], f["remote_ip"], rx_delta, tx_delta))

    _save_state(new_state)

    stats = _upsert_flow_deltas(deltas, now_utc=now_utc)
    return {"flows": len(flows), **stats}


def get_app_byte_usage(
    start_dt: datetime,
    end_dt: datetime,
    device_id: Optional[str] = None,
    group_id: Optional[str] = None,
    limit: int = 12,
) -> Dict[str, Any]:
    """Aggregate app_flow_usage into friendly app buckets with real rx/tx byte totals."""
    safe_limit = max(1, min(30, int(limit)))
    # app_flow_usage.hour is stored as naive UTC TIMESTAMP; strip tzinfo after converting
    # so DuckDB does not shift aware bounds to local session TimeZone.
    start_naive = (
        start_dt.astimezone(timezone.utc).replace(tzinfo=None)
        if start_dt.tzinfo is not None
        else start_dt
    )
    end_naive = (
        end_dt.astimezone(timezone.utc).replace(tzinfo=None)
        if end_dt.tzinfo is not None
        else end_dt
    )
    clauses = ["hour >= ?", "hour <= ?"]
    params: List[Any] = [start_naive, end_naive]

    if device_id:
        clauses.append("device_id = ?")
        params.append(device_id)
    elif group_id:
        conn_main = get_connection()
        try:
            g_rows = conn_main.execute("SELECT id FROM devices WHERE group_id = ?", [group_id]).fetchall()
            g_ids = [r[0] for r in g_rows]
        finally:
            conn_main.close()
        if not g_ids:
            return {"apps": [], "mapped_bytes": 0, "unmapped_bytes": 0, "total_bytes": 0, "coverage_pct": 0.0, "nlbw_total_bytes": 0, "nlbw_parity_pct": None, "has_data": False}
        ph = ",".join(["?"] * len(g_ids))
        clauses.append(f"device_id IN ({ph})")
        params.extend(g_ids)

    where_sql = " AND ".join(clauses)
    conn_dns = get_dns_connection()
    try:
        rows = conn_dns.execute(
            f"""
            SELECT device_id, domain, SUM(rx_bytes) AS rx, SUM(tx_bytes) AS tx
            FROM app_flow_usage
            WHERE {where_sql}
            GROUP BY 1, 2
            """,
            params,
        ).fetchall()
    except Exception as e:
        logger.debug(f"get_app_byte_usage failed: {e}")
        rows = []
    finally:
        conn_dns.close()

    if not rows:
        return {"apps": [], "mapped_bytes": 0, "unmapped_bytes": 0, "total_bytes": 0, "coverage_pct": 0.0, "nlbw_total_bytes": 0, "nlbw_parity_pct": None, "has_data": False}

    dev_ids = list({r[0] for r in rows if r[0]})
    dev_names: Dict[str, str] = {}
    if dev_ids:
        conn_main = get_connection()
        try:
            ph = ",".join(["?"] * len(dev_ids))
            name_rows = conn_main.execute(
                f"SELECT id, COALESCE(display_name, name, ip, id) FROM devices WHERE id IN ({ph})",
                dev_ids,
            ).fetchall()
            dev_names = {r[0]: r[1] for r in name_rows}
        finally:
            conn_main.close()

    app_buckets: Dict[str, Dict[str, Any]] = {}
    mapped_bytes = 0
    unmapped_bytes = 0

    for dev_id, domain, rx_b, tx_b in rows:
        rx = int(rx_b or 0)
        tx = int(tx_b or 0)
        tot = rx + tx
        if tot <= 0:
            continue
        if domain == UNMAPPED_DOMAIN:
            unmapped_bytes += tot
            continue

        mapped_bytes += tot
        if domain.startswith(CDN_PREFIX):
            app_name = domain[len(CDN_PREFIX):] or "Unknown CDN"
            category = "CDN / Network"
        else:
            app_info = classify_app(domain)
            if isinstance(app_info, tuple):
                app_name, category = app_info[0], app_info[1]
            elif isinstance(app_info, dict):
                app_name = app_info.get("app") or app_info.get("name") or domain
                category = app_info.get("category") or "Web"
            else:
                app_name = extract_etld1(domain) or domain
                category = "Web"

        bucket = app_buckets.get(app_name)
        if not bucket:
            bucket = {
                "app": app_name,
                "category": category,
                "rx_bytes": 0,
                "tx_bytes": 0,
                "total_bytes": 0,
                "domains": defaultdict(int),
                "clients": defaultdict(int),
            }
            app_buckets[app_name] = bucket

        bucket["rx_bytes"] += rx
        bucket["tx_bytes"] += tx
        bucket["total_bytes"] += tot
        bucket["domains"][domain] += tot
        bucket["clients"][dev_id] += tot

    apps_out = []
    for b in sorted(app_buckets.values(), key=lambda x: x["total_bytes"], reverse=True)[:safe_limit]:
        top_client_id = max(b["clients"].items(), key=lambda kv: kv[1])[0] if b["clients"] else None
        top_domains = [
            {"domain": d, "bytes": v}
            for d, v in sorted(b["domains"].items(), key=lambda kv: kv[1], reverse=True)[:5]
        ]
        apps_out.append({
            "app": b["app"],
            "category": b["category"],
            "rx_bytes": b["rx_bytes"],
            "tx_bytes": b["tx_bytes"],
            "total_bytes": b["total_bytes"],
            "top_client_id": top_client_id,
            "top_client_name": dev_names.get(top_client_id, top_client_id or "Unknown"),
            "top_domains": top_domains,
        })

    total_bytes = mapped_bytes + unmapped_bytes
    coverage_pct = round((mapped_bytes / total_bytes) * 100, 1) if total_bytes > 0 else 0.0

    # Compare against nlbwmon traffic totals in main DB for honest parity visibility
    nlbw_total_bytes = 0
    try:
        conn_main = get_connection()
        try:
            t_clauses = []
            t_params: List[Any] = [start_naive, end_naive, start_naive, end_naive]
            if device_id:
                t_clauses.append("device_id = ?")
                t_params.extend([device_id])
            elif group_id:
                g_rows = conn_main.execute("SELECT id FROM devices WHERE group_id = ?", [group_id]).fetchall()
                g_ids = [r[0] for r in g_rows]
                if g_ids:
                    ph = ",".join(["?"] * len(g_ids))
                    t_clauses.append(f"device_id IN ({ph})")
                    t_params.extend(g_ids)
                else:
                    t_clauses.append("1=0")
            t_where = f"WHERE {' AND '.join(t_clauses)}" if t_clauses else ""
            row = conn_main.execute(
                f"""
                WITH t AS (
                    SELECT device_id, down_rate, up_rate
                    FROM device_traffic_hourly
                    WHERE hour >= ? AND hour <= ?
                    UNION ALL
                    SELECT device_id, down_rate, up_rate
                    FROM device_traffic_history
                    WHERE timestamp >= ? AND timestamp <= ?
                )
                SELECT COALESCE(SUM(down_rate + up_rate), 0) FROM t {t_where}
                """,
                t_params,
            ).fetchone()
            nlbw_total_bytes = int(row[0] or 0) if row else 0
        finally:
            conn_main.close()
    except Exception:
        nlbw_total_bytes = 0

    nlbw_parity_pct = (
        round((total_bytes / nlbw_total_bytes) * 100, 1) if nlbw_total_bytes > 0 else None
    )

    return {
        "apps": apps_out,
        "mapped_bytes": mapped_bytes,
        "unmapped_bytes": unmapped_bytes,
        "total_bytes": total_bytes,
        "coverage_pct": coverage_pct,
        "nlbw_total_bytes": nlbw_total_bytes,
        "nlbw_parity_pct": nlbw_parity_pct,
        "has_data": total_bytes > 0,
    }
