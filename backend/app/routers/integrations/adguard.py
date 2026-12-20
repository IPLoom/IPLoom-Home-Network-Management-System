from fastapi import APIRouter, HTTPException, BackgroundTasks, Query
from pydantic import BaseModel, Field
from typing import Optional
import re
from app.services.integrations.adguard import AdguardClient
from app.core.db import get_connection, commit
import json
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

class AdguardConfig(BaseModel):
    url: str
    username: Optional[str] = None
    password: Optional[str] = None
    interval: int = 5
    enabled: bool = True

@router.get("/config")
def get_config():
    conn = get_connection()
    try:
        row = conn.execute("SELECT config FROM integrations WHERE name = 'adguard'").fetchone()
        if not row:
            return None
        config = json.loads(row[0])
        # Mask password
        if config.get("password"):
            config["password"] = "******"
        
        # Check if actually working
        verified = config.get("verified", False)
        return {**config, "verified": verified}
    finally:
        conn.close()

from datetime import datetime, timezone
from app.core.date_utils import now as utc_now
@router.post("/config")
def save_config(config: AdguardConfig):
    conn = get_connection()
    try:
        # Fetch existing to merge
        row = conn.execute("SELECT config FROM integrations WHERE name = 'adguard'").fetchone()
        existing = json.loads(row[0]) if row else {}
        
        # Store
        data = config.dict()
        if config.password is None or config.password == "******":
            data["password"] = existing.get("password")

        # Merge existing state fields (last_sync, last_run, etc.)
        for key in ["last_sync", "last_run", "verified", "last_check", "enabled"]:
            if key in existing and key not in data:
                data[key] = existing[key]

        # Verify immediately
        try:
            client = AdguardClient(data["url"], data["username"], data["password"])
            client.test_connection()
            data["verified"] = True
            data["last_check"] = utc_now().isoformat()
        except Exception as e:
            logger.warning(f"Adguard verification failed during save: {e}")
            data["verified"] = False
            data["error"] = str(e)
            
        conn.execute(
            "INSERT OR REPLACE INTO integrations (name, config) VALUES (?, ?)",
            ['adguard', json.dumps(data)]
        )
        commit(conn)

        # Broadcast update
        from app.core.notifications import manager
        manager.broadcast_sync({
            "type": "integration_status",
            "integration": "adguard",
            "data": { "verified": data["verified"], "error": data.get("error") }
        })

        return {"status": "saved", "verified": data["verified"]}
    except Exception as e:
        logger.error(f"Failed to save Adguard config: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

@router.post("/verify")
def verify_connection(config: AdguardConfig):
    password = config.password
    if password == "******":
        conn = get_connection()
        try:
            row = conn.execute("SELECT config FROM integrations WHERE name = 'adguard'").fetchone()
            if row and row[0]:
                password = json.loads(row[0]).get("password", "")
        finally:
            conn.close()
    try:
        client = AdguardClient(config.url, config.username, password)
        client.test_connection()
        return {"status": "ok"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Connection failed: {str(e)}")

@router.post("/sync")
def trigger_sync(background_tasks: BackgroundTasks):
    conn = get_connection()
    try:
        row = conn.execute("SELECT config FROM integrations WHERE name = 'adguard'").fetchone()
        if not row:
            raise HTTPException(status_code=400, detail="Adguard not configured")
        
        conf = json.loads(row[0])
        if not conf.get("url"):
             raise HTTPException(status_code=400, detail="Adguard URL missing")
             
        from app.services.workers.scheduler import active_tasks
        from app.services.integrations import run_guarded_sync
        if "adguard" in active_tasks:
            raise HTTPException(status_code=409, detail="AdGuard sync is already in progress.")

        client = AdguardClient(conf["url"], conf.get("username"), conf.get("password"))
        active_tasks.add("adguard")
        background_tasks.add_task(run_guarded_sync, "adguard", client.sync, force=True)
        return {"status": "queued", "message": "Adguard sync started in background"}
    finally:
        conn.close()

class ProtectionState(BaseModel):
    enabled: bool

@router.post("/protection")
def set_protection_status(state: ProtectionState):
    conn = get_connection()
    try:
        row = conn.execute("SELECT config FROM integrations WHERE name = 'adguard'").fetchone()
        if not row:
            raise HTTPException(status_code=400, detail="Adguard not configured")
        
        conf = json.loads(row[0])
        client = AdguardClient(conf["url"], conf.get("username"), conf.get("password"))
        
        client.set_protection(state.enabled)
        return {"status": "success", "protection_enabled": state.enabled}
    except Exception as e:
        logger.error(f"Failed to toggle Adguard protection: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()


@router.get("/data")
def get_adguard_data():
    conn = get_connection()
    try:
        # Check config & verified
        row = conn.execute("SELECT config FROM integrations WHERE name = 'adguard'").fetchone()
        config = json.loads(row[0]) if row else {}

        verified = config.get("verified", False)
        if not verified or not config.get("enabled", True):
            return {
                "verified": verified,
                "enabled": config.get("enabled", False),
                "stats": None
            }

        # Query stats from DNS db
        from app.core.dns_db import get_dns_connection
        from app.core.date_utils import now as utc_now
        from datetime import timedelta
        conn_dns = get_dns_connection()
        
        now = utc_now()
        start_24h = now - timedelta(hours=24)
        
        try:
            # 24h Stats
            stats_row = conn_dns.execute(
                """
                SELECT 
                    COUNT(*), 
                    COUNT(CASE WHEN is_blocked = TRUE THEN 1 END),
                    AVG(response_time)
                FROM dns_logs
                WHERE timestamp >= ?
                """,
                [start_24h]
            ).fetchone()
            
            total = stats_row[0] or 0
            blocked = stats_row[1] or 0
            avg_time = stats_row[2] or 0
            
            # Recent Blocked Queries (Top 10)
            blocked_rows = conn_dns.execute(
                """
                SELECT l.timestamp, d.domain, l.client_ip, l.query_type, d.category
                FROM dns_logs l
                JOIN dns_domains d ON l.domain_id = d.id
                WHERE l.is_blocked = TRUE
                ORDER BY l.timestamp DESC
                LIMIT 100
                """
            ).fetchall()
            
            from app.services.dns_analysis import classify_domain_category
            recent_blocked = [
                {
                    "timestamp": r[0].isoformat() if r[0] else None,
                    "domain": r[1],
                    "client_ip": r[2],
                    "query_type": r[3],
                    "category": classify_domain_category(r[1], fallback=r[4], is_blocked=True)
                }
                for r in blocked_rows
            ]

            # Get protection status
            protection_enabled = False
            try:
                client = AdguardClient(config["url"], config.get("username"), config.get("password"))
                protection_enabled = client.get_protection_status()
            except Exception as e:
                logger.warning(f"Failed to get protection status: {e}")

            return {
                "verified": verified,
                "enabled": config.get("enabled", True),
                "protection_enabled": protection_enabled,
                "last_run": config.get("last_run"),
                "url": config.get("url"),
                "stats": {
                    "total_queries_24h": total,
                    "blocked_queries_24h": blocked,
                    "block_percentage_24h": round((blocked / total * 100), 2) if total > 0 else 0,
                    "avg_response_time_ms": round(avg_time, 2)
                },
                "recent_blocked": recent_blocked
            }
        except Exception as dns_err:
            logger.error(f"Error querying DNS DB for Adguard tab: {dns_err}")
            return {
                "verified": verified,
                "enabled": config.get("enabled", True),
                "last_run": config.get("last_run"),
                "url": config.get("url"),
                "stats": None
            }
        finally:
            conn_dns.close()
    except Exception as e:
        logger.error(f"Error fetching Adguard integration data: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

class DomainRuleRequest(BaseModel):
    domain: str
    action: str # "block", "allow", "remove"

@router.post("/rules")
def update_domain_rule(request: DomainRuleRequest):
    if request.action not in ("block", "allow", "remove"):
        raise HTTPException(status_code=400, detail="Invalid action. Must be 'block', 'allow', or 'remove'.")
    conn = get_connection()
    try:
        row = conn.execute("SELECT config FROM integrations WHERE name = 'adguard'").fetchone()
        if not row:
            raise HTTPException(status_code=400, detail="Adguard not configured")
        
        conf = json.loads(row[0])
        client = AdguardClient(conf["url"], conf.get("username"), conf.get("password"))
        
        # Get existing rules
        rules = client.get_custom_rules()
        domain = request.domain.strip().lower()
        exact_targets = {f"||{domain}^", f"@@||{domain}^", domain}

        # Clean only exact rules for this domain (avoid substring clobbering)
        rules = [r for r in rules if r.strip().lower() not in exact_targets]
        
        if request.action == "block":
            rules.append(f"||{domain}^")
        elif request.action == "allow":
            rules.append(f"@@||{domain}^")
        
        client.set_custom_rules(rules)
        return {"status": "success", "domain": domain, "action": request.action}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update Adguard rules: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()


class RewriteRequest(BaseModel):
    domain: str
    answer: str


def _get_adguard_client(conn) -> AdguardClient:
    row = conn.execute("SELECT config FROM integrations WHERE name = 'adguard'").fetchone()
    if not row:
        raise HTTPException(status_code=400, detail="Adguard not configured")
    conf = json.loads(row[0])
    return AdguardClient(conf["url"], conf.get("username"), conf.get("password"))


@router.get("/rewrites")
def list_dns_rewrites():
    conn = get_connection()
    try:
        client = _get_adguard_client(conn)
        return client.get_rewrites()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to fetch rewrites: {e}")
    finally:
        conn.close()


@router.post("/rewrites")
def add_dns_rewrite(req: RewriteRequest):
    conn = get_connection()
    try:
        client = _get_adguard_client(conn)
        client.add_rewrite(req.domain, req.answer)
        return {"status": "success", "domain": req.domain, "answer": req.answer}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to add rewrite: {e}")
    finally:
        conn.close()


@router.delete("/rewrites")
def delete_dns_rewrite(req: RewriteRequest):
    conn = get_connection()
    try:
        client = _get_adguard_client(conn)
        client.delete_rewrite(req.domain, req.answer)
        return {"status": "success", "domain": req.domain, "answer": req.answer}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to delete rewrite: {e}")
    finally:
        conn.close()


# --- Server-side Paginated & Searchable Blocked Queries ---

@router.get("/blocked")
def get_blocked_queries(
    page: int = Query(1, ge=1),
    limit: int = Query(15, ge=1, le=200),
    search: Optional[str] = None,
):
    """Server-side paginated and searchable blocked DNS queries enriched with device name/icon."""
    from app.core.dns_db import get_dns_connection
    from app.services.dns_analysis import classify_domain_category

    conn_dns = get_dns_connection()
    conn_main = get_connection()
    try:
        offset = (page - 1) * limit
        where = "WHERE l.is_blocked = TRUE"
        params = []
        if search and search.strip():
            term = f"%{search.strip().lower()}%"
            # Match devices by name/display_name/ip so searching device names works too
            matched_devs = conn_main.execute(
                "SELECT id, ip FROM devices WHERE LOWER(COALESCE(display_name, '')) LIKE ? OR LOWER(COALESCE(name, '')) LIKE ? OR LOWER(COALESCE(ip, '')) LIKE ?",
                [term, term, term],
            ).fetchall()
            matched_ids = [r[0] for r in matched_devs if r[0]]
            matched_ips = [r[1] for r in matched_devs if r[1]]

            or_clauses = [
                "LOWER(d.domain) LIKE ?",
                "LOWER(COALESCE(l.client_ip, '')) LIKE ?",
                "LOWER(COALESCE(d.category, '')) LIKE ?",
            ]
            params.extend([term, term, term])
            if matched_ids:
                or_clauses.append(f"l.device_id IN ({','.join(['?'] * len(matched_ids))})")
                params.extend(matched_ids)
            if matched_ips:
                or_clauses.append(f"l.client_ip IN ({','.join(['?'] * len(matched_ips))})")
                params.extend(matched_ips)
            where += f" AND ({' OR '.join(or_clauses)})"

        total = int(conn_dns.execute(
            f"SELECT COUNT(*) FROM dns_logs l JOIN dns_domains d ON l.domain_id = d.id {where}",
            params,
        ).fetchone()[0] or 0)
        total_pages = max(1, (total + limit - 1) // limit)

        rows = conn_dns.execute(
            f"""
            SELECT l.timestamp, d.domain, l.client_ip, l.query_type, d.category, l.device_id
            FROM dns_logs l
            JOIN dns_domains d ON l.domain_id = d.id
            {where}
            ORDER BY l.timestamp DESC
            LIMIT ? OFFSET ?
            """,
            params + [limit, offset],
        ).fetchall()

        # Batch-resolve devices by device_id and fallback client_ip
        dev_ids = list({r[5] for r in rows if r[5]})
        client_ips = list({r[2] for r in rows if r[2]})
        dev_by_id = {}
        dev_by_ip = {}
        if dev_ids or client_ips:
            conds = []
            d_params = []
            if dev_ids:
                conds.append(f"id IN ({','.join(['?'] * len(dev_ids))})")
                d_params.extend(dev_ids)
            if client_ips:
                conds.append(f"ip IN ({','.join(['?'] * len(client_ips))})")
                d_params.extend(client_ips)
            d_rows = conn_main.execute(
                f"SELECT id, ip, name, display_name, icon, device_type FROM devices WHERE {' OR '.join(conds)}",
                d_params,
            ).fetchall()
            for did, dip, dname, disp, dicon, dtype in d_rows:
                info = {
                    "id": did,
                    "name": disp or dname or dip,
                    "icon": dicon,
                    "device_type": dtype,
                }
                dev_by_id[did] = info
                if dip and dip not in dev_by_ip:
                    dev_by_ip[dip] = info

        items = []
        for r in rows:
            dev = dev_by_id.get(r[5]) or dev_by_ip.get(r[2]) or {}
            items.append({
                "timestamp": r[0].isoformat() if r[0] else None,
                "domain": r[1],
                "client_ip": r[2],
                "query_type": r[3],
                "category": classify_domain_category(r[1], fallback=r[4], is_blocked=True),
                "device_id": dev.get("id") or r[5],
                "device_name": dev.get("name"),
                "device_icon": dev.get("icon"),
                "device_type": dev.get("device_type"),
            })
        return {"items": items, "total": total, "page": page, "total_pages": total_pages}
    except Exception as e:
        logger.error(f"Error fetching paginated blocked queries: {e}")
        return {"items": [], "total": 0, "page": page, "total_pages": 1}
    finally:
        conn_dns.close()
        conn_main.close()


# --- Exclusive Allowlist (@@||domain^) CRUD with Server-side Search & Pagination ---

_ALLOW_RULE_RE = re.compile(r"^@@\|\|([^/\^$\s]+)\^?(.*)$", re.IGNORECASE)


def _parse_allowlist_rule(rule: str) -> Optional[dict]:
    s = (rule or "").strip()
    m = _ALLOW_RULE_RE.match(s)
    if not m:
        return None
    domain = m.group(1).strip().lower()
    suffix = (m.group(2) or "").lower()
    return {
        "domain": domain,
        "rule": s,
        "important": "$important" in suffix,
    }


def _format_allowlist_rule(domain: str, important: bool = False) -> str:
    clean = domain.strip().lower().rstrip(".")
    return f"@@||{clean}^$important" if important else f"@@||{clean}^"


def _strip_allowlist_domain(rules: list[str], target_domain: str) -> list[str]:
    t = target_domain.strip().lower().rstrip(".")
    kept = []
    for r in rules:
        parsed = _parse_allowlist_rule(r)
        if parsed and parsed["domain"] == t:
            continue
        kept.append(r)
    return kept


class AllowlistCreateRequest(BaseModel):
    domain: str = Field(min_length=1, max_length=253)
    important: bool = False


class AllowlistUpdateRequest(BaseModel):
    old_domain: str = Field(min_length=1, max_length=253)
    new_domain: str = Field(min_length=1, max_length=253)
    important: bool = False


@router.get("/allowlist")
def list_allowlist(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=200),
    search: Optional[str] = None,
):
    """Server-side searchable & paginated list of AdGuard Exclusive Allowlist (@@||domain^) rules."""
    conn = get_connection()
    try:
        client = _get_adguard_client(conn)
        raw_rules = client.get_custom_rules()
        entries = [p for p in (_parse_allowlist_rule(r) for r in raw_rules) if p is not None]

        if search and search.strip():
            term = search.strip().lower()
            entries = [e for e in entries if term in e["domain"] or term in e["rule"].lower()]

        total = len(entries)
        total_pages = max(1, (total + limit - 1) // limit)
        start = (page - 1) * limit
        return {
            "items": entries[start : start + limit],
            "total": total,
            "page": page,
            "total_pages": total_pages,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.warning(f"Failed to fetch AdGuard allowlist: {e}")
        raise HTTPException(status_code=502, detail=f"Failed to fetch allowlist: {e}")
    finally:
        conn.close()


@router.post("/allowlist")
def add_allowlist_entry(req: AllowlistCreateRequest):
    conn = get_connection()
    try:
        client = _get_adguard_client(conn)
        domain = req.domain.strip().lower().rstrip(".")
        rules = _strip_allowlist_domain(client.get_custom_rules(), domain)
        new_rule = _format_allowlist_rule(domain, req.important)
        rules.append(new_rule)
        client.set_custom_rules(rules)
        return {"status": "created", "domain": domain, "rule": new_rule, "important": req.important}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to add allowlist rule: {e}")
    finally:
        conn.close()


@router.put("/allowlist")
def update_allowlist_entry(req: AllowlistUpdateRequest):
    conn = get_connection()
    try:
        client = _get_adguard_client(conn)
        old_d = req.old_domain.strip().lower().rstrip(".")
        new_d = req.new_domain.strip().lower().rstrip(".")
        rules = _strip_allowlist_domain(client.get_custom_rules(), old_d)
        rules = _strip_allowlist_domain(rules, new_d)
        new_rule = _format_allowlist_rule(new_d, req.important)
        rules.append(new_rule)
        client.set_custom_rules(rules)
        return {"status": "updated", "domain": new_d, "rule": new_rule, "important": req.important}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to update allowlist rule: {e}")
    finally:
        conn.close()


@router.delete("/allowlist")
def delete_allowlist_entry(domain: str = Query(..., min_length=1, max_length=253)):
    conn = get_connection()
    try:
        client = _get_adguard_client(conn)
        clean = domain.strip().lower().rstrip(".")
        rules = _strip_allowlist_domain(client.get_custom_rules(), clean)
        client.set_custom_rules(rules)
        return {"status": "deleted", "domain": clean}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to delete allowlist rule: {e}")
    finally:
        conn.close()


class CheckHostRequest(BaseModel):
    domain: str = Field(min_length=1, max_length=253)


@router.post("/check-host")
def check_host_filtering(req: CheckHostRequest):
    """Test how AdGuard Home evaluates a domain with detailed rule & step-by-step trace."""
    conn = get_connection()
    try:
        client = _get_adguard_client(conn)
        return client.check_host(req.domain)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Domain check failed: {e}")
    finally:
        conn.close()


