import os
import shutil
import logging
import duckdb
import asyncio
from pathlib import Path
from app.core.config import get_settings
from app.core.db import get_connection

logger = logging.getLogger(__name__)

class SystemService:
    @staticmethod
    def get_backup_path() -> Path:
        settings = get_settings()
        return Path(settings.db_path)

    @staticmethod
    def create_backup() -> Path:
        """
        DuckDB raw backup by briefly closing the connection and copying.
        Safe against background tasks via get_db_lock().
        """
        import tempfile
        from app.core.db import close_shared_connection, get_db_lock
        from app.services.maintenance.locks import maintenance_lock
        
        settings = get_settings()
        db_path = Path(settings.db_path)
        
        if not db_path.exists():
            raise FileNotFoundError(f"Database file not found at {db_path}")

        with maintenance_lock, get_db_lock():
            # 1. Checkpoint to flush WAL
            conn = get_connection()
            try:
                conn.execute("CHECKPOINT")
            finally:
                conn.close()

            # 2. Close shared connection to release file lock
            logger.info("Closing database connection for backup...")
            close_shared_connection()

            # 3. Create a temporary file path
            fd, temp_path = tempfile.mkstemp(suffix=".duckdb")
            os.close(fd)
            
            try:
                # 4. Copy the file
                logger.info(f"Copying database to {temp_path}...")
                shutil.copy2(db_path, temp_path)
            except Exception as e:
                if os.path.exists(temp_path):
                    os.remove(temp_path)
                logger.error(f"Backup copy failed: {e}")
                raise e
        
        return Path(temp_path)

    @staticmethod
    def _validate_backup_file(path: Path) -> None:
        """Verify uploaded file is a readable DuckDB database containing core IPLoom tables."""
        try:
            check_conn = duckdb.connect(str(path), read_only=True)
            try:
                rows = check_conn.execute(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_name IN ('devices', 'users', 'config')"
                ).fetchall()
                found = {r[0] for r in rows}
                missing = {"devices", "users", "config"} - found
                if missing:
                    raise ValueError(f"Backup missing required table(s): {', '.join(sorted(missing))}")
            finally:
                check_conn.close()
        except ValueError:
            raise
        except Exception as e:
            raise ValueError(f"Invalid or corrupted DuckDB backup file: {e}") from e

    @staticmethod
    async def restore_backup(file_source: bytes | Path):
        """
        Validate and atomically restore the database from bytes or a staged temp file.
        Never overwrites the live DB until the candidate passes DuckDB read-only validation.
        """
        import tempfile
        from app.core.db import get_db_lock
        from app.services.maintenance.locks import maintenance_lock

        settings = get_settings()
        db_path = Path(settings.db_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        backup_db_path = db_path.with_suffix(".duckdb.bak")

        logger.info(f"Starting database restore to {db_path}")

        def sync_restore():
            owns_stage = False
            if isinstance(file_source, (bytes, bytearray)):
                fd, tmp_name = tempfile.mkstemp(prefix=".restore_", suffix=".duckdb", dir=str(db_path.parent))
                stage_path = Path(tmp_name)
                owns_stage = True
                try:
                    with os.fdopen(fd, "wb") as f:
                        f.write(file_source)
                except Exception:
                    if stage_path.exists():
                        stage_path.unlink()
                    raise
            else:
                src = Path(file_source)
                if src.parent.resolve() == db_path.parent.resolve():
                    stage_path = src
                else:
                    fd, tmp_name = tempfile.mkstemp(prefix=".restore_", suffix=".duckdb", dir=str(db_path.parent))
                    os.close(fd)
                    stage_path = Path(tmp_name)
                    owns_stage = True
                    shutil.copy2(src, stage_path)

            try:
                # 1. Validate candidate DB BEFORE touching live connection/files
                SystemService._validate_backup_file(stage_path)

                with maintenance_lock, get_db_lock():
                    import app.core.db as db_module

                    try:
                        # 2. Flush WAL & close shared connection (draining active cursors)
                        if db_path.exists():
                            try:
                                conn = db_module.get_connection()
                                try:
                                    conn.execute("CHECKPOINT")
                                finally:
                                    conn.close()
                            except Exception as cp_err:
                                logger.warning(f"Pre-restore CHECKPOINT skipped: {cp_err}")
                        db_module.close_shared_connection()

                        # 3. Backup current DB for rollback
                        if db_path.exists():
                            shutil.copy2(db_path, backup_db_path)
                            logger.info(f"Created temporary backup at {backup_db_path}")

                        # 4. Remove stale WAL and atomically swap DB file
                        wal_path = Path(str(db_path) + ".wal")
                        if wal_path.exists():
                            wal_path.unlink()

                        os.replace(stage_path, db_path)
                        logger.info("Database file replaced atomically.")

                        # 5. Initialize/Migrate immediately
                        logger.info("Initializing/Migrating restored database...")
                        db_module.init_db()
                        return True
                    except Exception as e:
                        logger.error(f"Failed to restore database: {e}")
                        # Close any handle opened during init_db() before rolling back
                        db_module.close_shared_connection()
                        wal_path = Path(str(db_path) + ".wal")
                        if wal_path.exists():
                            wal_path.unlink()
                        if backup_db_path.exists():
                            os.replace(backup_db_path, db_path)
                            logger.info("Restored from temporary backup after failure.")
                        raise
                    finally:
                        if backup_db_path.exists():
                            backup_db_path.unlink()
            finally:
                if owns_stage and stage_path.exists():
                    stage_path.unlink()

        return await asyncio.to_thread(sync_restore)
