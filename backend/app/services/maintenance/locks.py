import threading

# Shared reentrant lock serializing all retention rollups, pruning, and compaction.
# Prevents concurrent prune/AdGuard sync runs from double-counting hourly rollups.
maintenance_lock = threading.RLock()


class MaintenanceBusyError(RuntimeError):
    """Raised when a manual maintenance request collides with an active maintenance run."""
