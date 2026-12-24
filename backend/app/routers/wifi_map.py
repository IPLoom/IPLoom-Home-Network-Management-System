"""REST API router for Wi-Fi Signal Strength Mapping (single default floor v1)."""

from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.db import commit, get_connection
from app.services.wifi_map import (
    compare_sessions,
    compute_insights,
    extract_image_dimensions,
    is_router_like_device,
    match_bssid_to_ap,
    normalize_mac,
    parse_json_list,
)

router = APIRouter()
settings = get_settings()

DEFAULT_FLOOR_ID = "default"
MAX_FLOORPLAN_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def _has_valid_image_magic(head: bytes, ext: str) -> bool:
    if ext == ".png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in (".jpg", ".jpeg"):
        return head.startswith(b"\xff\xd8\xff")
    if ext == ".webp":
        return len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    return False


def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, float(v)))


def _ensure_default_floor(conn) -> None:
    conn.execute(
        """
        INSERT OR IGNORE INTO wifi_floors (id, name, floor_index)
        VALUES (?, 'Main Floor', 0)
        """,
        [DEFAULT_FLOOR_ID],
    )


def _fetch_known_aps(conn, floor_id: str = DEFAULT_FLOOR_ID) -> List[Dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT a.id, a.floor_id, a.device_id, a.name, a.bssids, a.ssids,
               a.x, a.y, a.confirmed, a.created_at,
               d.mac, d.ip, d.brand, d.vendor, d.status
        FROM wifi_known_aps a
        LEFT JOIN devices d ON d.id = a.device_id
        WHERE a.floor_id = ?
        ORDER BY a.created_at ASC
        """,
        [floor_id],
    ).fetchall()
    result = []
    for r in rows:
        result.append({
            "id": r[0],
            "floor_id": r[1],
            "device_id": r[2],
            "name": r[3],
            "bssids": parse_json_list(r[4]),
            "ssids": parse_json_list(r[5]),
            "x": r[6],
            "y": r[7],
            "confirmed": bool(r[8]),
            "created_at": r[9].isoformat() if hasattr(r[9], "isoformat") else r[9],
            "device_mac": r[10],
            "device_ip": r[11],
            "device_brand": r[12] or r[13],
            "device_status": r[14],
        })
    return result


def _fetch_device_pins(conn, floor_id: str = DEFAULT_FLOOR_ID) -> List[Dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT p.device_id, p.floor_id, p.x, p.y,
               d.display_name, d.name, d.ip, d.mac, d.device_type,
               d.brand, d.vendor, d.status, d.attributes
        FROM wifi_device_pins p
        LEFT JOIN devices d ON d.id = p.device_id
        WHERE p.floor_id = ?
        """,
        [floor_id],
    ).fetchall()
    pins = []
    for r in rows:
        attrs = {}
        if r[12]:
            try:
                attrs = json.loads(r[12]) if isinstance(r[12], str) else r[12]
            except Exception:
                attrs = {}
        pins.append({
            "device_id": r[0],
            "floor_id": r[1],
            "x": r[2],
            "y": r[3],
            "name": r[4] or r[5] or r[6] or r[0],
            "ip": r[6],
            "mac": r[7],
            "device_type": r[8],
            "brand": r[9] or r[10],
            "status": r[11] or "unknown",
            "connection_type": attrs.get("connection_type"),
            "wlan_band": attrs.get("wlan_band"),
            "wlan_rssi": attrs.get("wlan_rssi"),
        })
    return pins


def _fetch_samples(conn, session_id: str) -> List[Dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT id, session_id, x, y, bssid, ap_id, ssid, band, frequency_mhz,
               rssi_avg, rssi_min, rssi_max, link_speed_mbps,
               latency_ms, jitter_ms, packet_loss_pct, is_known_ap, scan_results, sampled_at
        FROM wifi_survey_samples
        WHERE session_id = ?
        ORDER BY sampled_at ASC
        """,
        [session_id],
    ).fetchall()
    samples = []
    for r in rows:
        raw_scans = r[17]
        scans = []
        if raw_scans:
            try:
                parsed = json.loads(raw_scans) if isinstance(raw_scans, str) else raw_scans
                if isinstance(parsed, list):
                    scans = parsed
            except Exception:
                scans = []
        samples.append({
            "id": r[0],
            "session_id": r[1],
            "x": r[2],
            "y": r[3],
            "bssid": r[4],
            "ap_id": r[5],
            "ssid": r[6],
            "band": r[7],
            "frequency_mhz": r[8],
            "rssi_avg": r[9],
            "rssi_min": r[10],
            "rssi_max": r[11],
            "link_speed_mbps": r[12],
            "latency_ms": r[13],
            "jitter_ms": r[14],
            "packet_loss_pct": r[15],
            "is_known_ap": bool(r[16]),
            "scan_results": scans,
            "sampled_at": r[18].isoformat() if hasattr(r[18], "isoformat") else r[18],
        })
    return samples


# --- Pydantic Schemas ---

class FloorPatch(BaseModel):
    name: Optional[str] = None
    scale_meters_per_unit: Optional[float] = None


class KnownApCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    device_id: Optional[str] = None
    bssids: List[str] = Field(default_factory=list)
    ssids: List[str] = Field(default_factory=list)
    x: Optional[float] = None
    y: Optional[float] = None
    confirmed: bool = True


class KnownApPatch(BaseModel):
    name: Optional[str] = None
    device_id: Optional[str] = None
    bssids: Optional[List[str]] = None
    ssids: Optional[List[str]] = None
    x: Optional[float] = None
    y: Optional[float] = None
    confirmed: Optional[bool] = None


class DevicePinUpsert(BaseModel):
    x: float
    y: float


class SessionCreate(BaseModel):
    label: str = Field(..., min_length=1, max_length=120)
    notes: Optional[str] = None
    device_model: Optional[str] = None


class SampleCreate(BaseModel):
    x: float
    y: float
    bssid: Optional[str] = None
    ap_id: Optional[str] = None
    ssid: Optional[str] = None
    band: Optional[str] = None
    frequency_mhz: Optional[int] = None
    rssi_avg: Optional[float] = None
    rssi_min: Optional[int] = None
    rssi_max: Optional[int] = None
    link_speed_mbps: Optional[int] = None
    latency_ms: Optional[float] = None
    jitter_ms: Optional[float] = None
    packet_loss_pct: Optional[float] = None
    scan_results: List[Dict[str, Any]] = Field(default_factory=list)


class SamplePatch(BaseModel):
    x: float
    y: float


# --- Floorplan Endpoints ---

@router.get("/floor")
async def get_floor():
    def _run():
        conn = get_connection()
        try:
            _ensure_default_floor(conn)
            r = conn.execute(
                """
                SELECT id, name, floor_index, image_path, width_px, height_px,
                       scale_meters_per_unit, updated_at
                FROM wifi_floors WHERE id = ?
                """,
                [DEFAULT_FLOOR_ID],
            ).fetchone()
            return {
                "id": r[0],
                "name": r[1],
                "floor_index": r[2],
                "image_url": r[3],
                "width_px": r[4],
                "height_px": r[5],
                "scale_meters_per_unit": r[6],
                "updated_at": r[7].isoformat() if hasattr(r[7], "isoformat") else r[7],
            }
        finally:
            conn.close()

    return await asyncio.to_thread(_run)


@router.patch("/floor")
async def update_floor(payload: FloorPatch):
    def _run():
        conn = get_connection()
        try:
            _ensure_default_floor(conn)
            if payload.name is not None:
                conn.execute(
                    "UPDATE wifi_floors SET name = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    [payload.name.strip() or "Main Floor", DEFAULT_FLOOR_ID],
                )
            if payload.scale_meters_per_unit is not None:
                conn.execute(
                    "UPDATE wifi_floors SET scale_meters_per_unit = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    [payload.scale_meters_per_unit, DEFAULT_FLOOR_ID],
                )
            commit(conn)
            r = conn.execute(
                """
                SELECT id, name, floor_index, image_path, width_px, height_px,
                       scale_meters_per_unit, updated_at
                FROM wifi_floors WHERE id = ?
                """,
                [DEFAULT_FLOOR_ID],
            ).fetchone()
            return {
                "id": r[0],
                "name": r[1],
                "floor_index": r[2],
                "image_url": r[3],
                "width_px": r[4],
                "height_px": r[5],
                "scale_meters_per_unit": r[6],
                "updated_at": r[7].isoformat() if hasattr(r[7], "isoformat") else r[7],
            }
        finally:
            conn.close()

    return await asyncio.to_thread(_run)


@router.post("/floor/image")
async def upload_floor_image(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required.")
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTS:
        raise HTTPException(status_code=400, detail="Invalid file type. Supported: PNG, JPG, WEBP.")

    chunks: List[bytes] = []
    total = 0
    while True:
        chunk = await file.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_FLOORPLAN_BYTES:
            raise HTTPException(status_code=413, detail="Floorplan image too large (max 10MB).")
        chunks.append(chunk)

    raw = b"".join(chunks)
    if not _has_valid_image_magic(raw[:16], ext):
        raise HTTPException(status_code=400, detail="File content does not match declared image type.")

    width_px, height_px = extract_image_dimensions(raw, ext)

    def _persist():
        target_dir = Path(settings.assets_dir) / "wifi_maps"
        target_dir.mkdir(parents=True, exist_ok=True)
        filename = f"floor_{DEFAULT_FLOOR_ID}_{uuid.uuid4().hex[:10]}{ext}"
        dest = target_dir / filename
        dest.write_bytes(raw)
        image_url = f"/static/wifi_maps/{filename}"

        conn = get_connection()
        try:
            _ensure_default_floor(conn)
            conn.execute(
                """
                UPDATE wifi_floors
                SET image_path = ?, width_px = ?, height_px = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                [image_url, width_px, height_px, DEFAULT_FLOOR_ID],
            )
            commit(conn)
            return {
                "id": DEFAULT_FLOOR_ID,
                "image_url": image_url,
                "width_px": width_px,
                "height_px": height_px,
            }
        finally:
            conn.close()

    return await asyncio.to_thread(_persist)


# --- Known AP Endpoints (Vendor-Agnostic) ---

@router.get("/ap-candidates")
async def get_ap_candidates():
    """Suggest router/AP devices from existing IPLoom inventory for pre-scan confirmation."""
    def _run():
        conn = get_connection()
        try:
            existing_aps = _fetch_known_aps(conn)
            linked_device_ids = {ap["device_id"] for ap in existing_aps if ap.get("device_id")}
            rows = conn.execute(
                """
                SELECT id, ip, mac, display_name, name, device_type, brand, vendor, status, attributes
                FROM devices
                ORDER BY status DESC, display_name ASC, name ASC, ip ASC
                """
            ).fetchall()
            suggested = []
            others = []
            for r in rows:
                item = {
                    "device_id": r[0],
                    "ip": r[1],
                    "mac": normalize_mac(r[2]),
                    "name": r[3] or r[4] or r[1] or r[0],
                    "device_type": r[5],
                    "brand": r[6] or r[7],
                    "status": r[8] or "unknown",
                    "already_added": r[0] in linked_device_ids,
                }
                if is_router_like_device(r[5], r[4], r[3], r[6], r[7], r[9]):
                    suggested.append(item)
                else:
                    others.append(item)
            return {
                "suggested": suggested,
                "other_count": len(others),
            }
        finally:
            conn.close()

    return await asyncio.to_thread(_run)


@router.get("/aps")
async def list_known_aps():
    def _run():
        conn = get_connection()
        try:
            return _fetch_known_aps(conn)
        finally:
            conn.close()

    return await asyncio.to_thread(_run)


@router.post("/aps")
async def create_known_ap(payload: KnownApCreate):
    def _run():
        conn = get_connection()
        try:
            _ensure_default_floor(conn)
            ap_id = str(uuid.uuid4())
            norm_bssids = sorted({m for m in (normalize_mac(b) for b in payload.bssids) if m})
            clean_ssids = sorted({s.strip() for s in payload.ssids if s.strip()})
            x = _clamp01(payload.x) if payload.x is not None else None
            y = _clamp01(payload.y) if payload.y is not None else None
            conn.execute(
                """
                INSERT INTO wifi_known_aps (id, floor_id, device_id, name, bssids, ssids, x, y, confirmed)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    ap_id,
                    DEFAULT_FLOOR_ID,
                    payload.device_id,
                    payload.name.strip(),
                    json.dumps(norm_bssids),
                    json.dumps(clean_ssids),
                    x,
                    y,
                    payload.confirmed,
                ],
            )
            commit(conn)
            aps = _fetch_known_aps(conn)
            return next((a for a in aps if a["id"] == ap_id), {"id": ap_id})
        finally:
            conn.close()

    return await asyncio.to_thread(_run)


@router.patch("/aps/{ap_id}")
async def update_known_ap(ap_id: str, payload: KnownApPatch):
    def _run():
        conn = get_connection()
        try:
            exists = conn.execute("SELECT id FROM wifi_known_aps WHERE id = ?", [ap_id]).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="Access point not found.")
            if payload.name is not None:
                conn.execute("UPDATE wifi_known_aps SET name = ? WHERE id = ?", [payload.name.strip(), ap_id])
            if payload.device_id is not None:
                conn.execute("UPDATE wifi_known_aps SET device_id = ? WHERE id = ?", [payload.device_id, ap_id])
            if payload.bssids is not None:
                norm_bssids = sorted({m for m in (normalize_mac(b) for b in payload.bssids) if m})
                conn.execute("UPDATE wifi_known_aps SET bssids = ? WHERE id = ?", [json.dumps(norm_bssids), ap_id])
            if payload.ssids is not None:
                clean_ssids = sorted({s.strip() for s in payload.ssids if s.strip()})
                conn.execute("UPDATE wifi_known_aps SET ssids = ? WHERE id = ?", [json.dumps(clean_ssids), ap_id])
            if payload.x is not None:
                conn.execute("UPDATE wifi_known_aps SET x = ? WHERE id = ?", [_clamp01(payload.x), ap_id])
            if payload.y is not None:
                conn.execute("UPDATE wifi_known_aps SET y = ? WHERE id = ?", [_clamp01(payload.y), ap_id])
            if payload.confirmed is not None:
                conn.execute("UPDATE wifi_known_aps SET confirmed = ? WHERE id = ?", [payload.confirmed, ap_id])
            commit(conn)
            aps = _fetch_known_aps(conn)
            return next((a for a in aps if a["id"] == ap_id), {"id": ap_id})
        finally:
            conn.close()

    return await asyncio.to_thread(_run)


@router.delete("/aps/{ap_id}")
async def delete_known_ap(ap_id: str):
    def _run():
        conn = get_connection()
        try:
            conn.execute("DELETE FROM wifi_known_aps WHERE id = ?", [ap_id])
            commit(conn)
            return {"deleted": True, "id": ap_id}
        finally:
            conn.close()

    return await asyncio.to_thread(_run)


# --- Device Pin Endpoints ---

@router.get("/device-pins")
async def list_device_pins():
    def _run():
        conn = get_connection()
        try:
            return _fetch_device_pins(conn)
        finally:
            conn.close()

    return await asyncio.to_thread(_run)


@router.put("/device-pins/{device_id}")
async def upsert_device_pin(device_id: str, payload: DevicePinUpsert):
    def _run():
        conn = get_connection()
        try:
            _ensure_default_floor(conn)
            conn.execute(
                """
                INSERT OR REPLACE INTO wifi_device_pins (device_id, floor_id, x, y)
                VALUES (?, ?, ?, ?)
                """,
                [device_id, DEFAULT_FLOOR_ID, _clamp01(payload.x), _clamp01(payload.y)],
            )
            commit(conn)
            return {"device_id": device_id, "floor_id": DEFAULT_FLOOR_ID, "x": _clamp01(payload.x), "y": _clamp01(payload.y)}
        finally:
            conn.close()

    return await asyncio.to_thread(_run)


@router.delete("/device-pins/{device_id}")
async def delete_device_pin(device_id: str):
    def _run():
        conn = get_connection()
        try:
            conn.execute(
                "DELETE FROM wifi_device_pins WHERE device_id = ? AND floor_id = ?",
                [device_id, DEFAULT_FLOOR_ID],
            )
            commit(conn)
            return {"deleted": True, "device_id": device_id}
        finally:
            conn.close()

    return await asyncio.to_thread(_run)


# --- Survey Sessions & Samples ---

@router.get("/sessions")
async def list_sessions():
    def _run():
        conn = get_connection()
        try:
            rows = conn.execute(
                """
                SELECT s.id, s.floor_id, s.label, s.notes, s.device_model, s.created_at,
                       COUNT(p.id) AS sample_count,
                       AVG(p.rssi_avg) AS avg_rssi
                FROM wifi_survey_sessions s
                LEFT JOIN wifi_survey_samples p ON p.session_id = s.id
                WHERE s.floor_id = ?
                GROUP BY s.id, s.floor_id, s.label, s.notes, s.device_model, s.created_at
                ORDER BY s.created_at DESC
                """,
                [DEFAULT_FLOOR_ID],
            ).fetchall()
            return [
                {
                    "id": r[0],
                    "floor_id": r[1],
                    "label": r[2],
                    "notes": r[3],
                    "device_model": r[4],
                    "created_at": r[5].isoformat() if hasattr(r[5], "isoformat") else r[5],
                    "sample_count": int(r[6] or 0),
                    "avg_rssi_dbm": round(float(r[7]), 1) if r[7] is not None else None,
                }
                for r in rows
            ]
        finally:
            conn.close()

    return await asyncio.to_thread(_run)


@router.post("/sessions")
async def create_session(payload: SessionCreate):
    def _run():
        conn = get_connection()
        try:
            _ensure_default_floor(conn)
            session_id = str(uuid.uuid4())
            conn.execute(
                """
                INSERT INTO wifi_survey_sessions (id, floor_id, label, notes, device_model)
                VALUES (?, ?, ?, ?, ?)
                """,
                [session_id, DEFAULT_FLOOR_ID, payload.label.strip(), payload.notes, payload.device_model],
            )
            commit(conn)
            return {
                "id": session_id,
                "floor_id": DEFAULT_FLOOR_ID,
                "label": payload.label.strip(),
                "notes": payload.notes,
                "device_model": payload.device_model,
                "sample_count": 0,
            }
        finally:
            conn.close()

    return await asyncio.to_thread(_run)


@router.get("/sessions/{session_id}")
async def get_session_detail(session_id: str):
    def _run():
        conn = get_connection()
        try:
            r = conn.execute(
                """
                SELECT id, floor_id, label, notes, device_model, created_at
                FROM wifi_survey_sessions WHERE id = ?
                """,
                [session_id],
            ).fetchone()
            if not r:
                raise HTTPException(status_code=404, detail="Survey session not found.")
            samples = _fetch_samples(conn, session_id)
            aps = _fetch_known_aps(conn, r[1])
            pins = _fetch_device_pins(conn, r[1])
            insights = compute_insights(samples, aps, pins)
            return {
                "id": r[0],
                "floor_id": r[1],
                "label": r[2],
                "notes": r[3],
                "device_model": r[4],
                "created_at": r[5].isoformat() if hasattr(r[5], "isoformat") else r[5],
                "samples": samples,
                "insights": insights,
            }
        finally:
            conn.close()

    return await asyncio.to_thread(_run)


@router.post("/sessions/{session_id}/samples")
async def add_sample(session_id: str, payload: SampleCreate):
    def _run():
        conn = get_connection()
        try:
            exists = conn.execute(
                "SELECT id, floor_id FROM wifi_survey_sessions WHERE id = ?",
                [session_id],
            ).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="Survey session not found.")

            aps = _fetch_known_aps(conn, exists[1])
            norm_bssid = normalize_mac(payload.bssid)
            matched_ap_id, is_known, match_type = match_bssid_to_ap(norm_bssid, payload.ssid, aps)
            ap_id = payload.ap_id or matched_ap_id
            if payload.ap_id and any(a["id"] == payload.ap_id for a in aps):
                is_known = True

            sample_id = str(uuid.uuid4())
            x = _clamp01(payload.x)
            y = _clamp01(payload.y)
            conn.execute(
                """
                INSERT INTO wifi_survey_samples (
                    id, session_id, x, y, bssid, ap_id, ssid, band, frequency_mhz,
                    rssi_avg, rssi_min, rssi_max, link_speed_mbps,
                    latency_ms, jitter_ms, packet_loss_pct, is_known_ap, scan_results
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    sample_id,
                    session_id,
                    x,
                    y,
                    norm_bssid,
                    ap_id,
                    payload.ssid,
                    payload.band,
                    payload.frequency_mhz,
                    payload.rssi_avg,
                    payload.rssi_min,
                    payload.rssi_max,
                    payload.link_speed_mbps,
                    payload.latency_ms,
                    payload.jitter_ms,
                    payload.packet_loss_pct,
                    is_known,
                    json.dumps(payload.scan_results),
                ],
            )
            commit(conn)
            return {
                "id": sample_id,
                "session_id": session_id,
                "x": x,
                "y": y,
                "bssid": norm_bssid,
                "ap_id": ap_id,
                "ssid": payload.ssid,
                "band": payload.band,
                "frequency_mhz": payload.frequency_mhz,
                "rssi_avg": payload.rssi_avg,
                "rssi_min": payload.rssi_min,
                "rssi_max": payload.rssi_max,
                "link_speed_mbps": payload.link_speed_mbps,
                "latency_ms": payload.latency_ms,
                "jitter_ms": payload.jitter_ms,
                "packet_loss_pct": payload.packet_loss_pct,
                "is_known_ap": is_known,
                "scan_results": payload.scan_results,
                "match_type": match_type,
            }
        finally:
            conn.close()

    return await asyncio.to_thread(_run)


@router.patch("/sessions/{session_id}/samples/{sample_id}")
async def update_sample_position(session_id: str, sample_id: str, payload: SamplePatch):
    def _run():
        conn = get_connection()
        try:
            x = max(0.0, min(1.0, float(payload.x)))
            y = max(0.0, min(1.0, float(payload.y)))
            conn.execute(
                "UPDATE wifi_survey_samples SET x = ?, y = ? WHERE id = ? AND session_id = ?",
                [x, y, sample_id, session_id],
            )
            commit(conn)
            return {"updated": True, "id": sample_id, "x": x, "y": y}
        finally:
            conn.close()

    return await asyncio.to_thread(_run)


@router.delete("/sessions/{session_id}/samples/{sample_id}")
async def delete_sample(session_id: str, sample_id: str):
    def _run():
        conn = get_connection()
        try:
            conn.execute(
                "DELETE FROM wifi_survey_samples WHERE id = ? AND session_id = ?",
                [sample_id, session_id],
            )
            commit(conn)
            return {"deleted": True, "id": sample_id}
        finally:
            conn.close()

    return await asyncio.to_thread(_run)


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    def _run():
        conn = get_connection()
        try:
            conn.execute("DELETE FROM wifi_survey_samples WHERE session_id = ?", [session_id])
            conn.execute("DELETE FROM wifi_survey_sessions WHERE id = ?", [session_id])
            commit(conn)
            return {"deleted": True, "id": session_id}
        finally:
            conn.close()

    return await asyncio.to_thread(_run)


@router.get("/compare")
async def compare_two_sessions(
    a: str = Query(..., description="Baseline session ID"),
    b: str = Query(..., description="Comparison session ID"),
    grid_size: int = Query(12, ge=4, le=32),
):
    def _run():
        conn = get_connection()
        try:
            sa = _fetch_samples(conn, a)
            sb = _fetch_samples(conn, b)
            return compare_sessions(sa, sb, grid_size=grid_size)
        finally:
            conn.close()

    return await asyncio.to_thread(_run)
