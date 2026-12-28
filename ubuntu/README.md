# CampusNet 校园网助手 — Ubuntu / Debian V0.4.3

基于 Python 3 与 PyQt5 的校园网网页认证及自动重连桌面程序。
通过独立的 systemd 用户服务在后台监控互联网连接；无需保持桌面窗口打开。
本源码保留 V0.4.3 已有业务逻辑，仅补充项目根目录 README、打包脚本与 Git 忽略规则。

## 功能

- 有线、无线校园网的互联网探测及 ePortal 网页认证。
- 每轮探测结束等待 10 秒，连续 3 轮失败后尝试认证；失败有限次退避。
- 动态提取 HTTP 302 或 HTTP 200 JavaScript 跳转中的认证参数，不执行网页脚本。
- 认证配置、连接状态、运行日志、手动检测与重连、登录后自启。
- 托盘菜单包含：打开校园网助手、认证设置、退出界面（后台不停止）、退出（退出后台）。
- NetworkManager 仅在必要时尝试恢复用户明确选择的校园网连接，不强制重启活动连接。

## 环境

Ubuntu / Debian 桌面系统，Python 3.8 或更新版本，PyQt5、NetworkManager 和 systemd。
启动、托盘和自启效果依赖具体桌面环境和当前用户会话。GNOME 托盘菜单的图标位置可能由 AppIndicator 扩展控制。

```bash
sudo apt update
sudo apt install python3 python3-pyqt5 network-manager systemd dpkg-dev
```

## 从源码运行

在源码目录下运行（图形界面测试）：

```bash
python3 usr/lib/campusnet/desktop.py
```

注意：后台服务功能需要将软件安装到正确系统路径后测试，直接从源码打开窗口不会自动安装服务。
仅运行离线自动化测试：

```bash
cd usr/lib/campusnet
python3 -m unittest -v
cd ../../..
```

V0.4.3 原版本通过 34 项离线测试。真实校园网 V0.3 的核心认证流程曾由使用者现场验证成功；V0.4.3 的实际安装和托盘表现仍应在目标主机上确认。

## 编译 / 打包为 DEB

在解压后的项目根目录运行：

```bash
bash build.sh
```

脚本会创建临时打包目录，仅将 DEBIAN 和 usr 拷贝到其中，移除测试文件和 Python 缓存，并生成 `campusnet-desktop_0.4.3_all.deb`。
无需 sudo 执行打包。请勿直接对带 README.md 的整个项目根目录执行 dpkg-deb --build，否则开发文档可能被错误安装到系统根目录。

手动打包（如需自行控制过程）：

```bash
stage=$(mktemp -d)
cp -a DEBIAN usr "$stage/"
chmod 755 "$stage/DEBIAN" "$stage/usr/bin/campusnet-desktop"
chmod 644 "$stage/DEBIAN/control"
find "$stage/usr/lib/campusnet" -type f -name 'test_*.py' -delete
find "$stage" -type d -name '__pycache__' -prune -exec rm -rf {} +
dpkg-deb --root-owner-group --build "$stage" campusnet-desktop_0.4.3_all.deb
rm -rf "$stage"
```

## 安装和启动

已有旧版时先从托盘退出界面，并停止旧服务：

```bash
systemctl --user stop campusnet-desktop.service
```

然后安装：

```bash
sudo apt install ./campusnet-desktop_0.4.3_all.deb
systemctl --user daemon-reload
campusnet-desktop
```

也可通过应用菜单搜索“校园网助手”。已有个人配置不会被覆盖。

## 使用方式

1. 打开认证设置，填写自己的校园网账号与有效的 256 位十六进制加密 password 字段（不是原始密码）。
2. 默认运营商为“宜宾移动”，可修改为实际运营商。
3. 网络连接设置仅勾选要管理的校园网 Wi-Fi / 有线配置；留空则由 NetworkManager 管理物理连接。
4. 保存配置，点击检测网络；该操作不会提交凭据。
5. 退出网页认证，保持校园网物理连接，点击“立即重连”并查看结果。
6. 测试成功后启动监控；按需开启登录后自启。

托盘的“退出界面（后台不停止）”只结束图形界面；“退出（退出后台）”会确认并停止后台服务后完全退出，两者均不会注销校园网。

```bash
systemctl --user status campusnet-desktop.service
journalctl --user -u campusnet-desktop.service -f
systemctl --user stop campusnet-desktop.service
```

## 目录结构

```text
README.md
build.sh
.gitignore
DEBIAN/control
usr/bin/campusnet-desktop
usr/lib/campusnet/
    campusnet.py       # 探测、认证与监控核心
    desktop.py         # Qt 桌面界面及用户服务控制
    visuals.py         # 界面图标
    test_*.py          # 离线测试
usr/lib/systemd/user/campusnet-desktop.service
usr/share/applications/campusnet-desktop.desktop
usr/share/icons/hicolor/
usr/share/doc/campusnet-desktop/README.zh-CN.md
```

## 隐私与安全

- 此源码包不包含真实学号、实际密码、加密凭据、浏览器 Cookie、会话令牌或抓包文件。测试用账号和密码均为合成示例。
- 安装后用户自行填写的账号、运营商和加密 password 保存在 `~/.config/campusnet/config.json`（文件权限 0600）。该文件不在源码压缩包中；权限限制不等同于磁盘加密。
- 认证动态参数仅在运行时提取，正常日志不主动打印账号、密码和动态地址。
- 此版本保留校园网环境的默认认证地址 `10.23.2.4` 和默认运营商“宜宾移动”；它们并非个人账号凭据，但可能间接反映网络环境。公开源码前可考虑改为可配置值。
- 不要将个人 config.json、浏览器抓包文件（HAR）、环境文件、Cookie、历史日志或个人截图上传到公开仓库。测试数据不能使用真实凭据。
- 校园网认证接口使用 HTTP，不具备 HTTPS 服务器身份验证。仅在可信校园网中使用，不要信任陌生网络提供的跳转。
- 加密 password 是否能跨会话使用取决于校网认证机制。本版不处理验证码或自动从原始密码计算加密字段。

## 卸载

先取消自启并停止监控：

```bash
systemctl --user disable --now campusnet-desktop.service
sudo apt remove campusnet-desktop
```

软件卸载不会删除个人配置。如需要清除本机凭据，确认监控已停止后手动删除 `~/.config/campusnet/config.json`。
