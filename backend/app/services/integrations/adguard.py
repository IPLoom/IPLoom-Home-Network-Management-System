
import logging
import requests
import json
import os
from datetime import datetime, timezone, timedelta
from app.core.date_utils import now as utc_now, parse_iso_utc
from app.core.config import get_settings
from app.core.db import get_connection, commit
from app.core.dns_db import get_dns_connection, commit_dns
from app.core.task_logger import log_task_event
from app.services.integrations import validate_integration_url
import time

logger = logging.getLogger(__name__)

class AdguardClient:
    def __init__(self, base_url, username, password):
        validate_integration_url(base_url)
        self.base_url = base_url.rstrip('/')
        self.username = username
        self.password = password
        self.session = requests.Session()
        if password:
            # Default to 'admin' if username is missing but password is provided
            self.session.auth = (username or "admin", password)

    def test_connection(self):
        """Check if Adguard is reachable and auth works"""
        try:
            # Use /control/status to verify we can actually read data (requires auth)
            resp = self.session.get(f"{self.base_url}/control/status", timeout=5)
            
            if resp.status_code == 401:
                raise Exception("Authentication failed: Invalid username or password")
                
            resp.raise_for_status()
            
            # Verify it's actually AdGuard by checking JSON structure
            data = resp.json()
            if "version" not in data:
                raise Exception("Response received but it doesn't look like an AdGuard Home instance")
                
            return True
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 401:
                raise Exception("Authentication failed: Invalid username or password")
            logger.error(f"Adguard connection failed: HTTP {e.response.status_code}")
            raise Exception(f"HTTP Error {e.response.status_code}")
        except Exception as e:
            logger.error(f"Adguard connection failed: {e}")
            raise e

    def get_query_log(self, since_ts: float = 0.0, page_size: int = 1000, max_pages: int = 10):
        """Fetch recent query logs with `older_than` pagination up to `since_ts` (bounded for RPi RAM)."""
        try:
            stats_resp = self.session.get(f"{self.base_url}/control/stats", timeout=10)
            stats = stats_resp.json() if stats_resp.ok else {}

            all_logs = []
            older_than = None
            for _ in range(max_pages):
                params = {"limit": page_size}
                if older_than:
                    params["older_than"] = older_than
                resp = self.session.get(f"{self.base_url}/control/querylog", params=params, timeout=10)
                resp.raise_for_status()
                payload = resp.json()
                batch = payload.get("data", []) or []
                if not batch:
                    break
                all_logs.extend(batch)

                # Stop early once oldest item in this page is at/before last_sync_ts
                if since_ts > 0:
                    oldest_str = batch[-1].get("time")
                    try:
                        if oldest_str and parse_iso_utc(oldest_str).timestamp() <= since_ts:
                            break
                    except Exception:
                        pass

                next_cursor = payload.get("oldest")
                if not next_cursor or next_cursor == older_than or len(batch) < page_size:
                    break
                older_than = next_cursor

            return {"stats": stats, "logs": all_logs}
        except Exception as e:
            logger.error(f"Failed to fetch Adguard data: {e}")
            raise e

    def get_protection_status(self):
        """Fetch current protection status"""
        try:
            resp = self.session.get(f"{self.base_url}/control/status", timeout=5)
            resp.raise_for_status()
            return resp.json().get("protection_enabled", False)
        except Exception as e:
            logger.error(f"Failed to fetch Adguard protection status: {e}")
            raise e

    def set_protection(self, enabled: bool):
        """Toggle AdGuard protection"""
        try:
            resp = self.session.post(
                f"{self.base_url}/control/protection",
                json={"enabled": enabled},
                timeout=5
            )
            resp.raise_for_status()
            return True
        except Exception as e:
            logger.error(f"Failed to set Adguard protection: {e}")
            raise e

    def sync(self, force: bool = False):
        """Fetch data and update both DNS DB and Main DB
        :param force: Force sync even if not enabled
        :return: True if successful
        """
        logger.info("Starting Adguard sync...")
        log_task_event(
            task_type="adguard_sync", 
            event_type="started", 
            message="Starting AdGuard sync", 
            target="adguard"
        )
        
        start_time = time.time()
        total_queries = 0 # Initialize total_queries

        conn_main = get_connection()
        try:
            # 1. Get Configuration & Last Sync Time
            row = conn_main.execute("SELECT config FROM integrations WHERE name = 'adguard'").fetchone()
            if not row:
                logger.warning("Adguard integration not configured (no DB entry).")
                log_task_event(
                    task_type="adguard_sync", 
                    event_type="skipped", 
                    message="AdGuard integration not configured.", 
                    target="adguard",
                    level="WARNING"
                )
                return False

            config = json.loads(row[0])
            
            # Check if enabled
            if not force and not config.get("enabled", True):
                logger.info("Adguard sync skipped: integration not enabled.")
                log_task_event(
                    task_type="adguard_sync", 
                    event_type="skipped", 
                    message="AdGuard sync skipped: integration not enabled.", 
                    target="adguard"
                )
                return False

            last_sync_str = config.get("last_sync")
            last_sync_ts = 0
            if last_sync_str:
                try:
                    last_sync_ts = parse_iso_utc(last_sync_str).timestamp()
                except:
                    pass
            
            # 2. Fetch Data
            try:
                data = self.get_query_log(since_ts=last_sync_ts)
                logs = data["logs"]
                # Sort by time asc (API returns desc usually)
                logs.reverse() 
            except Exception as e:
                raise e # Propagate to worker
            
            # 3. Process Logs -> DNS DB
            conn_dns = get_dns_connection()
            new_last_sync_ts = last_sync_ts
            processed_count = 0
            
            # Pre-fetch devices for mapping (IP, Name, Display Name) + linked VPN node IPs
            device_map = {} # identifier -> device_id
            dev_rows = conn_main.execute("SELECT id, ip, name, display_name FROM devices").fetchall()
            for r in dev_rows:
                did, ip, name, display_name = r
                if ip: device_map[ip.lower()] = did
                if name: device_map[name.lower()] = did
                if display_name: device_map[display_name.lower()] = did
            try:
                vpn_rows = conn_main.execute("SELECT ip, device_id FROM vpn_nodes WHERE device_id IS NOT NULL AND ip IS NOT NULL").fetchall()
                for vpn_ip, did in vpn_rows:
                    device_map[vpn_ip.lower()] = did
            except Exception:
                pass
            
            # Cache for domain IDs to avoid DB hammered lookups
            domain_cache = {}
            ip_domain_updates = {}  # ip -> (domain, ts) for dns_ip_cache
            
            processed_device_stats = {} # device_id -> {queries: 0, blocked: 0}

            try:
                conn_dns.execute("BEGIN TRANSACTION")
                for item in logs:
                    # item format: { "time": "2023-...", "question": { "name": "..." }, "client": "1.2.3.4", "status": "FilteredBlackList", "elapsedMs": "..." }
                    ts_str = item.get("time")
                    # Parse timestamp (Adguard usually returns ISO 8601)
                    # Python 3.11+ supports fromisoformat("2023-10-10T10:10:10.123Z") usually
                    # If simplified parsing needed:
                    try:
                        ts = parse_iso_utc(ts_str)
                    except:
                        continue
                        
                    if ts.timestamp() <= last_sync_ts:
                        continue # Already processed
                    
                    if ts.timestamp() > new_last_sync_ts:
                        new_last_sync_ts = ts.timestamp()

                    # Extract Data
                    from app.services.dns_analysis import (
                        clean_domain,
                        extract_etld1,
                        compute_subdomain_depth,
                        classify_domain_category,
                        normalize_rcode,
                        normalize_client_proto,
                    )
                    domain = clean_domain(item.get("question", {}).get("name", ""))
                    if not domain: continue
                    
                    client_ip = item.get("client")
                    status = item.get("status", "OK") 
                    reason = item.get("reason", "")
                    query_type = item.get("question", {}).get("type", "A") # e.g. 'A', 'AAAA', 'PTR'
                    
                    result_obj = item.get("result", {}) or {}
                    
                    is_filtered_flag = result_obj.get("IsFiltered") or result_obj.get("is_filtered", False)
                    result_reason = str(result_obj.get("Reason", result_obj.get("reason", "")))
                    raw_rules = result_obj.get("Rules") or result_obj.get("rules") or item.get("rules")
                    single_rule = result_obj.get("Rule") or result_obj.get("rule") or item.get("rule")
                    has_rules = bool(raw_rules or single_rule)
                    filter_rule = None
                    if single_rule:
                        filter_rule = str(single_rule)
                    elif isinstance(raw_rules, list) and raw_rules:
                        first_r = raw_rules[0]
                        filter_rule = str(first_r.get("text") or first_r.get("Text") or first_r) if isinstance(first_r, dict) else str(first_r)
                    
                    is_blocked = (
                        bool(is_filtered_flag) or
                        status in ["FilteredBlackList", "SafeBrowsing", "ParentalControl", "Blocked", "FilteredBlockedService"] or
                        (status.startswith("Filtered") and status != "FilteredSafeSearch") or
                        reason in ["FilteredBlackList", "SafeBrowsing", "ParentalControl", "Blocked", "FilteredBlockedService"] or
                        (reason.startswith("Filtered") and reason != "FilteredSafeSearch") or
                        (bool(item.get("filterId")) and ("Filtered" in status or "Filtered" in reason)) or
                        (result_reason in ["FilteredBlackList", "FilteredBlockedService", "3", "10"]) or
                        (has_rules and result_reason not in ["0", "NotFilteredNotFound", ""] and reason not in ["0", "NotFilteredNotFound", "", "NotFilteredWhiteList"])
                    )
                    try:
                        elapsed = int(round(float(item.get("elapsedMs") or 0)))
                    except (ValueError, TypeError):
                        elapsed = 0
                    
                    rcode = normalize_rcode(status)
                    cached = bool(item.get("cached", False))
                    upstream = (item.get("upstream") or "").strip() or None
                    client_proto = normalize_client_proto(item.get("client_proto"))
                    etld1 = extract_etld1(domain)
                    sub_depth = compute_subdomain_depth(domain, etld1)
                    dom_len = len(domain)
                    category = classify_domain_category(domain, fallback=(reason or result_reason or None), is_blocked=is_blocked)
                    
                    # Resolve Domain ID (avoid UPDATE on FK-referenced dns_domains rows — DuckDB treats UPDATE as DELETE+INSERT)
                    if domain not in domain_cache:
                        d_row = conn_dns.execute("SELECT id FROM dns_domains WHERE domain = ?", [domain]).fetchone()
                        if d_row:
                            d_id = d_row[0]
                        else:
                            conn_dns.execute(
                                """
                                INSERT INTO dns_domains (domain, category, is_blocked, first_seen, last_seen, etld1, subdomain_depth, domain_len)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?) RETURNING id
                                """,
                                [domain, category, is_blocked, ts, ts, etld1, sub_depth, dom_len],
                            )
                            d_id = conn_dns.fetchone()[0]
                        domain_cache[domain] = d_id
                    else:
                        d_id = domain_cache[domain]
                    
                    # Resolve Device ID
                    device_id = device_map.get(client_ip.lower() if client_ip else "")
                    if not device_id:
                        logger.debug(f"DNS Sync: Could not map client '{client_ip}' to device ID. Map has {len(device_map)} devices.")
                    else:
                        logger.debug(f"DNS Sync: Mapped '{client_ip}' to device '{device_id}'")
                    
                    # Insert Log
                    conn_dns.execute("""
                        INSERT INTO dns_logs (
                            timestamp, device_id, domain_id, status, query_type, client_ip,
                            response_time, is_blocked, rcode, cached, upstream, client_proto, filter_rule
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, [ts, device_id, d_id, status, query_type, client_ip, elapsed, is_blocked, rcode, cached, upstream, client_proto, filter_rule])

                    # Cache resolved public A/AAAA answer IPs -> domain for conntrack byte attribution
                    if not is_blocked:
                        raw_answers = item.get("answer") or []
                        if isinstance(raw_answers, list):
                            for ans in raw_answers:
                                if not isinstance(ans, dict):
                                    continue
                                a_type = str(ans.get("type", "")).upper()
                                a_val = str(ans.get("value", "")).strip()
                                if a_type in ("A", "AAAA") and a_val:
                                    try:
                                        import ipaddress as _ipaddr
                                        parsed_ip = _ipaddr.ip_address(a_val)
                                        if parsed_ip.is_global:
                                            ip_domain_updates[str(parsed_ip)] = (domain, ts)
                                    except ValueError:
                                        pass
                    
                    processed_count += 1
                    total_queries += 1 # Increment total queries
                    
                    # Aggregation stats
                    if device_id:
                        if device_id not in processed_device_stats:
                            processed_device_stats[device_id] = {"queries": 0, "blocked": 0}
                        processed_device_stats[device_id]["queries"] += 1
                        if is_blocked:
                            processed_device_stats[device_id]["blocked"] += 1

                commit_dns(conn_dns)
                dns_write_ok = True
                logger.info(f"Adguard Sync: {processed_count} new entries.")

                # Update dns_ip_cache outside the main dns_logs transaction so a cache
                # error can never abort or roll back the DNS query batch.
                if ip_domain_updates:
                    try:
                        conn_dns.executemany(
                            """
                            INSERT INTO dns_ip_cache (ip, domain, last_seen)
                            VALUES (?, ?, ?)
                            ON CONFLICT (ip) DO UPDATE SET
                                domain = excluded.domain,
                                last_seen = excluded.last_seen
                            """,
                            [(ip_k, dom_v, ts_v.astimezone(timezone.utc).replace(tzinfo=None) if getattr(ts_v, "tzinfo", None) else ts_v) for ip_k, (dom_v, ts_v) in ip_domain_updates.items()],
                        )
                        commit_dns(conn_dns)
                    except Exception as ip_err:
                        logger.debug(f"Adguard Sync: failed to update dns_ip_cache: {ip_err}")
                
                # Update discovery sources for active devices in this sync batch
                for dev_id, d_stats in processed_device_stats.items():
                    if d_stats["queries"] > 0:
                        try:
                            conn_main.execute(
                                """
                                INSERT OR REPLACE INTO device_discovery_sources (device_id, source, last_seen, status, attributes)
                                VALUES (?, 'adguard', ?, 'online', ?)
                                """,
                                [dev_id, utc_now(), json.dumps({"queries_in_batch": d_stats["queries"], "blocked_in_batch": d_stats["blocked"]})]
                            )
                            from app.services.devices import recalculate_device_status
                            recalculate_device_status(conn_main, dev_id)
                        except Exception as e:
                            logger.error(f"Failed to update Adguard source for device {dev_id}: {e}")
            except Exception as e:
                dns_write_ok = False
                try:
                    conn_dns.execute("ROLLBACK")
                except Exception:
                    pass
                logger.error(f"Error during DNS DB operations: {e}")

            # 4. Update Main DB Stats (Devices)
            # We want "24h stats". 
            # Current approach: The 'processed_device_stats' is just the delta since last sync.
            # Real 24h stats need a query on dns_logs.duckdb.
            # Doing a big aggregate query on dns_logs every sync might be heavy?
            # Let's do it efficiently: Query DNS DB for 24h stats GROUP BY device_id
            
            try:
                logger.info("Calculating 24h stats...")
                one_day_ago = utc_now() - timedelta(days=1)
                
                stats_rows = conn_dns.execute("""
                    SELECT 
                        device_id, 
                        COUNT(*) as total, 
                        COUNT(CASE WHEN is_blocked = TRUE THEN 1 END) as blocked,
                        arg_max(timestamp, timestamp) as last_activity
                    FROM dns_logs 
                    WHERE timestamp > ? AND device_id IS NOT NULL
                    GROUP BY device_id
                """, [one_day_ago]).fetchall()
                
                # Update devices table
                for r in stats_rows:
                    dev_id, total, blocked, last_act = r
                    
                    stats_json = json.dumps({
                        "queries_24h": total,
                        "blocked_24h": blocked,
                        "last_activity": last_act.isoformat() if last_act else None
                    })
                    
                    max_retries = 3
                    for attempt in range(max_retries):
                        try:
                            conn_main.execute("UPDATE devices SET dns_stats = ? WHERE id = ?", [stats_json, dev_id])
                            break
                        except Exception as e:
                            if "write-write conflict" in str(e).lower() or "database is locked" in str(e).lower():
                                if attempt < max_retries - 1:
                                    time.sleep(1)
                                else:
                                    logger.error(f"Failed to update device {dev_id} stats after {max_retries} attempts: {e}")
                                    raise
                            else:
                                raise
                
                # 4. Update Main DB Cursor (advance last_sync only if DNS DB write succeeded)
                fresh_row = conn_main.execute("SELECT config FROM integrations WHERE name = 'adguard'").fetchone()
                fresh_config = json.loads(fresh_row[0]) if fresh_row and fresh_row[0] else dict(config)
                if locals().get("dns_write_ok", False):
                    fresh_config["last_sync"] = parse_iso_utc(datetime.fromtimestamp(new_last_sync_ts, tz=timezone.utc).isoformat()).isoformat()
                fresh_config["last_run"] = utc_now().isoformat()
                conn_main.execute("UPDATE integrations SET config = ? WHERE name = 'adguard'", [json.dumps(fresh_config)])
                
                commit(conn_main)
                
                # 5. Retention Cleanup (close BOTH conn_main and conn_dns BEFORE acquiring maintenance_lock to prevent lock-inversion)
                try:
                    from app.services.maintenance import get_retention_days, rollup_and_prune_dns, maintenance_lock
                    dns_retention_days = get_retention_days(conn_main, "retention_dns_days")
                    if dns_retention_days > 0:
                        if conn_main is not None:
                            conn_main.close()
                            conn_main = None
                        if conn_dns is not None:
                            conn_dns.close()
                            conn_dns = None
                        with maintenance_lock:
                            prune_conn = get_dns_connection()
                            try:
                                rollup_and_prune_dns(prune_conn, dns_retention_days)
                            finally:
                                prune_conn.close()
                except Exception as e:
                    logger.error(f"Error during retention cleanup: {e}")
                
            except Exception as e:
                logger.error(f"Error updating main DB stats: {e}")

            duration = int((time.time() - start_time) * 1000)
            if not locals().get("dns_write_ok", False):
                logger.warning("Adguard sync finished with DNS DB write error; cursor not advanced.")
                log_task_event(
                    task_type="adguard_sync",
                    event_type="failed",
                    message="AdGuard sync failed during DNS DB write; cursor not advanced.",
                    target="adguard",
                    duration_ms=duration,
                    details={"query_count": total_queries},
                    level="ERROR",
                )
                return False

            logger.info("Adguard sync completed successfully")
            
            log_task_event(
                task_type="adguard_sync", 
                event_type="completed", 
                message=f"AdGuard sync completed. Processed {total_queries} queries.", 
                target="adguard",
                duration_ms=duration,
                details={"query_count": total_queries}
            )
            
            return True

        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout, ConnectionError) as e:
            duration = int((time.time() - start_time) * 1000)
            logger.warning(f"AdGuard host unreachable ({self.base_url}): {e}")
            log_task_event(
                task_type="adguard_sync",
                event_type="failed",
                message=f"AdGuard unreachable ({self.base_url}): {e}",
                target="adguard",
                duration_ms=duration,
                level="WARNING",
            )
            return False
        except Exception as e:
            logger.error(f"Failed to fetch Adguard data: {e}")
            
            log_task_event(
                task_type="adguard_sync", 
                event_type="failed", 
                message=f"AdGuard sync failed: {str(e)}", 
                target="adguard",
                level="ERROR",
                details={"error": str(e)}
            )
            
            raise e
        finally:
            if 'conn_dns' in locals() and conn_dns is not None:
                conn_dns.close()
            if 'conn_main' in locals() and conn_main is not None:
                conn_main.close()
            try:
                self.session.close()
            except Exception:
                pass

    def get_custom_rules(self):
        """Fetch custom filtering rules"""
        try:
            resp = self.session.get(f"{self.base_url}/control/filtering/status", timeout=5)
            resp.raise_for_status()
            return resp.json().get("user_rules", [])
        except Exception as e:
            logger.error(f"Failed to fetch Adguard custom rules: {e}")
            raise e

    def set_custom_rules(self, rules: list[str]):
        """Overwrite custom filtering rules"""
        try:
            resp = self.session.post(
                f"{self.base_url}/control/filtering/set_rules",
                json={"rules": rules},
                timeout=5
            )
            resp.raise_for_status()
            return True
        except Exception as e:
            logger.error(f"Failed to set Adguard custom rules: {e}")
            raise e

    def get_rewrites(self) -> list:
        """Fetch local DNS rewrite entries from AdGuard Home."""
        resp = self.session.get(f"{self.base_url}/control/rewrite/list", timeout=5)
        resp.raise_for_status()
        return resp.json() or []

    def add_rewrite(self, domain: str, answer: str) -> bool:
        """Add a local DNS rewrite entry in AdGuard Home."""
        resp = self.session.post(
            f"{self.base_url}/control/rewrite/add",
            json={"domain": domain.strip(), "answer": answer.strip()},
            timeout=5,
        )
        resp.raise_for_status()
        return True

    def delete_rewrite(self, domain: str, answer: str) -> bool:
        """Delete a local DNS rewrite entry in AdGuard Home."""
        resp = self.session.post(
            f"{self.base_url}/control/rewrite/delete",
            json={"domain": domain.strip(), "answer": answer.strip()},
            timeout=5,
        )
        resp.raise_for_status()
        return True

    def check_host(self, domain: str) -> dict:
        """Run AdGuard /control/filtering/check_host and enrich with filter list names and trace steps."""
        from app.services.dns_analysis import classify_domain_category, clean_domain

        clean = clean_domain(domain)
        if not clean:
            raise ValueError("Domain is required")

        resp = self.session.get(
            f"{self.base_url}/control/filtering/check_host",
            params={"name": clean},
            timeout=5,
        )
        resp.raise_for_status()
        data = resp.json() or {}

        # Map filter_id -> filter name from /control/filtering/status (best effort)
        filter_names = {0: "Custom Filtering Rules"}
        try:
            st_resp = self.session.get(f"{self.base_url}/control/filtering/status", timeout=5)
            if st_resp.ok:
                st = st_resp.json() or {}
                for f in (st.get("filters") or []) + (st.get("whitelist_filters") or []):
                    fid = f.get("id")
                    if fid is not None:
                        filter_names[int(fid)] = f.get("name") or f.get("url") or f"Filter #{fid}"
        except Exception:
            pass

        reason = str(data.get("reason") or "NotFilteredNotFound")
        raw_rules = data.get("rules") or []
        matched_rules = []
        if isinstance(raw_rules, list) and raw_rules:
            for r in raw_rules:
                if isinstance(r, dict):
                    fid = r.get("filter_list_id", r.get("filter_id", 0))
                    matched_rules.append({
                        "rule": r.get("text") or r.get("rule") or "",
                        "filter_id": fid,
                        "filter_name": filter_names.get(int(fid), f"Filter #{fid}") if fid is not None else "Unknown",
                    })
        elif data.get("rule"):
            fid = data.get("filter_id", 0)
            matched_rules.append({
                "rule": str(data["rule"]),
                "filter_id": fid,
                "filter_name": filter_names.get(int(fid), f"Filter #{fid}") if fid is not None else "Custom Filtering Rules",
            })

        reason_low = reason.lower()
        if reason_low.startswith("rewrite"):
            action = "rewritten"
        elif reason_low.startswith("filtered") and reason_low != "filteredsafesearch":
            action = "blocked"
        else:
            action = "allowed"

        reason_labels = {
            "notfilterednotfound": "Allowed (No matching filter rule)",
            "notfilteredwhitelist": "Allowed by Exclusive Allowlist",
            "notfilterederror": "Allowed (Filter evaluation error)",
            "filteredblacklist": "Blocked by Filter List / Custom Rule",
            "filteredblockedservice": "Blocked by Blocked Services",
            "filteredsafebrowsing": "Blocked by Safe Browsing",
            "filteredparental": "Blocked by Parental Control",
            "filteredsafesearch": "Modified by Safe Search",
            "rewrite": "Rewritten by Local DNS Rewrite",
            "rewriteetc": "Rewritten by /etc/hosts",
            "rewriteautoip": "Rewritten (Auto IP)",
        }
        reason_label = reason_labels.get(reason_low, reason)

        cname = data.get("cname") or None
        ip_addrs = data.get("ip_addrs") or []
        service_name = data.get("service_name") or None

        steps = [f"Evaluated '{clean}' against AdGuard Home filtering engine."]
        if matched_rules:
            for mr in matched_rules:
                steps.append(f"Matched rule '{mr['rule']}' in {mr['filter_name']} (ID {mr['filter_id']}).")
        else:
            steps.append("No custom rule or blocklist entry matched.")
        if service_name:
            steps.append(f"Matched Blocked Service: {service_name}.")
        if cname:
            steps.append(f"CNAME target resolved: {cname}.")
        if ip_addrs:
            steps.append(f"Returned IP address(es): {', '.join(map(str, ip_addrs))}.")
        steps.append(f"Final decision: {action.upper()} — {reason_label} ({reason}).")

        if matched_rules:
            top = matched_rules[0]
            summary = f"{action.capitalize()} by rule '{top['rule']}' in {top['filter_name']}"
        elif service_name:
            summary = f"Blocked by Blocked Service '{service_name}'"
        else:
            summary = reason_label

        return {
            "domain": clean,
            "action": action,
            "reason": reason,
            "reason_label": reason_label,
            "summary": summary,
            "category": classify_domain_category(clean, fallback=reason, is_blocked=(action == "blocked")),
            "matched_rules": matched_rules,
            "cname": cname,
            "ip_addrs": ip_addrs,
            "service_name": service_name,
            "steps": steps,
        }


