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


# --- Expanded Diagnostics Suite (#9): DNS Lookup/Diff, TCP Port Check, Scheduled WoL ---

import struct
import time
import uuid
from typing import List


class PortCheckRequest(BaseModel):
    ip: str = Field(min_length=3, max_length=64)
    ports: List[int] = Field(min_length=1, max_length=10)


@router.post("/port-check")
async def tcp_port_check(body: PortCheckRequest):
    try:
        addr = str(ipaddress.ip_address(body.ip.strip()))
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid IP address.")

    valid_ports = [p for p in body.ports if 1 <= p <= 65535][:10]
    if not valid_ports:
        raise HTTPException(status_code=400, detail="Provide valid port numbers (1-65535).")

    async def _probe(port: int):
        t0 = time.monotonic()
        try:
            _, writer = await asyncio.wait_for(asyncio.open_connection(addr, port), timeout=2.0)
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
            return {"port": port, "open": True, "latency_ms": round((time.monotonic() - t0) * 1000.0, 1)}
        except Exception:
            return {"port": port, "open": False, "latency_ms": None}

    results = await asyncio.gather(*[_probe(p) for p in valid_ports])
    return {"ip": addr, "results": list(results)}


def _build_dns_a_query(domain: str) -> bytes:
    txid = 0x4242
    header = struct.pack("!HHHHHH", txid, 0x0100, 1, 0, 0, 0)
    labels = b"".join(bytes([len(p)]) + p.encode("ascii") for p in domain.strip(".").split(".") if p) + b"\x00"
    question = labels + struct.pack("!HH", 1, 1)  # QTYPE=A, QCLASS=IN
    return header + question


def _parse_dns_a_records(packet: bytes) -> List[str]:
    if len(packet) < 12:
        return []
    _, flags, qdcount, ancount, _, _ = struct.unpack("!HHHHHH", packet[:12])
    rcode = flags & 0x000F
    if rcode != 0 or ancount == 0:
        return []
    offset = 12
    for _ in range(qdcount):
        while offset < len(packet):
            ln = packet[offset]
            if ln == 0:
                offset += 1
                break
            if (ln & 0xC0) == 0xC0:
                offset += 2
                break
            offset += 1 + ln
        offset += 4  # QTYPE + QCLASS

    ips = []
    for _ in range(ancount):
        if offset >= len(packet):
            break
        if (packet[offset] & 0xC0) == 0xC0:
            offset += 2
        else:
            while offset < len(packet) and packet[offset] != 0:
                offset += 1 + packet[offset]
            offset += 1
        if offset + 10 > len(packet):
            break
        rtype, rclass, _ttl, rdlen = struct.unpack("!HHIH", packet[offset:offset + 10])
        offset += 10
        if rtype == 1 and rclass == 1 and rdlen == 4 and offset + 4 <= len(packet):
            ips.append(".".join(str(b) for b in packet[offset:offset + 4]))
        offset += rdlen
    return ips


def _udp_dns_lookup(domain: str, server: str, timeout: float = 2.5) -> dict:
    t0 = time.monotonic()
    try:
        query = _build_dns_a_query(domain)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(timeout)
            s.sendto(query, (server, 53))
            resp, _ = s.recvfrom(1024)
        ips = _parse_dns_a_records(resp)
        return {"server": server, "answers": ips, "latency_ms": round((time.monotonic() - t0) * 1000.0, 1), "error": None}
    except Exception as e:
        return {"server": server, "answers": [], "latency_ms": None, "error": str(e)}


class DnsLookupRequest(BaseModel):
    domain: str = Field(min_length=1, max_length=253)
    local_server: Optional[str] = Field(default=None, max_length=64)
    upstream_server: str = Field(default="1.1.1.1", max_length=64)


@router.post("/dns-lookup")
async def dns_lookup_diff(body: DnsLookupRequest):
    domain = body.domain.strip().lower().rstrip(".")
    if not re.match(r"^[a-z0-9.-]+$", domain):
        raise HTTPException(status_code=400, detail="Invalid domain name.")
    try:
        upstream = str(ipaddress.ip_address(body.upstream_server.strip()))
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid upstream DNS IP.")

    # System/local resolution vs upstream UDP query
    def _local_resolve():
        if body.local_server:
            ipaddress.ip_address(body.local_server.strip())
            return _udp_dns_lookup(domain, body.local_server.strip())
        t0 = time.monotonic()
        try:
            _, _, addrs = socket.gethostbyname_ex(domain)
            return {"server": "system", "answers": addrs, "latency_ms": round((time.monotonic() - t0) * 1000.0, 1), "error": None}
        except Exception as e:
            return {"server": "system", "answers": [], "latency_ms": None, "error": str(e)}

    local_res, upstream_res = await asyncio.gather(
        asyncio.to_thread(_local_resolve),
        asyncio.to_thread(_udp_dns_lookup, domain, upstream),
    )
    local_set = set(local_res["answers"])
    upstream_set = set(upstream_res["answers"])
    blocked_locally = (not local_set or local_set <= {"0.0.0.0", "127.0.0.1"}) and bool(upstream_set)
    return {
        "domain": domain,
        "local": local_res,
        "upstream": upstream_res,
        "differs": local_set != upstream_set,
        "blocked_locally": blocked_locally,
    }


class WolScheduleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    mac: str = Field(min_length=11, max_length=20)
    device_id: Optional[str] = None
    broadcast: str = Field(default="255.255.255.255", max_length=45)
    port: int = Field(default=9, ge=1, le=65535)
    time_hhmm: str = Field(pattern=r"^\d{2}:\d{2}$")
    days: str = Field(min_length=1, max_length=32)  # "0,1,2,3,4,5,6"
    enabled: bool = True


@router.get("/wol-schedules")
def list_wol_schedules():
    from app.core.db import get_connection
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, device_id, name, mac, broadcast, port, time_hhmm, days, enabled, last_run_at FROM wol_schedules ORDER BY created_at DESC"
        ).fetchall()
        return [
            {
                "id": r[0], "device_id": r[1], "name": r[2], "mac": r[3], "broadcast": r[4],
                "port": r[5], "time_hhmm": r[6], "days": r[7], "enabled": bool(r[8]),
                "last_run_at": r[9].isoformat() if r[9] else None,
            }
            for r in rows
        ]
    finally:
        conn.close()


@router.post("/wol-schedules")
def create_wol_schedule(body: WolScheduleCreate):
    if not MAC_RE.match(body.mac.strip()):
        raise HTTPException(status_code=400, detail="Invalid MAC address format.")
    try:
        ipaddress.ip_address(body.broadcast)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid broadcast IP address.")
    from app.core.db import get_connection, commit
    wid = str(uuid.uuid4())
    conn = get_connection()
    try:
        conn.execute(
            """INSERT INTO wol_schedules (id, device_id, name, mac, broadcast, port, time_hhmm, days, enabled)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [wid, body.device_id, body.name.strip(), body.mac.strip().lower(), body.broadcast, body.port, body.time_hhmm, body.days, body.enabled],
        )
        commit(conn)
        return {"id": wid, "status": "created"}
    finally:
        conn.close()


@router.delete("/wol-schedules/{schedule_id}")
def delete_wol_schedule(schedule_id: str):
    from app.core.db import get_connection, commit
    conn = get_connection()
    try:
        if not conn.execute("SELECT id FROM wol_schedules WHERE id = ?", [schedule_id]).fetchone():
            raise HTTPException(status_code=404, detail="WoL schedule not found")
        conn.execute("DELETE FROM wol_schedules WHERE id = ?", [schedule_id])
        commit(conn)
        return {"status": "deleted"}
    finally:
        conn.close()
