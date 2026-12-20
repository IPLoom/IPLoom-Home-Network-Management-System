"""Homelab Service Uptime & TLS Certificate Monitor API."""

import asyncio
import uuid
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.core.db import get_connection, commit
from app.services.integrations import validate_integration_url
from app.services.workers.service_monitor import run_single_monitor

router = APIRouter()


class ServiceMonitorCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    kind: str = Field(default="http", pattern="^(http|tcp|tls)$")
    target: str = Field(min_length=3, max_length=255)
    device_id: Optional[str] = None
    interval_seconds: int = Field(default=60, ge=15, le=3600)
    expected_status: int = Field(default=200, ge=0, le=599)
    enabled: bool = True


class ServiceMonitorUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    target: Optional[str] = Field(default=None, min_length=3, max_length=255)
    device_id: Optional[str] = None
    interval_seconds: Optional[int] = Field(default=None, ge=15, le=3600)
    expected_status: Optional[int] = Field(default=None, ge=0, le=599)
    enabled: Optional[bool] = None


def _validate_target(kind: str, target: str) -> None:
    if kind == "http":
        try:
            validate_integration_url(target)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    elif kind == "tcp" and ":" not in target:
        raise HTTPException(status_code=400, detail="TCP target must be host:port")


@router.get("/")
def list_monitors(device_id: Optional[str] = Query(default=None)):
    conn = get_connection()
    try:
        sql = "SELECT id, device_id, name, kind, target, interval_seconds, expected_status, enabled, created_at FROM service_monitors"
        params = []
        if device_id:
            sql += " WHERE device_id = ?"
            params.append(device_id)
        sql += " ORDER BY created_at DESC"
        rows = conn.execute(sql, params).fetchall()

        results = []
        for r in rows:
            mid = r[0]
            latest = conn.execute(
                """SELECT up, latency_ms, status_code, cert_days_left, error, timestamp
                   FROM service_monitor_history WHERE monitor_id = ?
                   ORDER BY timestamp DESC LIMIT 1""",
                [mid],
            ).fetchone()
            up_row = conn.execute(
                """SELECT COUNT(*), COUNT(*) FILTER (WHERE up = TRUE)
                   FROM service_monitor_history
                   WHERE monitor_id = ? AND timestamp >= now() - INTERVAL '24 hours'""",
                [mid],
            ).fetchone()
            tot_24 = int(up_row[0] or 0)
            up_24 = int(up_row[1] or 0)
            results.append({
                "id": mid,
                "device_id": r[1],
                "name": r[2],
                "kind": r[3],
                "target": r[4],
                "interval_seconds": r[5],
                "expected_status": r[6],
                "enabled": bool(r[7]),
                "created_at": r[8].isoformat() if r[8] else None,
                "uptime_24h_pct": round((up_24 / tot_24) * 100.0, 2) if tot_24 > 0 else None,
                "latest": {
                    "up": bool(latest[0]),
                    "latency_ms": latest[1],
                    "status_code": latest[2],
                    "cert_days_left": latest[3],
                    "error": latest[4],
                    "timestamp": latest[5].isoformat() if latest[5] else None,
                } if latest else None,
            })
        return results
    finally:
        conn.close()


@router.post("/")
def create_monitor(body: ServiceMonitorCreate):
    _validate_target(body.kind, body.target.strip())
    mid = str(uuid.uuid4())
    conn = get_connection()
    try:
        conn.execute(
            """INSERT INTO service_monitors (id, device_id, name, kind, target, interval_seconds, expected_status, enabled)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            [mid, body.device_id, body.name.strip(), body.kind, body.target.strip(), body.interval_seconds, body.expected_status, body.enabled],
        )
        commit(conn)
        return {"id": mid, "status": "created"}
    finally:
        conn.close()


@router.put("/{monitor_id}")
def update_monitor(monitor_id: str, body: ServiceMonitorUpdate):
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT name, kind, target, device_id, interval_seconds, expected_status, enabled FROM service_monitors WHERE id = ?",
            [monitor_id],
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Monitor not found")
        new_target = body.target.strip() if body.target is not None else row[2]
        _validate_target(row[1], new_target)
        conn.execute(
            """UPDATE service_monitors
               SET name = ?, target = ?, device_id = ?, interval_seconds = ?, expected_status = ?, enabled = ?
               WHERE id = ?""",
            [
                body.name.strip() if body.name is not None else row[0],
                new_target,
                body.device_id if body.device_id is not None else row[3],
                body.interval_seconds if body.interval_seconds is not None else row[4],
                body.expected_status if body.expected_status is not None else row[5],
                body.enabled if body.enabled is not None else row[6],
                monitor_id,
            ],
        )
        commit(conn)
        return {"id": monitor_id, "status": "updated"}
    finally:
        conn.close()


@router.delete("/{monitor_id}")
def delete_monitor(monitor_id: str):
    conn = get_connection()
    try:
        if not conn.execute("SELECT id FROM service_monitors WHERE id = ?", [monitor_id]).fetchone():
            raise HTTPException(status_code=404, detail="Monitor not found")
        conn.execute("DELETE FROM service_monitor_history WHERE monitor_id = ?", [monitor_id])
        conn.execute("DELETE FROM service_monitors WHERE id = ?", [monitor_id])
        commit(conn)
        return {"status": "deleted"}
    finally:
        conn.close()


@router.post("/{monitor_id}/probe")
async def probe_monitor_now(monitor_id: str):
    def _get():
        conn = get_connection()
        try:
            r = conn.execute(
                "SELECT id, device_id, name, kind, target, interval_seconds, expected_status FROM service_monitors WHERE id = ?",
                [monitor_id],
            ).fetchone()
            if not r:
                return None
            return {
                "id": r[0], "device_id": r[1], "name": r[2], "kind": r[3],
                "target": r[4], "interval_seconds": r[5], "expected_status": r[6],
            }
        finally:
            conn.close()

    mon = await asyncio.to_thread(_get)
    if not mon:
        raise HTTPException(status_code=404, detail="Monitor not found")
    return await run_single_monitor(mon)
