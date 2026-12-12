from __future__ import annotations

import hashlib
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class BackupTarget:
    """A backup directory identified by a non-sensitive display label."""

    label: str
    path: Path
    max_age_hours: float = 48.0


@dataclass
class ScanConfig:
    large_file_bytes: int = 1024 * 1024 * 1024
    old_file_days: int = 365
    top_n: int = 20
    duplicate_min_bytes: int = 1
    verify_duplicates: bool = True
    sample_bytes: int = 64 * 1024
    capacity_drop_ratio: float = 0.20
    file_count_drop_ratio: float = 0.20
    now: float | None = None


@dataclass
class FileRecord:
    root_index: int
    relative_path: str
    size: int
    mtime: float
    # Internal only; never rendered. Used to avoid counting hard links twice
    # as independent duplicate copies.
    device: int = 0
    inode: int = 0
    sample_hash: str = ""
    full_hash: str = ""


@dataclass
class ScanResult:
    generated_at: float
    roots: list[dict]
    total_files: int
    total_bytes: int
    directory_ranking: list[dict]
    large_files: list[dict]
    old_files: list[dict]
    duplicate_groups: list[dict]
    reclaimable_bytes: int
    backups: list[dict]
    errors: list[dict]
    skipped_symlinks: int
    elapsed_seconds: float
    state: dict = field(default_factory=dict)


def _safe_relative(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix() or "."
    except ValueError:
        return path.name


def _hash_sample(path: Path, size: int, sample_bytes: int) -> str:
    digest = hashlib.sha256()
    digest.update(str(size).encode("ascii"))
    with path.open("rb") as handle:
        digest.update(handle.read(sample_bytes))
        if size > sample_bytes:
            middle = max(0, size // 2 - sample_bytes // 2)
            handle.seek(middle)
            digest.update(handle.read(sample_bytes))
            handle.seek(max(0, size - sample_bytes))
            digest.update(handle.read(sample_bytes))
    return digest.hexdigest()


def _hash_full(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _walk_root(root: Path, root_index: int, errors: list[dict]) -> tuple[list[FileRecord], int, int]:
    records: list[FileRecord] = []
    skipped_symlinks = 0
    empty_directories = 0

    if not root.exists():
        errors.append({"root": root_index + 1, "code": "root_not_found", "path": "."})
        return records, skipped_symlinks, empty_directories
    if root.is_symlink():
        errors.append({"root": root_index + 1, "code": "root_symlink_refused", "path": "."})
        return records, 1, empty_directories
    if root.is_file():
        try:
            stat = root.stat()
            records.append(FileRecord(root_index, root.name, stat.st_size, stat.st_mtime, stat.st_dev, stat.st_ino))
        except OSError:
            errors.append({"root": root_index + 1, "code": "stat_failed", "path": root.name})
        return records, skipped_symlinks, empty_directories

    stack = [root]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as iterator:
                entries = list(iterator)
        except PermissionError:
            errors.append({"root": root_index + 1, "code": "permission_denied", "path": _safe_relative(current, root)})
            continue
        except OSError:
            errors.append({"root": root_index + 1, "code": "read_failed", "path": _safe_relative(current, root)})
            continue

        if not entries and current != root:
            empty_directories += 1

        # Deterministic traversal makes reports and tests stable.
        for entry in sorted(entries, key=lambda item: item.name):
            path = Path(entry.path)
            try:
                if entry.is_symlink():
                    skipped_symlinks += 1
                    continue
                if entry.is_dir(follow_symlinks=False):
                    stack.append(path)
                elif entry.is_file(follow_symlinks=False):
                    stat = entry.stat(follow_symlinks=False)
                    records.append(
                        FileRecord(
                            root_index=root_index,
                            relative_path=_safe_relative(path, root),
                            size=stat.st_size,
                            mtime=stat.st_mtime,
                            device=stat.st_dev,
                            inode=stat.st_ino,
                        )
                    )
            except PermissionError:
                errors.append({"root": root_index + 1, "code": "permission_denied", "path": _safe_relative(path, root)})
            except OSError:
                errors.append({"root": root_index + 1, "code": "stat_failed", "path": _safe_relative(path, root)})

    return records, skipped_symlinks, empty_directories


def _directory_ranking(records: Iterable[FileRecord], top_n: int) -> list[dict]:
    totals: dict[tuple[int, str], dict] = {}
    for record in records:
        parts = Path(record.relative_path).parts[:-1]
        # Aggregate every ancestor so users can see which branch owns space.
        for depth in range(1, len(parts) + 1):
            directory = "/".join(parts[:depth])
            key = (record.root_index, directory)
            item = totals.setdefault(
                key,
                {"root": record.root_index + 1, "directory": directory, "bytes": 0, "files": 0},
            )
            item["bytes"] += record.size
            item["files"] += 1
    return sorted(totals.values(), key=lambda item: (-item["bytes"], item["root"], item["directory"]))[:top_n]


def _duplicate_groups(
    records: list[FileRecord],
    roots: list[Path],
    config: ScanConfig,
    errors: list[dict],
) -> tuple[list[dict], int]:
    by_size: dict[int, list[FileRecord]] = {}
    for record in records:
        if record.size >= config.duplicate_min_bytes:
            by_size.setdefault(record.size, []).append(record)

    groups: list[dict] = []
    reclaimable = 0

    for size, same_size in sorted(by_size.items()):
        if len(same_size) < 2:
            continue

        # Collapse hard links first: they are one physical copy, not a
        # reclaimable duplicate set.
        physical: dict[tuple[int, int], FileRecord] = {}
        for record in same_size:
            key = (record.device, record.inode) if record.inode else (id(record), 0)
            physical.setdefault(key, record)
        candidates = list(physical.values())
        if len(candidates) < 2:
            continue

        by_sample: dict[str, list[FileRecord]] = {}
        for record in candidates:
            path = roots[record.root_index] / record.relative_path
            try:
                record.sample_hash = _hash_sample(path, record.size, config.sample_bytes)
            except OSError:
                errors.append({"root": record.root_index + 1, "code": "hash_failed", "path": record.relative_path})
                continue
            by_sample.setdefault(record.sample_hash, []).append(record)

        for sample_group in by_sample.values():
            if len(sample_group) < 2:
                continue
            if config.verify_duplicates:
                by_full: dict[str, list[FileRecord]] = {}
                for record in sample_group:
                    path = roots[record.root_index] / record.relative_path
                    try:
                        record.full_hash = _hash_full(path)
                    except OSError:
                        errors.append({"root": record.root_index + 1, "code": "hash_failed", "path": record.relative_path})
                        continue
                    by_full.setdefault(record.full_hash, []).append(record)
                verified_groups = [group for group in by_full.values() if len(group) >= 2]
                confidence = "full_hash"
            else:
                verified_groups = [sample_group]
                confidence = "sample_hash"

            for group in verified_groups:
                group_reclaimable = size * (len(group) - 1)
                reclaimable += group_reclaimable
                groups.append(
                    {
                        "size_each": size,
                        "copies": len(group),
                        "reclaimable_bytes": group_reclaimable,
                        "confidence": confidence,
                        "files": [
                            {"root": record.root_index + 1, "path": record.relative_path}
                            for record in sorted(group, key=lambda item: (item.root_index, item.relative_path))
                        ],
                    }
                )

    groups.sort(key=lambda item: (-item["reclaimable_bytes"], -item["size_each"]))
    return groups[: config.top_n], reclaimable


def _backup_status(
    target: BackupTarget,
    previous: dict | None,
    config: ScanConfig,
    now: float,
) -> tuple[dict, dict]:
    errors: list[dict] = []
    records, skipped, _ = _walk_root(target.path, 0, errors)
    total_bytes = sum(record.size for record in records)
    newest_mtime = max((record.mtime for record in records), default=None)
    age_hours = None if newest_mtime is None else max(0.0, (now - newest_mtime) / 3600)
    alerts: list[str] = []

    if errors:
        alerts.append("scan_incomplete")
    if not records:
        alerts.append("empty_or_missing")
    if age_hours is not None and age_hours > target.max_age_hours:
        alerts.append("stale")

    if previous:
        previous_bytes = int(previous.get("total_bytes", 0) or 0)
        previous_files = int(previous.get("total_files", 0) or 0)
        if previous_bytes > 0 and total_bytes < previous_bytes * (1 - config.capacity_drop_ratio):
            alerts.append("capacity_drop")
        if previous_files > 0 and len(records) < previous_files * (1 - config.file_count_drop_ratio):
            alerts.append("file_count_drop")

    status = {
        "label": target.label,
        "total_files": len(records),
        "total_bytes": total_bytes,
        "newest_age_hours": None if age_hours is None else round(age_hours, 2),
        "max_age_hours": target.max_age_hours,
        "skipped_symlinks": skipped,
        "alerts": alerts,
        "healthy": not alerts,
    }
    state = {
        "label": target.label,
        "total_files": len(records),
        "total_bytes": total_bytes,
        "checked_at": now,
    }
    return status, state


def scan_paths(
    roots: Iterable[Path | str],
    backups: Iterable[BackupTarget] = (),
    config: ScanConfig | None = None,
    previous_state: dict | None = None,
) -> ScanResult:
    """Scan roots without modifying them.

    Absolute root paths are deliberately omitted from the result. Reports use
    root numbers and relative paths; privacy mode can hide even those.
    """

    config = config or ScanConfig()
    started = time.perf_counter()
    now = config.now if config.now is not None else time.time()
    root_paths = [Path(root).expanduser() for root in roots]

    all_records: list[FileRecord] = []
    errors: list[dict] = []
    root_summaries: list[dict] = []
    skipped_symlinks = 0

    for index, root in enumerate(root_paths):
        records, skipped, empty_dirs = _walk_root(root, index, errors)
        all_records.extend(records)
        skipped_symlinks += skipped
        root_summaries.append(
            {
                "root": index + 1,
                "files": len(records),
                "bytes": sum(record.size for record in records),
                "empty_directories": empty_dirs,
                "skipped_symlinks": skipped,
            }
        )

    large = sorted(
        (record for record in all_records if record.size >= config.large_file_bytes),
        key=lambda record: (-record.size, record.root_index, record.relative_path),
    )[: config.top_n]
    old_cutoff = now - config.old_file_days * 86400
    old = sorted(
        (record for record in all_records if record.mtime < old_cutoff),
        key=lambda record: (-record.size, record.mtime),
    )[: config.top_n]

    duplicate_groups, reclaimable = _duplicate_groups(all_records, root_paths, config, errors)

    previous_backups = {}
    if previous_state:
        for item in previous_state.get("backups", []):
            if isinstance(item, dict) and item.get("label"):
                previous_backups[str(item["label"])] = item

    backup_statuses: list[dict] = []
    backup_states: list[dict] = []
    for target in backups:
        status, state = _backup_status(target, previous_backups.get(target.label), config, now)
        backup_statuses.append(status)
        backup_states.append(state)

    return ScanResult(
        generated_at=now,
        roots=root_summaries,
        total_files=len(all_records),
        total_bytes=sum(record.size for record in all_records),
        directory_ranking=_directory_ranking(all_records, config.top_n),
        large_files=[
            {"root": r.root_index + 1, "path": r.relative_path, "bytes": r.size, "mtime": r.mtime}
            for r in large
        ],
        old_files=[
            {
                "root": r.root_index + 1,
                "path": r.relative_path,
                "bytes": r.size,
                "age_days": round(max(0.0, (now - r.mtime) / 86400), 1),
            }
            for r in old
        ],
        duplicate_groups=duplicate_groups,
        reclaimable_bytes=reclaimable,
        backups=backup_statuses,
        errors=errors[: config.top_n],
        skipped_symlinks=skipped_symlinks,
        elapsed_seconds=round(time.perf_counter() - started, 6),
        state={"version": 1, "backups": backup_states},
    )
