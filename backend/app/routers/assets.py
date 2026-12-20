import asyncio
import uuid
import shutil
from pathlib import Path
from typing import List, Dict, Any
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from app.core.db import get_connection, commit

from app.core.config import get_settings

router = APIRouter(tags=["Assets"])
settings = get_settings()

UPLOAD_DIR = Path(settings.assets_dir)

MAX_ASSET_BYTES = 2 * 1024 * 1024  # 2MB
ALLOWED_ASSET_EXTS = {'.png', '.jpg', '.jpeg', '.webp'}


def _has_valid_image_magic(head: bytes, ext: str) -> bool:
    if ext == '.png':
        return head.startswith(b'\x89PNG\r\n\x1a\n')
    if ext in ('.jpg', '.jpeg'):
        return head.startswith(b'\xff\xd8\xff')
    if ext == '.webp':
        return len(head) >= 12 and head[:4] == b'RIFF' and head[8:12] == b'WEBP'
    return False


@router.post("/upload")
async def upload_asset(
    name: str = Form(...),
    type: str = Form(...), # 'brand' or 'device'
    file: UploadFile = File(...)
):
    if type not in ['brand', 'device']:
        raise HTTPException(status_code=400, detail="Invalid asset type. Must be 'brand' or 'device'.")

    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required.")

    # Validate file extension (SVG disallowed to prevent stored XSS on same origin)
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_ASSET_EXTS:
        raise HTTPException(status_code=400, detail="Invalid file type. Supported: PNG, JPG, WEBP.")

    # Read with size limit
    chunks = []
    total_size = 0
    while True:
        chunk = await file.read(65536)
        if not chunk:
            break
        total_size += len(chunk)
        if total_size > MAX_ASSET_BYTES:
            raise HTTPException(status_code=413, detail="File too large. Maximum size is 2MB.")
        chunks.append(chunk)

    header = b"".join(chunks)[:16]
    if not _has_valid_image_magic(header, ext):
        raise HTTPException(status_code=400, detail="File content does not match allowed image format.")

    def _persist():
        target_dir = UPLOAD_DIR / f"{type}_icons"
        target_dir.mkdir(parents=True, exist_ok=True)
        
        file_id = str(uuid.uuid4())
        file_path = target_dir / f"{file_id}{ext}"
        
        with open(file_path, "wb") as buffer:
            for chunk in chunks:
                buffer.write(chunk)

        asset_path = f"/static/{type}_icons/{file_id}{ext}"

        conn = get_connection()
        try:
            conn.execute(
                "INSERT INTO custom_assets (id, name, type, path) VALUES (?, ?, ?, ?)",
                [file_id, name, type, asset_path]
            )
            commit()
        except Exception:
            if file_path.exists(): file_path.unlink()
            raise HTTPException(status_code=500, detail="Failed to save asset.")
        finally:
            conn.close()

        return {"id": file_id, "name": name, "type": type, "path": asset_path}

    return await asyncio.to_thread(_persist)

@router.get("")
def list_assets(type: str = None):
    conn = get_connection()
    try:
        query = "SELECT id, name, type, path, created_at FROM custom_assets"
        params = []
        if type:
            query += " WHERE type = ?"
            params.append(type)
        
        rows = conn.execute(query, params).fetchall()
        return [
            {
                "id": r[0],
                "name": r[1],
                "type": r[2],
                "path": r[3],
                "created_at": r[4]
            } for r in rows
        ]
    finally:
        conn.close()

@router.delete("/{asset_id}")
def delete_asset(asset_id: str):
    conn = get_connection()
    try:
        row = conn.execute("SELECT path FROM custom_assets WHERE id = ?", [asset_id]).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Asset not found.")
        
        asset_path = row[0]
        # Delete from filesystem (guarded against path traversal)
        relative_path = asset_path.replace("/static/", "").lstrip("/\\")
        base_dir = Path(settings.assets_dir).resolve()
        full_path = (base_dir / relative_path).resolve()
        if not full_path.is_relative_to(base_dir):
            raise HTTPException(status_code=400, detail="Invalid asset path.")
        if full_path.exists():
            full_path.unlink()
            
        # Delete from DB
        conn.execute("DELETE FROM custom_assets WHERE id = ?", [asset_id])
        commit()
    finally:
        conn.close()
    
    return {"status": "success"}
