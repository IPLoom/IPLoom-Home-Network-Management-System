"""OpenWrt firewall port-forward & rule normalization and risk classification."""

import logging
from typing import Any, Dict, List

from app.core.db import get_connection

logger = logging.getLogger(__name__)

_HIGH_RISK_PORTS = {21, 22, 23, 135, 139, 445, 3389, 5900}
_MED_RISK_PORTS = {53, 80, 8080, 8123, 8443}


def _parse_port_risk(port_str: Any) -> str:
    """Return 'high' | 'medium' | 'low' based on exposed port(s) (handles ranges like '8000-8080')."""
    if port_str is None:
        return "low"
    s = str(port_str).strip()
    if not s:
        return "low"
    ports: List[int] = []
    for part in s.replace(":", "-").split():
        if "-" in part:
            try:
                lo, hi = [int(x) for x in part.split("-", 1)]
                if any(lo <= p <= hi for p in _HIGH_RISK_PORTS):
                    return "high"
                if any(lo <= p <= hi for p in _MED_RISK_PORTS):
                    ports.append(80)
            except ValueError:
                pass
        else:
            try:
                ports.append(int(part))
            except ValueError:
                pass
    if any(p in _HIGH_RISK_PORTS for p in ports):
        return "high"
    if any(p in _MED_RISK_PORTS for p in ports):
        return "medium"
    return "low"


def _normalize_proto(proto: Any) -> str:
    if isinstance(proto, list):
        return " ".join(str(p) for p in proto)
    return str(proto or "any")


def _normalize_enabled(val: Any) -> bool:
    if val is None:
        return True
    return str(val).strip() not in ("0", "false", "False", "no")


def _load_openwrt_client():
    """Return an authenticated OpenWRTClient or None if disabled/unconfigured."""
    import json

    conn = get_connection()
    try:
        row = conn.execute("SELECT config FROM integrations WHERE name = 'openwrt'").fetchone()
        en_row = conn.execute("SELECT value FROM config WHERE key = 'openwrt_enabled'").fetchone()
    finally:
        conn.close()

    if en_row and str(en_row[0]).strip().lower() in ("false", "0", "no"):
        return None
    if not row or not row[0]:
        return None

    try:
        cfg = json.loads(row[0]) if isinstance(row[0], str) else dict(row[0])
    except Exception:
        return None

    url = (cfg.get("url") or "").strip()
    if not url:
        return None

    from app.services.integrations.openwrt import OpenWRTClient
    return OpenWRTClient(
        base_url=url,
        username=cfg.get("username") or "root",
        password=cfg.get("password") or "",
    )


def build_exposures_payload(
    raw_redirects: List[Dict[str, Any]],
    raw_rules: List[Dict[str, Any]],
    device_map: Dict[str, Dict[str, Any]],
    configured: bool = True,
    error: str | None = None,
) -> Dict[str, Any]:
    """Pure transform turning raw UCI redirects/rules + device IP map into the API payload."""
    port_forwards: List[Dict[str, Any]] = []
    for r in raw_redirects:
        enabled = _normalize_enabled(r.get("enabled"))
        dest_ip = str(r.get("dest_ip") or "").strip()
        src_dport = str(r.get("src_dport") or "").strip()
        dest_port = str(r.get("dest_port") or src_dport).strip()
        src = str(r.get("src") or "").strip()
        risk = _parse_port_risk(dest_port or src_dport)
        dev = device_map.get(dest_ip)
        wan_exposed = enabled and src.lower() == "wan"
        port_forwards.append({
            "name": r.get("name") or r.get(".name") or "Unnamed redirect",
            "enabled": enabled,
            "src": src,
            "src_dport": src_dport,
            "dest_ip": dest_ip,
            "dest_port": dest_port,
            "proto": _normalize_proto(r.get("proto")),
            "target": r.get("target") or "DNAT",
            "wan_exposed": wan_exposed,
            "risk": risk if wan_exposed else "low",
            "device": dev,
        })

    firewall_rules: List[Dict[str, Any]] = []
    for r in raw_rules:
        enabled = _normalize_enabled(r.get("enabled"))
        src = str(r.get("src") or "").strip()
        dest = str(r.get("dest") or "router").strip()
        dest_port = str(r.get("dest_port") or "").strip()
        target = str(r.get("target") or "ACCEPT").upper()
        wan_exposed = enabled and src.lower() == "wan" and target == "ACCEPT"
        risk = _parse_port_risk(dest_port) if wan_exposed else "low"
        firewall_rules.append({
            "name": r.get("name") or r.get(".name") or "Unnamed rule",
            "enabled": enabled,
            "src": src or "any",
            "dest": dest or "router",
            "proto": _normalize_proto(r.get("proto")),
            "dest_port": dest_port,
            "target": target,
            "family": r.get("family") or "any",
            "wan_exposed": wan_exposed,
            "risk": risk,
        })

    risk_order = {"high": 0, "medium": 1, "low": 2}
    port_forwards.sort(key=lambda x: (not x["wan_exposed"], risk_order.get(x["risk"], 3), x["name"]))
    firewall_rules.sort(key=lambda x: (not x["wan_exposed"], risk_order.get(x["risk"], 3), x["name"]))

    return {
        "configured": configured,
        "error": error,
        "summary": {
            "port_forwards_total": len(port_forwards),
            "port_forwards_exposed": sum(1 for x in port_forwards if x["wan_exposed"]),
            "firewall_rules_total": len(firewall_rules),
            "wan_rules_exposed": sum(1 for x in firewall_rules if x["wan_exposed"]),
            "high_risk_count": sum(1 for x in (*port_forwards, *firewall_rules) if x["risk"] == "high"),
        },
        "port_forwards": port_forwards,
        "firewall_rules": firewall_rules,
    }


def get_security_exposures() -> Dict[str, Any]:
    """Fetch live OpenWrt firewall redirects + rules and correlate against known LAN devices."""
    client = _load_openwrt_client()
    if client is None:
        return build_exposures_payload([], [], {}, configured=False)

    err_msg = None
    try:
        redirects = client.get_port_forwards()
        rules = client.get_firewall_rules()
    except Exception as e:
        logger.warning(f"OpenWrt exposure fetch failed: {e}")
        redirects, rules, err_msg = [], [], str(e)
    finally:
        try:
            client.session.close()
        except Exception:
            pass

    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, ip, COALESCE(display_name, name, ip), status, is_trusted FROM devices WHERE ip IS NOT NULL"
        ).fetchall()
        device_map = {
            r[1]: {
                "id": r[0],
                "ip": r[1],
                "name": r[2],
                "status": r[3],
                "is_trusted": bool(r[4]) if r[4] is not None else False,
            }
            for r in rows
        }
    finally:
        conn.close()

    return build_exposures_payload(redirects, rules, device_map, configured=True, error=err_msg)
