# 原创应用说明 / Originality Statement

## 中文版

**应用名称**：存储与备份健康体检（Storage & Backup Health Check）
**发布者**：HomeNAS Tools
**平台**：TerraMaster TOS 7，Deb 单包，x86_64 / aarch64 双架构

### 功能
只读扫描用户在 TOS 中授权的共享文件夹，生成本地中文健康报告：
空间占用与目录排行、大文件与旧文件清单、跨目录重复文件的可回收
清单（大小分组 + 抽样哈希 + 完整哈希三级确认，硬链接排除）、
备份新鲜度与容量/文件数骤降提醒。应用只给清理建议，永不自动
删除、移动或修改任何文件。

### 目标用户
使用 TerraMaster NAS 管理家庭照片、视频与备份的普通用户：
空间不够时不知道被什么占满，备份停了很久也无人提醒，又不希望
把家庭文件信息上传到任何云端。

### 创新点
1. 把“空间体检 + 重复回收 + 备份健康”做成一次只读扫描的中文报告，
   而非又一个文件管理器或同步工具；
2. 隐私模式默认开启：报告可隐藏文件名、目录名与备份标签，只保留
   聚合统计，方便安全地向家人或售后求助时分享；
3. 备份健康用聚合状态（文件数、容量、检查时间）做跨次对比，
   不保存路径、文件名与哈希，最小留存；
4. 全程本地运行、无遥测、无出站请求，哈希仅在内存中分组使用。

### 与 TOS 官方 Deduplication Manager 的区别
我们注意到 TOS 应用中心已有官方 Deduplication Manager，它通过哈希
比对把重复文件实际合并为硬链接，属于会改动文件系统的清理工具。
本应用定位完全不同：只做只读体检与报告——列出空间占用、重复文件
可回收清单和备份健康状态，**绝不合并、删除、移动或以任何方式
改动用户文件**，是否清理、如何清理完全由用户自行决定。此外本应用
还覆盖空间排行、大文件/旧文件清单与备份新鲜度/骤降提醒，并提供
默认开启的隐私模式报告，这些都不在官方去重工具的范围内。两者是
互补关系，不是同类替代。

### 独立开发说明
本应用为独立原创开发，全部代码自行编写，仅使用 Python 标准库，
无第三方依赖、无付费 API，未复制或打包任何现有开源应用。
图标为原创 SVG。

### TOS 适配点
Deb 单包双架构分别提交；专用非 root 用户与最小权限 systemd 单元
（含出站网络封锁）；共享文件夹只读且须用户授权；26 语言 lang
文件（简中/繁中/英文为完整文案，其余暂填英文）；Web 界面按官方
WebUI Internal Open 模式内嵌于 TOS 桌面（iframe），前端经平台代理
访问后端 Unix socket，复用 TOS 登录并校验 Cookie + X-Csrf-Token
双头，不监听任何 TCP 端口；数据目录 0750、报告与状态 0600；
生命周期脚本不联网、不触碰用户共享文件。

---

## English Version

**App name**: Storage & Backup Health Check （存储与备份健康体检）
**Publisher**: HomeNAS Tools
**Platform**: TerraMaster TOS 7, single-package Deb, x86_64 / aarch64

### Features
Read-only scan of shared folders the user authorizes in TOS, producing
a local health report: space usage and folder ranking, large and old
file lists, a cross-folder duplicate reclaim list (size grouping +
sampled hash + full hash confirmation, hard links excluded), and
backup freshness plus capacity/file-count drop alerts. The app only
suggests cleanups; it never deletes, moves, or modifies any file.

### Target users
Home TerraMaster NAS users managing family photos, videos, and
backups who do not know what filled their storage, get no warning
when a backup silently stops, and do not want family file metadata
uploaded to any cloud service.

### Originality
1. Combines space checkup, duplicate reclaim, and backup health into
   one read-only report instead of another file manager or sync tool;
2. Privacy mode on by default: reports can hide file names, folder
   names, and backup labels, keeping only aggregates, so they can be
   shared safely when asking family or support for help;
3. Backup health compares aggregate state (file count, capacity,
   check time) across runs without storing paths, names, or hashes;
4. Fully local, no telemetry, no outbound requests; hashes are used
   in memory only for grouping.

### Difference from the official TOS Deduplication Manager
We are aware that the TOS App Center already offers the official
Deduplication Manager, which uses hash comparison to actually merge
duplicate files into hard links — a cleanup tool that modifies the
file system. This app is positioned completely differently: it only
performs a read-only checkup and report (space usage, duplicate
reclaim list, backup health) and **never merges, deletes, moves, or
otherwise modifies user files**; whether and how to clean up is
entirely the user's decision. It additionally covers space ranking,
large/old file lists, backup freshness and drop alerts, and a
privacy-mode report that is on by default — none of which are in
scope for the official deduplication tool. The two are complementary,
not substitutes.

### Independent development
Independently developed from scratch. All code is original, uses only
the Python standard library, has no third-party dependencies and no
paid APIs, and does not copy or repackage any existing open-source
application. The icon is original SVG artwork.

### TOS integration
Single-package Deb submitted per architecture; dedicated non-root
user with a least-privilege systemd unit (including outbound network
lockdown); read-only shared-folder access granted by the user;
26-language lang file (full Simplified Chinese, Traditional Chinese,
and English copy, English fallback elsewhere); Web UI embedded in
the TOS desktop per the official WebUI Internal Open mode (iframe),
with the frontend reaching the backend Unix socket through the
platform proxy, reusing TOS login and validating both the Cookie and
X-Csrf-Token headers, and listening on no TCP port at all; data
directory 0750, reports and state 0600; lifecycle scripts never
access the network or touch user files.
