from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel
from typing import Literal, Optional
from app.services.integrations.openwrt import OpenWRTClient
from app.services.integrations.openwrt_provision import provision_openwrt_router
from app.core.db import get_connection, commit
import json
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

class OpenWRTConfig(BaseModel):
    url: str
    username: str
    password: Optional[str] = None
    enabled: bool = True
    interval: int = 15 # minutes
    verified: bool = False
    is_access_point: bool = True

class VerifyRequest(BaseModel):
    url: str
    username: str
    password: Optional[str] = None

@router.get("/config")
def get_config():
    conn = get_connection()
    try:
        row = conn.execute("SELECT config FROM integrations WHERE name = 'openwrt'").fetchone()
        
        # Also fetch verified status from config table
        v_row = conn.execute("SELECT value FROM config WHERE key = 'openwrt_verified'").fetchone()
        verified = (v_row[0] == "true") if v_row else False
        
        if row:
            conf = json.loads(row[0])
            conf["verified"] = verified
            
            # Mask password
            if conf.get("password"):
                conf["password"] = "*****"
            return conf
            
        return {"verified": verified}
    finally:
        conn.close()

@router.post("/config")
def save_config(config: OpenWRTConfig):
    conn = get_connection()
    try:
        row = conn.execute("SELECT config FROM integrations WHERE name = 'openwrt'").fetchone()
        existing = json.loads(row[0]) if row else {}
        
        new_conf = config.dict()
        if config.password is None or config.password in ("*****", "******"):
             new_conf["password"] = existing.get("password")
        
        # Merge existing state fields
        for key in ["last_sync", "last_run"]:
            if key in existing and key not in new_conf:
                new_conf[key] = existing[key]
        
        # Auto-verify on save
        verified = False
        if new_conf.get("url") and new_conf.get("enabled", True):
            try:
                client = OpenWRTClient(new_conf["url"], new_conf["username"], new_conf["password"])
                client.login()
                verified = True
            except:
                verified = False

        # Save main config
        conn.execute("INSERT OR REPLACE INTO integrations (name, config) VALUES ('openwrt', ?)", [json.dumps(new_conf)])
        
        # Save verified status to config table
        conn.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('openwrt_verified', ?)", ["true" if verified else "false"])
        
        commit(conn)
        return {"status": "saved", "verified": verified}
    finally:
        conn.close()

@router.post("/verify")
def verify_connection(creds: VerifyRequest):
    password = creds.password
    if password in ("*****", "******"):
        conn = get_connection()
        try:
            row = conn.execute("SELECT config FROM integrations WHERE name = 'openwrt'").fetchone()
            if row and row[0]:
                password = json.loads(row[0]).get("password", "")
        finally:
            conn.close()
    try:
        client = OpenWRTClient(creds.url, creds.username, password)
        client.login()
        
        # Update verified status in config table
        conn = get_connection()
        try:
            conn.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('openwrt_verified', 'true')")
            commit(conn)
            
            # Broadcast update
            from app.core.notifications import manager
            manager.broadcast_sync({
                "type": "integration_status",
                "integration": "openwrt",
                "data": { "verified": True }
            })
        finally:
             conn.close()

        return {"status": "success", "message": "Connected successfully", "verified": True}
    except Exception as e:
        # On failure, also update DB to false
        conn = get_connection()
        try:
            conn.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('openwrt_verified', 'false')")
            commit(conn)
            
            # Broadcast update
            from app.core.notifications import manager
            manager.broadcast_sync({
                "type": "integration_status",
                "integration": "openwrt",
                "data": { "verified": False, "error": str(e) }
            })
        finally:
            conn.close()
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/sync")
def trigger_sync(background_tasks: BackgroundTasks):
    conn = get_connection()
    try:
        row = conn.execute("SELECT config FROM integrations WHERE name = 'openwrt'").fetchone()
        if not row:
            raise HTTPException(status_code=400, detail="OpenWRT not configured")
        
        # Check verified status from config table
        v_row = conn.execute("SELECT value FROM config WHERE key = 'openwrt_verified'").fetchone()
        is_verified = (v_row[0] == "true") if v_row else False
        
        if not is_verified:
             raise HTTPException(status_code=400, detail="Configuration not verified. Please save or test connection first.")
             
        conf = json.loads(row[0])
        # Allow manual sync even if disabled
        # if not conf.get("enabled", True):
        #      raise HTTPException(status_code=400, detail="Integration disabled")
             
        from app.services.workers.scheduler import active_tasks
        from app.services.integrations import run_guarded_sync
        if "openwrt" in active_tasks:
            raise HTTPException(status_code=409, detail="OpenWRT sync is already in progress.")

        client = OpenWRTClient(conf["url"], conf["username"], conf["password"])
        active_tasks.add("openwrt")
        background_tasks.add_task(run_guarded_sync, "openwrt", client.sync, force=True)
        return {"status": "queued", "message": "Sync started in background"}
    finally:
        conn.close()

def _get_openwrt_client(conn):
    row = conn.execute("SELECT config FROM integrations WHERE name = 'openwrt'").fetchone()
    if not row:
        raise HTTPException(status_code=400, detail="OpenWRT not configured")
    v_row = conn.execute("SELECT value FROM config WHERE key = 'openwrt_verified'").fetchone()
    is_verified = (v_row[0] == "true") if v_row else False
    if not is_verified:
         raise HTTPException(status_code=400, detail="Configuration not verified.")
    conf = json.loads(row[0])
    return OpenWRTClient(conf["url"], conf["username"], conf["password"])

@router.post("/devices/{mac}/block")
async def block_device_endpoint(mac: str):
    if not mac or mac.lower() in ['unknown', 'n/a']:
        raise HTTPException(status_code=400, detail="Invalid MAC address")
    def _get_device_id():
        conn = get_connection()
        try:
            row = conn.execute("SELECT id FROM devices WHERE LOWER(mac) = ?", [mac.lower()]).fetchone()
            return row[0] if row else None
        finally:
            conn.close()
    try:
        import asyncio
        device_id = await asyncio.to_thread(_get_device_id)
        if not device_id:
            raise HTTPException(status_code=404, detail="Device not found")
        
        # Centralized policy update
        from app.services.policy import update_policy_flags
        await update_policy_flags(device_id, {
            "is_manual_block": True,
            "is_manual_unblock": False
        })
        
        return {"status": "success", "message": f"Device {mac} blocked successfully."}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to block device: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to block device: {str(e)}")

@router.post("/devices/{mac}/unblock")
async def unblock_device_endpoint(mac: str):
    if not mac or mac.lower() in ['unknown', 'n/a']:
        raise HTTPException(status_code=400, detail="Invalid MAC address")
    def _get_device_id():
        conn = get_connection()
        try:
            row = conn.execute("SELECT id FROM devices WHERE LOWER(mac) = ?", [mac.lower()]).fetchone()
            return row[0] if row else None
        finally:
            conn.close()
    try:
        import asyncio
        device_id = await asyncio.to_thread(_get_device_id)
        if not device_id:
            raise HTTPException(status_code=404, detail="Device not found")
        
        # Centralized policy update
        from app.services.policy import update_policy_flags
        await update_policy_flags(device_id, {
            "is_manual_block": False,
            "is_manual_unblock": True
        })
        
        return {"status": "success", "message": f"Device {mac} unblocked successfully."}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to unblock device: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to unblock device: {str(e)}")


import re
import ipaddress

_MAC_RE = re.compile(r"^([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}$")


class ReserveIPRequest(BaseModel):
    ip: str
    hostname: Optional[str] = None


@router.post("/devices/{mac}/reserve")
def reserve_device_ip(mac: str, req: ReserveIPRequest):
    if not mac or not _MAC_RE.match(mac):
        raise HTTPException(status_code=400, detail="Invalid MAC address")
    try:
        ipaddress.ip_address(req.ip)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid IP address")
    conn = get_connection()
    try:
        # Fetch device
        row = conn.execute("SELECT id, display_name, name FROM devices WHERE LOWER(mac) = ?", [mac.lower()]).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Device not found")
        device_id, display_name, name = row
        device_hostname = display_name or name or f"Device-{mac[-5:]}"
        
        # Instantiate OpenWRT client
        client = _get_openwrt_client(conn)
        
        # Reserve IP on OpenWRT router
        client.reserve_ip(mac, req.ip, req.hostname or device_hostname)
        
        # Update local database
        conn.execute(
            "UPDATE devices SET ip = ?, ip_type = 'reserved' WHERE id = ?",
            [req.ip, device_id]
        )
        commit(conn)
        
        return {"status": "success", "message": f"IP {req.ip} reserved for {mac} successfully."}
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to reserve IP: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()


@router.post("/devices/{mac}/unreserve")
def unreserve_device_ip(mac: str):
    if not mac or not _MAC_RE.match(mac):
        raise HTTPException(status_code=400, detail="Invalid MAC address")
    conn = get_connection()
    try:
        # Fetch device
        row = conn.execute("SELECT id FROM devices WHERE LOWER(mac) = ?", [mac.lower()]).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Device not found")
        device_id = row[0]
        
        # Instantiate OpenWRT client
        client = _get_openwrt_client(conn)
        
        # Unreserve IP on OpenWRT router
        client.unreserve_ip(mac)
        
        # Update local database
        conn.execute(
            "UPDATE devices SET ip_type = 'dynamic' WHERE id = ?",
            [device_id]
        )
        commit(conn)
        
        return {"status": "success", "message": f"IP reservation removed for {mac} successfully."}
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to remove IP reservation: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()



@router.get("/data")
def get_openwrt_data():
    conn = get_connection()
    try:
        # Check config & verified
        row = conn.execute("SELECT config FROM integrations WHERE name = 'openwrt'").fetchone()
        config = json.loads(row[0]) if row else {}

        v_row = conn.execute("SELECT value FROM config WHERE key = 'openwrt_verified'").fetchone()
        verified = (v_row[0] == "true") if v_row else False

        if not verified or not config.get("enabled", True):
            return {
                "verified": verified,
                "enabled": config.get("enabled", False),
                "devices": []
            }

        # Fetch devices synced by OpenWrt
        rows = conn.execute(
            """
            SELECT d.id, d.ip, d.mac, d.name, d.display_name, d.status, d.attributes, d.last_seen, s.attributes, d.icon,
                   d.is_trusted, d.ip_type, d.is_blocked, d.brand_icon, d.device_type, d.vendor
            FROM devices d
            JOIN device_discovery_sources s ON d.id = s.device_id
            WHERE s.source = 'openwrt'
            """
        ).fetchall()

        devices = []
        for r in rows:
            dev_id, ip, mac, name, display_name, status, attrs_str, last_seen, src_attrs_str, icon, is_trusted, ip_type, is_blocked, brand_icon, device_type, vendor = r
            attrs = {}
            if attrs_str:
                try:
                    attrs = json.loads(attrs_str)
                except:
                    pass
            if src_attrs_str:
                try:
                    attrs.update(json.loads(src_attrs_str))
                except:
                    pass

            devices.append({
                "id": dev_id,
                "ip": ip,
                "mac": mac,
                "name": display_name or name or mac or "Unknown",
                "status": status,
                "icon": icon,
                "last_seen": last_seen.isoformat() if last_seen else None,
                "attributes": attrs,
                "is_trusted": bool(is_trusted),
                "ip_type": ip_type,
                "is_blocked": bool(is_blocked),
                "brand_icon": brand_icon,
                "device_type": device_type,
                "vendor": vendor
            })

        return {
            "verified": verified,
            "enabled": config.get("enabled", True),
            "last_run": config.get("last_run"),
            "url": config.get("url"),
            "devices": devices
        }
    except Exception as e:
        logger.error(f"Error fetching OpenWrt integration data: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()


@router.get("/router-health")
def get_openwrt_router_health():
    """Fetch live router CPU/RAM/uptime, WAN interface status, and active port forwards."""
    conn = get_connection()
    try:
        client = _get_openwrt_client(conn)
        try:
            return {
                "system": client.get_system_info(),
                "wan": client.get_wan_status(),
                "port_forwards": client.get_port_forwards(),
            }
        finally:
            try:
                client.session.close()
            except Exception:
                pass
    except HTTPException:
        raise
    except Exception as e:
        logger.warning(f"Failed to fetch OpenWrt router health: {e}")
        raise HTTPException(status_code=502, detail=f"OpenWrt router unreachable: {e}")
    finally:
        conn.close()


class ProvisionRequest(BaseModel):
    host: str
    port: int = 22
    username: Optional[str] = "root"
    password: Optional[str] = None
    profile_id: Optional[str] = None
    key_id: Optional[str] = None
    trust_fingerprint: Optional[str] = None
    mode: Literal["dry_run", "apply"] = "dry_run"
    include_luci_app: bool = False


@router.post("/provision")
def provision_router(req: ProvisionRequest):
    """Dry-run inspect or idempotently provision an OpenWrt router over SSH."""
    try:
        return provision_openwrt_router(
            host=req.host,
            port=req.port,
            username=req.username,
            password=req.password,
            profile_id=req.profile_id,
            key_id=req.key_id,
            trust_fingerprint=req.trust_fingerprint,
            mode=req.mode,
            include_luci_app=req.include_luci_app,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        # Use 400 (not 401) so the UI axios interceptor doesn't treat a router SSH
        # credential failure as an expired IPLoom session and redirect to /login.
        raise HTTPException(status_code=400, detail=str(e))
    except ConnectionError as e:
        raise HTTPException(status_code=502, detail=str(e))
    except Exception as e:
        logger.error(f"OpenWrt provisioning error: {e}")
        raise HTTPException(status_code=500, detail=f"Provisioning failed: {e}")

