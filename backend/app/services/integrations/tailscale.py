import logging
import json
import time
import ipaddress
import httpx
from datetime import datetime, timedelta
from app.core.db import get_connection
from app.core.date_utils import now as utc_now
from app.core.task_logger import log_task_event
import uuid

logger = logging.getLogger(__name__)


def _extract_private_ipv4s(endpoints: list) -> list[str]:
    """Extract private LAN IPv4 addresses from Tailscale endpoint strings (e.g. '192.168.1.50:41641')."""
    ips = []
    for ep in endpoints or []:
        if not isinstance(ep, str) or ep.startswith("["):
            continue
        host = ep.rsplit(":", 1)[0] if ":" in ep else ep
        try:
            addr = ipaddress.IPv4Address(host)
            # Exclude Tailscale CGNAT (100.64.0.0/10) and loopback; keep RFC1918 LAN IPs
            if addr.is_private and not addr.is_loopback and not (addr in ipaddress.IPv4Network("100.64.0.0/10")):
                ips.append(str(addr))
        except ValueError:
            continue
    return ips


def _resolve_lan_device_id(conn, endpoints: list, hostname: str) -> str | None:
    """
    Match a Tailscale node to an existing LAN device:
    1. Private LAN IP from Tailscale endpoints -> devices.ip
    2. Fallback: exact case-insensitive hostname match against devices.name / display_name (only if unique)
    """
    for lan_ip in _extract_private_ipv4s(endpoints):
        row = conn.execute(
            """
            SELECT id FROM devices
            WHERE ip = ?
            ORDER BY CASE WHEN status = 'online' THEN 0 ELSE 1 END, last_seen DESC NULLS LAST
            LIMIT 1
            """,
            [lan_ip],
        ).fetchone()
        if row:
            return row[0]

    clean_host = (hostname or "").strip().lower()
    if clean_host and clean_host not in ("localhost", "unknown"):
        rows = conn.execute(
            "SELECT id FROM devices WHERE LOWER(COALESCE(name, '')) = ? OR LOWER(COALESCE(display_name, '')) = ?",
            [clean_host, clean_host],
        ).fetchall()
        if len(rows) == 1:
            return rows[0][0]
    return None

from urllib.parse import quote


class TailscaleClient:
    def __init__(self, api_key: str, tailnet: str):
        self.api_key = api_key
        self.tailnet = (tailnet or "-").strip() or "-"
        self._encoded_tailnet = quote(self.tailnet, safe="")
        self.base_url = "https://api.tailscale.com/api/v2"
        # Use IPv4 explicitly to prevent httpx from hanging on broken IPv6 routes
        self.client = httpx.Client(
            auth=(self.api_key, ""),
            transport=httpx.HTTPTransport(local_address="0.0.0.0"),
            timeout=15.0
        )

    def verify(self) -> bool:
        """Verify API credentials by fetching devices."""
        resp = self.client.get(f"{self.base_url}/tailnet/{self._encoded_tailnet}/devices")
        resp.raise_for_status()
        return True

    def get_devices(self) -> list:
        resp = self.client.get(f"{self.base_url}/tailnet/{self._encoded_tailnet}/devices", params={"fields": "all"})
        resp.raise_for_status()
        data = resp.json()
        return data.get("devices", [])

    def sync(self) -> bool:
        start_time = time.time()
        logger.info(f"Tailscale sync starting for tailnet: {self.tailnet}...")

        try:
            ts_devices = self.get_devices()
            conn = get_connection()
            updated_count = 0

            try:
                for dev in ts_devices:
                    # Prefer IPv4, fallback to first address
                    addresses = dev.get("addresses", [])
                    if not addresses:
                        continue
                    
                    ip = None
                    for addr in addresses:
                        if "." in addr:
                            ip = addr
                            break
                    if not ip:
                        ip = addresses[0]

                    hostname = dev.get("hostname", "")
                    os_name = dev.get("os", "")
                    ts_name = dev.get("name", "")
                    last_seen_str = dev.get("lastSeen", "")
                    
                    provider = "tailscale"
                    node_id = dev.get("nodeId", "")
                    client_version = dev.get("clientVersion", "")
                    
                    from app.core.date_utils import parse_iso_utc
                    now_ts = utc_now()
                    try:
                        last_seen_dt = parse_iso_utc(last_seen_str)
                        node_status = "online" if (now_ts - last_seen_dt).total_seconds() <= 300 else "offline"
                    except Exception:
                        last_seen_dt = now_ts
                        node_status = "offline"
                        
                    # Upsert based on node_id; auto-link device_id only when currently NULL
                    row = conn.execute("SELECT id, device_id FROM vpn_nodes WHERE node_id = ? AND provider = ?", [node_id, provider]).fetchone()
                    endpoints = dev.get("endpoints") or []

                    key_expiry_disabled = bool(dev.get("keyExpiryDisabled", False))
                    key_expiry_dt = None
                    expires_str = dev.get("expires")
                    if expires_str and not key_expiry_disabled:
                        try:
                            key_expiry_dt = parse_iso_utc(expires_str)
                            if (key_expiry_dt - now_ts).total_seconds() <= 7 * 86400:
                                from app.services.alerting import dispatch_alert_fire_and_forget
                                dispatch_alert_fire_and_forget(
                                    event_type="tailscale_key_expiry",
                                    title=f"Tailscale Key Expiring: {hostname or ts_name}",
                                    message=f"Node {hostname or ts_name} ({ip}) key expires at {key_expiry_dt.isoformat()}",
                                    target=node_id,
                                    severity="WARNING",
                                )
                        except Exception:
                            key_expiry_dt = None

                    adv_routes = dev.get("advertisedRoutes") or []
                    en_routes = dev.get("enabledRoutes") or []
                    is_exit_node = any(r in ("0.0.0.0/0", "::/0") for r in (adv_routes + en_routes))
                    update_avail = bool(dev.get("updateAvailable", False))

                    if not row:
                        vpn_id = str(uuid.uuid4())
                        linked_device_id = _resolve_lan_device_id(conn, endpoints, hostname)
                        conn.execute(
                            """
                            INSERT INTO vpn_nodes (
                                id, provider, node_id, device_id, ip, hostname, os, client_version,
                                last_seen, status, is_trusted, key_expiry, key_expiry_disabled,
                                advertised_routes, enabled_routes, is_exit_node, update_available
                            )
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, FALSE, ?, ?, ?, ?, ?, ?)
                            """,
                            [
                                vpn_id, provider, node_id, linked_device_id, ip, hostname or ts_name, os_name, client_version,
                                last_seen_dt, node_status, key_expiry_dt, key_expiry_disabled,
                                json.dumps(adv_routes), json.dumps(en_routes), is_exit_node, update_avail,
                            ]
                        )
                    else:
                        vpn_id, existing_device_id = row[0], row[1]
                        linked_device_id = existing_device_id or _resolve_lan_device_id(conn, endpoints, hostname)
                        conn.execute(
                            """
                            UPDATE vpn_nodes 
                            SET ip = ?, hostname = COALESCE(NULLIF(hostname, ''), ?), os = ?, client_version = ?,
                                last_seen = ?, status = ?, device_id = ?,
                                key_expiry = ?, key_expiry_disabled = ?,
                                advertised_routes = ?, enabled_routes = ?,
                                is_exit_node = ?, update_available = ?
                            WHERE id = ?
                            """,
                            [
                                ip, hostname or ts_name, os_name, client_version,
                                last_seen_dt, node_status, linked_device_id,
                                key_expiry_dt, key_expiry_disabled,
                                json.dumps(adv_routes), json.dumps(en_routes),
                                is_exit_node, update_avail, vpn_id,
                            ]
                        )
                        
                    updated_count += 1
                
                from app.core.db import commit
                commit()
                logger.info(f"Tailscale sync complete: {updated_count} devices updated")
                
            finally:
                conn.close()

            duration = int((time.time() - start_time) * 1000)
            log_task_event(
                task_type="tailscale_sync",
                event_type="completed",
                message=f"Tailscale sync completed. {updated_count} devices found/updated.",
                target="tailscale",
                duration_ms=duration,
                details={"devices_count": len(ts_devices), "updated_devices": updated_count},
            )
            return True

        except (httpx.ConnectError, httpx.TimeoutException, ConnectionError) as e:
            duration = int((time.time() - start_time) * 1000)
            logger.warning(f"Tailscale API unreachable: {e}")
            log_task_event(
                task_type="tailscale_sync",
                event_type="failed",
                message=f"Tailscale API unreachable: {e}",
                target="tailscale",
                duration_ms=duration,
                level="WARNING",
            )
            return False
        except Exception as e:
            logger.error(f"Tailscale sync failed: {e}", exc_info=True)
            duration = int((time.time() - start_time) * 1000)
            log_task_event(
                task_type="tailscale_sync",
                event_type="failed",
                message=f"Tailscale sync failed: {str(e)}",
                target="tailscale",
                duration_ms=duration,
                level="ERROR",
            )
            raise
        finally:
            try:
                self.client.close()
            except Exception:
                pass
