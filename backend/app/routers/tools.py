import asyncio
import ipaddress
import platform
import re
import socket
import subprocess
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter()

MAC_RE = re.compile(r"^[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5}$")


class WolRequest(BaseModel):
    mac: str = Field(min_length=11, max_length=20)
    broadcast: str = Field(default="255.255.255.255", max_length=45)
    port: int = Field(default=9, ge=1, le=65535)


class PingRequest(BaseModel):
    ip: str = Field(min_length=3, max_length=64)
    count: int = Field(default=3, ge=1, le=5)


def build_magic_packet(mac: str) -> bytes:
    clean = mac.replace(":", "").replace("-", "")
    if len(clean) != 12:
        raise ValueError("Invalid MAC address")
    return b"\xff" * 6 + bytes.fromhex(clean) * 16


def parse_ping_output(output: str) -> dict:
    """Parse Linux/macOS and Windows ping output into structured latency & loss stats."""
    loss_pct: Optional[float] = None
    min_ms: Optional[float] = None
    avg_ms: Optional[float] = None
    max_ms: Optional[float] = None

    # Loss: Linux "0% packet loss" / Windows "(0% loss)"
    m_loss = re.search(r"(\d+(?:\.\d+)?)%\s*(?:packet\s+)?loss", output, re.I)
    if m_loss:
        loss_pct = float(m_loss.group(1))

    # Linux/macOS: rtt min/avg/max/mdev = 0.412/0.523/0.634/0.091 ms
    m_unix = re.search(r"(?:min/avg/max(?:/[a-z]+)?)\s*=\s*([\d.]+)/([\d.]+)/([\d.]+)", output, re.I)
    if m_unix:
        min_ms, avg_ms, max_ms = float(m_unix.group(1)), float(m_unix.group(2)), float(m_unix.group(3))
    else:
        # Windows: Minimum = 1ms, Maximum = 3ms, Average = 2ms
        m_win = re.search(r"Minimum\s*=\s*(\d+)ms,\s*Maximum\s*=\s*(\d+)ms,\s*Average\s*=\s*(\d+)ms", output, re.I)
        if m_win:
            min_ms, max_ms, avg_ms = float(m_win.group(1)), float(m_win.group(2)), float(m_win.group(3))

    reachable = (loss_pct is not None and loss_pct < 100.0) or (avg_ms is not None)
    return {
        "reachable": reachable,
        "packet_loss_pct": loss_pct if loss_pct is not None else (0.0 if reachable else 100.0),
        "min_ms": min_ms,
        "avg_ms": avg_ms,
        "max_ms": max_ms,
    }


def _send_udp_broadcast(packet: bytes, broadcast: str, port: int) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.sendto(packet, (broadcast, port))


@router.post("/wol")
async def send_wol(body: WolRequest):
    if not MAC_RE.match(body.mac.strip()):
        raise HTTPException(status_code=400, detail="Invalid MAC address format.")
    try:
        ipaddress.ip_address(body.broadcast)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid broadcast IP address.")

    packet = build_magic_packet(body.mac.strip())

    try:
        await asyncio.to_thread(_send_udp_broadcast, packet, body.broadcast, body.port)
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"Failed to send WoL packet: {e}")

    return {"status": "sent", "mac": body.mac.strip().lower(), "broadcast": body.broadcast, "port": body.port}


@router.post("/ping")
async def ping_host(body: PingRequest):
    try:
        addr = ipaddress.ip_address(body.ip.strip())
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid IP address.")

    is_windows = platform.system().lower() == "windows"
    cmd = (
        ["ping", "-n", str(body.count), "-w", "2000", str(addr)]
        if is_windows
        else ["ping", "-c", str(body.count), "-W", "2", str(addr)]
    )

    def _run():
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15, check=False)
        return (proc.stdout or "") + "\n" + (proc.stderr or "")

    try:
        output = await asyncio.to_thread(_run)
    except subprocess.TimeoutExpired:
        return {"ip": str(addr), "reachable": False, "packet_loss_pct": 100.0, "min_ms": None, "avg_ms": None, "max_ms": None}
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail="ping utility is not available on this host.")

    parsed = parse_ping_output(output)
    return {"ip": str(addr), **parsed}


class SnmpProbeRequest(BaseModel):
    ip: str = Field(min_length=3, max_length=64)
    community: str = Field(default="public", min_length=1, max_length=64)
    port: int = Field(default=161, ge=1, le=65535)


@router.post("/snmp-probe")
async def snmp_probe(body: SnmpProbeRequest):
    try:
        addr = ipaddress.ip_address(body.ip.strip())
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid IP address.")

    from app.services.scanners.snmp_scanner import probe_snmp_host
    try:
        return await asyncio.to_thread(probe_snmp_host, str(addr), body.community, body.port, 2.0)
    except socket.timeout:
        raise HTTPException(status_code=504, detail=f"SNMP request to {addr} timed out.")
    except OSError as e:
        raise HTTPException(status_code=502, detail=f"SNMP probe failed: {e}")
