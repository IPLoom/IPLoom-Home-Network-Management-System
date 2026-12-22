"""WAN & Gateway health status, history, on-demand probe, and config endpoints."""

from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.core.date_utils import now as utc_now
from app.core.db import get_connection
from app.routers.analytics import get_date_range
from app.services.workers.wan_monitor import get_wan_config, run_wan_probe, run_wan_speedtest, save_wan_config

router = APIRouter()


class WanConfigPayload(BaseModel):
    enabled: bool = True
    interval_seconds: int = Field(default=60, ge=15, le=3600)
    gateway_ip: str = ""
    wan_target: str = Field(default="1.1.1.1", min_length=3, max_length=128)
    wan_port: int = Field(default=443, ge=1, le=65535)
    check_public_ip: bool = True
    speedtest_enabled: bool = True
    speedtest_interval_hours: int = Field(default=1, ge=1, le=168)
    probe_retention_days: int = Field(default=30, ge=1, le=365)
    speedtest_retention_days: int = Field(default=90, ge=1, le=730)


@router.get("/config")
def read_wan_config():
    return get_wan_config()


@router.put("/config")
def update_wan_config(body: WanConfigPayload):
    return save_wan_config(body.model_dump())


@router.post("/probe")
async def trigger_wan_probe():
    return await run_wan_probe(force_public_ip=True)


@router.post("/speedtest")
async def trigger_wan_speedtest():
    try:
        return await run_wan_speedtest()
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Speedtest failed: {e}")


@router.get("/speedtests")
def list_wan_speedtests(limit: int = Query(30, ge=1, le=200)):
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT id, timestamp, down_mbps, up_mbps, idle_ms, loaded_ms, jitter_ms
               FROM wan_speedtests
               ORDER BY timestamp DESC
               LIMIT ?""",
            [limit],
        ).fetchall()
        return [
            {
                "id": r[0],
                "timestamp": r[1].isoformat() if r[1] else None,
                "down_mbps": r[2],
                "up_mbps": r[3],
                "idle_ms": r[4],
                "loaded_ms": r[5],
                "jitter_ms": r[6],
            }
            for r in rows
        ]
    finally:
        conn.close()


@router.get("/status")
def get_wan_status():
    conn = get_connection()
    now = utc_now()
    since_24h = now - timedelta(hours=24)
    try:
        latest_wan = conn.execute(
            """
            SELECT timestamp, target, reachable, latency_ms, packet_loss_pct, public_ip
            FROM wan_health_history
            WHERE target_type = 'wan'
            ORDER BY timestamp DESC LIMIT 1
            """
        ).fetchone()
        latest_gw = conn.execute(
            """
            SELECT timestamp, target, reachable, latency_ms, packet_loss_pct
            FROM wan_health_history
            WHERE target_type = 'gateway'
            ORDER BY timestamp DESC LIMIT 1
            """
        ).fetchone()
        agg = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                COUNT(CASE WHEN reachable = TRUE THEN 1 END) AS ok_cnt,
                AVG(latency_ms) AS avg_ms,
                quantile_cont(latency_ms, 0.95) AS p95_ms
            FROM wan_health_history
            WHERE target_type = 'wan' AND timestamp >= ?
            """,
            [since_24h],
        ).fetchone()

        total = int(agg[0] or 0)
        ok_cnt = int(agg[1] or 0)
        uptime_pct = round((ok_cnt / total * 100.0), 2) if total > 0 else None

        return {
            "wan": {
                "timestamp": latest_wan[0].isoformat() if latest_wan and latest_wan[0] else None,
                "target": latest_wan[1] if latest_wan else None,
                "reachable": bool(latest_wan[2]) if latest_wan else None,
                "latency_ms": round(float(latest_wan[3]), 1) if latest_wan and latest_wan[3] is not None else None,
                "packet_loss_pct": float(latest_wan[4]) if latest_wan and latest_wan[4] is not None else None,
            },
            "gateway": {
                "timestamp": latest_gw[0].isoformat() if latest_gw and latest_gw[0] else None,
                "target": latest_gw[1] if latest_gw else None,
                "reachable": bool(latest_gw[2]) if latest_gw else None,
                "latency_ms": round(float(latest_gw[3]), 1) if latest_gw and latest_gw[3] is not None else None,
                "packet_loss_pct": float(latest_gw[4]) if latest_gw and latest_gw[4] is not None else None,
            } if latest_gw else None,
            "public_ip": latest_wan[5] if latest_wan else None,
            "uptime_24h_pct": uptime_pct,
            "avg_latency_24h_ms": round(float(agg[2]), 1) if agg and agg[2] is not None else None,
            "p95_latency_24h_ms": round(float(agg[3]), 1) if agg and agg[3] is not None else None,
            "samples_24h": total,
        }
    finally:
        conn.close()


@router.get("/history")
def get_wan_history(range: str = "24h", limit: int = Query(500, ge=10, le=2000)):
    conn = get_connection()
    start_time, end_time, _, _ = get_date_range(range)
    try:
        rows = conn.execute(
            """
            SELECT timestamp, target_type, target, reachable, latency_ms, packet_loss_pct
            FROM wan_health_history
            WHERE timestamp >= ? AND timestamp <= ?
            ORDER BY timestamp ASC
            LIMIT ?
            """,
            [start_time, end_time, limit],
        ).fetchall()
        return [
            {
                "timestamp": r[0].isoformat() if r[0] else None,
                "target_type": r[1],
                "target": r[2],
                "reachable": bool(r[3]),
                "latency_ms": round(float(r[4]), 2) if r[4] is not None else None,
                "packet_loss_pct": float(r[5]) if r[5] is not None else 0.0,
            }
            for r in rows
        ]
    finally:
        conn.close()
