"""Local, read-only storage and backup health checks.

Privacy invariant: this package performs no network access, no telemetry,
and never deletes, moves, or modifies scanned files.
"""

from .scanner import BackupTarget, ScanConfig, scan_paths

__all__ = ["BackupTarget", "ScanConfig", "scan_paths"]
__version__ = "0.1.0"
