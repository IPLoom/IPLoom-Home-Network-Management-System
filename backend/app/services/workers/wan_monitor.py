"""Lightweight async WAN & Gateway health monitor (zero subprocesses, RPi/Docker friendly)."""

import asyncio
import json
import logging
import time
from datetime import timedelta
from typing import Any, Dict, Optional, Tuple

import httpx

from app.core.date_utils import now as utc_now
from app.core.db import get_connection, commit

logger = logging.getLogger(__name__)

_DEFAULT_WAN_CONFIG = {
    "enabled": True,
    "interval_seconds": 60,
    "gateway_ip": "",
    "wan_target": "1.1.1.1",
    "wan_port": 443,
    "check_public_ip": True,
    "speedtest_enabled": True,
    "speedtest_interval_hours": 1,
    "probe_retention_days": 30,
    "speedtest_retention_days": 90,
}

_last_wan_reachable: Optional[bool] = None
_last_public_ip: Optional[str] = None
_last_public_ip_check: float = 0.0
_last_speedtest_ts: Optional[float] = None


def get_wan_config() -> Dict[str, Any]:
    conn = get_connection()
    try:
        row = conn.execute("SELECT value FROM config WHERE key = 'wan_monitor_config'").fetchone()
        if row and row[0]:
            stored = json.loads(row[0])
            return {**_DEFAULT_WAN_CONFIG, **stored}
    except Exception:
        pass
    finally:
        conn.close()
    return dict(_DEFAULT_WAN_CONFIG)


def save_wan_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    merged = {**_DEFAULT_WAN_CONFIG, **cfg}
    merged["interval_seconds"] = max(15, min(3600, int(merged.get("interval_seconds", 60))))
    merged["speedtest_enabled"] = bool(merged.get("speedtest_enabled", False))
    merged["speedtest_interval_hours"] = max(1, min(168, int(merged.get("speedtest_interval_hours", 1))))
    merged["probe_retention_days"] = max(1, min(365, int(merged.get("probe_retention_days", 30))))
    merged["speedtest_retention_days"] = max(1, min(730, int(merged.get("speedtest_retention_days", 90))))
    conn = get_connection()
    try:
        conn.execute(
            "INSERT OR REPLACE INTO config (key, value, updated_at) VALUES ('wan_monitor_config', ?, CURRENT_TIMESTAMP)",
            [json.dumps(merged)],
        )
        commit(conn)
    finally:
        conn.close()
    return merged


def _detect_gateway_ip() -> Optional[str]:
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT ip FROM devices WHERE ip LIKE '%.1' AND status = 'online' ORDER BY last_seen DESC LIMIT 1"
        ).fetchone()
        if row and row[0]:
            return row[0]
        row = conn.execute("SELECT ip FROM devices WHERE ip LIKE '%.1' LIMIT 1").fetchone()
        return row[0] if row else None
    except Exception:
        return None
    finally:
        conn.close()


async def tcp_probe(host: str, port: int = 443, attempts: int = 3, timeout: float = 2.5) -> Tuple[bool, Optional[float], float]:
    """Measure TCP connect RTT & loss without requiring CAP_NET_RAW or ping subprocess."""
    rtts = []
    for _ in range(attempts):
        t0 = time.perf_counter()
        try:
            reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=timeout)
            rtt_ms = (time.perf_counter() - t0) * 1000.0
            rtts.append(rtt_ms)
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
        except ConnectionRefusedError:
            # Host is reachable on L3/L4 even if port is closed (common for gateways)
            rtt_ms = (time.perf_counter() - t0) * 1000.0
            rtts.append(rtt_ms)
        except Exception:
            pass

    if not rtts:
        return False, None, 100.0
    loss = round(((attempts - len(rtts)) / attempts) * 100.0, 1)
    avg_ms = round(sum(rtts) / len(rtts), 2)
    return True, avg_ms, loss


async def fetch_public_ip() -> Optional[str]:
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get("https://api.ipify.org?format=json")
            resp.raise_for_status()
            ip = (resp.json().get("ip") or "").strip()
            return ip or None
    except Exception:
        return None


async def run_wan_probe(force_public_ip: bool = False) -> Dict[str, Any]:
    """Execute one gateway + WAN probe cycle, persist to wan_health_history, and fire transition alerts."""
    global _last_wan_reachable, _last_public_ip, _last_public_ip_check

    cfg = await asyncio.to_thread(get_wan_config)
    wan_target = (cfg.get("wan_target") or "1.1.1.1").strip()
    wan_port = int(cfg.get("wan_port") or 443)
    gw_ip = (cfg.get("gateway_ip") or "").strip() or await asyncio.to_thread(_detect_gateway_ip)

    wan_ok, wan_ms, wan_loss = await tcp_probe(wan_target, wan_port, attempts=3)
    gw_ok, gw_ms, gw_loss = (await tcp_probe(gw_ip, 80, attempts=2)) if gw_ip else (False, None, 100.0)

    public_ip = _last_public_ip
    now_mono = time.monotonic()
    if wan_ok and cfg.get("check_public_ip", True) and (force_public_ip or _last_public_ip is None or (now_mono - _last_public_ip_check) >= 1800):
        new_ip = await fetch_public_ip()
        _last_public_ip_check = now_mono
        if new_ip:
            if _last_public_ip and new_ip != _last_public_ip:
                from app.services.alerting import dispatch_alert_fire_and_forget
                dispatch_alert_fire_and_forget(
                    event_type="wan_ip_changed",
                    title="WAN Public IP Changed",
                    message=f"Public IPv4 changed from {_last_public_ip} to {new_ip}",
                    target=new_ip,
                    severity="INFO",
                    details={"old_ip": _last_public_ip, "new_ip": new_ip},
                )
            _last_public_ip = new_ip
            public_ip = new_ip

    # Outage transition alerts
    if _last_wan_reachable is True and not wan_ok:
        from app.services.alerting import dispatch_alert_fire_and_forget
        dispatch_alert_fire_and_forget(
            event_type="wan_down",
            title="WAN Connectivity Lost",
            message=f"External target {wan_target} unreachable (gateway {gw_ip or 'unknown'}: {'up' if gw_ok else 'down'}).",
            target=wan_target,
            severity="CRITICAL",
        )
    elif _last_wan_reachable is False and wan_ok:
        from app.services.alerting import dispatch_alert_fire_and_forget
        dispatch_alert_fire_and_forget(
            event_type="wan_recovered",
            title="WAN Connectivity Restored",
            message=f"External target {wan_target} is reachable again ({wan_ms} ms).",
            target=wan_target,
            severity="INFO",
        )
    _last_wan_reachable = wan_ok

    now_ts = utc_now()

    def _persist():
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO wan_health_history (timestamp, target, target_type, reachable, latency_ms, packet_loss_pct, public_ip)
                VALUES (?, ?, 'wan', ?, ?, ?, ?)
                """,
                [now_ts, wan_target, wan_ok, wan_ms, wan_loss, public_ip],
            )
            if gw_ip:
                conn.execute(
                    """
                    INSERT INTO wan_health_history (timestamp, target, target_type, reachable, latency_ms, packet_loss_pct, public_ip)
                    VALUES (?, ?, 'gateway', ?, ?, ?, NULL)
                    """,
                    [now_ts, gw_ip, gw_ok, gw_ms, gw_loss],
                )
            # Prune probe history beyond configured retention window
            probe_retention_days = max(1, int(cfg.get("probe_retention_days", 30)))
            conn.execute("DELETE FROM wan_health_history WHERE timestamp < ?", [now_ts - timedelta(days=probe_retention_days)])
            commit(conn)
        finally:
            conn.close()

    await asyncio.to_thread(_persist)

    return {
        "timestamp": now_ts.isoformat(),
        "wan": {"target": wan_target, "reachable": wan_ok, "latency_ms": wan_ms, "packet_loss_pct": wan_loss},
        "gateway": {"target": gw_ip, "reachable": gw_ok, "latency_ms": gw_ms, "packet_loss_pct": gw_loss} if gw_ip else None,
        "public_ip": public_ip,
    }


_speedtest_lock = asyncio.Lock()


async def run_wan_speedtest(down_bytes: int = 10_000_000, up_bytes: int = 5_000_000) -> Dict[str, Any]:
    """Lightweight pure-httpx WAN speedtest & jitter probe using Cloudflare speed endpoints."""
    if _speedtest_lock.locked():
        raise RuntimeError("A speedtest is already in progress.")

    async with _speedtest_lock:
        import uuid
        idle_samples = []
        async with httpx.AsyncClient(timeout=20.0) as client:
            for _ in range(3):
                t0 = time.monotonic()
                r = await client.get("https://speed.cloudflare.com/__down?bytes=0")
                r.raise_for_status()
                idle_samples.append((time.monotonic() - t0) * 1000.0)

            idle_ms = round(sum(idle_samples) / len(idle_samples), 1)
            jitter_ms = round(max(idle_samples) - min(idle_samples), 1) if len(idle_samples) > 1 else 0.0

            # Download probe (streamed so RPi RAM stays tiny)
            t_down = time.monotonic()
            got_bytes = 0
            async with client.stream("GET", f"https://speed.cloudflare.com/__down?bytes={down_bytes}") as resp:
                resp.raise_for_status()
                async for chunk in resp.aiter_bytes(65536):
                    got_bytes += len(chunk)
            down_sec = max(0.05, time.monotonic() - t_down)
            down_mbps = round((got_bytes * 8.0) / (down_sec * 1_000_000.0), 2)

            # Loaded latency sample
            t_load = time.monotonic()
            r_load = await client.get("https://speed.cloudflare.com/__down?bytes=0")
            r_load.raise_for_status()
            loaded_ms = round((time.monotonic() - t_load) * 1000.0, 1)

            # Upload probe
            payload = b"0" * up_bytes
            t_up = time.monotonic()
            r_up = await client.post("https://speed.cloudflare.com/__up", content=payload)
            r_up.raise_for_status()
            up_sec = max(0.05, time.monotonic() - t_up)
            up_mbps = round((up_bytes * 8.0) / (up_sec * 1_000_000.0), 2)

        now_ts = utc_now()
        sid = str(uuid.uuid4())
        cfg = await asyncio.to_thread(get_wan_config)
        st_retention_days = max(1, int(cfg.get("speedtest_retention_days", 90)))

        def _save():
            conn = get_connection()
            try:
                conn.execute(
                    """INSERT INTO wan_speedtests (id, timestamp, down_mbps, up_mbps, idle_ms, loaded_ms, jitter_ms)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    [sid, now_ts, down_mbps, up_mbps, idle_ms, loaded_ms, jitter_ms],
                )
                # Prune speedtest history beyond configured retention window
                conn.execute("DELETE FROM wan_speedtests WHERE timestamp < ?", [now_ts - timedelta(days=st_retention_days)])
                commit(conn)
            finally:
                conn.close()

        await asyncio.to_thread(_save)
        return {
            "id": sid,
            "timestamp": now_ts.isoformat(),
            "down_mbps": down_mbps,
            "up_mbps": up_mbps,
            "idle_ms": idle_ms,
            "loaded_ms": loaded_ms,
            "jitter_ms": jitter_ms,
        }


def _seconds_since_last_speedtest() -> Optional[float]:
    conn = get_connection()
    try:
        row = conn.execute("SELECT MAX(timestamp) FROM wan_speedtests").fetchone()
        if row and row[0]:
            ts = row[0]
            if getattr(ts, "tzinfo", None) is None:
                return max(0.0, (utc_now().replace(tzinfo=None) - ts).total_seconds())
            return max(0.0, (utc_now() - ts).total_seconds())
    except Exception:
        pass
    finally:
        conn.close()
    return None


async def wan_monitor_loop():
    """Periodic background WAN & gateway health probe + optional auto-speedtest."""
    global _last_speedtest_ts
    await asyncio.sleep(5)
    while True:
        interval = 60
        try:
            cfg = await asyncio.to_thread(get_wan_config)
            interval = max(15, int(cfg.get("interval_seconds", 60)))
            if cfg.get("enabled", True):
                await run_wan_probe()
            if cfg.get("speedtest_enabled", False):
                st_interval_sec = max(1, int(cfg.get("speedtest_interval_hours", 1))) * 3600
                if _last_speedtest_ts is None:
                    elapsed_db = await asyncio.to_thread(_seconds_since_last_speedtest)
                    _last_speedtest_ts = time.monotonic() - (st_interval_sec if elapsed_db is None else elapsed_db)
                if time.monotonic() - _last_speedtest_ts >= st_interval_sec:
                    _last_speedtest_ts = time.monotonic()
                    try:
                        await run_wan_speedtest()
                    except Exception as st_err:
                        logger.warning(f"Scheduled WAN speedtest failed: {st_err}")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning(f"WAN monitor cycle failed: {e}")
        await asyncio.sleep(interval)
