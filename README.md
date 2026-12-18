# 存储与备份健康体检 / Storage & Backup Health Check

发布者：HomeNAS Tools · 适用于 TerraMaster TOS 7（x86_64 / aarch64）

手动点击开始后，只读扫描你在 TOS 中授权的共享文件夹，生成一份本地健康报告，帮你
看清三件事：**空间被什么占满了、哪些重复文件可以回收、备份还
新鲜吗**。应用不会删除、移动或修改任何文件，也不会把任何信息
发到网络上。

![首页](docs/screenshots/01-home.png)
![隐私模式报告](docs/screenshots/02-privacy-report.png)

## 功能

- 空间占用与目录排行、大文件与旧文件清单
- 跨目录重复文件可回收清单：大小分组 + 抽样哈希 + 完整哈希三级
  确认，硬链接不算可回收副本
- 备份新鲜度提醒，以及备份容量/文件数骤降提醒
- 隐私模式（默认开启）：报告隐藏文件名、目录名与备份标签，
  只保留聚合统计，可安全分享求助
- 纯本地运行：无遥测、无出站网络请求、无第三方依赖

## 权限声明

| 权限 | 用途 | 说明 |
|---|---|---|
| 共享文件夹只读 | 扫描空间、重复文件与备份状态 | 必须由你在 TOS 共享设置中主动授权；只读，不写不删 |
| 专用非 root 用户 `nashealthcheck` | 运行应用 | 安装时由应用创建（UID≥1000、无登录 shell），最小权限；卸载 purge 时删除 |
| TOS 平台代理（Unix socket） | Web 界面 | 在 TOS 桌面内嵌打开，复用 TOS 登录鉴权；不监听任何 TCP 端口 |
| Shared Folder: 用户授权的共享文件夹（read-only） | 扫描空间、重复文件与备份状态 | 安装时加入 allusers 组，由你在 TOS 共享设置中逐个授权只读 |
| 应用数据目录 | 保存报告与备份聚合状态 | 目录 0750，报告/状态文件 0600 |
| 出站网络 | — | 不申请、不使用 |

## 隐私政策 / Privacy Policy

**公开地址：https://github.com/hzy-32-CAE/nashealthcheck/blob/main/docs/PRIVACY.md**

扫描、哈希与报告生成全部在本机完成，不收集、不上传任何个人数据，
无遥测、无出站请求、不与第三方共享。状态文件只保存备份标签、
文件数、总容量和检查时间，不保存绝对路径、文件名、文件内容或
哈希；哈希仅在内存中用于重复分组。本地数据保留到你在应用内点击
「清除本应用数据」或卸载应用为止（卸载自动清理全部应用数据与配置）；
访问/更正/删除渠道与安全措施详见 [docs/PRIVACY.md](docs/PRIVACY.md)，
应用内也可打开隐私政策页面。

## 安装

在 TerraMaster TOS 应用中心搜索「存储与备份健康体检」安装即可。
安装后在 TOS 共享设置中为本应用授权需要体检的共享文件夹（只读），
再打开应用开始体检。手动安装包与 SHA256 校验文件见本仓库 Releases。

从源码运行（开发/测试）：

```bash
PYTHONPATH=src python3 -m healthcheck /path/to/share --privacy
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

## 仓库目录

- `src/healthcheck/`：后端源码（纯 Python 标准库，只读扫描与报告）
- `packaging/deb/`：TOS 7 Deb 单包打包（config.ini 由 build_deb.py 生成、
  init.d systemd 服务、生命周期脚本、webui 前端）
- `tests/`：自动化测试（合成数据）
- `docs/`：隐私政策、原创说明、打包说明与截图
- 安装包（双架构 .deb + .sha256）只发布在本仓库 Releases，不放仓库根目录

## 售后与反馈

请通过本仓库的 **Issues** 反馈问题或建议。提交时请只提供应用版本、
TOS 版本和聚合信息，**不要贴真实路径、文件名或完整报告**；
需要附报告时请先开启隐私模式。

## 许可证

本项目采用 Apache License 2.0，见仓库根目录 `LICENSE`。

Copyright 2026 HomeNAS Tools
