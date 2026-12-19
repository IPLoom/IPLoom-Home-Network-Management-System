import asyncio
import os
from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from app.services.classification import TYPE_TO_ICON, ICON_METADATA, get_custom_assets
from app.services.maintenance import (
    InsufficientDiskSpaceError,
    compact_databases,
    get_storage_stats,
    maintenance_lock,
    run_retention_prune,
)
from app.services.system import SystemService

router = APIRouter(tags=["System"])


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


@router.post("/restore")
async def restore_backup(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".duckdb"):
        raise HTTPException(status_code=400, detail="Invalid backup file. Expected a .duckdb file.")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded backup file is empty.")
    try:
        await SystemService.restore_backup(content)
        return {"status": "success", "message": "Database restored successfully"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Database restore failed: {e}")


@router.post("/prune")
async def prune_expired_data():
    """Manually trigger retention pruning using current config settings."""
    def _run():
        if not maintenance_lock.acquire(blocking=False):
            raise HTTPException(status_code=409, detail="Maintenance operation already in progress")
        try:
            return run_retention_prune()
        finally:
            maintenance_lock.release()

    try:
        deleted = await asyncio.to_thread(_run)
        return {
            "status": "success",
            "deleted": deleted,
            "total_deleted": sum(deleted.values()),
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Retention cleanup failed: {e}")


@router.get("/storage")
async def get_system_storage():
    """Return current main DB, DNS DB, and free disk sizes in bytes."""
    try:
        return await asyncio.to_thread(get_storage_stats)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read storage stats: {e}")


@router.post("/compact")
async def compact_system_databases():
    """Compact main and DNS DuckDB files to reclaim unused disk pages."""
    def _run():
        if not maintenance_lock.acquire(blocking=False):
            raise HTTPException(status_code=409, detail="Maintenance operation already in progress")
        try:
            return compact_databases()
        finally:
            maintenance_lock.release()

    try:
        stats = await asyncio.to_thread(_run)
        return {"status": "success", **stats}
    except HTTPException:
        raise
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except InsufficientDiskSpaceError as e:
        raise HTTPException(status_code=507, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database compaction failed: {e}")

@router.get("/constants")
async def get_constants():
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
