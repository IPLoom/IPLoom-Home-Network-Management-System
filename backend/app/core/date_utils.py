import logging
import os
from datetime import datetime, timezone
from typing import Optional

try:
    from zoneinfo import ZoneInfo
except ImportError:
    ZoneInfo = None

logger = logging.getLogger(__name__)


def now() -> datetime:
    """Returns the current time in UTC."""
    return datetime.now(timezone.utc)


def validate_timezone(tz_name: str) -> str:
    """Validate an IANA timezone name (e.g. 'Asia/Kolkata', 'UTC'). Empty string clears override."""
    cleaned = (tz_name or "").strip()
    if not cleaned:
        return ""
    if ZoneInfo is None:
        raise ValueError("Timezone database (zoneinfo) is unavailable")
    try:
        ZoneInfo(cleaned)
    except Exception as e:
        raise ValueError(f"Invalid IANA timezone: '{cleaned}'") from e
    return cleaned


def get_system_timezone_name(conn=None) -> Optional[str]:
    """Return configured IANA timezone from DB config ('timezone'), falling back to TZ env var."""
    tz_name = None
    own_conn = False
    try:
        if conn is None:
            from app.core.db import get_connection
            conn = get_connection()
            own_conn = True
        row = conn.execute("SELECT value FROM config WHERE key = 'timezone'").fetchone()
        if row and row[0] and str(row[0]).strip():
            tz_name = str(row[0]).strip()
    except Exception:
        pass
    finally:
        if own_conn and conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    if not tz_name:
        tz_name = (os.environ.get("TZ") or "").strip() or None
    return tz_name


def get_system_now(conn=None) -> datetime:
    """Return current time in configured system timezone (DB config -> TZ env -> OS local)."""
    tz_name = get_system_timezone_name(conn)
    if tz_name and ZoneInfo is not None:
        try:
            return datetime.now(timezone.utc).astimezone(ZoneInfo(tz_name))
        except Exception:
            logger.warning(f"Invalid timezone '{tz_name}'; falling back to system local time")
    return datetime.now()


def parse_iso_utc(iso_str: str) -> datetime:
    """Parses an ISO 8601 string and ensures it is UTC-aware."""
    if not iso_str:
        return now()
    
    # Handle 'Z' suffix and other ISO variations
    try:
        # Python 3.11+ supports 'Z' natively in fromisoformat
        dt = datetime.fromisoformat(iso_str.replace('Z', '+00:00'))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return now()


def format_iso(dt: datetime) -> str:
    """Formats a datetime object to ISO 8601 string with UTC offset."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()
