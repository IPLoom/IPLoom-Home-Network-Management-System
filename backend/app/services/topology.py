import logging
import json
from datetime import timedelta
from typing import Dict, Any, List
from app.core.date_utils import now as utc_now
from app.core.db import get_connection
from app.core.dns_db import get_dns_connection

logger = logging.getLogger(__name__)

class TopologyService:
    def get_graph(self) -> Dict[str, Any]:
        """
        Generates a graph representation of the network.
        Currently implements a simple Star Topology (Gateway -> Devices).
        """
        conn = get_connection()
        try:
            # Fetch all active devices with latest traffic rates (last 10 mins)
            # We use QUALIFY row_number() to get the most recent rate per device
            sql = """
                SELECT 
                    d.id, d.ip, d.mac, d.display_name, d.device_type, d.vendor, d.status, d.icon, d.parent_id,
                    COALESCE(t.down_rate, 0) as down_rate,
                    COALESCE(t.up_rate, 0) as up_rate,
                    d.last_seen,
                    d.attributes
                FROM devices d
                LEFT JOIN (
                    SELECT device_id, down_rate, up_rate, timestamp
                    FROM device_traffic_history
                    WHERE timestamp >= current_timestamp - interval '10 minutes'
                    QUALIFY row_number() OVER (PARTITION BY device_id ORDER BY timestamp DESC) = 1
                ) t ON d.id = t.device_id
                ORDER BY d.ip
            """
            rows = conn.execute(sql).fetchall()
            
            # Fetch DNS block counts in the last hour
            block_counts = {}
            try:
                dns_conn = get_dns_connection()
                try:
                    dns_rows = dns_conn.execute("""
                        SELECT device_id, COUNT(*) 
                        FROM dns_logs 
                        WHERE is_blocked = TRUE AND timestamp >= current_timestamp - interval '1 hour'
                        GROUP BY device_id
                    """).fetchall()
                    block_counts = {r[0]: r[1] for r in dns_rows}
                finally:
                    dns_conn.close()
            except Exception as e:
                logger.warning(f"Failed to fetch DNS block counts for topology: {e}")
            
            nodes = {}
            edges = {}
            
            # 1. Identify or Create Gateway
            gateway_id = "gateway_node"
            gateway_ip = None
            
            # Try to find a real gateway (usually .1)
            for row in rows:
                ip = row[1]
                if ip and ip.endswith('.1'):
                    gateway_id = row[0]
                    gateway_ip = ip
                    break
            
            # If no real gateway found, add a virtual one
            if gateway_id == "gateway_node":
                nodes[gateway_id] = {
                    "name": "Router / Gateway",
                    "type": "Router",
                    "status": "online",
                    "ip": "Unknown",
                    "icon": "Router",
                    "down_rate": 0,
                    "up_rate": 0,
                    "last_seen": None,
                    "block_count": 0,
                    "open_ports": []
                }

            # Fetch all open ports
            ports_rows = conn.execute("SELECT device_id, port, protocol, service FROM device_ports").fetchall()
            ports_by_device = {}
            for pr in ports_rows:
                d_id, port, proto, svc = pr
                if d_id not in ports_by_device:
                    ports_by_device[d_id] = []
                ports_by_device[d_id].append({"port": port, "protocol": proto, "service": svc})

            # Fetch fresh wireless discovery source attributes (45-minute TTL; deco > openwrt > devices.attributes)
            source_attrs_by_device: Dict[str, Dict[str, Any]] = {}
            fresh_cutoff = utc_now().replace(tzinfo=None) - timedelta(minutes=45)
            src_rows = conn.execute(
                """
                SELECT device_id, source, attributes
                FROM device_discovery_sources
                WHERE source IN ('deco', 'openwrt')
                  AND status = 'online'
                  AND last_seen >= ?
                """,
                [fresh_cutoff],
            ).fetchall()
            # Sort so openwrt is applied first and deco overrides it
            priority = {"openwrt": 1, "deco": 2}
            src_rows.sort(key=lambda r: priority.get(r[1], 0))
            for d_id, _src, s_attrs_raw in src_rows:
                if not s_attrs_raw:
                    continue
                try:
                    s_attrs = json.loads(s_attrs_raw) if isinstance(s_attrs_raw, str) else s_attrs_raw
                except Exception:
                    continue
                if not isinstance(s_attrs, dict):
                    continue
                merged = source_attrs_by_device.setdefault(d_id, {})
                for key in ("connection_type", "wlan_band", "wlan_rssi", "wlan_ssid"):
                    if s_attrs.get(key) is not None:
                        merged[key] = s_attrs[key]

            # 2. Build Nodes
            for row in rows:
                dev_id, ip, mac, name, dev_type, vendor, status, icon, parent_id, down_rate, up_rate, last_seen, attrs_str = row
                
                # Infer icon from type if not set
                if not icon:
                    icon = self._get_icon_for_type(dev_type)

                attrs = {}
                if attrs_str:
                    try:
                        attrs = json.loads(attrs_str)
                    except:
                        pass
                if dev_id in source_attrs_by_device:
                    attrs.update(source_attrs_by_device[dev_id])

                # Add Node
                nodes[dev_id] = {
                    "name": name or ip,
                    "type": dev_type or "Unknown",
                    "vendor": vendor,
                    "status": status,
                    "ip": ip,
                    "mac": mac,
                    "icon": icon or "HelpCircle",
                    "parent_id": parent_id,
                    "down_rate": down_rate,
                    "up_rate": up_rate,
                    "last_seen": last_seen.isoformat() if last_seen else None,
                    "block_count": block_counts.get(dev_id, 0),
                    "open_ports": ports_by_device.get(dev_id, []),
                    "connection_type": attrs.get("connection_type", "wired"),
                    "wlan_rssi": attrs.get("wlan_rssi"),
                    "wlan_band": attrs.get("wlan_band"),
                    "wlan_ssid": attrs.get("wlan_ssid")
                }

            # 3. Build Edges
            for dev_id, node in nodes.items():
                if dev_id == gateway_id:
                    continue
                
                # Use explicit parent_id if valid and acyclic; otherwise fall back to gateway_id
                parent = node.get("parent_id")
                if parent and parent != dev_id and parent in nodes:
                    visited = {dev_id}
                    cur = parent
                    has_cycle = False
                    while cur and cur in nodes and cur != gateway_id:
                        if cur in visited:
                            has_cycle = True
                            break
                        visited.add(cur)
                        cur = nodes[cur].get("parent_id")
                    source_id = gateway_id if has_cycle else parent
                else:
                    source_id = gateway_id
                
                conn_type = node.get("connection_type", "wired")
                rssi = node.get("wlan_rssi")
                
                # Determine edge label (frequency band)
                label = ""
                if conn_type == "wireless":
                    band = node.get("wlan_band", "")
                    if band:
                        label = band
                
                edge_id = f"edge_{source_id}_{dev_id}"
                edges[edge_id] = {
                    "source": source_id,
                    "target": dev_id,
                    "connection_type": conn_type,
                    "rssi": rssi,
                    "down_rate": node.get("down_rate", 0),
                    "up_rate": node.get("up_rate", 0),
                    "label": label
                }

            return {"nodes": nodes, "edges": edges}

        except Exception as e:
            logger.error(f"Failed to generate topology: {e}")
            return {"nodes": {}, "edges": {}}
        finally:
            conn.close()

    def _get_icon_for_type(self, dev_type: str) -> str:
        if not dev_type:
            return None
        
        dt = dev_type.lower()
        if "param" in dt: return None # Ignore internal types
        
        mapping = {
            "mobile": "Smartphone",
            "phone": "Smartphone",
            "android": "Smartphone",
            "iphone": "Smartphone",
            "tablet": "Tablet",
            "ipad": "Tablet",
            "desktop": "Desktop",
            "computer": "Desktop",
            "pc": "Desktop",
            "server": "Server",
            "laptop": "Laptop",
            "macbook": "Laptop",
            "printer": "Printer",
            "tv": "Tv",
            "television": "Tv",
            "camera": "Camera",
            "webcam": "Camera",
            "game": "Gamepad",
            "console": "Gamepad",
            "xbox": "Gamepad",
            "playstation": "Gamepad",
            "nintendo": "Gamepad",
            "watch": "Watch",
            "wearable": "Watch",
            "speaker": "Speaker",
            "audio": "Speaker",
            "alexa": "Speaker",
            "google home": "Speaker",
            "router": "Router",
            "gateway": "Router",
            "access point": "Wifi",
            "ap": "Wifi",
            "switch": "Server"
        }
        
        for key, icon in mapping.items():
            if key in dt:
                return icon
        
        return None
