"""Outbound alerting service: Webhook (HMAC + custom headers + retry), Discord, Telegram with per-rule cooldowns."""

import asyncio
import hashlib
import hmac
import json
import logging
import threading
import time
from typing import Any, Dict, List, Optional

import httpx

from app.core.date_utils import now as utc_now
from app.core.db import get_connection
from app.services.integrations import validate_integration_url

logger = logging.getLogger(__name__)

ALERT_EVENT_TYPES = [
    {"id": "new_device", "label": "New Untrusted Device", "description": "Fired when an unknown device joins the LAN"},
    {"id": "device_offline", "label": "Watched Device Offline", "description": "Fired when a watched device goes offline"},
    {"id": "device_recovered", "label": "Watched Device Back Online", "description": "Fired when a watched device comes back online"},
    {"id": "port_drift", "label": "Port Drift Detected", "description": "Fired when new open ports appear on a trusted device"},
    {"id": "quota_exceeded", "label": "Data Quota Exceeded", "description": "Fired when a device hits its bandwidth limit"},
    {"id": "wan_down", "label": "WAN / Internet Outage", "description": "Fired when external internet connectivity drops"},
    {"id": "wan_recovered", "label": "WAN / Internet Recovered", "description": "Fired when internet connectivity is restored"},
    {"id": "wan_ip_changed", "label": "Public IP Changed", "description": "Fired when WAN public IPv4 address changes"},
    {"id": "dns_anomaly", "label": "DNS Anomaly Detected", "description": "Fired on high-severity DNS findings"},
    {"id": "tailscale_key_expiry", "label": "Tailscale Key Expiring", "description": "Fired when a Tailscale node key expires within 7 days"},
    {"id": "service_down", "label": "Homelab Service Down", "description": "Fired when a monitored HTTP/TCP/TLS service fails"},
    {"id": "service_recovered", "label": "Homelab Service Recovered", "description": "Fired when a monitored service recovers"},
    {"id": "tls_cert_expiring", "label": "TLS Certificate Expiring", "description": "Fired when a monitored TLS cert has <14 days left"},
    {"id": "network_digest", "label": "Network Digest Report", "description": "Scheduled daily or weekly network health summary"},
]

_SEVERITY_COLORS = {
    "CRITICAL": 0xEF4444,
    "ERROR": 0xEF4444,
    "WARNING": 0xF59E0B,
    "INFO": 0x3B82F6,
}

_BLOCKED_CUSTOM_HEADERS = {"host", "content-length", "content-type", "x-iploom-signature"}

_cooldown_lock = threading.Lock()
_last_sent: Dict[tuple, float] = {}


def _check_and_mark_cooldown(channel_id: str, event_type: str, target: Optional[str], cooldown_seconds: int) -> bool:
    """Return True if allowed to send, False if still inside cooldown window."""
    if cooldown_seconds <= 0:
        return True
    key = (channel_id, event_type, target or "")
    now_mono = time.monotonic()
    with _cooldown_lock:
        prev = _last_sent.get(key)
        if prev is not None and (now_mono - prev) < cooldown_seconds:
            return False
        _last_sent[key] = now_mono
        # Bound cache size
        if len(_last_sent) > 2000:
            cutoff = now_mono - 3600
            for k in [k for k, v in _last_sent.items() if v < cutoff]:
                _last_sent.pop(k, None)
    return True


def _load_matching_channels(event_type: str) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, name, channel_type, config, events, cooldown_seconds FROM alert_channels WHERE enabled = TRUE"
        ).fetchall()
    except Exception:
        return []
    finally:
        conn.close()

    matched = []
    for cid, name, ctype, cfg_raw, events_raw, cooldown in rows:
        try:
            events = json.loads(events_raw) if isinstance(events_raw, str) else (events_raw or [])
            cfg = json.loads(cfg_raw) if isinstance(cfg_raw, str) else (cfg_raw or {})
        except Exception:
            continue
        if "*" in events or event_type in events:
            matched.append({
                "id": cid,
                "name": name,
                "channel_type": ctype,
                "config": cfg,
                "cooldown_seconds": int(cooldown or 0),
            })
    return matched


def compute_webhook_signature(secret: str, raw_body: bytes) -> str:
    """Compute sha256=<hex> HMAC-SHA256 signature over raw webhook JSON bytes."""
    digest = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


async def send_to_channel(
    channel_type: str,
    config: Dict[str, Any],
    event_type: str,
    title: str,
    message: str,
    severity: str = "INFO",
    target: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> tuple[bool, str]:
    """Deliver a single alert payload to one channel. Returns (ok, error_or_status)."""
    sev = (severity or "INFO").upper()
    ts_iso = utc_now().isoformat()

    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            if channel_type == "webhook":
                url = (config.get("url") or "").strip()
                validate_integration_url(url)
                payload = {
                    "source": "iploom",
                    "event_type": event_type,
                    "severity": sev,
                    "title": title,
                    "message": message,
                    "target": target,
                    "details": details or {},
                    "timestamp": ts_iso,
                }
                raw_body = json.dumps(payload, separators=(",", ":"), sort_keys=True, default=str).encode("utf-8")
                headers = {"Content-Type": "application/json"}
                custom_headers = config.get("headers")
                if isinstance(custom_headers, dict):
                    for hk, hv in custom_headers.items():
                        k_clean = str(hk or "").strip()
                        if k_clean and k_clean.lower() not in _BLOCKED_CUSTOM_HEADERS and hv is not None:
                            headers[k_clean] = str(hv).strip()
                if config.get("secret"):
                    secret_str = str(config["secret"])
                    headers["X-IPLoom-Secret"] = secret_str
                    headers["X-IPLoom-Signature"] = compute_webhook_signature(secret_str, raw_body)

                last_err = None
                for attempt in range(2):
                    try:
                        resp = await client.post(url, content=raw_body, headers=headers)
                        if resp.status_code >= 500 and attempt == 0:
                            last_err = f"HTTP {resp.status_code}"
                            await asyncio.sleep(1.5)
                            continue
                        resp.raise_for_status()
                        return True, f"HTTP {resp.status_code}"
                    except (httpx.ConnectError, httpx.TimeoutException) as e:
                        last_err = f"Unreachable: {e}"
                        if attempt == 0:
                            await asyncio.sleep(1.5)
                            continue
                        logger.warning(f"Alert channel (webhook) unreachable after retry: {e}")
                        return False, last_err
                return False, last_err or "Webhook delivery failed"

            if channel_type == "discord":
                url = (config.get("url") or "").strip()
                validate_integration_url(url)
                embed = {
                    "title": f"[{sev}] {title}",
                    "description": message[:2000],
                    "color": _SEVERITY_COLORS.get(sev, 0x3B82F6),
                    "timestamp": ts_iso,
                    "footer": {"text": f"IPLoom · {event_type}"},
                }
                if target:
                    embed["fields"] = [{"name": "Target", "value": str(target), "inline": True}]
                resp = await client.post(url, json={"embeds": [embed]})
                resp.raise_for_status()
                return True, f"HTTP {resp.status_code}"

            if channel_type == "telegram":
                token = (config.get("bot_token") or "").strip()
                chat_id = str(config.get("chat_id") or "").strip()
                if not token or not chat_id:
                    return False, "bot_token and chat_id are required"
                url = f"https://api.telegram.org/bot{token}/sendMessage"
                text = f"[{sev}] {title}\n{message}"
                if target:
                    text += f"\nTarget: {target}"
                resp = await client.post(url, json={"chat_id": chat_id, "text": text})
                resp.raise_for_status()
                return True, f"HTTP {resp.status_code}"

            return False, f"Unsupported channel_type: {channel_type}"
    except (httpx.ConnectError, httpx.TimeoutException) as e:
        logger.warning(f"Alert channel ({channel_type}) unreachable: {e}")
        return False, f"Unreachable: {e}"
    except Exception as e:
        logger.warning(f"Alert delivery failed ({channel_type}): {e}")
        return False, str(e)


async def dispatch_alert(
    event_type: str,
    title: str,
    message: str,
    target: Optional[str] = None,
    severity: str = "INFO",
    details: Optional[Dict[str, Any]] = None,
) -> int:
    """Dispatch an alert to all enabled channels subscribed to `event_type`, honoring cooldowns."""
    channels = await asyncio.to_thread(_load_matching_channels, event_type)
    if not channels:
        return 0

    sent = 0
    for ch in channels:
        if not _check_and_mark_cooldown(ch["id"], event_type, target, ch["cooldown_seconds"]):
            continue
        ok, _ = await send_to_channel(
            ch["channel_type"],
            ch["config"],
            event_type,
            title,
            message,
            severity=severity,
            target=target,
            details=details,
        )
        if ok:
            sent += 1
    return sent


def dispatch_alert_fire_and_forget(
    event_type: str,
    title: str,
    message: str,
    target: Optional[str] = None,
    severity: str = "INFO",
    details: Optional[Dict[str, Any]] = None,
) -> None:
    """Best-effort non-blocking alert trigger usable from sync or async code."""
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(dispatch_alert(event_type, title, message, target=target, severity=severity, details=details))
    except RuntimeError:
        try:
            from app.core.notifications import manager
            if getattr(manager, "_loop", None) and manager._loop.is_running():
                asyncio.run_coroutine_threadsafe(
                    dispatch_alert(event_type, title, message, target=target, severity=severity, details=details),
                    manager._loop,
                )
        except Exception:
            pass
