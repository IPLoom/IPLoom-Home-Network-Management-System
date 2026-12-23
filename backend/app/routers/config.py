from fastapi import APIRouter, HTTPException, Request, status
from app.core.db import get_connection, commit
from app.core.auth import verify_ws_token
from app.models.config import ConfigItem, ConfigUpdate
import asyncio
import json
from typing import Any
from app.services.mqtt import MQTTManager
import logging

from app.services.discovery import DiscoveryService

logger = logging.getLogger(__name__)
router = APIRouter()
public_router = APIRouter()

MASKED_SECRET = "******"
_SENSITIVE_KEY_TOKENS = ("password", "secret", "api_key", "token")


def _is_sensitive_key(key: str) -> bool:
    lowered = key.lower()
    return any(tok in lowered for tok in _SENSITIVE_KEY_TOKENS)


def _mask_if_sensitive(key: str, value: str) -> str:
    if value and _is_sensitive_key(key):
        return MASKED_SECRET
    return value


@public_router.get("/discover")
async def discover_network(request: Request):
    """Attempt to auto-detect local network configuration and services (cached).
    Public only during initial onboarding (zero users); requires Bearer auth afterwards.
    """
    def _has_users() -> bool:
        conn = get_connection()
        try:
            row = conn.execute("SELECT COUNT(*) FROM users").fetchone()
            return bool(row and row[0] > 0)
        finally:
            conn.close()

    if await asyncio.to_thread(_has_users):
        auth_header = request.headers.get("authorization", "")
        token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else None
        user = await verify_ws_token(token) if token else None
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required",
                headers={"WWW-Authenticate": "Bearer"},
            )
    return await DiscoveryService.get_cached_discovery()

@router.get("/", response_model=list[ConfigItem])
async def list_config():
    def query():
        conn = get_connection()
        try:
            rows = conn.execute("SELECT key, value FROM config").fetchall()
            return [ConfigItem(key=r[0], value=_mask_if_sensitive(r[0], r[1] or "")) for r in rows]
        finally:
            conn.close()
    return await asyncio.to_thread(query)

@router.get("/{key}", response_model=ConfigItem)
async def get_config_item(key: str):
    def query():
        conn = get_connection()
        try:
            row = conn.execute("SELECT key, value FROM config WHERE key = ?", [key]).fetchone()
            if not row:
                return ConfigItem(key=key, value="")
            return ConfigItem(key=row[0], value=_mask_if_sensitive(row[0], row[1] or ""))
        finally:
            conn.close()
    return await asyncio.to_thread(query)

@router.put("/{key}", response_model=ConfigItem)
async def upsert_config_item(key: str, payload: ConfigUpdate):
    value_to_save = payload.value
    if key == "timezone":
        from app.core.date_utils import validate_timezone
        try:
            value_to_save = validate_timezone(value_to_save)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    def update():
        conn = get_connection()
        try:
            if _is_sensitive_key(key) and value_to_save == MASKED_SECRET:
                return
            conn.execute(
                """
                INSERT OR REPLACE INTO config (key, value, updated_at)
                VALUES (?, ?, now())
                """,
                [key, value_to_save],
            )
            commit(conn)
            logged_val = MASKED_SECRET if _is_sensitive_key(key) else value_to_save
            logger.info(f"Updated config {key} to {logged_val}")
        finally:
            conn.close()
    await asyncio.to_thread(update)
    if key == "timezone":
        from app.services.maintenance.scheduler import reschedule_nightly_maintenance
        reschedule_nightly_maintenance()
    return ConfigItem(key=key, value=_mask_if_sensitive(key, value_to_save))

@router.post("/", response_model=list[ConfigItem])
async def bulk_update_config(payload: dict[str, Any]):
    if "timezone" in payload:
        from app.core.date_utils import validate_timezone
        try:
            payload = {**payload, "timezone": validate_timezone(str(payload["timezone"] or ""))}
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    def update():
        conn = get_connection()
        results = []
        mqtt_changed = False
        try:
            for key, value in payload.items():
                if key.startswith("mqtt_"):
                    mqtt_changed = True
                    
                if not isinstance(value, str):
                    val_str = json.dumps(value)
                else:
                    val_str = value

                if _is_sensitive_key(key) and val_str == MASKED_SECRET:
                    results.append(ConfigItem(key=key, value=MASKED_SECRET))
                    continue

                conn.execute(
                    """
                    INSERT OR REPLACE INTO config (key, value, updated_at)
                    VALUES (?, ?, now())
                    """,
                    [key, val_str],
                )
                results.append(ConfigItem(key=key, value=_mask_if_sensitive(key, val_str)))
            commit(conn)
            logger.info(f"Bulk updated {len(payload)} config items")
            return results, mqtt_changed
        finally:
            conn.close()
            
    results, mqtt_changed = await asyncio.to_thread(update)
    if "timezone" in payload:
        from app.services.maintenance.scheduler import reschedule_nightly_maintenance
        reschedule_nightly_maintenance()
    
    if mqtt_changed:
        logger.info("MQTT settings changed, reconnecting persistent client...")
        # Reconnect the persistent client with updated config so the live
        # connection immediately uses the new broker/credentials.
        def reconnect_mqtt():
            MQTTManager.get_instance().reconnect()
            
        await asyncio.to_thread(reconnect_mqtt)
        
    return results
