"""Offline Chromium viewport matrix. No production calls or real service worker.
Run: python tests/test_adaptive_gui.py [--capture]
"""
from pathlib import Path
# Reuse the existing mock and asset loader without executing its separate test suite.
# The helper definitions precede the first browser context.
helper=Path(__file__).with_name('test_browser_inline.py')
exec(compile(helper.read_text().split('with sync_playwright() as p:',1)[0],str(helper),'exec'))
MATRIX=[(320,640),(360,800),(412,915),(600,900),(767,800),(768,1024),(820,1180),(1024,768),(1280,800),(1366,768),(1440,900),(1920,1080),(2560,1440),(3440,1440),(3840,2160),(5120,1440),(915,412)]
if os.getenv('PH_GUI_WIDTHS'):
    wanted={int(x) for x in os.environ['PH_GUI_WIDTHS'].split(',')}
    MATRIX=[pair for pair in MATRIX if pair[0] in wanted]
VIEWS=['Pulpit','Preordery','Kalendarz','Budżet','Moja kolekcja','Ustawienia']
OUT=ROOT/'evidence'/'adaptive-gui'
OUT.mkdir(parents=True,exist_ok=True)
def fit(page,tag):
    info=page.evaluate('''() => ({width:innerWidth, scroll:document.documentElement.scrollWidth, bad:[...document.querySelectorAll('#view *')].filter(e=>e.getBoundingClientRect().right>innerWidth+2&&e.getBoundingClientRect().width>0).slice(0,5).map(e=>[e.className,e.getBoundingClientRect().right])})''')
    assert info['scroll']<=info['width']+1,(tag,info)
    assert not info['bad'],(tag,info)
def navigate(page,label):
    if page.locator('#desktop-nav').is_visible():page.locator('#desktop-nav').get_by_role('button',name=label,exact=True).click()
    else:
        page.locator('#mobile-menu').click()
        page.locator('#extra-nav').get_by_role('button',name=label,exact=True).click()
with sync_playwright() as p:
    executable=os.getenv('PH_CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').is_file() else None)
    browser=p.chromium.launch(executable_path=executable,headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
    failures=[]; total=0
    for w,h in MATRIX:
        context=browser.new_context(service_workers='block',viewport={'width':w,'height':h},has_touch=w<1100,is_mobile=False)
        context.route('**/*',lambda r:r.abort())
        page=context.new_page();page.set_default_timeout(4000);page.on('pageerror',lambda e:failures.append(str(e)))
        load_app(page,True);expect(page.locator('#app')).to_be_visible()
        assert page.locator('#mobile-nav').is_visible()==(w<768),(w,'mobile nav')
        assert page.locator('#desktop-nav').is_visible()==(w>=768),(w,'desktop nav')
        for view in VIEWS:
            if view!='Pulpit':navigate(page,view)
            fit(page,(w,h,view));total+=1
            if CAPTURE and view=='Pulpit' and w in [412,820,1440,3440]:page.screenshot(path=OUT/f'dashboard-{w}.png',animations='disabled')
        navigate(page,'Preordery');page.get_by_role('button',name='Widok kafelków').click();fit(page,(w,h,'grid'));total+=1
        # Open detail and editor, verify focus, then save an in-memory demo game.
        page.get_by_role('button',name='Szczegóły',exact=True).first.click();expect(page.locator('#details')).to_be_visible();page.locator('#details-close').click()
        if w<681:page.locator('#mobile-nav .add-mobile').click()
        else:page.locator('#add').click()
        expect(page.locator('#editor')).to_be_visible();page.locator('#game-title').fill('Test adaptive GUI');page.locator('#add-offer').click()
        assert page.locator('#editor').evaluate('(e)=>e.scrollWidth<=e.clientWidth+1'),(w,'editor overflow')
        if CAPTURE and w==412:page.screenshot(path=OUT/'editor-412.png',animations='disabled')
        page.locator('[data-field=store_name]').fill('Test sklep');page.locator('[data-field=price]').fill('199.99');page.locator('#game-save').click();expect(page.locator('#editor')).to_be_hidden();expect(page.get_by_text('Test adaptive GUI',exact=True)).to_be_visible();assert page.evaluate('mock.logs.length')==0
        navigate(page,'Pulpit');page.set_viewport_size({'width':412 if w>=768 else 1440,'height':900});fit(page,(w,'resize'));total+=1
        assert not failures,failures
        print(f'PASS {w}x{h}: six views, grid, details, editor, save, resize, demo isolation',flush=True)
        context.close()
    print(f'PASS {len(MATRIX)} viewport scenarios, {total} layout checks; all interaction flows passed')
    browser.close()
