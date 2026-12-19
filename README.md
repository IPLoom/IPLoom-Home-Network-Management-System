<p align="center">
  <img src="./.github/assets/hero.jpg" alt="IPLoom — Home Network Management System" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/IPLoom/IPLoom-Home-Network-Management-System/actions/workflows/docker-publish.yml"><img src="https://github.com/IPLoom/IPLoom-Home-Network-Management-System/actions/workflows/docker-publish.yml/badge.svg" alt="Build, Test & Publish" /></a>
  <a href="./VERSION"><img src="https://img.shields.io/badge/dynamic/regex?url=https%3A%2F%2Fraw.githubusercontent.com%2FIPLoom%2FIPLoom-Home-Network-Management-System%2Fmaster%2FVERSION&search=(.*)&replace=v%241&label=version&color=2563eb" alt="Version" /></a>
  <a href="https://github.com/IPLoom/IPLoom-Home-Network-Management-System/pkgs/container/iploom"><img src="https://img.shields.io/badge/ghcr.io-iploom%2Fiploom-0ea5e9?logo=github" alt="GHCR" /></a>
  <a href="https://github.com/IPLoom/IPLoom-Home-Network-Management-System/pkgs/container/iploom"><img src="https://img.shields.io/badge/platforms-linux%2Famd64%20%7C%20linux%2Farm64-10b981" alt="Platforms" /></a>
  <a href="https://iploom.readthedocs.io/en/latest/?badge=latest"><img src="https://readthedocs.org/projects/iploom/badge/?version=latest" alt="Documentation Status" /></a>
</p>

Self-hosted home network discovery, device classification, DNS & traffic analytics, and internet access control suite — engineered for low-power Linux & Raspberry Pi (ARM64) hosts.

📖 **Full Documentation:** [iploom.readthedocs.io](https://iploom.readthedocs.io/)

---

## ✨ Key Features

- **Automated Network Discovery**: ARP, ICMP ping sweep, mDNS, HTTP fingerprinting, and Nmap port/service auditing.
- **Dynamic Device Classification**: Rule-based vendor, hostname, and port matching with custom brand/device icon assets.
- **Internet Access Control**: Centralized policy engine combining manual block/unblock overrides, recurring schedules, and per-device data quotas via OpenWrt.
- **Security Center & Topology**: Dedicated Security tab (untrusted devices, risky open ports, blocked devices, newly discovered devices) and interactive network topology map.
- **Ecosystem Integrations**: OpenWrt (traffic, DHCP leases, Wi-Fi RSSI, blocking), AdGuard Home (real-time DNS analytics & custom rules), TP-Link Deco mesh, Tailscale VPN overlay, and MQTT / Home Assistant discovery.
- **Built-in Operations**: WebSocket SSH terminal, real-time notifications, system logs, task events, and one-click DuckDB backup/restore.

---

## 🧱 Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Backend** | Python 3.12, FastAPI, Uvicorn, DuckDB (`main` + dedicated `dns_logs` DB) |
| **Frontend** | Vue 3, Vite, Pinia, PrimeVue 4, Tailwind CSS, ApexCharts |
| **Container** | Multi-stage Docker (`linux/amd64`, `linux/arm64`) with Nginx + Supervisord |

---

## 🚀 Quick Start (Docker)

```bash
docker pull ghcr.io/iploom/iploom:latest
docker compose up -d
```

Open `http://<host>` in your browser to complete first-run onboarding and register your admin account (no default credentials are seeded).

### Environment Variables

| Variable | Default | Description |
| :--- | :--- | :--- |
| `APP_ENV` | `production` | Runtime environment (`production` or `development`). |
| `SECRET_KEY` | *(auto-generated)* | JWT signing key; auto-generated and persisted to `/data/.secret_key` if unset. |
| `CORS_ORIGINS` | `http://localhost,http://localhost:5173` | Comma-separated allowed CORS origins. |
| `DB_PATH` | `/data/final_scanner.duckdb` | Path to the primary DuckDB database file. |
| `DUCKDB_THREADS` | `1` | DuckDB worker threads (`1` recommended on Raspberry Pi / ARM). |
| `WORKERS` | `1` | Uvicorn worker count. |

---

## 🛠️ Local Development

Requires **Python 3.12+**, **Node.js 22+**, and **Git Bash** (or any POSIX shell).

```bash
# Install dependencies once
pip install -r backend/requirements.txt
(cd ui && npm install)

# Launch backend (port 8000, hot-reload) + UI (port 5173)
./dev.sh
```

Copy `backend/.env.example` to `backend/.env` for local overrides (`.env` is git-ignored).

---

## 🧪 Testing

Automated tests live in [`IPLoom/Test-Suite`](https://github.com/IPLoom/Test-Suite) and run against an isolated temporary DuckDB per test:

```bash
pytest ../Test-Suite -q
```

---

## 📦 Versioning & Releases

- Versions are managed locally in [`VERSION`](./VERSION).
- Every push to `master` runs the CI gate (`Test-Suite` + `ui` production build) before publishing multi-arch images to `ghcr.io/iploom/iploom:latest` and `ghcr.io/iploom/iploom:<VERSION>` with `VITE_APP_VERSION=v<VERSION>` baked into the UI.

---

## 📚 Resources

- **Documentation Hub**: [iploom.readthedocs.io](https://iploom.readthedocs.io/)
- **Live Swagger API Docs**: `http://<host>:8000/docs`
- **Project Management (Backlog & ADRs)**: [`IPLoom/docs/management/`](https://github.com/IPLoom/docs/tree/master/docs/management)
