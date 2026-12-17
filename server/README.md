# IPA HUB V2.0 服务端

线上 GitHub Pages 使用 /admin.html 编辑扩展来源草稿。把完整配置提交到 scripts/sources.json 后，Actions 在发布时生成 site/sources.json。现有目录按每小时第 17 分钟的计划刷新，平台可能延后执行。仅确认 404 和 410 才会隐藏下载按钮。无法检测、重定向和成功响应都不代表文件内容已经验证。

## 独立运行

Linux、Python 3.11 或更新版本、venv 和 pip。使用独立普通用户，在仓库根目录运行以下命令。默认仅监听本机，不会改变已有域名和反向代理。

```sh
sh server/start.sh
```

浏览器通过 SSH 隧道访问 http://127.0.0.1:18726/admin 或配置独立 HTTPS 反向代理。首次启动后在服务器私有终端读取 ~/.local/share/ipa-server/admin.key。不要上传此文件，不要把管理密钥放入网址或 GitHub。轮换时停止服务，安全替换文件为至少 32 字符随机值后重新启动。

常驻运行可将 server/ipa-hub.service 安装为用户级 systemd 服务，仓库放在 ~/ipa-hub 下。用 systemctl --user enable --now ipa-hub 启动。反向代理应限制上传大小和频率。仅运行一个 worker。上传默认单包 1024 MiB，合计 4096 MiB，可设置 IPA_MAX_MB 和 IPA_QUOTA_MB。上传前确认内容、许可、签名及安全性。管理端只读取包信息、普通 PNG 图标并计算 SHA-256，不验证签名或恶意内容，不执行包。仅包含 Assets.car 的图标用首字占位。删除会永久移除对应本地版本。

独立实例使用 IPA_HOME 保存管理密钥、用户来源、SQLite 和安装包。首次从仓库导入目录和翻译缓存，之后独立刷新。默认启动时同步并在每次结束一小时后再同步，可设 IPA_TIMER=0 仅手动刷新。只有安装与工作流相同的翻译模型依赖时才会生成新的机器翻译，否则使用缓存、中文简介或原文。只配置可信公开来源，服务器出站防火墙应拒绝访问内网和云元数据地址。GitHub 正式版仅选择一个匹配的 IPA，提交前核对目标平台。第三方订阅要求无重定向、安装包同域、标准 AltStore JSON。独立实例的本地文件不会上传至公开 GitHub 仓库，需将用户入口指向本实例才能展示。切换前先验证域名、HTTPS、磁盘和备份。

## 验证

```sh
python scripts/test_hub.py
python scripts/telegram_scan.py --self-test
python server/test_app.py
```

## Telegram 用户 API

此服务只在独立服务器上运行。GitHub Pages 继续使用公开预览，不会接触登录会话。使用自己的 Telegram 应用参数及有权读取频道的账号。在香港服务器的私有 SSH 终端操作，不把验证码、会话或应用密钥发给他人。用同一个专用 Linux 账户执行以下步骤，仓库目录设为 ~/ipa-hub。

1. 用 `sh server/start.sh login` 进行首次交互登录。输入自己的 API ID、API hash、手机号、Telegram 登录码以及启用两步验证时的密码。登录参数和会话仅存放于 IPA_HOME/telegram，默认位置为 ~/.local/share/ipa-server/telegram。切勿把该目录放进网站目录、仓库、日志或共享备份。需要更换账号时，先停服务，再从 Telegram 设备列表撤销会话并安全迁移原账户数据。
2. 用 `sh server/start.sh once` 同步一轮。首次每个配置频道最多读取最近 100 条消息，之后按消息编号增量扫描。不会自动加入频道。开启内容保护、限时、自毁、被过滤或超过大小上限的文件会跳过。频道改名、撤回和旧消息编辑不会从本地自动下架。
3. 复制两个用户服务文件并启动。已运行网站的主机需核对端口、路径和用户服务名，避免覆盖其他业务。

```sh
mkdir -p ~/.config/systemd/user
cp server/ipa-hub.service server/ipa-telegram.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now ipa-hub.service ipa-telegram.service
```

4. 在独立实例 /admin 进入 Telegram 用户同步。按频道名或文件名筛选，确认有权公开分发后点击授权上架。程序会重新检查来源和文件身份，逐个下载、检查包结构、计算摘要并去重。通常每 20 秒查看一次队列，每轮频道扫描结束 15 分钟后再扫描。遇限流按服务端要求等待。旧消息被替换、重复、存储不足或下载中断时请查看状态。未进行恶意代码检测或签名验证。已上架的文件可从本地安装包列表删除。
5. 通过独立站点的 HTTPS 域名访问目录，已上架版本在目录显示，频道预览中同时匹配原帖与文件名时显示“下载频道原包”。文件不经 Telegram 跳转。请确保反向代理允许 Range 请求，管理入口仅对管理员开放。公开静态站不会自动切换到此独立实例。

离线测试使用临时数据库和模拟消息，运行 `python server/test_user_api.py`。此测试不建立真实 Telegram 会话。
