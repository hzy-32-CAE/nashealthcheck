import http.client
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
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

    def test_validate_roots_resolves_traversal_and_parent_symlink(self):
        # /mnt/../etc must be judged after resolve, not by raw string.
        with self.assertRaises(ValueError):
            webui.validate_roots("/mnt/../etc")
        with tempfile.TemporaryDirectory() as tmp:
            link_parent = Path(tmp) / "link-to-etc"
            link_parent.symlink_to("/etc", target_is_directory=True)
            with self.assertRaises(ValueError):
                webui.validate_roots(str(link_parent / "ssl"))
            # Parent symlink to an allowed dir resolves and is accepted
            # under its real path.
            share = Path(tmp) / "share"
            share.mkdir()
            alias = Path(tmp) / "alias"
            alias.symlink_to(tmp, target_is_directory=True)
            roots = webui.validate_roots(str(alias / "share"))
            self.assertEqual(roots, [str(share.resolve())])

    def test_no_tcp_listener_branch(self):
        source = Path(webui.__file__).read_text(encoding="utf-8")
        self.assertNotIn("NASHEALTHCHECK_PORT", source)
        self.assertNotIn("ThreadingHTTPServer", source)
        self.assertNotIn("Access-Control-Allow-Origin", source)

    def test_socket_response_has_no_cors_and_rejects_bad_length(self):
        with tempfile.TemporaryDirectory() as tmp:
            sock_path = str(Path(tmp) / "api.sock")
            thread = threading.Thread(
                target=webui.serve_socket, args=(sock_path,), daemon=True)
            thread.start()
            for _ in range(100):
                if Path(sock_path).exists():
                    break
                threading.Event().wait(0.02)

            class UnixHTTP(http.client.HTTPConnection):
                def connect(self):
                    self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                    self.sock.connect(sock_path)

            conn = UnixHTTP("localhost", timeout=5)
            conn.request("GET", "/healthz")
            resp = conn.getresponse()
            resp.read()
            self.assertEqual(resp.status, 200)
            self.assertIsNone(resp.getheader("Access-Control-Allow-Origin"))
            self.assertIsNone(resp.getheader("Access-Control-Allow-Credentials"))
            conn.close()

            raw = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            raw.connect(sock_path)
            raw.sendall(
                b"POST /scan HTTP/1.1\r\nHost: x\r\n"
                b"Cookie: TMSESSNAME=a; X-Csrf-Token=t\r\n"
                b"X-Csrf-Token: t\r\nContent-Length: not-a-number\r\n\r\n")
            data = raw.recv(4096)
            raw.close()
            self.assertIn(b"400", data.split(b"\r\n", 1)[0])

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
            self.assertEqual(config["low_version"], "TOS7.0")
            self.assertIs(config["beta"], False)
            self.assertEqual(config["version"], "1.0.1")
            self.assertIn("PRIVACY.md", config["help"])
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

    def test_service_template_hardening(self):
        # Aligned with the official TOS 7 Deb template hardening set;
        # extra network-namespace directives were removed in 1.0.1
        # because they can block service start-up on TOS.
        text = (build_deb.ASSETS / "nashealthcheck.service").read_text(encoding="utf-8")
        for directive in ("User=nashealthcheck", "ProtectSystem=strict",
                          "NoNewPrivileges=true", "Restart=on-failure",
                          "ExecStartPre=-/bin/rm -f /var/api/nashealthcheck.sock",
                          "ReadWritePaths=/usr/local/nashealthcheck/data "
                          "/usr/local/nashealthcheck/logs /var/api"):
            self.assertIn(directive, text)
        for banned in ("PrivateNetwork", "IPAddressDeny",
                       "RestrictAddressFamilies", "User=root"):
            self.assertNotIn(banned, text)

    def test_postrm_purge_removes_webui_residual(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "nashealthcheck"
            for sub in ("data", "logs", "config"):
                (root / sub).mkdir(parents=True)
                (root / sub / "x").write_text("x")
            for name in ("index.html", "app.js", "styles.css"):
                (root / name).write_text("x")
            keep = root / "keep.txt"
            keep.write_text("x")
            env = dict(os.environ, NASHEALTHCHECK_ROOT=str(root))
            subprocess.run(
                ["bash", str(build_deb.SCRIPTS / "postrm"), "purge"],
                check=True, env=env, capture_output=True, text=True)
            for sub in ("data", "logs", "config"):
                self.assertFalse((root / sub).exists())
            for name in ("index.html", "app.js", "styles.css"):
                self.assertFalse((root / name).exists())
            self.assertFalse(keep.exists())  # purge removes the app dir

    def test_scripts_no_network(self):
        for name in ("preinst", "postinst", "prerm", "postrm"):
            text = (build_deb.SCRIPTS / name).read_text(encoding="utf-8")
            for banned in ("curl", "wget", "apt ", "pip ", "useradd", "rm -rf /"):
                self.assertNotIn(banned, text, f"{name} contains {banned}")


if __name__ == "__main__":
    unittest.main()
