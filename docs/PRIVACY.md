# 隐私政策 / Privacy Policy

**应用**：存储与备份健康体检（Storage & Backup Health Check，appid `nashealthcheck`）
**发布者**：HomeNAS Tools
**生效版本**：1.0.2 起
**公开地址**：https://github.com/hzy-32-CAE/nashealthcheck/blob/main/docs/PRIVACY.md

## 1. 我们收集什么

**不收集任何个人数据。** 本应用在你手动点击「开始只读体检」后，
只读扫描你在 TOS 中主动授权的共享文件夹：读取文件元数据（名称、大小、
修改时间）并在本机内存中计算哈希用于重复分组，生成空间占用、重复文件
与备份新鲜度报告。扫描、哈希与报告生成全部在本机完成；无遥测、无出站
网络请求、无第三方 SDK、无云端服务，任何信息都不会离开你的 NAS。
应用不会定时或后台自动扫描，也不会读取 SMART、RAID 或快照信息。

## 2. 本地保存什么、保留多久（保留期）

仅在应用数据目录（`/usr/local/nashealthcheck/data`，权限 0750）保存：

- 最近一份健康报告（`last-report.html`，权限 0600）；
- 备份聚合状态（`state.json`，权限 0600）：备份标签、文件数、
  总容量、检查时间。**不保存**绝对路径、文件名、文件内容或文件哈希；
  哈希仅在内存中用于重复分组，进程退出即消失。

保留期：上述数据保留到你主动清除或卸载应用为止，不设云端副本，
也没有自动上传或同步。

## 3. 你的权利（访问 / 更正 / 删除）与删除渠道

- **访问**：在应用内点击「查看上次报告」即可查看全部本地保存内容。
- **更正**：重新运行一次体检即以最新结果覆盖旧报告与状态。
- **删除**：在应用内点击「清除本应用数据」立即删除报告、状态、日志
  与配置；或直接卸载应用，卸载时自动清理全部应用数据、配置与日志，
  不留残留。共享文件夹中的你的文件在任何情况下都不会被删除或修改。
- **联系渠道**：通过本仓库 GitHub Issues 联系发布者
  （https://github.com/hzy-32-CAE/nashealthcheck/issues ）。
  反馈时请勿贴真实路径、文件名或完整报告，需要附报告请先开隐私模式。

## 4. 安全措施

- 专用非 root 用户 `nashealthcheck` 运行，最小权限；
- 报告/状态文件 0600、数据/日志/配置目录 0750；
- 界面内嵌 TOS 桌面（iframe），后端只监听 Unix socket 并经平台代理
  复用 TOS 登录，Cookie + X-Csrf-Token 双头校验；不监听 TCP 端口，
  不暴露局域网或公网；
- 只读扫描：永不删除、移动或覆盖用户文件，清理建议须人工确认；
- 隐私模式（默认开启）隐藏文件名、目录名与备份标签，只保留聚合统计。

## 5. 第三方共享

**不与任何第三方共享数据。** 无广告、无统计、无云端分析；
应用不发起任何出站网络连接。

## 6. 政策变更

政策变更会更新本页面并在新版本发布说明中注明；继续使用即视为知悉。

---

# Privacy Policy (English)

**App**: Storage & Backup Health Check (`nashealthcheck`) · **Publisher**: HomeNAS Tools
**Public URL**: https://github.com/hzy-32-CAE/nashealthcheck/blob/main/docs/PRIVACY.md

1. **Collection**: No personal data is collected. When you manually
   start a check, the app read-only scans shared folders you authorize
   in TOS, reading file metadata (name, size, modification time) and
   hashing file contents in local memory only to group duplicates.
   No telemetry, no outbound network requests, no third-party SDKs or
   cloud services; nothing leaves your NAS. There is no scheduled or
   background scanning and no SMART/RAID/snapshot access.
2. **Local storage & retention**: Only the latest report
   (`last-report.html`, 0600) and aggregate backup state (`state.json`,
   0600: label, file count, total size, check time) are kept in the app
   data directory (0750). Absolute paths, file names, file contents and
   hashes are never stored. Data is retained until you clear it in the
   app or uninstall; there is no cloud copy.
3. **Your rights & deletion channel**: Access via "View last report";
   correct by re-running a scan; delete via the in-app
   "Clear app data" button or by uninstalling (uninstall removes all app
   data, configuration and logs). Your shared-folder files are never
   deleted or modified. Contact: GitHub Issues on this repository.
4. **Security measures**: Dedicated non-root user, least privilege;
   0600 files / 0750 directories; iframe UI behind the TOS platform
   proxy with Cookie + X-Csrf-Token dual-header auth; no TCP listener.
5. **Third-party sharing**: None. No ads, analytics or cloud processing;
   the app makes no outbound connections.
6. **Changes**: Updates are published on this page and noted in release notes.
