"""Lightweight pure-stdlib SNMPv2c UDP probe (sysInfo, interfaces, Bridge MIB MAC-to-port)."""

import socket
from typing import Any, Dict, List, Optional, Tuple

# Standard MIB-2 OIDs
OID_SYS_DESCR = "1.3.6.1.2.1.1.1.0"
OID_SYS_UPTIME = "1.3.6.1.2.1.1.3.0"
OID_SYS_NAME = "1.3.6.1.2.1.1.5.0"
OID_IF_DESCR = "1.3.6.1.2.1.2.2.1.2"
OID_IF_OPER_STATUS = "1.3.6.1.2.1.2.2.1.8"
OID_BRIDGE_FDB_PORT = "1.3.6.1.2.1.17.4.3.1.2"


def _encode_length(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    buf = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(buf)]) + buf


def _encode_tlv(tag: int, value: bytes) -> bytes:
    return bytes([tag]) + _encode_length(len(value)) + value


def _encode_int(val: int) -> bytes:
    if val == 0:
        return _encode_tlv(0x02, b"\x00")
    buf = val.to_bytes((val.bit_length() + 8) // 8, "big", signed=True)
    return _encode_tlv(0x02, buf)


def _encode_oid(oid: str) -> bytes:
    parts = [int(p) for p in oid.strip(".").split(".")]
    out = bytearray([parts[0] * 40 + parts[1]])
    for sub in parts[2:]:
        if sub < 0x80:
            out.append(sub)
        else:
            chunks = []
            while sub:
                chunks.append(sub & 0x7F)
                sub >>= 7
            for i in range(len(chunks) - 1, -1, -1):
                out.append(chunks[i] | (0x80 if i > 0 else 0))
    return _encode_tlv(0x06, bytes(out))


def _decode_length(data: bytes, idx: int) -> Tuple[int, int]:
    first = data[idx]
    idx += 1
    if first < 0x80:
        return first, idx
    num_bytes = first & 0x7F
    val = int.from_bytes(data[idx : idx + num_bytes], "big")
    return val, idx + num_bytes


def _decode_oid(raw: bytes) -> str:
    if not raw:
        return ""
    parts = [raw[0] // 40, raw[0] % 40]
    val = 0
    for b in raw[1:]:
        val = (val << 7) | (b & 0x7F)
        if not (b & 0x80):
            parts.append(val)
            val = 0
    return ".".join(map(str, parts))


def _decode_tlv(data: bytes, idx: int) -> Tuple[int, bytes, int]:
    tag = data[idx]
    length, idx = _decode_length(data, idx + 1)
    return tag, data[idx : idx + length], idx + length


def _decode_value(tag: int, raw: bytes) -> Any:
    if tag in (0x02, 0x41, 0x42, 0x43):  # INTEGER, Counter32, Gauge32, TimeTicks
        return int.from_bytes(raw, "big", signed=(tag == 0x02)) if raw else 0
    if tag == 0x04:  # OCTET STRING
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.hex(":")
    if tag == 0x06:
        return _decode_oid(raw)
    if tag in (0x05, 0x80, 0x81, 0x82):  # NULL, noSuchObject, noSuchInstance, endOfMibView
        return None
    return raw.hex()


def _build_snmp_packet(community: str, pdu_type: int, req_id: int, oids: List[str]) -> bytes:
    varbinds = b"".join(_encode_tlv(0x30, _encode_oid(oid) + b"\x05\x00") for oid in oids)
    pdu = _encode_tlv(
        pdu_type,
        _encode_int(req_id) + _encode_int(0) + _encode_int(0) + _encode_tlv(0x30, varbinds),
    )
    msg = _encode_int(1) + _encode_tlv(0x04, community.encode("utf-8")) + pdu  # version 1 = SNMPv2c
    return _encode_tlv(0x30, msg)


def _parse_varbinds(packet: bytes) -> List[Tuple[str, Any]]:
    _, msg, _ = _decode_tlv(packet, 0)
    idx = 0
    _, _, idx = _decode_tlv(msg, idx)  # version
    _, _, idx = _decode_tlv(msg, idx)  # community
    _, pdu, _ = _decode_tlv(msg, idx)  # GetResponse PDU
    pidx = 0
    _, _, pidx = _decode_tlv(pdu, pidx)  # req_id
    _, err_raw, pidx = _decode_tlv(pdu, pidx)
    if int.from_bytes(err_raw, "big") != 0:
        return []
    _, _, pidx = _decode_tlv(pdu, pidx)  # err_idx
    _, vblist, _ = _decode_tlv(pdu, pidx)

    out = []
    vidx = 0
    while vidx < len(vblist):
        _, vb, vidx = _decode_tlv(vblist, vidx)
        _, oid_raw, oidx = _decode_tlv(vb, 0)
        val_tag, val_raw, _ = _decode_tlv(vb, oidx)
        if val_tag == 0x82:  # endOfMibView
            break
        out.append((_decode_oid(oid_raw), _decode_value(val_tag, val_raw)))
    return out


def snmp_get(host: str, oids: List[str], community: str = "public", port: int = 161, timeout: float = 2.0) -> Dict[str, Any]:
    pkt = _build_snmp_packet(community, 0xA0, 1, oids)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        sock.sendto(pkt, (host, port))
        data, _ = sock.recvfrom(65535)
    return dict(_parse_varbinds(data))


def snmp_walk(host: str, base_oid: str, community: str = "public", port: int = 161, timeout: float = 2.0, max_items: int = 64) -> List[Tuple[str, Any]]:
    results: List[Tuple[str, Any]] = []
    cur_oid = base_oid
    prefix = base_oid + "."
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        for req_id in range(1, max_items + 1):
            pkt = _build_snmp_packet(community, 0xA1, req_id, [cur_oid])  # GetNextRequest
            sock.sendto(pkt, (host, port))
            data, _ = sock.recvfrom(65535)
            vbs = _parse_varbinds(data)
            if not vbs:
                break
            next_oid, val = vbs[0]
            if not next_oid.startswith(prefix) or val is None:
                break
            results.append((next_oid, val))
            cur_oid = next_oid
    return results


def probe_snmp_host(host: str, community: str = "public", port: int = 161, timeout: float = 2.0) -> Dict[str, Any]:
    """Query system info, interfaces, and optional Bridge MIB MAC-to-port table from a host/switch."""
    sys_vals = snmp_get(host, [OID_SYS_DESCR, OID_SYS_NAME, OID_SYS_UPTIME], community=community, port=port, timeout=timeout)
    if_names = {}
    for oid, val in snmp_walk(host, OID_IF_DESCR, community=community, port=port, timeout=timeout, max_items=48):
        if_idx = oid.rsplit(".", 1)[-1]
        if_names[if_idx] = str(val)

    if_status = {}
    for oid, val in snmp_walk(host, OID_IF_OPER_STATUS, community=community, port=port, timeout=timeout, max_items=48):
        if_idx = oid.rsplit(".", 1)[-1]
        if_status[if_idx] = "up" if val == 1 else "down"

    interfaces = [
        {"index": idx, "name": name, "status": if_status.get(idx, "unknown")}
        for idx, name in if_names.items()
    ]

    mac_ports = []
    try:
        for oid, port_num in snmp_walk(host, OID_BRIDGE_FDB_PORT, community=community, port=port, timeout=timeout, max_items=64):
            suffix = oid[len(OID_BRIDGE_FDB_PORT) + 1 :].split(".")
            if len(suffix) == 6:
                mac = ":".join(f"{int(b):02x}" for b in suffix)
                mac_ports.append({"mac": mac, "bridge_port": int(port_num)})
    except Exception:
        pass

    uptime_ticks = sys_vals.get(OID_SYS_UPTIME)
    return {
        "host": host,
        "sys_name": sys_vals.get(OID_SYS_NAME),
        "sys_descr": sys_vals.get(OID_SYS_DESCR),
        "uptime_seconds": int(uptime_ticks // 100) if isinstance(uptime_ticks, int) else None,
        "interfaces": interfaces,
        "mac_ports": mac_ports,
    }
