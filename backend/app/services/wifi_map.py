"""Wi-Fi Signal Mapping domain logic: BSSID matching, insights, and session comparison."""

from __future__ import annotations

import json
import math
import re
import struct
from typing import Any, Dict, List, Optional, Tuple


ROUTER_KEYWORDS = (
    "router",
    "gateway",
    "access point",
    "ap",
    "mesh",
    "deco",
    "openwrt",
    "unifi",
    "mikrotik",
    "eero",
    "orbi",
    "modem",
    "repeater",
    "extender",
)


def normalize_mac(mac: Optional[str]) -> Optional[str]:
    if not mac:
        return None
    cleaned = mac.strip().lower().replace("-", ":")
    parts = [p for p in cleaned.split(":") if p]
    if len(parts) == 6 and all(len(p) <= 2 for p in parts):
        return ":".join(p.zfill(2) for p in parts)
    hex_only = "".join(ch for ch in cleaned if ch in "0123456789abcdef")
    if len(hex_only) == 12:
        return ":".join(hex_only[i : i + 2] for i in range(0, 12, 2))
    return cleaned or None


def mac_prefix_5(mac: Optional[str]) -> Optional[str]:
    norm = normalize_mac(mac)
    if not norm:
        return None
    parts = norm.split(":")
    if len(parts) == 6:
        return ":".join(parts[:5])
    return None


def parse_json_list(raw: Any) -> List[str]:
    if raw is None:
        return []
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x).strip()]
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                return [str(x).strip() for x in data if str(x).strip()]
        except Exception:
            return []
    return []


_ROUTER_RE = re.compile(
    r"\b(" + "|".join(re.escape(k) for k in ROUTER_KEYWORDS) + r")\b",
    re.IGNORECASE,
)


def is_router_like_device(
    device_type: Optional[str],
    name: Optional[str],
    display_name: Optional[str],
    brand: Optional[str],
    vendor: Optional[str],
    attributes: Optional[str],
) -> bool:
    haystack = " ".join(
        str(v or "")
        for v in (device_type, name, display_name, brand, vendor)
    )
    if _ROUTER_RE.search(haystack):
        return True
    if attributes:
        try:
            attrs = json.loads(attributes) if isinstance(attributes, str) else attributes
            if isinstance(attrs, dict):
                role = str(attrs.get("role", "")).lower()
                if role in ("router", "gateway", "ap", "mesh", "master", "satellite"):
                    return True
                if attrs.get("is_gateway") or attrs.get("is_ap"):
                    return True
        except Exception:
            pass
    return False


def match_bssid_to_ap(
    bssid: Optional[str],
    ssid: Optional[str],
    known_aps: List[Dict[str, Any]],
) -> Tuple[Optional[str], bool, str]:
    """
    3-tier BSSID -> Known AP matcher (vendor-agnostic).
    Returns: (ap_id, is_known_ap, match_type)
      match_type in ('exact', 'prefix', 'ssid', 'none')
    """
    norm_bssid = normalize_mac(bssid)
    norm_ssid = (ssid or "").strip().lower()

    if norm_bssid:
        # Tier 1: Exact MAC / BSSID match
        for ap in known_aps:
            if not ap.get("confirmed", True):
                continue
            ap_macs = {
                m for m in (
                    [normalize_mac(x) for x in ap.get("bssids", [])]
                    + [normalize_mac(ap.get("device_mac"))]
                )
                if m
            }
            if norm_bssid in ap_macs:
                return ap["id"], True, "exact"

        # Tier 2: 5-octet prefix match (multi-band radios on same AP)
        target_prefix = mac_prefix_5(norm_bssid)
        if target_prefix:
            for ap in known_aps:
                if not ap.get("confirmed", True):
                    continue
                ap_prefixes = {
                    p for p in (
                        [mac_prefix_5(x) for x in ap.get("bssids", [])]
                        + [mac_prefix_5(ap.get("device_mac"))]
                    )
                    if p
                }
                if target_prefix in ap_prefixes:
                    return ap["id"], True, "prefix"

    # Tier 3: Home SSID match (only if user configured SSIDs on a confirmed AP)
    if norm_ssid:
        ssid_matches = [
            ap for ap in known_aps
            if ap.get("confirmed", True)
            and norm_ssid in {s.lower() for s in ap.get("ssids", [])}
        ]
        if len(ssid_matches) == 1:
            return ssid_matches[0]["id"], True, "ssid"
        if len(ssid_matches) > 1:
            return None, True, "ssid"

    return None, False, "none"


def compute_insights(
    samples: List[Dict[str, Any]],
    known_aps: List[Dict[str, Any]],
    device_pins: List[Dict[str, Any]],
    dead_zone_dbm: float = -75.0,
    jitter_warn_ms: float = 20.0,
) -> Dict[str, Any]:
    """Compute rule-based actionable Wi-Fi insights for both Mobile and Web Leaflet."""
    dead_zones: List[Dict[str, Any]] = []
    unstable_spots: List[Dict[str, Any]] = []
    band_fallbacks: List[Dict[str, Any]] = []
    sticky_clients: List[Dict[str, Any]] = []

    placed_aps = [
        ap for ap in known_aps
        if ap.get("confirmed", True) and ap.get("x") is not None and ap.get("y") is not None
    ]
    ap_by_id = {ap["id"]: ap for ap in known_aps}

    for s in samples:
        sx, sy = float(s["x"]), float(s["y"])
        rssi = s.get("rssi_avg")
        r_min = s.get("rssi_min")
        r_max = s.get("rssi_max")
        jitter = s.get("jitter_ms")
        band = str(s.get("band") or "")
        link_speed = s.get("link_speed_mbps")

        nearby_devices = []
        for pin in device_pins:
            dist = math.hypot(float(pin["x"]) - sx, float(pin["y"]) - sy)
            if dist <= 0.16:
                nearby_devices.append({
                    "device_id": pin["device_id"],
                    "name": pin.get("name") or pin.get("ip") or pin["device_id"],
                    "distance": round(dist, 3),
                })

        if rssi is not None and float(rssi) < dead_zone_dbm:
            dead_zones.append({
                "sample_id": s["id"],
                "x": sx,
                "y": sy,
                "rssi_avg": rssi,
                "nearby_devices": nearby_devices,
            })

        spread = (r_max - r_min) if (r_min is not None and r_max is not None) else 0
        if spread >= 8 or (jitter is not None and float(jitter) >= jitter_warn_ms):
            unstable_spots.append({
                "sample_id": s["id"],
                "x": sx,
                "y": sy,
                "rssi_spread_db": spread,
                "jitter_ms": jitter,
                "nearby_devices": nearby_devices,
            })

        if "2.4" in band and link_speed is not None and int(link_speed) < 100:
            band_fallbacks.append({
                "sample_id": s["id"],
                "x": sx,
                "y": sy,
                "band": band,
                "link_speed_mbps": link_speed,
                "ap_id": s.get("ap_id"),
            })

        if len(placed_aps) >= 2 and s.get("ap_id") in ap_by_id:
            serving = ap_by_id[s["ap_id"]]
            if serving.get("x") is not None and serving.get("y") is not None:
                serving_dist = math.hypot(float(serving["x"]) - sx, float(serving["y"]) - sy)
                nearest = min(
                    placed_aps,
                    key=lambda a: math.hypot(float(a["x"]) - sx, float(a["y"]) - sy),
                )
                nearest_dist = math.hypot(float(nearest["x"]) - sx, float(nearest["y"]) - sy)
                if nearest["id"] != serving["id"] and serving_dist > nearest_dist * 1.45 and (serving_dist - nearest_dist) > 0.12:
                    sticky_clients.append({
                        "sample_id": s["id"],
                        "x": sx,
                        "y": sy,
                        "serving_ap": serving.get("name"),
                        "nearest_ap": nearest.get("name"),
                        "rssi_avg": rssi,
                    })

    rssi_values = [float(s["rssi_avg"]) for s in samples if s.get("rssi_avg") is not None]
    latency_values = [float(s["latency_ms"]) for s in samples if s.get("latency_ms") is not None]
    speed_values = [float(s["link_speed_mbps"]) for s in samples if s.get("link_speed_mbps") is not None]

    return {
        "summary": {
            "sample_count": len(samples),
            "avg_rssi_dbm": round(sum(rssi_values) / len(rssi_values), 1) if rssi_values else None,
            "min_rssi_dbm": round(min(rssi_values), 1) if rssi_values else None,
            "avg_latency_ms": round(sum(latency_values) / len(latency_values), 1) if latency_values else None,
            "avg_link_speed_mbps": round(sum(speed_values) / len(speed_values), 1) if speed_values else None,
            "dead_zone_count": len(dead_zones),
            "unstable_count": len(unstable_spots),
            "band_fallback_count": len(band_fallbacks),
            "sticky_count": len(sticky_clients),
            "unknown_ap_samples": sum(1 for s in samples if not s.get("is_known_ap")),
        },
        "dead_zones": dead_zones,
        "unstable_spots": unstable_spots,
        "band_fallbacks": band_fallbacks,
        "sticky_clients": sticky_clients,
    }


def idw_interpolate(
    points: List[Tuple[float, float, float]],
    x: float,
    y: float,
    power: float = 2.0,
) -> Optional[float]:
    if not points:
        return None
    num = 0.0
    den = 0.0
    for px, py, val in points:
        d = math.hypot(x - px, y - py)
        if d < 1e-4:
            return val
        w = 1.0 / (d ** power)
        num += w * val
        den += w
    return num / den if den > 0 else None


def compare_sessions(
    samples_a: List[Dict[str, Any]],
    samples_b: List[Dict[str, Any]],
    grid_size: int = 12,
) -> Dict[str, Any]:
    """Compare two sessions (B - A) on a normalized grid for before/after delta."""
    pts_a = [
        (float(s["x"]), float(s["y"]), float(s["rssi_avg"]))
        for s in samples_a
        if s.get("rssi_avg") is not None
    ]
    pts_b = [
        (float(s["x"]), float(s["y"]), float(s["rssi_avg"]))
        for s in samples_b
        if s.get("rssi_avg") is not None
    ]

    if not pts_a or not pts_b:
        return {
            "grid_size": grid_size,
            "avg_delta_db": None,
            "improved_cells": 0,
            "regressed_cells": 0,
            "cells": [],
        }

    cells = []
    deltas = []
    improved = 0
    regressed = 0
    for gy in range(grid_size):
        for gx in range(grid_size):
            x = (gx + 0.5) / grid_size
            y = (gy + 0.5) / grid_size
            va = idw_interpolate(pts_a, x, y)
            vb = idw_interpolate(pts_b, x, y)
            if va is None or vb is None:
                continue
            delta = round(vb - va, 2)
            deltas.append(delta)
            if delta >= 2.0:
                improved += 1
            elif delta <= -2.0:
                regressed += 1
            cells.append({"x": round(x, 3), "y": round(y, 3), "delta_db": delta})

    return {
        "grid_size": grid_size,
        "avg_delta_db": round(sum(deltas) / len(deltas), 2) if deltas else None,
        "improved_cells": improved,
        "regressed_cells": regressed,
        "cells": cells,
    }


def extract_image_dimensions(data: bytes, ext: str) -> Tuple[Optional[int], Optional[int]]:
    """Best-effort PNG/JPEG/WEBP pixel dimensions without requiring Pillow."""
    try:
        if ext == ".png" and len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
            w, h = struct.unpack(">II", data[16:24])
            return int(w), int(h)
        if ext in (".jpg", ".jpeg"):
            i = 2
            while i < len(data) - 9:
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i + 1]
                if marker in (0xC0, 0xC1, 0xC2):
                    h, w = struct.unpack(">HH", data[i + 5 : i + 9])
                    return int(w), int(h)
                if i + 4 >= len(data):
                    break
                seg_len = struct.unpack(">H", data[i + 2 : i + 4])[0]
                i += 2 + max(seg_len, 2)
        if ext == ".webp" and len(data) >= 30 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            chunk = data[12:16]
            if chunk == b"VP8X":
                w = 1 + int.from_bytes(data[24:27], "little")
                h = 1 + int.from_bytes(data[27:30], "little")
                return int(w), int(h)
    except Exception:
        pass
    return None, None
