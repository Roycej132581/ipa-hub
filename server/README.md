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
