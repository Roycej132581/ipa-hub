"""Run on a private host. Never put state or account credentials in the site."""
import argparse, asyncio, getpass, json, os, pathlib, re, sqlite3, time
from telethon import TelegramClient, errors
from telethon.tl.types import MessageEntityTextUrl
from telegram_scan import CHANNELS, OUT, rejection, match, candidates

HOME = pathlib.Path.home()/'.local/share/ipa-hub'

def record(message):
    name = getattr(message.file, 'name', None) or ''
    text = message.raw_text or ''
    post = dict(id=str(message.chat_id)+'/'+str(message.id), text=[text,name],
                links=re.findall(r'https://[^\s<>"，。]+', text))
    post['links'].extend(e.url for e in message.entities or [] if isinstance(e, MessageEntityTextUrl))
    if rejection(post):
        return None
    return post, name if name.lower().endswith('.ipa') else ''

async def collect(client, db, channel, apps):
    entity = await client.get_entity(channel)
    if (entity.username or '').lower()!=channel.lower() or not entity.broadcast:
        raise ValueError('unexpected channel')
    row = db.execute('select last from cursor where peer=?',(entity.id,)).fetchone()
    last = row[0] if row else 0
    # Bootstrap with recent posts. Then process oldest unseen first to avoid gaps.
    batch = [m async for m in client.iter_messages(entity, min_id=last, reverse=bool(row), limit=200)]
    with db:
        for message in batch:
            result = record(message)
            if not result:
                continue
            post,name = result
            ids = list(match([post],apps))
            repos = candidates([post],apps)
            if name or ids or repos:
                db.execute('insert or replace into items values (?,?,?,?,?,?)',
                           (entity.id,message.id,channel,name,json.dumps(ids),json.dumps(repos)))
        if batch:
            db.execute('insert or replace into cursor values (?,?)',(entity.id,max(m.id for m in batch)))
    print(channel,'checked',len(batch),flush=True)

async def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--login',action='store_true')
    parser.add_argument('--once',action='store_true')
    args=parser.parse_args()
    os.umask(0o077)
    HOME.mkdir(parents=True,exist_ok=True,mode=0o700)
    HOME.chmod(0o700)
    config=HOME/'api.json'
    if args.login and not config.exists():
        config.write_text(json.dumps([int(input('API ID: ')),getpass.getpass('API hash: ').strip()]))
    if not config.exists():
        raise SystemExit('Run --login in a private terminal first.')
    api_id,secret=json.loads(config.read_text())
    client=TelegramClient(str(HOME/'account'),api_id,secret,flood_sleep_threshold=0)
    db=sqlite3.connect(HOME/'index.db')
    db.executescript('''
        create table if not exists cursor(peer integer primary key,last integer);
        create table if not exists items(peer integer,msg integer,channel text,filename text,apps text,repos text,primary key(peer,msg));
        create table if not exists limits(until_ts integer);
    ''')
    try:
        if args.login:
            await client.start()
            return
        await client.connect()
        if not await client.is_user_authorized():
            raise SystemExit('Login required')
        while True:
            until=db.execute('select max(until_ts) from limits').fetchone()[0] or 0
            if until>time.time():
                if args.once:
                    raise SystemExit('Rate limited until '+str(until))
                await asyncio.sleep(until-time.time()+1)
            apps=json.loads(OUT.read_text())['apps']
            failed=False
            for channel in CHANNELS:
                try:
                    await collect(client,db,channel,apps)
                except errors.FloodWaitError as exc:
                    with db:
                        db.execute('delete from limits')
                        db.execute('insert into limits values (?)',(int(time.time())+exc.seconds+2,))
                    failed=True
                    break
                except (errors.RPCError,OSError,ValueError) as exc:
                    print(channel,type(exc).__name__,flush=True)
                    failed=True
            if args.once:
                raise SystemExit(int(failed))
            await asyncio.sleep(900)
    finally:
        db.close()
        await client.disconnect()

if __name__=='__main__':
    asyncio.run(main())
