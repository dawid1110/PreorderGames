"""Chromium with routed HTTPS assets + actual FastAPI test client and simulated Turso.
No external HTTP requests; every browser request is intercepted or aborted.
Run separately: python -m pytest -q tests/test_gaming36_browser.py
"""
from pathlib import Path
import mimetypes, os, re, json, sqlite3, time, base64
from urllib.parse import urlsplit
import pytest
from playwright.sync_api import sync_playwright, expect, Error as PlaywrightError
import jwt
import api_v2 as main
from test_gaming36 import hub, api, auth, login, make_game, make_collection

ROOT=Path(__file__).resolve().parents[1]
SITE='https://preorderhub.pl'
API='https://staging-api.invalid'
CSP=next(line.strip().split(': ',1)[1] for line in (ROOT/'_headers').read_text().splitlines() if 'Content-Security-Policy:' in line)

@pytest.fixture(params=["inline","https"] if os.getenv("PH36_TEST_ROUTED_HTTPS")=="1" else ["inline"])
def routed(hub,request):
    client,path,owner,other=hub
    errors=[]; requestlog=[]; drop_play=[False]; ambiguous_play=[False]
    with sync_playwright() as p:
        exe=os.getenv('PH_CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').is_file() else None)
        browser=p.chromium.launch(executable_path=exe,headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
        context=browser.new_context(service_workers='block',viewport={'width':1440,'height':1000},accept_downloads=True)
        def route(r):
            req=r.request; url=urlsplit(req.url); origin=f'{url.scheme}://{url.netloc}'
            if origin==SITE:
                relative=url.path.lstrip('/') or 'index.html'
                if relative in ['v3','v3/']:relative='v3/index.html'
                file=ROOT/relative
                if not file.resolve().is_relative_to(ROOT.resolve()) or not file.is_file():r.fulfill(status=404,body='not found');return
                headers={'Content-Type':mimetypes.guess_type(file.name)[0] or 'application/octet-stream','Cache-Control':'no-store','Content-Security-Policy':CSP,'X-Content-Type-Options':'nosniff'}
                r.fulfill(status=200,headers=headers,body=file.read_bytes());return
            if origin==API:
                headers={k:v for k,v in req.headers.items() if k.lower() in ('authorization','content-type','accept','origin','access-control-request-method','access-control-request-headers')}
                headers.setdefault('authorization','')
                target=url.path+('?' + url.query if url.query else '')
                requestlog.append((req.method,url.path))
                response=client.request(req.method,target,headers=headers,content=req.post_data_buffer)
                if drop_play[0] and req.method=='POST' and url.path.endswith('/sessions') and response.status_code==200:
                    drop_play[0]=False; r.abort();return
                if ambiguous_play[0] and req.method=='POST' and url.path.endswith('/sessions') and response.status_code==200:
                    ambiguous_play[0]=False; r.fulfill(status=422,headers={'Access-Control-Allow-Origin':SITE,'Content-Type':'application/json'},body=json.dumps({'detail':'Unclassified 422'}));return
                out={k:v for k,v in response.headers.items() if k.lower() not in ('content-length','transfer-encoding','connection')}
                r.fulfill(status=response.status_code,headers=out,body=response.content);return
            r.abort()
        context.route('**/*',route)
        page=context.new_page();page.set_default_timeout(10000);page.on('pageerror',lambda e:errors.append(str(e)))
        page._ph36_transport=request.param
        page._drop_play=drop_play
        page._ambiguous_play=ambiguous_play
        if request.param=="inline":
            def bridge(source, payload):
                url=urlsplit(payload["url"]); target=url.path+("?"+url.query if url.query else "")
                if f"{url.scheme}://{url.netloc}"!=API: return {"status":403,"data":{"detail":"Blocked test destination"}}
                headers=payload.get("headers",{});headers.setdefault("Authorization", "")
                requestlog.append((payload["method"],url.path))
                response=client.request(payload["method"],target,headers=headers,content=payload.get("body"))
                if drop_play[0] and payload["method"]=="POST" and url.path.endswith("/sessions") and response.status_code==200:
                    drop_play[0]=False;return {"status":503,"data":{"detail":"Simulated lost success response"}}
                if ambiguous_play[0] and payload["method"]=="POST" and url.path.endswith("/sessions") and response.status_code==200:
                    ambiguous_play[0]=False;return {"status":422,"data":{"detail":"Unclassified 422"}}
                return {"status":response.status_code,"data":response.json()}
            page.expose_binding("__ph36_api",bridge)
        page.add_init_script("window.cspViolations=[];document.addEventListener('securitypolicyviolation',e=>cspViolations.push(e.violatedDirective));")
        yield client,path,owner,other,page,requestlog,errors
        context.close();browser.close()

def nav(page,label):
    if page.locator('#desktop-nav').is_visible():page.locator('#desktop-nav').get_by_role('button',name=label,exact=True).click()
    else:
        page.locator('#mobile-menu').click();page.locator('#extra-nav').get_by_role('button',name=label,exact=True).click()

def wait_ready(page):
    expect(page.locator('#connection-text')).to_have_text('Połączono z API')
    expect(page.locator('#refresh')).to_be_enabled()

def load_page(page,reload=False):
    if page._ph36_transport=='https':
        if reload: page.reload()
        else: page.goto(SITE+'/v3/')
        return
    html=(ROOT/'v3/index.html').read_text();html=re.sub(r'<link[^>]+>','',html);html=re.sub(r'<script defer src="[^"]+"></script>','',html)
    assets={str(p.relative_to(ROOT/'v3')):'data:image/'+('webp' if p.suffix=='.webp' else 'png')+';base64,'+base64.b64encode(p.read_bytes()).decode() for p in (ROOT/'v3/assets').iterdir() if p.is_file()}
    css=(ROOT/'v3/style.css').read_text().replace('assets/crimson-hero.webp',assets['assets/crimson-hero.webp'])
    # Synthetic storage is explicit: restricted Chromium cannot navigate to HTTP(S) pages.
    bootstrap="""window.testLocal=window.testLocal||{};window.testTab=window.testTab||{};for(const [name,store] of [['localStorage',testLocal],['sessionStorage',testTab]])Object.defineProperty(window,name,{configurable:true,value:{getItem:k=>store[k]??null,setItem:(k,v)=>store[k]=String(v),removeItem:k=>delete store[k]}});window.fetch=async(url,o)=>{const x=await __ph36_api({url,method:o.method,headers:o.headers,body:o.body instanceof URLSearchParams?o.body.toString():o.body??null});return {ok:x.status>=200&&x.status<300,status:x.status,json:async()=>x.data};};"""
    js=(ROOT/'v3/app.js').read_text().replace('return "/v3/"+value;try{const u=new URL(value);','return window.testAssets[value]||value;try{const u=new URL(value);')
    html=html.replace('</head>','<style>'+css+'</style></head>').replace('</body>','<script>'+bootstrap+'\nwindow.testAssets='+json.dumps(assets)+';\n'+(ROOT/'v3/config.js').read_text()+'\n'+(ROOT/'v3/pwa.js').read_text()+'\n'+js+'</script></body>')
    page.set_content(html)

def browser_login(page):
    load_page(page);expect(page.locator('#auth')).to_be_visible()
    page.locator('#auth-username').fill('user1');page.locator('#auth-password').fill('secure-test-password');page.locator('#auth-submit').click();expect(page.locator('#app')).to_be_visible();wait_ready(page)

def test_browser_real_api_csp_and_sessions(routed):
    client,path,owner,other,page,logs,errors=routed
    browser_login(page)
    assert page.evaluate("localStorage.getItem('access_token')") is None
    assert page.evaluate("!!sessionStorage.getItem('ph36_refresh')")
    if page._ph36_transport=='https':
        assert page.evaluate('cspViolations')==[]
        page.evaluate("()=>{const s=document.createElement('script');s.textContent='window.testInlineRan=true';document.body.append(s)}")
        assert not page.evaluate('!!window.testInlineRan')
        assert any('script-src' in v for v in page.evaluate('cspViolations'))
    original_refresh=page.evaluate("sessionStorage.getItem('ph36_refresh')")
    original_access=page.evaluate("sessionStorage.getItem('ph36_access')")
    claims=jwt.decode(original_access,main.SECRET_KEY,algorithms=['HS256']);claims['iat']=int(time.time())-1200;claims['exp']=int(time.time())-60
    expired=jwt.encode(claims,main.SECRET_KEY,algorithm='HS256')
    page.evaluate("t=>sessionStorage.setItem('ph36_access',t)",expired);load_page(page,reload=True);wait_ready(page)
    assert page.evaluate("sessionStorage.getItem('ph36_refresh')")!=original_refresh
    assert len([x for x in logs if x==('POST','/session/refresh')])==1
    current_access=page.evaluate("sessionStorage.getItem('ph36_access')")
    page.locator('#logout').click();expect(page.locator('#auth')).to_be_visible()
    assert page.evaluate("sessionStorage.getItem('ph36_access')") is None
    assert client.get('/get_collection',headers={'Authorization':'Bearer '+current_access}).status_code==401
    assert not errors,errors

def test_browser_new_features_real_api(routed):
    client,path,owner,other,page,logs,errors=routed
    g=make_game(client,'Test preorder 36');browser_login(page)
    nav(page,'Preordery');page.get_by_role('button',name='Szczegóły: Test preorder 36').click();expect(page.locator('#details')).to_be_visible()
    page.get_by_role('button',name='Edytuj',exact=True).click();page.locator('#hub-order-status').select_option('shipped');page.locator('#hub-delivery-date').fill('2027-01-08');page.locator('#game-save').click();expect(page.locator('#editor')).to_be_hidden();wait_ready(page)
    expect(page.locator('.order-tag').get_by_text('Wysłany',exact=True)).to_be_visible()
    page.get_by_role('button',name='Szczegóły: Test preorder 36').click();page.get_by_role('button',name='Do kolekcji').click();dialog=page.get_by_role('dialog',name='Przenieś do kolekcji');expect(dialog).to_be_visible();dialog.locator('[name=store_name]').fill('Shop B');dialog.locator('[name=amount]').fill('199.99');dialog.locator('[name=purchased_on]').fill('2026-01-01');dialog.get_by_role('button',name='Przenieś i zapisz').click();expect(dialog).to_have_count(0);wait_ready(page)
    nav(page,'Zakupy');expect(page.locator('#view').get_by_text('Test preorder 36',exact=True)).to_be_visible();expect(page.get_by_text(re.compile('199,99')).first).to_be_visible();page.get_by_role('button',name='Szczegóły',exact=True).click();expect(page.locator('.hub-dialog').get_by_text(re.compile('Shop A.*230,99')).first).to_be_visible();page.get_by_role('button',name='Zamknij',exact=True).click()
    nav(page,'Moja kolekcja');page.get_by_role('button',name='Dodaj grę do kolekcji').click();dialog=page.get_by_role('dialog',name='Dodaj do kolekcji');dialog.locator('[name=title]').fill('Test collection 36');dialog.locator('[name=platform]').fill('NS2');dialog.locator('[name=format]').select_option('physical');dialog.locator('[name=box_location]').fill('Szuflada 1');dialog.locator('[name=cartridge_location]').fill('Etui A / 4');dialog.locator('[name=genre]').fill('RPG');dialog.locator('[name=offline]').select_option('1');dialog.locator('[name=session_minutes]').fill('20');dialog.get_by_role('button',name='Dodaj grę',exact=True).click();expect(dialog).to_have_count(0);wait_ready(page)
    page.get_by_label('Widok kolekcji').select_option('list');expect(page.get_by_text('Pudełko: Szuflada 1')).to_be_visible();page.get_by_label('Widok kolekcji').select_option('table');expect(page.get_by_role('table')).to_be_visible();page.get_by_label('Widok kolekcji').select_option('grid')
    nav(page,'Play Center');page.get_by_label('Platforma Smart Play').select_option('NS2');page.get_by_text('Tylko potwierdzony offline').click();expect(page.get_by_role('button',name='Zagraj / zapisz sesję')).to_have_count(1);page.get_by_role('button',name='Zagraj / zapisz sesję').click();dialog=page.get_by_role('dialog',name=re.compile('Sesja grania'));dialog.locator('[name=minutes]').fill('25');dialog.get_by_role('button',name='Zapisz sesję').click();expect(dialog).to_have_count(0);wait_ready(page)
    assert client.get('/get_collection',headers=auth(owner)).json()[0]['played_minutes']==25
    nav(page,'Ustawienia');page.get_by_label('Motyw',exact=True).select_option('light');assert page.locator('html').get_attribute('data-theme')=='light';page.get_by_label('Pokaż Najbliższa premiera').uncheck();page.get_by_label('Przesuń wyżej Kolekcja').click();page.get_by_label('Rozmiar Kolekcja').select_option('wide');nav(page,'Pulpit');expect(page.locator('.dashboard')).to_have_class(re.compile('custom-dashboard'));expect(page.locator('.dashboard .hero')).to_be_hidden();load_page(page,reload=True);wait_ready(page);expect(page.locator('.dashboard .hero')).to_be_hidden();assert page.locator('html').get_attribute('data-theme')=='light'
    page.set_viewport_size({'width':412,'height':915});expect(page.locator('.dashboard .hero')).to_be_visible();assert page.locator('html').get_attribute('data-theme')=='dark';page.set_viewport_size({'width':1440,'height':1000});expect(page.locator('.dashboard .hero')).to_be_hidden()
    nav(page,'Moja kolekcja');page.get_by_role('button',name='Import / eksport JSON').click();dialog=page.get_by_role('dialog',name='Import / eksport kolekcji');dialog.get_by_label('Lub wklej JSON').fill('{"games":[{"title":"Imported UI","platform":"PC","format":"digital"}]}');dialog.get_by_role('button',name='Importuj kolekcję').click();expect(dialog).to_have_count(0);wait_ready(page);expect(page.get_by_text('Imported UI',exact=True)).to_be_visible()
    assert not errors,errors


def test_browser_play_retry_after_lost_success_and_reload(routed):
    client,path,owner,other,page,logs,errors=routed
    make_collection(client, title='Retry game')
    browser_login(page);nav(page,'Play Center')
    page.get_by_role('button',name='Zagraj / zapisz sesję').first.click()
    dialog=page.get_by_role('dialog',name=re.compile('Sesja grania'))
    dialog.locator('[name=minutes]').fill('35')
    page._drop_play[0]=True
    dialog.get_by_role('button',name='Zapisz sesję').click()
    expect(dialog.get_by_text(re.compile('Nie potwierdzono sesji'))).to_be_visible()
    assert client.get('/get_collection',headers=auth(owner)).json()[0]['played_minutes']==35
    load_page(page,reload=True);wait_ready(page);nav(page,'Play Center')
    page.get_by_role('button',name='Zagraj / zapisz sesję').first.click()
    dialog=page.get_by_role('dialog',name=re.compile('Sesja grania'))
    expect(dialog.locator('[name=minutes]')).to_have_value('35')
    dialog.get_by_role('button',name='Uzgodnij / ponów zapis').click()
    expect(dialog).to_have_count(0);wait_ready(page)
    assert client.get('/get_collection',headers=auth(owner)).json()[0]['played_minutes']==35
    page.get_by_role('button',name='Zagraj / zapisz sesję').first.click()
    dialog=page.get_by_role('dialog',name=re.compile('Sesja grania'));dialog.locator('[name=minutes]').fill('35')
    dialog.get_by_role('button',name='Zapisz sesję').click();expect(dialog).to_have_count(0);wait_ready(page)
    assert client.get('/get_collection',headers=auth(owner)).json()[0]['played_minutes']==70
    assert not errors,errors


@pytest.mark.parametrize("reopen",[False,True],ids=["same-form","reopen"] )
def test_browser_play_rejected_can_correct_or_cancel(routed,reopen):
    from datetime import datetime, timedelta, timezone
    client,path,owner,other,page,logs,errors=routed
    game=make_collection(client,title='Rejected game');url=f"/gaming/collection/{game['id']}/sessions"
    browser_login(page);nav(page,'Play Center')
    # Use a future browser clock, never change the server clock.
    now=datetime.now(timezone.utc)
    page.clock.set_fixed_time(now+timedelta(days=2))
    def open_session():
        page.get_by_role('button',name='Zagraj / zapisz sesję').first.click()
        return page.get_by_role('dialog',name=re.compile('Sesja grania'))
    def reject(dialog):
        dialog.locator('[name=minutes]').fill('35')
        dialog.get_by_role('button',name='Zapisz sesję').click()
        expect(dialog.get_by_text(re.compile('Sesja nie została zapisana'))).to_be_visible()
        expect(dialog.locator('[name=played_on]')).to_be_editable()
        expect(dialog.locator('[name=minutes]')).to_be_editable()
        assert client.get(url,headers=auth(owner)).json()==[]
        assert client.get('/get_collection',headers=auth(owner)).json()[0]['played_minutes']==0
        with sqlite3.connect(path) as db: assert db.execute('SELECT COUNT(*) FROM ph36_play_intents').fetchone()[0]==0
    dialog=open_session();reject(dialog)
    dialog.get_by_role('button',name='Anuluj sesję').click();expect(dialog).to_have_count(0)
    dialog=open_session();reject(dialog)
    page.clock.set_fixed_time(now)
    if reopen:
        load_page(page,reload=True);wait_ready(page);nav(page,'Play Center')
        dialog=open_session()
    expect(dialog.locator('[name=played_on]')).to_be_editable()
    dialog.locator('[name=played_on]').fill((now-timedelta(days=1)).date().isoformat())
    dialog.locator('[name=minutes]').fill('35')
    dialog.get_by_role('button',name='Zapisz sesję').click();expect(dialog).to_have_count(0);wait_ready(page)
    assert len(client.get(url,headers=auth(owner)).json())==1
    assert client.get('/get_collection',headers=auth(owner)).json()[0]['played_minutes']==35
    assert not errors,errors


def test_browser_unclassified_422_preserves_intent_after_commit(routed):
    client,path,owner,other,page,logs,errors=routed
    game=make_collection(client,title='Ambiguous rejection');url=f"/gaming/collection/{game['id']}/sessions"
    browser_login(page);nav(page,'Play Center')
    page.get_by_role('button',name='Zagraj / zapisz sesję').first.click()
    dialog=page.get_by_role('dialog',name=re.compile('Sesja grania'));dialog.locator('[name=minutes]').fill('35')
    page._ambiguous_play[0]=True
    dialog.get_by_role('button',name='Zapisz sesję').click()
    expect(dialog.get_by_text(re.compile('Nie potwierdzono sesji'))).to_be_visible()
    expect(dialog.locator('[name=minutes]')).not_to_be_editable()
    assert len(client.get(url,headers=auth(owner)).json())==1
    load_page(page,reload=True);wait_ready(page);nav(page,'Play Center')
    page.get_by_role('button',name='Zagraj / zapisz sesję').first.click()
    dialog=page.get_by_role('dialog',name=re.compile('Sesja grania'));expect(dialog.locator('[name=minutes]')).not_to_be_editable()
    dialog.get_by_role('button',name='Uzgodnij / ponów zapis').click();expect(dialog).to_have_count(0);wait_ready(page)
    assert len(client.get(url,headers=auth(owner)).json())==1
    assert client.get('/get_collection',headers=auth(owner)).json()[0]['played_minutes']==35
    assert not errors,errors
