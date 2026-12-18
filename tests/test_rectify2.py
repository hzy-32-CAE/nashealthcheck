import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packaging" / "deb"))
import build_deb  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


class Rectify2Tests(unittest.TestCase):
    def test_service_no_restart_minimal(self):
        text = (build_deb.ASSETS / "nashealthcheck.service").read_text(encoding="utf-8")
        for line in text.splitlines():
            self.assertFalse(line.startswith("Restart"), line)
        self.assertIn("ProtectSystem=full", text)
        self.assertIn("User=nashealthcheck", text)
        self.assertIn("StartLimitBurst=5", text)
        self.assertIn("/var/api", text)

    def test_preinst_creates_dedicated_user(self):
        text = (build_deb.SCRIPTS / "preinst").read_text(encoding="utf-8")
        self.assertIn("useradd", text)
        self.assertIn("--no-create-home", text)
        self.assertIn("nologin", text)

    def test_postinst_unit_fallback_and_user(self):
        text = (build_deb.SCRIPTS / "postinst").read_text(encoding="utf-8")
        self.assertIn("init.d/nashealthcheck.service", text)
        self.assertIn("ln -s", text)
        self.assertIn("useradd", text)

    def test_postrm_purge_removes_user_and_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "nashealthcheck"
            (root / "data").mkdir(parents=True)
            (root / "data" / "x").write_text("x")
            systemd_dir = Path(tmp) / "systemd"
            systemd_dir.mkdir()
            link = systemd_dir / "nashealthcheck.service"
            link.symlink_to(root / "init.d" / "nashealthcheck.service")
            env = dict(os.environ, NASHEALTHCHECK_ROOT=str(root),
                       NASHEALTHCHECK_SYSTEMD_DIR=str(systemd_dir))
            subprocess.run(["bash", str(build_deb.SCRIPTS / "postrm"), "remove"],
                           check=True, env=env, capture_output=True, text=True)
            self.assertFalse(link.exists() or link.is_symlink())
            self.assertFalse((root / "data").exists())
        text = (build_deb.SCRIPTS / "postrm").read_text(encoding="utf-8")
        self.assertIn("userdel", text)

    def test_description_matches_actual_features(self):
        lang = (build_deb.ASSETS / "nashealthcheck.lang").read_text(encoding="utf-8")
        for banned in ("scheduled", "SMART", "RAID", "snapshot",
                       "diagnostic", "report history"):
            self.assertNotIn(banned, lang)
        self.assertIn("Manual, read-only scan", lang)
        self.assertIn("手动点击开始", lang)
        self.assertIn("1.0.2", lang)

    def test_privacy_matches_behaviour(self):
        text = (ROOT / "docs/PRIVACY.md").read_text(encoding="utf-8")
        self.assertIn("手动点击", text)
        self.assertIn("文件元数据", text)
        self.assertIn("不会定时或后台自动扫描", text)


if __name__ == "__main__":
    unittest.main()
