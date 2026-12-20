import asyncio
import os
import threading
from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from app.core.date_utils import now as utc_now
from app.services.classification import TYPE_TO_ICON, ICON_METADATA, get_custom_assets
from app.services.maintenance import (
    InsufficientDiskSpaceError,
    compact_databases,
    get_storage_stats,
    maintenance_lock,
    run_retention_prune,
)
from app.services.maintenance.compaction import check_compact_preflight
from app.services.system import SystemService

router = APIRouter(tags=["System"])

_prune_state_lock = threading.Lock()
_prune_state: dict = {
    "running": False,
    "started_at": None,
    "finished_at": None,
    "estimated_total": 0,
    "deleted_so_far": 0,
    "percent": 0,
    "deleted": None,
    "total_deleted": 0,
    "error": None,
}

_compact_state_lock = threading.Lock()
_compact_state: dict = {
    "running": False,
    "started_at": None,
    "finished_at": None,
    "percent": 0,
    "stage": "",
    "main": None,
    "dns": None,
    "error": None,
}


def _cleanup_file(path: str) -> None:
    try:
        if os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


@router.get("/backup")
async def download_backup():
    try:
        backup_path = await asyncio.to_thread(SystemService.create_backup)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Backup failed: {e}")

    return FileResponse(
        path=str(backup_path),
        filename="network_scanner.duckdb",
        media_type="application/octet-stream",
        background=BackgroundTask(_cleanup_file, str(backup_path)),
    )


MAX_RESTORE_UPLOAD_BYTES = 512 * 1024 * 1024  # 512 MB


@router.post("/restore")
async def restore_backup(file: UploadFile = File(...)):
    import tempfile
    from pathlib import Path

    if not file.filename or not file.filename.lower().endswith(".duckdb"):
        raise HTTPException(status_code=400, detail="Invalid backup file. Expected a .duckdb file.")

    db_dir = SystemService.get_backup_path().parent
    db_dir.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".upload_restore_", suffix=".duckdb", dir=str(db_dir))
    tmp_path = Path(tmp_name)
    total_bytes = 0
    try:
        with os.fdopen(fd, "wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > MAX_RESTORE_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Backup file exceeds maximum allowed size ({MAX_RESTORE_UPLOAD_BYTES // (1024 * 1024)} MB).",
                    )
                out.write(chunk)

        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="Uploaded backup file is empty.")

        await SystemService.restore_backup(tmp_path)
        return {"status": "success", "message": "Database restored successfully"}
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        raise HTTPException(status_code=500, detail="Database restore failed.")
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


@router.post("/prune", status_code=202)
async def prune_expired_data():
    """Trigger batched retention pruning in the background under maintenance_lock."""
    acquired_event = threading.Event()
    acquired_ok = [False]

    def _on_total(estimated: int) -> None:
        with _prune_state_lock:
            _prune_state["estimated_total"] = estimated
            if estimated > 0 and _prune_state["percent"] < 5:
                _prune_state["percent"] = 5

    def _on_progress(_table: str, count: int) -> None:
        with _prune_state_lock:
            _prune_state["deleted_so_far"] += count
            est = _prune_state["estimated_total"]
            if est > 0:
                _prune_state["percent"] = min(95, max(5, int((_prune_state["deleted_so_far"] / est) * 95)))

    def _worker() -> None:
        if not maintenance_lock.acquire(blocking=False):
            acquired_event.set()
            return
        with _prune_state_lock:
            _prune_state.update(
                {
                    "running": True,
                    "started_at": utc_now().isoformat(),
                    "finished_at": None,
                    "estimated_total": 0,
                    "deleted_so_far": 0,
                    "percent": 2,
                    "deleted": None,
                    "total_deleted": 0,
                    "error": None,
                }
            )
        acquired_ok[0] = True
        acquired_event.set()
        try:
            deleted = run_retention_prune(on_progress=_on_progress, on_total=_on_total)
            total = sum(deleted.values())
            with _prune_state_lock:
                _prune_state.update(
                    {
                        "running": False,
                        "finished_at": utc_now().isoformat(),
                        "deleted_so_far": total,
                        "percent": 100,
                        "deleted": deleted,
                        "total_deleted": total,
                        "error": None,
                    }
                )
        except Exception as e:
            with _prune_state_lock:
                _prune_state.update(
                    {
                        "running": False,
                        "finished_at": utc_now().isoformat(),
                        "error": f"Retention cleanup failed: {e}",
                    }
                )
        finally:
            maintenance_lock.release()

    threading.Thread(target=_worker, daemon=True, name="manual-prune").start()
    await asyncio.to_thread(acquired_event.wait, 2.0)
    if not acquired_ok[0]:
        raise HTTPException(status_code=409, detail="Maintenance operation already in progress")

    with _prune_state_lock:
        return {"status": "started", **_prune_state}


@router.get("/prune/status")
def get_prune_status():
    """Return status and live progress of the most recent background retention cleanup."""
    with _prune_state_lock:
        return dict(_prune_state)


@router.get("/storage")
async def get_system_storage():
    """Return current main DB, DNS DB, and free disk sizes in bytes."""
    try:
        return await asyncio.to_thread(get_storage_stats)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read storage stats: {e}")


@router.post("/compact", status_code=202)
async def compact_system_databases():
    """Compact main and DNS DuckDB files in the background under maintenance_lock."""
    acquired_event = threading.Event()
    acquired_ok = [False]
    preflight_error: list[Exception | None] = [None]

    def _on_progress(percent: int, stage: str) -> None:
        with _compact_state_lock:
            _compact_state["percent"] = max(0, min(100, percent))
            _compact_state["stage"] = stage

    def _worker() -> None:
        if not maintenance_lock.acquire(blocking=False):
            acquired_event.set()
            return
        try:
            check_compact_preflight()
        except Exception as e:
            preflight_error[0] = e
            maintenance_lock.release()
            acquired_event.set()
            return

        with _compact_state_lock:
            _compact_state.update(
                {
                    "running": True,
                    "started_at": utc_now().isoformat(),
                    "finished_at": None,
                    "percent": 5,
                    "stage": "Starting compaction",
                    "main": None,
                    "dns": None,
                    "error": None,
                }
            )
        acquired_ok[0] = True
        acquired_event.set()
        try:
            stats = compact_databases(on_progress=_on_progress)
            with _compact_state_lock:
                _compact_state.update(
                    {
                        "running": False,
                        "finished_at": utc_now().isoformat(),
                        "percent": 100,
                        "stage": "Complete",
                        "main": stats.get("main"),
                        "dns": stats.get("dns"),
                        "error": None,
                    }
                )
        except Exception as e:
            with _compact_state_lock:
                _compact_state.update(
                    {
                        "running": False,
                        "finished_at": utc_now().isoformat(),
                        "error": f"Database compaction failed: {e}",
                    }
                )
        finally:
            maintenance_lock.release()

    threading.Thread(target=_worker, daemon=True, name="manual-compact").start()
    await asyncio.to_thread(acquired_event.wait, 2.0)
    if preflight_error[0] is not None:
        err = preflight_error[0]
        if isinstance(err, FileNotFoundError):
            raise HTTPException(status_code=404, detail=str(err))
        if isinstance(err, InsufficientDiskSpaceError):
            raise HTTPException(status_code=507, detail=str(err))
        raise HTTPException(status_code=500, detail=f"Database compaction failed: {err}")
    if not acquired_ok[0]:
        raise HTTPException(status_code=409, detail="Maintenance operation already in progress")

    with _compact_state_lock:
        return {"status": "started", **_compact_state}


@router.get("/compact/status")
def get_compact_status():
    """Return status and progress percentage of the most recent background compaction."""
    with _compact_state_lock:
        return dict(_compact_state)

@router.get("/constants")
def get_constants():
    """
    Returns unified constants for the UI to ensure consistency across platforms.
    """
    # Fetch custom assets to include in the available list
    custom_assets = get_custom_assets()
    
    brand_registry_map = {}
    
    # Add custom and seeded brand icons from DB
    for name, asset in custom_assets.items():
        if asset["type"] == 'brand':
            brand_registry_map[name] = {
                "id": name,
                "name": name.capitalize(),
                "path": asset["path"]
            }

    brand_icons = list(brand_registry_map.values())
    
    # Format Lucide icons with metadata
    lucide_icons = []
    for icon_name, meta in ICON_METADATA.items():
        lucide_icons.append({
            "name": icon_name,
            "label": meta["label"],
            "category": meta["category"]
        })
    
    # Sort by category then label
    lucide_icons.sort(key=lambda x: (x["category"], x["label"]))

    # Custom Device Icons
    custom_device_icons = []
    for name, asset in custom_assets.items():
        if asset["type"] == 'device':
            custom_device_icons.append({
                "name": asset["path"],
                "label": name.capitalize(),
                "category": "Custom Assets",
                "is_custom": True
            })

    return {
        "device_types": sorted(list(TYPE_TO_ICON.keys())),
        "type_to_icon_map": TYPE_TO_ICON,
        "brand_registry": brand_icons,
        "available_icons": lucide_icons + custom_device_icons,
        "icon_metadata": ICON_METADATA
    }


@router.get("/offsite-backup")
def get_offsite_backup_settings():
    from app.services.maintenance.offsite_backup import get_offsite_backup_config
    return get_offsite_backup_config(masked=True)


@router.put("/offsite-backup")
def update_offsite_backup_settings(payload: dict):
    from app.services.maintenance.offsite_backup import save_offsite_backup_config
    try:
        return save_offsite_backup_config(payload)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/offsite-backup/run")
async def trigger_offsite_backup():
    from app.services.maintenance.offsite_backup import run_offsite_backup
    try:
        return await asyncio.to_thread(run_offsite_backup, True)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Off-site backup failed: {e}")
