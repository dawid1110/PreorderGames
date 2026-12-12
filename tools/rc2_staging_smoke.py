"""Controlled acceptance against the staging API only. No account deletion or production access.
Creates named synthetic QA records. Does not print credentials, tokens or response bodies.
"""
import getpass
import json
import re
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

BASE = 'https://preorder-api-staging.onrender.com'
ORIGIN = 'https://preorderhub-staging.pages.dev'


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


opener = urllib.request.build_opener(NoRedirect())


def request(method, path, body=None, token=None, expected=200, form=False):
    headers = {'Accept': 'application/json', 'Origin': ORIGIN}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    data = None
    if body is not None:
        data = (urllib.parse.urlencode(body) if form else json.dumps(body)).encode()
        headers['Content-Type'] = 'application/x-www-form-urlencoded' if form else 'application/json'
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with opener.open(req, timeout=90) as r:
            status, raw, response_headers = r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        status, raw, response_headers = e.code, e.read(), e.headers
    if response_headers.get('Access-Control-Allow-Origin') != ORIGIN:
        raise RuntimeError(f'{method} {path}: CORS origin mismatch')
    if status != expected:
        raise RuntimeError(f'{method} {path}: HTTP {status}, expected {expected}')
    return json.loads(raw) if raw else None


def check(ok, label):
    if not ok:
        raise RuntimeError(label)
    print('PASS:', label, flush=True)


def acceptance(req, users):
    check(req('GET', '/health/live')['status'] == 'ok', 'liveness')
    check(req('GET', '/health/ready')['status'] == 'ok', 'readiness')
    a, b = [req('POST', '/login', {'username': u, 'password': p}, form=True) for u, p in users]
    ta, tb = a['access_token'], b['access_token']
    check(a['user_id'] != b['user_id'], 'two separate QA accounts')
    check(all(req('GET', '/account/capabilities', token=t).get('release') == '3.6.0-rc.2' for t in (ta, tb)), 'RC2 capability')
    title = 'PH-QA-RC2-' + secrets.token_hex(6)
    print('QA record:', title, flush=True)
    req('POST', '/add', {'title': title, 'platform': 'PC', 'offers': [{'store_name': 'QA shop', 'price': '35.00'}]}, token=ta)
    g = next(g for g in req('GET', '/get_preorders', token=ta) if g['title'] == title)
    gid, v = g['game_id'], g['version']
    req('PUT', '/edit', {'game_id': gid, 'version': v, 'title': title}, token=tb, expected=404)
    req('PUT', '/edit', {'game_id': gid, 'version': v, 'status': 'ordered'}, token=ta)
    req('PUT', '/edit', {'game_id': gid, 'version': v, 'status': 'shipped'}, token=ta, expected=409)
    check(not any(g['title'] == title for g in req('GET', '/get_preorders', token=tb)), 'isolation and stale version rejected')
    g = next(g for g in req('GET', '/get_preorders', token=ta) if g['title'] == title)
    cid = req('POST', '/move_to_collection', {'game_id': gid, 'version': g['version'], 'purchase': {'amount': '35.00', 'store_name': 'QA shop'}}, token=ta)['id']
    purchase = next(p for p in req('GET', '/gaming/purchases', token=ta) if p['collection_id'] == cid)
    check(purchase['amount_cents'] == 3500 and len(purchase['source_offers']) == 1, 'purchase and offer preserved')
    url = f'/gaming/collection/{cid}/sessions'
    rejected = {'intent_id': secrets.token_hex(16), 'played_on': '2099-01-01', 'minutes': 35}
    result = req('POST', url, rejected, token=ta, expected=422)
    detail = result.get('detail', {})
    check(detail.get('code') == 'PLAY_DATE_FUTURE' and detail.get('outcome') == 'not_written' and detail.get('intent_id') == rejected['intent_id'], 'explicit pre-write rejection')
    check(req('GET', url, token=ta) == [] and next(g for g in req('GET', '/get_collection', token=ta) if g['id'] == cid)['played_minutes'] == 0, 'rejection leaves zero sessions and minutes')
    body = {'intent_id': secrets.token_hex(16), 'played_on': datetime.now(ZoneInfo('Europe/Warsaw')).date().isoformat(), 'minutes': 35}
    first = req('POST', url, body, token=ta)
    check(len(req('GET', url, token=ta)) == 1 and next(g for g in req('GET', '/get_collection', token=ta) if g['id'] == cid)['played_minutes'] == 35, 'corrected intent: one session, 35 minutes')
    check(req('POST', url, body, token=ta) == first, 'same intent returns same receipt')
    req('POST', url, body, token=tb, expected=404)
    req('POST', url, {**body, 'minutes': 36}, token=ta, expected=409)
    col = next(g for g in req('GET', '/get_collection', token=ta) if g['id'] == cid)
    check(col['played_minutes'] == 35, 'no duplicate minutes')
    second = req('POST', url, {**body, 'intent_id': secrets.token_hex(16)}, token=ta)
    check(second['id'] != first['id'] and next(g for g in req('GET', '/get_collection', token=ta) if g['id'] == cid)['played_minutes'] == 70, 'distinct intents accepted')
    export = req('GET', '/account/export', token=ta)
    check(any(p['collection_id'] == cid and p['amount_cents'] == 3500 for p in export['purchases']) and len([s for s in export['play_sessions'] if s['collection_id'] == cid]) == 2, 'export')
    for t in (ta, tb):
        req('POST', '/session/logout', token=t)
        req('GET', '/get_collection', token=t, expected=401)
    print('PASS: logout/revocation. QA records intentionally retained for evidence.')


if __name__ == '__main__':
    print('Only run on isolated staging with two dedicated synthetic accounts. No production credentials.')
    if input('Confirm checked separate Turso and deployed RC2 (type STAGING): ') != 'STAGING':
        sys.exit('Cancelled')
    users = []
    for label in ('A', 'B'):
        name = input(f'QA {label} username (prefix qa_): ').strip()
        if not re.fullmatch(r'qa_[A-Za-z0-9_-]{1,37}', name) or any(name == n for n, _ in users):
            sys.exit('Need two different qa_ accounts')
        users.append((name, getpass.getpass(f'QA {label} password: ')))
    try:
        acceptance(request, users)
    except Exception as e:
        print('HOLD: smoke failed or blocked:', type(e).__name__, str(e) if isinstance(e, RuntimeError) else 'see local diagnostics without secrets')
        sys.exit(1)
