"""Build the real 3.6 UI with embedded synthetic assets and no API connection."""
from pathlib import Path
import base64, json, re, sys
ROOT=Path(__file__).resolve().parents[1]; V3=ROOT/'v3'
assets={str(p.relative_to(V3)):'data:image/'+('webp' if p.suffix=='.webp' else 'png')+';base64,'+base64.b64encode(p.read_bytes()).decode() for p in (V3/'assets').iterdir() if p.is_file()}
html=(V3/'index.html').read_text();html=re.sub(r'<link[^>]+>','',html);html=re.sub(r'<script defer src="[^"]+"></script>','',html);html=html.replace('<html lang="pl">','<html lang="pl" data-demo="true">').replace('Przejdź do aplikacji</a>','Resetuj demo</a>').replace('href="?">Resetuj demo','href="">Resetuj demo')
css=(V3/'style.css').read_text().replace('assets/crimson-hero.webp',assets['assets/crimson-hero.webp'])
config=(V3/'config.js').read_text().replace('https://preorder-api-pdjz.onrender.com','https://demo.invalid')
js=(V3/'app.js').read_text().replace("const demo=new URLSearchParams(location.search).get('demo')==='1';","const demo=true;").replace('return "/v3/"+value;try{const u=new URL(value);','return window.testAssets[value]||null;try{const u=new URL(value);')
script='window.PREORDER_DEMO=true;window.testAssets='+json.dumps(assets)+';\n'+config+'\n'+(V3/'pwa.js').read_text()+'\n'+js
html=html.replace('</head>','<style>'+css+'</style></head>').replace('</body>','<script>'+script+'</script></body>')
Path(sys.argv[1]).write_text(html,encoding='utf-8')
