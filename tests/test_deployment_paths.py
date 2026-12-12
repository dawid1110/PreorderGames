"""Verify deployed asset URLs without contacting production."""
import os
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[1]
class Assets(HTMLParser):
    def __init__(self):
        super().__init__(); self.urls=[]
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag=='script' and a.get('src'): self.urls.append(a['src'])
        if tag=='link' and a.get('rel') in ('icon','apple-touch-icon','manifest','stylesheet'): self.urls.append(a['href'])
        if tag=='img' and a.get('src'): self.urls.append(a['src'])

def test_all_app_entry_paths():
    parser=Assets(); parser.feed((ROOT/'v3/index.html').read_text())
    for path in ['/v3','/v3/','/v3/index','/v3/index.html','/v3/index.html?demo=1']:
        for url in parser.urls:
            resolved=urlsplit(urljoin('https://preorderhub.pl'+path,url))
            assert resolved.path.startswith('/v3/'),(path,url,resolved.path)
            assert (ROOT/resolved.path.lstrip('/')).is_file(),(path,url)

def test_root_is_landing_not_spa():
    html=(ROOT/'index.html').read_text()
    assert 'launch/style.css' in html and 'id="auth"' not in html
    parser=Assets(); parser.feed(html)
    for path in ['/','/index.html','/index']:
        for url in parser.urls:
            resolved=urlsplit(urljoin('https://preorderhub.pl'+path,url))
            assert (ROOT/resolved.path.lstrip('/')).is_file(),(path,url)

def test_no_nav_interception():
    for path in ['sw.js','v3/sw.js']:
        assert 'respondWith(' not in (ROOT/path).read_text()


# PH-QA-005: isolated API import and ASGI middleware; no external calls.
PROD = "https://preorderhub.pl"
STAGE = "https://preorderhub-staging.pages.dev"
WORKER = "https://preordergames.dwiad1110.workers.dev"
LOCAL = "http://localhost:5500"

def run_cors_case(code, **config):
    env = {**os.environ}
    for key in ("RENDER", "PH_ENVIRONMENT", "PH_STAGING_ORIGIN"):
        env.pop(key, None)
    env.update(config)
    return subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=env,
        capture_output=True, text=True, timeout=20,
    )

@pytest.mark.parametrize(("config", "message"), [
    ({"RENDER": "true"}, "Set PH_ENVIRONMENT"),
    ({"RENDER": "true", "PH_STAGING_ORIGIN": STAGE}, "Set PH_ENVIRONMENT"),
    ({"RENDER": "false"}, "Set PH_ENVIRONMENT"),
    ({"PH_STAGING_ORIGIN": STAGE}, "Set PH_ENVIRONMENT"),
    ({"PH_ENVIRONMENT": ""}, "Set PH_ENVIRONMENT"),
    ({"RENDER": "true", "PH_ENVIRONMENT": "prod"}, "Set PH_ENVIRONMENT"),
    ({"RENDER": "true", "PH_ENVIRONMENT": "local"}, "Set PH_ENVIRONMENT"),
    ({"PH_ENVIRONMENT": "production", "PH_STAGING_ORIGIN": STAGE}, "Remove PH_STAGING_ORIGIN"),
    ({"PH_ENVIRONMENT": "production", "PH_STAGING_ORIGIN": ""}, "Remove PH_STAGING_ORIGIN"),
    *[
        ({"RENDER": "true", "PH_ENVIRONMENT": "staging", **origin}, "PH_STAGING_ORIGIN must be")
        for origin in (
            {}, {"PH_STAGING_ORIGIN": ""}, {"PH_STAGING_ORIGIN": PROD}, {"PH_STAGING_ORIGIN": "*"},
            {"PH_STAGING_ORIGIN": STAGE + "/"}, {"PH_STAGING_ORIGIN": STAGE + "," + PROD},
            {"PH_STAGING_ORIGIN": "https://other-project.pages.dev"},
        )
    ],
])
def test_bad_configuration_refuses_api_import(config, message):
    result = run_cors_case("import api_v2", **config)
    assert result.returncode != 0
    assert f"RuntimeError: {message}" in result.stderr, result.stderr

@pytest.mark.parametrize(("mode", "allowed", "denied"), [
    ("production", PROD, (STAGE, WORKER, LOCAL, "https://www.preorderhub.pl", "null")),
    ("staging", STAGE, (PROD, WORKER, LOCAL, "https://preview.preorderhub-staging.pages.dev", "null")),
])
def test_live_middleware_emits_one_exact_origin(mode, allowed, denied):
    config = {"RENDER": "true", "PH_ENVIRONMENT": mode}
    if mode == "staging":
        config["PH_STAGING_ORIGIN"] = STAGE
    result = run_cors_case(f"""
import httpx
import asyncio
from api_v2 import app, cors_origins

async def main():
    allowed, denied = {allowed!r}, {denied!r}
    assert cors_origins() == [allowed]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://testserver') as client:
        for host in (allowed, *denied):
            for path, method, requested_headers in (
                ('/login', 'POST', 'content-type'),
                ('/account/capabilities', 'GET', 'authorization'),
            ):
                p = await client.options(path, headers={{
                    'Origin': host, 'Access-Control-Request-Method': method,
                    'Access-Control-Request-Headers': requested_headers,
                }})
                assert p.status_code == (200 if host == allowed else 400), (host, p.status_code)
                assert p.headers.get('access-control-allow-origin') == (host if host == allowed else None), host
                if host == allowed:
                    assert p.headers.get('access-control-allow-credentials') == 'true'
                    assert 'origin' in p.headers['vary'].lower()
            response = await client.get('/account/capabilities', headers={{'Origin': host}})
            assert response.status_code == 401, (host, response.status_code)
            assert response.headers.get('access-control-allow-origin') == (host if host == allowed else None), host

asyncio.run(main())
""", **config)
    assert result.returncode == 0, result.stderr

def test_local_regression_profile_unchanged():
    result = run_cors_case(f"from api_v2 import cors_origins; assert cors_origins() == {[WORKER, LOCAL, PROD]!r}")
    assert result.returncode == 0, result.stderr

if __name__=='__main__':
    test_all_app_entry_paths();test_root_is_landing_not_spa();test_no_nav_interception()
    print('PASS: assets on five v3 URL variants; root landing assets; both workers bypass navigation')
