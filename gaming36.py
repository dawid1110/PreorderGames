"""Opt-in 3.6 extensions. All queries scoped by authenticated owner or an already verified parent in the same transaction."""
from __future__ import annotations
import hashlib, json, os, secrets, time
from datetime import date
from decimal import Decimal
from typing import Literal
from fastapi import HTTPException
from pydantic import BaseModel, Field

ENABLED = os.getenv('PH36_ENABLED', 'false').lower() == 'true'
ACCESS_MINUTES = 15
SESSION_SECONDS = 7 * 86400
VERSION = '3.6.0-rc.2'
Status = Literal['planned','ordered','shipped','delivered','cancelled']
class Purchase(BaseModel):
    store_name: str | None = Field(default=None,max_length=300)
    amount: Decimal | None = Field(default=None,ge=0,le=99999999.99,max_digits=10,decimal_places=2,allow_inf_nan=False)
    purchased_on: date | None = None
    order_number: str | None = Field(default=None,max_length=300)
    version: str | None = Field(default=None,max_length=64)
class CollectionData(BaseModel):
    title: str = Field(min_length=1,max_length=300)
    platform: str = Field(min_length=1,max_length=100)
    release_date: str | None = Field(default=None,max_length=40)
    format: Literal['unknown','physical','digital','game_key_card'] = 'unknown'
    edition: str = Field(default='',max_length=150)
    box_location: str = Field(default='',max_length=300)
    cartridge_location: str = Field(default='',max_length=300)
    dlc: str = Field(default='',max_length=1000)
    play_status: Literal['backlog','playing','completed','paused','abandoned'] = 'backlog'
    progress: int = Field(default=0,ge=0,le=100,strict=True)
    session_minutes: int = Field(default=30,ge=5,le=1440,strict=True)
    offline: bool = False
    genre: str = Field(default='',max_length=100)
    version: str | None = Field(default=None,max_length=64)
    purchase: Purchase | None = None
class ImportInput(BaseModel):
    games: list[CollectionData] = Field(min_length=1,max_length=200)
class PlayInput(BaseModel):
    intent_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    played_on: date
    minutes: int = Field(ge=1,le=1440,strict=True)
class RefreshInput(BaseModel):
    refresh_token: str = Field(min_length=32,max_length=128)
META = ('format','edition','box_location','cartridge_location','dlc','play_status','progress','session_minutes','offline','genre')
PURCHASE_KEYS = ('id','collection_id','title','platform','store_name','amount_cents','purchased_on','order_number','source_offers','offer_history','recorded_at','version')
async def rows(db,sql,args,keys):
    return [dict(zip(keys,r)) for r in (await db.execute(sql,args)).rows]
async def version(db,table,key,id):
    r=await db.execute(f'SELECT version FROM {table} WHERE {key}=?',[id])
    if not r.rows: raise HTTPException(503,'Brak metadanych 3.6. Sprawdź migrację.')
    return r.rows[0][0]
async def check_game(db,id,expected):
    if ENABLED and (not expected or expected != await version(db,'ph36_game_meta','game_id',id)):
        raise HTTPException(409,'Dane zostały zmienione. Odśwież widok przed ponowną edycją.')
async def set_order(db,id,data):
    if not ENABLED: return
    if data.status is not None: await db.execute('UPDATE ph36_game_meta SET status=?,version=lower(hex(randomblob(16))) WHERE game_id=?',[data.status,id])
    if 'delivery_date' in data.model_fields_set: await db.execute('UPDATE ph36_game_meta SET delivery_date=?,version=lower(hex(randomblob(16))) WHERE game_id=?',[data.delivery_date.isoformat() if data.delivery_date else None,id])
async def offers(db,id):
    return await rows(db,'SELECT store_name,price,order_number,url FROM store_offers WHERE game_id=? ORDER BY id',[id],('store_name','price','order_number','url'))
async def history(db,id):
    return await rows(db,'SELECT observed_at,store_name,price FROM ph36_offer_history WHERE game_id=? ORDER BY id DESC',[id],('observed_at','store_name','price'))
async def record_purchase(db,user,cid,title,platform,purchase=None,source=None,hist=None):
    p=purchase or Purchase()
    await db.execute('INSERT INTO ph36_purchases(user_id,collection_id,title,platform,store_name,amount_cents,purchased_on,order_number,source_offers,offer_history) VALUES(?,?,?,?,?,?,?,?,?,?)',[user,cid,title,platform,p.store_name,int(p.amount*100) if p.amount is not None else None,p.purchased_on.isoformat() if p.purchased_on else None,p.order_number,json.dumps(source or [],ensure_ascii=False),json.dumps(hist or [],ensure_ascii=False)])
async def purchases(db,user):
    out=await rows(db,'SELECT '+','.join(PURCHASE_KEYS)+' FROM ph36_purchases WHERE user_id=? ORDER BY id DESC',[user],PURCHASE_KEYS)
    for r in out:
        for k in ('source_offers','offer_history'): r[k]=json.loads(r[k])
    return out
async def collection_owner(db,user,id,expected=None,check=False):
    r=await db.execute('SELECT title,platform FROM collections WHERE id=? AND user_id=?',[id,user])
    if not r.rows: raise HTTPException(404,'Gra nie istnieje w kolekcji.')
    if check and (not expected or expected!=await version(db,'ph36_collection_meta','collection_id',id)): raise HTTPException(409,'Kolekcja została zmieniona. Odśwież dane.')
    return r.rows[0]
async def set_collection(db,id,data):
    await db.execute('UPDATE ph36_collection_meta SET '+','.join(k+'=?' for k in META)+',version=lower(hex(randomblob(16))) WHERE collection_id=?',[int(getattr(data,k)) if k=='offline' else getattr(data,k) for k in META]+[id])
async def new_session(db,user):
    now=int(time.time()); sid=secrets.token_urlsafe(24); token=secrets.token_urlsafe(48)
    await db.execute('DELETE FROM ph36_sessions WHERE user_id=? AND expires_at<=?',[user,now])
    if (await db.execute('SELECT COUNT(*) FROM ph36_sessions WHERE user_id=?',[user])).rows[0][0]>=30: raise HTTPException(429,'Limit aktywnych sesji. Zakończ inne sesje.')
    await db.execute('INSERT INTO ph36_sessions(sid,user_id,refresh_hash,expires_at) VALUES(?,?,?,?)',[sid,user,digest(token),now+SESSION_SECONDS])
    return sid,token

def digest(token): return hashlib.sha256(token.encode()).hexdigest()
async def rotate(db,token):
    old=digest(token); now=int(time.time()); r=await db.execute('SELECT sid,user_id,expires_at FROM ph36_sessions WHERE refresh_hash=? AND expires_at>?',[old,now])
    if not r.rows: raise HTTPException(401,'Sesja wygasła lub została zakończona.')
    sid,user,expires=r.rows[0]; next_token=secrets.token_urlsafe(48)
    await db.execute('UPDATE ph36_sessions SET refresh_hash=? WHERE sid=? AND refresh_hash=?',[digest(next_token),sid,old])
    return sid,user,next_token
async def export_extra(db,user):
    # Never export refresh hashes or session identifiers.
    return {'preorder_meta':await rows(db,'SELECT m.game_id,m.status,m.delivery_date FROM ph36_game_meta m JOIN games g ON g.id=m.game_id WHERE g.user_id=?',[user],('game_id','status','delivery_date')),'collection_meta':await rows(db,'SELECT m.collection_id,'+','.join('m.'+k for k in META)+' FROM ph36_collection_meta m JOIN collections c ON c.id=m.collection_id WHERE c.user_id=?',[user],('collection_id',*META)),'purchases':await purchases(db,user),'offer_history':await rows(db,'SELECT h.game_id,h.observed_at,h.store_name,h.price FROM ph36_offer_history h JOIN games g ON g.id=h.game_id WHERE g.user_id=?',[user],('game_id','observed_at','store_name','price')),'play_sessions':await rows(db,'SELECT id,collection_id,played_on,minutes FROM ph36_play_sessions WHERE user_id=?',[user],('id','collection_id','played_on','minutes'))}
async def delete_extra(db,user):
    for table in ('ph36_purchases','ph36_play_intents','ph36_play_sessions','ph36_sessions'):
        if (await db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?",[table])).rows: await db.execute(f'DELETE FROM {table} WHERE user_id=?',[user])
