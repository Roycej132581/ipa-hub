"""Private Telegram user worker. Run on the same host as the IPA service."""
import asyncio, contextlib, fcntl, getpass, json, os, re, shutil, tempfile, time
from telethon import TelegramClient, errors
from telethon.tl.types import MessageMediaDocument
import app
from telegram_scan import CHANNELS, category, rejection

PRIVATE=app.HOME/'telegram'
CONFIG=PRIVATE/'api.json'

def describe(entity,msg):
    if not msg or getattr(entity,'noforwards',False) or getattr(msg,'noforwards',False):
        return
    if not isinstance(msg.media,MessageMediaDocument) or msg.media.ttl_seconds:
        return
    doc=msg.document
    name=getattr(msg.file,'name',None) or ''
    text=msg.raw_text or ''
    if not doc or not re.fullmatch(r'[^/\\\x00-\x1f\u202a-\u202e\u2066-\u2069]{1,180}\.ipa',name,re.I):
        return
    if not 0<doc.size<=app.MAX or rejection(dict(text=[text,name])):
        return
    return str(doc.id),name,doc.size,category(name+' '+text[:200])

async def scan(client,db,channel):
    entity=await client.get_entity(channel)
    if not entity.broadcast or (entity.username or '').lower()!=channel.lower():
        raise ValueError('identity')
    row=db.execute('select last from tg_cursor where peer=?',(entity.id,)).fetchone()
    if getattr(entity,'noforwards',False):
        return
    batch=[m async for m in client.iter_messages(entity,limit=100,min_id=row[0] if row else 0,reverse=bool(row))]
    with db:
        for m in batch:
            item=describe(entity,m)
            if item:
                db.execute('insert or ignore into tg_items(peer,msg,channel,doc,name,bytes,category,stamp) values(?,?,?,?,?,?,?,?)',
                           (entity.id,m.id,channel,*item,int(m.date.timestamp())))
        if batch:
            db.execute('insert or replace into tg_cursor values(?,?)',(entity.id,max(m.id for m in batch)))

async def transfer(client,peer,msg,channel,doc,name,length,group):
    if channel not in CHANNELS:raise ValueError('removed')
    entity=await client.get_entity(channel)
    if entity.id!=peer or not entity.broadcast or (entity.username or '').lower()!=channel.lower():
        raise ValueError('identity')
    m=await client.get_messages(entity,ids=msg)
    current=describe(entity,m)
    if not current or current[:3]!=(doc,name,length):raise ValueError('changed')
    if (shutil.disk_usage(app.HOME).free<2*length+128*1024**2 or
        sum(p.stat().st_size for p in app.HOME.glob('*.ipa'))+length>app.LIMIT):
        raise app.HTTPException(413,'空间不足')
    with tempfile.TemporaryFile(dir=app.HOME) as stream:
        async for block in client.iter_download(m.media,request_size=512*1024):
            if stream.tell()+len(block)>length:raise ValueError('length')
            stream.write(block)
        if stream.tell()!=length:raise OSError('truncated')
        stream.seek(0)
        return app.store(stream,group,origin={'post':channel+'/'+str(msg),'filename':name})

async def drain(client,db):
    for row in db.execute("select id,peer,msg,channel,doc,name,bytes,category from tg_items where state='queued' order by id limit 10").fetchall():
        key,*args=row
        try:
            result=await transfer(client,*args)
            state='published'
        except errors.FloodWaitError:raise
        except app.HTTPException as exc:
            state={409:'duplicate',413:'space'}.get(exc.status_code,'invalid')
        except (errors.RPCError,ValueError):
            state='unavailable'
        except OSError:
            state='retry'
        with db:
            db.execute('update tg_items set state=? where id=?',(state,key))

def status(db,label,until=0):
    with db:
        db.execute('insert or replace into tg_status values(1,?,?,?)',(label,int(time.time()),until))

async def main(mode):
    PRIVATE.mkdir(exist_ok=True,mode=0o700)
    PRIVATE.chmod(0o700)
    with (PRIVATE/'worker.lock').open('a') as lock,contextlib.closing(app.connect()) as db:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise SystemExit('已有同步进程在运行')
        if not CONFIG.exists():
            if mode!='login':raise SystemExit('请先在服务器终端执行登录')
            number=int(input('API ID: ').strip())
            secret=getpass.getpass('API hash: ').strip()
            if number<=0 or not re.fullmatch('[0-9a-fA-F]{32}',secret):raise SystemExit('请检查 API ID 和 hash')
        else:number,secret=json.loads(CONFIG.read_text())
        client=TelegramClient(str(PRIVATE/'account'),number,secret,flood_sleep_threshold=0)
        client.session.save_entities=False
        try:
            if mode=='login':
                await client.start(code_callback=lambda:getpass.getpass('Telegram 登录码: '))
                CONFIG.write_text(json.dumps([number,secret]))
                status(db,'已登录，等待启动')
                return
            wait=db.execute('select until_ts from tg_status where id=1').fetchone()
            if wait and wait[0]>time.time():
                if mode=='once':raise SystemExit('限流等待中')
                await asyncio.sleep(wait[0]-time.time()+1)
            await client.connect()
            if not await client.is_user_authorized():
                status(db,'需要重新登录')
                raise SystemExit('需要重新登录')
            next_scan=0
            label='已连接'
            while True:
                try:
                    await drain(client,db)
                    if time.monotonic()>=next_scan:
                        failures=0
                        for i,channel in enumerate(CHANNELS):
                            status(db,f'扫描中 {i+1}/{len(CHANNELS)}')
                            try:await scan(client,db,channel)
                            except errors.FloodWaitError:raise
                            except (errors.RPCError,OSError,ValueError):failures+=1
                            await asyncio.sleep(2)
                        label=f'本轮检查 {len(CHANNELS)} 个频道，{failures} 个请求失败'
                        next_scan=time.monotonic()+900
                    status(db,label)
                    if mode=='once':break
                    await asyncio.sleep(20)
                except errors.FloodWaitError as exc:
                    status(db,'Telegram 限流，等待恢复',int(time.time())+exc.seconds+1)
                    if mode=='once':raise SystemExit('限流等待中')
                    await asyncio.sleep(exc.seconds+1)
        finally:await client.disconnect()

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['login','once','run'])
    asyncio.run(main(parser.parse_args().mode))
