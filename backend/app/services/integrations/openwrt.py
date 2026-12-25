
import logging
import requests
import json
import os
import re
from base64 import b64encode
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse
from app.core.date_utils import now as utc_now, parse_iso_utc
from app.core.config import get_settings
from app.core.db import commit, get_connection, get_db_lock
from app.core.task_logger import log_task_event
import time

logger = logging.getLogger(__name__)

def sanitize_hostname(name: str) -> str:
    if not name:
        return ""
    # Replace any character that is not alphanumeric or hyphen with a hyphen
    sanitized = re.sub(r'[^a-zA-Z0-9-]', '-', name)
    # Replace multiple consecutive hyphens with a single hyphen
    sanitized = re.sub(r'-+', '-', sanitized)
    # Strip leading and trailing hyphens
    sanitized = sanitized.strip('-')
    # Limit length to 63 chars
    return sanitized[:63].lower()

from app.services.integrations import validate_integration_url


class OpenWRTClient:
    def __init__(self, base_url, username, password=None):
        validate_integration_url(base_url)
        self.base_url = base_url.rstrip('/')
        self.username = username
        self.password = password
        self.token = None
        self.session = requests.Session()

        # No longer using local config file, state is in DB

    def login(self):
        """Authenticate with OpenWRT via ubus session login"""
        if self.token:
            return

        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "call",
            "params": [
                "00000000000000000000000000000000",
                "session",
                "login",
                {
                    "username": self.username,
                    "password": self.password or ""
                }
            ]
        }
        
        try:
            resp = self.session.post(f"{self.base_url}/ubus", json=payload, timeout=10)
            data = resp.json()
            
            if "result" in data and isinstance(data["result"], list) and len(data["result"]) > 1:
                status, session_data = data["result"]
                if status == 0 and isinstance(session_data, dict) and "ubus_rpc_session" in session_data:
                    self.token = session_data["ubus_rpc_session"]
                    logger.info("OpenWRT Login successful")
                    return
            
            logger.error(f"OpenWRT login failed. Response: {data}")
            raise Exception("Login failed: Invalid credentials or response format")
            
        except Exception as e:
            logger.error(f"Failed to connect to OpenWRT: {e}")
            raise e

    def _call(self, object, method, params=None, optional=False):
        """Invoke a ubus method with standard error handling and retries"""
        if not self.token:
            self.login()
        
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "call",
            "params": [
                self.token,
                object,
                method,
                params or {}
            ]
        }
        
        try:
            resp = self.session.post(f"{self.base_url}/ubus", json=payload, timeout=10)
            data = resp.json()
            
            if "result" in data and isinstance(data["result"], list):
                status = data["result"][0]
                
                if status == 0:
                    if len(data["result"]) > 1:
                        return data["result"][1]
                    return [] 
                
                if status == 6: # Permission denied / Session expired
                    logger.warning(f"OpenWRT Permission Denied (6) for {object}.{method}. Retrying login...")
                    self.token = None
                    self.login()
                    
                    payload["params"][0] = self.token
                    resp = self.session.post(f"{self.base_url}/ubus", json=payload, timeout=10)
                    data = resp.json()
                    
                    if data and "result" in data and isinstance(data["result"], list) and data["result"][0] == 0:
                        return data["result"][1] if len(data["result"]) > 1 else []
                
                if not optional:
                    logger.error(f"OpenWRT RPC Error {status} for {object}.{method}")
                return [] if optional else None

            if "error" in data:
                logger.error(f"OpenWRT JSON-RPC Error: {data['error']}")
                return [] if optional else None
                
            return [] if optional else None
            
        except Exception as e:
            logger.error(f"OpenWRT Call Exception ({object}.{method}): {e}")
            return [] if optional else None

    def get_dhcp_leases(self):
        """Get DHCP leases using luci-rpc.getDHCPLeases"""
        res = self._call("luci-rpc", "getDHCPLeases", optional=True)
        
        leases = []
        if isinstance(res, dict) and "dhcp_leases" in res:
            for item in res["dhcp_leases"]:
                leases.append({
                    "ip": item.get("ipaddr"),
                    "mac": item.get("macaddr"),
                    "hostname": item.get("hostname", "*"),
                    "expires": item.get("expires", 0)
                })
        return leases

    def get_wireless_devices(self):
        """Get wireless associations using luci-rpc.getWirelessDevices"""
        res = self._call("luci-rpc", "getWirelessDevices", optional=True)
        
        associations = {}
        if isinstance(res, dict):
            for interface, data in res.items():
                if not isinstance(data, dict): continue
                
                # Infer band from frequency (MHz or GHz)
                raw_freq = data.get("frequency", "")
                band = "Unknown"
                try:
                    freq_val = float(str(raw_freq).lower().replace("ghz", "").replace("mhz", "").strip())
                    if 2400 <= freq_val <= 2500 or 2.3 <= freq_val <= 2.6:
                        band = "2.4GHz"
                    elif 5000 <= freq_val <= 5900 or 4.9 <= freq_val <= 5.9:
                        band = "5GHz"
                    elif 5925 <= freq_val <= 7125 or 5.925 <= freq_val <= 7.2:
                        band = "6GHz"
                except (ValueError, TypeError):
                    freq_s = str(raw_freq).lower()
                    if "2.4" in freq_s:
                        band = "2.4GHz"
                    elif "6" in freq_s:
                        band = "6GHz"
                    elif "5" in freq_s:
                        band = "5GHz"
                ssid = data.get("ssid", "Unknown")
                
                assoc_list = data.get("associations", [])
                for assoc in assoc_list:
                    mac = assoc.get("mac", "").lower()
                    if mac:
                        associations[mac] = {
                            "rssi": assoc.get("signal"),
                            "noise": assoc.get("noise"),
                            "rx_rate": assoc.get("rx_rate"),
                            "tx_rate": assoc.get("tx_rate"),
                            "band": band,
                            "ssid": ssid,
                            "interface": interface
                        }
        return associations

    def get_traffic_stats(self):
        """Get traffic data and calculate deltas using /usr/sbin/nlbw"""
        stats = {}
        
        res = self._call("file", "exec", {
            "command": "/usr/sbin/nlbw", 
            "params": ["-c", "json", "-g", "mac,fam", "-o", "conn"]
        }, optional=True)
        
        if isinstance(res, dict) and "stdout" in res:
            try:
                data = json.loads(res["stdout"])
                rows = data.get("data", [])
                for row in rows:
                    if len(row) >= 6: 
                        mac = row[1].lower()
                        if not mac or mac == "00:00:00:00:00:00": continue
                        
                        rx = int(row[3]) 
                        tx = int(row[5]) 
                        
                        if mac not in stats:
                            stats[mac] = {"down": 0, "up": 0}
                        stats[mac]["down"] += rx
                        stats[mac]["up"] += tx
            except Exception as e:
                logger.error(f"Failed to calculate traffic stats: {e}")

        traffic_data = self._calculate_deltas(stats)
        return traffic_data

    def drain_flow_collector(self):
        """Drain aggregated DESTROY flows from router-side ``iploom-flowd`` if installed.

        Returns ``(is_active: bool, flows: list[(client_ip, remote_ip, rx, tx)])``.
        """
        from app.services.conntrack_usage import parse_drained_flows
        marker = "__IPLOOM_FLOWD_ACTIVE__"
        res = self._call("file", "exec", {
            "command": "/bin/sh",
            "params": ["-c", f"[ -x /usr/bin/iploom-flow-drain ] && /etc/init.d/iploom-flowd running >/dev/null 2>&1 && echo {marker} && /usr/bin/iploom-flow-drain"]
        }, optional=True)
        if isinstance(res, dict):
            stdout = res.get("stdout") or ""
            if marker in stdout:
                body = stdout.replace(marker, "", 1).strip()
                try:
                    return True, parse_drained_flows(body)
                except Exception as e:
                    logger.debug(f"Failed to parse drained flows: {e}")
                    return True, []
        return False, []

    def get_conntrack_flows(self):
        """Fetch active conntrack flows with byte counters via ubus (optional, never breaks sync)."""
        from app.services.conntrack_usage import parse_conntrack_output
        res = self._call("file", "exec", {
            "command": "/usr/sbin/conntrack",
            "params": ["-L"]
        }, optional=True)
        if isinstance(res, dict) and res.get("stdout"):
            try:
                return parse_conntrack_output(res["stdout"])
            except Exception as e:
                logger.debug(f"Failed to parse conntrack output: {e}")
        return []

    def get_arp_table(self):
        """Retrieve local ARP table from the OpenWRT router using getHostHints."""
        logger.info("OpenWRT: Fetching ARP table via getHostHints...")
        res = self._call("luci-rpc", "getHostHints", optional=True)
        
        from app.services.devices import pick_lan_ipv4
        arp_entries = {}
        if isinstance(res, dict):
            for mac, info in res.items():
                if not isinstance(info, dict):
                    continue
                ipaddrs = info.get("ipaddrs")
                ip = pick_lan_ipv4(ipaddrs) if isinstance(ipaddrs, list) else None
                mac_lower = mac.lower()
                if ip and mac_lower and mac_lower != "00:00:00:00:00:00" and len(mac_lower) == 17:
                    arp_entries[ip] = mac_lower
        
        logger.info(f"OpenWRT: Found {len(arp_entries)} entries in ARP table via getHostHints.")
        return arp_entries

    def _calculate_deltas(self, current_stats):
        """Calculates usage since last sync using an atomic cache file alongside the DB."""
        from pathlib import Path
        from app.core.config import get_settings

        cache_path = Path(get_settings().db_path).parent / "openwrt_stats.json"
        prev_stats = {}
        
        if cache_path.exists():
            try:
                prev_stats = json.loads(cache_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        
        deltas = {}
        for mac, curr in current_stats.items():
            if mac not in prev_stats:
                deltas[mac] = {"down": 0, "up": 0}
                continue

            prev = prev_stats[mac]
            
            # Handle restart (curr < prev): assume curr is all new traffic (reset)
            down_delta = curr["down"] - prev["down"] if curr["down"] >= prev["down"] else curr["down"]
            up_delta = curr["up"] - prev["up"] if curr["up"] >= prev["up"] else curr["up"]
            
            deltas[mac] = {"down": down_delta, "up": up_delta}
        
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = cache_path.with_suffix(".json.tmp")
            tmp_path.write_text(json.dumps(current_stats), encoding="utf-8")
            os.replace(tmp_path, cache_path)
        except Exception as e:
            logger.warning(f"OpenWRT: failed to persist delta cache: {e}")
             
        return {"deltas": deltas, "totals": current_stats}

    def sync(self, force: bool = False):
        """Pull data and update DB: DHCP Leases = Dynamic, Others = Static"""



        logger.info("Starting OpenWRT Sync...")
        log_task_event(
            task_type="openwrt_sync", 
            event_type="started", 
            message="Starting OpenWRT sync", 
            target="openwrt"
        )
        
        start_time = time.time()

        try:
            self.login()
            
            # Fetch integration config to see if wireless query should be skipped
            is_ap = True
            conn_temp = get_connection()
            try:
                row = conn_temp.execute("SELECT config FROM integrations WHERE name = 'openwrt'").fetchone()
                if row:
                    try:
                        integration_conf = json.loads(row[0])
                        is_ap = integration_conf.get("is_access_point", True)
                    except:
                        pass
            finally:
                conn_temp.close()
            
            leases = self.get_dhcp_leases()
            static_leases = self.get_static_leases()
            wireless_assoc = self.get_wireless_devices() if is_ap else {}
            traffic_data = self.get_traffic_stats()
            traffic_deltas = traffic_data["deltas"]
            traffic_totals = traffic_data["totals"]
            try:
                from app.services.conntrack_usage import record_conntrack_flows, record_drained_flows
                flowd_active, drained_flows = self.drain_flow_collector()
                if flowd_active:
                    if drained_flows:
                        ct_stats = record_drained_flows(drained_flows)
                        logger.debug(
                            f"OpenWRT flowd: {ct_stats['flows']} pairs, "
                            f"{ct_stats['mapped_bytes']} mapped bytes, {ct_stats['unmapped_bytes']} unmapped bytes"
                        )
                else:
                    ct_flows = self.get_conntrack_flows()
                    if ct_flows:
                        ct_stats = record_conntrack_flows(ct_flows)
                        logger.debug(
                            f"OpenWRT conntrack: {ct_stats['flows']} flows, "
                            f"{ct_stats['mapped_bytes']} mapped bytes, {ct_stats['unmapped_bytes']} unmapped bytes"
                        )
            except Exception as ct_err:
                logger.debug(f"OpenWRT conntrack sync skipped: {ct_err}")
            arp_map = self.get_arp_table()
            
            with get_db_lock():
                conn = get_connection()
                try:
                    updated_count = 0
                
                    # 1. Build a map of current DHCP leases
                    dhcp_map = {} # mac -> lease
                    for l in leases:
                        if l.get("mac"):
                            dhcp_map[l["mac"].lower()] = l

                    # Add ARP entries to our DHCP map for static devices
                    for ip, mac in arp_map.items():
                        mac_lower = mac.lower()
                        if mac_lower not in dhcp_map:
                            dhcp_map[mac_lower] = {
                                "ip": ip,
                                "mac": mac_lower,
                                "hostname": None,
                                "expires": 0
                            }

                    # 2. Get set of ALL MACs involved (Traffic + DHCP + Wireless)
                    all_macs = set(dhcp_map.keys())
                    all_macs.update(traffic_totals.keys())
                    all_macs.update(wireless_assoc.keys())

                    # Resolve OpenWrt router's device_id for wireless upstream auto-hubbing
                    router_device_id = None
                    router_host = (urlparse(self.base_url).hostname or "").strip()
                    if router_host:
                        r_row = conn.execute(
                            "SELECT id FROM devices WHERE ip = ? OR LOWER(name) = ? OR LOWER(display_name) = ? LIMIT 1",
                            [router_host, router_host.lower(), router_host.lower()],
                        ).fetchone()
                        if r_row:
                            router_device_id = r_row[0]
                    if not router_device_id:
                        gw_row = conn.execute(
                            "SELECT id FROM devices WHERE ip LIKE '%.1' ORDER BY ip LIMIT 1"
                        ).fetchone()
                        if gw_row:
                            router_device_id = gw_row[0]

                    # Pre-fetch devices actively claimed by Deco (within 45-minute freshness TTL)
                    deco_cutoff = utc_now().replace(tzinfo=None) - timedelta(minutes=45)
                    fresh_deco_ids = {
                        r[0]
                        for r in conn.execute(
                            """
                            SELECT device_id FROM device_discovery_sources
                            WHERE source = 'deco' AND status = 'online' AND last_seen >= ?
                            """,
                            [deco_cutoff],
                        ).fetchall()
                    }

                    from app.services.devices import recalculate_device_status, set_device_upstream

                    for mac in all_macs:
                        mac = mac.lower()
                        lease = dhcp_map.get(mac)
                    
                        t_delta = traffic_deltas.get(mac, {"down": 0, "up": 0})
                        t_total = traffic_totals.get(mac, {"down": 0, "up": 0})
                    
                        # Skip if no useful data (no lease, no traffic, and not wirelessly associated)
                        if not lease and t_total["down"] == 0 and t_total["up"] == 0 and mac not in wireless_assoc:
                            continue

                        row = conn.execute("SELECT id, name, display_name, icon, attributes, ip, ip_type, mac FROM devices WHERE LOWER(mac) = ?", [mac]).fetchone()
                        if not row:
                            row = conn.execute("SELECT id, name, display_name, icon, attributes, ip, ip_type, mac FROM devices WHERE id = ?", [mac]).fetchone()
                    
                        # Fallback: only match by IP if the existing device has no MAC (prevents DHCP reuse hijacking)
                        if not row and lease and lease.get("ip"):
                            row = conn.execute("SELECT id, name, display_name, icon, attributes, ip, ip_type, mac FROM devices WHERE ip = ? AND (mac IS NULL OR TRIM(mac) = '')", [lease["ip"]]).fetchone()

                        if not row:
                            continue
                    
                        target_id = row[0]
                        existing_name = row[1]
                        existing_icon = row[3]
                        try:
                            attrs = json.loads(row[4]) if row[4] else {}
                        except:
                            attrs = {}
                        existing_ip = row[5]
                        existing_ip_type = row[6]
                        existing_mac = row[7]

                        # Determine IP and IP Type
                        if mac in static_leases:
                            ip_type = "reserved"
                            ip = lease["ip"] if lease else static_leases[mac]["ip"]
                            hostname = static_leases[mac].get("name") or (lease["hostname"] if lease else None)
                        elif lease and lease.get("expires", 0) > 0:
                            ip = lease["ip"]
                            ip_type = "dynamic"
                            hostname = lease["hostname"] if lease["hostname"] and lease["hostname"] != "*" else None
                            attrs["dhcp_expires"] = lease["expires"]
                            if hostname: attrs["dhcp_hostname"] = hostname
                        else:
                            # Static / No Lease - use existing DB info if it's already set to a valid state
                            ip = lease["ip"] if lease else existing_ip
                            ip_type = existing_ip_type if existing_ip_type in ("static", "dynamic", "reserved") else "static"
                            hostname = lease["hostname"] if lease else None

                        # Use lease hostname if available
                        name = existing_name or hostname or f"Device-{mac[-5:]}"
                    
                        attrs["last_sync"] = "openwrt"
                    
                        # Add Wireless Details
                        wlan = wireless_assoc.get(mac)
                        if wlan:
                            attrs["wlan_rssi"] = wlan["rssi"]
                            attrs["wlan_band"] = wlan["band"]
                            attrs["wlan_ssid"] = wlan["ssid"]
                            attrs["wlan_rx_rate"] = wlan["rx_rate"]
                            attrs["wlan_tx_rate"] = wlan["tx_rate"]
                            attrs["connection_type"] = "wireless"
                        else:
                            # Clean up active wireless link stats when not associated
                            attrs.pop("wlan_rssi", None)
                            attrs.pop("wlan_band", None)
                            attrs.pop("wlan_ssid", None)
                            attrs.pop("wlan_rx_rate", None)
                            attrs.pop("wlan_tx_rate", None)
                        
                            # Smart preservation and intrinsic classification fallbacks
                            existing_conn_type = attrs.get("connection_type")
                            display_name = row[2] if row else None
                        
                            intrinsically_wireless = False
                            combined_str = f"{mac} {hostname or ''} {name or ''} {display_name or ''}".lower()
                            wireless_kws = [
                                "wiz", "bulb", "tasmota", "esphome", "esp32", "esp8266", "shelly", "sonoff",
                                "smart", "plug", "camera", "phone", "tablet", "mobile", "deco", "motion",
                                "android", "iphone", "ipad",
                                "galaxy", "pixel", "oneplus", "xiaomi", "huawei", "television", "smarttv"
                            ]
                            if any(kw in combined_str for kw in wireless_kws):
                                intrinsically_wireless = True
                            
                            if existing_conn_type == "wireless" or intrinsically_wireless:
                                attrs["connection_type"] = "wireless"
                            elif lease:
                                attrs["connection_type"] = "wired"
                    
                        # Insert into history (Always record traffic if available)
                        if t_total["down"] > 0 or t_total["up"] > 0:
                            import uuid
                            hist_id = str(uuid.uuid4())
                            try:
                                conn.execute("""
                                    INSERT INTO device_traffic_history 
                                    (id, device_id, rx_bytes, tx_bytes, down_rate, up_rate) 
                                    VALUES (?, ?, ?, ?, ?, ?)
                                """, [hist_id, target_id, t_total["down"], t_total["up"], t_delta["down"], t_delta["up"]])
                            
                                # Increment Quota Usage if defined
                                delta_total = t_delta["down"] + t_delta["up"]
                                if delta_total > 0:
                                    conn.execute("""
                                        UPDATE device_quotas 
                                        SET current_usage = current_usage + ? 
                                        WHERE device_id = ? AND enabled = TRUE
                                    """, [delta_total, target_id])
                            except Exception as e:
                                 logger.error(f"Failed to insert traffic history or update quota for {mac}: {e}")

                        # Update Device Table
                        if row:
                            from app.services.devices import choose_preferred_ip
                            safe_ip = choose_preferred_ip(existing_ip, ip)
                            try:
                                 conn.execute("""
                                    UPDATE devices SET
                                        mac = COALESCE(mac, ?),
                                        ip = COALESCE(?, ip),
                                        ip_type = ?
                                    WHERE id = ?
                                """, [mac, safe_ip, ip_type, target_id])
                             
                                 conn.execute("""
                                     INSERT OR REPLACE INTO device_discovery_sources (device_id, source, last_seen, status, attributes)
                                     VALUES (?, 'openwrt', ?, 'online', ?)
                                 """, [target_id, utc_now(), json.dumps(attrs)])

                                 if wlan and router_device_id and target_id not in fresh_deco_ids:
                                     wlan_band = wlan.get("band")
                                     if wlan_band == "Unknown":
                                         wlan_band = None
                                     wlan_rssi = wlan.get("rssi")
                                     try:
                                         wlan_rssi = int(wlan_rssi) if wlan_rssi is not None else None
                                     except (ValueError, TypeError):
                                         wlan_rssi = None
                                     set_device_upstream(
                                         conn,
                                         target_id,
                                         router_device_id,
                                         connection_type="wireless",
                                         band=wlan_band,
                                         rssi=wlan_rssi,
                                         source="openwrt",
                                     )
                             
                                 recalculate_device_status(conn, target_id)
                             
                                 updated_count += 1
                            except Exception as e:
                                logger.error(f"Failed to update device {mac}: {e}")
                
                    commit(conn)
                    logger.info(f"OpenWRT Sync complete: {updated_count} devices processed.")
                
                finally:
                    conn.close()
            
            # Update last_sync and last_run in DB
            try:
                # Read current config from DB
                conn_main = get_connection()
                try:
                    row = conn_main.execute("SELECT config FROM integrations WHERE name = 'openwrt'").fetchone()
                    if row:
                        current_config = json.loads(row[0])
                        current_config["last_sync"] = utc_now().isoformat()
                        current_config["last_run"] = utc_now().isoformat()
                        conn_main.execute("UPDATE integrations SET config = ? WHERE name = 'openwrt'", [json.dumps(current_config)])
                        commit(conn_main)
                finally:
                    conn_main.close()
            except Exception as e:
                logger.error(f"Failed to update OpenWRT timestamps in DB: {e}")

            duration = int((time.time() - start_time) * 1000)
            logger.info(f"OpenWRT Sync complete: {len(leases)} leases processed.")
            
            log_task_event(
                task_type="openwrt_sync", 
                event_type="completed", 
                message=f"OpenWRT sync completed. Processed {len(leases)} leases.", 
                target="openwrt",
                duration_ms=duration,
                details={"leases_count": len(leases), "updated_devices": updated_count}
            )
            
            return True
                
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout, ConnectionError) as e:
            duration = int((time.time() - start_time) * 1000)
            logger.warning(f"OpenWRT host unreachable ({self.base_url}): {e}")
            log_task_event(
                task_type="openwrt_sync",
                event_type="failed",
                message=f"OpenWRT unreachable ({self.base_url}): {e}",
                target="openwrt",
                duration_ms=duration,
                level="WARNING",
            )
            return False
        except Exception as e:
            logger.error(f"OpenWRT Sync Failed: {e}", exc_info=True)
            
            log_task_event(
                task_type="openwrt_sync", 
                event_type="failed", 
                message=f"OpenWRT sync failed: {str(e)}", 
                target="openwrt",
                level="ERROR",
                details={"error": str(e)}
            )
            
            raise e
        finally:
            try:
                self.session.close()
            except Exception:
                pass

    def block_device(self, mac: str):
        """Block a device by MAC address using OpenWrt firewall (uci)."""
        import ipaddress
        if not mac or not re.match(r"^([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}$", mac):
            raise ValueError(f"Invalid MAC address: {mac!r}")
        logger.info(f"OpenWRT: Blocking device {mac}")
        mac = mac.lower()
        sanitized_mac = mac.replace(':', '')
        rule_name = f"block_{sanitized_mac}"
        
        # Create the section if it doesn't exist
        self._call("uci", "add", {
            "config": "firewall",
            "type": "rule",
            "name": rule_name
        }, optional=True)
        
        # Update the named firewall rule section
        # Using DROP and ensuring both IPv4/IPv6 coverage
        self._call("uci", "set", {
            "config": "firewall",
            "type": "rule",
            "section": rule_name,
            "values": {
                "name": f"IPLoom_Block_{sanitized_mac}",
                "src": "lan",
                "dest": "wan",
                "src_mac": mac,
                "target": "DROP",
                "enabled": "1"
            }
        }, optional=False)
        
        # Commit the changes
        self._call("uci", "commit", {"config": "firewall"}, optional=False)
        
        # Move rule to top of the list to ensure it overrides 'Allow Established' logic
        self._call("file", "exec", {
            "command": "/sbin/uci",
            "params": ["reorder", f"firewall.{rule_name}=0"]
        }, optional=True)
        self._call("uci", "commit", {"config": "firewall"}, optional=True)

        # Reload firewall for immediate effect on new connections
        # We use reload instead of apply to be more aggressive with ruleset rebuild
        self._call("file", "exec", {
            "command": "/etc/init.d/firewall",
            "params": ["reload"]
        }, optional=True)

        # CRITICAL: Flush established connections for this device
        # Otherwise streaming/existing sessions continue until timeout
        try:
            leases = self.get_dhcp_leases()
            ip = next((l["ip"] for l in leases if l["mac"].lower() == mac.lower()), None)
            if ip:
                ipaddress.ip_address(ip)
                logger.info(f"OpenWRT: Flushing conntrack for IP {ip}")
                # Clear all states where this IP is source or destination
                self._call("file", "exec", {
                    "command": "/usr/sbin/conntrack",
                    "params": ["-D", "-s", ip]
                }, optional=True)
                self._call("file", "exec", {
                    "command": "/usr/sbin/conntrack",
                    "params": ["-D", "-d", ip]
                }, optional=True)
        except Exception as e:
            logger.warning(f"Could not flush conntrack for {mac}: {e}")
        
        return True

    def unblock_device(self, mac: str):
        """Unblock a device by MAC address using OpenWrt firewall (uci)."""
        if not mac or not re.match(r"^([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}$", mac):
            raise ValueError(f"Invalid MAC address: {mac!r}")
        logger.info(f"OpenWRT: Unblocking device {mac}")
        mac = mac.lower()
        sanitized_mac = mac.replace(':', '')
        rule_name = f"block_{sanitized_mac}"
        
        # Delete the section
        res = self._call("uci", "delete", {
            "config": "firewall",
            "section": rule_name
        }, optional=True)
        
        # Commit the changes
        self._call("uci", "commit", {"config": "firewall"}, optional=True)
        
        # Reload firewall
        self._call("file", "exec", {
            "command": "/etc/init.d/firewall",
            "params": ["reload"]
        }, optional=True)
        
        return res

    def _get_uci_firewall_sections(self, section_type: str):
        """Return raw list of OpenWrt UCI firewall sections of `section_type` ('redirect' or 'rule')."""
        res = self._call("uci", "get", {"config": "firewall", "type": section_type}, optional=True)
        if isinstance(res, dict) and isinstance(res.get("values"), dict):
            return list(res["values"].values())
        return []

    def get_port_forwards(self):
        """Fetch configured WAN→LAN DNAT port forwards (`uci firewall redirect`)."""
        return self._get_uci_firewall_sections("redirect")

    def get_firewall_rules(self):
        """Fetch configured firewall rules (`uci firewall rule`)."""
        return self._get_uci_firewall_sections("rule")

    def get_static_leases(self):
        """Get configured static leases from UCI dhcp config"""
        res = self._call("file", "exec", {
            "command": "/sbin/uci",
            "params": ["show", "dhcp"]
        }, optional=True)
        
        leases = {}
        if isinstance(res, dict) and "stdout" in res:
            import re
            lines = res["stdout"].splitlines()
            sections = {}
            for line in lines:
                m = re.match(r"dhcp\.([^.]+)\.([^=]+)='?([^']+)'?", line)
                if m:
                    sec_name, option, value = m.groups()
                    if sec_name not in sections:
                        sections[sec_name] = {}
                    sections[sec_name][option] = value
                else:
                    m2 = re.match(r"dhcp\.([^=]+)=host", line)
                    if m2:
                        sec_name = m2.group(1)
                        if sec_name not in sections:
                            sections[sec_name] = {}
                            
            for sec_name, opts in sections.items():
                mac = opts.get("mac")
                ip = opts.get("ip")
                if mac and ip:
                    leases[mac.lower()] = {
                        "ip": ip,
                        "name": opts.get("name"),
                        "section": sec_name
                    }
        return leases

    def _delete_host_sections_for_mac(self, mac: str):
        """Delete only UCI dhcp host sections matching a MAC (reverse order avoids @host[i] index shift)."""
        cmd = (
            f"for sec in $(uci show dhcp 2>/dev/null | grep '=host$' | cut -d. -f2 | cut -d= -f1 | sed '1!G;h;$!d'); do "
            f"if uci get dhcp.$sec.mac 2>/dev/null | grep -iq '{mac}'; then uci delete dhcp.$sec; fi; "
            f"done"
        )
        res = self._call("file", "exec", {"command": "/bin/sh", "params": ["-c", cmd]}, optional=False)
        if isinstance(res, dict) and res.get("code", 0) != 0:
            raise RuntimeError(f"Failed to delete existing DHCP lease: {res.get('stderr') or res.get('code')}")

    def _reload_dnsmasq(self):
        """Reload dnsmasq via /bin/sh so drop-in ACLs covering /bin/sh always succeed."""
        res = self._call("file", "exec", {
            "command": "/bin/sh",
            "params": ["-c", "/etc/init.d/dnsmasq reload"]
        }, optional=False)
        if isinstance(res, dict) and res.get("code", 0) != 0:
            raise RuntimeError(f"Failed to reload dnsmasq: {res.get('stderr') or res.get('code')}")

    def get_lan_network(self) -> dict:
        """Fetch LAN IPv4 address & prefix via ubus network.interface.lan.status."""
        res = self._call("network.interface.lan", "status", optional=True)
        if not isinstance(res, dict):
            return {}
        ipv4_addrs = res.get("ipv4-address") or []
        if ipv4_addrs and isinstance(ipv4_addrs[0], dict):
            addr = ipv4_addrs[0].get("address")
            mask = ipv4_addrs[0].get("mask")
            if addr and isinstance(mask, int):
                return {"ip": addr, "mask": mask, "cidr": f"{addr}/{mask}"}
        return {}

    def reserve_ip(self, mac: str, ip: str, hostname: str = None, allow_replace: bool = True, leasetime: str = None):
        """Add or update a static DHCP lease for a MAC address on OpenWrt."""
        import re, ipaddress
        if not mac or not re.match(r"^([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}$", mac):
            raise ValueError("Invalid MAC address")
        ipaddress.ip_address(ip)
        logger.info(f"OpenWRT: Reserving IP {ip} for MAC {mac}")
        mac = mac.lower()
        if hostname:
            hostname = sanitize_hostname(hostname)
        if not hostname:
            hostname = f"device-{mac.replace(':', '')[-4:]}"
        
        # 1. Fetch existing static leases and validate
        existing_leases = self.get_static_leases()
        
        # Validation 1: IP address conflict with another device
        for existing_mac, lease in existing_leases.items():
            if existing_mac != mac and lease["ip"] == ip:
                raise ValueError(f"IP address {ip} is already reserved for another device ({existing_mac}).")
                
        # Validation 2: MAC address already has a reservation
        if mac in existing_leases:
            existing_lease = existing_leases[mac]
            if existing_lease["ip"] != ip and not allow_replace:
                raise ValueError(f"This device already has a static IP reservation for {existing_lease['ip']}. Please release/unreserve it first.")

        sanitized_mac = mac.replace(':', '')
        section_name = f"lease_{sanitized_mac}"
        
        # 2. Clean up any existing host sections matching the MAC
        self._delete_host_sections_for_mac(mac)
        
        # 3. Create the named host section
        self._call("uci", "add", {
            "config": "dhcp",
            "type": "host",
            "name": section_name
        }, optional=True)
        
        values = {
            "name": hostname,
            "mac": mac,
            "ip": ip
        }
        if leasetime:
            lt = str(leasetime).strip()
            if not re.fullmatch(r"(infinite|\d+[smhdw]?)", lt):
                raise ValueError("Invalid lease time (use e.g. '12h', '1d', or 'infinite').")
            values["leasetime"] = lt

        # 4. Update the named host section values
        self._call("uci", "set", {
            "config": "dhcp",
            "type": "host",
            "section": section_name,
            "values": values
        }, optional=False)
        
        # 5. Commit the changes
        self._call("uci", "commit", {"config": "dhcp"}, optional=False)
        
        # 6. Reload dnsmasq for immediate effect
        self._reload_dnsmasq()
        
        return True

    def unreserve_ip(self, mac: str):
        """Remove any static DHCP host leases for a MAC address on OpenWrt."""
        import re
        if not mac or not re.match(r"^([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}$", mac):
            raise ValueError("Invalid MAC address")
        logger.info(f"OpenWRT: Removing IP reservation for MAC {mac}")
        mac = mac.lower()
        
        # 1. Clean up only host sections matching the MAC
        self._delete_host_sections_for_mac(mac)
        
        # 2. Commit the changes
        self._call("uci", "commit", {"config": "dhcp"}, optional=False)
        
        # 3. Reload dnsmasq
        self._reload_dnsmasq()
        
        return True

    def get_system_info(self) -> dict:
        """Fetch router CPU load, memory, and uptime via ubus system.info."""
        res = self._call("system", "info", optional=True)
        if not isinstance(res, dict):
            return {}
        mem = res.get("memory") or {}
        load = res.get("load") or []
        return {
            "uptime_seconds": res.get("uptime"),
            "load_1m": round(load[0] / 65536.0, 2) if len(load) >= 1 else None,
            "load_5m": round(load[1] / 65536.0, 2) if len(load) >= 2 else None,
            "load_15m": round(load[2] / 65536.0, 2) if len(load) >= 3 else None,
            "memory_total": mem.get("total"),
            "memory_free": mem.get("free"),
            "memory_available": mem.get("available"),
        }

    def get_wan_status(self) -> dict:
        """Fetch WAN interface status & IPv4 via ubus network.interface.wan.status."""
        res = self._call("network.interface.wan", "status", optional=True)
        if not isinstance(res, dict):
            return {}
        ipv4_addrs = res.get("ipv4-address") or []
        wan_ip = ipv4_addrs[0].get("address") if ipv4_addrs and isinstance(ipv4_addrs[0], dict) else None
        return {
            "up": bool(res.get("up", False)),
            "uptime_seconds": res.get("uptime"),
            "device": res.get("l3_device") or res.get("device"),
            "proto": res.get("proto"),
            "ipv4": wan_ip,
            "dns_servers": res.get("dns-server") or [],
        }



