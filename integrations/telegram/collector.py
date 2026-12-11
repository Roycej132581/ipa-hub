#!/usr/bin/env python3
"""Local, read-only Telegram attachment intake for explicitly authorized channels.
No public publishing, message forwarding, media download, or account automation.
"""
import argparse
import asyncio
import getpass
import json
import os
import pathlib
import re
import tempfile
from datetime import datetime, timezone

CHANNELS = ("ae86_ok", "ae86_ios", "iosrxwy", "iOS_TrollStore")
ADS = re.compile(r"广告合作|广告投放|商务推广|有偿推广|代理招商|招代理|推广返佣|注册返利|博彩|赌场|体育投注|赞助商[:：]|\b(?:paid promotion|sponsored post|affiliate link|casino)\b", re.I)
STATE = pathlib.Path.home() / ".ipa-hub-telegram"

def safe_state():
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name != "nt":
        STATE.chmod(0o700)

def write_json(path, data):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=STATE, delete=False) as f:
        temp = pathlib.Path(f.name)
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    try:
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()

def read_json(path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))

def classify(name):
    n = name.lower()
    for label, pattern in (
        ("游戏模拟器", r"emulator|ppsspp|delta|provenance|flycast"),
        ("签名与安装", r"altstore|sidestore|feather|livecontainer"),
        ("影音播放", r"player|video|music|jellyfin"),
        ("文件管理", r"file|torrent|download"),
        ("开发工具", r"code|shell|terminal"),
    ):
        if re.search(pattern, n):
            return label
    return "待分类"

def describe_file(name, size):
    clean = re.split(r"[/\\]", name)[-1].strip()
    if not clean.lower().endswith(".ipa") or not clean[:-4].strip():
        return None
    stem = clean[:-4]
    version = re.search(r"(?i)(?:^|[-_ v])v?(\d+(?:\.\d+){1,4})(?:$|[-_ ])", stem)
    return {"filename": clean, "size": max(0, int(size or 0)),
            "version_guess": version.group(1) if version else None,
            "category_guess": classify(stem), "review_state": "pending_rights_review"}

async def run(args):
    from telethon import TelegramClient, errors, types
    safe_state()
    if args.approve_channel:
        if args.approve_channel not in CHANNELS:
            raise SystemExit("Channel not in configured list.")
        print("Confirm you have permission to collect attachment metadata from this channel.")
        evidence = input("Permission reference (keep a record locally): ").strip()
        if not evidence or input("Type AUTHORISED to confirm: ").strip() != "AUTHORISED":
            raise SystemExit("Not approved.")
        approvals = read_json(STATE / "permissions.json", {})
        approvals[args.approve_channel] = evidence
        write_json(STATE / "permissions.json", approvals)
        print("Local permission record saved. This is not permission to redistribute files.")
        return
    api_id = os.environ.get("TG_API_ID") or input("Telegram API ID: ").strip()
    api_hash = os.environ.get("TG_API_HASH") or getpass.getpass("Telegram API hash: ").strip()
    if not api_id.isdigit() or not re.fullmatch(r"[0-9a-fA-F]{32}", api_hash):
        raise SystemExit("Invalid API credentials.")
    client = TelegramClient(str(STATE / "account"), int(api_id), api_hash,
                            flood_sleep_threshold=0, request_retries=1)
    await client.connect()
    try:
        if not await client.is_user_authorized():
            if not args.login:
                raise SystemExit("Run with --login locally first.")
            await client.start()
        if args.login:
            print("Telegram connection authorized. Session remains on this device.")
            return
        approvals = read_json(STATE / "permissions.json", {})
        old = read_json(STATE / "review.json", {"items": []})
        seen = {(x["channel"], x["message_id"]): x for x in old.get("items", [])
                if x.get("channel") in approvals}
        statuses = []
        for channel in CHANNELS:
            if channel not in approvals:
                statuses.append({"channel": channel, "state": "permission_required"})
                continue
            try:
                entity = await client.get_entity(channel)
                if not isinstance(entity, types.Channel) or not entity.broadcast or entity.left:
                    statuses.append({"channel": channel, "state": "membership_required"})
                    continue
                if getattr(entity, "noforwards", False):
                    statuses.append({"channel": channel, "state": "protected"})
                    continue
                count = 0
                async for msg in client.iter_messages(entity, limit=args.limit):
                    if getattr(msg, "noforwards", False) or ADS.search(msg.message or ""):
                        seen.pop((channel, msg.id), None)
                        continue
                    f = msg.file
                    if not msg.document or not f or not f.name:
                        continue
                    item = describe_file(f.name, f.size)
                    if not item:
                        continue
                    item.update(channel=channel, message_id=msg.id,
                                date=msg.date.isoformat(), permission_scope="metadata_only")
                    seen[(channel, msg.id)] = item
                    count += 1
                statuses.append({"channel": channel, "state": "read", "ipa_metadata": count})
            except errors.FloodWaitError:
                statuses.append({"channel": channel, "state": "rate_limited"})
                break
            except (errors.RPCError, ValueError, OSError) as exc:
                statuses.append({"channel": channel, "state": "unavailable",
                                 "error_type": type(exc).__name__})
        write_json(STATE / "review.json", {"checked": datetime.now(timezone.utc).isoformat(),
                    "channels": statuses, "items": list(seen.values())})
        print(json.dumps(statuses, ensure_ascii=False))
        print("Private review queue:", STATE / "review.json")
    finally:
        await client.disconnect()
        session = STATE / "account.session"
        if os.name != "nt" and session.exists():
            session.chmod(0o600)

def test():
    assert describe_file("Example-v1.2.3.ipa", 100)["version_guess"] == "1.2.3"
    assert describe_file("file.zip", 0) is None
    assert describe_file("../Delta_2.0.ipa", 10)["category_guess"] == "游戏模拟器"
    assert ADS.search("广告合作") and not ADS.search("去广告功能")
    print("metadata and advertisement filtering tests passed")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--login", action="store_true")
    parser.add_argument("--approve-channel", choices=CHANNELS)
    parser.add_argument("--limit", type=int, default=100, choices=range(1, 501), metavar="1-500")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        test()
    else:
        asyncio.run(run(args))
