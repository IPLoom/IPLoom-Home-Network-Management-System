// Centralized Read the Docs base URL. Override via VITE_DOCS_URL if the RTD slug changes.
export const DOCS_BASE_URL = (
  import.meta.env.VITE_DOCS_URL || 'https://iploom.readthedocs.io/en/latest'
).replace(/\/+$/, '')

export const INTEGRATION_DOCS = {
  mqtt: {
    slug: 'integrations/mqtt',
    title: 'MQTT & Home Assistant Setup',
    summary: 'Publish real-time device presence and auto-discover device_tracker entities in Home Assistant.',
    prerequisites: [
      'Running MQTT broker reachable from the IPLoom host (e.g. Mosquitto on port 1883).',
      'Optional username/password if your broker requires authentication.',
      'Home Assistant MQTT integration enabled if using auto-discovery.'
    ],
    steps: [
      'Enter your Broker Address, Port (default 1883), and optional credentials.',
      'Set a Base Topic (default: network_scanner) and toggle MQTT enabled.',
      'Click Test to verify broker connectivity, then Save.',
      'Devices publish presence to {base}/device/{mac}/state and register in Home Assistant automatically.'
    ],
    extraLinks: [
      { label: 'Home Assistant Discovery Guide', slug: 'integrations/home-assistant' }
    ]
  },
  openwrt: {
    slug: 'integrations/openwrt',
    title: 'OpenWrt Router Setup',
    summary: 'Sync DHCP leases, per-device bandwidth (nlbwmon), per-app data usage (conntrack), and instant firewall blocking over JSON-RPC.',
    prerequisites: [
      'OpenWrt router reachable over HTTP/HTTPS (LuCI JSON-RPC) and SSH (for the Setup Wizard).',
      'nlbwmon, rpcd-mod-file, and conntrack installed with net.netfilter.nf_conntrack_acct=1 enabled.',
      'RPCD exec ACL permissions configured (handled automatically via drop-in /usr/share/rpcd/acl.d/iploom.json by the Setup Wizard).'
    ],
    steps: [
      'Recommended: click Setup Wizard above, enter your router SSH credentials (password may be blank on default OpenWrt), and run Dry-Run Check.',
      'Review the planned changes (packages, nlbwmon, conntrack accounting, and validated drop-in ACL), then click Apply Changes.',
      'Or manually run the SSH snippet below, create /usr/share/rpcd/acl.d/iploom.json with exec permissions, and restart rpcd.',
      'Enter Router URL (e.g. http://192.168.1.1), RPC Username (root), and Password above, then click Test, Save, and Sync.'
    ],
    snippet: {
      label: 'Manual router setup (SSH)',
      code: 'opkg update && opkg install nlbwmon rpcd-mod-file conntrack && /etc/init.d/nlbwmon enable && /etc/init.d/nlbwmon start && echo "net.netfilter.nf_conntrack_acct=1" > /etc/sysctl.d/99-iploom.conf && sysctl -w net.netfilter.nf_conntrack_acct=1'
    },
    extraLinks: [
      { label: 'Internet Access Scheduling', slug: 'features/access-scheduling' },
      { label: 'Internet Data Quotas', slug: 'features/data-quotas' }
    ]
  },
  adguard: {
    slug: 'integrations/adguard',
    title: 'AdGuard Home Setup',
    summary: 'Pull DNS query logs and block metrics per device into the Analytics dashboard.',
    prerequisites: [
      'AdGuard Home v0.107+ reachable over HTTP/HTTPS from the IPLoom host.',
      'Query Log enabled in AdGuard Home (Settings -> General Settings -> Query Log).',
      'User account with at least read access (default admin works).'
    ],
    steps: [
      'In AdGuard Home, confirm Query Log is enabled with at least 7 days retention.',
      'Enter the full AdGuard URL (e.g. http://192.168.1.50:3000) and credentials above.',
      'Choose a Sync Interval (default 5 min) and toggle enabled.',
      'Click Test to verify /control/stats access, then Save and Sync.'
    ],
    snippet: {
      label: 'Verify API access',
      code: 'curl -u admin:yourpassword http://192.168.1.50:3000/control/stats'
    }
  },
  pihole: {
    slug: 'integrations/pihole',
    title: 'Pi-hole v6 Setup',
    summary: 'Pull DNS query logs and blocking stats from Pi-hole v6 REST API into Deep DNS Analytics.',
    prerequisites: [
      'Pi-hole v6+ reachable over HTTP/HTTPS from the IPLoom host.',
      'Pi-hole Web/App Password configured (Settings -> Web interface / API).'
    ],
    steps: [
      'Enter the full Pi-hole URL (e.g. http://192.168.1.50) and App Password above.',
      'Choose a Sync Interval (default 5 min) and toggle enabled.',
      'Click Test to verify /api/auth + /api/stats/summary access, then Save and Sync.'
    ]
  },
  deco: {
    slug: 'integrations/deco',
    title: 'TP-Link Deco Mesh Setup',
    summary: 'Enrich discovered devices with mesh satellite node, Wi-Fi band, and RSSI signal history.',
    prerequisites: [
      'Local TP-Link Deco mesh network reachable from the IPLoom host.',
      'IP address of the primary/master Deco unit (satellites do not expose the admin API).',
      'Deco local admin password (configured in the Deco mobile app).'
    ],
    steps: [
      'Enter the primary Deco IP (usually your default gateway, e.g. 192.168.68.1 or 192.168.0.1).',
      'Enter your Deco admin password and pick a Sync Interval.',
      'Click Test to verify login handshake, then Save and Sync.',
      'Note: Deco only allows one active admin session, so syncs may sign out the Deco mobile app.'
    ]
  },
  tailscale: {
    slug: 'integrations/tailscale',
    title: 'Tailscale VPN Setup',
    summary: 'Sync remote tailnet nodes, OS/client versions, and connection status for VPN auditing.',
    prerequisites: [
      'Tailscale account with an active tailnet.',
      'Tailscale API access token (tskey-api-...) from Admin Console -> Settings -> Keys.'
    ],
    steps: [
      'Generate an API access token in the Tailscale Admin Console (login.tailscale.com/admin/settings/keys).',
      'Paste the API Key above and optionally set your Tailnet Name (leave blank for default "-").',
      'Choose a Sync Interval (default 15 min) and toggle enabled.',
      'Click Test to verify API credentials, then Save and Sync.'
    ]
  }
}

export function getDocUrl(slug) {
  return `${DOCS_BASE_URL}/${slug}/`
}

export function getIntegrationDocUrl(id) {
  const entry = INTEGRATION_DOCS[id]
  return entry ? getDocUrl(entry.slug) : `${DOCS_BASE_URL}/`
}
