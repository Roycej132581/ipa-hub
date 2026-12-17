import asyncio, sqlite3
from types import SimpleNamespace as Obj
from server_sync import collect, record

class Client:
    async def get_entity(self,channel):
        return Obj(username=channel,broadcast=True,id=11)
    async def iter_messages(self,entity,min_id,reverse,limit):
        for n in range(1,5):
            if n>min_id:
                yield Obj(chat_id=11,id=n,raw_text='广告合作' if n==2 else 'IPA',file=Obj(name='app.ipa'),entities=[])

async def check():
    db=sqlite3.connect(':memory:')
    db.executescript('create table cursor(peer primary key,last);create table items(peer,msg,channel,filename,apps,repos,primary key(peer,msg));')
    for _ in range(2):
        await collect(Client(),db,'demo',[])
    assert db.execute('select count(*) from items').fetchone()==(3,)
    assert db.execute('select last from cursor').fetchone()==(4,)
    assert record(Obj(chat_id=1,id=1,raw_text='广告合作',file=None,entities=[])) is None

if __name__=='__main__':
    asyncio.run(check())
