# 打包说明

本应用以 TerraMaster TOS 7 Deb 单包模式发布，x86_64 与 aarch64 分别构建、
分别提交。纯 Python 标准库实现，两架构共用同一份代码，仅包内
`platform`/`Architecture` 字段不同。

## 包结构

- `DEBIAN/`：control 与生命周期脚本（preinst/postinst/prerm/postrm）。
  脚本不联网、不手动创建用户；卸载保留用户报告，purge 只清理应用自有
  data/logs/config 目录、解压出的 Web 静态文件与应用 socket。
- `usr/local/nashealthcheck/`：`config.ini`（JSON）、26 语言
  `nashealthcheck.lang`、SVG 图标、源码、`webui.bz2` 静态前端与
  `init.d/` 下的 systemd 单元。
- 专用非 root 用户 `nashealthcheck` 由 TOS 平台按 config.ini 创建；
  systemd 单元启用 ProtectSystem=strict、NoNewPrivileges、资源限额
  与出站网络封锁（PrivateNetwork + IPAddressDeny + 仅 AF_UNIX）。

## 本地构建

```bash
python3 packaging/deb/build_deb.py
```

产物为 `dist/nashealthcheck_<platform>.deb` 及对应 `.sha256`。
正式发布时安装包只放在仓库 Releases 中，并附 SHA256 校验文件。

## 权限模型

- 共享文件夹：只读，且必须由用户在 TOS 共享设置中主动授权。
- 应用数据目录 0750，报告与状态文件 0600。
- 无出站网络请求；Web 界面按官方 WebUI Internal Open 模式内嵌
  TOS 桌面（iframe），后端只监听 Unix socket
  `/var/api/nashealthcheck.sock`，经平台代理复用 TOS 登录并校验
  Cookie + X-Csrf-Token 双头，不监听任何 TCP 端口。
