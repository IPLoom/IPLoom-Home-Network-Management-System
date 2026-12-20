import asyncio
import logging
import socket
from typing import List, Dict, Any
from zeroconf import Zeroconf, ServiceBrowser, ServiceListener
from .base import BaseScanner

logger = logging.getLogger(__name__)

class MDNSListener(ServiceListener):
    def __init__(self):
        self.results = []

    def update_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        pass

    def remove_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        pass

    def add_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        info = zc.get_service_info(type_, name)
        if info:
            from app.services.devices import pick_lan_ipv4
            addresses = [socket.inet_ntoa(addr) for addr in info.addresses if len(addr) == 4]
            best_ip = pick_lan_ipv4(addresses) if addresses else None
            if best_ip:
                # Clean up name (e.g. "my-esp._http._tcp.local." -> "my-esp")
                clean_name = name.split('.')[0]
                props = {}
                for k, v in (info.properties or {}).items():
                    key = k.decode("utf-8", errors="replace") if isinstance(k, bytes) else str(k)
                    val = v.decode("utf-8", errors="replace") if isinstance(v, bytes) else ("" if v is None else str(v))
                    props[key] = val
                self.results.append({
                    "ip": best_ip,
                    "hostname": clean_name,
                    "type": type_,
                    "properties": props
                })

class MDNSScanner(BaseScanner):
    @property
    def name(self) -> str:
        return "mdns"

    async def scan(self, target: str = None, **kwargs) -> List[Dict[str, Any]]:
        """
        Scan for MDNS services. Target is ignored as it scans the whole network segment.
        """
        def perform_discovery():
            zeroconf = Zeroconf()
            try:
                listener = MDNSListener()
                # Common IoT service types
                types = ["_http._tcp.local.", "_mqtt._tcp.local.", "_esphomelib._tcp.local.", "_homeassistant._tcp.local."]
                browsers = [ServiceBrowser(zeroconf, t, listener) for t in types]
                
                # Wait for 3 seconds to gather results
                import time
                time.sleep(3)
                return listener.results
            finally:
                zeroconf.close()

        logger.info("Starting MDNS discovery...")
        results = await asyncio.to_thread(perform_discovery)
        
        # Deduplicate by IP
        unique_map = {}
        for r in results:
            if r["ip"] not in unique_map:
                unique_map[r["ip"]] = r
            else:
                # Merge properties if needed
                unique_map[r["ip"]]["properties"].update(r["properties"])
        
        final_results = list(unique_map.values())
        logger.info(f"MDNS discovery found {len(final_results)} devices.")
        return final_results
