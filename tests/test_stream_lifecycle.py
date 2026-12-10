"""Hrana regression: normal autocommit close vs fatal transaction close."""
import sqlite3
import api_v2 as main
import gaming36 as g36
from test_preorder_https import api, add, preorders
from test_gaming36 import migrate, login


def test_readiness_with_autocommit_streams(api, monkeypatch):
    c,path,_ = api
    migrate(path)
    monkeypatch.setattr(g36, 'ENABLED', True)
    c.db_stub.close_autocommit = True
    before=len(c.db_stub.requests)
    assert c.get('/health/ready').status_code == 200
    reqs=[p for _,p in c.db_stub.requests[before:]]
    assert len(reqs)==3
    assert all(p['baton'] is None for p in reqs)


def test_login_and_read_write_with_autocommit_streams(api, monkeypatch):
    c,path,_=api
    migrate(path)
    monkeypatch.setattr(g36,'ENABLED',True)
    with sqlite3.connect(path) as db:
        db.execute('UPDATE users SET password_hash=?',(main.password_hasher.hash('secure-test-password'),))
    c.db_stub.close_autocommit=True
    data=login(c)
    c.headers['Authorization']='Bearer '+data['access_token']
    gid=add(c)
    assert preorders(c)[0]['game_id']==gid
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT COUNT(*) FROM games').fetchone()[0]==1


def test_transaction_lost_mid_write_no_reopen(api):
    c,path,_=api
    c.db_stub.close_autocommit=True
    c.db_stub.close_after_sql='INSERT INTO games'
    assert c.post('/add',json={'title':'No partial write','platform':'PC','offers':[{'store_name':'Shop','price':10}]}).status_code==500
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT COUNT(*) FROM games').fetchone()[0]==0
        assert db.execute('SELECT COUNT(*) FROM store_offers').fetchone()[0]==0
    sql=[p['requests'][0]['stmt']['sql'] for _,p in c.db_stub.requests if p['requests'][0]['type']=='execute']
    assert sql[-1].lstrip().startswith('INSERT INTO games')


def test_rollback_with_autocommit_streams(api):
    c,path,_=api
    c.db_stub.close_autocommit=True
    r=c.post('/add',json={'title':'Rollback','platform':'PC','offers':[{'store_name':'FAIL_DB','price':10}]})
    assert r.status_code==500
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT COUNT(*) FROM games').fetchone()[0]==0
        assert db.execute('SELECT COUNT(*) FROM store_offers').fetchone()[0]==0
    sql=[p['requests'][0]['stmt']['sql'] for _,p in c.db_stub.requests if p['requests'][0]['type']=='execute']
    assert sql[-1]=='ROLLBACK'
    assert c.get('/health/ready').status_code==200
