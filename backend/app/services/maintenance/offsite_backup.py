"""Nightly Off-Site Backup service supporting Google Drive (OAuth2), SFTP, and WebDAV."""

import json
import logging
import os
import posixpath
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional

import httpx

from app.core.config import get_settings
from app.core.date_utils import now as utc_now
from app.core.db import get_connection, commit, get_db_lock
from app.core.vault import encrypt, decrypt
from app.services.integrations import validate_integration_url

logger = logging.getLogger(__name__)

_MASK = "******"
_SECRET_FIELDS = ("gdrive_client_secret", "gdrive_refresh_token", "sftp_password", "webdav_password")

_DEFAULT_CFG: Dict[str, Any] = {
    "enabled": False,
    "provider": "gdrive",  # 'gdrive' | 'sftp' | 'webdav'
    "keep_last": 7,
    "gdrive_client_id": "",
    "gdrive_client_secret_enc": "",
    "gdrive_refresh_token_enc": "",
    "gdrive_folder_id": "",
    "sftp_host": "",
    "sftp_port": 22,
    "sftp_username": "",
    "sftp_password_enc": "",
    "sftp_remote_dir": "/backups/iploom",
    "webdav_url": "",
    "webdav_username": "",
    "webdav_password_enc": "",
    "last_backup_at": None,
    "last_status": None,
}


def _load_raw_config() -> Dict[str, Any]:
    conn = get_connection()
    try:
        row = conn.execute("SELECT value FROM config WHERE key = 'offsite_backup_config'").fetchone()
        if row and row[0]:
            return {**_DEFAULT_CFG, **json.loads(row[0])}
    except Exception:
        pass
    finally:
        conn.close()
    return dict(_DEFAULT_CFG)


def get_offsite_backup_config(masked: bool = True) -> Dict[str, Any]:
    raw = _load_raw_config()
    if not masked:
        out = dict(raw)
        for field in _SECRET_FIELDS:
            enc = raw.get(f"{field}_enc") or ""
            out[field] = decrypt(enc) if enc else ""
        return out
    out = {k: v for k, v in raw.items() if not k.endswith("_enc")}
    for field in _SECRET_FIELDS:
        out[field] = _MASK if raw.get(f"{field}_enc") else ""
    return out


def save_offsite_backup_config(payload: Dict[str, Any]) -> Dict[str, Any]:
    existing = _load_raw_config()
    provider = str(payload.get("provider", existing["provider"])).lower()
    if provider not in ("gdrive", "sftp", "webdav"):
        raise ValueError("Provider must be gdrive, sftp, or webdav")

    if provider == "webdav" and payload.get("webdav_url"):
        validate_integration_url(str(payload["webdav_url"]).strip())

    merged = dict(existing)
    for k in (
        "enabled", "keep_last", "gdrive_client_id", "gdrive_folder_id",
        "sftp_host", "sftp_port", "sftp_username", "sftp_remote_dir",
        "webdav_url", "webdav_username",
    ):
        if k in payload and payload[k] is not None:
            merged[k] = payload[k]
    merged["provider"] = provider
    merged["keep_last"] = max(1, min(90, int(merged.get("keep_last", 7))))
    merged["sftp_port"] = max(1, min(65535, int(merged.get("sftp_port", 22))))

    for field in _SECRET_FIELDS:
        val = payload.get(field)
        if val is None or val == _MASK:
            continue
        merged[f"{field}_enc"] = encrypt(str(val)) if str(val).strip() else ""

    conn = get_connection()
    try:
        conn.execute(
            "INSERT OR REPLACE INTO config (key, value, updated_at) VALUES ('offsite_backup_config', ?, CURRENT_TIMESTAMP)",
            [json.dumps(merged)],
        )
        commit(conn)
    finally:
        conn.close()
    return get_offsite_backup_config(masked=True)


def _upload_gdrive(cfg: Dict[str, Any], local_path: str, filename: str) -> str:
    client_id = (cfg.get("gdrive_client_id") or "").strip()
    client_secret = (cfg.get("gdrive_client_secret") or "").strip()
    refresh_token = (cfg.get("gdrive_refresh_token") or "").strip()
    folder_id = (cfg.get("gdrive_folder_id") or "").strip()
    if not (client_id and client_secret and refresh_token):
        raise ValueError("Google Drive OAuth2 client_id, client_secret, and refresh_token are required")

    with httpx.Client(timeout=60.0) as client:
        tok_resp = client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
        tok_resp.raise_for_status()
        access_token = tok_resp.json()["access_token"]
        auth_headers = {"Authorization": f"Bearer {access_token}"}

        meta: Dict[str, Any] = {"name": filename}
        if folder_id:
            meta["parents"] = [folder_id]

        with open(local_path, "rb") as fh:
            files = {
                "metadata": (None, json.dumps(meta), "application/json; charset=UTF-8"),
                "file": (filename, fh, "application/octet-stream"),
            }
            up_resp = client.post(
                "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart",
                headers=auth_headers,
                files=files,
            )
            up_resp.raise_for_status()

        # Rotate old backups beyond keep_last
        keep_last = int(cfg.get("keep_last", 7))
        q_parts = ["name contains 'iploom-'", "trashed = false"]
        if folder_id:
            q_parts.append(f"'{folder_id}' in parents")
        list_resp = client.get(
            "https://www.googleapis.com/drive/v3/files",
            headers=auth_headers,
            params={"q": " and ".join(q_parts), "orderBy": "createdTime desc", "fields": "files(id,name)"},
        )
        if list_resp.status_code == 200:
            for old_f in (list_resp.json().get("files") or [])[keep_last:]:
                try:
                    client.delete(f"https://www.googleapis.com/drive/v3/files/{old_f['id']}", headers=auth_headers)
                except Exception:
                    pass
    return f"gdrive://{folder_id or 'root'}/{filename}"


def _upload_webdav(cfg: Dict[str, Any], local_path: str, filename: str) -> str:
    base_url = (cfg.get("webdav_url") or "").strip().rstrip("/")
    if not base_url:
        raise ValueError("WebDAV URL is required")
    validate_integration_url(base_url)
    target_url = f"{base_url}/{filename}"
    auth = (cfg.get("webdav_username") or "", cfg.get("webdav_password") or "") if cfg.get("webdav_username") else None
    with open(local_path, "rb") as fh:
        with httpx.Client(timeout=60.0) as client:
            resp = client.put(target_url, content=fh.read(), auth=auth)
            resp.raise_for_status()
    return target_url


def _upload_sftp(cfg: Dict[str, Any], local_path: str, filename: str) -> str:
    import paramiko
    host = (cfg.get("sftp_host") or "").strip()
    username = (cfg.get("sftp_username") or "").strip()
    if not host or not username:
        raise ValueError("SFTP host and username are required")
    port = int(cfg.get("sftp_port", 22))
    remote_dir = (cfg.get("sftp_remote_dir") or "/").strip().rstrip("/") or "/"
    remote_path = posixpath.join(remote_dir, filename)

    ssh = paramiko.SSHClient()
    known_hosts = Path(get_settings().db_path).parent / "ssh_known_hosts"
    if known_hosts.exists():
        ssh.load_host_keys(str(known_hosts))
    ssh.set_missing_host_key_policy(paramiko.RejectPolicy())
    try:
        ssh.connect(host, port=port, username=username, password=cfg.get("sftp_password") or None, timeout=10)
        sftp = ssh.open_sftp()
        try:
            sftp.put(local_path, remote_path)
            keep_last = int(cfg.get("keep_last", 7))
            files = sorted(
                [f for f in sftp.listdir(remote_dir) if f.startswith("iploom-") and f.endswith(".duckdb")],
                reverse=True,
            )
            for old_name in files[keep_last:]:
                try:
                    sftp.remove(posixpath.join(remote_dir, old_name))
                except Exception:
                    pass
        finally:
            sftp.close()
    finally:
        ssh.close()
    return f"sftp://{host}:{port}{remote_path}"


def run_offsite_backup(force: bool = False) -> Dict[str, Any]:
    """Checkpoint DuckDB, copy snapshot to temp file, and upload to configured off-site provider."""
    cfg = get_offsite_backup_config(masked=False)
    if not force and not cfg.get("enabled"):
        return {"status": "skipped", "reason": "disabled"}

    settings = get_settings()
    db_path = Path(settings.db_path)
    if not db_path.exists():
        raise FileNotFoundError(f"Database file not found at {db_path}")

    filename = f"iploom-{utc_now().strftime('%Y-%m-%d')}.duckdb"
    tmp_fd, tmp_path = tempfile.mkstemp(suffix=".duckdb")
    os.close(tmp_fd)

    try:
        with get_db_lock():
            conn = get_connection()
            try:
                conn.execute("CHECKPOINT")
            finally:
                conn.close()
            shutil.copy2(db_path, tmp_path)

        provider = cfg.get("provider", "gdrive")
        if provider == "gdrive":
            dest = _upload_gdrive(cfg, tmp_path, filename)
        elif provider == "webdav":
            dest = _upload_webdav(cfg, tmp_path, filename)
        elif provider == "sftp":
            dest = _upload_sftp(cfg, tmp_path, filename)
        else:
            raise ValueError(f"Unsupported backup provider: {provider}")

        raw = _load_raw_config()
        raw["last_backup_at"] = utc_now().isoformat()
        raw["last_status"] = f"ok:{dest}"
        conn = get_connection()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO config (key, value, updated_at) VALUES ('offsite_backup_config', ?, CURRENT_TIMESTAMP)",
                [json.dumps(raw)],
            )
            commit(conn)
        finally:
            conn.close()
        return {"status": "success", "provider": provider, "destination": dest, "filename": filename}
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
