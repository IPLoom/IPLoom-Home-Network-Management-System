"""Lightweight DNS threat-feed cross-check (Abuse.ch URLhaus domains cached in dns_logs.duckdb)."""

import logging
from typing import Any, Dict, List

import httpx

from app.core.date_utils import now as utc_now
from app.core.dns_db import get_dns_connection, commit_dns, is_dns_connection_open

logger = logging.getLogger(__name__)

URLHAUS_HOSTFILE_URL = "https://urlhaus.abuse.ch/downloads/hostfile/"
MAX_FEED_DOMAINS = 50_000


def _ensure_threat_table(conn) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS dns_threat_domains (
            domain TEXT PRIMARY KEY,
            source TEXT NOT NULL DEFAULT 'urlhaus',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)


def parse_hostfile_domains(text: str, limit: int = MAX_FEED_DOMAINS) -> List[str]:
    """Parse standard hostfile lines ('127.0.0.1 evil.com') into unique lowercase domains."""
    seen = set()
    domains: List[str] = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        cand = parts[1] if len(parts) >= 2 and parts[0] in ("0.0.0.0", "127.0.0.1") else parts[0]
        cand = cand.strip().lower().rstrip(".")
        if not cand or "." not in cand or cand in ("localhost", "localhost.localdomain"):
            continue
        if cand not in seen:
            seen.add(cand)
            domains.append(cand)
            if len(domains) >= limit:
                break
    return domains


def refresh_threat_feed(url: str = URLHAUS_HOSTFILE_URL) -> Dict[str, Any]:
    """Fetch threat feed and refresh dns_threat_domains table in dns_logs.duckdb."""
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(url)
            resp.raise_for_status()
            domains = parse_hostfile_domains(resp.text)
    except Exception as e:
        logger.warning(f"DNS threat-feed refresh skipped (unreachable): {e}")
        return {"status": "skipped", "count": 0, "error": str(e)}

    now_ts = utc_now()
    conn = get_dns_connection()
    try:
        _ensure_threat_table(conn)
        conn.execute("BEGIN TRANSACTION")
        try:
            conn.execute("DELETE FROM dns_threat_domains WHERE source = 'urlhaus'")
            if domains:
                conn.executemany(
                    "INSERT OR REPLACE INTO dns_threat_domains (domain, source, updated_at) VALUES (?, 'urlhaus', ?)",
                    [(d, now_ts) for d in domains],
                )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        commit_dns(conn)
        return {"status": "updated", "count": len(domains), "updated_at": now_ts.isoformat()}
    finally:
        conn.close()


def get_threat_matches(limit: int = 50) -> List[Dict[str, Any]]:
    """Cross-check observed dns_domains against cached dns_threat_domains via fast SQL JOIN."""
    if not is_dns_connection_open():
        return []
    conn = get_dns_connection()
    try:
        _ensure_threat_table(conn)
        rows = conn.execute("""
            SELECT d.domain, t.source, d.first_seen, d.last_seen, d.total_queries
            FROM dns_domains d
            INNER JOIN dns_threat_domains t ON LOWER(d.domain) = t.domain
            ORDER BY d.last_seen DESC
            LIMIT ?
        """, [limit]).fetchall()
        return [
            {
                "type": "threat_feed_match",
                "severity": "high",
                "title": f"Known threat domain: {r[0]}",
                "domain": r[0],
                "source": r[1],
                "first_seen": r[2].isoformat() if r[2] else None,
                "last_seen": r[3].isoformat() if r[3] else None,
                "queries": int(r[4] or 0),
                "description": f"Matched {r[1]} threat feed ({int(r[4] or 0)} queries).",
            }
            for r in rows
        ]
    except Exception:
        return []
    finally:
        conn.close()
