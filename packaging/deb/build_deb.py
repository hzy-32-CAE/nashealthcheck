#!/usr/bin/env python3
"""Build single-package TOS Deb builds for x86_64 and aarch64.

Calibrated against the official template
(terramaster-tos/tos-app-pkg-tools, TOS 7-template-deb-single) and
the TOS 7 Application Development Guide ch. 8/10/20 on 2026-12-12:
WebUI Internal Open (iframe) subtype — config.ini uses
type="iframe" + path="/nashealthcheck/", exec=true, category from
Appendix A, relation (depend is Docker-only), webui.bz2 frontend
archive, init.d/<system_id>.service, <appid>.env, backend on the
Unix socket /var/api/nashealthcheck.sock.

Pure Python payload: identical code in both packages; only
config.ini platform and DEBIAN/control Architecture differ.
No network access. Output: dist/nashealthcheck_<platform>.deb + .sha256
"""
from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

APP_ID = "nashealthcheck"
VERSION = "1.0.2"
ROOT = Path(__file__).resolve().parents[2]
ASSETS = Path(__file__).resolve().parent / "assets"
SCRIPTS = Path(__file__).resolve().parent / "scripts"
WEBUI = Path(__file__).resolve().parent / "webui"
DIST = ROOT / "dist"
BUILD = ROOT / "build" / "deb"
PLATFORMS = {"x86_64": "amd64", "aarch64": "arm64"}


def config_ini(platform: str) -> str:
    # Field set/order follow the official iframe template (guide
    # 8.4.1 Template 1). "help" is required non-empty by the
    # platform and points to the public repository (also the
    # support channel via Issues). low_version uses the plain
    # numeric form required
    # by the field reference (guide 8.4.2/8.4.3 rule 6).
    config = {
        "id": APP_ID,
        "icon": f"/images/icons/{APP_ID}.svg",
        "publisher": "HomeNAS Tools",
        "exec": True,
        "type": "iframe",
        "path": f"/{APP_ID}/",
        "resize": True,
        "maxmin": True,
        "width": 1180,
        "height": 680,
        "help": "https://github.com/hzy-32-CAE/nashealthcheck/blob/main/docs/PRIVACY.md",
        "version": VERSION,
        "beta": False,
        "low_version": "TOS7.0",
        "category": ["Utilities", "Backup_Sync"],
        "relation": [],
        "platform": platform,
        "official": "https://github.com/hzy-32-CAE/nashealthcheck",
        "application_type": "deb",
        "system_id": APP_ID,
        "package": APP_ID,
        "user": APP_ID,
        "allow_open_in_mobile": False,
    }
    return json.dumps(config, ensure_ascii=False, indent=2) + "\n"


def control(arch: str, installed_kb: int) -> str:
    return f"""Package: {APP_ID}
Version: {VERSION}
Architecture: {arch}
Section: utils
Priority: optional
Maintainer: HomeNAS Tools
Depends: libc6 (>= 2.35), python3 (>= 3.10), systemd
Installed-Size: {installed_kb}
Description: Storage and backup health check for TOS (read-only, local)
 Read-only scan of user-authorized shared folders: space usage ranking,
 large and old files, cross-folder duplicate reclaim list, backup
 freshness and capacity anomaly alerts. Fully local, no telemetry,
 never deletes or moves user files.
"""


LAUNCHER = """#!/bin/sh
# Backend entry point: HTTP over the platform Unix socket
# /var/api/nashealthcheck.sock (see nashealthcheck.env).
APP_ROOT="${NASHEALTHCHECK_ROOT:-/usr/local/nashealthcheck}"
PYTHONPATH="$APP_ROOT" PYTHONDONTWRITEBYTECODE=1 exec /usr/bin/python3 -m healthcheck.webui
"""


def webui_archive() -> bytes:
    """Deterministic webui.bz2 from packaging/deb/webui/ sources."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:bz2") as tar:
        for name in ("index.html", "app.js", "styles.css"):
            data = (WEBUI / name).read_bytes()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mtime = 0
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def build(platform: str, arch: str) -> Path:
    stage = BUILD / platform
    if stage.exists():
        shutil.rmtree(stage)
    app = stage / "usr" / "local" / APP_ID
    (app / "bin").mkdir(parents=True)
    (app / "config").mkdir()
    (app / "data").mkdir()
    (app / "logs").mkdir()
    (app / "init.d").mkdir()
    (app / "images" / "icons").mkdir(parents=True)
    (stage / "DEBIAN").mkdir(parents=True)

    shutil.copytree(ROOT / "src" / "healthcheck", app / "healthcheck",
                    ignore=shutil.ignore_patterns("__pycache__"))
    (app / "config.ini").write_text(config_ini(platform), encoding="utf-8", newline="\n")
    shutil.copy2(ASSETS / f"{APP_ID}.lang", app / f"{APP_ID}.lang")
    shutil.copy2(ASSETS / f"{APP_ID}.env", app / f"{APP_ID}.env")
    shutil.copy2(ASSETS / "images" / "icons" / f"{APP_ID}.svg",
                 app / "images" / "icons" / f"{APP_ID}.svg")
    shutil.copy2(ASSETS / f"{APP_ID}.service", app / "init.d" / f"{APP_ID}.service")
    (app / "webui.bz2").write_bytes(webui_archive())
    launcher = app / "bin" / APP_ID
    launcher.write_text(LAUNCHER, encoding="utf-8", newline="\n")
    launcher.chmod(0o750)

    for name in ("preinst", "postinst", "prerm", "postrm"):
        target = stage / "DEBIAN" / name
        shutil.copy2(SCRIPTS / name, target)
        target.chmod(0o755)

    stage.chmod(0o755)
    for path in stage.rglob("*"):
        if path.is_dir():
            path.chmod(0o750 if path.name in {"data", "logs", "config"} else 0o755)
        elif path.suffix in {".env", ".py", ".ini", ".lang", ".service"}:
            # Key files minimised (S11): readable only by owner/group;
            # postinst chowns the tree to the dedicated app user.
            path.chmod(0o640)
        elif path.suffix in {".svg", ".bz2"}:
            path.chmod(0o644)

    installed_kb = max(1, sum(p.stat().st_size for p in stage.rglob("*") if p.is_file()) // 1024)
    (stage / "DEBIAN" / "control").write_text(control(arch, installed_kb),
                                              encoding="utf-8", newline="\n")
    DIST.mkdir(exist_ok=True)
    out = DIST / f"{APP_ID}_{platform}.deb"
    subprocess.run(["dpkg-deb", "--root-owner-group", "--build", str(stage), str(out)],
                   check=True, capture_output=True, text=True)
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    (DIST / f"{out.name}.sha256").write_text(f"{digest}  {out.name}\n", encoding="utf-8")
    return out


def main() -> int:
    for platform, arch in PLATFORMS.items():
        out = build(platform, arch)
        print(f"built {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
