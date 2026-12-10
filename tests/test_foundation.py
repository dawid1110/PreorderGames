"""DEV 1: non-destructive bootstrap and health checks (mock Turso only)."""
import asyncio
import hashlib
import sqlite3
from pathlib import Path

import pytest
import api_v2 as main
import public_launch as launch
from tools.init_reference_db import initialize
from test_preorder_https import api


def test_fresh_reference_database(tmp_path):
    path = tmp_path / 'new.sqlite'
    initialize(path)
    with sqlite3.connect(path) as db:
        names = {r[0] for r in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
        assert names - {'sqlite_sequence'} == {'users', 'games', 'store_offers', 'collections',
            'weekly_summary_runs', 'public_activity', 'public_feedback', 'public_terms_acceptance', 'public_retired_users'}
        assert db.execute('PRAGMA quick_check').fetchall() == [('ok',)]
        assert db.execute('SELECT COUNT(*) FROM users').fetchone() == (0,)
        indexes = {r[0] for r in db.execute("SELECT name FROM sqlite_schema WHERE type='index'")}
        assert {'games_user_id', 'store_offers_game_id', 'collections_user_date'} <= indexes


def test_reference_refuses_existing_file(tmp_path):
    path = tmp_path / 'existing.sqlite'
    initialize(path)
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO users VALUES (1, 'saved', 'fake-hash')")
    before = hashlib.sha256(path.read_bytes()).digest()
    with pytest.raises(FileExistsError):
        initialize(path)
    assert hashlib.sha256(path.read_bytes()).digest() == before


def test_reference_refuses_symlink(tmp_path):
    original = tmp_path / 'original.sqlite'
    initialize(original)
    alias = tmp_path / 'alias.sqlite'
    alias.symlink_to(original)
    with pytest.raises(FileExistsError):
        initialize(alias)
    assert alias.is_symlink()


def test_liveness_backward_compatible_and_no_db_request(api):
    client, _, _ = api
    client.headers.pop('Authorization')
    before = len(client.db_stub.requests)
    assert client.get('/ping').json() == {'status': 'ok', 'message': 'Preorder API is running!'}
    r = client.get('/health/live')
    assert r.status_code == 200 and r.json() == {'status': 'ok'}
    assert r.headers['Cache-Control'] == 'no-store'
    assert len(client.db_stub.requests) == before


def test_readiness_healthy_read_only(api):
    client, _, _ = api
    client.headers.pop('Authorization')
    r = client.get('/health/ready')
    assert r.status_code == 200 and r.json() == {'status': 'ok'}
    assert r.headers['Cache-Control'] == 'no-store'
    sql = [cmd['stmt']['sql'] for _, payload in client.db_stub.requests for cmd in payload['requests'] if cmd['type'] == 'execute']
    assert len(sql) == 1
    assert all(s.startswith('SELECT ') and s.endswith(' LIMIT 0') for s in sql)


def test_readiness_transport_failure_is_generic(api):
    client, _, _ = api
    client.db_stub.fail_next = True
    r = client.get('/health/ready')
    assert r.status_code == 503 and r.json() == {'status': 'unavailable'}
    assert r.headers['Cache-Control'] == 'no-store'
    assert client.get('/ping').status_code == 200
    assert client.get('/health/ready').status_code == 200


def test_readiness_missing_core_column(api):
    client, path, _ = api
    with sqlite3.connect(path) as db:
        db.execute('ALTER TABLE games RENAME COLUMN cover_url TO obsolete')
    assert client.get('/health/ready').status_code == 503
    assert client.get('/health/live').status_code == 200


def test_readiness_disabled_features_do_not_require_tables(api, monkeypatch):
    client, path, _ = api
    monkeypatch.setattr(main, 'CRON_SECRET', '')
    with sqlite3.connect(path) as db:
        db.execute('DROP TABLE weekly_summary_runs')
        db.execute('DROP TABLE public_feedback')
    assert client.get('/health/ready').status_code == 200
    monkeypatch.setattr(launch, 'settings', launch.LaunchSettings(enabled=True))
    assert client.get('/health/ready').status_code == 503


def test_readiness_enabled_features_and_missing_cron_table(api, monkeypatch):
    client, path, _ = api
    monkeypatch.setattr(launch, 'settings', launch.LaunchSettings(enabled=True))
    assert client.get('/health/ready').status_code == 200
    with sqlite3.connect(path) as db:
        db.execute('DROP TABLE weekly_summary_runs')
    assert client.get('/health/ready').status_code == 503


def test_readiness_timeout(api, monkeypatch):
    client, _, _ = api
    async def slow():
        await asyncio.sleep(60)
    monkeypatch.setattr(main, 'check_database_readiness', slow)
    monkeypatch.setattr(main, 'READY_TIMEOUT_SECONDS', 0.02)
    r = client.get('/health/ready')
    assert r.status_code == 503 and r.json() == {'status': 'unavailable'}


def test_no_legacy_api_in_image():
    root = Path(__file__).resolve().parents[1]
    dockerfile = (root / 'Dockerfile').read_text()
    assert 'COPY api_v2.py public_launch.py ./' in dockerfile
    assert 'COPY . .' not in dockerfile
    assert 'uvicorn api_v2:app' in dockerfile
    assert not (root / 'api.py').exists()
