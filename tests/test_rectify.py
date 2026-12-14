import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packaging" / "deb"))

from healthcheck import webui  # noqa: E402
import build_deb  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


class RectifyTests(unittest.TestCase):
    def test_no_beta_marker(self):
        self.assertEqual(build_deb.VERSION, "1.0.1")
        for platform in ("x86_64", "aarch64"):
            config = json.loads(build_deb.config_ini(platform))
            self.assertIs(config["beta"], False)
            self.assertNotRegex(config["version"], r"beta|alpha|rc")
        self.assertNotIn("beta=true", (ROOT / "docs/SUBMISSION.md").read_text(encoding="utf-8").split("1.0.1")[0][-200:])

    def test_privacy_policy_complete(self):
        text = (ROOT / "repo-staging/docs/PRIVACY.md").read_text(encoding="utf-8")
        for keyword in ("保留期", "访问", "更正", "删除", "安全措施",
                        "第三方共享", "清除本应用数据", "0600",
                        "Retention".lower() if False else "retention",
                        "Third-party sharing"):
            self.assertIn(keyword, text)
        self.assertIn("PRIVACY.md", (ROOT / "repo-staging/README.md").read_text(encoding="utf-8"))
        self.assertIn("隐私政策", webui.PRIVACY_POLICY_HTML)
        self.assertIn("第三方共享", webui.PRIVACY_POLICY_HTML)

    def test_clear_app_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "nashealthcheck"
            for sub in ("data", "logs", "config"):
                (root / sub).mkdir(parents=True)
                (root / sub / "x").write_text("x")
            os.environ["NASHEALTHCHECK_ROOT"] = str(root)
            try:
                removed = webui.clear_app_data()
            finally:
                del os.environ["NASHEALTHCHECK_ROOT"]
            self.assertEqual(removed, 3)
            for sub in ("data", "logs", "config"):
                self.assertEqual(list((root / sub).iterdir()), [])

    def test_postrm_remove_cleans_residual_upgrade_keeps(self):
        for action, should_exist in (("remove", False), ("upgrade", True)):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / "nashealthcheck"
                for sub in ("data", "logs", "config"):
                    (root / sub).mkdir(parents=True)
                    (root / sub / "state.json").write_text("{}")
                (root / "index.html").write_text("x")
                env = dict(os.environ, NASHEALTHCHECK_ROOT=str(root))
                subprocess.run(["bash", str(build_deb.SCRIPTS / "postrm"), action],
                               check=True, env=env, capture_output=True, text=True)
                self.assertEqual((root / "data").exists(), should_exist, action)
                self.assertEqual((root / "index.html").exists(), should_exist, action)

    def test_prerm_upgrade_does_not_disable(self):
        text = (build_deb.SCRIPTS / "prerm").read_text(encoding="utf-8")
        upgrade_block = text.split("upgrade|failed-upgrade)")[1]
        self.assertNotIn("disable", upgrade_block)
        self.assertNotIn("stop", upgrade_block)

    def test_postinst_chowns_app_root_and_starts(self):
        text = (build_deb.SCRIPTS / "postinst").read_text(encoding="utf-8")
        self.assertIn('chown -R "$APP_USER:$APP_USER" "$APP_ROOT"', text)
        self.assertIn("systemctl start nashealthcheck.service", text)
        self.assertIn("mkdir -p", text)
        self.assertIn("/var/api", text)

    def test_no_docker_artifacts_in_staging(self):
        staging = ROOT / "repo-staging"
        names = {p.name for p in staging.rglob("*")}
        self.assertNotIn("Dockerfile", names)
        self.assertNotIn("docker-compose.draft.yml", names)
        self.assertNotIn("docker-compose.yml", names)


if __name__ == "__main__":
    unittest.main()
