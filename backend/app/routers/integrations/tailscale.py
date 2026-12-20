import json
from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel
from typing import Optional, Dict, Any

from app.core.db import get_connection, commit
from app.services.integrations.tailscale import TailscaleClient
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

class TailscaleConfig(BaseModel):
    api_key: str
    tailnet: Optional[str] = "-"
    enabled: bool = True

MASKED_KEY = "******"

@router.get("/config")
def get_config():
    """Get the current Tailscale configuration."""
    conn = get_connection()
    try:
        row = conn.execute("SELECT config FROM integrations WHERE name = 'tailscale'").fetchone()
        if row and row[0]:
            data = json.loads(row[0])
            if data.get("api_key"):
                data["api_key"] = MASKED_KEY
            return data
        return {"api_key": "", "tailnet": "-", "enabled": False}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

@router.post("/config")
def save_config(config: TailscaleConfig):
    """Save the Tailscale configuration."""
    conn = get_connection()
    try:
        existing = conn.execute("SELECT config FROM integrations WHERE name = 'tailscale'").fetchone()
        existing_cfg = json.loads(existing[0]) if existing and existing[0] else {}

        payload = config.model_dump()
        if not payload.get("api_key") or payload.get("api_key") in (MASKED_KEY, "*****"):
            payload["api_key"] = existing_cfg.get("api_key", "")

        for key in ("last_sync", "last_run", "interval"):
            if key in existing_cfg and key not in payload:
                payload[key] = existing_cfg[key]

        conn.execute(
            "INSERT OR REPLACE INTO integrations (name, config) VALUES ('tailscale', ?)",
            [json.dumps(payload)]
        )
        commit(conn)
        return {"status": "success", "message": "Tailscale config saved"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

@router.post("/verify")
def verify_credentials(config: TailscaleConfig):
    """Verify Tailscale API credentials."""
    api_key = config.api_key
    if not api_key or api_key in (MASKED_KEY, "*****"):
        conn = get_connection()
        try:
            row = conn.execute("SELECT config FROM integrations WHERE name = 'tailscale'").fetchone()
            if row and row[0]:
                api_key = json.loads(row[0]).get("api_key", "")
        finally:
            conn.close()
    try:
        client = TailscaleClient(api_key, config.tailnet)
        client.verify()
        return {"status": "success", "message": "Connection verified"}
    except Exception as e:
        logger.error(f"Tailscale verification failed: {e}")
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/sync")
def sync_now(background_tasks: BackgroundTasks):
    """Trigger a manual sync of Tailscale devices."""
    conn = get_connection()
    try:
        row = conn.execute("SELECT config FROM integrations WHERE name = 'tailscale'").fetchone()
        if not row or not row[0]:
            raise HTTPException(status_code=404, detail="Tailscale not configured")
            
        config = json.loads(row[0])
        if not config.get("enabled", False):
            raise HTTPException(status_code=400, detail="Tailscale integration is disabled")
            
        from app.services.workers.scheduler import active_tasks
        from app.services.integrations import run_guarded_sync
        if "tailscale" in active_tasks:
            raise HTTPException(status_code=409, detail="Tailscale sync is already in progress.")

        client = TailscaleClient(config["api_key"], config["tailnet"])
        active_tasks.add("tailscale")
        # Run sync in background so we don't block the API request
        background_tasks.add_task(run_guarded_sync, "tailscale", client.sync)
        
        return {"status": "success", "message": "Sync started in the background"}
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

class VpnNodeUpdate(BaseModel):
    is_trusted: Optional[bool] = None
    device_id: Optional[str] = None

@router.get("/devices")
def get_devices():
    """Get all Tailscale VPN nodes along with linked LAN device info."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT v.id, v.node_id, v.ip, v.hostname, v.os, v.client_version,
                   v.last_seen, v.status, v.is_trusted, v.device_id,
                   COALESCE(d.display_name, d.name, d.ip) as linked_device_name,
                   d.ip as linked_device_ip,
                   d.mac as linked_device_mac,
                   v.key_expiry, v.key_expiry_disabled, v.advertised_routes,
                   v.enabled_routes, v.is_exit_node, v.update_available
            FROM vpn_nodes v
            LEFT JOIN devices d ON v.device_id = d.id
            WHERE v.provider = 'tailscale'
            """
        ).fetchall()
        devices = []
        for r in rows:
            devices.append({
                "id": r[0],
                "node_id": r[1],
                "ip": r[2],
                "name": r[3],
                "display_name": r[3],
                "os": r[4],
                "client_version": r[5],
                "last_seen": r[6].isoformat() if r[6] else None,
                "status": r[7],
                "is_trusted": r[8],
                "device_id": r[9],
                "linked_device_name": r[10],
                "linked_device_ip": r[11],
                "linked_device_mac": r[12],
                "key_expiry": r[13].isoformat() if r[13] else None,
                "key_expiry_disabled": bool(r[14]) if r[14] is not None else False,
                "advertised_routes": json.loads(r[15]) if r[15] else [],
                "enabled_routes": json.loads(r[16]) if r[16] else [],
                "is_exit_node": bool(r[17]) if r[17] is not None else False,
                "update_available": bool(r[18]) if r[18] is not None else False,
            })
        return devices
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

@router.patch("/devices/{vpn_node_id}")
def update_device(vpn_node_id: str, update: VpnNodeUpdate):
    """Update a Tailscale VPN node (trust status and/or linked LAN device_id)."""
    conn = get_connection()
    try:
        exists = conn.execute("SELECT id FROM vpn_nodes WHERE id = ?", [vpn_node_id]).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Tailscale node not found")

        fields = update.model_fields_set
        if "is_trusted" in fields and update.is_trusted is not None:
            conn.execute("UPDATE vpn_nodes SET is_trusted = ? WHERE id = ?", [update.is_trusted, vpn_node_id])

        if "device_id" in fields:
            if update.device_id is not None:
                dev = conn.execute("SELECT id FROM devices WHERE id = ?", [update.device_id]).fetchone()
                if not dev:
                    raise HTTPException(status_code=404, detail="Target LAN device not found")
            conn.execute("UPDATE vpn_nodes SET device_id = ? WHERE id = ?", [update.device_id, vpn_node_id])

        commit()
        return {"status": "success"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

@router.delete("/devices/{device_id}")
def delete_device(device_id: str):
    """Delete a Tailscale VPN node."""
    conn = get_connection()
    try:
        conn.execute("DELETE FROM vpn_nodes WHERE id = ?", [device_id])
        commit()
        return {"status": "success"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()
