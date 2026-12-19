# 🛡️ IPLoom — Home Network Management System

Web-based network discovery, device classification, DNS/traffic analytics, and internet access control suite built with **FastAPI**, **DuckDB**, and **Vue 3**.

📖 **Full Documentation:** [iploom.github.io](https://iploom.github.io)

---

## Quick Start (Docker)

```bash
docker pull ghcr.io/iploom/iploom:latest
docker compose up -d
```

Open `http://<host>` in your browser to complete first-run onboarding and create your admin account.

## Local Development

**Backend (`backend/`):**
```bash
pip install -r backend/requirements.txt
cd backend
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --reload-dir app
```

**Frontend (`ui/`):**
```bash
cd ui
npm install
npm run dev
```

## Versioning & Releases

- Releases are controlled locally via the root `VERSION` file.
- Pushing to `master` builds and publishes multi-arch (`linux/amd64`, `linux/arm64`) images to `ghcr.io/iploom/iploom:latest` and `ghcr.io/iploom/iploom:<VERSION>` with `VITE_APP_VERSION=v<VERSION>` baked into the UI.
