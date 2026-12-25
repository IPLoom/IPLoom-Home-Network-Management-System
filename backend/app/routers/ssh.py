from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException, Query, status
import asyncio
import base64
import hashlib
import ipaddress
import paramiko
import logging
import json
import threading
import uuid
from pathlib import Path
from typing import Dict, Optional, Tuple
from app.core.auth import verify_ws_token
from app.core.config import get_settings
from app.core.db import get_connection
from app.core.vault import decrypt
import io

router = APIRouter()
logger = logging.getLogger(__name__)
_known_hosts_lock = threading.Lock()
_sessions_lock = threading.Lock()
_ACTIVE_SESSIONS: Dict[str, Tuple[str, "SSHSession"]] = {}


def get_active_session(session_id: str, username: str) -> Optional["SSHSession"]:
    with _sessions_lock:
        entry = _ACTIVE_SESSIONS.get(session_id)
        if not entry or entry[0] != username:
            return None
        return entry[1]


def _is_valid_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def _known_hosts_path() -> Path:
    path = Path(get_settings().db_path).parent / "ssh_known_hosts"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _host_key_entry(ip: str, port: int) -> str:
    return ip if port == 22 else f"[{ip}]:{port}"


def _key_fingerprint(key: paramiko.PKey) -> str:
    digest = hashlib.sha256(key.asbytes()).digest()
    return "SHA256:" + base64.b64encode(digest).decode("ascii").rstrip("=")


def load_pkey(private_key: str, passphrase: Optional[str] = None, certificate: Optional[str] = None) -> paramiko.PKey:
    """Parse a PEM/OpenSSH private key (+ optional OpenSSH certificate). Raises ValueError on failure."""
    pkey = None
    last_err: Exception = ValueError("unsupported key format")
    for cls in (paramiko.Ed25519Key, paramiko.RSAKey, paramiko.ECDSAKey):
        try:
            pkey = cls.from_private_key(io.StringIO(private_key), password=passphrase or None)
            break
        except (paramiko.SSHException, ValueError) as e:
            last_err = e
    if pkey is None:
        raise ValueError(f"Invalid private key or passphrase: {last_err}")
    if certificate:
        try:
            pkey.load_certificate(certificate.strip())
        except Exception as e:
            raise ValueError(f"Invalid certificate: {e}")
    return pkey


def _resolve_credentials(ip: str, port: int, auth_data: dict) -> dict:
    """Resolve ad-hoc or saved (profile_id / key_id) credentials into username/password/pkey.
    Saved secrets are decrypted server-side only. Raises ValueError with a user-safe message."""
    username = auth_data.get("username")
    password = auth_data.get("password")
    private_key = auth_data.get("private_key")
    passphrase = auth_data.get("passphrase")
    certificate = auth_data.get("certificate")
    key_id = auth_data.get("key_id")

    profile_id = auth_data.get("profile_id")
    if profile_id or key_id:
        conn = get_connection()
        try:
            if profile_id:
                row = conn.execute(
                    "SELECT ip, port, username, auth_type, password_enc, key_id FROM ssh_profiles WHERE id = ?",
                    [profile_id],
                ).fetchone()
                if not row or row[0] != ip:
                    raise ValueError("Saved profile not found for this host.")
                username = username or row[2]
                if row[3] == "password":
                    password = decrypt(row[4])
                else:
                    key_id = row[5]
            if key_id:
                krow = conn.execute(
                    "SELECT private_key_enc, passphrase_enc, certificate FROM ssh_keys WHERE id = ?", [key_id]
                ).fetchone()
                if not krow:
                    raise ValueError("Saved SSH key not found.")
                private_key = decrypt(krow[0])
                passphrase = decrypt(krow[1])
                certificate = krow[2]
        finally:
            conn.close()

    pkey = load_pkey(private_key, passphrase, certificate) if private_key else None
    return {"username": username, "password": password, "pkey": pkey}


class _HostKeyVerificationRequired(Exception):
    def __init__(
        self,
        status_kind: str,
        host: str,
        key_type: str,
        fingerprint: str,
        expected_fingerprint: Optional[str] = None,
    ):
        super().__init__(f"Host key verification required ({status_kind}) for {host}")
        self.status_kind = status_kind
        self.host = host
        self.key_type = key_type
        self.fingerprint = fingerprint
        self.expected_fingerprint = expected_fingerprint


class _TOFUHostKeyPolicy(paramiko.MissingHostKeyPolicy):
    """Trust-On-First-Use policy: requires explicit fingerprint approval before saving a new host key."""

    def __init__(self, expected_fingerprint: Optional[str], known_hosts_file: Path):
        self.expected_fingerprint = expected_fingerprint
        self.known_hosts_file = known_hosts_file

    def missing_host_key(self, client, hostname, key):
        fp = _key_fingerprint(key)
        if self.expected_fingerprint and fp == self.expected_fingerprint:
            with _known_hosts_lock:
                host_keys = paramiko.HostKeys()
                if self.known_hosts_file.exists():
                    host_keys.load(str(self.known_hosts_file))
                host_keys.add(hostname, key.get_name(), key)
                host_keys.save(str(self.known_hosts_file))
            client.get_host_keys().add(hostname, key.get_name(), key)
            logger.info(f"Trusted and saved SSH host key for {hostname} ({key.get_name()} {fp})")
            return
        raise _HostKeyVerificationRequired(
            status_kind="unknown",
            host=hostname,
            key_type=key.get_name(),
            fingerprint=fp,
        )


class SSHSession:
    def __init__(self, host: str, port: int = 22, username: str = None, password: str = None, pkey: Optional[paramiko.PKey] = None):
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.pkey = pkey
        self.client = paramiko.SSHClient()
        self.shell = None
        self._sftp = None
        self.sftp_lock = threading.Lock()

    def get_sftp(self):
        """Lazily open SFTP on the active transport. Caller must hold self.sftp_lock."""
        if self._sftp is None:
            self._sftp = self.client.open_sftp()
        return self._sftp

    async def connect(self, trust_fingerprint: Optional[str] = None):
        def _connect_and_open():
            kh_path = _known_hosts_path()
            host_entry = _host_key_entry(self.host, self.port)

            with _known_hosts_lock:
                self.client.get_host_keys().clear()
                if kh_path.exists():
                    self.client.load_host_keys(str(kh_path))
                # If user explicitly approved a changed fingerprint, drop old entry for this host
                # so _TOFUHostKeyPolicy validates the exact approved fingerprint before saving.
                if trust_fingerprint and host_entry in self.client.get_host_keys():
                    del self.client.get_host_keys()[host_entry]

            self.client.set_missing_host_key_policy(_TOFUHostKeyPolicy(trust_fingerprint, kh_path))
            try:
                self.client.connect(
                    hostname=self.host,
                    port=self.port,
                    username=self.username,
                    password=self.password,
                    pkey=self.pkey,
                    timeout=10,
                    allow_agent=False,
                    look_for_keys=False,
                )
            except paramiko.BadHostKeyException as e:
                raise _HostKeyVerificationRequired(
                    status_kind="mismatch",
                    host=host_entry,
                    key_type=e.key.get_name(),
                    fingerprint=_key_fingerprint(e.key),
                    expected_fingerprint=_key_fingerprint(e.expected_key),
                ) from e

            transport = self.client.get_transport()
            if transport:
                transport.set_keepalive(30)
            shell = self.client.invoke_shell(term="xterm")
            shell.setblocking(0)
            return shell

        try:
            self.shell = await asyncio.to_thread(_connect_and_open)
            return True
        except _HostKeyVerificationRequired:
            raise
        except Exception as e:
            logger.error(f"SSH Connection failed: {e}")
            return False

    async def read(self):
        if self.shell and self.shell.recv_ready():
            try:
                # Shell is non-blocking (setblocking(0)) and recv_ready() is True,
                # so read directly from Paramiko's buffer to avoid RPi threadpool stalls.
                return self.shell.recv(16384)
            except Exception as e:
                logger.error(f"SSH Read Error: {e}")
                raise e
        return None

    def is_closed(self) -> bool:
        if not self.shell:
            return True
        return bool(self.shell.closed or self.shell.exit_status_ready())

    async def write(self, data: str):
        if not self.shell:
            return
        if self.shell.send_ready():
            try:
                encoded = data.encode("utf-8") if isinstance(data, str) else data
                sent = self.shell.send(encoded)
                if sent >= len(encoded):
                    return
                data = encoded[sent:]
            except Exception:
                pass
        await asyncio.to_thread(self.shell.sendall, data)

    async def resize(self, cols: int, rows: int):
        if self.shell and not self.shell.closed:
            w = max(1, min(int(cols), 500))
            h = max(1, min(int(rows), 200))
            try:
                await asyncio.to_thread(self.shell.resize_pty, width=w, height=h)
            except Exception:
                pass

    def close(self):
        with self.sftp_lock:
            if self._sftp is not None:
                try:
                    self._sftp.close()
                except Exception:
                    pass
                self._sftp = None
        self.client.close()


@router.websocket("/ws/{ip}")
async def ssh_websocket_endpoint(websocket: WebSocket, ip: str, token: str = Query(None)):
    logger.info(f"SSH WebSocket connection attempt for {ip}")

    # Verify token and active user
    user = await verify_ws_token(token)
    if not user:
        logger.warning("SSH WebSocket connection rejected: Invalid, missing, or inactive user token")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    if not _is_valid_ip(ip):
        logger.warning(f"SSH WebSocket connection rejected: invalid target IP '{ip}'")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept()
    session: Optional[SSHSession] = None
    session_id: Optional[str] = None

    try:
        # 1. Wait for credentials (bounded timeout)
        try:
            auth_data = await asyncio.wait_for(websocket.receive_json(), timeout=30.0)
        except asyncio.TimeoutError:
            await websocket.send_text("\r\n*** Authentication timed out ***\r\n")
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return

        if not isinstance(auth_data, dict):
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return

        username = auth_data.get("username")
        raw_port = auth_data.get("port", 22)
        try:
            port = int(raw_port)
            if not (1 <= port <= 65535):
                raise ValueError("port out of range")
        except (TypeError, ValueError):
            await websocket.send_text("\r\n*** Invalid SSH port ***\r\n")
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return

        try:
            creds = await asyncio.to_thread(_resolve_credentials, ip, port, auth_data)
        except ValueError as e:
            await websocket.send_text(f"\r\n*** {e} ***\r\n")
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return

        session = SSHSession(ip, port, creds["username"], creds["password"], creds["pkey"])
        logger.info(f"Connecting to SSH {ip}:{port}...")
        connected = False
        try:
            connected = await session.connect()
        except _HostKeyVerificationRequired as hk:
            await websocket.send_text(
                json.dumps(
                    {
                        "type": "host_key_verify",
                        "status": hk.status_kind,
                        "host": hk.host,
                        "key_type": hk.key_type,
                        "fingerprint": hk.fingerprint,
                        "expected_fingerprint": hk.expected_fingerprint,
                    }
                )
            )
            try:
                reply = await asyncio.wait_for(websocket.receive_json(), timeout=60.0)
            except asyncio.TimeoutError:
                await websocket.send_text("\r\n*** Host key confirmation timed out ***\r\n")
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                return
            except (ValueError, json.JSONDecodeError):
                await websocket.send_text("\r\n*** Invalid host key response. Connection aborted. ***\r\n")
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                return

            if not (isinstance(reply, dict) and reply.get("type") == "host_key_response" and reply.get("accept") is True):
                await websocket.send_text("\r\n*** Host key rejected. Connection aborted. ***\r\n")
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                return

            try:
                connected = await session.connect(trust_fingerprint=hk.fingerprint)
            except _HostKeyVerificationRequired:
                await websocket.send_text("\r\n*** Host key changed during verification. Connection aborted. ***\r\n")
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                return

        if connected:
            logger.info("SSH Connected Successfully")
            session_id = str(uuid.uuid4())
            with _sessions_lock:
                _ACTIVE_SESSIONS[session_id] = (user["username"], session)
            await websocket.send_text(json.dumps({"type": "session_ready", "session_id": session_id}))
            await websocket.send_text("\r\n*** Connected to " + ip + " ***\r\n")
        else:
            logger.warning("SSH Connection Failed")
            await websocket.send_text("\r\n*** Connection Failed ***\r\n")
            await websocket.close()
            return

        # 2. Loop for bi-directional communication
        async def read_from_ssh():
            while True:
                try:
                    data = await session.read()
                    if data:
                        await websocket.send_bytes(data)
                    elif session.is_closed():
                        await websocket.close()
                        break
                    else:
                        # 0.01s = 100Hz idle poll for responsive typing without busy-spinning.
                        await asyncio.sleep(0.01)
                except Exception as e:
                    logger.debug(f"SSH Read loop ended: {e}")
                    break

        reader_task = asyncio.create_task(read_from_ssh())

        while True:
            data = await websocket.receive_text()
            if data.startswith('{"type":"resize",'):
                try:
                    msg = json.loads(data)
                    if isinstance(msg, dict) and msg.get("type") == "resize":
                        await session.resize(msg.get("cols", 80), msg.get("rows", 24))
                        continue
                except (ValueError, TypeError):
                    pass
            await session.write(data)

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected")
    except Exception as e:
        logger.error(f"SSH WebSocket Error: {e}")
    finally:
        if "reader_task" in locals() and not reader_task.done():
            reader_task.cancel()
            try:
                await reader_task
            except asyncio.CancelledError:
                pass
        if session_id:
            with _sessions_lock:
                _ACTIVE_SESSIONS.pop(session_id, None)
        if session:
            await asyncio.to_thread(session.close)
