"""Outbound alert channel CRUD and test-send endpoints."""

import json
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.db import get_connection, commit
from app.services.alerting import ALERT_EVENT_TYPES, send_to_channel
from app.services.integrations import validate_integration_url

router = APIRouter()

_SECRET_KEYS = ("secret", "token", "bot_token")
_MASK = "******"


class AlertChannelCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    channel_type: str = Field(pattern="^(webhook|discord|telegram)$")
    config: Dict[str, Any]
    events: List[str] = Field(default_factory=lambda: ["new_device", "port_drift", "wan_down"])
    cooldown_seconds: int = Field(default=300, ge=0, le=86400)
    enabled: bool = True


class DigestConfigUpdate(BaseModel):
    enabled: bool = False
    frequency: str = Field(default="daily", pattern="^(daily|weekly)$")
    hour: int = Field(default=8, ge=0, le=23)
    day_of_week: int = Field(default=0, ge=0, le=6)


class AlertChannelUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    config: Optional[Dict[str, Any]] = None
    events: Optional[List[str]] = None
    cooldown_seconds: Optional[int] = Field(default=None, ge=0, le=86400)
    enabled: Optional[bool] = None


def _mask_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(cfg)
    for k in _SECRET_KEYS:
        if out.get(k):
            out[k] = _MASK
    return out


def _validate_channel_config(channel_type: str, cfg: Dict[str, Any]) -> None:
    if channel_type in ("webhook", "discord"):
        url = (cfg.get("url") or "").strip()
        if not url:
            raise HTTPException(status_code=400, detail="URL is required")
        try:
            validate_integration_url(url)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        if channel_type == "webhook" and cfg.get("headers") is not None:
            if not isinstance(cfg["headers"], dict) or len(cfg["headers"]) > 10:
                raise HTTPException(status_code=400, detail="Custom headers must be a JSON object with at most 10 entries")
    elif channel_type == "telegram":
        if not (cfg.get("bot_token") or "").strip() or not str(cfg.get("chat_id") or "").strip():
            raise HTTPException(status_code=400, detail="bot_token and chat_id are required")


@router.get("/event-types")
def list_event_types():
    return ALERT_EVENT_TYPES


@router.get("/channels")
def list_channels():
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, name, channel_type, config, events, cooldown_seconds, enabled, created_at FROM alert_channels ORDER BY created_at DESC"
        ).fetchall()
        return [
            {
                "id": r[0],
                "name": r[1],
                "channel_type": r[2],
                "config": _mask_config(json.loads(r[3]) if r[3] else {}),
                "events": json.loads(r[4]) if r[4] else [],
                "cooldown_seconds": r[5],
                "enabled": bool(r[6]),
                "created_at": r[7].isoformat() if r[7] else None,
            }
            for r in rows
        ]
    finally:
        conn.close()


@router.post("/channels")
def create_channel(body: AlertChannelCreate):
    _validate_channel_config(body.channel_type, body.config)
    cid = str(uuid.uuid4())
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO alert_channels (id, name, channel_type, config, events, cooldown_seconds, enabled)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [cid, body.name.strip(), body.channel_type, json.dumps(body.config), json.dumps(body.events), body.cooldown_seconds, body.enabled],
        )
        commit(conn)
        return {"id": cid, "status": "created"}
    finally:
        conn.close()


@router.put("/channels/{channel_id}")
def update_channel(channel_id: str, body: AlertChannelUpdate):
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT name, channel_type, config, events, cooldown_seconds, enabled FROM alert_channels WHERE id = ?",
            [channel_id],
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Alert channel not found")

        name, ctype, existing_cfg_raw, existing_events_raw, cooldown, enabled = row
        existing_cfg = json.loads(existing_cfg_raw) if existing_cfg_raw else {}

        new_cfg = existing_cfg
        if body.config is not None:
            new_cfg = dict(body.config)
            for k in _SECRET_KEYS:
                if new_cfg.get(k) == _MASK:
                    new_cfg[k] = existing_cfg.get(k)
            _validate_channel_config(ctype, new_cfg)

        conn.execute(
            """
            UPDATE alert_channels
            SET name = ?, config = ?, events = ?, cooldown_seconds = ?, enabled = ?
            WHERE id = ?
            """,
            [
                body.name.strip() if body.name is not None else name,
                json.dumps(new_cfg),
                json.dumps(body.events) if body.events is not None else existing_events_raw,
                body.cooldown_seconds if body.cooldown_seconds is not None else cooldown,
                body.enabled if body.enabled is not None else enabled,
                channel_id,
            ],
        )
        commit(conn)
        return {"id": channel_id, "status": "updated"}
    finally:
        conn.close()


@router.delete("/channels/{channel_id}")
def delete_channel(channel_id: str):
    conn = get_connection()
    try:
        row = conn.execute("SELECT id FROM alert_channels WHERE id = ?", [channel_id]).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Alert channel not found")
        conn.execute("DELETE FROM alert_channels WHERE id = ?", [channel_id])
        commit(conn)
        return {"status": "deleted"}
    finally:
        conn.close()


@router.post("/channels/{channel_id}/test")
async def test_channel(channel_id: str):
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT name, channel_type, config FROM alert_channels WHERE id = ?",
            [channel_id],
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Alert channel not found")
        name, ctype, cfg_raw = row
        cfg = json.loads(cfg_raw) if cfg_raw else {}
    finally:
        conn.close()

    ok, detail = await send_to_channel(
        ctype,
        cfg,
        event_type="test",
        title="IPLoom Test Alert",
        message=f"Test notification from IPLoom channel '{name}'.",
        severity="INFO",
        target="iploom",
    )
    if not ok:
        raise HTTPException(status_code=400, detail=f"Delivery failed: {detail}")
    return {"status": "sent", "detail": detail}


@router.get("/digest")
def get_digest_settings():
    from app.services.digest import get_digest_config
    return get_digest_config()


@router.put("/digest")
def update_digest_settings(body: DigestConfigUpdate):
    from app.services.digest import save_digest_config
    return save_digest_config(body.model_dump())


@router.post("/digest/send")
async def trigger_digest_send():
    from app.services.digest import send_network_digest
    return await send_network_digest()
