"""Pi-hole v6 REST API client implementing BaseDNSProvider and feeding dns_logs.duckdb."""

import json
import logging
import time
from datetime import datetime, timedelta, timezone

import httpx

from app.core.date_utils import now as utc_now, parse_iso_utc
from app.core.db import get_connection, commit
from app.core.dns_db import get_dns_connection, commit_dns
from app.core.task_logger import log_task_event
from app.services.dns_analysis import (
    classify_domain_category,
    clean_domain,
    compute_subdomain_depth,
    extract_etld1,
    normalize_rcode,
)
from app.services.integrations import validate_integration_url
from app.services.integrations.providers import BaseDNSProvider

logger = logging.getLogger(__name__)

_BLOCKED_STATUSES = frozenset({
    "GRAVITY", "REGEX", "DENYLIST", "GRAVITY_CNAME", "REGEX_CNAME",
    "DENYLIST_CNAME", "EXTERNAL_BLOCKED_IP", "EXTERNAL_BLOCKED_NULL",
    "EXTERNAL_BLOCKED_NXRA", "EXTERNAL_BLOCKED_EDE15", "BLOCKED",
})


class PiHoleClient(BaseDNSProvider):
    def __init__(self, base_url: str, password: str = ""):
        validate_integration_url(base_url)
        self.base_url = base_url.rstrip("/")
        self.password = password or ""
        self.sid = None
        self.client = httpx.Client(timeout=10.0)

    def _authenticate(self) -> None:
        if self.sid:
            return
        resp = self.client.post(f"{self.base_url}/api/auth", json={"password": self.password})
        resp.raise_for_status()
        data = resp.json()
        session = data.get("session") or {}
        if not session.get("valid", False):
            raise Exception(session.get("message") or "Pi-hole authentication failed")
        self.sid = session.get("sid")

    def _headers(self) -> dict:
        return {"X-FTL-SID": self.sid} if self.sid else {}

    def _logout(self) -> None:
        if self.sid:
            try:
                self.client.delete(f"{self.base_url}/api/auth", headers=self._headers())
            except Exception:
                pass
            self.sid = None

    def test_connection(self) -> bool:
        try:
            self._authenticate()
            resp = self.client.get(f"{self.base_url}/api/stats/summary", headers=self._headers())
            resp.raise_for_status()
            data = resp.json()
            if "queries" not in data:
                raise Exception("Response does not look like a Pi-hole v6 instance")
            return True
        finally:
            self._logout()

    def get_protection_status(self) -> bool:
        try:
            self._authenticate()
            resp = self.client.get(f"{self.base_url}/api/dns/blocking", headers=self._headers())
            resp.raise_for_status()
            return resp.json().get("blocking") == "enabled"
        finally:
            self._logout()

    def set_protection(self, enabled: bool) -> bool:
        try:
            self._authenticate()
            resp = self.client.post(
                f"{self.base_url}/api/dns/blocking",
                json={"blocking": bool(enabled)},
                headers=self._headers(),
            )
            resp.raise_for_status()
            return True
        finally:
            self._logout()

    def get_queries(self, since_ts: float = 0.0, length: int = 2000) -> list:
        params = {"length": length}
        if since_ts > 0:
            params["from"] = int(since_ts)
        resp = self.client.get(f"{self.base_url}/api/queries", params=params, headers=self._headers())
        resp.raise_for_status()
        return resp.json().get("queries", []) or []

    def sync(self, force: bool = False) -> bool:
        start_time = time.time()
        conn_main = get_connection()
        conn_dns = None
        try:
            row = conn_main.execute("SELECT config FROM integrations WHERE name = 'pihole'").fetchone()
            if not row:
                return False
            config = json.loads(row[0])
            if not force and not config.get("enabled", True):
                return False

            last_sync_ts = 0.0
            if config.get("last_sync"):
                try:
                    last_sync_ts = parse_iso_utc(config["last_sync"]).timestamp()
                except Exception:
                    pass

            self._authenticate()
            queries = self.get_queries(since_ts=last_sync_ts)
            queries.sort(key=lambda q: float(q.get("time") or 0))

            device_map = {}
            for did, ip, name, dname in conn_main.execute("SELECT id, ip, name, display_name FROM devices").fetchall():
                if ip:
                    device_map[ip.lower()] = did
                if name:
                    device_map[name.lower()] = did
                if dname:
                    device_map[dname.lower()] = did

            conn_dns = get_dns_connection()
            domain_cache = {}
            new_last_sync_ts = last_sync_ts
            processed = 0

            conn_dns.execute("BEGIN TRANSACTION")
            try:
                for q in queries:
                    q_ts = float(q.get("time") or 0)
                    if q_ts <= last_sync_ts:
                        continue
                    if q_ts > new_last_sync_ts:
                        new_last_sync_ts = q_ts

                    ts = datetime.fromtimestamp(q_ts, tz=timezone.utc)
                    domain = clean_domain(q.get("domain"))
                    if not domain:
                        continue

                    client_obj = q.get("client")
                    client_ip = client_obj.get("ip") if isinstance(client_obj, dict) else (client_obj or "")
                    status = str(q.get("status") or "FORWARDED").upper()
                    is_blocked = status in _BLOCKED_STATUSES or "BLOCKED" in status
                    cached = status == "CACHE" or status == "CACHE_STALE"
                    query_type = str(q.get("type") or "A")
                    reply_obj = q.get("reply") or {}
                    rcode = normalize_rcode(reply_obj.get("type") if isinstance(reply_obj, dict) else status)
                    try:
                        elapsed = int(round(float(reply_obj.get("time", 0)) * 1000)) if isinstance(reply_obj, dict) else 0
                    except (ValueError, TypeError):
                        elapsed = 0
                    upstream = (q.get("upstream") or "").strip() or None
                    etld1 = extract_etld1(domain)
                    sub_depth = compute_subdomain_depth(domain, etld1)
                    cat = classify_domain_category(domain)

                    if domain not in domain_cache:
                        d_row = conn_dns.execute("SELECT id FROM dns_domains WHERE domain = ?", [domain]).fetchone()
                        if d_row:
                            d_id = d_row[0]
                            conn_dns.execute(
                                "UPDATE dns_domains SET last_seen = ?, first_seen = COALESCE(first_seen, ?), is_blocked = ?, etld1 = COALESCE(etld1, ?) WHERE id = ?",
                                [ts, ts, is_blocked, etld1, d_id],
                            )
                        else:
                            conn_dns.execute(
                                "INSERT INTO dns_domains (domain, category, is_blocked, first_seen, last_seen, etld1, subdomain_depth, domain_len) VALUES (?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
                                [domain, cat, is_blocked, ts, ts, etld1, sub_depth, len(domain)],
                            )
                            d_id = conn_dns.fetchone()[0]
                        domain_cache[domain] = d_id
                    else:
                        d_id = domain_cache[domain]

                    dev_id = device_map.get(client_ip.lower()) if client_ip else None
                    conn_dns.execute(
                        """
                        INSERT INTO dns_logs (
                            timestamp, device_id, domain_id, status, query_type, client_ip,
                            response_time, is_blocked, rcode, cached, upstream, client_proto, filter_rule
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'plain', NULL)
                        """,
                        [ts, dev_id, d_id, status, query_type, client_ip, elapsed, is_blocked, rcode, cached, upstream],
                    )
                    processed += 1

                commit_dns(conn_dns)
            except Exception:
                try:
                    conn_dns.execute("ROLLBACK")
                except Exception:
                    pass
                raise

            config["last_sync"] = datetime.fromtimestamp(new_last_sync_ts, tz=timezone.utc).isoformat()
            config["last_run"] = utc_now().isoformat()
            conn_main.execute("UPDATE integrations SET config = ? WHERE name = 'pihole'", [json.dumps(config)])
            commit(conn_main)

            duration = int((time.time() - start_time) * 1000)
            log_task_event(
                task_type="pihole_sync",
                event_type="completed",
                message=f"Pi-hole sync completed. Processed {processed} queries.",
                target="pihole",
                duration_ms=duration,
                details={"query_count": processed},
            )
            return True
        except (httpx.ConnectError, httpx.TimeoutException, ConnectionError) as e:
            duration = int((time.time() - start_time) * 1000)
            logger.warning(f"Pi-hole host unreachable ({self.base_url}): {e}")
            log_task_event(
                task_type="pihole_sync",
                event_type="failed",
                message=f"Pi-hole unreachable ({self.base_url}): {e}",
                target="pihole",
                duration_ms=duration,
                level="WARNING",
            )
            return False
        finally:
            self._logout()
            try:
                self.client.close()
            except Exception:
                pass
            if conn_dns is not None:
                conn_dns.close()
            conn_main.close()
