# Telegram 官方接口接入（本地审核工具）
适用频道：ae86_ok、ae86_ios、iosrxwy、iOS_TrollStore。
本工具使用 Telethon 调用 Telegram MTProto API。只读取明确获准访问并已加入的频道附件元数据，不下载或发布附件，不自动加入频道，不读取私聊，不绕过内容保护。广告筛选为关键词规则，可能有漏判。
## 使用
1. 在 https://my.telegram.org/ 的 API development tools 创建自己的 API ID 和 API hash。
2. 在自己可信的 Windows / Linux / macOS 设备安装 Python 3.10+。
3. 在本目录运行：
   ```sh
   python -m pip install "telethon>=1.45,<2"
   python collector.py --self-test
   python collector.py --login
   ```
   按本地提示输入 API ID、API hash、Telegram 登录验证。不要把验证码、密码、API hash 或 session 文件发送给他人或上传 GitHub。
4. 取得频道的元数据采集许可后，执行 `python collector.py --approve-channel 频道用户名`，在本地记录许可凭据。逐频道操作；默认不授权任何频道。
5. 运行 `python collector.py`，结果在用户主目录 `.ipa-hub-telegram/review.json`。名称、版本、分类为文件名推断，需审核。该队列不在公开网站目录内。
6. 如需每6小时运行，可在自己的可信主机配置计划任务，使用本地安全环境变量 TG_API_ID/TG_API_HASH；遇到 Telegram 限流立即停止本轮，不规避限额。
## 公开网站
现有 GitHub Pages 同步独立运行。该工具尚未连接实际 Telegram 账号，也不将审核队列发布到公开仓库。后续仅将已取得明确分发许可并经安全审核的 IPA 文件加入公开下载目录。凭据不得保存在公共仓库或网页 JS。
