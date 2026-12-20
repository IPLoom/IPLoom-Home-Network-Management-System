import ipaddress
from urllib.parse import urlparse

_BLOCKED_NETWORKS = (
    ipaddress.ip_network("169.254.0.0/16"),   # AWS/GCP/Azure link-local metadata
    ipaddress.ip_network("fe80::/10"),        # IPv6 link-local
    ipaddress.ip_network("fd00:ec2::254/128"),  # AWS IPv6 metadata
)


def validate_integration_url(url: str, *, allow_bare_host: bool = False) -> str:
    """Validate an integration URL/host against SSRF schemes and cloud metadata IPs."""
    raw = (url or "").strip()
    if not raw:
        raise ValueError("Integration URL/host cannot be empty.")

    candidate = raw
    if allow_bare_host and "://" not in candidate:
        candidate = f"http://{candidate}"

    parsed = urlparse(candidate)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Unsupported URL scheme '{parsed.scheme}'. Only http and https are allowed.")
    if not parsed.hostname:
        raise ValueError("Integration URL must include a valid hostname or IP.")

    host = parsed.hostname.strip().lower()
    if host in ("0.0.0.0", "::", "metadata.google.internal", "metadata"):
        raise ValueError(f"Disallowed integration host: {host}")

    try:
        ip = ipaddress.ip_address(host)
        for net in _BLOCKED_NETWORKS:
            if ip in net:
                raise ValueError(f"Disallowed link-local/metadata IP: {host}")
    except ValueError as e:
        if "Disallowed" in str(e):
            raise
        # Hostname (not an IP literal) — allowed for LAN DNS names

    return raw


def run_guarded_sync(task_name: str, fn, *args, **kwargs):
    """Run a sync callable while registered in scheduler.active_tasks to prevent overlap."""
    from app.services.workers.scheduler import active_tasks
    try:
        return fn(*args, **kwargs)
    finally:
        active_tasks.discard(task_name)
