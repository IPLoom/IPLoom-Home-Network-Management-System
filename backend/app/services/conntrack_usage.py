"""Per-app / per-website byte tracking via OpenWrt conntrack + DNS-answer IP cache."""

from __future__ import annotations

import ipaddress
import json
import logging
import os
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.core.app_classifier import classify_app
from app.core.config import get_settings
from app.core.db import get_connection
from app.core.dns_db import commit_dns, get_dns_connection

logger = logging.getLogger(__name__)

UNMAPPED_DOMAIN = "_unmapped_"
MAX_TRACKED_FLOWS = 8000  # Bound JSON delta file size on RPi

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
        if len(flows) >= MAX_TRACKED_FLOWS:
            break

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


def record_conntrack_flows(flows: List[Dict[str, Any]], now_utc: Optional[datetime] = None) -> Dict[str, int]:
    """Compute per-flow byte deltas, map remote IPs via dns_ip_cache, and upsert hourly app_flow_usage."""
    if not flows:
        return {"flows": 0, "mapped_bytes": 0, "unmapped_bytes": 0}

    now = now_utc or datetime.now(timezone.utc)
    hour_bucket = now.replace(minute=0, second=0, microsecond=0, tzinfo=None)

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

    if not deltas:
        return {"flows": len(flows), "mapped_bytes": 0, "unmapped_bytes": 0}

    # Resolve client_ip -> device_id from main DB
    ip_to_device: Dict[str, str] = {}
    conn_main = get_connection()
    try:
        rows = conn_main.execute("SELECT id, ip FROM devices WHERE ip IS NOT NULL").fetchall()
        for dev_id, ip in rows:
            if ip:
                ip_to_device[str(ip).strip()] = dev_id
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
        return {"flows": len(flows), "mapped_bytes": mapped_bytes, "unmapped_bytes": unmapped_bytes}
    except Exception as e:
        logger.warning(f"Failed to record conntrack app flow usage: {e}")
        return {"flows": len(flows), "mapped_bytes": 0, "unmapped_bytes": 0}
    finally:
        conn_dns.close()


def get_app_byte_usage(
    start_dt: datetime,
    end_dt: datetime,
    device_id: Optional[str] = None,
    group_id: Optional[str] = None,
    limit: int = 12,
) -> Dict[str, Any]:
    """Aggregate app_flow_usage into friendly app buckets with real rx/tx byte totals."""
    safe_limit = max(1, min(30, int(limit)))
    clauses = ["hour >= ?", "hour <= ?"]
    params: List[Any] = [start_dt, end_dt]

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
            return {"apps": [], "mapped_bytes": 0, "unmapped_bytes": 0, "total_bytes": 0, "coverage_pct": 0.0, "has_data": False}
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
        return {"apps": [], "mapped_bytes": 0, "unmapped_bytes": 0, "total_bytes": 0, "coverage_pct": 0.0, "has_data": False}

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
        app_info = classify_app(domain)
        if isinstance(app_info, tuple):
            app_name, category = app_info[0], app_info[1]
        elif isinstance(app_info, dict):
            app_name = app_info.get("app") or app_info.get("name") or domain
            category = app_info.get("category") or "Web"
        else:
            app_name = domain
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
    return {
        "apps": apps_out,
        "mapped_bytes": mapped_bytes,
        "unmapped_bytes": unmapped_bytes,
        "total_bytes": total_bytes,
        "coverage_pct": coverage_pct,
        "has_data": total_bytes > 0,
    }
