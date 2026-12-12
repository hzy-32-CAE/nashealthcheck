import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packaging" / "deb"))

from healthcheck import webui  # noqa: E402
import build_deb  # noqa: E402


class WebUiTests(unittest.TestCase):
    def test_rejects_system_and_relative_roots(self):
        for raw in ("/etc", "/usr/local", "relative/path", "/", ""):
            with self.assertRaises(ValueError):
                webui.validate_roots(raw)

    def test_scan_writes_private_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            share = Path(tmp) / "share"
            share.mkdir()
            (share / "a.bin").write_bytes(b"x" * 2048)
            (share / "b.bin").write_bytes(b"x" * 2048)
            os.environ["NASHEALTHCHECK_DATA"] = str(Path(tmp) / "data")
            try:
                report = webui.run_scan(str(share), privacy=True)
            finally:
                del os.environ["NASHEALTHCHECK_DATA"]
            self.assertIn("健康", report)
            self.assertNotIn("a.bin", report)  # privacy mode hides names
            saved = Path(tmp) / "data" / "last-report.html"
            self.assertEqual(oct(saved.stat().st_mode & 0o777), "0o600")


class PackagingTests(unittest.TestCase):
    def test_config_ini_fields(self):
        # Calibrated to the official iframe template (guide 8.4.1).
        for platform in ("x86_64", "aarch64"):
            config = json.loads(build_deb.config_ini(platform))
            for field in ("id", "icon", "publisher", "exec", "type", "path",
                          "version", "beta", "low_version", "category",
                          "relation", "platform", "application_type",
                          "system_id", "package", "user",
                          "allow_open_in_mobile", "help"):
                self.assertIn(field, config)
            self.assertIs(config["exec"], True)
            self.assertEqual(config["type"], "iframe")
            self.assertEqual(config["path"], "/nashealthcheck/")
            self.assertNotIn("open_path", config)  # mutually exclusive
            self.assertNotIn("depend", config)  # Docker-only field
            self.assertNotIn("name", config)
            self.assertEqual(config["category"], ["Utilities", "Backup_Sync"])
            self.assertEqual(config["low_version"], "7.0")
            self.assertEqual(config["platform"], platform)
            self.assertEqual(config["user"], "nashealthcheck")
            self.assertEqual(config["publisher"], "HomeNAS Tools")

    def test_platform_auth_requires_both_headers(self):
        good = {"Cookie": "TMSESSNAME=abc; X-Csrf-Token=tok",
                "X-Csrf-Token": "tok"}
        self.assertTrue(webui.validate_platform_auth(good))
        self.assertFalse(webui.validate_platform_auth(
            {"Cookie": "TMSESSNAME=abc; X-Csrf-Token=tok"}))
        self.assertFalse(webui.validate_platform_auth(
            {"X-Csrf-Token": "tok"}))
        self.assertFalse(webui.validate_platform_auth(
            {"Cookie": "TMSESSNAME=abc; X-Csrf-Token=other",
             "X-Csrf-Token": "tok"}))
        self.assertFalse(webui.validate_platform_auth({}))

    def test_normalize_path(self):
        self.assertEqual(webui.normalize_path("/v2/proxy/nashealthcheck/scan"), "/scan")
        self.assertEqual(webui.normalize_path("/nashealthcheck/report"), "/report")
        self.assertEqual(webui.normalize_path("/healthz"), "/healthz")

    def test_lang_has_26_languages(self):
        text = (build_deb.ASSETS / "nashealthcheck.lang").read_text(encoding="utf-8")
        for lang in ("zh-cn", "zh-hk", "en-us", "ko-kr", "ja-jp", "de-de", "fr-fr",
                     "it-it", "es-es", "hu-hu", "pl-pl", "tr-tr", "ru-ru", "pt-pt",
                     "cs-cz", "da-dk", "nl-nl", "nb-no", "sv-se", "el-gr",
                     "ro-ro", "th-th", "vi-vn", "id-id", "ar-sa", "he-il"):
            self.assertIn(f"[{lang}]", text)
        self.assertEqual(text.count("name ="), 26)
        self.assertNotIn("\r", text)

    def test_icon_svg_constraints(self):
        svg = (build_deb.ASSETS / "images/icons/nashealthcheck.svg").read_text(encoding="utf-8")
        self.assertIn("viewBox", svg)
        self.assertLess(len(svg.encode()), 50 * 1024)
        for banned in ("<script", "foreignObject", "onclick", "javascript:"):
            self.assertNotIn(banned, svg)

    def test_scripts_no_network(self):
        for name in ("preinst", "postinst", "prerm", "postrm"):
            text = (build_deb.SCRIPTS / name).read_text(encoding="utf-8")
            for banned in ("curl", "wget", "apt ", "pip ", "useradd", "rm -rf /"):
                self.assertNotIn(banned, text, f"{name} contains {banned}")


if __name__ == "__main__":
    unittest.main()
