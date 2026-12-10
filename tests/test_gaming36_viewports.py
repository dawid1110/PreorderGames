"""New 3.6 demo views, custom dashboard and light theme on CSS viewport classes."""
from pathlib import Path
helper=Path(__file__).with_name('test_browser_inline.py')
exec(compile(helper.read_text().split('with sync_playwright() as p:',1)[0],str(helper),'exec'))
MATRIX=[(320,640),(412,915),(820,1180),(1024,768),(1366,768),(1440,900),(3440,1440),(5120,1440)]
if os.getenv('PH36_GUI_WIDTHS'):
    wanted={int(x) for x in os.environ['PH36_GUI_WIDTHS'].split(',')}
    MATRIX=[v for v in MATRIX if v[0] in wanted]
OUT=ROOT/'evidence'/'gaming36';OUT.mkdir(parents=True,exist_ok=True)
def fit(page,tag):
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),tag
    assert page.locator('#view').evaluate('(e)=>e.scrollWidth<=e.clientWidth+1'),tag
    dialog=page.locator('dialog[open]')
    if dialog.count():assert dialog.evaluate('(e)=>e.scrollWidth<=e.clientWidth+1'),tag

def nav(page,label):
    if page.locator('#desktop-nav').is_visible():page.locator('#desktop-nav').get_by_role('button',name=label,exact=True).click()
    else:page.locator('#mobile-menu').click();page.locator('#extra-nav').get_by_role('button',name=label,exact=True).click()
with sync_playwright() as p:
    exe=os.getenv('PH_CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').is_file() else None)
    b=p.chromium.launch(executable_path=exe,headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);checks=0
    for w,h in MATRIX:
        c=b.new_context(service_workers='block',viewport={'width':w,'height':h},has_touch=w<1100);c.route('**/*',lambda r:r.abort());page=c.new_page();page.set_default_timeout(5000);errors=[];page.on('pageerror',lambda e:errors.append(str(e)));load_app(page,True);expect(page.locator('#app')).to_be_visible()
        for view in ['Pulpit','Moja kolekcja','Play Center','Zakupy','Ustawienia']:
            nav(page,view);fit(page,(w,view));checks+=1
            if CAPTURE and w in (412,820,1440,3440):page.screenshot(path=OUT/f'{w}-{view.replace(" ","-")}.png',animations='disabled')
        page.get_by_label('Motyw',exact=True).select_option('light');fit(page,(w,'light preferences'));checks+=1
        page.get_by_label('Pokaż Najbliższa premiera').uncheck();page.get_by_label('Rozmiar Kolekcja').select_option('wide');nav(page,'Pulpit');fit(page,(w,'custom dashboard'));expect(page.locator('.dashboard .hero')).to_be_hidden();checks+=1
        if CAPTURE and w in (412,1440,3440):page.screenshot(path=OUT/f'{w}-light-custom.png',animations='disabled')
        nav(page,'Moja kolekcja');page.get_by_label('Widok kolekcji').select_option('table');fit(page,(w,'table'));checks+=1
        page.get_by_role('button',name='Dodaj grę do kolekcji').click();fit(page,(w,'collection editor'));checks+=1;page.get_by_role('button',name='Zamknij',exact=True).click()
        nav(page,'Play Center');page.get_by_role('button',name='Zagraj / zapisz sesję').first.click();fit(page,(w,'play dialog'));checks+=1;page.get_by_role('button',name='Zamknij',exact=True).click()
        assert page.evaluate('mock.logs.length')==0;assert not errors,errors
        print(f'PASS {w}x{h}: new modules, light theme, custom grid, table, dialogs',flush=True);c.close()
    print(f'PASS {len(MATRIX)} viewports, {checks} checks');b.close()
