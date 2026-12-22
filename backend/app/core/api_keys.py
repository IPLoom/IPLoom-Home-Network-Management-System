"""Scoped API key management (SHA-256 hashed at rest) for MCP clients."""

import hashlib
import json
import secrets
import time
from datetime import timedelta
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.core.date_utils import now as utc_now
from app.core.db import commit, get_connection, get_db_lock

_KEY_PREFIX = "iplm_"
_last_used_cache: Dict[str, float] = {}


def _hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def is_mcp_enabled() -> bool:
    conn = get_connection()
    try:
        row = conn.execute("SELECT value FROM config WHERE key = 'mcp_enabled'").fetchone()
        if row and row[0] is not None:
            return str(row[0]).strip().lower() not in ("false", "0", "no", "off")
    except Exception:
        pass
    finally:
        conn.close()
    return True


def set_mcp_enabled(enabled: bool) -> bool:
    with get_db_lock():
        conn = get_connection()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO config (key, value, updated_at) VALUES ('mcp_enabled', ?, CURRENT_TIMESTAMP)",
                ["true" if enabled else "false"],
            )
            commit(conn)
        finally:
            conn.close()
    return enabled


def create_api_key(
    name: str,
    created_by: Optional[str] = None,
    expires_days: Optional[int] = None,
    scopes: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Create a new scoped API key. Returns plaintext `key` ONCE."""
    clean_name = (name or "").strip()
    if not clean_name:
        raise ValueError("Key name is required")

    allowed_scopes = {"read"}
    clean_scopes = sorted({s for s in (scopes or ["read"]) if s in allowed_scopes}) or ["read"]

    raw_key = _KEY_PREFIX + secrets.token_urlsafe(32)
    key_id = str(uuid4())
    prefix = raw_key[:10]
    key_hash = _hash_key(raw_key)
    now_ts = utc_now().replace(tzinfo=None)
    expires_at = (now_ts + timedelta(days=int(expires_days))) if expires_days else None

    with get_db_lock():
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO api_keys (id, name, prefix, key_hash, scopes, created_by, created_at, expires_at, is_active)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, TRUE)
                """,
                [key_id, clean_name, prefix, key_hash, json.dumps(clean_scopes), created_by, now_ts, expires_at],
            )
            commit(conn)
        finally:
            conn.close()

    return {
        "id": key_id,
        "name": clean_name,
        "prefix": prefix,
        "scopes": clean_scopes,
        "created_at": now_ts.isoformat(),
        "expires_at": expires_at.isoformat() if expires_at else None,
        "last_used_at": None,
        "is_active": True,
        "key": raw_key,
    }


def list_api_keys() -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT id, name, prefix, scopes, created_at, expires_at, last_used_at, is_active
            FROM api_keys
            ORDER BY created_at DESC
            """
        ).fetchall()
        out = []
        for r in rows:
            try:
                scopes = json.loads(r[3]) if r[3] else ["read"]
            except Exception:
                scopes = ["read"]
            out.append({
                "id": r[0],
                "name": r[1],
                "prefix": r[2],
                "scopes": scopes,
                "created_at": r[4].isoformat() if r[4] else None,
                "expires_at": r[5].isoformat() if r[5] else None,
                "last_used_at": r[6].isoformat() if r[6] else None,
                "is_active": bool(r[7]),
            })
        return out
    finally:
        conn.close()


def revoke_api_key(key_id: str) -> bool:
    with get_db_lock():
        conn = get_connection()
        try:
            row = conn.execute("SELECT id FROM api_keys WHERE id = ?", [key_id]).fetchone()
            if not row:
                return False
            conn.execute("UPDATE api_keys SET is_active = FALSE WHERE id = ?", [key_id])
            commit(conn)
            return True
        finally:
            conn.close()


def delete_api_key(key_id: str) -> bool:
    with get_db_lock():
        conn = get_connection()
        try:
            row = conn.execute("SELECT id FROM api_keys WHERE id = ?", [key_id]).fetchone()
            if not row:
                return False
            conn.execute("DELETE FROM api_keys WHERE id = ?", [key_id])
            commit(conn)
            return True
        finally:
            conn.close()


def verify_api_key(raw_key: Optional[str]) -> Optional[Dict[str, Any]]:
    """Validate plaintext API key against DB SHA-256 hash. Updates last_used_at throttled (60s)."""
    if not raw_key or not raw_key.startswith(_KEY_PREFIX):
        return None
    key_hash = _hash_key(raw_key)
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT id, name, prefix, scopes, expires_at, is_active
            FROM api_keys
            WHERE key_hash = ?
            LIMIT 1
            """,
            [key_hash],
        ).fetchone()
        if not row:
            return None
        key_id, name, prefix, scopes_raw, expires_at, is_active = row
        if not is_active:
            return None
        now_ts = utc_now().replace(tzinfo=None)
        if expires_at is not None:
            exp = expires_at.replace(tzinfo=None) if getattr(expires_at, "tzinfo", None) else expires_at
            if exp <= now_ts:
                return None
        try:
            scopes = json.loads(scopes_raw) if scopes_raw else ["read"]
        except Exception:
            scopes = ["read"]
    finally:
        conn.close()

    # Throttle last_used_at writes to max 1/min per key (RPi/DuckDB friendly)
    mono = time.monotonic()
    if mono - _last_used_cache.get(key_id, 0.0) >= 60.0:
        _last_used_cache[key_id] = mono
        try:
            with get_db_lock():
                conn = get_connection()
                try:
                    conn.execute("UPDATE api_keys SET last_used_at = ? WHERE id = ?", [now_ts, key_id])
                    commit(conn)
                finally:
                    conn.close()
        except Exception:
            pass

    return {"id": key_id, "name": name, "prefix": prefix, "scopes": scopes}
