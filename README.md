# CampusNet 校园网助手

CampusNet 是基于 Python 3 和 PyQt5 的校园网网页认证及自动重连桌面应用，适用于采用兼容 ePortal 认证流程的网络。支持 Windows 与 Ubuntu / Debian 两个平台。

当前源码版本：**V0.4.3**。

## 功能

- 定时检测互联网连通性，每轮检测结束等待 10 秒，连续 3 轮失败后尝试恢复认证。
- 支持 HTTP 302 重定向以及 HTTP 200 响应中的静态 JavaScript 认证跳转，动态获取认证参数。
- 有线及 Wi-Fi 校园网的网页认证重连、手动检测、认证设置、状态及日志显示。
- 后台监控及登录后自启；托盘可单独关闭界面或完全退出后台。
- Windows 由系统管理物理联网；Ubuntu 可选用 NetworkManager 恢复指定校园网连接。

## 项目结构

```text
CampusNet/
├── README.md                # 项目总说明
├── .gitignore               # 两个平台的隐私文件、缓存及构建产物忽略规则
├── .gitattributes           # 文本换行和二进制文件规则
├── ubuntu/
│   ├── README.md            # 安装、打包、测试及服务说明
│   ├── build.sh             # DEB 打包脚本
│   ├── DEBIAN/              # 软件包元数据
│   └── usr/                 # Python 源码、测试、图标及 systemd 用户服务
└── windows/
    ├── README.md            # Windows 使用与构建说明
    ├── build.bat            # EXE 打包脚本
    ├── requirements.txt     # Python 依赖
    ├── assets/              # 应用图标
    └── *.py                 # 源码与测试
```

## Ubuntu / Debian

详细文档：[Ubuntu 版 README](ubuntu/README.md)。

在 Ubuntu 终端运行：

```bash
sudo apt update
sudo apt install python3 python3-pyqt5 network-manager systemd dpkg-dev
cd ubuntu
bash build.sh
sudo apt install ./campusnet-desktop_0.4.3_all.deb
systemctl --user daemon-reload
campusnet-desktop
```

在 `ubuntu/usr/lib/campusnet` 目录运行 `python3 -m unittest -v` 进行离线测试。

## Windows

详细文档：[Windows 版 README](windows/README.md)。

1. 在 Windows 10 / 11（64 位）上安装 Python 3.12 x64，包含 Python Launcher（py）。
2. 打开 `windows` 文件夹，双击 `build.bat`。
3. 构建成功后，在 `windows/dist/CampusNet.exe` 找到可执行程序。

也可以在 Windows 命令提示符中运行：

```bat
cd windows
build.bat
```

打包脚本会自行建立虚拟环境、安装依赖、执行测试并生成 EXE。Windows 原生环境的 DPAPI、注册表、托盘和联网功能仍需在实际 Windows 电脑验证。

## 配置与隐私

- 源码不包含实际学号、原始密码、加密密码、浏览器 Cookie、会话令牌、实际认证动态参数或个人配置。
- 默认认证服务器为 `10.23.2.4`，默认运营商为“宜宾移动”。这两项是兼容现有校园网的环境默认值，不是个人账号凭据，但可能间接透露网络环境。不同校网需要按实际情况调整，且不保证兼容。
- 首次启动后，请在认证设置中输入自己的账号及有效的加密 password 字段（并非原始密码）；不要把凭据写进源码。
- Ubuntu 的个人配置位于 `~/.config/campusnet/config.json`；Windows 位于 `%LOCALAPPDATA%\CampusNet\config.json`，其中凭据由当前用户 DPAPI 保护。
- 不要提交配置、日志、聊天截图、浏览器抓包文件、缓存、构建产物或真实测试凭据。忽略规则不能保护已经被 Git 跟踪的文件，提交前还需要人工检查。
- 当前认证接口使用 HTTP，无法通过 HTTPS 验证服务器身份，请仅在可信校园网中使用。

## 发布到 GitHub

解压后，以 CampusNet 文件夹作为仓库根目录，将其中的 README、隐藏配置文件及两个平台文件夹一起提交。

本地已有 Git、且已在 GitHub 创建空仓库时，可在 CampusNet 目录中运行：

```bash
git init
git add .
git status
git diff --cached --stat
git commit -m "Initial commit: CampusNet v0.4.3"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/CampusNet.git
git push -u origin main
```

务必将 YOUR_USERNAME 替换为自己的 GitHub 用户名。首次提交前请检查暂存区内容，确认没有个人资料或凭据。

## 许可

本仓库暂未指定开源许可证，由项目所有者决定后再添加 LICENSE 文件。公开源码不代表自动授予他人使用、修改或再分发的许可。
