"""Device Groups / People CRUD, device assignment, and group-level schedules & shared quotas."""

import json
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.date_utils import now as utc_now
from app.core.db import get_connection, commit

router = APIRouter()


class GroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    kind: str = Field(default="group", pattern="^(group|person)$")
    icon: Optional[str] = Field(default=None, max_length=64)


class GroupUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    kind: Optional[str] = Field(default=None, pattern="^(group|person)$")
    icon: Optional[str] = Field(default=None, max_length=64)


class GroupDevicesAssign(BaseModel):
    device_ids: List[str] = Field(default_factory=list)


class GroupScheduleCreate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=100)
    start_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    end_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    days: str = Field(min_length=1, max_length=32)
    enabled: bool = True


class GroupQuotaUpsert(BaseModel):
    limit_bytes: int = Field(gt=0)
    period_hours: int = Field(default=24, ge=1, le=720)
    enabled: bool = True


@router.get("/")
def list_groups():
    conn = get_connection()
    try:
        rows = conn.execute("""
            SELECT g.id, g.name, g.kind, g.icon, g.created_at,
                   COUNT(d.id) AS device_count,
                   COUNT(d.id) FILTER (WHERE d.status = 'online') AS online_count
            FROM device_groups g
            LEFT JOIN devices d ON d.group_id = g.id
            GROUP BY g.id, g.name, g.kind, g.icon, g.created_at
            ORDER BY g.name ASC
        """).fetchall()
        sched_counts = dict(conn.execute(
            "SELECT group_id, COUNT(*) FROM group_block_schedules WHERE enabled = TRUE GROUP BY group_id"
        ).fetchall())
        quotas = {}
        for r in conn.execute(
            "SELECT group_id, id, limit_bytes, period_hours, current_usage, is_exceeded, enabled, last_reset_at FROM group_quotas"
        ).fetchall():
            quotas[r[0]] = {
                "id": r[1],
                "limit_bytes": r[2],
                "period_hours": r[3],
                "current_usage": r[4] or 0,
                "is_exceeded": bool(r[5]),
                "enabled": bool(r[6]),
                "last_reset_at": r[7].isoformat() if r[7] else None,
            }
        return [
            {
                "id": r[0],
                "name": r[1],
                "kind": r[2],
                "icon": r[3],
                "created_at": r[4].isoformat() if r[4] else None,
                "device_count": int(r[5] or 0),
                "online_count": int(r[6] or 0),
                "schedule_count": int(sched_counts.get(r[0], 0)),
                "quota": quotas.get(r[0]),
            }
            for r in rows
        ]
    finally:
        conn.close()


@router.post("/")
def create_group(body: GroupCreate):
    gid = str(uuid.uuid4())
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO device_groups (id, name, kind, icon) VALUES (?, ?, ?, ?)",
            [gid, body.name.strip(), body.kind, body.icon],
        )
        commit(conn)
        return {"id": gid, "name": body.name.strip(), "kind": body.kind, "icon": body.icon}
    finally:
        conn.close()


@router.put("/{group_id}")
def update_group(group_id: str, body: GroupUpdate):
    conn = get_connection()
    try:
        row = conn.execute("SELECT name, kind, icon FROM device_groups WHERE id = ?", [group_id]).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Group not found")
        name = body.name.strip() if body.name is not None else row[0]
        kind = body.kind if body.kind is not None else row[1]
        icon = body.icon if body.icon is not None else row[2]
        conn.execute(
            "UPDATE device_groups SET name = ?, kind = ?, icon = ? WHERE id = ?",
            [name, kind, icon, group_id],
        )
        commit(conn)
        return {"id": group_id, "name": name, "kind": kind, "icon": icon}
    finally:
        conn.close()


@router.delete("/{group_id}")
def delete_group(group_id: str):
    conn = get_connection()
    try:
        row = conn.execute("SELECT id FROM device_groups WHERE id = ?", [group_id]).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Group not found")
        conn.execute("UPDATE devices SET group_id = NULL WHERE group_id = ?", [group_id])
        conn.execute("DELETE FROM group_block_schedules WHERE group_id = ?", [group_id])
        conn.execute("DELETE FROM group_quotas WHERE group_id = ?", [group_id])
        conn.execute("DELETE FROM device_groups WHERE id = ?", [group_id])
        commit(conn)
        return {"status": "deleted"}
    finally:
        conn.close()


@router.post("/{group_id}/devices")
def assign_group_devices(group_id: str, body: GroupDevicesAssign):
    conn = get_connection()
    try:
        row = conn.execute("SELECT id FROM device_groups WHERE id = ?", [group_id]).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Group not found")
        conn.execute("UPDATE devices SET group_id = NULL WHERE group_id = ?", [group_id])
        for dev_id in body.device_ids:
            conn.execute("UPDATE devices SET group_id = ? WHERE id = ?", [group_id, dev_id])
        commit(conn)
        return {"group_id": group_id, "assigned": len(body.device_ids)}
    finally:
        conn.close()


@router.get("/{group_id}/schedules")
def list_group_schedules(group_id: str):
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, group_id, name, start_time, end_time, days, enabled, created_at FROM group_block_schedules WHERE group_id = ?",
            [group_id],
        ).fetchall()
        return [
            {
                "id": r[0], "group_id": r[1], "name": r[2],
                "start_time": r[3], "end_time": r[4], "days": r[5],
                "enabled": bool(r[6]), "created_at": r[7].isoformat() if r[7] else None,
            }
            for r in rows
        ]
    finally:
        conn.close()


@router.post("/{group_id}/schedules")
def create_group_schedule(group_id: str, body: GroupScheduleCreate):
    conn = get_connection()
    try:
        if not conn.execute("SELECT id FROM device_groups WHERE id = ?", [group_id]).fetchone():
            raise HTTPException(status_code=404, detail="Group not found")
        sid = str(uuid.uuid4())
        conn.execute(
            """INSERT INTO group_block_schedules (id, group_id, name, start_time, end_time, days, enabled)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            [sid, group_id, body.name, body.start_time, body.end_time, body.days, body.enabled],
        )
        commit(conn)
        return {"id": sid, "group_id": group_id, **body.model_dump()}
    finally:
        conn.close()


@router.delete("/schedules/{schedule_id}")
def delete_group_schedule(schedule_id: str):
    conn = get_connection()
    try:
        if not conn.execute("SELECT id FROM group_block_schedules WHERE id = ?", [schedule_id]).fetchone():
            raise HTTPException(status_code=404, detail="Group schedule not found")
        conn.execute("DELETE FROM group_block_schedules WHERE id = ?", [schedule_id])
        commit(conn)
        return {"status": "deleted"}
    finally:
        conn.close()


@router.get("/{group_id}/quota")
def get_group_quota(group_id: str):
    conn = get_connection()
    try:
        r = conn.execute(
            "SELECT id, group_id, limit_bytes, period_hours, current_usage, last_reset_at, is_exceeded, enabled FROM group_quotas WHERE group_id = ?",
            [group_id],
        ).fetchone()
        if not r:
            return None
        return {
            "id": r[0], "group_id": r[1], "limit_bytes": r[2], "period_hours": r[3],
            "current_usage": r[4] or 0, "last_reset_at": r[5].isoformat() if r[5] else None,
            "is_exceeded": bool(r[6]), "enabled": bool(r[7]),
        }
    finally:
        conn.close()


@router.post("/{group_id}/quota")
def upsert_group_quota(group_id: str, body: GroupQuotaUpsert):
    conn = get_connection()
    try:
        if not conn.execute("SELECT id FROM device_groups WHERE id = ?", [group_id]).fetchone():
            raise HTTPException(status_code=404, detail="Group not found")
        existing = conn.execute("SELECT id FROM group_quotas WHERE group_id = ?", [group_id]).fetchone()
        if existing:
            conn.execute(
                "UPDATE group_quotas SET limit_bytes = ?, period_hours = ?, enabled = ? WHERE group_id = ?",
                [body.limit_bytes, body.period_hours, body.enabled, group_id],
            )
            qid = existing[0]
        else:
            qid = str(uuid.uuid4())
            conn.execute(
                """INSERT INTO group_quotas (id, group_id, limit_bytes, period_hours, current_usage, last_reset_at, is_exceeded, enabled)
                   VALUES (?, ?, ?, ?, 0, ?, FALSE, ?)""",
                [qid, group_id, body.limit_bytes, body.period_hours, utc_now(), body.enabled],
            )
        commit(conn)
        return {"id": qid, "group_id": group_id, **body.model_dump()}
    finally:
        conn.close()


@router.delete("/{group_id}/quota")
def delete_group_quota(group_id: str):
    conn = get_connection()
    try:
        conn.execute("DELETE FROM group_quotas WHERE group_id = ?", [group_id])
        commit(conn)
        return {"status": "deleted"}
    finally:
        conn.close()


@router.post("/{group_id}/quota/reset")
def reset_group_quota(group_id: str):
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE group_quotas SET current_usage = 0, is_exceeded = FALSE, last_reset_at = ? WHERE group_id = ?",
            [utc_now(), group_id],
        )
        commit(conn)
        return {"status": "reset"}
    finally:
        conn.close()
