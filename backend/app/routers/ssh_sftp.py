import asyncio
import errno
import posixpath
import re
import stat
import tempfile
import zipfile
from typing import Any, Dict

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.core.auth import get_current_user
from app.routers.ssh import get_active_session

router = APIRouter()

CHUNK_BYTES = 64 * 1024
MAX_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 MB cap for RPi safety
MAX_ZIP_BYTES = 100 * 1024 * 1024  # 100 MB uncompressed cap for folder zip download


class MkdirIn(BaseModel):
    path: str = Field(min_length=1, max_length=1024)


class RenameIn(BaseModel):
    old_path: str = Field(min_length=1, max_length=1024)
    new_path: str = Field(min_length=1, max_length=1024)


class ChmodIn(BaseModel):
    path: str = Field(min_length=1, max_length=1024)
    mode: str = Field(pattern=r"^0?[0-7]{3,4}$")


def _require_session(session_id: str, current_user: Dict[str, Any]):
    session = get_active_session(session_id, current_user["username"])
    if not session:
        raise HTTPException(status_code=404, detail="Active SSH session not found.")
    return session


def _sftp_error(exc: Exception) -> HTTPException:
    if isinstance(exc, FileNotFoundError) or getattr(exc, "errno", None) == errno.ENOENT:
        return HTTPException(status_code=404, detail="Remote path not found.")
    if isinstance(exc, PermissionError) or getattr(exc, "errno", None) == errno.EACCES:
        return HTTPException(status_code=403, detail="Permission denied on remote host.")
    return HTTPException(status_code=400, detail=f"SFTP error: {exc}")


def _safe_filename(name: str) -> str:
    clean = re.sub(r'[^A-Za-z0-9._ -]+', '_', posixpath.basename(name or "download"))
    return clean or "download"


def _format_mode(mode: int) -> str:
    try:
        return stat.filemode(mode)
    except Exception:
        return ""


@router.get("/sftp/{session_id}/list")
async def sftp_list(
    session_id: str,
    path: str = Query("."),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    session = _require_session(session_id, current_user)

    def _run():
        with session.sftp_lock:
            sftp = session.get_sftp()
            target = sftp.normalize(path or ".")
            attrs = sftp.listdir_attr(target)
            entries = []
            for a in attrs:
                mode = a.st_mode or 0
                is_link = stat.S_ISLNK(mode)
                is_dir = stat.S_ISDIR(mode)
                if is_link:
                    try:
                        st = sftp.stat(posixpath.join(target, a.filename))
                        is_dir = stat.S_ISDIR(st.st_mode or 0)
                    except OSError:
                        is_dir = False
                entries.append({
                    "name": a.filename,
                    "path": posixpath.join(target, a.filename),
                    "is_dir": is_dir,
                    "is_link": is_link,
                    "size": int(a.st_size or 0),
                    "mode": _format_mode(mode),
                    "mtime": int(a.st_mtime or 0),
                })
            entries.sort(key=lambda e: (not e["is_dir"], e["name"].lower()))
            return {"cwd": target, "entries": entries}

    try:
        return await asyncio.to_thread(_run)
    except Exception as e:
        raise _sftp_error(e)


@router.get("/sftp/{session_id}/download")
async def sftp_download(
    session_id: str,
    path: str = Query(..., min_length=1),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    session = _require_session(session_id, current_user)

    def _open():
        with session.sftp_lock:
            sftp = session.get_sftp()
            norm = sftp.normalize(path)
            st = sftp.stat(norm)
            if stat.S_ISDIR(st.st_mode or 0):
                raise HTTPException(status_code=400, detail="Cannot download a directory.")
            return norm, int(st.st_size or 0), sftp.open(norm, "rb")

    try:
        norm, size, remote_file = await asyncio.to_thread(_open)
    except HTTPException:
        raise
    except Exception as e:
        raise _sftp_error(e)

    def _read_chunk():
        with session.sftp_lock:
            return remote_file.read(CHUNK_BYTES)

    def _close():
        with session.sftp_lock:
            try:
                remote_file.close()
            except Exception:
                pass

    async def _stream():
        try:
            while True:
                chunk = await asyncio.to_thread(_read_chunk)
                if not chunk:
                    break
                yield chunk
        finally:
            await asyncio.to_thread(_close)

    headers = {
        "Content-Disposition": f'attachment; filename="{_safe_filename(norm)}"',
        "Content-Length": str(size),
    }
    return StreamingResponse(_stream(), media_type="application/octet-stream", headers=headers)


@router.get("/sftp/{session_id}/download-zip")
async def sftp_download_zip(
    session_id: str,
    path: str = Query(..., min_length=1),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Stream a remote directory as a zip archive (bounded for RPi, skips symlinks)."""
    session = _require_session(session_id, current_user)

    def _build_zip():
        tmp = tempfile.SpooledTemporaryFile(max_size=4 * 1024 * 1024)
        total = 0
        try:
            with session.sftp_lock:
                sftp = session.get_sftp()
                root = sftp.normalize(path)
                st = sftp.stat(root)
                if not stat.S_ISDIR(st.st_mode or 0):
                    raise HTTPException(status_code=400, detail="Path is not a directory.")

                base_name = posixpath.basename(root.rstrip("/")) or "archive"

                def _walk(zf: zipfile.ZipFile, remote_dir: str, arc_prefix: str):
                    nonlocal total
                    for a in sftp.listdir_attr(remote_dir):
                        mode = a.st_mode or 0
                        if stat.S_ISLNK(mode):
                            continue
                        r_path = posixpath.join(remote_dir, a.filename)
                        arc_path = f"{arc_prefix}/{a.filename}" if arc_prefix else a.filename
                        if stat.S_ISDIR(mode):
                            zf.writestr(arc_path + "/", b"")
                            _walk(zf, r_path, arc_path)
                        elif stat.S_ISREG(mode):
                            f_size = int(a.st_size or 0)
                            if total + f_size > MAX_ZIP_BYTES:
                                raise HTTPException(
                                    status_code=413,
                                    detail="Folder exceeds 100 MB download limit.",
                                )
                            with sftp.open(r_path, "rb") as rf:
                                with zf.open(arc_path, "w") as zout:
                                    while True:
                                        chunk = rf.read(CHUNK_BYTES)
                                        if not chunk:
                                            break
                                        total += len(chunk)
                                        if total > MAX_ZIP_BYTES:
                                            raise HTTPException(
                                                status_code=413,
                                                detail="Folder exceeds 100 MB download limit.",
                                            )
                                        zout.write(chunk)

                with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                    _walk(zf, root, base_name)

            tmp.seek(0)
            size = tmp.seek(0, 2)
            tmp.seek(0)
            return f"{_safe_filename(base_name)}.zip", size, tmp
        except Exception:
            tmp.close()
            raise

    try:
        zip_name, zip_size, tmp_file = await asyncio.to_thread(_build_zip)
    except HTTPException:
        raise
    except Exception as e:
        raise _sftp_error(e)

    def _stream_zip():
        try:
            while True:
                chunk = tmp_file.read(CHUNK_BYTES)
                if not chunk:
                    break
                yield chunk
        finally:
            tmp_file.close()

    headers = {
        "Content-Disposition": f'attachment; filename="{zip_name}"',
        "Content-Length": str(zip_size),
    }
    return StreamingResponse(_stream_zip(), media_type="application/zip", headers=headers)


@router.post("/sftp/{session_id}/upload")
async def sftp_upload(
    session_id: str,
    path: str = Query("."),
    file: UploadFile = File(...),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    session = _require_session(session_id, current_user)
    filename = posixpath.basename((file.filename or "").replace("\\", "/"))
    if not filename or filename in (".", ".."):
        raise HTTPException(status_code=400, detail="Invalid filename.")

    def _open_write():
        with session.sftp_lock:
            sftp = session.get_sftp()
            dest_dir = sftp.normalize(path or ".")
            dest_path = posixpath.join(dest_dir, filename)
            return dest_path, sftp.open(dest_path, "wb")

    try:
        dest_path, remote_file = await asyncio.to_thread(_open_write)
    except Exception as e:
        raise _sftp_error(e)

    def _write(chunk: bytes):
        with session.sftp_lock:
            remote_file.write(chunk)

    closed = False

    def _close():
        nonlocal closed
        if closed:
            return
        closed = True
        with session.sftp_lock:
            try:
                remote_file.close()
            except Exception:
                pass

    total = 0
    try:
        while True:
            chunk = await file.read(CHUNK_BYTES)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_UPLOAD_BYTES:
                raise HTTPException(status_code=413, detail="File exceeds 100 MB upload limit.")
            await asyncio.to_thread(_write, chunk)
    except HTTPException:
        await asyncio.to_thread(_close)
        try:
            def _unlink():
                with session.sftp_lock:
                    session.get_sftp().remove(dest_path)
            await asyncio.to_thread(_unlink)
        except Exception:
            pass
        raise
    except Exception as e:
        raise _sftp_error(e)
    finally:
        await asyncio.to_thread(_close)

    return {"status": "success", "path": dest_path, "size": total}


@router.post("/sftp/{session_id}/mkdir")
async def sftp_mkdir(
    session_id: str,
    body: MkdirIn,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    session = _require_session(session_id, current_user)

    def _run():
        with session.sftp_lock:
            sftp = session.get_sftp()
            target = posixpath.normpath(body.path)
            sftp.mkdir(target)
            return {"status": "success", "path": target}

    try:
        return await asyncio.to_thread(_run)
    except Exception as e:
        raise _sftp_error(e)


@router.post("/sftp/{session_id}/rename")
async def sftp_rename(
    session_id: str,
    body: RenameIn,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    session = _require_session(session_id, current_user)

    def _run():
        with session.sftp_lock:
            sftp = session.get_sftp()
            old_p = sftp.normalize(body.old_path)
            new_p = posixpath.normpath(body.new_path)
            sftp.rename(old_p, new_p)
            return {"status": "success", "path": new_p}

    try:
        return await asyncio.to_thread(_run)
    except Exception as e:
        raise _sftp_error(e)


@router.delete("/sftp/{session_id}")
async def sftp_delete(
    session_id: str,
    path: str = Query(..., min_length=1),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    session = _require_session(session_id, current_user)

    def _run():
        with session.sftp_lock:
            sftp = session.get_sftp()
            target = sftp.normalize(path)
            st = sftp.lstat(target)
            if stat.S_ISDIR(st.st_mode or 0):
                try:
                    sftp.rmdir(target)
                except OSError:
                    raise HTTPException(status_code=409, detail="Cannot delete non-empty directory.")
            else:
                sftp.remove(target)
            return {"status": "success"}

    try:
        return await asyncio.to_thread(_run)
    except HTTPException:
        raise
    except Exception as e:
        raise _sftp_error(e)


@router.post("/sftp/{session_id}/chmod")
async def sftp_chmod(
    session_id: str,
    body: ChmodIn,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    session = _require_session(session_id, current_user)
    mode_int = int(body.mode, 8)

    def _run():
        with session.sftp_lock:
            sftp = session.get_sftp()
            target = sftp.normalize(body.path)
            sftp.chmod(target, mode_int)
            return {"status": "success", "path": target, "mode": oct(mode_int)[2:].zfill(3)}

    try:
        return await asyncio.to_thread(_run)
    except Exception as e:
        raise _sftp_error(e)
