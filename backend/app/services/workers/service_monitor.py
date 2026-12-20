"""Async Homelab Service Uptime & TLS Certificate Monitor (zero subprocesses, RPi friendly)."""

import asyncio
import logging
import socket
import ssl
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse

import httpx

from app.core.date_utils import now as utc_now
from app.core.db import get_connection, commit

logger = logging.getLogger(__name__)

_last_monitor_state: Dict[str, bool] = {}
_last_run_mono: Dict[str, float] = {}


def _get_tls_cert_days_left(host: str, port: int = 443, timeout: float = 4.0) -> Optional[int]:
    """Return days remaining on a remote TLS certificate, or None if unavailable."""
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with socket.create_connection((host, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                cert = ssock.getpeercert(binary_form=False)
                if not cert:
                    # Fallback: parse DER via cryptography if available
                    der = ssock.getpeercert(binary_form=True)
                    if der:
                        from cryptography import x509
                        parsed = x509.load_der_x509_certificate(der)
                        exp = getattr(parsed, "not_valid_after_utc", None) or parsed.not_valid_after.replace(tzinfo=timezone.utc)
                        return int((exp - utc_now()).total_seconds() // 86400)
                    return None
                not_after = cert.get("notAfter")
                if not_after:
                    exp_dt = datetime.fromtimestamp(ssl.cert_time_to_seconds(not_after), tz=timezone.utc)
                    return int((exp_dt - utc_now()).total_seconds() // 86400)
    except Exception:
        return None
    return None


async def probe_service_monitor(monitor: Dict[str, Any]) -> Dict[str, Any]:
    """Execute one HTTP, TCP, or TLS probe and return structured sample dict."""
    kind = (monitor.get("kind") or "http").lower()
    target = (monitor.get("target") or "").strip()
    expected_status = int(monitor.get("expected_status") or 200)
    t0 = time.monotonic()

    up = False
    status_code: Optional[int] = None
    cert_days: Optional[int] = None
    err_msg: Optional[str] = None

    try:
        if kind == "http":
            async with httpx.AsyncClient(timeout=5.0, verify=False, follow_redirects=True) as client:
                resp = await client.get(target)
                status_code = resp.status_code
                up = (status_code == expected_status) if expected_status > 0 else (200 <= status_code < 400)
                if not up:
                    err_msg = f"Expected HTTP {expected_status}, got {status_code}"
            parsed = urlparse(target)
            if parsed.scheme == "https" and parsed.hostname:
                cert_days = await asyncio.to_thread(_get_tls_cert_days_left, parsed.hostname, parsed.port or 443)
        elif kind == "tcp":
            if ":" not in target:
                raise ValueError("TCP target must be host:port")
            host, port_s = target.rsplit(":", 1)
            reader, writer = await asyncio.wait_for(asyncio.open_connection(host.strip("[]"), int(port_s)), timeout=4.0)
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
            up = True
        elif kind == "tls":
            host = target
            port = 443
            if "://" in target:
                p = urlparse(target)
                host = p.hostname or target
                port = p.port or 443
            elif ":" in target:
                host, port_s = target.rsplit(":", 1)
                port = int(port_s)
            cert_days = await asyncio.to_thread(_get_tls_cert_days_left, host.strip("[]"), port)
            up = cert_days is not None
            if not up:
                err_msg = "TLS handshake or certificate retrieval failed"
        else:
            err_msg = f"Unsupported monitor kind: {kind}"
    except Exception as e:
        up = False
        err_msg = str(e)[:200]

    latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
    return {
        "monitor_id": monitor["id"],
        "up": up,
        "latency_ms": latency_ms,
        "status_code": status_code,
        "cert_days_left": cert_days,
        "error": err_msg,
        "timestamp": utc_now(),
    }


def _record_sample(sample: Dict[str, Any]) -> None:
    conn = get_connection()
    try:
        conn.execute(
            """INSERT INTO service_monitor_history (timestamp, monitor_id, up, latency_ms, status_code, cert_days_left, error)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            [
                sample["timestamp"], sample["monitor_id"], sample["up"],
                sample["latency_ms"], sample["status_code"], sample["cert_days_left"], sample["error"],
            ],
        )
        commit(conn)
    finally:
        conn.close()


async def run_single_monitor(monitor: Dict[str, Any]) -> Dict[str, Any]:
    sample = await probe_service_monitor(monitor)
    await asyncio.to_thread(_record_sample, sample)

    mid = monitor["id"]
    prev = _last_monitor_state.get(mid)
    _last_monitor_state[mid] = sample["up"]

    from app.services.alerting import dispatch_alert_fire_and_forget
    if prev is True and not sample["up"]:
        dispatch_alert_fire_and_forget(
            event_type="service_down",
            title=f"Service down: {monitor['name']}",
            message=f"{monitor['name']} ({monitor['target']}) is unreachable: {sample['error'] or 'probe failed'}",
            target=mid,
            severity="CRITICAL",
            details={**sample, "timestamp": sample["timestamp"].isoformat(), "name": monitor["name"], "target": monitor["target"]},
        )
    elif prev is False and sample["up"]:
        dispatch_alert_fire_and_forget(
            event_type="service_recovered",
            title=f"Service recovered: {monitor['name']}",
            message=f"{monitor['name']} ({monitor['target']}) is back up ({sample['latency_ms']} ms).",
            target=mid,
            severity="INFO",
            details={**sample, "timestamp": sample["timestamp"].isoformat(), "name": monitor["name"], "target": monitor["target"]},
        )

    if sample["cert_days_left"] is not None and sample["cert_days_left"] < 14:
        dispatch_alert_fire_and_forget(
            event_type="tls_cert_expiring",
            title=f"TLS cert expiring: {monitor['name']}",
            message=f"Certificate for {monitor['name']} ({monitor['target']}) expires in {sample['cert_days_left']} day(s).",
            target=f"cert:{mid}",
            severity="WARNING",
            details={"monitor_id": mid, "name": monitor["name"], "target": monitor["target"], "cert_days_left": sample["cert_days_left"]},
        )

    return {**sample, "timestamp": sample["timestamp"].isoformat()}


async def service_monitor_loop():
    """Background loop probing enabled homelab service monitors on their configured intervals."""
    await asyncio.sleep(10)
    while True:
        try:
            def _load_enabled():
                conn = get_connection()
                try:
                    rows = conn.execute(
                        "SELECT id, device_id, name, kind, target, interval_seconds, expected_status FROM service_monitors WHERE enabled = TRUE"
                    ).fetchall()
                    return [
                        {
                            "id": r[0], "device_id": r[1], "name": r[2], "kind": r[3],
                            "target": r[4], "interval_seconds": int(r[5] or 60), "expected_status": r[6],
                        }
                        for r in rows
                    ]
                finally:
                    conn.close()

            monitors = await asyncio.to_thread(_load_enabled)
            now_m = time.monotonic()
            for mon in monitors:
                last_m = _last_run_mono.get(mon["id"], 0.0)
                if (now_m - last_m) >= max(15, mon["interval_seconds"]):
                    _last_run_mono[mon["id"]] = now_m
                    try:
                        await run_single_monitor(mon)
                    except Exception as e:
                        logger.warning(f"Service monitor {mon['name']} failed: {e}")
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.warning(f"Service monitor loop error: {e}")
        await asyncio.sleep(15)
