"""Provider abstractions for pluggable DNS and Router integrations."""

from abc import ABC, abstractmethod
from typing import Any, Dict, List


class BaseDNSProvider(ABC):
    """Contract for DNS log & filtering providers (AdGuard Home, Pi-hole v6, etc.)."""

    @abstractmethod
    def test_connection(self) -> bool:
        ...

    @abstractmethod
    def get_protection_status(self) -> bool:
        ...

    @abstractmethod
    def set_protection(self, enabled: bool) -> bool:
        ...

    @abstractmethod
    def sync(self, force: bool = False) -> bool:
        ...


class BaseRouterProvider(ABC):
    """Contract for router/gateway providers (OpenWrt, OPNsense, UniFi, MikroTik, etc.)."""

    @abstractmethod
    def get_dhcp_leases(self) -> List[Dict[str, Any]]:
        ...

    @abstractmethod
    def get_arp_table(self) -> Dict[str, str]:
        ...

    @abstractmethod
    def get_traffic_stats(self) -> Dict[str, Dict[str, int]]:
        ...

    @abstractmethod
    def block_device(self, mac: str) -> bool:
        ...

    @abstractmethod
    def unblock_device(self, mac: str) -> bool:
        ...
