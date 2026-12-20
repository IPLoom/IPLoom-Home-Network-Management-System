"""Pi-hole v6 integration router."""

import json
import logging
from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel

from app.core.date_utils import now as utc_now
from app.core.db import get_connection, commit
from app.services.integrations.pihole import PiHoleClient

logger = logging.getLogger(__name__)
router = APIRouter()

MASK = "******"


class PiHoleConfig(BaseModel):
    url: str
    password: Optional[str] = None
    interval: int = 5
    enabled: bool = True


class BlockingState(BaseModel):
    enabled: bool


@router.get("/config")
def get_config():
    conn = get_connection()
    try:
        row = conn.execute("SELECT config FROM integrations WHERE name = 'pihole'").fetchone()
        if not row:
            return None
        cfg = json.loads(row[0])
        if cfg.get("password"):
            cfg["password"] = MASK
        return {**cfg, "verified": cfg.get("verified", False)}
    finally:
        conn.close()


@router.post("/config")
def save_config(config: PiHoleConfig):
    conn = get_connection()
    try:
        row = conn.execute("SELECT config FROM integrations WHERE name = 'pihole'").fetchone()
        existing = json.loads(row[0]) if row else {}
        data = config.model_dump()
        if not data.get("password") or data.get("password") in (MASK, "*****"):
            data["password"] = existing.get("password")
        for k in ("last_sync", "last_run"):
            if k in existing and k not in data:
                data[k] = existing[k]

        try:
            client = PiHoleClient(data["url"], data.get("password") or "")
            client.test_connection()
            data["verified"] = True
            data["last_check"] = utc_now().isoformat()
            data.pop("error", None)
        except Exception as e:
            data["verified"] = False
            data["error"] = str(e)

        conn.execute("INSERT OR REPLACE INTO integrations (name, config) VALUES ('pihole', ?)", [json.dumps(data)])
        commit(conn)
        return {"status": "saved", "verified": data["verified"], "error": data.get("error")}
    finally:
        conn.close()


@router.post("/verify")
def verify_connection(config: PiHoleConfig):
    password = config.password
    if password in (MASK, "*****"):
        conn = get_connection()
        try:
            row = conn.execute("SELECT config FROM integrations WHERE name = 'pihole'").fetchone()
            if row and row[0]:
                password = json.loads(row[0]).get("password", "")
        finally:
            conn.close()
    try:
        client = PiHoleClient(config.url, password or "")
        client.test_connection()
        return {"status": "ok"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Connection failed: {e}")


@router.post("/sync")
def trigger_sync(background_tasks: BackgroundTasks):
    conn = get_connection()
    try:
        row = conn.execute("SELECT config FROM integrations WHERE name = 'pihole'").fetchone()
        if not row:
            raise HTTPException(status_code=400, detail="Pi-hole not configured")
        conf = json.loads(row[0])
        from app.services.workers.scheduler import active_tasks
        from app.services.integrations import run_guarded_sync
        if "pihole" in active_tasks:
            raise HTTPException(status_code=409, detail="Pi-hole sync already in progress.")
        client = PiHoleClient(conf["url"], conf.get("password") or "")
        active_tasks.add("pihole")
        background_tasks.add_task(run_guarded_sync, "pihole", client.sync, force=True)
        return {"status": "queued", "message": "Pi-hole sync started in background"}
    finally:
        conn.close()


@router.post("/blocking")
def set_blocking(state: BlockingState):
    conn = get_connection()
    try:
        row = conn.execute("SELECT config FROM integrations WHERE name = 'pihole'").fetchone()
        if not row:
            raise HTTPException(status_code=400, detail="Pi-hole not configured")
        conf = json.loads(row[0])
        client = PiHoleClient(conf["url"], conf.get("password") or "")
        client.set_protection(state.enabled)
        return {"status": "success", "blocking_enabled": state.enabled}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))
    finally:
        conn.close()


@router.get("/data")
def get_pihole_data():
    conn = get_connection()
    try:
        row = conn.execute("SELECT config FROM integrations WHERE name = 'pihole'").fetchone()
        cfg = json.loads(row[0]) if row else {}
        verified = cfg.get("verified", False)
        if not verified or not cfg.get("enabled", True):
            return {"verified": verified, "enabled": cfg.get("enabled", False), "stats": None}

        from app.core.dns_db import get_dns_connection
        conn_dns = get_dns_connection()
        try:
            start_24h = utc_now() - timedelta(hours=24)
            stats_row = conn_dns.execute(
                "SELECT COUNT(*), COUNT(CASE WHEN is_blocked = TRUE THEN 1 END), AVG(response_time) FROM dns_logs WHERE timestamp >= ?",
                [start_24h],
            ).fetchone()
            total = int(stats_row[0] or 0)
            blocked = int(stats_row[1] or 0)
            avg_ms = float(stats_row[2] or 0)
            return {
                "verified": verified,
                "enabled": True,
                "url": cfg.get("url"),
                "last_run": cfg.get("last_run"),
                "stats": {
                    "total_queries_24h": total,
                    "blocked_queries_24h": blocked,
                    "block_percentage_24h": round((blocked / total * 100), 2) if total > 0 else 0,
                    "avg_response_time_ms": round(avg_ms, 2),
                },
            }
        finally:
            conn_dns.close()
    finally:
        conn.close()
