from fastapi import APIRouter, Query, HTTPException, Depends
from typing import List, Annotated, Optional, Dict, Any
from datetime import datetime, timezone, timedelta
from pydantic import BaseModel, Field
from app.core.db import commit, get_connection, get_db_lock
from app.core.date_utils import now as utc_now
from app.models.devices import DeviceRead, DeviceUpdate, PaginatedDevicesResponse, DeviceAccessStatus, DeviceMergeRequest
from app.services.devices import update_device_fields
from app.core.auth import get_current_user
import json, asyncio, math

router = APIRouter()

DEFAULT_STALE_DEVICE_DAYS = 20


def _get_stale_device_days(conn) -> int:
    try:
        row = conn.execute("SELECT value FROM config WHERE key = 'stale_device_days'").fetchone()
        if row and row[0] is not None and str(row[0]).strip() != "":
            val = int(str(row[0]).strip())
            return max(0, val)
    except Exception:
        pass
    return DEFAULT_STALE_DEVICE_DAYS


def _is_randomized_mac(mac: Optional[str]) -> bool:
    if not mac or len(mac) < 2:
        return False
    clean = mac.replace(":", "").replace("-", "").lower()
    if len(clean) != 12:
        return False
    try:
        first_octet = int(clean[:2], 16)
        return bool(first_octet & 0x02) and not bool(first_octet & 0x01)
    except ValueError:
        return False


def _as_utc(dt: Any) -> Optional[datetime]:
    if dt is None:
        return None
    if isinstance(dt, str):
        try:
            dt = datetime.fromisoformat(dt.replace("Z", "+00:00"))
        except ValueError:
            return None
    if isinstance(dt, datetime):
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    return None

async def _internal_list_devices(
    device_type: str | None = None, 
    status: str | None = None,
    search: str | None = None,
    new_only: bool = False,
    tag: str | None = None,
    group_id: str | None = None,
    sort_by: str = "ip",
    sort_order: str = "asc",
    page: int = 1,
    limit: int = 20
):
    def query():
        conn = get_connection()
        try:
            # First, get total count for pagination
            count_sql = "SELECT COUNT(*) FROM devices"
            clauses: list[str] = []
            params: list[object] = []
            
            if device_type:
                clauses.append("device_type = ?")
                params.append(device_type)
            if status:
                clauses.append("status = ?")
                params.append(status)
            if new_only:
                clauses.append("first_seen > now() - interval '24 hours'")
            if tag:
                clauses.append("tags ILIKE ?")
                params.append(f'%"{tag.strip()}"%')
            if group_id:
                clauses.append("group_id = ?")
                params.append(group_id)
            if search:
                clauses.append("(ip ILIKE ? OR mac ILIKE ? OR name ILIKE ? OR display_name ILIKE ? OR vendor ILIKE ?)")
                # Support multi-word wild search by replacing spaces with %
                search_param = f"%{search.strip().replace(' ', '%')}%"
                params.extend([search_param] * 5)
            
            if clauses:
                count_sql += " WHERE " + " AND ".join(clauses)
                
            total = conn.execute(count_sql, params).fetchone()[0]
            
            # Calculate global stats for top cards in a single pass
            stale_days = _get_stale_device_days(conn)
            stale_cutoff = utc_now() - timedelta(days=stale_days) if stale_days > 0 else None
            stats_row = conn.execute("""
                SELECT
                    COUNT(*),
                    COUNT(*) FILTER (WHERE status = 'online'),
                    COUNT(*) FILTER (WHERE status = 'offline'),
                    COUNT(*) FILTER (WHERE is_trusted = FALSE),
                    COUNT(*) FILTER (WHERE is_trusted = TRUE),
                    COUNT(*) FILTER (WHERE first_seen > now() - interval '24 hours'),
                    COUNT(DISTINCT vendor) FILTER (WHERE vendor IS NOT NULL AND vendor != 'Unknown' AND vendor != ''),
                    CASE
                        WHEN ? IS NULL THEN 0
                        ELSE COUNT(*) FILTER (WHERE status = 'offline' AND last_seen IS NOT NULL AND last_seen <= ?)
                    END
                FROM devices
            """, [stale_cutoff, stale_cutoff]).fetchone()
            global_stats = {
                "total": stats_row[0],
                "online": stats_row[1],
                "offline": stats_row[2],
                "untrusted": stats_row[3],
                "trusted": stats_row[4],
                "new_24h": stats_row[5],
                "total_ports": conn.execute("SELECT COUNT(*) FROM device_ports").fetchone()[0],
                "unique_vendors": stats_row[6],
                "stale_count": stats_row[7],
                "stale_days": stale_days,
            }
            vendor_row = conn.execute("""
                SELECT vendor, COUNT(*) as count 
                FROM devices 
                WHERE vendor IS NOT NULL AND vendor != 'Unknown' AND vendor != ''
                GROUP BY vendor ORDER BY count DESC LIMIT 1
            """).fetchone()
            global_stats["top_vendor"] = vendor_row[0] if vendor_row else "None"
            global_stats["top_vendor_count"] = vendor_row[1] if vendor_row else 0

            # Now fetch the data
            base_sql = """
                SELECT d.id, d.ip, d.mac, d.name, d.display_name, d.device_type,
                       d.first_seen, d.last_seen, d.vendor, d.icon, d.open_ports, d.status, d.ip_type, d.attributes, d.is_trusted, d.brand, d.brand_icon, d.is_blocked,
                       (SELECT COUNT(*) FROM device_block_schedules s WHERE s.device_id = d.id AND s.enabled = TRUE) as schedule_count,
                       d.is_manual_block, d.is_scheduled_block, d.is_quota_exceeded, d.is_manual_unblock,
                       q.limit_bytes, q.current_usage, q.enabled as quota_enabled,
                       d.parent_id, d.notes, d.tags, d.group_id
                FROM devices d
                LEFT JOIN device_quotas q ON d.id = q.device_id
            """
            if clauses:
                base_sql += " WHERE " + " AND ".join(clauses)
                
            # Validate sort_by to prevent injection
            allowed_sort = ["ip", "mac", "display_name", "device_type", "last_seen", "status", "vendor", "first_seen"]
            if sort_by not in allowed_sort:
                safe_sort = "ip"
            else:
                safe_sort = sort_by
                
            order = "DESC" if sort_order.lower() == "desc" else "ASC"
            
            if safe_sort == "ip":
                # Use numerical IP sorting via str_split to avoid needing the inet extension
                base_sql += f""" ORDER BY 
                    TRY_CAST(list_extract(str_split(ip, '.'), 1) AS INTEGER) {order},
                    TRY_CAST(list_extract(str_split(ip, '.'), 2) AS INTEGER) {order},
                    TRY_CAST(list_extract(str_split(ip, '.'), 3) AS INTEGER) {order},
                    TRY_CAST(list_extract(str_split(ip, '.'), 4) AS INTEGER) {order},
                    ip {order}"""
            else:
                base_sql += f" ORDER BY {safe_sort} {order}"
            
            # Pagination
            if limit > 0:
                offset = (page - 1) * limit
                base_sql += " LIMIT ? OFFSET ?"
                params.extend([limit, offset])
            
            rows = conn.execute(base_sql, params).fetchall()
            items = []
            device_ids = [r[0] for r in rows]
            
            # Fetch traffic history for sparklines (last 20 points)
            traffic_map = {}
            if device_ids:
                placeholders = ','.join(['?'] * len(device_ids))
                # Bound sparkline scan to recent 24h to avoid sorting full traffic history on every poll
                hist_sql = f"""
                    SELECT device_id, down_rate, up_rate, timestamp
                    FROM device_traffic_history
                    WHERE device_id IN ({placeholders})
                      AND timestamp >= now() - INTERVAL '24 hours'
                    QUALIFY ROW_NUMBER() OVER (PARTITION BY device_id ORDER BY timestamp DESC) <= 20
                """
                hist_rows = conn.execute(hist_sql, device_ids).fetchall()
                for h_r in hist_rows:
                    did, down, up, ts = h_r
                    if did not in traffic_map: traffic_map[did] = []
                    # We want chronological order for charts
                    traffic_map[did].append({"down": down, "up": up, "timestamp": ts})
                
                # Sort each list by timestamp asc
                for did in traffic_map:
                    traffic_map[did].sort(key=lambda x: x["timestamp"])

            items = [
                DeviceRead(
                    id=r[0], ip=r[1], mac=r[2], name=r[3], display_name=r[4], device_type=r[5],
                    first_seen=r[6], last_seen=r[7], vendor=r[8], icon=r[9],
                    open_ports=json.loads(r[10]) if r[10] else [],
                    status=r[11],
                    ip_type=r[12],
                    attributes=json.loads(r[13]) if r[13] else {},
                    is_trusted=r[14] if r[14] is not None else False,
                    brand=r[15] if len(r) > 15 else None,
                    brand_icon=r[16] if len(r) > 16 else None,
                    is_blocked=r[17] if len(r) > 17 and r[17] is not None else False,
                    has_schedule=(r[18] > 0) if len(r) > 18 and r[18] is not None else False,
                    is_manual_block=r[19] if len(r) > 19 else False,
                    is_scheduled_block=r[20] if len(r) > 20 else False,
                    is_quota_exceeded=r[21] if len(r) > 21 else False,
                    is_manual_unblock=r[22] if len(r) > 22 else False,
                    quota={
                        "limit_bytes": r[23],
                        "current_usage": r[24],
                        "enabled": bool(r[25])
                    } if len(r) > 23 and r[23] is not None else None,
                    parent_id=r[26] if len(r) > 26 else None,
                    notes=r[27] if len(r) > 27 else None,
                    tags=(json.loads(r[28]) if isinstance(r[28], str) else (r[28] or [])) if len(r) > 28 and r[28] else [],
                    group_id=r[29] if len(r) > 29 else None,
                    traffic_history=traffic_map.get(r[0], [])
                )
                for r in rows
            ]
            
            # Calculate total pages correctly
            total_pages = 1
            if limit > 0:
                total_pages = math.ceil(total / limit) if total > 0 else 1

            return PaginatedDevicesResponse(
                items=items,
                total=total,
                page=page,
                limit=limit if limit > 0 else total,
                total_pages=total_pages,
                global_stats=global_stats
            )
        finally:
            conn.close()
    return await asyncio.to_thread(query)

@router.get("/", response_model=PaginatedDevicesResponse)
async def list_devices(
    device_type: Annotated[str | None, Query()] = None,
    status: Annotated[str | None, Query()] = None,
    search: Annotated[str | None, Query()] = None,
    new_only: Annotated[bool, Query()] = False,
    tag: Annotated[str | None, Query()] = None,
    group_id: Annotated[str | None, Query()] = None,
    sort_by: Annotated[str, Query()] = "ip",
    sort_order: Annotated[str, Query()] = "asc",
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=-1)] = 20,
):
    return await _internal_list_devices(
        device_type=device_type, 
        status=status, 
        search=search,
        new_only=new_only,
        tag=tag,
        group_id=group_id,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        limit=limit
    )


@router.get("/lifecycle")
async def get_device_lifecycle():
    """Return new (7d) & stale (offline >= stale_device_days) devices plus fleet age/hygiene facts."""
    def query():
        conn = get_connection()
        try:
            stale_days = _get_stale_device_days(conn)
            now_dt = utc_now()
            cutoff_24h = now_dt - timedelta(hours=24)
            cutoff_7d = now_dt - timedelta(days=7)
            stale_cutoff = now_dt - timedelta(days=stale_days) if stale_days > 0 else None

            rows = conn.execute("""
                SELECT id, ip, mac, name, display_name, device_type, first_seen, last_seen,
                       vendor, icon, status, is_trusted, brand, brand_icon, open_ports
                FROM devices
            """).fetchall()

            total = len(rows)
            online = 0
            offline = 0
            trusted = 0
            randomized_total = 0
            randomized_stale = 0
            new_24h = 0
            new_devices = []
            stale_devices = []
            age_days_list = []
            oldest_device = None
            newest_device = None
            longest_offline = None
            stale_vendor_counts: Dict[str, int] = {}

            age_buckets = [
                {"label": "< 24h", "count": 0},
                {"label": "1–7d", "count": 0},
                {"label": "7–30d", "count": 0},
                {"label": "30–90d", "count": 0},
                {"label": "90d+", "count": 0},
            ]

            for r in rows:
                (dev_id, ip, mac, name, display_name, device_type, first_seen, last_seen,
                 vendor, icon, status, is_trusted, brand, brand_icon, open_ports_raw) = r

                label = display_name or name or ip
                fs_utc = _as_utc(first_seen)
                ls_utc = _as_utc(last_seen)
                is_rand = _is_randomized_mac(mac)

                if status == "online":
                    online += 1
                elif status == "offline":
                    offline += 1
                if is_trusted:
                    trusted += 1
                if is_rand:
                    randomized_total += 1

                port_count = 0
                if open_ports_raw:
                    try:
                        parsed = json.loads(open_ports_raw) if isinstance(open_ports_raw, str) else open_ports_raw
                        if isinstance(parsed, list):
                            port_count = len(parsed)
                    except Exception:
                        pass

                age_days = None
                if fs_utc is not None:
                    age_sec = max(0.0, (now_dt - fs_utc).total_seconds())
                    age_days = round(age_sec / 86400.0, 1)
                    age_days_list.append(age_days)

                    if age_sec < 86400:
                        age_buckets[0]["count"] += 1
                    elif age_sec < 7 * 86400:
                        age_buckets[1]["count"] += 1
                    elif age_sec < 30 * 86400:
                        age_buckets[2]["count"] += 1
                    elif age_sec < 90 * 86400:
                        age_buckets[3]["count"] += 1
                    else:
                        age_buckets[4]["count"] += 1

                    if oldest_device is None or fs_utc < oldest_device["_ts"]:
                        oldest_device = {
                            "id": dev_id, "name": label, "ip": ip,
                            "first_seen": fs_utc.isoformat(), "age_days": int(age_sec // 86400),
                            "_ts": fs_utc,
                        }
                    if newest_device is None or fs_utc > newest_device["_ts"]:
                        newest_device = {
                            "id": dev_id, "name": label, "ip": ip,
                            "first_seen": fs_utc.isoformat(),
                            "_ts": fs_utc,
                        }

                    if fs_utc >= cutoff_7d:
                        is_24h = fs_utc >= cutoff_24h
                        if is_24h:
                            new_24h += 1
                        new_devices.append({
                            "id": dev_id,
                            "ip": ip,
                            "mac": mac,
                            "name": name,
                            "display_name": display_name,
                            "device_type": device_type,
                            "vendor": vendor,
                            "icon": icon,
                            "brand": brand,
                            "brand_icon": brand_icon,
                            "status": status,
                            "is_trusted": bool(is_trusted),
                            "is_randomized_mac": is_rand,
                            "is_new_24h": is_24h,
                            "open_ports_count": port_count,
                            "first_seen": fs_utc.isoformat(),
                            "last_seen": ls_utc.isoformat() if ls_utc else None,
                        })

                if stale_cutoff is not None and status == "offline" and ls_utc is not None and ls_utc <= stale_cutoff:
                    offline_days = max(stale_days, int((now_dt - ls_utc).total_seconds() // 86400))
                    if is_rand:
                        randomized_stale += 1
                    v_key = "Randomized MAC" if is_rand else (vendor or "Unknown")
                    stale_vendor_counts[v_key] = stale_vendor_counts.get(v_key, 0) + 1

                    if longest_offline is None or offline_days > longest_offline["offline_days"]:
                        longest_offline = {
                            "id": dev_id, "name": label, "ip": ip,
                            "offline_days": offline_days,
                            "last_seen": ls_utc.isoformat(),
                        }

                    stale_devices.append({
                        "id": dev_id,
                        "ip": ip,
                        "mac": mac,
                        "name": name,
                        "display_name": display_name,
                        "device_type": device_type,
                        "vendor": vendor,
                        "icon": icon,
                        "brand": brand,
                        "brand_icon": brand_icon,
                        "status": status,
                        "is_trusted": bool(is_trusted),
                        "is_randomized_mac": is_rand,
                        "offline_days": offline_days,
                        "first_seen": fs_utc.isoformat() if fs_utc else None,
                        "last_seen": ls_utc.isoformat(),
                    })

            new_devices.sort(key=lambda d: d["first_seen"] or "", reverse=True)
            stale_devices.sort(key=lambda d: d["offline_days"], reverse=True)

            if oldest_device:
                oldest_device.pop("_ts", None)
            if newest_device:
                newest_device.pop("_ts", None)

            top_stale_vendors = [
                {"vendor": k, "count": v}
                for k, v in sorted(stale_vendor_counts.items(), key=lambda kv: kv[1], reverse=True)[:5]
            ]

            avg_age = round(sum(age_days_list) / len(age_days_list), 1) if age_days_list else 0.0

            return {
                "stale_days": stale_days,
                "summary": {
                    "total": total,
                    "online": online,
                    "offline": offline,
                    "trusted": trusted,
                    "untrusted": total - trusted,
                    "new_24h": new_24h,
                    "new_7d": len(new_devices),
                    "stale_count": len(stale_devices),
                    "randomized_mac_count": randomized_total,
                    "randomized_stale_count": randomized_stale,
                    "avg_fleet_age_days": avg_age,
                },
                "new_devices": new_devices,
                "stale_devices": stale_devices,
                "facts": {
                    "oldest_device": oldest_device,
                    "newest_device": newest_device,
                    "longest_offline": longest_offline,
                    "age_buckets": age_buckets,
                    "top_stale_vendors": top_stale_vendors,
                },
            }
        finally:
            conn.close()

    return await asyncio.to_thread(query)


@router.get("/merge-suggestions")
async def get_merge_suggestions():
    """Detect likely duplicate devices caused by randomized MAC rotation."""
    def query():
        conn = get_connection()
        try:
            rows = conn.execute("""
                SELECT id, ip, mac, name, display_name, device_type, vendor, status, first_seen, last_seen
                FROM devices
                WHERE mac IS NOT NULL
            """).fetchall()

            def _norm_host(name_val, display_val):
                raw = (display_val or name_val or "").strip().lower()
                if not raw or raw in ("unknown", "unnamed", "localhost") or raw.replace(".", "").isdigit():
                    return ""
                return raw.split(".")[0]

            devices = []
            for r in rows:
                devices.append({
                    "id": r[0], "ip": r[1], "mac": r[2], "name": r[3], "display_name": r[4],
                    "label": r[4] or r[3] or r[1],
                    "device_type": r[5], "vendor": r[6], "status": r[7],
                    "first_seen": _as_utc(r[8]), "last_seen": _as_utc(r[9]),
                    "norm_host": _norm_host(r[3], r[4]),
                    "is_randomized": _is_randomized_mac(r[2]),
                })

            suggestions = []
            seen_pairs = set()
            for i, a in enumerate(devices):
                for b in devices[i + 1:]:
                    if a["mac"] == b["mac"]:
                        continue
                    pair_key = tuple(sorted((a["id"], b["id"])))
                    if pair_key in seen_pairs:
                        continue

                    # Prefer merging an offline / older randomized-MAC record into an online / newer target
                    if a["status"] == "online" and b["status"] == "online":
                        continue
                    if not (a["is_randomized"] or b["is_randomized"]):
                        # Allow non-randomized only on exact normalized hostname match
                        if not (a["norm_host"] and a["norm_host"] == b["norm_host"]):
                            continue

                    score = 0
                    reasons = []
                    if a["norm_host"] and a["norm_host"] == b["norm_host"]:
                        score += 65
                        reasons.append(f"Same hostname ({a['norm_host']})")
                    if a["is_randomized"] or b["is_randomized"]:
                        score += 20
                        reasons.append("Randomized MAC")
                    if a["device_type"] and a["device_type"] == b["device_type"] and a["device_type"] != "unknown":
                        score += 10
                        reasons.append(f"Same type ({a['device_type']})")
                    if a["vendor"] and a["vendor"] == b["vendor"] and a["vendor"] != "Unknown":
                        score += 10
                        reasons.append(f"Same vendor ({a['vendor']})")

                    if score < 70:
                        continue

                    seen_pairs.add(pair_key)
                    # Choose target = online device (or most recently seen)
                    a_rank = (1 if a["status"] == "online" else 0, a["last_seen"] or datetime.min.replace(tzinfo=timezone.utc))
                    b_rank = (1 if b["status"] == "online" else 0, b["last_seen"] or datetime.min.replace(tzinfo=timezone.utc))
                    target, source = (a, b) if a_rank >= b_rank else (b, a)

                    suggestions.append({
                        "confidence": min(99, score),
                        "reasons": reasons,
                        "target": {
                            "id": target["id"], "name": target["label"], "ip": target["ip"],
                            "mac": target["mac"], "status": target["status"],
                            "is_randomized": target["is_randomized"],
                            "last_seen": target["last_seen"].isoformat() if target["last_seen"] else None,
                        },
                        "source": {
                            "id": source["id"], "name": source["label"], "ip": source["ip"],
                            "mac": source["mac"], "status": source["status"],
                            "is_randomized": source["is_randomized"],
                            "last_seen": source["last_seen"].isoformat() if source["last_seen"] else None,
                        },
                    })

            suggestions.sort(key=lambda s: s["confidence"], reverse=True)
            return {"suggestions": suggestions[:20]}
        finally:
            conn.close()

    return await asyncio.to_thread(query)


def _analyze_conflict(conn, ip: str, devs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Enrich an IP conflict with per-device evidence, a diagnosis, and recommended actions."""
    now = datetime.now(timezone.utc)
    ids = [d["id"] for d in devs]
    placeholders = ",".join("?" * len(ids))
    src_rows = conn.execute(
        f"SELECT device_id, source, last_seen, status FROM device_discovery_sources WHERE device_id IN ({placeholders})",
        ids,
    ).fetchall()
    sources: Dict[str, List[Dict[str, Any]]] = {}
    for sid, src, seen, st in src_rows:
        seen_dt = _as_utc(seen)
        sources.setdefault(sid, []).append({
            "source": src, "status": st,
            "last_seen": seen_dt.isoformat() if seen_dt else None,
        })

    for d in devs:
        seen = _as_utc(d["last_seen"])
        d["seconds_since_seen"] = int((now - seen).total_seconds()) if seen else None
        d["sources"] = sources.get(d["id"], [])
        # Locally-administered bit set => randomized/private MAC (phones, newer OSes)
        try:
            d["mac_randomized"] = bool(int(d["mac"].replace(":", "").replace("-", "")[:2], 16) & 0x02)
        except (ValueError, AttributeError):
            d["mac_randomized"] = False

    devs.sort(key=lambda d: (d["status"] != "online", d["seconds_since_seen"] if d["seconds_since_seen"] is not None else 10**12))
    online = [d for d in devs if d["status"] == "online"]
    all_static = all(d["ip_type"] in ("static", "reserved") for d in devs)
    any_static = any(d["ip_type"] in ("static", "reserved") for d in devs)
    randomized = [d for d in devs if d["mac_randomized"]]

    if len(online) > 1:
        severity, kind = "critical", "active"
        diagnosis = (f"{len(online)} devices are online right now claiming {ip}. "
                     "Traffic is likely intermittent for both.")
        actions = ["Move one device to a different IP (change its static IP, or reserve a free IP for it in the router's DHCP).",
                   "If one is a manually-set static IP inside the DHCP pool, move it outside the pool or add a DHCP reservation."]
        if all_static:
            actions.insert(0, "Both are static/reserved — two static assignments overlap; fix the duplicate entry on one device.")
    elif len(online) == 1:
        severity, kind = "low", "stale"
        stale = [d for d in devs if d["status"] != "online"]
        diagnosis = (f"Only {online[0]['name']} is online on {ip}. "
                     f"{len(stale)} other record(s) are offline — most likely stale leftovers from an earlier lease.")
        actions = [f"Remove or merge the stale record(s): {', '.join(d['name'] for d in stale)}."]
        if randomized:
            actions.append("A randomized (private) MAC is involved — the same physical device may appear twice. Merge the records, or disable private Wi-Fi address for this network on the device.")
    else:
        severity, kind = "info", "historical"
        diagnosis = f"No device on {ip} is currently online; these are old records that collided historically."
        actions = ["Clean up the outdated records if the devices no longer exist."]
        if randomized:
            actions.append("Randomized MACs present — likely one device seen under different private addresses.")

    if any_static and kind != "active":
        actions.append("A static/reserved record owns this IP — keep it and delete the dynamic duplicate.")

    return {
        "ip": ip, "devices": devs, "severity": severity, "kind": kind,
        "diagnosis": diagnosis, "actions": actions,
        "online_count": len(online), "record_count": len(devs),
    }


@router.get("/ipam")
async def get_ipam_overlay(subnet: Optional[str] = Query(default=None)):
    """Return IPAM metadata: reserved IPs, IP conflicts (multiple MACs sharing an IP), and DHCP pool hints."""
    def query():
        conn = get_connection()
        try:
            rows = conn.execute(
                "SELECT id, ip, mac, display_name, name, ip_type, status, last_seen, vendor, is_trusted FROM devices"
            ).fetchall()

            by_ip: Dict[str, List[Dict[str, Any]]] = {}
            reserved = []
            for r in rows:
                ip = r[1]
                if subnet and not ip.startswith(subnet.rstrip(".") + "."):
                    continue
                item = {
                    "id": r[0], "ip": ip, "mac": r[2],
                    "name": r[3] or r[4] or ip, "ip_type": r[5] or "dynamic",
                    "status": r[6],
                    "last_seen": r[7].isoformat() if hasattr(r[7], "isoformat") else r[7],
                    "vendor": r[8], "is_trusted": bool(r[9]),
                }
                by_ip.setdefault(ip, []).append(item)
                if item["ip_type"] in ("reserved", "static"):
                    reserved.append(item)

            conflicts = []
            for ip, devs in by_ip.items():
                macs = {d["mac"] for d in devs if d["mac"]}
                if len(macs) > 1:
                    conflicts.append(_analyze_conflict(conn, ip, devs))

            # Optional DHCP pool bounds from config if set
            pool = {"start": None, "end": None}
            try:
                p_row = conn.execute("SELECT value FROM config WHERE key = 'dhcp_pool_range'").fetchone()
                if p_row and p_row[0]:
                    parsed = json.loads(p_row[0])
                    if isinstance(parsed, dict):
                        pool = {"start": parsed.get("start"), "end": parsed.get("end")}
            except Exception:
                pass

            return {
                "reserved": reserved,
                "conflicts": conflicts,
                "dhcp_pool": pool,
            }
        finally:
            conn.close()

    return await asyncio.to_thread(query)


@router.get("/pending-offline")
def list_pending_offline():
    """Return live snapshot of devices currently buffered in the in-memory offline grace queue."""
    from app.services.devices import get_offline_grace_minutes, get_pending_offline
    from app.core.date_utils import now as utc_now

    pending = get_pending_offline()
    if not pending:
        return {"grace_minutes": get_offline_grace_minutes(), "items": []}

    conn = get_connection()
    try:
        grace_minutes = get_offline_grace_minutes(conn)
        grace_seconds = grace_minutes * 60
        now_dt = utc_now().replace(tzinfo=None)
        device_ids = list(pending.keys())
        placeholders = ",".join(["?"] * len(device_ids))
        rows = conn.execute(
            f"SELECT id, display_name, name, ip FROM devices WHERE id IN ({placeholders})",
            device_ids,
        ).fetchall()
        meta = {r[0]: {"name": r[1] or r[2] or r[3] or r[0], "ip": r[3]} for r in rows}

        items = []
        for did, first_ts in pending.items():
            if did not in meta:
                continue
            elapsed = max(0, int((now_dt - first_ts).total_seconds()))
            items.append({
                "device_id": did,
                "name": meta[did]["name"],
                "ip": meta[did]["ip"],
                "first_seen_offline": first_ts.isoformat(),
                "elapsed_seconds": elapsed,
                "grace_seconds": grace_seconds,
                "remaining_seconds": max(0, grace_seconds - elapsed),
            })
        items.sort(key=lambda x: x["remaining_seconds"])
        return {"grace_minutes": grace_minutes, "items": items}
    finally:
        conn.close()


@router.get("/{device_id}", response_model=DeviceRead)
async def get_device(device_id: str):
    def query():
        conn = get_connection()
        try:
            row = conn.execute(
                """
                SELECT d.id, d.ip, d.mac, d.name, d.display_name, d.device_type,
                       d.first_seen, d.last_seen, d.vendor, d.icon, d.open_ports, d.status, d.ip_type, d.attributes, d.is_trusted, d.brand, d.brand_icon, d.is_blocked,
                       (SELECT COUNT(*) FROM device_block_schedules s WHERE s.device_id = d.id AND s.enabled = TRUE) as schedule_count,
                       d.is_manual_block, d.is_scheduled_block, d.is_quota_exceeded, d.is_manual_unblock,
                       q.limit_bytes, q.current_usage, q.enabled as quota_enabled,
                       d.parent_id, d.watch_uptime, d.notes, d.tags, d.group_id
                FROM devices d
                LEFT JOIN device_quotas q ON d.id = q.device_id
                WHERE d.id = ?
                """,
                [device_id],
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Device not found")
            ports_rows = conn.execute("SELECT port, service, protocol FROM device_ports WHERE device_id = ? ORDER BY port", [device_id]).fetchall()
            detailed_ports = [{"port": r[0], "service": r[1], "protocol": r[2]} for r in ports_rows] if ports_rows else (json.loads(row[10]) if row[10] else [])
            
            # Traffic History for details (bounded to 24h, max 200 points)
            h_rows = conn.execute("""
                SELECT down_rate, up_rate, timestamp 
                FROM device_traffic_history 
                WHERE device_id = ? AND timestamp >= now() - INTERVAL '24 hours'
                ORDER BY timestamp DESC LIMIT 200
            """, [device_id]).fetchall()
            
            traffic = [{"down": hr[0], "up": hr[1], "timestamp": hr[2]} for hr in h_rows]
            traffic.sort(key=lambda x: x["timestamp"])

            vpn_rows = conn.execute(
                """
                SELECT id, provider, node_id, ip, hostname, os, client_version, last_seen, status, is_trusted
                FROM vpn_nodes
                WHERE device_id = ?
                """,
                [device_id],
            ).fetchall()
            vpn_nodes = [
                {
                    "id": vr[0],
                    "provider": vr[1],
                    "node_id": vr[2],
                    "ip": vr[3],
                    "hostname": vr[4],
                    "os": vr[5],
                    "client_version": vr[6],
                    "last_seen": vr[7].isoformat() if vr[7] else None,
                    "status": vr[8],
                    "is_trusted": bool(vr[9]),
                }
                for vr in vpn_rows
            ]

            upstream_src_row = conn.execute(
                """
                SELECT source FROM device_upstream_history
                WHERE device_id = ?
                ORDER BY changed_at DESC
                LIMIT 1
                """,
                [device_id],
            ).fetchone()
            upstream_source = upstream_src_row[0] if upstream_src_row else None

            return DeviceRead(
                id=row[0], ip=row[1], mac=row[2], name=row[3], display_name=row[4], device_type=row[5],
                first_seen=row[6], last_seen=row[7], vendor=row[8], icon=row[9],
                open_ports=detailed_ports, status=row[11],
                ip_type=row[12],
                attributes=json.loads(row[13]) if row[13] else {},
                is_trusted=row[14] if row[14] is not None else False,
                brand=row[15] if len(row) > 15 else None,
                brand_icon=row[16] if len(row) > 16 else None,
                is_blocked=row[17] if len(row) > 17 and row[17] is not None else False,
                has_schedule=(row[18] > 0) if len(row) > 18 and row[18] is not None else False,
                is_manual_block=row[19] if len(row) > 19 else False,
                is_scheduled_block=row[20] if len(row) > 20 else False,
                is_quota_exceeded=row[21] if len(row) > 21 else False,
                is_manual_unblock=row[22] if len(row) > 22 else False,
                quota={
                    "limit_bytes": row[23],
                    "current_usage": row[24],
                    "enabled": bool(row[25])
                } if len(row) > 23 and row[23] is not None else None,
                parent_id=row[26] if len(row) > 26 else None,
                watch_uptime=bool(row[27]) if len(row) > 27 and row[27] is not None else False,
                notes=row[28] if len(row) > 28 else None,
                tags=(json.loads(row[29]) if isinstance(row[29], str) else (row[29] or [])) if len(row) > 29 and row[29] else [],
                group_id=row[30] if len(row) > 30 else None,
                upstream_source=upstream_source,
                traffic_history=traffic,
                vpn_nodes=vpn_nodes
            )
        finally:
            conn.close()
    try:
        return await asyncio.to_thread(query)
    except HTTPException as e: raise e

class ReserveIpIn(BaseModel):
    ip: str = Field(..., min_length=7, max_length=45)
    leasetime: Optional[str] = Field(default=None, max_length=16)


def _get_openwrt_client_if_ready():
    conn = get_connection()
    try:
        row = conn.execute("SELECT config FROM integrations WHERE name = 'openwrt'").fetchone()
        v_row = conn.execute("SELECT value FROM config WHERE key = 'openwrt_verified'").fetchone()
        is_verified = (v_row[0] == "true") if v_row else False
        cfg = json.loads(row[0]) if row else None
    finally:
        conn.close()
    if not cfg or not cfg.get("enabled", True) or not is_verified:
        raise HTTPException(status_code=400, detail="OpenWrt integration is not enabled or verified.")
    from app.services.integrations.openwrt import OpenWRTClient
    return OpenWRTClient(cfg["url"], cfg["username"], cfg.get("password"))


def _check_ip_conflicts(device_id: str, mac_clean: str, target_ip: str, client) -> Dict[str, Any]:
    import ipaddress
    try:
        parsed = ipaddress.ip_address(target_ip.strip())
        if parsed.version != 4 or parsed.is_unspecified or parsed.is_multicast or parsed.is_loopback:
            raise ValueError("Invalid LAN IPv4 address.")
        ip_str = str(parsed)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid IPv4 address: {e}")

    mac_clean = mac_clean.lower()
    conflicts: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    # 0. Validate against router's LAN subnet & gateway IP (when available)
    lan_info = {}
    try:
        lan_info = client.get_lan_network() or {}
    except Exception:
        lan_info = {}
    router_ip = lan_info.get("ip")
    if not router_ip:
        try:
            from urllib.parse import urlparse
            host_part = urlparse(getattr(client, "base_url", "") or "").hostname
            if host_part:
                router_ip = str(ipaddress.ip_address(host_part))
        except Exception:
            router_ip = None
    if router_ip and ip_str == router_ip:
        conflicts.append({
            "source": "router_gateway",
            "message": f"{ip_str} is the OpenWrt router/gateway IP and cannot be reserved for another device.",
            "owner_name": "OpenWrt Router",
            "owner_mac": None,
        })
    if lan_info.get("cidr"):
        try:
            lan_net = ipaddress.ip_network(lan_info["cidr"], strict=False)
            if parsed not in lan_net:
                conflicts.append({
                    "source": "out_of_subnet",
                    "message": f"{ip_str} is outside the router LAN subnet ({lan_net}).",
                    "owner_name": None,
                    "owner_mac": None,
                })
            elif parsed == lan_net.network_address or parsed == lan_net.broadcast_address:
                conflicts.append({
                    "source": "reserved_subnet_addr",
                    "message": f"{ip_str} is the network/broadcast address of {lan_net}.",
                    "owner_name": None,
                    "owner_mac": None,
                })
        except ValueError:
            pass

    if _is_randomized_mac(mac_clean):
        warnings.append({
            "source": "randomized_mac",
            "message": "This MAC appears randomized (locally administered). Disable Private Wi-Fi Address on the device so this reservation sticks.",
            "owner_name": None,
            "owner_mac": mac_clean,
        })

    # 1. Check OpenWrt static reservations & active DHCP leases
    static_leases = client.get_static_leases() or {}
    dhcp_leases = client.get_dhcp_leases() or []

    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, COALESCE(display_name, name, ip, id), LOWER(mac), ip, status, ip_type FROM devices"
        ).fetchall()
    finally:
        conn.close()

    by_mac = {r[2]: {"id": r[0], "name": r[1], "ip": r[3], "status": r[4], "ip_type": r[5]} for r in rows if r[2]}

    for l_mac, lease in static_leases.items():
        l_mac_low = (l_mac or "").lower()
        if l_mac_low != mac_clean and lease.get("ip") == ip_str:
            owner = by_mac.get(l_mac_low)
            owner_label = owner["name"] if owner else (lease.get("hostname") or l_mac_low)
            conflicts.append({
                "source": "static_lease",
                "message": f"Already reserved on OpenWrt for {owner_label} ({l_mac_low}).",
                "owner_name": owner_label,
                "owner_mac": l_mac_low,
            })

    for lease in dhcp_leases:
        l_mac_low = (lease.get("mac") or "").lower()
        if l_mac_low and l_mac_low != mac_clean and lease.get("ip") == ip_str:
            owner = by_mac.get(l_mac_low)
            owner_label = owner["name"] if owner else (lease.get("hostname") or l_mac_low)
            conflicts.append({
                "source": "active_lease",
                "message": f"Currently leased via DHCP to {owner_label} ({l_mac_low}).",
                "owner_name": owner_label,
                "owner_mac": l_mac_low,
            })

    for r_id, r_name, r_mac, r_ip, r_status, _r_ip_type in rows:
        if r_id == device_id or (r_mac and r_mac == mac_clean):
            continue
        if r_ip == ip_str:
            if r_status == "online":
                if not any(c.get("owner_mac") == r_mac for c in conflicts):
                    conflicts.append({
                        "source": "online_device",
                        "message": f"Currently in use by online device {r_name} ({r_mac or 'no MAC'}).",
                        "owner_name": r_name,
                        "owner_mac": r_mac,
                    })
            else:
                warnings.append({
                    "source": "offline_device",
                    "message": f"Previously used by offline device {r_name} ({r_mac or 'no MAC'}).",
                    "owner_name": r_name,
                    "owner_mac": r_mac,
                })

    current_reservation = static_leases.get(mac_clean, {}).get("ip")
    status = "conflict" if conflicts else ("warning" if warnings else "free")
    return {
        "ip": ip_str,
        "available": len(conflicts) == 0,
        "status": status,
        "current_reservation": current_reservation,
        "conflicts": conflicts,
        "warnings": warnings,
    }


@router.get("/{device_id}/check-ip")
async def check_device_ip_availability(device_id: str, ip: str = Query(..., min_length=7)):
    """Check whether an IPv4 address is free to reserve for this device on OpenWrt."""
    def _load_dev():
        conn = get_connection()
        try:
            return conn.execute("SELECT id, mac, ip FROM devices WHERE id = ?", [device_id]).fetchone()
        finally:
            conn.close()

    dev = await asyncio.to_thread(_load_dev)
    if not dev:
        raise HTTPException(status_code=404, detail="Device not found")
    from app.services.devices import format_mac
    mac_clean = format_mac(dev[1]) if dev[1] else ""
    if not mac_clean:
        raise HTTPException(status_code=400, detail="Device does not have a valid MAC address.")

    client = await asyncio.to_thread(_get_openwrt_client_if_ready)
    return await asyncio.to_thread(_check_ip_conflicts, device_id, mac_clean, ip, client)


@router.post("/{device_id}/reserve-ip")
async def reserve_device_ip(device_id: str, body: ReserveIpIn):
    """Reserve a specific (current or custom) IPv4 for a device on OpenWrt after live conflict checks."""
    def _load_dev():
        conn = get_connection()
        try:
            return conn.execute(
                "SELECT id, mac, ip, display_name, name FROM devices WHERE id = ?", [device_id]
            ).fetchone()
        finally:
            conn.close()

    dev = await asyncio.to_thread(_load_dev)
    if not dev:
        raise HTTPException(status_code=404, detail="Device not found")
    from app.services.devices import format_mac
    mac_clean = format_mac(dev[1]) if dev[1] else ""
    if not mac_clean:
        raise HTTPException(status_code=400, detail="Device does not have a valid MAC address.")

    client = await asyncio.to_thread(_get_openwrt_client_if_ready)
    check = await asyncio.to_thread(_check_ip_conflicts, device_id, mac_clean, body.ip, client)
    if not check["available"]:
        msg = " ".join(c["message"] for c in check["conflicts"])
        raise HTTPException(status_code=409, detail=msg or f"IP {check['ip']} is not available.")

    hostname = dev[3] or dev[4] or None
    try:
        await asyncio.to_thread(client.reserve_ip, mac_clean, check["ip"], hostname, True, body.leasetime)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"OpenWrt reservation failed: {e}")

    def _mark_reserved():
        with get_db_lock():
            conn = get_connection()
            try:
                conn.execute("UPDATE devices SET ip_type = 'reserved' WHERE id = ?", [device_id])
                commit(conn)
            finally:
                conn.close()

    await asyncio.to_thread(_mark_reserved)
    return {
        "status": "success",
        "reserved_ip": check["ip"],
        "replaced_ip": check["current_reservation"],
        "device": await get_device(device_id),
    }


@router.post("/{device_id}/unreserve-ip")
async def unreserve_device_ip(device_id: str):
    """Remove any static DHCP lease for this device's MAC on OpenWrt and mark it dynamic."""
    def _load_dev():
        conn = get_connection()
        try:
            return conn.execute("SELECT id, mac FROM devices WHERE id = ?", [device_id]).fetchone()
        finally:
            conn.close()

    dev = await asyncio.to_thread(_load_dev)
    if not dev:
        raise HTTPException(status_code=404, detail="Device not found")
    from app.services.devices import format_mac
    mac_clean = format_mac(dev[1]) if dev[1] else ""
    if not mac_clean:
        raise HTTPException(status_code=400, detail="Device does not have a valid MAC address.")

    client = await asyncio.to_thread(_get_openwrt_client_if_ready)
    try:
        await asyncio.to_thread(client.unreserve_ip, mac_clean)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"OpenWrt unreserve failed: {e}")

    def _mark_dynamic():
        with get_db_lock():
            conn = get_connection()
            try:
                conn.execute("UPDATE devices SET ip_type = 'dynamic' WHERE id = ?", [device_id])
                commit(conn)
            finally:
                conn.close()

    await asyncio.to_thread(_mark_dynamic)
    return {"status": "success", "device": await get_device(device_id)}


@router.patch("/{device_id}", response_model=DeviceRead)
async def update_device_by_patch(device_id: str, update_data: DeviceUpdate):
    fields = update_data.model_dump(exclude_unset=True)
    if not fields: raise HTTPException(status_code=400, detail="No fields provided for update")
    
    # If attributes is a dict, stringify it for the service/DB
    if fields.get("attributes") is not None:
        if isinstance(fields["attributes"], dict):
            fields["attributes"] = json.dumps(fields["attributes"])
        elif not isinstance(fields["attributes"], str):
            fields["attributes"] = json.dumps(fields["attributes"])
        
    try:
        updated_device = await update_device_fields(device_id, fields)
        if not updated_device: raise HTTPException(status_code=404, detail="Device not found")
        return await get_device(device_id)
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.put("/{device_id}", response_model=DeviceRead)
async def update_device_by_put(device_id: str, update_data: DeviceUpdate):
    """Identical to PATCH to support frontend axios.put calls."""
    try:
        return await update_device_by_patch(device_id, update_data)
    except HTTPException as e:
        raise e


@router.get("/export/json")
async def export_devices():
    return await _internal_list_devices(limit=-1)

@router.post("/import/json")
async def import_devices(devices_data: List[DeviceRead]):
    def sync_import():
        conn = get_connection()
        try:
            count = 0
            from app.services.devices import format_mac
            for d in devices_data:
                # Store as string in DB
                attrs_raw = json.dumps(d.attributes) if d.attributes else "{}"
                norm_mac = format_mac(d.mac) or None if d.mac else None
                conn.execute(
                    """
                    INSERT INTO devices 
                    (id, ip, mac, name, display_name, device_type, first_seen, last_seen, vendor, icon, status, ip_type, open_ports, attributes, is_trusted)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (id) DO UPDATE SET
                        ip = EXCLUDED.ip,
                        mac = EXCLUDED.mac,
                        name = EXCLUDED.name,
                        display_name = EXCLUDED.display_name,
                        device_type = EXCLUDED.device_type,
                        first_seen = EXCLUDED.first_seen,
                        last_seen = EXCLUDED.last_seen,
                        vendor = EXCLUDED.vendor,
                        icon = EXCLUDED.icon,
                        status = EXCLUDED.status,
                        ip_type = EXCLUDED.ip_type,
                        open_ports = EXCLUDED.open_ports,
                        attributes = EXCLUDED.attributes,
                        is_trusted = EXCLUDED.is_trusted
                    """,
                    [
                        d.id, d.ip, norm_mac, d.name, d.display_name, d.device_type,
                        d.first_seen, d.last_seen, d.vendor, d.icon, d.status, d.ip_type, json.dumps(d.open_ports), attrs_raw, d.is_trusted
                    ]
                )
                count += 1
            from app.core.db import commit
            commit()
            return count
        finally:
            conn.close()
    count = await asyncio.to_thread(sync_import)
    return {"status": "success", "imported": count}

@router.delete("/")
async def delete_all_devices():
    def sync_delete_all():
        conn = get_connection()
        try:
            for tbl in (
                "device_ports",
                "device_status_history",
                "device_upstream_history",
                "device_traffic_history",
                "device_traffic_hourly",
                "device_discovery_sources",
                "device_quotas",
                "device_block_schedules",
                "wifi_signal_history",
                "wifi_signal_hourly",
                "devices",
            ):
                try:
                    conn.execute(f"DELETE FROM {tbl}")
                except Exception:
                    pass
            try:
                conn.execute("UPDATE vpn_nodes SET device_id = NULL")
            except Exception:
                pass
            from app.core.db import commit
            commit()
        finally:
            conn.close()
        _cleanup_dns_for_devices(device_id=None)
    await asyncio.to_thread(sync_delete_all)
    return {"status": "success", "message": "All devices deleted"}

def _cleanup_dns_for_devices(device_id: Optional[str]) -> None:
    """Remove device DNS history from dns_logs.duckdb if that database exists."""
    from pathlib import Path
    from app.core.config import get_settings
    from app.core.dns_db import commit_dns, get_dns_connection

    dns_path = Path(get_settings().db_path).parent / "dns_logs.duckdb"
    if not dns_path.exists():
        return
    conn_dns = get_dns_connection()
    try:
        if device_id is None:
            conn_dns.execute("DELETE FROM dns_logs")
            conn_dns.execute("DELETE FROM dns_device_hourly")
        else:
            conn_dns.execute("DELETE FROM dns_logs WHERE device_id = ?", [device_id])
            conn_dns.execute("DELETE FROM dns_device_hourly WHERE device_id = ?", [device_id])
        commit_dns()
    except Exception:
        pass
    finally:
        conn_dns.close()

@router.delete("/{device_id}")
async def delete_device(device_id: str):
    def sync_delete():
        conn = get_connection()
        try:
            row = conn.execute("SELECT id FROM devices WHERE id = ?", [device_id]).fetchone()
            if not row: raise HTTPException(status_code=404, detail="Device not found")
            conn.execute("DELETE FROM device_ports WHERE device_id = ?", [device_id])
            conn.execute("DELETE FROM device_status_history WHERE device_id = ?", [device_id])
            conn.execute("DELETE FROM device_upstream_history WHERE device_id = ?", [device_id])
            conn.execute("DELETE FROM device_traffic_history WHERE device_id = ?", [device_id])
            conn.execute("DELETE FROM device_traffic_hourly WHERE device_id = ?", [device_id])
            conn.execute("DELETE FROM device_discovery_sources WHERE device_id = ?", [device_id])
            conn.execute("DELETE FROM device_quotas WHERE device_id = ?", [device_id])
            conn.execute("DELETE FROM device_block_schedules WHERE device_id = ?", [device_id])
            conn.execute("DELETE FROM wifi_signal_history WHERE device_id = ?", [device_id])
            conn.execute("DELETE FROM wifi_signal_hourly WHERE device_id = ?", [device_id])
            conn.execute("UPDATE vpn_nodes SET device_id = NULL WHERE device_id = ?", [device_id])
            conn.execute("UPDATE devices SET parent_id = NULL WHERE parent_id = ?", [device_id])
            conn.execute("DELETE FROM devices WHERE id = ?", [device_id])
            from app.core.db import commit
            commit()
        finally:
            conn.close()
        _cleanup_dns_for_devices(device_id=device_id)
    try:
        await asyncio.to_thread(sync_delete)
        return {"status": "success", "message": f"Device {device_id} deleted"}
    except HTTPException as e: raise e

@router.post("/{device_id}/merge")
async def merge_device_endpoint(device_id: str, payload: DeviceMergeRequest):
    from app.services.devices import merge_devices
    try:
        return await asyncio.to_thread(merge_devices, device_id, payload.source_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.post("/onboard")
async def onboard_discovered_device(data: Dict[str, Any], current_user: Any = Depends(get_current_user)):
    """
    Onboard a newly discovered device. 
    Triggers an immediate deep scan.
    """
    import ipaddress, re
    ip = data.get("ip")
    mac = data.get("mac")
    hostname = data.get("hostname")
    
    if not ip or not mac:
        raise HTTPException(status_code=400, detail="IP and MAC are required")
    try:
        ipaddress.ip_address(str(ip))
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid IP address")
    if not re.match(r"^([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}$", str(mac)):
        raise HTTPException(status_code=400, detail="Invalid MAC address")
    
    from app.services.devices import upsert_device_from_scan
    from app.services.scans import scan_device
    
    # 1. Immediate simple upsert
    device_id = await upsert_device_from_scan(ip, mac, hostname, [])
    
    # 2. Trigger deep scan in background
    asyncio.create_task(scan_device(device_id, ip))
    
    return {"status": "success", "device_id": device_id}

@router.post("/{device_id}/lookup-vendor")
async def lookup_device_vendor(device_id: str, save: bool = Query(False), current_user: Any = Depends(get_current_user)):
    """
    On-demand MAC vendor lookup for a device.
    If save=true, persists the result in the database and updates device classification.
    """
    def get_mac():
        conn = get_connection()
        try:
            row = conn.execute("SELECT mac, is_trusted FROM devices WHERE id = ?", [device_id]).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Device not found")
            return row[0], row[1]
        finally:
            conn.close()

    try:
        mac, is_trusted = await asyncio.to_thread(get_mac)
    except HTTPException as e:
        raise e

    if not mac or mac == "unknown":
        raise HTTPException(status_code=400, detail="Device has no valid MAC address")

    from app.utilities.mac_lookup import get_vendor_from_api
    vendor = await get_vendor_from_api(mac)
    
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found for this MAC signature")

    if save:
        def save_vendor():
            conn = get_connection()
            try:
                # Update vendor
                conn.execute("UPDATE devices SET vendor = ? WHERE id = ?", [vendor, device_id])
                
                # Check if we should update display_name or brand based on classification
                row = conn.execute("SELECT ip, display_name, device_type, icon, brand, brand_icon, attributes FROM devices WHERE id = ?", [device_id]).fetchone()
                if row:
                    ip, display_name, current_type, current_icon, current_brand, current_brand_icon, attrs_json = row
                    attrs = json.loads(attrs_json) if attrs_json else {}
                    attrs["vendor"] = vendor
                    
                    from app.services.classification import classify_device
                    # Attempt classification with new vendor
                    classification = classify_device(
                        hostname=display_name,
                        vendor=vendor,
                        ports=[],
                        page_title=attrs.get("web_title")
                    )
                    
                    updates = []
                    params = []
                    
                    # Update brand/brand_icon if not user customized
                    if not current_brand:
                        new_brand = classification.get("brand")
                        new_brand_icon = classification.get("brand_icon")
                        if new_brand:
                            updates.append("brand = ?, brand_icon = ?")
                            params.extend([new_brand, new_brand_icon])
                            
                    # Update type/icon if generic/unknown
                    if not current_type or current_type == "unknown" or current_type == "Generic" or current_icon == "help-circle":
                        updates.append("device_type = ?, icon = ?")
                        params.extend([classification["type"], classification["icon"]])
                        
                    updates.append("attributes = ?")
                    params.append(json.dumps(attrs))
                    
                    if updates:
                        params.append(device_id)
                        conn.execute(f"UPDATE devices SET {', '.join(updates)} WHERE id = ?", params)
                
                from app.core.db import commit
                commit()
            finally:
                conn.close()
                
        await asyncio.to_thread(save_vendor)

    return {"status": "success", "vendor": vendor}


@router.get("/{device_id}/upstream-history")
async def get_device_upstream_history(
    device_id: str,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
):
    def query():
        conn = get_connection()
        try:
            exists = conn.execute("SELECT 1 FROM devices WHERE id = ?", [device_id]).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="Device not found")

            rows = conn.execute(
                """
                SELECT
                    h.id,
                    h.from_parent_id,
                    COALESCE(fp.display_name, fp.name, fp.ip) AS from_parent_name,
                    h.to_parent_id,
                    COALESCE(tp.display_name, tp.name, tp.ip) AS to_parent_name,
                    h.connection_type,
                    h.band,
                    h.rssi,
                    h.source,
                    h.changed_at
                FROM device_upstream_history h
                LEFT JOIN devices fp ON h.from_parent_id = fp.id
                LEFT JOIN devices tp ON h.to_parent_id = tp.id
                WHERE h.device_id = ?
                ORDER BY h.changed_at DESC
                LIMIT ?
                """,
                [device_id, limit],
            ).fetchall()

            def _resolve_name(parent_id, resolved_name):
                if not parent_id:
                    return "Main Gateway"
                return resolved_name or "Deleted device"

            items = [
                {
                    "id": r[0],
                    "from_parent_id": r[1],
                    "from_parent_name": _resolve_name(r[1], r[2]),
                    "to_parent_id": r[3],
                    "to_parent_name": _resolve_name(r[3], r[4]),
                    "connection_type": r[5],
                    "band": r[6],
                    "rssi": r[7],
                    "source": r[8],
                    "changed_at": r[9].isoformat() if r[9] else None,
                }
                for r in rows
            ]
            return {"device_id": device_id, "items": items}
        finally:
            conn.close()

    try:
        return await asyncio.to_thread(query)
    except HTTPException as e:
        raise e


@router.get("/{device_id}/access-status", response_model=DeviceAccessStatus)
async def get_device_access_status(device_id: str):
    def query():
        conn = get_connection()
        try:
            row = conn.execute("""
                SELECT ip, mac, is_blocked, is_manual_block, is_scheduled_block, is_quota_exceeded, is_manual_unblock
                FROM devices
                WHERE id = ?
            """, [device_id]).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Device not found")
            
            ip, mac, is_blocked, manual, scheduled, quota, manual_unblock = row
            
            active_blocks = []
            if manual:
                active_blocks.append("MANUAL")
            if scheduled:
                active_blocks.append("SCHEDULE")
            if quota:
                active_blocks.append("QUOTA")
                
            return DeviceAccessStatus(
                device_id=device_id,
                mac=mac,
                ip=ip,
                is_blocked=bool(is_blocked),
                is_manual_block=bool(manual),
                is_scheduled_block=bool(scheduled),
                is_quota_exceeded=bool(quota),
                is_manual_unblock=bool(manual_unblock),
                active_blocks=active_blocks
            )
        finally:
            conn.close()
            
    try:
        return await asyncio.to_thread(query)
    except HTTPException as e:
        raise e

