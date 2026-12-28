# CampusNet Windows 版 V0.4.3（源码试用版）

此项目由已验证的 Linux V0.4.3 校园网助手移植，面向 Windows 10 / 11（64 位）。
无学校名称、真实账号、密码或 Cookie。认证服务器仍为 10.23.2.4，运营商默认宜宾移动。
Windows 原生启动、DPAPI、注册表、托盘和真实校园网未在开发端实际测试；请先本机测试再长期后台运行。

## 生成 EXE

1. 安装 Python 3.12 x64（需 Python Launcher `py`），确保能够联网安装依赖。
2. 解压源码到一个可写目录，双击 build.bat。脚本创建 .venv、安装依赖、运行 unittest 测试，最后 PyInstaller 打包。
3. 成功后，`dist\CampusNet.exe` 是 Windows 单文件 GUI 可执行程序（不需要安装 Python 来运行已经打包的 EXE）。
4. 程序应放在固定的目录后再启用自启。移动程序后重新勾选自启。

手动构建（cmd.exe）：
```bat
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m unittest -v
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name CampusNet --icon assets\CampusNet.ico --hidden-import winreg desktop.py
```

直接运行源码：
```bat
.venv\Scripts\python.exe desktop.py
```
打包可执行文件未签名；建议优先从自己审阅和构建的源码运行。

## 功能说明
- 连接概览、认证设置、日志、手动重连、网络检测。
- HTTPS 探测每轮结束等待 10 秒，连续 3 轮全部失败启动恢复。
- 识别 HTTP 302 和 HTTP 200 JavaScript 静态认证地址，动态提取认证参数。只向已配置的固定 ePortal 服务器提交凭据。
- Windows 负责已连接的有线/Wi-Fi；本程序不自动切换或重启 Wi-Fi/网卡，不修改网络系统配置，不需要管理员权限。
- 单独后台进程，用户主动启动后运行；操作系统文件锁防止同时出现两个监控进程。正常退出界面不会终止后台。
- 托盘菜单：打开校园网助手、认证设置、退出界面（后台不停止）、退出（退出后台）。
- 退出后台使用停止请求，等待后台确认退出；正在请求网络时可能需要等待网络超时，停止不能确认时保留界面提示，不强制杀进程。
- 自启为明确勾选后写入当前用户 Windows Run 注册表项；取消勾选删除此项。登录后静默启动后台（不自动打开界面）。Windows 启动应用设置、安全策略可能阻止自启。
- 凭据使用 Windows 当前用户 DPAPI 保护，保存于 %LOCALAPPDATA%\CampusNet\config.json。账号/运营商本身为普通配置文本。日志保存于同目录，自动轮转。仍需在本机输入当前有效的 256 位十六进制加密 password，而非原始密码。
- 该门户使用 HTTP，不提供 HTTPS 服务器验证；仅在可信校园网环境中运行。

## 现场验证
先保持网络连接，打开程序、在认证设置保存自己的账号和加密 password，点击“检测网络”。退出网页认证后点击“立即重连”验证本机。
确认成功后启动监控，模拟断网并观察日志。验证“退出界面”后后台是否还在运行，再从 EXE 重新打开，验证“退出（退出后台）”是否停止后台。
验证登录后自启前，请确保程序路径固定。

如果需要删除配置或卸载，请先取消登录后自启、退出后台，再删除 EXE（或源码目录）及 %LOCALAPPDATA%\CampusNet。若程序被移动且旧的自启项还在，可从 Windows 启动应用设置或当前用户注册表 Run 中删除名为 CampusNet 的条目。
