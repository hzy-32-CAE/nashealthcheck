from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from healthcheck.report import render_html, render_markdown
from healthcheck.scanner import BackupTarget, ScanConfig, scan_paths


class HealthCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.now = 1_800_000_000.0

    def tearDown(self) -> None:
        # Restore permissions for cleanup if a test changed them.
        for path in self.base.rglob("*"):
            try:
                if path.is_dir() and not path.is_symlink():
                    path.chmod(0o700)
            except OSError:
                pass
        self.tmp.cleanup()

    def write(self, relative: str, data: bytes, age_days: float = 0) -> Path:
        path = self.base / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        mtime = self.now - age_days * 86400
        os.utime(path, (mtime, mtime))
        return path

    def config(self, **kwargs) -> ScanConfig:
        values = {
            "large_file_bytes": 1024,
            "old_file_days": 365,
            "top_n": 20,
            "now": self.now,
        }
        values.update(kwargs)
        return ScanConfig(**values)

    def test_duplicates_large_old_and_ranking(self) -> None:
        payload = b"A" * 4096
        self.write("share-a/photos/copy.bin", payload)
        self.write("share-b/backup/copy.bin", payload)
        self.write("share-a/video/large.bin", b"B" * 8192)
        self.write("share-a/archive/old.bin", b"C" * 2048, age_days=800)
        self.write("share-a/notes/readme.txt", b"hello")

        result = scan_paths([self.base / "share-a", self.base / "share-b"], config=self.config())

        self.assertEqual(result.total_files, 5)
        self.assertEqual(len(result.duplicate_groups), 1)
        self.assertEqual(result.duplicate_groups[0]["copies"], 2)
        self.assertEqual(result.reclaimable_bytes, 4096)
        self.assertTrue(any(item["path"].endswith("large.bin") for item in result.large_files))
        self.assertTrue(any(item["path"].endswith("old.bin") for item in result.old_files))
        self.assertTrue(result.directory_ranking)

    def test_same_size_different_content_not_duplicate(self) -> None:
        self.write("a/one.bin", b"A" * 2048)
        self.write("a/two.bin", b"B" * 2048)
        result = scan_paths([self.base / "a"], config=self.config())
        self.assertEqual(result.duplicate_groups, [])

    def test_hard_link_not_counted_as_reclaimable_duplicate(self) -> None:
        original = self.write("a/original.bin", b"H" * 2048)
        linked = self.base / "a" / "linked.bin"
        try:
            os.link(original, linked)
        except OSError:
            self.skipTest("filesystem does not support hard links")
        result = scan_paths([self.base / "a"], config=self.config())
        self.assertEqual(result.duplicate_groups, [])
        self.assertEqual(result.reclaimable_bytes, 0)

    def test_backup_stale_and_capacity_drop(self) -> None:
        self.write("backup/current.bin", b"X" * 100, age_days=10)
        previous = {"backups": [{"label": "主备份", "total_files": 10, "total_bytes": 10000}]}
        result = scan_paths(
            [self.base / "backup"],
            backups=[BackupTarget("主备份", self.base / "backup", max_age_hours=48)],
            config=self.config(),
            previous_state=previous,
        )
        alerts = result.backups[0]["alerts"]
        self.assertIn("stale", alerts)
        self.assertIn("capacity_drop", alerts)
        self.assertIn("file_count_drop", alerts)
        self.assertFalse(result.backups[0]["healthy"])

    def test_backup_healthy(self) -> None:
        self.write("backup/fresh.bin", b"Y" * 100, age_days=0.1)
        result = scan_paths(
            [self.base / "backup"],
            backups=[BackupTarget("主备份", self.base / "backup", max_age_hours=48)],
            config=self.config(),
        )
        self.assertTrue(result.backups[0]["healthy"])

    def test_symlinks_skipped_and_empty_directory(self) -> None:
        target = self.write("real/file.txt", b"data")
        (self.base / "empty").mkdir()
        try:
            (self.base / "real" / "link.txt").symlink_to(target)
            (self.base / "link-dir").symlink_to(self.base / "real", target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        result = scan_paths([self.base], config=self.config())
        self.assertEqual(result.total_files, 1)
        self.assertGreaterEqual(result.skipped_symlinks, 2)
        self.assertEqual(result.roots[0]["empty_directories"], 1)

    def test_permission_error_is_reported_without_absolute_path(self) -> None:
        self.write("root/visible.txt", b"ok")
        secret = self.base / "root" / "blocked"
        secret.mkdir()
        (secret / "hidden.txt").write_bytes(b"no")
        secret.chmod(0)
        try:
            result = scan_paths([self.base / "root"], config=self.config())
        finally:
            secret.chmod(0o700)
        if os.geteuid() == 0:
            self.skipTest("root can read despite permission bits")
        self.assertTrue(any(item["code"] == "permission_denied" for item in result.errors))
        self.assertNotIn(str(self.base), str(result.errors))

    def test_missing_root_and_empty_root(self) -> None:
        (self.base / "empty").mkdir()
        result = scan_paths([self.base / "missing", self.base / "empty"], config=self.config())
        self.assertEqual(result.total_files, 0)
        self.assertTrue(any(item["code"] == "root_not_found" for item in result.errors))

    def test_privacy_report_hides_names_and_absolute_paths(self) -> None:
        self.write("share/private-family-photo.jpg", b"P" * 2048)
        self.write("other/private-family-photo.jpg", b"P" * 2048)
        result = scan_paths([self.base / "share", self.base / "other"], config=self.config())
        report = render_markdown(result, privacy=True)
        self.assertNotIn("private-family-photo", report)
        self.assertNotIn(str(self.base), report)
        self.assertIn("已隐藏-", report)

    def test_html_report_escapes_names(self) -> None:
        self.write("share/<script>.bin", b"S" * 2048)
        result = scan_paths([self.base / "share"], config=self.config())
        report = render_html(result, privacy=False)
        self.assertIn("&lt;script&gt;.bin", report)
        self.assertNotIn("<script>.bin", report)
        self.assertIn("default-src 'none'", report)

    def test_scan_does_not_modify_files(self) -> None:
        path = self.write("share/file.bin", b"M" * 2048, age_days=2)
        before = (path.read_bytes(), path.stat().st_mtime_ns, path.stat().st_size)
        scan_paths([self.base / "share"], config=self.config())
        after = (path.read_bytes(), path.stat().st_mtime_ns, path.stat().st_size)
        self.assertEqual(before, after)

    def test_performance_sample_many_small_files(self) -> None:
        for index in range(1000):
            self.write(f"many/{index % 20:02d}/file-{index:04d}.txt", b"x" * 128)
        started = time.perf_counter()
        result = scan_paths([self.base / "many"], config=self.config(large_file_bytes=10**9))
        elapsed = time.perf_counter() - started
        self.assertEqual(result.total_files, 1000)
        self.assertLess(elapsed, 10.0)


if __name__ == "__main__":
    unittest.main()
