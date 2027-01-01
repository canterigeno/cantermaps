"""Solo para la rama de prueba: capturas de las tres fichas rehechas por el flujo, servidas en local."""
import functools, http.server, threading, os
from playwright.sync_api import sync_playwright

Servidor = functools.partial(http.server.SimpleHTTPRequestHandler, directory='.')
s = http.server.ThreadingHTTPServer(('127.0.0.1', 8765), Servidor)
threading.Thread(target=s.serve_forever, daemon=True).start()
os.makedirs('capturas', exist_ok=True)
FICHAS = {'arnes': 'Safety harness', 'arcteryx': 'Micon LiTRIC', 'ortovox': 'AVABAG LiTRIC (mochilas airbag de avalancha'}
with sync_playwright() as p:
    nav = p.chromium.launch()
    pg = nav.new_page(viewport={'width': 412, 'height': 915}, device_scale_factor=2, service_workers='block')
    pg.goto('http://127.0.0.1:8765/#avisos-material', wait_until='load')
    pg.wait_for_selector('.amfotos', timeout=60000)
    for nombre, texto in FICHAS.items():
        h = pg.evaluate_handle('''t => { const m = [...document.querySelectorAll('b.mod')].find(x => x.textContent.includes(t));
            let n = m; while (n && !n.querySelector('.amfotos')) n = n.parentElement; return n; }''', texto).as_element()
        assert h, 'no aparece la ficha ' + nombre
        h.scroll_into_view_if_needed()
        h.evaluate('n => n.querySelectorAll("img").forEach(i => i.loading = "eager")')
        pg.wait_for_timeout(6000)
        print(nombre, h.evaluate('n => [...n.querySelectorAll("img")].map(i => i.naturalWidth)'), h.evaluate('n => (n.querySelector("a.amfob") || {}).textContent || ""'))
        h.screenshot(path=f'capturas/{nombre}.png')
    nav.close()
