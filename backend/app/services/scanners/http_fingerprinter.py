import asyncio
import logging
import httpx
from bs4 import BeautifulSoup
from typing import List, Dict, Any, Optional
from .base import BaseScanner

logger = logging.getLogger(__name__)

_MAX_BODY_BYTES = 256 * 1024  # 256 KB cap to prevent RPi OOM on large/streaming responses


async def _fetch_capped(client: httpx.AsyncClient, url: str) -> tuple[int, dict, str]:
    async with client.stream("GET", url) as resp:
        chunks = []
        total = 0
        async for chunk in resp.aiter_bytes():
            remaining = _MAX_BODY_BYTES - total
            if remaining <= 0:
                break
            chunks.append(chunk[:remaining])
            total += len(chunks[-1])
        body = b"".join(chunks).decode("utf-8", errors="replace")
        return resp.status_code, dict(resp.headers), body


class HTTPFingerprinter(BaseScanner):
    @property
    def name(self) -> str:
        return "http_fingerprint"

    async def scan(self, target: str, **kwargs) -> List[Dict[str, Any]]:
        """
        Target should be an IP address.
        """
        ports = kwargs.get("ports", [80, 443, 8080, 8123, 8006, 9000])
        results = []

        async with httpx.AsyncClient(timeout=3.0, verify=False, follow_redirects=False) as client:
            tasks = [self._check_port(client, target, port) for port in ports]
            found = await asyncio.gather(*tasks)
            results = [r for r in found if r]
        
        return results

    async def _check_port(self, client: httpx.AsyncClient, ip: str, port: int) -> Optional[Dict[str, Any]]:
        protocol = "https" if port == 443 else "http"
        host = f"[{ip}]" if ":" in ip else ip
        url = f"{protocol}://{host}:{port}"
        
        try:
            status_code, headers, text = await _fetch_capped(client, url)
            if status_code == 200:
                import re
                refresh_match = re.search(
                    r'<meta\s+http-equiv=["\']refresh["\']\s+content=["\']\d+;\s*url=(.*?)["\']', 
                    text, 
                    re.IGNORECASE
                )
                if refresh_match:
                    redirect_path = refresh_match.group(1).strip()
                    # Only follow same-origin relative redirects (prevent off-device SSRF)
                    if not redirect_path.lower().startswith(("http://", "https://", "//")):
                        if redirect_path.startswith('/'):
                            redirect_url = f"{url}{redirect_path}"
                        else:
                            redirect_url = f"{url.rstrip('/')}/{redirect_path}"
                        _, headers, text = await _fetch_capped(client, redirect_url)
                
                soup = BeautifulSoup(text, "html.parser")
                title = soup.title.string.strip() if soup.title and soup.title.string else "No Title"
                server = headers.get("server") or headers.get("Server") or "Unknown"
                
                logger.info(f"Fingerprinted {url}: Title='{title}', Server='{server}'")
                return {
                    "ip": ip,
                    "port": port,
                    "url": url,
                    "title": title,
                    "server": server,
                    "headers": headers
                }
        except Exception:
            # Silent fail for ports that aren't web servers
            pass
        return None
