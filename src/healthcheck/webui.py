"""Backend service for the TOS Deb package (WebUI Internal Open).

Per the official TOS 7 Deb specification (guide ch. 8.3.1/8.9/8.10):
- The backend listens on the Unix socket /var/api/<appid>.sock and
  speaks HTTP over it; the static frontend (webui.bz2) reaches it via
  the platform proxy path /v2/proxy/<appid>/<api_name>.
- Every API request must carry BOTH the platform Cookie header
  (TMSESSNAME + X-Csrf-Token) and the X-Csrf-Token header with a
  matching value; anything else is unauthenticated (401). There is
  no Cookie-only fallback.
- No listening TCP port, no outbound requests, no telemetry.
  Scanning is read-only; reports/state are written 0600 under the
  app data directory. There is deliberately no TCP fallback: the
  Unix socket behind the platform proxy is the only entry point.
"""
from __future__ import annotations

import html
import json
import os
import socket
import socketserver
import threading
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .report import render_html
from .scanner import ScanConfig, scan_paths

APP_ID = "nashealthcheck"
DEFAULT_SOCKET = f"/var/api/{APP_ID}.sock"
FORBIDDEN_ROOTS = {"/", "/bin", "/boot", "/dev", "/etc", "/lib", "/proc", "/root", "/sbin", "/sys", "/usr", "/var"}
_scan_lock = threading.Lock()


def app_root() -> Path:
    return Path(os.environ.get("NASHEALTHCHECK_ROOT", f"/usr/local/{APP_ID}"))


def data_dir() -> Path:
    path = Path(os.environ.get("NASHEALTHCHECK_DATA", str(app_root() / "data")))
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o750)
    except OSError:
        pass
    return path


def _write_private(path: Path, content: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
    except Exception:
        try:
            os.close(fd)
        except OSError:
            pass
        raise


PRIVACY_POLICY_HTML = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>隐私政策 / Privacy Policy</title></head><body>
<h1>隐私政策 / Privacy Policy</h1>
<p>存储与备份健康体检（Storage &amp; Backup Health Check），发布者 HomeNAS Tools。
完整政策见 https://github.com/hzy-32-CAE/nashealthcheck/blob/main/docs/PRIVACY.md</p>
<h2>收集与处理</h2>
<p>本应用只读扫描你授权的共享文件夹，全部处理在本机完成；不收集、
不上传任何个人数据，无遥测、无出站网络请求。</p>
<h2>本地保存与保留期</h2>
<p>仅在本机应用数据目录保存最近一份报告与备份聚合状态（标签、文件数、
总容量、检查时间），不保存绝对路径、文件名、文件内容或哈希。
数据保留到你使用应用内「清除本应用数据」、卸载应用为止。</p>
<h2>你的权利与删除渠道</h2>
<p>你可随时查看报告（访问）、重新扫描更新（更正）、点击应用内
「清除本应用数据」或卸载应用（删除全部本地数据）；也可通过
GitHub Issues 联系发布者。</p>
<h2>安全措施</h2>
<p>专用非 root 用户运行；报告与状态文件权限 0600、数据目录 0750；
界面经 TOS 平台代理复用登录鉴权（Cookie + X-Csrf-Token 双头校验），
不监听 TCP 端口。</p>
<h2>第三方共享</h2>
<p>不与任何第三方共享数据；无第三方 SDK、无云端服务。</p>
<h2>English summary</h2>
<p>All processing is local and read-only. No personal data is collected,
uploaded or shared with third parties. Only the latest report and
aggregate backup state are kept on the device (0600) until you clear
them in the app or uninstall. You may access, correct (re-scan) and
delete your data at any time via the in-app clear function, uninstall,
or GitHub Issues.</p>
</body></html>
"""


def clear_app_data() -> int:
    """Delete app-owned report/state/log/config files (user rights)."""
    removed = 0
    for sub in ("data", "logs", "config"):
        directory = app_root() / sub
        if os.environ.get("NASHEALTHCHECK_DATA") and sub == "data":
            directory = Path(os.environ["NASHEALTHCHECK_DATA"])
        if not directory.is_dir():
            continue
        for entry in directory.iterdir():
            if entry.is_file() or entry.is_symlink():
                entry.unlink()
                removed += 1
    return removed


def validate_roots(raw: str) -> list[str]:
    roots: list[str] = []
    for line in raw.splitlines():
        value = line.strip()
        if not value:
            continue
        path = Path(value)
        if not path.is_absolute():
            raise ValueError("扫描目录必须填写绝对路径。")
        if path.is_symlink():
            raise ValueError("扫描目录不存在，或是符号链接。")
        # Resolve ".." and parent symlinks BEFORE the system-directory
        # check so /mnt/../etc or a symlinked parent cannot smuggle a
        # system directory past the denylist.
        resolved_path = path.resolve()
        resolved = str(resolved_path)
        if resolved in FORBIDDEN_ROOTS or any(
            resolved == root or resolved.startswith(root + "/")
            for root in FORBIDDEN_ROOTS
            if root != "/"
        ):
            raise ValueError("不能扫描系统目录，请选择共享文件夹。")
        if not resolved_path.is_dir():
            raise ValueError("扫描目录不存在，或是符号链接。")
        roots.append(resolved)
    if not roots:
        raise ValueError("请至少填写一个共享文件夹路径。")
    if len(roots) > 20:
        raise ValueError("一次最多扫描 20 个目录。")
    return roots


def run_scan(raw_roots: str, privacy: bool = True) -> str:
    roots = validate_roots(raw_roots)
    if not _scan_lock.acquire(blocking=False):
        raise RuntimeError("已有扫描正在进行，请稍后再试。")
    try:
        previous = None
        state_path = data_dir() / "state.json"
        if state_path.exists():
            try:
                previous = json.loads(state_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                previous = None
        result = scan_paths(roots, config=ScanConfig(), previous_state=previous)
        report = render_html(result, privacy=privacy)
        _write_private(data_dir() / "last-report.html", report)
        _write_private(state_path, json.dumps(result.state, ensure_ascii=False, indent=2) + "\n")
        return report
    finally:
        _scan_lock.release()


def validate_platform_auth(headers) -> bool:
    """Official TOS auth channel (guide 8.10): Cookie + X-Csrf-Token.

    Both headers are mandatory; the X-Csrf-Token header must match
    the X-Csrf-Token cookie value and TMSESSNAME must be present.
    Session validity itself is enforced by the platform proxy before
    the request reaches this socket.
    """
    cookie_str = headers.get("Cookie", "")
    csrf_header = headers.get("X-Csrf-Token", "")
    if not cookie_str or not csrf_header:
        return False
    parts = {}
    for part in cookie_str.split(";"):
        if "=" in part:
            key, value = part.strip().split("=", 1)
            parts[key.strip()] = value.strip()
    if not parts.get("TMSESSNAME"):
        return False
    return parts.get("X-Csrf-Token", "") == csrf_header


def normalize_path(raw_path: str) -> str:
    """Map proxy/app-prefixed routes to bare API names."""
    path = urlsplit(raw_path).path
    for prefix in (f"/v2/proxy/{APP_ID}", f"/{APP_ID}"):
        if path == prefix:
            return "/"
        if path.startswith(prefix + "/"):
            return path[len(prefix):]
    return path


class Handler(BaseHTTPRequestHandler):
    server_version = "NASHealthCheck"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def log_message(self, *_args):  # never log paths or form data
        pass

    def _send(self, body: str, status: int = 200,
              content_type: str = "text/html; charset=utf-8") -> None:
        payload = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        # No CORS headers: the frontend is served same-origin through
        # the platform proxy, so cross-origin access is never granted.
        self.send_header("Connection", "close")
        self.close_connection = True
        self.end_headers()
        self.wfile.write(payload)

    def _authorized(self) -> bool:
        if validate_platform_auth(self.headers):
            return True
        self._send(json.dumps({"error": "unauthorized"}), status=401,
                   content_type="application/json; charset=utf-8")
        return False

    def do_OPTIONS(self) -> None:
        self._send("", status=204)

    def do_GET(self) -> None:
        path = normalize_path(self.path)
        if path in ("/healthz", "/health"):
            self._send("ok", content_type="text/plain; charset=utf-8")
            return
        if path == "/privacy":
            self._send(PRIVACY_POLICY_HTML)
            return
        if not self._authorized():
            return
        if path == "/report":
            report = data_dir() / "last-report.html"
            if report.exists():
                self._send(report.read_text(encoding="utf-8"))
            else:
                self._send(json.dumps({"error": "no report yet"}), status=404,
                           content_type="application/json; charset=utf-8")
        else:
            self._send(json.dumps({"error": "not found"}), status=404,
                       content_type="application/json; charset=utf-8")

    def do_POST(self) -> None:
        path = normalize_path(self.path)
        if path == "/clear-data":
            if not self._authorized():
                return
            removed = clear_app_data()
            self._send(json.dumps({"ok": True, "removed": removed}),
                       content_type="application/json; charset=utf-8")
            return
        if path != "/scan":
            self._send(json.dumps({"error": "not found"}), status=404,
                       content_type="application/json; charset=utf-8")
            return
        if not self._authorized():
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._send(json.dumps({"error": "invalid request"}), status=400,
                       content_type="application/json; charset=utf-8")
            return
        if length <= 0 or length > 65536:
            self._send(json.dumps({"error": "invalid request"}), status=400,
                       content_type="application/json; charset=utf-8")
            return
        raw = self.rfile.read(length).decode("utf-8", "replace")
        if "application/json" in self.headers.get("Content-Type", ""):
            try:
                payload = json.loads(raw)
            except ValueError:
                payload = {}
            roots = str(payload.get("roots", ""))
            privacy = bool(payload.get("privacy", True))
        else:
            form = parse_qs(raw)
            roots = form.get("roots", [""])[0]
            privacy = "privacy" in form
        try:
            report = run_scan(roots, privacy=privacy)
        except (ValueError, RuntimeError) as exc:
            self._send(json.dumps({"error": html.escape(str(exc))},
                                  ensure_ascii=False), status=400,
                       content_type="application/json; charset=utf-8")
            return
        self._send(report)


class _UnixHTTPServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    allow_reuse_address = True


def serve_socket(socket_path: str) -> None:
    path = Path(socket_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()  # clean stale socket before startup (guide 8.7.1)
    server = _UnixHTTPServer(socket_path, Handler)
    os.chmod(socket_path, 0o660)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        if path.exists():
            path.unlink()


def main() -> int:
    # Unix socket only; no TCP listener exists in this codebase.
    serve_socket(os.environ.get("NASHEALTHCHECK_SOCKET", DEFAULT_SOCKET))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
