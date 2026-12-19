# Reload trigger stable
from fastapi import FastAPI
import asyncio
import logging
import signal
from app.core.db import init_db, commit, close_shared_connection
from app.routers.config import router as config_router, public_router as config_public_router
from app.routers.scans import router as scans_router
from app.routers.devices import router as devices_router
from app.routers.internet_schedules import router as internet_schedules_router
from app.routers.internet_quotas import router as internet_quotas_router
from app.services.workers import scheduler_loop, scan_runner_loop
from app.routers.ssh import router as ssh_router
from app.routers.events import router as events_router
from app.routers.mqtt import router as mqtt_router
from app.routers.classification import router as classification_router
from app.routers.integrations import router as integrations_router
from app.routers.analytics import router as analytics_router
from app.routers.system import router as system_router
from app.routers.assets import router as assets_router


from app.core.logging import setup_logging

# Initialize logging before app creation
setup_logging()
logger = logging.getLogger(__name__)

from fastapi.middleware.cors import CORSMiddleware
from app.core.config import get_settings

app = FastAPI(title="Network Scanner API")

_cors_origins = get_settings().get_cors_origins()
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials="*" not in _cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

def cleanup_stale_scans():
    from app.core.db import get_connection
    from app.core.date_utils import now as utc_now
    logger.info("Cleaning up stale scans from previous run...")
    conn = get_connection()
    try:
        # Mark running or queued scans as interrupted on startup
        conn.execute(
            "UPDATE scans SET status = 'interrupted', finished_at = ?, error_message = 'Interrupted by server restart' WHERE status IN ('running', 'queued')",
            [utc_now()]
        )
        conn.commit()
    except Exception as e:
        logger.error(f"Error during startup cleanup: {e}")
    finally:
        conn.close()

_background_tasks: list[asyncio.Task] = []

async def periodic_checkpoint(interval_seconds: int = 600):
    """Runs a CHECKPOINT on the shared DuckDB connection every `interval_seconds` (default: 10 min)."""
    def _do_checkpoint():
        from app.core.db import get_connection, get_db_lock
        with get_db_lock():
            conn = get_connection()
            try:
                conn.execute("CHECKPOINT")
            finally:
                conn.close()

    while True:
        await asyncio.sleep(interval_seconds)
        try:
            await asyncio.to_thread(_do_checkpoint)
            logger.info("DB checkpoint completed (periodic).")
        except Exception as e:
            logger.warning(f"Periodic DB checkpoint failed: {e}")

def run_shutdown_checkpoint():
    """Performs a final CHECKPOINT and closes both main and DNS DuckDB connections cleanly."""
    from app.core.dns_db import close_dns_connection
    try:
        from app.core.db import get_connection, get_db_lock
        with get_db_lock():
            conn = get_connection()
            try:
                conn.execute("CHECKPOINT")
            finally:
                conn.close()
        logger.info("DB checkpoint completed (shutdown).")
    except Exception as e:
        logger.warning(f"Shutdown DB checkpoint failed: {e}")
    finally:
        close_shared_connection()
        close_dns_connection()

@app.on_event("startup")
async def on_startup():
    from app.core.notifications import manager
    from app.routers.notifications import prune_old_notifications
    manager.set_loop(asyncio.get_running_loop())

    await asyncio.to_thread(init_db)
    await asyncio.to_thread(cleanup_stale_scans)

    # OUI downloader was permanently removed due to high CPU usage on Raspberry Pi.
    # Vendor identification now relies on hardcoded COMMON_OUIS and on-demand API enrichment.

    _background_tasks.extend([
        asyncio.create_task(scheduler_loop()),
        asyncio.create_task(scan_runner_loop()),
        asyncio.create_task(periodic_checkpoint(interval_seconds=600)),
        asyncio.create_task(prune_old_notifications()),
    ])

    # Run network discovery and cache results for onboarding ONLY if not configured
    def _check_subnets_configured():
        from app.core.db import get_connection
        conn = get_connection()
        try:
            row = conn.execute("SELECT value FROM config WHERE key = 'scan_subnets'").fetchone()
            return bool(row and row[0] and row[0].strip())
        finally:
            conn.close()

    is_configured = await asyncio.to_thread(_check_subnets_configured)
    if not is_configured:
        from app.services.discovery import DiscoveryService
        _background_tasks.append(asyncio.create_task(DiscoveryService.run_and_cache()))
    else:
        logger.info("Skipping background network discovery: Subnets already configured.")

@app.on_event("shutdown")
async def on_shutdown():
    """FastAPI graceful shutdown — cancel background tasks, then checkpoint and close DBs."""
    logger.info("FastAPI shutdown event: stopping background tasks and checkpointing DB...")
    for task in _background_tasks:
        task.cancel()
    if _background_tasks:
        await asyncio.gather(*_background_tasks, return_exceptions=True)
    _background_tasks.clear()

    try:
        from app.core.task_logger import _worker
        _worker.stop()
    except Exception:
        pass

    await asyncio.to_thread(run_shutdown_checkpoint)
    
from app.routers.auth import router as auth_router
from app.core.auth import get_current_user
from fastapi import Depends

from app.routers.topology import router as topology_router
from app.routers.discovery import router as discovery_router

# Mount static files for assets from persistent data directory
from fastapi.staticfiles import StaticFiles
from app.core.config import get_settings
from pathlib import Path
settings = get_settings()

# Ensure directory exists before mounting to avoid startup crash
assets_path = Path(settings.assets_dir)
assets_path.mkdir(parents=True, exist_ok=True)
(assets_path / "brand_icons").mkdir(parents=True, exist_ok=True)
(assets_path / "device_icons").mkdir(parents=True, exist_ok=True)

app.mount("/static", StaticFiles(directory=settings.assets_dir), name="static")

app.include_router(auth_router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(config_public_router, prefix="/api/v1/config", tags=["config"])
app.include_router(config_router, prefix="/api/v1/config", tags=["config"], dependencies=[Depends(get_current_user)])
app.include_router(scans_router, prefix="/api/v1/scans", tags=["scans"], dependencies=[Depends(get_current_user)])
app.include_router(devices_router, prefix="/api/v1/devices", tags=["devices"], dependencies=[Depends(get_current_user)])
app.include_router(discovery_router, prefix="/api/v1/discovery", tags=["discovery"], dependencies=[Depends(get_current_user)])
app.include_router(internet_schedules_router, prefix="/api/v1/internet-schedules", tags=["internet-schedules"], dependencies=[Depends(get_current_user)])
app.include_router(internet_quotas_router, prefix="/api/v1/internet-quotas", tags=["internet-quotas"], dependencies=[Depends(get_current_user)])
app.include_router(ssh_router, prefix="/api/v1/ssh", tags=["ssh"])
app.include_router(events_router, prefix="/api/v1/events", tags=["events"], dependencies=[Depends(get_current_user)])
app.include_router(mqtt_router, prefix="/api/v1/mqtt", tags=["mqtt"], dependencies=[Depends(get_current_user)])
app.include_router(classification_router, prefix="/api/v1/classification", tags=["classification"], dependencies=[Depends(get_current_user)])

app.include_router(integrations_router, prefix="/api/v1/integrations", dependencies=[Depends(get_current_user)])

app.include_router(analytics_router, prefix="/api/v1/analytics", tags=["analytics"], dependencies=[Depends(get_current_user)])

from app.routers.logs import router as logs_router
app.include_router(logs_router, prefix="/api/v1/logs", tags=["logs"], dependencies=[Depends(get_current_user)])

from app.routers.task_events import router as task_events_router
app.include_router(task_events_router, prefix="/api/v1/task-events", tags=["task-events"], dependencies=[Depends(get_current_user)])
app.include_router(system_router, prefix="/api/v1/system", tags=["system"], dependencies=[Depends(get_current_user)])
app.include_router(assets_router, prefix="/api/v1/assets", tags=["assets"], dependencies=[Depends(get_current_user)])


app.include_router(topology_router, prefix="/api/v1/topology", tags=["topology"], dependencies=[Depends(get_current_user)])
from app.routers.notifications import router as notifications_router
app.include_router(notifications_router, prefix="/api/v1/notifications", tags=["notifications"])



