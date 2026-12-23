import json
import logging
import ipaddress
import httpx
import re
import asyncio
import threading
from datetime import datetime, timezone, timedelta
from app.core.date_utils import now as utc_now
from uuid import uuid4
from typing import Optional, List, Dict, Any

from app.core.db import get_connection
from app.services.mqtt import publish_device_online, publish_device_offline
from app.core.task_logger import log_task_event

logger = logging.getLogger(__name__)

_CGNAT_NET = ipaddress.IPv4Network("100.64.0.0/10")


def is_lan_ipv4(ip: Optional[str]) -> bool:
    """Return True if `ip` is a routable RFC1918 LAN IPv4 (excludes Tailscale CGNAT, link-local, loopback, 0.0.0.0)."""
    if not ip or not isinstance(ip, str):
        return False
    try:
        addr = ipaddress.IPv4Address(ip.strip())
        return (
            addr.is_private
            and not addr.is_loopback
            and not addr.is_link_local
            and not addr.is_unspecified
            and addr not in _CGNAT_NET
        )
    except ValueError:
        return False


def is_non_lan_overlay_ip(ip: Optional[str]) -> bool:
    """Return True if `ip` is Tailscale/CGNAT (100.64.0.0/10), link-local, loopback, or 0.0.0.0."""
    if not ip or not isinstance(ip, str):
        return False
    try:
        addr = ipaddress.IPv4Address(ip.strip())
        return (
            addr in _CGNAT_NET
            or addr.is_link_local
            or addr.is_loopback
            or addr.is_unspecified
        )
    except ValueError:
        return False


def choose_preferred_ip(current_ip: Optional[str], new_ip: Optional[str]) -> Optional[str]:
    """Never overwrite an existing RFC1918 LAN IP with a Tailscale/CGNAT, link-local, or 0.0.0.0 IP."""
    new_clean = (new_ip or "").strip() or None
    cur_clean = (current_ip or "").strip() or None
    if not new_clean:
        return cur_clean
    if cur_clean and is_lan_ipv4(cur_clean) and is_non_lan_overlay_ip(new_clean):
        return cur_clean
    return new_clean


def pick_lan_ipv4(ips: List[str]) -> Optional[str]:
    """Pick the first RFC1918 LAN IPv4 from a candidate list, skipping Tailscale/CGNAT and link-local."""
    for candidate in ips or []:
        if is_lan_ipv4(candidate):
            return candidate.strip()
    for candidate in ips or []:
        if isinstance(candidate, str) and candidate.strip() and not is_non_lan_overlay_ip(candidate):
            return candidate.strip()
    return None

# Standard columns for device SELECTs
DEVICE_COLUMNS = """
    d.id, d.ip, d.mac, d.name, d.display_name, d.device_type, d.first_seen, d.last_seen, 
    d.vendor, d.icon, d.status, d.ip_type, d.open_ports, d.attributes, d.is_trusted, 
    d.brand, d.brand_icon, d.parent_id, d.is_blocked, d.has_schedule, d.is_manual_block, 
    d.is_scheduled_block, d.is_quota_exceeded, d.is_manual_unblock,
    q.limit_bytes, q.current_usage, q.enabled as quota_enabled,
    d.notes, d.tags, d.group_id
"""

def get_base_query():
    return f"SELECT {DEVICE_COLUMNS} FROM devices d LEFT JOIN device_quotas q ON d.id = q.device_id"

def row_to_dict(row, conn=None):
    if not row: return None
    attributes = json.loads(row[13]) if row[13] and isinstance(row[13], str) else (row[13] if row[13] else {})
    if conn and row[0]:
        try:
            src_rows = conn.execute("SELECT attributes FROM device_discovery_sources WHERE device_id = ? ORDER BY last_seen ASC", [row[0]]).fetchall()
            for s in src_rows:
                if s[0]:
                    try:
                        s_attrs = json.loads(s[0]) if isinstance(s[0], str) else (s[0] if s[0] else {})
                        attributes.update(s_attrs)
                    except Exception as e:
                        pass
        except Exception as e:
            pass
            
    d = {
        "id": row[0],
        "ip": row[1],
        "mac": row[2],
        "name": row[3],
        "display_name": row[4],
        "device_type": row[5],
        "first_seen": row[6],
        "last_seen": row[7],
        "vendor": row[8],
        "icon": row[9],
        "status": row[10],
        "ip_type": row[11],
        "open_ports": json.loads(row[12]) if row[12] and isinstance(row[12], str) else (row[12] if row[12] else []),
        "attributes": attributes,
        "is_trusted": bool(row[14])
    }
    if len(row) > 15: d["brand"] = row[15]
    if len(row) > 16: d["brand_icon"] = row[16]
    if len(row) > 17: d["parent_id"] = row[17]
    if len(row) > 18: d["is_blocked"] = bool(row[18])
    if len(row) > 19: d["has_schedule"] = bool(row[19])
    if len(row) > 20: d["is_manual_block"] = bool(row[20])
    if len(row) > 21: d["is_scheduled_block"] = bool(row[21])
    if len(row) > 22: d["is_quota_exceeded"] = bool(row[22])
    if len(row) > 23: d["is_manual_unblock"] = bool(row[23])
    
    # Quota joined columns
    if len(row) > 24:
        d["quota"] = {
            "limit_bytes": row[24],
            "current_usage": row[25],
            "enabled": bool(row[26])
        } if row[24] is not None else None
    if len(row) > 27: d["notes"] = row[27]
    if len(row) > 28:
        raw_tags = row[28]
        try:
            d["tags"] = json.loads(raw_tags) if isinstance(raw_tags, str) else (raw_tags or [])
        except Exception:
            d["tags"] = []
    if len(row) > 29: d["group_id"] = row[29]
        
    return d

async def upsert_device_from_scan(
    ip: str,
    mac: Optional[str],
    hostname: Optional[str],
    ports: List[Dict[str, Any]],
) -> str:
    """Wrapper for backward compatibility, uses batch_upsert for safety."""
    res = await batch_upsert_devices([{"ip": ip, "mac": mac, "hostname": hostname, "ports": ports}])
    return res[0] if res else ""

async def batch_upsert_devices(devices_data: List[Dict[str, Any]]) -> List[str]:
    """
    Upserts multiple devices in a single database transaction.
    Greatly reduces DuckDB 'Database is locked' issues.
    """
    if not devices_data:
        return []

    def _sync_batch_upsert_inner():
        conn = get_connection()
        try:
            now = utc_now()
            upserted_ids = []
            new_devices_to_enrich = [] # (id, mac)
            online_notifications = [] # device_info dicts
            
            new_count = 0
            recovered_count = 0
            last_new_device = None
            last_recovered_device = None
            new_alert_devices = []
            watched_recovered_devices = []

            from app.services.classification import classify_device, get_vendor_locally

            for data in devices_data:
                ip = data["ip"]
                mac = data.get("mac")
                
                # Format and clean MAC: treat "unknown"/empty as None (NULL)
                if mac:
                    mac = format_mac(mac)
                    if not mac or mac.lower() in ("unknown", "n/a", "none"):
                        mac = None
                        
                hostname = data.get("hostname")
                ports = data.get("ports", [])
                
                device_id = None
                existing_device = None
                
                # Match by canonical MAC first; only fall back to MAC-less rows by IP (ADR-010)
                if mac:
                    existing_device = conn.execute(
                        f"{get_base_query()} WHERE LOWER(d.mac) = ?", 
                        [mac]
                    ).fetchone()
                    if not existing_device:
                        existing_device = conn.execute(
                            f"{get_base_query()} WHERE d.ip = ? AND (d.mac IS NULL OR TRIM(d.mac) = '')", 
                            [ip]
                        ).fetchone()
                else:
                    existing_device = conn.execute(
                        f"{get_base_query()} WHERE d.ip = ? AND (d.mac IS NULL OR TRIM(d.mac) = '')", 
                        [ip]
                    ).fetchone()

                is_new = False
                old_status = 'unknown'
                
                port_numbers = [p["port"] for p in ports]
                classification = classify_device(hostname, None, port_numbers, page_title=data.get("page_title"))
                guessed_type = classification["type"]
                guessed_icon = classification["icon"]
                guessed_brand = classification.get("brand")
                guessed_brand_icon = classification.get("brand_icon")

                if existing_device:
                    # Map the row without N+1 discovery_sources lookup
                    dev = row_to_dict(existing_device, None)
                    device_id = dev["id"]
                    is_trusted = dev["is_trusted"]
                    old_status = dev["status"]
                    effective_ip = choose_preferred_ip(dev.get("ip"), ip)
                    
                    if is_trusted:
                        # Only update telemetry/status for trusted devices
                        conn.execute(
                            "UPDATE devices SET last_seen = ?, ip = ?, mac = COALESCE(?, mac), open_ports = ?, status = 'online', missing_count = 0 WHERE id = ?",
                            [now, effective_ip, mac, json.dumps(ports), device_id]
                        )
                        final_name = dev["display_name"] or dev["name"]
                        final_type = dev["device_type"]
                        final_icon = dev["icon"]
                        final_brand = dev["brand"]
                        final_brand_icon = dev["brand_icon"]
                    else:
                        # Update metadata for non-trusted devices if we have better info
                        final_icon = dev["icon"] if (dev["icon"] and dev["icon"] != 'help-circle') else guessed_icon
                        final_type = dev["device_type"] if (dev["device_type"] and dev["device_type"] != 'unknown') else guessed_type
                        final_brand = dev["brand"] if dev["brand"] else guessed_brand
                        final_brand_icon = dev["brand_icon"] if dev["brand_icon"] else guessed_brand_icon
                        final_name = dev["name"] if dev["name"] else hostname
                        
                        conn.execute(
                            """
                            UPDATE devices
                            SET last_seen = ?,
                                ip = ?,
                                mac = COALESCE(?, mac),
                                name = ?,
                                device_type = ?,
                                icon = ?,
                                brand = ?,
                                brand_icon = ?,
                                open_ports = ?,
                                status = ?,
                                missing_count = 0
                            WHERE id = ?
                            """,
                            [now, effective_ip, mac, final_name, final_type, final_icon, final_brand, final_brand_icon, json.dumps(ports), 'online', device_id]
                        )
                else:
                    is_new = True
                    device_id = str(uuid4())
                    conn.execute(
                        """
                        INSERT INTO devices (id, ip, mac, name, display_name, device_type, icon, brand, brand_icon, ip_type, open_ports, first_seen, last_seen, attributes, status, missing_count)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'online', 0)
                        """,
                        [device_id, ip, mac, hostname, hostname or ip, guessed_type, guessed_icon, guessed_brand, guessed_brand_icon, data.get("ip_type"), json.dumps(ports), now, now, "{}"]
                    )

                # Record status change if needed
                if old_status != 'online':
                    conn.execute(
                        "INSERT INTO device_status_history (id, device_id, status, changed_at) VALUES (?, ?, ?, ?)",
                        [str(uuid4()), device_id, 'online', now]
                    )

                for p in ports:
                    p_proto = p.get("protocol", "tcp").lower()
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO device_ports (device_id, port, protocol, service, last_seen)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        [device_id, p["port"], p_proto, p["service"], now]
                    )

                all_ports_rows = conn.execute(
                    "SELECT port, protocol, service FROM device_ports WHERE device_id = ? ORDER BY port",
                    [device_id]
                ).fetchall()
                all_ports = [{"port": r[0], "protocol": r[1], "service": r[2]} for r in all_ports_rows]

                conn.execute(
                    "UPDATE devices SET open_ports = ?, last_seen = ?, status = 'online', missing_count = 0 WHERE id = ?",
                    [json.dumps(all_ports), now, device_id]
                )

                if mac:
                    local_vendor = get_vendor_locally(mac)
                    if local_vendor:
                        conn.execute("UPDATE devices SET vendor = COALESCE(vendor, ?) WHERE id = ?", [local_vendor, device_id])
                
                # Update discovery sources and recalculate status
                conn.execute(
                    """
                    INSERT OR REPLACE INTO device_discovery_sources (device_id, source, last_seen, status, attributes)
                    VALUES (?, 'ping_scan', ?, 'online', ?)
                    """,
                    [device_id, now, json.dumps({"ip": ip, "hostname": hostname or ""})]
                )
                recalculate_device_status(conn, device_id)
                
                upserted_ids.append(device_id)
                needs_enrichment = is_new or (
                    existing_device is not None
                    and (not dev.get("vendor") or dev.get("device_type") in (None, "", "unknown"))
                )
                if mac and needs_enrichment:
                    new_devices_to_enrich.append((device_id, mac))
                
                # Collect stats for batched notifications
                if is_new:
                    new_count += 1
                    last_new_device = {"ip": ip, "name": hostname or ip, "id": device_id}
                    new_alert_devices.append({
                        "id": device_id,
                        "ip": ip,
                        "mac": mac,
                        "name": hostname or ip,
                        "vendor": data.get("vendor") or (get_vendor_locally(mac) if mac else None),
                    })
                elif old_status != 'online':
                    recovered_count += 1
                    last_recovered_device = {"ip": ip, "name": hostname or ip, "id": device_id}
                    if old_status == 'offline':
                        w_row = conn.execute(
                            "SELECT watch_uptime, display_name, name, mac FROM devices WHERE id = ?",
                            [device_id],
                        ).fetchone()
                        if w_row and w_row[0]:
                            watched_recovered_devices.append({
                                "id": device_id,
                                "ip": ip,
                                "mac": w_row[3] or mac,
                                "name": w_row[1] or w_row[2] or hostname or ip,
                            })

                # Always notify on discovery to ensure MQTT state (HA) stays fresh
                dev_row = conn.execute(f"{get_base_query()} WHERE d.id = ?", [device_id]).fetchone()
                if dev_row:
                    dev_data = row_to_dict(dev_row, conn)
                    online_notifications.append({
                        "ip": dev_data["ip"], 
                        "mac": dev_data["mac"], 
                        "hostname": dev_data["display_name"] or dev_data["name"], 
                        "vendor": dev_data["vendor"], 
                        "icon": dev_data["icon"], 
                        "device_type": dev_data["device_type"],
                        "ip_type": dev_data["ip_type"], 
                        "last_seen": dev_data["last_seen"],
                        "brand": dev_data.get("brand"), 
                        "brand_icon": dev_data.get("brand_icon")
                    })

            # Send batched notifications after processing all devices
            if new_count > 0:
                if new_count == 1:
                    log_task_event("discovery", "new_device", f"New device discovered: {last_new_device['name']}", target=last_new_device['id'], details={"ip": last_new_device['ip']})
                else:
                    log_task_event("discovery", "new_device", f"Discovered {new_count} new devices", details={"count": new_count})
        
            if recovered_count > 0:
                if recovered_count == 1:
                    log_task_event("discovery", "status_changed", f"Device is back online: {last_recovered_device['name']}", target=last_recovered_device['id'], details={"ip": last_recovered_device['ip'], "status": "online"})
                else:
                    log_task_event("discovery", "status_changed", f"{recovered_count} devices came back online", details={"count": recovered_count, "status": "online"})

            from app.core.db import commit
            commit()
            if new_alert_devices or watched_recovered_devices:
                from app.services.alerting import dispatch_alert_fire_and_forget
                for nd in new_alert_devices:
                    dispatch_alert_fire_and_forget(
                        event_type="new_device",
                        title=f"New device joined: {nd['name']}",
                        message=f"Unknown device {nd['name']} ({nd['ip']}) joined the LAN.",
                        target=nd["id"],
                        severity="INFO",
                        details=nd,
                    )
                for wr in watched_recovered_devices:
                    dispatch_alert_fire_and_forget(
                        event_type="device_recovered",
                        title=f"Watched device online: {wr['name']}",
                        message=f"{wr['name']} ({wr['ip']}) is back online.",
                        target=wr["id"],
                        severity="INFO",
                        details=wr,
                    )
            return upserted_ids, new_devices_to_enrich, online_notifications
        finally:
            conn.close()

    def sync_batch_upsert():
        import random
        import time
        from app.core.db import get_db_lock
        max_retries = 5
        for attempt in range(max_retries):
            try:
                with get_db_lock():
                    return _sync_batch_upsert_inner()
            except Exception as e:
                err_str = str(e).lower()
                if (
                    "write-write conflict" in err_str
                    or "conflict on update" in err_str
                    or "database is locked" in err_str
                ):
                    if attempt < max_retries - 1:
                        delay = 0.5 * (2 ** attempt) + random.uniform(0, 0.25)
                        logger.warning(f"Database lock or write conflict (attempt {attempt+1}/{max_retries}). Retrying in {delay:.2f}s...")
                        time.sleep(delay)
                    else:
                        logger.error(f"Failed to batch upsert devices after {max_retries} attempts: {e}")
                        raise
                else:
                    raise

    upserted_ids, to_enrich, to_notify = await asyncio.to_thread(sync_batch_upsert)

    # Trigger MQTT notifications
    for dev_info in to_notify:
        await asyncio.to_thread(publish_device_online, dev_info)

    # Bounded background enrichment for new or unenriched devices (max 4 concurrent)
    if to_enrich:
        enrich_sem = asyncio.Semaphore(4)

        async def _bounded_enrich(dev_id: str, dev_mac: str):
            async with enrich_sem:
                try:
                    await enrich_device(dev_id, dev_mac)
                except Exception as e:
                    logger.debug(f"Background enrich failed for {dev_id}: {e}")

        for d_id, mac in to_enrich:
            asyncio.create_task(_bounded_enrich(d_id, mac))
        
    return upserted_ids


async def record_status_change(conn, device_id: str, status: str, timestamp: datetime):
    # This remains for internal use if a connection is already open
    if not conn:
        def sync_record():
            c = get_connection()
            try:
                c.execute(
                    "INSERT INTO device_status_history (id, device_id, status, changed_at) VALUES (?, ?, ?, ?)",
                    [str(uuid4()), device_id, status, timestamp]
                )
                from app.core.db import commit
                commit()
            finally:
                c.close()
        await asyncio.to_thread(sync_record)
    else:
        conn.execute(
            "INSERT INTO device_status_history (id, device_id, status, changed_at) VALUES (?, ?, ?, ?)",
            [str(uuid4()), device_id, status, timestamp]
        )

def format_mac(mac: str) -> str:
    if not mac or mac.lower() == "unknown": return ""
    clean = "".join(c for c in mac if c.isalnum()).lower()
    if len(clean) != 12 or not all(c in "0123456789abcdef" for c in clean):
        return "" 
    return ":".join(clean[i:i+2] for i in range(0, 12, 2))



async def enrich_device(device_id: str, mac: str):
    from app.services.classification import get_vendor_locally, classify_device
    import re
    
    mac = format_mac(mac)
    if not mac: return

    def get_device_details():
        conn = get_connection()
        try:
            row = conn.execute("SELECT vendor, is_trusted FROM devices WHERE id = ?", [device_id]).fetchone()
            if row:
                return row[0], bool(row[1])
            return None, False
        finally:
            conn.close()
            
    existing_vendor, is_trusted = await asyncio.to_thread(get_device_details)
    
    # If device is trusted, stop enrichment from touching it during auto-scans
    if is_trusted:
        logger.debug(f"Skipping enrichment for trusted device {device_id}")
        return

    # Check if we already have a vendor
    has_vendor = existing_vendor and existing_vendor.lower() != "unknown" and existing_vendor.strip() != ""
    
    vendor = None
    if has_vendor:
        vendor = existing_vendor
    else:
        # Check if another device with same MAC already has a vendor
        def get_vendor_by_mac():
            conn = get_connection()
            try:
                row = conn.execute("SELECT vendor FROM devices WHERE mac = ? AND vendor IS NOT NULL AND vendor != 'unknown' AND vendor != '' LIMIT 1", [mac]).fetchone()
                return row[0] if row else None
            finally:
                conn.close()
        mac_vendor = await asyncio.to_thread(get_vendor_by_mac)
        if mac_vendor:
            vendor = mac_vendor
        else:
            vendor = get_vendor_locally(mac)
            
    # Fetch from API only if we don't have a vendor
    if not vendor:
        from app.utilities.mac_lookup import get_vendor_from_api
        vendor = await get_vendor_from_api(mac)

    def get_ip():
        conn = get_connection()
        try:
            row = conn.execute("SELECT ip FROM devices WHERE id = ?", [device_id]).fetchone()
            return row[0] if row else None
        finally:
            conn.close()
    
    ip = await asyncio.to_thread(get_ip)
    if not ip: return

    from app.services.fingerprinting import FingerprintService
    fingerprint = await FingerprintService.fingerprint_device(ip)

    if vendor or fingerprint:
        def sync_update():
            conn = get_connection()
            try:
                row = conn.execute(f"{get_base_query()} WHERE d.id = ?", [device_id]).fetchone()
                if row:
                    dev = row_to_dict(row, conn)
                    display_name = dev["display_name"]
                    current_type = dev["device_type"]
                    current_icon = dev["icon"]
                    # Read raw devices.attributes directly so transient discovery-source attrs don't pollute it
                    raw_attr_row = conn.execute("SELECT attributes FROM devices WHERE id = ?", [device_id]).fetchone()
                    try:
                        attrs = json.loads(raw_attr_row[0]) if (raw_attr_row and raw_attr_row[0]) else {}
                    except Exception:
                        attrs = {}
                    current_brand = dev.get("brand")
                    current_brand_icon = dev.get("brand_icon")
                    is_trusted = dev["is_trusted"]
                    
                    # Double check trusted
                    if is_trusted:
                        return

                    # Never overwrite user-customized details
                    icon_is_user_set = current_icon and current_icon != 'help-circle'
                    type_is_user_set = current_type and current_type != 'unknown'
                    brand_is_user_set = current_brand is not None
                    name_is_user_set = display_name and not re.match(r"^\d+\.\d+\.\d+\.\d+$", display_name)

                    new_type, new_icon = current_type, current_icon
                    new_brand, new_brand_icon = current_brand, current_brand_icon
                    new_display = display_name
                    
                    attrs = dev["attributes"]
                    attrs["vendor"] = vendor
                    
                    # Enhanced classification using current info
                    classification = classify_device(
                        hostname=display_name, 
                        vendor=vendor, 
                        ports=[], 
                        page_title=attrs.get("web_title")
                    )
                    
                    if fingerprint:
                        # Fingerprint is a high-confidence match — always override
                        new_type = fingerprint["type"]
                        new_icon = fingerprint["icon"]
                        if not name_is_user_set:
                            new_display = fingerprint["name"]
                        attrs["fingerprint_id"] = fingerprint["id"]
                        attrs["web_interface"] = fingerprint["url"]
                        if fingerprint.get("detected_title"):
                            attrs["web_title"] = fingerprint["detected_title"]
                        if fingerprint.get("brand"):
                            new_brand = fingerprint["brand"].capitalize()
                            from app.services.classification import get_custom_assets
                            assets = get_custom_assets()
                            brand_asset = assets.get(fingerprint["brand"].lower())
                            new_brand_icon = brand_asset["path"] if brand_asset else None
                    else:
                        if not type_is_user_set:
                            new_type = classification["type"]
                        if not icon_is_user_set:
                            new_icon = classification["icon"]
                        if not brand_is_user_set:
                            new_brand = classification.get("brand")
                            new_brand_icon = classification.get("brand_icon")
                        
                        if not name_is_user_set:
                            new_display = vendor
                    conn.execute(
                        "UPDATE devices SET vendor = COALESCE(vendor, ?), device_type = ?, icon = ?, brand = ?, brand_icon = ?, display_name = ?, attributes = ? WHERE id = ?",
                        [vendor, new_type, new_icon, new_brand, new_brand_icon, new_display, json.dumps(attrs), device_id]
                    )
                from app.core.db import commit
                commit()
            finally:
                conn.close()
        await asyncio.to_thread(sync_update)
        
        def sync_notify():
            conn = get_connection()
            try:
                row = conn.execute(f"{get_base_query()} WHERE d.id = ?", [device_id]).fetchone()
                if row:
                    dev = row_to_dict(row, conn)
                    publish_device_online({
                        "ip": dev["ip"], 
                        "mac": dev["mac"], 
                        "hostname": dev["display_name"] or dev["name"], 
                        "vendor": dev["vendor"], 
                        "icon": dev["icon"], 
                        "device_type": dev["device_type"],
                        "ip_type": dev["ip_type"], 
                        "last_seen": dev["last_seen"],
                        "brand": dev.get("brand"), 
                        "brand_icon": dev.get("brand_icon")
                    })
            finally:
                conn.close()
        await asyncio.to_thread(sync_notify)

async def update_device_fields(device_id: str, fields: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    # Get current device info to check for ip_type changes
    def get_current_info():
        conn = get_connection()
        try:
            row = conn.execute(f"{get_base_query()} WHERE d.id = ?", [device_id]).fetchone()
            return row_to_dict(row, conn) if row else None
        finally:
            conn.close()
            
    old_dev = await asyncio.to_thread(get_current_info)

    # Check if we need to call OpenWrt for IP reservation BEFORE updating the database
    wrt_action = None
    mac = old_dev.get("mac") if old_dev else None
    from app.services.devices import format_mac
    mac_clean = format_mac(mac) if mac else ""
    ip = old_dev.get("ip") if old_dev else None
    
    # Use the requested hostname if available, otherwise fallback to existing
    req_display = fields.get("display_name")
    req_name = fields.get("name")
    hostname = req_display or req_name or (old_dev.get("display_name") or old_dev.get("name")) if old_dev else None

    if old_dev and mac_clean and ip and "ip_type" in fields:
        old_ip_type = old_dev.get("ip_type") or "dynamic"
        new_ip_type = fields["ip_type"]
        if old_ip_type != new_ip_type:
            if new_ip_type == "reserved":
                wrt_action = "reserve"
            elif old_ip_type == "reserved" and new_ip_type in ("dynamic", "static"):
                wrt_action = "unreserve"

    if wrt_action:
        # Check if OpenWrt is verified and enabled
        def check_openwrt_config():
            conn = get_connection()
            try:
                row = conn.execute("SELECT config FROM integrations WHERE name = 'openwrt'").fetchone()
                v_row = conn.execute("SELECT value FROM config WHERE key = 'openwrt_verified'").fetchone()
                is_verified = (v_row[0] == "true") if v_row else False
                return json.loads(row[0]) if row else None, is_verified
            finally:
                conn.close()
        
        openwrt_config, is_verified = await asyncio.to_thread(check_openwrt_config)
        if openwrt_config and openwrt_config.get("enabled", True) and is_verified:
            try:
                from app.services.integrations.openwrt import OpenWRTClient
                client = OpenWRTClient(openwrt_config["url"], openwrt_config["username"], openwrt_config.get("password"))
                if wrt_action == "reserve":
                    await asyncio.to_thread(client.reserve_ip, mac_clean, ip, hostname)
                elif wrt_action == "unreserve":
                    await asyncio.to_thread(client.unreserve_ip, mac_clean)
            except Exception as e:
                logger.error(f"Failed to {wrt_action} IP on OpenWrt: {e}")
                # Raise immediately so the local database is not updated
                raise RuntimeError(str(e))

    def sync_update():
        conn = get_connection()
        try:
            row = conn.execute(f"{get_base_query()} WHERE d.id = ?", [device_id]).fetchone()
            if not row: return None
            valid_cols = {
                'name', 'display_name', 'device_type', 'icon', 'attributes', 
                'ip_type', 'is_trusted', 'brand', 'brand_icon', 
                'vendor', 'open_ports', 'is_manual_block', 'is_manual_unblock', 'watch_uptime',
                'notes', 'tags', 'group_id'
            }
            updates = []
            params = []
            trigger_policy = False
            for k, v in fields.items():
                if k in valid_cols:
                    if k in ('is_manual_block', 'is_manual_unblock'):
                        trigger_policy = True
                    # Handle JSON serialization for dict/list fields
                    if k in ('attributes', 'open_ports', 'tags') and v is not None and not isinstance(v, str):
                        v = json.dumps(v)
                    updates.append(f"{k} = ?")
                    params.append(v)
            parent_changed = False
            if 'parent_id' in fields:
                parent_changed = set_device_upstream(
                    conn,
                    device_id,
                    fields['parent_id'] or None,
                    source="manual",
                )
            if updates:
                params.append(device_id)
                conn.execute(f"UPDATE devices SET {', '.join(updates)} WHERE id = ?", params)
            if updates or parent_changed:
                from app.core.db import commit
                commit()
            updated = conn.execute(f"{get_base_query()} WHERE d.id = ?", [device_id]).fetchone()
            return row_to_dict(updated, conn)
        finally:
            conn.close()

    dev_info = await asyncio.to_thread(sync_update)
    if not dev_info: return None

    # Trigger policy re-evaluation if manual override flags were changed
    if any(k in fields for k in ('is_manual_block', 'is_manual_unblock')):
        from app.services.policy import apply_device_policy
        await apply_device_policy(device_id)
    
    # Notify MQTT about the update
    await asyncio.to_thread(publish_device_online, {
        "ip": dev_info["ip"], 
        "mac": dev_info["mac"], 
        "hostname": dev_info["display_name"] or dev_info["name"],
        "vendor": dev_info["vendor"], 
        "icon": dev_info["icon"], 
        "device_type": dev_info["device_type"],
        "ip_type": dev_info["ip_type"], 
        "last_seen": dev_info["last_seen"],
        "brand": dev_info.get("brand"), 
        "brand_icon": dev_info.get("brand_icon")
    })
    return dev_info


def set_device_upstream(
    conn,
    device_id: str,
    new_parent_id: Optional[str],
    *,
    connection_type: Optional[str] = None,
    band: Optional[str] = None,
    rssi: Optional[int] = None,
    source: str = "manual",
) -> bool:
    """
    Update devices.parent_id and record a transition-only row in device_upstream_history.
    Returns True if parent_id changed (or manual pin was released), False on no-op.
    - Blocks self-links (new_parent_id == device_id).
    - Respects manual pins: non-manual sources will not overwrite a non-null parent_id
      whose latest history entry has source == 'manual'.
    """
    normalized_parent = new_parent_id if new_parent_id else None
    if normalized_parent == device_id:
        return False

    cur_row = conn.execute("SELECT parent_id FROM devices WHERE id = ?", [device_id]).fetchone()
    if not cur_row:
        return False
    old_parent_id = cur_row[0] or None

    if source != "manual" and old_parent_id is not None:
        last_src_row = conn.execute(
            """
            SELECT source FROM device_upstream_history
            WHERE device_id = ?
            ORDER BY changed_at DESC
            LIMIT 1
            """,
            [device_id],
        ).fetchone()
        if last_src_row and last_src_row[0] == "manual":
            return False

    if normalized_parent == old_parent_id:
        return False

    conn.execute("UPDATE devices SET parent_id = ? WHERE id = ?", [normalized_parent, device_id])
    conn.execute(
        """
        INSERT INTO device_upstream_history
            (id, device_id, from_parent_id, to_parent_id, connection_type, band, rssi, source, changed_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            str(uuid4()),
            device_id,
            old_parent_id,
            normalized_parent,
            connection_type,
            band,
            rssi,
            source,
            utc_now(),
        ],
    )
    return True


# ponytail: single-process in-memory anti-flap queue (uvicorn runs 1 worker on RPi/Docker).
# Container restart resets in-flight grace timers; safe for 5m debounce.
_pending_offline: Dict[str, Any] = {}
_pending_offline_lock = threading.Lock()


def get_offline_grace_minutes(conn=None) -> int:
    """Return configured offline grace window in minutes (default 5, clamped 0..60)."""
    close_conn = False
    if conn is None:
        conn = get_connection()
        close_conn = True
    try:
        row = conn.execute("SELECT value FROM config WHERE key = 'offline_grace_minutes'").fetchone()
        if row and row[0] is not None and str(row[0]).strip() != "":
            return max(0, min(60, int(float(str(row[0]).strip()))))
    except Exception:
        pass
    finally:
        if close_conn:
            conn.close()
    return 5


def enqueue_pending_offline(device_id: str, ts) -> Any:
    """Record first timestamp a device was missed by ping_scan (preserves existing timestamp)."""
    with _pending_offline_lock:
        if device_id not in _pending_offline:
            _pending_offline[device_id] = ts
        return _pending_offline[device_id]


def clear_pending_offline(device_id: str) -> None:
    """Remove a device from the offline grace queue silently."""
    with _pending_offline_lock:
        _pending_offline.pop(device_id, None)


def pop_pending_offline(device_id: str) -> Optional[Any]:
    """Atomically pop and return queued first-seen-offline timestamp, if present."""
    with _pending_offline_lock:
        return _pending_offline.pop(device_id, None)


def get_pending_offline() -> Dict[str, Any]:
    """Return a shallow snapshot of {device_id: first_seen_offline_utc}."""
    with _pending_offline_lock:
        return dict(_pending_offline)


def recalculate_device_status(conn, device_id: str, grace_minutes: Optional[int] = None) -> Optional[str]:
    """
    Recalculate a device's overall online/offline status using strict scan-only presence.

    - Only `source == 'ping_scan'` (ARP + ping discovery) decides `online` vs `offline`.
    - Enrichment integrations (`openwrt`, `deco`, `adguard`) still contribute to `last_seen`,
      but never force or hold a device `online`.
    - When `ping_scan` misses an `online` device and `offline_grace_minutes > 0`, it is
      buffered in `_pending_offline` (in-memory) until the grace window elapses, then
      confirmed `offline` with `device_status_history.changed_at = first_ts`.

    Returns:
        'online' | 'offline' if a confirmed status transition occurred,
        'pending' if newly/currently queued in the grace window,
        None if unchanged.
    """
    sources = conn.execute(
        "SELECT source, status, last_seen FROM device_discovery_sources WHERE device_id = ?",
        [device_id]
    ).fetchall()

    if not sources:
        return None

    ping_online = False
    max_last_seen = None

    from app.core.date_utils import now as utc_now, parse_iso_utc
    now = utc_now().replace(tzinfo=None)

    for src, status, last_seen in sources:
        if last_seen:
            if isinstance(last_seen, str):
                try:
                    dt = parse_iso_utc(last_seen).replace(tzinfo=None)
                except Exception:
                    dt = now
            else:
                dt = last_seen
                if dt.tzinfo is not None:
                    dt = dt.replace(tzinfo=None)

            if max_last_seen is None or dt > max_last_seen:
                max_last_seen = dt

        if src == 'ping_scan' and status == 'online':
            ping_online = True

    old_row = conn.execute(
        "SELECT status, last_seen, watch_uptime, display_name, name, ip, mac FROM devices WHERE id = ?",
        [device_id],
    ).fetchone()
    if not old_row:
        clear_pending_offline(device_id)
        return None

    old_status = old_row[0] or "unknown"
    is_watched = bool(old_row[2]) if len(old_row) > 2 else False
    dev_label = (old_row[3] or old_row[4] or old_row[5] or device_id) if len(old_row) > 5 else device_id
    dev_ip = old_row[5] if len(old_row) > 5 else None
    dev_mac = old_row[6] if len(old_row) > 6 else None
    final_last_seen = max_last_seen or old_row[1] or now

    if ping_online:
        clear_pending_offline(device_id)
        conn.execute(
            "UPDATE devices SET status = 'online', last_seen = ?, missing_count = 0 WHERE id = ?",
            [final_last_seen, device_id]
        )
        if old_status != 'online':
            conn.execute(
                "INSERT INTO device_status_history (id, device_id, status, changed_at) VALUES (?, ?, 'online', ?)",
                [str(uuid4()), device_id, now]
            )
            if is_watched and old_status == 'offline':
                from app.services.alerting import dispatch_alert_fire_and_forget
                dispatch_alert_fire_and_forget(
                    event_type="device_recovered",
                    title=f"Watched device online: {dev_label}",
                    message=f"{dev_label} ({dev_ip or 'unknown IP'}) is back online.",
                    target=device_id,
                    severity="INFO",
                    details={"id": device_id, "name": dev_label, "ip": dev_ip, "mac": dev_mac, "status": "online"},
                )
            return 'online'
        return None

    # ping_scan is offline
    if old_status != 'online':
        clear_pending_offline(device_id)
        conn.execute(
            "UPDATE devices SET last_seen = ? WHERE id = ?",
            [final_last_seen, device_id]
        )
        return None

    grace = get_offline_grace_minutes(conn) if grace_minutes is None else max(0, int(grace_minutes))
    if grace > 0:
        first_ts = enqueue_pending_offline(device_id, now)
        if (now - first_ts) < timedelta(minutes=grace):
            # Stay online inside grace window — zero history/alert noise
            return 'pending'
        changed_at = pop_pending_offline(device_id) or first_ts
    else:
        clear_pending_offline(device_id)
        changed_at = now

    conn.execute(
        "UPDATE devices SET status = 'offline', last_seen = ? WHERE id = ?",
        [final_last_seen, device_id]
    )
    conn.execute(
        "INSERT INTO device_status_history (id, device_id, status, changed_at) VALUES (?, ?, 'offline', ?)",
        [str(uuid4()), device_id, changed_at]
    )
    if is_watched:
        from app.services.alerting import dispatch_alert_fire_and_forget
        dispatch_alert_fire_and_forget(
            event_type="device_offline",
            title=f"Watched device offline: {dev_label}",
            message=f"{dev_label} ({dev_ip or 'unknown IP'}) went offline.",
            target=device_id,
            severity="WARNING",
            details={"id": device_id, "name": dev_label, "ip": dev_ip, "mac": dev_mac, "status": "offline"},
        )
    return 'offline'


def merge_devices(target_id: str, source_id: str) -> Dict[str, Any]:
    """
    Merge `source_id` into `target_id`.
    Re-points all history, ports, sources, quotas, schedules, VPN nodes, parent refs,
    and DNS logs to `target_id`, backfills missing target metadata, then deletes `source_id`.
    """
    if not target_id or not source_id:
        raise ValueError("Both target_id and source_id are required")
    if target_id == source_id:
        raise ValueError("Cannot merge a device into itself")

    from app.core.db import get_db_lock, commit
    with get_db_lock():
        conn = get_connection()
        try:
            t_row = conn.execute(
                "SELECT id, mac, name, display_name, vendor, brand, brand_icon, first_seen, last_seen, ip_type FROM devices WHERE id = ?",
                [target_id],
            ).fetchone()
            s_row = conn.execute(
                "SELECT id, mac, name, display_name, vendor, brand, brand_icon, first_seen, last_seen, ip_type FROM devices WHERE id = ?",
                [source_id],
            ).fetchone()
            if not t_row:
                raise LookupError("Target device not found")
            if not s_row:
                raise LookupError("Source device not found")

            # 1. Re-point append-only history & schedule tables
            for tbl in (
                "device_status_history",
                "device_upstream_history",
                "device_traffic_history",
                "wifi_signal_history",
                "device_block_schedules",
                "service_monitors",
                "wol_schedules",
            ):
                conn.execute(f"UPDATE {tbl} SET device_id = ? WHERE device_id = ?", [target_id, source_id])

            conn.execute(
                "UPDATE device_upstream_history SET from_parent_id = ? WHERE from_parent_id = ?",
                [target_id, source_id],
            )
            conn.execute(
                "UPDATE device_upstream_history SET to_parent_id = ? WHERE to_parent_id = ?",
                [target_id, source_id],
            )

            # 2. Re-point VPN nodes & child parent_id references
            conn.execute("UPDATE vpn_nodes SET device_id = ? WHERE device_id = ?", [target_id, source_id])
            conn.execute("UPDATE devices SET parent_id = ? WHERE parent_id = ? AND id != ?", [target_id, source_id, target_id])
            conn.execute("UPDATE devices SET parent_id = NULL WHERE id = ? AND parent_id = ?", [target_id, source_id])

            # 3. Conflict-safe merge for UNIQUE-keyed tables
            src_ports = conn.execute(
                "SELECT port, protocol, service, banner, last_seen FROM device_ports WHERE device_id = ?",
                [source_id],
            ).fetchall()
            for port, proto, svc, banner, last_seen in src_ports:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO device_ports (device_id, port, protocol, service, banner, last_seen)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    [target_id, port, proto, svc, banner, last_seen],
                )
            conn.execute("DELETE FROM device_ports WHERE device_id = ?", [source_id])

            src_sources = conn.execute(
                "SELECT source, last_seen, status, attributes FROM device_discovery_sources WHERE device_id = ?",
                [source_id],
            ).fetchall()
            for src_name, last_seen, st, attrs in src_sources:
                existing_src = conn.execute(
                    "SELECT last_seen FROM device_discovery_sources WHERE device_id = ? AND source = ?",
                    [target_id, src_name],
                ).fetchone()
                if not existing_src:
                    conn.execute(
                        """
                        INSERT INTO device_discovery_sources (device_id, source, last_seen, status, attributes)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        [target_id, src_name, last_seen, st, attrs],
                    )
            conn.execute("DELETE FROM device_discovery_sources WHERE device_id = ?", [source_id])

            # Hourly traffic rollups
            src_th = conn.execute(
                "SELECT hour, rx_bytes, tx_bytes, down_rate, up_rate, samples FROM device_traffic_hourly WHERE device_id = ?",
                [source_id],
            ).fetchall()
            for hour, rx, tx, dr, ur, samples in src_th:
                ex = conn.execute(
                    "SELECT rx_bytes, tx_bytes, down_rate, up_rate, samples FROM device_traffic_hourly WHERE device_id = ? AND hour = ?",
                    [target_id, hour],
                ).fetchone()
                if ex:
                    conn.execute(
                        """
                        UPDATE device_traffic_hourly
                        SET rx_bytes = ?, tx_bytes = ?, down_rate = ?, up_rate = ?, samples = ?
                        WHERE device_id = ? AND hour = ?
                        """,
                        [max(ex[0], rx), max(ex[1], tx), ex[2] + dr, ex[3] + ur, ex[4] + samples, target_id, hour],
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO device_traffic_hourly (hour, device_id, rx_bytes, tx_bytes, down_rate, up_rate, samples)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        [hour, target_id, rx, tx, dr, ur, samples],
                    )
            conn.execute("DELETE FROM device_traffic_hourly WHERE device_id = ?", [source_id])

            # Hourly Wi-Fi rollups (NULL-safe weighted merge on overlapping hours)
            src_wh = conn.execute(
                "SELECT hour, min_rssi, avg_rssi, max_rssi, band, mesh_node, source, samples FROM wifi_signal_hourly WHERE device_id = ?",
                [source_id],
            ).fetchall()
            for hour, min_r, avg_r, max_r, band, mesh_node, src_name, samples in src_wh:
                conn.execute(
                    """
                    INSERT INTO wifi_signal_hourly (hour, device_id, min_rssi, avg_rssi, max_rssi, band, mesh_node, source, samples)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (device_id, hour) DO UPDATE SET
                        min_rssi = LEAST(wifi_signal_hourly.min_rssi, EXCLUDED.min_rssi),
                        max_rssi = GREATEST(wifi_signal_hourly.max_rssi, EXCLUDED.max_rssi),
                        avg_rssi = CASE
                            WHEN wifi_signal_hourly.avg_rssi IS NULL THEN EXCLUDED.avg_rssi
                            WHEN EXCLUDED.avg_rssi IS NULL THEN wifi_signal_hourly.avg_rssi
                            ELSE (
                                (wifi_signal_hourly.avg_rssi * wifi_signal_hourly.samples)
                                + (EXCLUDED.avg_rssi * EXCLUDED.samples)
                            ) / NULLIF(wifi_signal_hourly.samples + EXCLUDED.samples, 0)
                        END,
                        band = COALESCE(wifi_signal_hourly.band, EXCLUDED.band),
                        mesh_node = COALESCE(wifi_signal_hourly.mesh_node, EXCLUDED.mesh_node),
                        source = COALESCE(wifi_signal_hourly.source, EXCLUDED.source),
                        samples = wifi_signal_hourly.samples + EXCLUDED.samples
                    """,
                    [hour, target_id, min_r, avg_r, max_r, band, mesh_node, src_name, samples],
                )
            conn.execute("DELETE FROM wifi_signal_hourly WHERE device_id = ?", [source_id])

            # Quota: keep target's quota if it already has one, else transfer source's
            has_target_quota = conn.execute("SELECT 1 FROM device_quotas WHERE device_id = ?", [target_id]).fetchone()
            if has_target_quota:
                conn.execute("DELETE FROM device_quotas WHERE device_id = ?", [source_id])
            else:
                conn.execute("UPDATE device_quotas SET device_id = ? WHERE device_id = ?", [target_id, source_id])

            # 4. Backfill missing target metadata before deleting source
            merged_mac = t_row[1] or s_row[1]
            merged_name = t_row[2] or s_row[2]
            merged_vendor = t_row[4] or s_row[4]
            merged_brand = t_row[5] or s_row[5]
            merged_brand_icon = t_row[6] or s_row[6]
            t_first, s_first = t_row[7], s_row[7]
            if t_first and s_first:
                t_cmp = t_first.replace(tzinfo=None) if getattr(t_first, "tzinfo", None) else t_first
                s_cmp = s_first.replace(tzinfo=None) if getattr(s_first, "tzinfo", None) else s_first
                merged_first_seen = t_first if t_cmp <= s_cmp else s_first
            else:
                merged_first_seen = t_first or s_first
            merged_ip_type = t_row[9] or s_row[9]

            # Delete source first so moving source's MAC onto a MAC-less target doesn't hit UNIQUE(mac)
            conn.execute("DELETE FROM devices WHERE id = ?", [source_id])
            conn.execute(
                """
                UPDATE devices
                SET mac = ?, name = ?, vendor = ?, brand = ?, brand_icon = ?, first_seen = ?, ip_type = ?
                WHERE id = ?
                """,
                [merged_mac, merged_name, merged_vendor, merged_brand, merged_brand_icon, merged_first_seen, merged_ip_type, target_id],
            )

            # Refresh cached open_ports JSON, has_schedule flag, and status on target
            all_ports_rows = conn.execute(
                "SELECT port, protocol, service FROM device_ports WHERE device_id = ? ORDER BY port",
                [target_id],
            ).fetchall()
            all_ports = [{"port": r[0], "protocol": r[1], "service": r[2]} for r in all_ports_rows]
            has_sched = conn.execute(
                "SELECT COUNT(*) FROM device_block_schedules WHERE device_id = ? AND enabled = TRUE",
                [target_id],
            ).fetchone()[0] > 0
            conn.execute(
                "UPDATE devices SET open_ports = ?, has_schedule = ? WHERE id = ?",
                [json.dumps(all_ports), has_sched, target_id],
            )
            recalculate_device_status(conn, target_id)

            commit()
        finally:
            conn.close()

    # 5. Re-point DNS logs in dns_logs.duckdb if present (under DNS DB lock)
    try:
        from pathlib import Path
        from app.core.config import get_settings
        from app.core.dns_db import get_dns_connection, get_dns_db_lock, commit_dns

        dns_path = Path(get_settings().db_path).parent / "dns_logs.duckdb"
        if dns_path.exists():
            with get_dns_db_lock():
                conn_dns = get_dns_connection()
                try:
                    conn_dns.execute("UPDATE dns_logs SET device_id = ? WHERE device_id = ?", [target_id, source_id])
                    src_dh = conn_dns.execute(
                        "SELECT hour, total_queries, blocked_queries, avg_response_ms FROM dns_device_hourly WHERE device_id = ?",
                        [source_id],
                    ).fetchall()
                    for hour, tot, blk, avg_ms in src_dh:
                        ex = conn_dns.execute(
                            "SELECT total_queries, blocked_queries, avg_response_ms FROM dns_device_hourly WHERE device_id = ? AND hour = ?",
                            [target_id, hour],
                        ).fetchone()
                        if ex:
                            new_tot = ex[0] + tot
                            new_blk = ex[1] + blk
                            if ex[2] is None:
                                new_avg = avg_ms
                            elif avg_ms is None:
                                new_avg = ex[2]
                            else:
                                new_avg = ((ex[2] * ex[0]) + (avg_ms * tot)) / new_tot if new_tot else None
                            conn_dns.execute(
                                "UPDATE dns_device_hourly SET total_queries = ?, blocked_queries = ?, avg_response_ms = ? WHERE device_id = ? AND hour = ?",
                                [new_tot, new_blk, new_avg, target_id, hour],
                            )
                        else:
                            conn_dns.execute(
                                """
                                INSERT INTO dns_device_hourly (hour, device_id, total_queries, blocked_queries, avg_response_ms)
                                VALUES (?, ?, ?, ?, ?)
                                """,
                                [hour, target_id, tot, blk, avg_ms],
                            )
                    conn_dns.execute("DELETE FROM dns_device_hourly WHERE device_id = ?", [source_id])
                    commit_dns(conn_dns)
                finally:
                    conn_dns.close()
    except Exception as e:
        logger.warning(f"DNS merge cleanup warning ({source_id} -> {target_id}): {e}")

    return {"status": "success", "target_id": target_id, "merged_source_id": source_id}

