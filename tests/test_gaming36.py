"""3.6 acceptance over actual Hrana HTTP client backed by isolated SQLite."""
import sqlite3, time, json
from datetime import date
from pathlib import Path
import pytest
import jwt
import api_v2 as main
import gaming36 as g36
from test_preorder_https import api, enable_launch, add, preorders

MIGRATION=Path(__file__).resolve().parents[1]/'migrations/0036_gaming_hub.sql'

def migrate(path):
    with sqlite3.connect(path) as db:
        db.executescript(MIGRATION.read_text())
        db.executescript(MIGRATION.with_name("0036_rc2_play_intents.sql").read_text())

def login(client,user=1):
    r=client.post('/login',data={'username':f'user{user}','password':'secure-test-password'})
    assert r.status_code==200,r.text
    return r.json()

def auth(data):return {'Authorization':'Bearer '+data['access_token']}

@pytest.fixture
def hub(api,monkeypatch):
    client,path,_=api
    migrate(path)
    with sqlite3.connect(path) as db: db.execute('UPDATE users SET password_hash=?',(main.password_hasher.hash('secure-test-password'),))
    monkeypatch.setattr(g36,'ENABLED',True)
    owner=login(client); other=login(client,2); client.headers.update(auth(owner))
    return client,path,owner,other

def make_game(c,title='New game'):
    r=c.post('/add',json={'title':title,'platform':'NS2','release_date':'2027-01-03','status':'ordered','delivery_date':'2027-01-05','offers':[{'store_name':'Shop A','price':'230.99','order_number':'X1'},{'store_name':'Shop B','price':'205.00'}]})
    assert r.status_code==200,r.text
    return preorders(c)[-1]

def make_collection(c,title='Owned game',**kw):
    r=c.post('/gaming/collection',json={'title':title,'platform':'NS2','format':'physical','edition':'Deluxe','box_location':'Drawer 2','cartridge_location':'Case A:04','dlc':'Extra levels','play_status':'playing','progress':10,'session_minutes':20,'offline':True,'genre':'RPG','release_date':'2026-01',**kw})
    assert r.status_code==200,r.text
    return next(g for g in c.get('/get_collection').json() if g['id']==r.json()['id'])

def test_legacy_db_migration_preserves_rows_and_idempotent(api):
    c,path,_=api; gid=add(c); before=preorders(c)
    with sqlite3.connect(path) as db: db.execute("INSERT INTO collections(user_id,title,platform) VALUES(1,'Legacy','PC')")
    migrate(path); migrate(path)
    assert preorders(c)==before
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT status,length(version) FROM ph36_game_meta WHERE game_id=?',(gid,)).fetchone()==('planned',32)
        assert db.execute('SELECT format,play_status FROM ph36_collection_meta').fetchone()==('unknown','backlog')
        assert db.execute('SELECT COUNT(*) FROM ph36_purchases').fetchone()[0]==0
        assert db.execute('PRAGMA quick_check').fetchone()==('ok',)

def test_feature_flag_and_readiness_before_migration(api,monkeypatch):
    c,path,_=api
    assert c.get('/gaming/purchases').status_code==503
    monkeypatch.setattr(g36,'ENABLED',True)
    assert c.get('/health/live').status_code==200
    assert c.get('/health/ready').status_code==503
    migrate(path)
    assert c.get('/health/ready').status_code==200
    assert c.get('/get_preorders').status_code==401

def test_revision_prevents_stale_edits_all_mutations(hub):
    c,path,owner,other=hub; g=make_game(c); gid=g['game_id']; v=g['version']
    assert g['status']=='ordered' and g['delivery_date']=='2027-01-05'
    assert c.put('/edit',json={'game_id':gid,'version':v,'release_date':'2027-02-01','offers':[{'store_name':'Shop A','price':200}]}).status_code==200
    new=preorders(c)[0]; assert new['version']!=v
    for method,endpoint,body in [('PUT','/edit',{'title':'Stale'}),('DELETE','/delete',{}),('POST','/update_budget',{'in_budget':False}),('POST','/move_to_collection',{})]:
        assert c.request(method,endpoint,json={'game_id':gid,'version':v,**body}).status_code==409
    assert c.put('/edit',json={'game_id':gid,'title':'Missing version'}).status_code==409
    assert preorders(c)[0]==new
    assert c.put('/edit',json={'game_id':gid,'version':new['version'],'title':'Other owner'},headers=auth(other)).status_code==404
    assert len(c.get(f'/gaming/offers/{gid}/history').json())==3
    assert c.get(f'/gaming/offers/{gid}/history',headers=auth(other)).status_code==404

def test_revision_changes_on_budget_and_reuse(hub):
    c,path,*_=hub; g=make_game(c); gid=g['id']
    assert c.post('/update_budget',json={'game_id':gid,'version':g['version'],'in_budget':False}).status_code==200
    new=preorders(c)[0]; assert new['version']!=g['version'] and not new['in_budget']
    assert c.request('DELETE','/delete',json={'game_id':gid,'version':new['version']}).status_code==200
    new=make_game(c)
    assert new['version']!=g['version']
    assert c.put('/edit',json={'game_id':new['id'],'version':g['version'],'title':'wrong'}).status_code==409

def test_move_preserves_offers_history_and_no_guessed_price(hub):
    c,path,owner,other=hub; g=make_game(c); gid=g['id']; r=c.post('/move_to_collection',json={'game_id':gid,'version':g['version']}); assert r.status_code==200,r.text
    assert preorders(c)==[]; col=c.get('/get_collection').json()[0]; assert col['id']==r.json()['id']
    p=c.get('/gaming/purchases').json()[0]; assert p['amount_cents'] is None and p['store_name'] is None
    assert len(p['source_offers'])==2 and len(p['offer_history'])==2 and p['source_offers'][0]['order_number']=='X1'
    assert c.get('/gaming/purchases',headers=auth(other)).json()==[]
    assert c.put('/gaming/purchases/'+str(p['id']),json={'amount':'205.00','version':p['version']},headers=auth(other)).status_code==404
    assert c.put('/gaming/purchases/'+str(p['id']),json={'amount':'199.99','store_name':'Shop B','version':p['version']}).status_code==200
    updated=c.get('/gaming/purchases').json()[0]; assert updated['amount_cents']==19999
    assert c.put('/gaming/purchases/'+str(p['id']),json={'amount':'2','version':p['version']}).status_code==409
    assert c.delete('/gaming/purchases/'+str(p['id']),params={'version':p['version']}).status_code==409
    assert c.request('DELETE','/delete_from_collection',json={'id':col['id'],'version':col['version']}).status_code==200
    assert c.get('/gaming/purchases').json()[0]['collection_id'] is None
    assert c.delete('/gaming/purchases/'+str(p['id']),params={'version':updated['version']}).status_code==200

def test_move_atomic_when_purchase_fails(hub):
    c,path,*_=hub; g=make_game(c)
    with sqlite3.connect(path) as db:db.execute("CREATE TRIGGER fail_purchase BEFORE INSERT ON ph36_purchases BEGIN SELECT RAISE(ABORT,'test'); END")
    assert c.post('/move_to_collection',json={'game_id':g['id'],'version':g['version']}).status_code==500
    assert preorders(c)==[g] and c.get('/get_collection').json()==[] and c.get('/gaming/purchases').json()==[]

def test_direct_collection_roundtrip_and_conflict(hub):
    c,path,owner,other=hub; g=make_collection(c,purchase={'amount':'0.00','store_name':'Gift'}); cid=g['id']; assert g['format']=='physical' and g['cartridge_location']=='Case A:04' and g['release_date']=='2026-01'
    payload={**g,'title':'Changed','progress':50,'format':'game_key_card'}
    assert c.put(f'/gaming/collection/{cid}',json=payload,headers=auth(other)).status_code==404
    assert c.put(f'/gaming/collection/{cid}',json=payload).status_code==200
    assert c.put(f'/gaming/collection/{cid}',json=payload).status_code==409
    assert c.request('DELETE','/delete_from_collection',json={'id':cid,'version':g['version']}).status_code==409
    new=c.get('/get_collection').json()[0];assert new['progress']==50 and new['format']=='game_key_card' and new['release_date']=='2026-01'
    assert c.get('/gaming/purchases').json()[0]['amount_cents']==0
    assert c.post(f'/gaming/collection/{cid}/purchases',json={'amount':'20.50'}).status_code==200
    assert len(c.get('/gaming/purchases').json())==2
    assert c.post(f'/gaming/collection/{cid}/purchases',json={'amount':'20'},headers=auth(other)).status_code==404

def test_collection_validation_and_import_atomic(hub):
    c,path,*_=hub
    base={'title':'Imported','platform':'PC','format':'digital','progress':20}
    for payload in [{**base,'progress':101},{**base,'format':'bad'},{**base,'title':'  '},{**base,'release_date':'2026-99'}]:
        assert c.post('/gaming/collection',json=payload).status_code==422
    assert c.post('/gaming/collection/import',json={'games':[base,{**base,'title':'bad','release_date':'2027-88'}]}).status_code==422
    assert c.get('/get_collection').json()==[]
    result=c.post('/gaming/collection/import',json={'games':[base,{**base,'title':' imported '},{**base,'format':'physical'}]})
    assert result.json()=={'added':2,'skipped':1},result.text
    assert c.post('/gaming/collection/import',json={'games':[base]}).json()=={'added':0,'skipped':1}

def test_play_sessions_and_owner_isolation(hub):
    c,path,owner,other=hub; g=make_collection(c,play_status='backlog'); cid=g['id']
    assert c.post(f'/gaming/collection/{cid}/sessions',json={'intent_id':'1'*32,'played_on':'2099-01-01','minutes':60}).status_code==422
    assert c.post(f'/gaming/collection/{cid}/sessions',json={'intent_id':'1'*32,'played_on':'2026-01-01','minutes':0}).status_code==422
    assert c.post(f'/gaming/collection/{cid}/sessions',json={'intent_id':'1'*32,'played_on':'2026-01-01','minutes':35},headers=auth(other)).status_code==404
    r=c.post(f'/gaming/collection/{cid}/sessions',json={'intent_id':'1'*32,'played_on':'2026-01-01','minutes':35});assert r.status_code==200,r.text
    sid=r.json()['id']; col=c.get('/get_collection').json()[0]; assert col['played_minutes']==35 and col['play_status']=='playing' and col['version']!=g['version']
    assert c.get(f'/gaming/collection/{cid}/sessions',headers=auth(other)).status_code==404
    assert c.delete(f'/gaming/sessions/{sid}',headers=auth(other)).status_code==404
    assert c.delete(f'/gaming/sessions/{sid}').status_code==200
    assert c.get('/get_collection').json()[0]['played_minutes']==0

def test_token_rotation_and_revocation(hub):
    c,path,owner,other=hub; original=owner['refresh_token']; claims=jwt.decode(owner['access_token'],main.SECRET_KEY,algorithms=['HS256']); assert 0<claims['exp']-claims['iat']<=900
    with sqlite3.connect(path) as db:
        r=db.execute('SELECT refresh_hash FROM ph36_sessions WHERE user_id=1').fetchone()[0]; assert r==g36.digest(original) and r!=original
    rotated=c.post('/session/refresh',json={'refresh_token':original});assert rotated.status_code==200,rotated.text
    new=rotated.json();assert new['refresh_token']!=original
    assert c.post('/session/refresh',json={'refresh_token':original}).status_code==401
    assert c.post('/session/logout',headers=auth(new)).status_code==200
    assert c.get('/get_collection',headers=auth(new)).status_code==401
    assert c.get('/get_collection',headers=auth(owner)).status_code==401
    assert c.post('/session/refresh',json={'refresh_token':new['refresh_token']}).status_code==401
    assert c.get('/get_collection',headers=auth(other)).status_code==200

def test_logout_all_and_expired_session(hub):
    c,path,owner,other=hub; another=login(c)
    assert c.post('/session/logout_all').status_code==200
    assert c.get('/get_collection',headers=auth(another)).status_code==401
    assert c.get('/get_collection',headers=auth(other)).status_code==200
    with sqlite3.connect(path) as db: db.execute('UPDATE ph36_sessions SET expires_at=0 WHERE user_id=2')
    assert c.get('/get_collection',headers=auth(other)).status_code==401
    assert c.post('/session/refresh',json={'refresh_token':other['refresh_token']}).status_code==401

def test_export_and_account_delete_clean_new_tables(hub,monkeypatch):
    c,path,owner,other=hub; enable_launch(monkeypatch); c.headers.update(auth(other)); g=make_game(c); cid=c.post('/move_to_collection',json={'game_id':g['id'],'version':g['version'],'purchase':{'amount':'40'}}).json()['id']
    assert c.post(f'/gaming/collection/{cid}/sessions',json={'intent_id':'1'*32,'played_on':'2026-01-01','minutes':10}).status_code==200
    export=c.get('/account/export').json(); assert export['purchases'][0]['amount_cents']==4000 and export['play_sessions'][0]['minutes']==10
    assert 'refresh_hash' not in json.dumps(export) and other['refresh_token'] not in json.dumps(export)
    assert c.post('/account/delete',json={'password':'secure-test-password','confirmation':'USUN'}).status_code==200
    with sqlite3.connect(path) as db:
        for table in ('ph36_purchases','ph36_play_intents','ph36_play_sessions','ph36_sessions'):
            assert db.execute(f'SELECT COUNT(*) FROM {table} WHERE user_id=2').fetchone()[0]==0
        assert db.execute('SELECT COUNT(*) FROM ph36_collection_meta WHERE collection_id=?',(cid,)).fetchone()[0]==0
    assert c.get('/get_collection').status_code==401


def test_play_retry_persists_receipt_and_distinct_intents(hub):
    c,path,owner,other=hub; g=make_collection(c,play_status='backlog'); cid=g['id']; url=f'/gaming/collection/{cid}/sessions'
    data={'intent_id':'a'*32,'played_on':'2026-01-01','minutes':35}
    first=c.post(url,json=data); assert first.status_code==200,first.text
    v=c.get('/get_collection').json()[0]['version']
    # New login/client stream after an unobserved success.
    c.headers.update(auth(login(c)))
    retry=c.post(url,json=data); assert retry.json()==first.json()
    col=c.get('/get_collection').json()[0]; assert col['played_minutes']==35 and col['version']==v
    assert c.post(url,json={**data,'minutes':36}).status_code==409
    assert c.post(url,json={k:v for k,v in data.items() if k!='intent_id'}).status_code==422
    assert c.post(url,json=data,headers=auth(other)).status_code==404
    second=c.post(url,json={**data,'intent_id':'b'*32}); assert second.status_code==200 and second.json()['id']!=first.json()['id']
    assert c.get('/get_collection').json()[0]['played_minutes']==70
    assert c.delete('/gaming/sessions/'+str(first.json()['id'])).status_code==200
    assert c.post(url,json=data).json()==first.json()
    assert c.get('/get_collection').json()[0]['played_minutes']==35
    with sqlite3.connect(path) as db: assert db.execute('SELECT COUNT(*) FROM ph36_play_intents').fetchone()[0]==2


def test_play_retry_after_rollback(hub):
    c,path,*_=hub; cid=make_collection(c)['id']; url=f'/gaming/collection/{cid}/sessions'; data={'intent_id':'c'*32,'played_on':'2026-01-01','minutes':35}
    c.db_stub.close_after_sql='INSERT INTO ph36_play_intents'
    assert c.post(url,json=data).status_code==500
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT COUNT(*) FROM ph36_play_sessions').fetchone()[0]==0
        assert db.execute('SELECT COUNT(*) FROM ph36_play_intents').fetchone()[0]==0
    c.db_stub.close_after_sql=None
    assert c.post(url,json=data).status_code==200
    assert c.post(url,json=data).status_code==200
    assert c.get('/get_collection').json()[0]['played_minutes']==35


def test_rc2_migration_required_and_preserves_sessions(hub):
    c,path,*_=hub; cid=make_collection(c)['id']
    with sqlite3.connect(path) as db:
        db.execute('DROP TABLE ph36_play_intents')
        db.execute('INSERT INTO ph36_play_sessions(user_id,collection_id,played_on,minutes) VALUES(1,?,?,?)',(cid,'2026-01-01',21))
    assert c.get('/health/ready').status_code==503
    migrate(path); migrate(path)
    assert c.get('/health/ready').status_code==200
    assert c.get('/get_collection').json()[0]['played_minutes']==21
    with sqlite3.connect(path) as db: assert db.execute('SELECT COUNT(*) FROM ph36_play_intents').fetchone()[0]==0


def test_staging_smoke_scenario_locally(hub,monkeypatch):
    import sys
    sys.path.insert(0,str(MIGRATION.parents[1]/'tools'))
    from rc2_staging_smoke import acceptance
    c,path,owner,other=hub;enable_launch(monkeypatch)
    def req(method,path,body=None,token=None,expected=200,form=False):
        kwargs={'headers':{'Authorization':'Bearer '+token} if token else {'Authorization':''}}
        if body is not None:kwargs['data' if form else 'json']=body
        r=c.request(method,path,**kwargs)
        assert r.status_code==expected,(method,path,r.status_code,expected)
        return r.json()
    acceptance(req,[('user1','secure-test-password'),('user2','secure-test-password')])


def test_play_rejected_future_has_explicit_receipt_and_corrected_intent(hub):
    c,path,owner,other=hub; cid=make_collection(c)['id']; url=f'/gaming/collection/{cid}/sessions'
    data={'intent_id':'d'*32,'played_on':'2099-01-01','minutes':35}
    r=c.post(url,json=data)
    assert r.status_code==422
    assert r.json()['detail']=={'code':'PLAY_DATE_FUTURE','outcome':'not_written','intent_id':data['intent_id'],'message':'Sesja nie może być w przyszłości.'}
    assert c.get(url).json()==[]
    with sqlite3.connect(path) as db: assert db.execute('SELECT COUNT(*) FROM ph36_play_intents').fetchone()[0]==0
    r=c.post(url,json={**data,'intent_id':'e'*32,'played_on':'2026-01-01'})
    assert r.status_code==200
    assert len(c.get(url).json())==1
    assert c.get('/get_collection').json()[0]['played_minutes']==35
    # Receipt takes priority over a date validation after a server clock regression.
    from datetime import datetime
    from unittest.mock import patch
    class Earlier(datetime):
        @classmethod
        def now(cls,tz=None):return cls(2025,12,31,tzinfo=tz)
    with patch.object(main,'datetime',Earlier):
        retry=c.post(url,json={**data,'intent_id':'e'*32,'played_on':'2026-01-01'})
    assert retry.status_code==200 and retry.json()==r.json()
