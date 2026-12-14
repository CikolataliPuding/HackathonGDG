"""Ön izlemenin tek dosyalık çevrimdışı dışa aktarımı (Codex). Uzun satırlar bilinçli: dosya yolları ve HTML."""
# ruff: noqa: E501
from pathlib import Path
import json
web=Path(__file__).resolve().parents[1]
def read(p):
    return (web/p).read_text(encoding='utf8')
def inline(js):
    return '<script>'+js.replace('</script',r'<\/script')+'</script>'
html=read('gorsel/preview.html')
for css in ['stil.css','vendor/maplibre-gl.css']:
    html=html.replace(f'<link rel="stylesheet" href="/{css}">','<style>'+read(css)+'</style>')
html=html.replace('<script src="/vendor/maplibre-gl.js"></script>',inline(read('vendor/maplibre-gl.js')))
html=html.replace('<script src="/gorsel/terrain.js"></script>',inline(read('gorsel/terrain.js')))
js=read('harita.js')
js=js[:js.index('const kok =')]+js[js.index('function ucur'):]
html=html.replace('<script src="/harita.js"></script>','<style>'+read('gorsel.css')+'</style>'+inline(read('vendor/gsap.min.js'))+inline(js))
data=[json.loads((web.parents[1]/'data/mock'/file).read_bytes()) for file in ['harita.geojson','binalar.json','mahalleler.json','merkezler.json','merkez_doluluk.json','atamalar.json']]
html=html[:html.index('await Promise.all')]+json.dumps(data).replace('<',r'\u003c')+html[html.index(';\n let open=true, terrain;'):]
html=html.replace('/gorsel/video/','ayaz-video.html')
(web/'gorsel/ayaz.html').write_text(html,encoding='utf8')
(web/'gorsel/arazi.html').write_text(html.replace("location.hash==='#arazi'", "(!location.hash || location.hash==='#arazi')"),encoding='utf8')
video=read('gorsel/video/index.html').replace('<script src="dist/player.js"></script>',inline(read('gorsel/video/dist/player.js')))
(web/'gorsel/ayaz-video.html').write_text(video,encoding='utf8')
