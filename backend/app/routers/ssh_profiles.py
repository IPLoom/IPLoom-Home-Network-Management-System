import json
import math
import uuid
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.core.db import get_connection, commit
from app.core.vault import encrypt
from app.routers.ssh import _key_fingerprint, load_pkey

router = APIRouter()

MAX_KEY_BYTES = 32 * 1024


class KeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    private_key: str = Field(min_length=1, max_length=MAX_KEY_BYTES)
    passphrase: Optional[str] = Field(default=None, max_length=256)
    certificate: Optional[str] = Field(default=None, max_length=MAX_KEY_BYTES)


class ProfileIn(BaseModel):
    ip: str = Field(min_length=1, max_length=64)
    port: int = Field(default=22, ge=1, le=65535)
    username: str = Field(min_length=1, max_length=64)
    auth_type: str = Field(pattern="^(password|key)$")
    password: Optional[str] = Field(default=None, max_length=256)
    key_id: Optional[str] = None


class SnippetIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    command: str = Field(min_length=1, max_length=1024)


def _ssh_port_from(open_ports) -> Optional[int]:
    """Return the SSH port found in a device's open_ports JSON, else None."""
    if isinstance(open_ports, str):
        try:
            open_ports = json.loads(open_ports)
        except ValueError:
            return None
    for p in open_ports or []:
        port = p.get("port") if isinstance(p, dict) else p
        service = str(p.get("service", "")).lower() if isinstance(p, dict) else ""
        if port == 22 or service == "ssh":
            return int(port)
    return None


@router.get("/candidates")
def list_candidates(
    page: Optional[int] = Query(default=None, ge=1),
    limit: Optional[int] = Query(default=None, ge=1, le=200),
    search: Optional[str] = Query(default=None, max_length=128),
):
    conn = get_connection()
    try:
        profiles = {
            (r[0], r[1]): {"id": r[2], "username": r[3], "auth_type": r[4], "key_id": r[5]}
            for r in conn.execute("SELECT ip, port, id, username, auth_type, key_id FROM ssh_profiles").fetchall()
        }
        rows = conn.execute(
            "SELECT id, ip, display_name, name, status, icon, open_ports FROM devices"
        ).fetchall()
        out = []
        q = (search or "").strip().lower()
        for r in rows:
            port = _ssh_port_from(r[6])
            profile = next((v for (ip, _p), v in profiles.items() if ip == r[1]), None)
            if port is None and profile is None:
                continue
            if profile is not None and port is None:
                port = next(p for (ip, p) in profiles if ip == r[1])
            display = r[2] or r[3] or r[1]
            if q and q not in display.lower() and q not in (r[1] or "").lower():
                continue
            out.append({
                "device_id": r[0], "ip": r[1], "name": display,
                "status": r[4], "icon": r[5], "port": port,
                "profile": profile,
            })
        out.sort(key=lambda d: (d["status"] != "online", d["profile"] is None, d["name"].lower()))
        # Deduplicate by (ip, port) so stale/duplicate device rows never appear twice in SSH list
        deduped = []
        seen_keys = set()
        for item in out:
            key = (item["ip"], item["port"])
            if key in seen_keys:
                continue
            seen_keys.add(key)
            deduped.append(item)
        out = deduped
        if page is not None or limit is not None:
            eff_page = page or 1
            eff_limit = limit or 20
            total = len(out)
            total_pages = max(1, math.ceil(total / eff_limit))
            start = (eff_page - 1) * eff_limit
            return {
                "items": out[start:start + eff_limit],
                "total": total,
                "page": eff_page,
                "limit": eff_limit,
                "total_pages": total_pages,
            }
        return out
    finally:
        conn.close()


@router.get("/keys")
def list_keys():
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, name, key_type, fingerprint, certificate IS NOT NULL, passphrase_enc IS NOT NULL, created_at "
            "FROM ssh_keys ORDER BY created_at DESC"
        ).fetchall()
        return [
            {"id": r[0], "name": r[1], "key_type": r[2], "fingerprint": r[3],
             "has_certificate": bool(r[4]), "has_passphrase": bool(r[5]), "created_at": r[6]}
            for r in rows
        ]
    finally:
        conn.close()


@router.post("/keys")
def create_key(body: KeyIn):
    try:
        pkey = load_pkey(body.private_key, body.passphrase, body.certificate)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    key_id = str(uuid.uuid4())
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO ssh_keys (id, name, key_type, fingerprint, private_key_enc, passphrase_enc, certificate) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            [key_id, body.name.strip(), pkey.get_name(), _key_fingerprint(pkey),
             encrypt(body.private_key), encrypt(body.passphrase), (body.certificate or "").strip() or None],
        )
        commit()
    finally:
        conn.close()
    return {"id": key_id, "name": body.name.strip(), "key_type": pkey.get_name(), "fingerprint": _key_fingerprint(pkey)}


@router.delete("/keys/{key_id}")
def delete_key(key_id: str):
    conn = get_connection()
    try:
        if conn.execute("SELECT 1 FROM ssh_profiles WHERE key_id = ?", [key_id]).fetchone():
            raise HTTPException(status_code=409, detail="Key is used by a saved profile. Remove the profile first.")
        conn.execute("DELETE FROM ssh_keys WHERE id = ?", [key_id])
        commit()
    finally:
        conn.close()
    return {"status": "success"}


@router.get("/profiles")
def list_profiles():
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, ip, port, username, auth_type, key_id, password_enc IS NOT NULL FROM ssh_profiles"
        ).fetchall()
        return [
            {"id": r[0], "ip": r[1], "port": r[2], "username": r[3], "auth_type": r[4],
             "key_id": r[5], "has_password": bool(r[6])}
            for r in rows
        ]
    finally:
        conn.close()


@router.put("/profiles")
def upsert_profile(body: ProfileIn):
    if body.auth_type == "password" and not body.password:
        raise HTTPException(status_code=400, detail="Password required for password auth.")
    conn = get_connection()
    try:
        if body.auth_type == "key":
            if not body.key_id or not conn.execute("SELECT 1 FROM ssh_keys WHERE id = ?", [body.key_id]).fetchone():
                raise HTTPException(status_code=400, detail="Valid key_id required for key auth.")
        existing = conn.execute(
            "SELECT id, password_enc FROM ssh_profiles WHERE ip = ? AND port = ?", [body.ip, body.port]
        ).fetchone()
        pw_enc = encrypt(body.password) if body.auth_type == "password" else None
        if existing:
            conn.execute(
                "UPDATE ssh_profiles SET username = ?, auth_type = ?, password_enc = ?, key_id = ? WHERE id = ?",
                [body.username, body.auth_type, pw_enc, body.key_id if body.auth_type == "key" else None, existing[0]],
            )
            profile_id = existing[0]
        else:
            profile_id = str(uuid.uuid4())
            conn.execute(
                "INSERT INTO ssh_profiles (id, ip, port, username, auth_type, password_enc, key_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                [profile_id, body.ip, body.port, body.username, body.auth_type, pw_enc,
                 body.key_id if body.auth_type == "key" else None],
            )
        commit()
    finally:
        conn.close()
    return {"id": profile_id}


@router.delete("/profiles/{profile_id}")
def delete_profile(profile_id: str):
    conn = get_connection()
    try:
        conn.execute("DELETE FROM ssh_profiles WHERE id = ?", [profile_id])
        commit()
    finally:
        conn.close()
    return {"status": "success"}


@router.get("/snippets")
def list_snippets():
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, name, command, created_at FROM ssh_snippets ORDER BY created_at DESC"
        ).fetchall()
        return [{"id": r[0], "name": r[1], "command": r[2], "created_at": r[3]} for r in rows]
    finally:
        conn.close()


@router.post("/snippets")
def create_snippet(body: SnippetIn):
    sid = str(uuid.uuid4())
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO ssh_snippets (id, name, command) VALUES (?, ?, ?)",
            [sid, body.name.strip(), body.command.strip()],
        )
        commit()
    finally:
        conn.close()
    return {"id": sid, "name": body.name.strip(), "command": body.command.strip()}


@router.delete("/snippets/{snippet_id}")
def delete_snippet(snippet_id: str):
    conn = get_connection()
    try:
        conn.execute("DELETE FROM ssh_snippets WHERE id = ?", [snippet_id])
        commit()
    finally:
        conn.close()
    return {"status": "success"}
