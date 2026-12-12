from __future__ import annotations

import hashlib
import html
from datetime import datetime, timezone

from .scanner import ScanResult


def format_bytes(value: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB", "PB"]
    amount = float(value)
    for unit in units:
        if amount < 1024 or unit == units[-1]:
            return f"{amount:.1f} {unit}" if unit != "B" else f"{int(amount)} B"
        amount /= 1024
    return f"{value} B"


def _masked_path(path: str) -> str:
    # A short local fingerprint lets the owner correlate entries within one
    # report without printing names. It is not uploaded anywhere.
    digest = hashlib.sha256(path.encode("utf-8", "surrogatepass")).hexdigest()[:10]
    suffix = ""
    if "." in path.rsplit("/", 1)[-1]:
        suffix = "." + path.rsplit(".", 1)[-1][:12]
    return f"已隐藏-{digest}{suffix}"


def _display_path(path: str, privacy: bool) -> str:
    return _masked_path(path) if privacy else path


def render_markdown(result: ScanResult, privacy: bool = False) -> str:
    generated = datetime.fromtimestamp(result.generated_at, timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S %z")
    lines = [
        "# 存储与备份健康体检报告",
        "",
        f"- 生成时间：{generated}",
        f"- 隐私模式：{'开启（隐藏文件名和目录名）' if privacy else '关闭（仅显示相对路径）'}",
        "- 安全说明：本地只读扫描；未删除、移动或修改任何文件；无网络请求、无遥测。",
        f"- 扫描文件：{result.total_files} 个",
        f"- 扫描容量：{format_bytes(result.total_bytes)}",
        f"- 重复文件理论可回收：{format_bytes(result.reclaimable_bytes)}（仅计划，不自动删除）",
        f"- 跳过符号链接：{result.skipped_symlinks} 个",
        f"- 扫描耗时：{result.elapsed_seconds:.3f} 秒",
        "",
        "## 目录排行",
        "",
    ]
    if result.directory_ranking:
        lines += ["| 根目录 | 目录 | 文件数 | 容量 |", "|---:|---|---:|---:|"]
        for item in result.directory_ranking:
            lines.append(
                f"| {item['root']} | {_display_path(item['directory'], privacy)} | {item['files']} | {format_bytes(item['bytes'])} |"
            )
    else:
        lines.append("暂无目录数据。")

    lines += ["", "## 大文件", ""]
    if result.large_files:
        lines += ["| 根目录 | 文件 | 容量 |", "|---:|---|---:|"]
        for item in result.large_files:
            lines.append(f"| {item['root']} | {_display_path(item['path'], privacy)} | {format_bytes(item['bytes'])} |")
    else:
        lines.append("未发现达到阈值的大文件。")

    lines += ["", "## 旧文件", ""]
    if result.old_files:
        lines += ["| 根目录 | 文件 | 容量 | 年龄（天） |", "|---:|---|---:|---:|"]
        for item in result.old_files:
            lines.append(
                f"| {item['root']} | {_display_path(item['path'], privacy)} | {format_bytes(item['bytes'])} | {item['age_days']} |"
            )
    else:
        lines.append("未发现达到年龄阈值的旧文件。")

    lines += ["", "## 重复文件组", ""]
    if result.duplicate_groups:
        for index, group in enumerate(result.duplicate_groups, 1):
            lines.append(
                f"{index}. 每份 {format_bytes(group['size_each'])}，共 {group['copies']} 份，"
                f"理论可回收 {format_bytes(group['reclaimable_bytes'])}，验证方式：{group['confidence']}"
            )
            for item in group["files"]:
                lines.append(f"   - 根目录 {item['root']}：{_display_path(item['path'], privacy)}")
    else:
        lines.append("未发现重复文件组。")

    lines += ["", "## 备份健康", ""]
    if result.backups:
        lines += ["| 备份 | 文件数 | 容量 | 最新文件年龄 | 状态 |", "|---|---:|---:|---:|---|"]
        for item in result.backups:
            age = "未知" if item["newest_age_hours"] is None else f"{item['newest_age_hours']} 小时"
            status = "正常" if item["healthy"] else "异常：" + "、".join(item["alerts"])
            label = _masked_path(item["label"]) if privacy else item["label"]
            lines.append(
                f"| {label} | {item['total_files']} | {format_bytes(item['total_bytes'])} | {age} | {status} |"
            )
    else:
        lines.append("未配置备份目录。")

    lines += ["", "## 扫描异常", ""]
    if result.errors:
        for item in result.errors:
            lines.append(f"- 根目录 {item['root']}：{item['code']}（{_display_path(item['path'], privacy)}）")
    else:
        lines.append("无。")

    lines += [
        "",
        "## 建议",
        "",
        "1. 先人工确认重复文件组，再决定是否清理；本工具不会自动删除。",
        "2. 备份异常时先检查备份任务和目标目录，不要直接覆盖旧备份。",
        "3. 分享报告前建议开启隐私模式。",
        "",
    ]
    return "\n".join(lines)


def render_html(result: ScanResult, privacy: bool = False) -> str:
    markdown = render_markdown(result, privacy=privacy)
    # Deliberately tiny, dependency-free HTML. All report text is escaped.
    body = html.escape(markdown)
    return f"""<!doctype html>
<html lang=\"zh-CN\">
<head>
<meta charset=\"utf-8\">
<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">
<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">
<title>存储与备份健康体检报告</title>
<style>
body{{font-family:system-ui,-apple-system,'Segoe UI',sans-serif;margin:2rem auto;max-width:960px;padding:0 1rem;line-height:1.6;color:#17202a;background:#fff}}
pre{{white-space:pre-wrap;word-break:break-word;background:#f6f8fa;border:1px solid #d8dee4;border-radius:12px;padding:1.25rem}}
</style>
</head>
<body><pre>{body}</pre></body>
</html>
"""
