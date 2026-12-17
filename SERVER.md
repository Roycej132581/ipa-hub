# Telegram 私有索引
在独立的服务器普通用户下，从仓库根目录运行。只在自己的终端输入密钥和登录信息。

```sh
python3 -m venv ~/.ipa-env
. ~/.ipa-env/bin/activate
pip install Telethon==1.46.0
python scripts/test_server_sync.py
python scripts/server_sync.py --login
python scripts/server_sync.py --once
python scripts/server_sync.py
```

首次读取各频道最近 200 条，此后每 15 分钟按消息编号增量读取，每轮各 200 条。只处理已能访问的广播频道。请勿同时运行多个实例。登录会话、配置和 index.db 在 ~/.local/share/ipa-hub 下，禁止公开、共享或提交。items 表存放待审核的文件名、已匹配应用 ID 和项目名，不下载附件，不向网站推送。未跟踪历史编辑和删除，上架前需重新核对原帖和分发许可。