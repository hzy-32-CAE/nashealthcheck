from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .report import render_html, render_markdown
from .scanner import BackupTarget, ScanConfig, scan_paths


def _write_private(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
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


def _parse_backup(value: str) -> BackupTarget:
    # Format: label=/path or label=/path@48 (max age hours).
    if "=" not in value:
        raise argparse.ArgumentTypeError("备份格式应为 名称=/路径 或 名称=/路径@48")
    label, raw_path = value.split("=", 1)
    max_age = 48.0
    if "@" in raw_path:
        possible_path, possible_age = raw_path.rsplit("@", 1)
        try:
            max_age = float(possible_age)
            raw_path = possible_path
        except ValueError:
            pass
    if not label.strip() or not raw_path.strip():
        raise argparse.ArgumentTypeError("备份名称和路径不能为空")
    return BackupTarget(label=label.strip(), path=Path(raw_path).expanduser(), max_age_hours=max_age)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="本地只读存储与备份健康体检")
    parser.add_argument("roots", nargs="+", help="要扫描的目录；工具不会修改其中任何文件")
    parser.add_argument("--backup", action="append", type=_parse_backup, default=[], help="备份目录，格式 名称=/路径@48")
    parser.add_argument("--output", default="health-report.md", help="报告输出路径")
    parser.add_argument("--format", choices=["md", "html"], default="md")
    parser.add_argument("--privacy", action="store_true", help="隐藏文件名、目录名和备份标签")
    parser.add_argument("--large-mb", type=float, default=1024.0, help="大文件阈值 MB")
    parser.add_argument("--old-days", type=int, default=365, help="旧文件年龄阈值天")
    parser.add_argument("--top", type=int, default=20, help="每类最多显示条数")
    parser.add_argument("--no-verify-duplicates", action="store_true", help="只用抽样哈希确认重复文件")
    parser.add_argument("--state-in", help="上次备份状态 JSON，用于容量骤降检测")
    parser.add_argument("--state-out", help="保存本次备份聚合状态 JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    previous_state = None
    if args.state_in:
        previous_state = json.loads(Path(args.state_in).read_text(encoding="utf-8"))

    config = ScanConfig(
        large_file_bytes=int(args.large_mb * 1024 * 1024),
        old_file_days=args.old_days,
        top_n=max(1, args.top),
        verify_duplicates=not args.no_verify_duplicates,
    )
    result = scan_paths(args.roots, backups=args.backup, config=config, previous_state=previous_state)
    report = render_html(result, privacy=args.privacy) if args.format == "html" else render_markdown(result, privacy=args.privacy)
    _write_private(Path(args.output), report)
    if args.state_out:
        _write_private(Path(args.state_out), json.dumps(result.state, ensure_ascii=False, indent=2) + "\n")

    # Console output intentionally contains aggregates only, never paths.
    print(f"扫描完成：{result.total_files} 个文件，报告已生成。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
