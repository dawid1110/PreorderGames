"""Build only public assets; fail closed if staging endpoint is missing/unsafe."""
import os, re, shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dist-staging'
PLACEHOLDER = 'https://staging-api.invalid'
PROD = 'https://preorder-api-pdjz.onrender.com'
FILES = ('index.html','_headers','manifest.json','sw.js','icon-192.png','icon-512.png',
         'privacy.html','terms.html','recover.html','add.html','bento.html','collection.html',
         'console.html','edit.html','list.html','login.html','register.html','pwa-add.html',
         'pwa-collection.html','pwa-edit.html','pwa-index.html','pwa-list.html')

def build():
    api = os.getenv('STAGING_API_BASE','').strip()
    if not re.fullmatch(r'https://[a-z0-9][a-z0-9-]*\.onrender\.com', api) or api == PROD:
        raise SystemExit('STAGING_API_BASE must be a non-production HTTPS onrender.com origin, no slash')
    if OUT.exists(): shutil.rmtree(OUT)
    OUT.mkdir()
    for name in FILES: shutil.copy2(ROOT/name, OUT/name)
    for name in ('v3','launch'): shutil.copytree(ROOT/name, OUT/name)
    for name in ('v3/config.js','_headers'):
        p=OUT/name; s=p.read_text(encoding='utf-8')
        if PLACEHOLDER not in s: raise SystemExit(f'Missing endpoint placeholder in {name}')
        p.write_text(s.replace(PLACEHOLDER, api), encoding='utf-8')
    # Keep test URLs out of search indexes. This is not access control.
    (OUT/'robots.txt').write_text('User-agent: *\nDisallow: /\n', encoding='utf-8')
    with (OUT/'_headers').open('a', encoding='utf-8') as f: f.write('\n/*\n  X-Robots-Tag: noindex, nofollow\n')
    print(f'Staging assets prepared for {api}: {OUT.name}')

if __name__ == '__main__': build()
