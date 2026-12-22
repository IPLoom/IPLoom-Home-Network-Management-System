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
    conn = get_connection()
    try:
        if body.auth_type == "key":
            if not body.key_id or not conn.execute("SELECT 1 FROM ssh_keys WHERE id = ?", [body.key_id]).fetchone():
                raise HTTPException(status_code=400, detail="Valid key_id required for key auth.")
        existing = conn.execute(
            "SELECT id, password_enc FROM ssh_profiles WHERE ip = ? AND port = ?", [body.ip, body.port]
        ).fetchone()
        if body.auth_type == "password":
            if body.password:
                pw_enc = encrypt(body.password)
            elif existing and existing[1]:
                pw_enc = existing[1]
            else:
                raise HTTPException(status_code=400, detail="Password required for password auth.")
        else:
            pw_enc = None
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
        commit(conn)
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


# --- Agentless Linux / RPi / NAS Host Telemetry via Saved SSH Profile (#13) ---

_TELEMETRY_CMD = (
    "echo '===LOAD==='; cat /proc/loadavg 2>/dev/null || uptime; "
    "echo '===UPTIME==='; cat /proc/uptime 2>/dev/null; "
    "echo '===MEM==='; grep -E '^(MemTotal|MemAvailable|MemFree):' /proc/meminfo 2>/dev/null; "
    "echo '===DISK==='; df -P / 2>/dev/null | tail -n 1; "
    "echo '===DOCKER==='; docker ps --format '{{.Names}}|{{.Status}}' 2>/dev/null || true"
)


def parse_host_telemetry(stdout: str) -> dict:
    """Parse structured read-only Linux/BusyBox host telemetry output."""
    sections = {}
    cur = None
    for line in (stdout or "").splitlines():
        s = line.strip()
        if s.startswith("===") and s.endswith("==="):
            cur = s.strip("=")
            sections[cur] = []
        elif cur is not None and s:
            sections[cur].append(s)

    load_1m = None
    if sections.get("LOAD"):
        parts = sections["LOAD"][0].split()
        try:
            load_1m = float(parts[0])
        except Exception:
            pass

    uptime_seconds = None
    if sections.get("UPTIME"):
        try:
            uptime_seconds = int(float(sections["UPTIME"][0].split()[0]))
        except Exception:
            pass

    mem_total_kb = None
    mem_avail_kb = None
    for line in sections.get("MEM", []):
        parts = line.split()
        if len(parts) >= 2:
            if parts[0] == "MemTotal:":
                mem_total_kb = int(parts[1])
            elif parts[0] == "MemAvailable:":
                mem_avail_kb = int(parts[1])
            elif parts[0] == "MemFree:" and mem_avail_kb is None:
                mem_avail_kb = int(parts[1])
    mem_used_pct = None
    if mem_total_kb and mem_avail_kb is not None and mem_total_kb > 0:
        mem_used_pct = round(((mem_total_kb - mem_avail_kb) / mem_total_kb) * 100.0, 1)

    disk_used_pct = None
    disk_size = None
    if sections.get("DISK"):
        dparts = sections["DISK"][0].split()
        if len(dparts) >= 5:
            disk_size = dparts[1]
            try:
                disk_used_pct = float(dparts[4].rstrip("%"))
            except Exception:
                pass

    containers = []
    for line in sections.get("DOCKER", []):
        if "|" in line:
            cname, cstatus = line.split("|", 1)
            containers.append({"name": cname.strip(), "status": cstatus.strip()})

    return {
        "load_1m": load_1m,
        "uptime_seconds": uptime_seconds,
        "mem_total_mb": round(mem_total_kb / 1024.0, 1) if mem_total_kb else None,
        "mem_used_pct": mem_used_pct,
        "disk_used_pct": disk_used_pct,
        "disk_blocks_1k": disk_size,
        "containers": containers,
    }


@router.post("/telemetry/{device_id}")
def collect_host_telemetry(device_id: str):
    """Run read-only SSH telemetry poll on a device using its saved ssh_profiles credentials."""
    import asyncio
    import json
    from app.core.date_utils import now as utc_now
    from app.routers.ssh import _resolve_credentials

    conn = get_connection()
    try:
        dev_row = conn.execute(
            "SELECT ip, attributes FROM devices WHERE id = ?", [device_id]
        ).fetchone()
        if not dev_row:
            raise HTTPException(status_code=404, detail="Device not found")
        ip, attrs_raw = dev_row
        prof = conn.execute(
            "SELECT id, port, username, auth_type, key_id FROM ssh_profiles WHERE ip = ? ORDER BY port ASC LIMIT 1",
            [ip],
        ).fetchone()
        if not prof:
            raise HTTPException(status_code=404, detail="No saved SSH profile found for this device.")
        profile_id, port, username, auth_type, key_id = prof
    finally:
        conn.close()

    creds_payload = {"username": username, "port": port}
    if auth_type == "password":
        creds_payload["profile_id"] = profile_id
    else:
        creds_payload["key_id"] = key_id

    import paramiko
    from pathlib import Path
    from app.core.config import get_settings
    try:
        resolved = _resolve_credentials(ip, int(port or 22), creds_payload)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    username_r = resolved["username"]
    password_r = resolved["password"]
    pkey_r = resolved["pkey"]
    ssh = paramiko.SSHClient()
    known_hosts = Path(get_settings().db_path).parent / "ssh_known_hosts"
    if known_hosts.exists():
        ssh.load_host_keys(str(known_hosts))
    ssh.set_missing_host_key_policy(paramiko.RejectPolicy())
    try:
        ssh.connect(
            hostname=ip,
            port=int(port or 22),
            username=username_r,
            password=password_r,
            pkey=pkey_r,
            timeout=8,
            banner_timeout=8,
            look_for_keys=False,
            allow_agent=False,
        )
        _, stdout, _ = ssh.exec_command(_TELEMETRY_CMD, timeout=8)
        raw_out = stdout.read().decode("utf-8", errors="replace")
    except paramiko.SSHException as e:
        if "not found in known_hosts" in str(e).lower():
            raise HTTPException(
                status_code=400,
                detail="Host key not yet trusted. Open this host once in the SSH Workspace (/ssh) to verify its fingerprint.",
            )
        raise HTTPException(status_code=502, detail=f"SSH telemetry failed: {e}")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"SSH telemetry failed: {e}")
    finally:
        ssh.close()

    parsed = parse_host_telemetry(raw_out)
    parsed["collected_at"] = utc_now().isoformat()

    conn = get_connection()
    try:
        attrs = json.loads(attrs_raw) if attrs_raw and isinstance(attrs_raw, str) else {}
        attrs["host_telemetry"] = parsed
        conn.execute("UPDATE devices SET attributes = ? WHERE id = ?", [json.dumps(attrs), device_id])
        commit(conn)
    finally:
        conn.close()

    return parsed
