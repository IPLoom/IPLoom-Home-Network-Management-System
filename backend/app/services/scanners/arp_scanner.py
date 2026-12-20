import asyncio
import ipaddress
import logging
from typing import List, Dict, Any
from scapy.all import ARP, Ether, srp
from .base import BaseScanner

logger = logging.getLogger(__name__)

class ARPScanner(BaseScanner):
    @property
    def name(self) -> str:
        return "arp"

    async def scan(self, target: str, **kwargs) -> List[Dict[str, Any]]:
        def network_discovery():
            subnets = [s.strip() for s in target.replace(",", " ").split() if s.strip()]
            seen: Dict[str, Dict[str, Any]] = {}
            for raw_sub in subnets:
                try:
                    net = ipaddress.ip_network(raw_sub, strict=False)
                    if net.version == 4 and net.prefixlen < 22:
                        logger.warning(f"ARPScanner: subnet {net} exceeds /22 cap; clamping to /24")
                        net = ipaddress.ip_network(f"{net.network_address}/24", strict=False)
                    sub_str = str(net)
                except ValueError:
                    logger.warning(f"ARPScanner: skipping invalid subnet '{raw_sub}'")
                    continue

                try:
                    logger.info(f"Triggering Scapy ARP discovery for {sub_str}...")
                    ans, _ = srp(Ether(dst="ff:ff:ff:ff:ff:ff")/ARP(pdst=sub_str), timeout=2, retry=1, verbose=False)
                    for _, rcve in ans:
                        seen[rcve.psrc] = {"ip": rcve.psrc, "mac": rcve.hwsrc}
                except Exception as e:
                    err_str = str(e).lower()
                    if "winpcap" in err_str or "pcap" in err_str:
                        logger.warning("Scapy Layer 2 discovery restricted: Npcap/WinPcap not found.")
                        break
                    else:
                        logger.error(f"Scapy scan failed for {sub_str}: {e}")

            results = list(seen.values())
            logger.info(f"Scapy discovery found {len(results)} raw responses.")
            return results

        return await asyncio.to_thread(network_discovery)
