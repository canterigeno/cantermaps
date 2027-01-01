#!/usr/bin/env python3
"""Fotos de los avisos de material, sacadas SOLO por el script de la fuente oficial (orden de Rafael 2026-12-31 20:00-20:06).
Safety Gate y CPSC: se guardan en img/material/avisos/ (WebP <= 80 KB). Avisos recogidos de la ICAR: se muestran desde la
web del fabricante que la ICAR enlaza, sin copiarlas. La portada de la ICAR no se usa (suele ser un logotipo).
Si la fuente no da foto del producto, no se sustituye: queda apuntado en propuestas/avisos-sin-foto.json."""
import html, io, json, os, re, urllib.parse, urllib.request
from html.parser import HTMLParser
import avisos_material as M

CARPETA = 'img/material/avisos'
MAXIMO = 6
LIC_SG = ('Alerts from the Rapid Alert System for dangerous non-food products, published free of charge on the Safety Gate website '
          '(https://ec.europa.eu/safety-gate-alerts) © European Union, 2005 – 2026.')
LIC_CPSC = ('Las retiradas de la CPSC, fotos incluidas, se pueden copiar y difundir libremente citando a la CPSC (cpsc.gov, aviso de '
            'copyright); no implica respaldo de la CPSC.')
GENERICAS = {'recall', 'recalls', 'product', 'products', 'system', 'with', 'from', 'and', 'the', 'safety', 'notice', 'model', '2026', '2027'}


def baja(url, tope=12_000_000):
    r = urllib.request.Request(url, headers={'User-Agent': M.UA})
    with urllib.request.urlopen(r, timeout=40) as f:
        return f.read(tope)


def webp(datos, ruta):
    from PIL import Image
    im = Image.open(io.BytesIO(datos))
    if im.mode in ('RGBA', 'LA', 'P'):
        im = im.convert('RGBA'); fondo = Image.new('RGB', im.size, 'white'); fondo.paste(im, mask=im.split()[-1]); im = fondo
    im = im.convert('RGB'); im.thumbnail((900, 900))
    for calidad in (82, 72, 62, 52, 42):
        b = io.BytesIO(); im.save(b, 'WEBP', quality=calidad)
        if b.tell() <= 80_000: break
        if calidad <= 62: im.thumbnail((int(im.width * .8), int(im.height * .8)))
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    open(ruta, 'wb').write(b.getvalue())
    return im.width, im.height, b.tell()


def es_documento(datos):
    # etiquetas, folletos o fichas escaneadas: casi todo blanco y sin color; no valen como «foto del producto»
    from PIL import Image
    im = Image.open(io.BytesIO(datos)).convert('RGBA')
    fondo = Image.new('RGBA', im.size, 'white'); fondo.alpha_composite(im)
    px = list(fondo.convert('HSV').resize((100, 100)).getdata())
    return (sum(1 for _, s, v in px if s < 40) > 9000 and sum(1 for _, s, v in px if v > 170) > 7500
            and sum(1 for _, s, v in px if v < 90) < 1000)


def oscuro(datos):
    from PIL import Image
    return sum(1 for p in Image.open(io.BytesIO(datos)).convert('L').resize((100, 100)).getdata() if p < 90)


def guardadas(e, urls, pies, base, credito, licencia):
    leidas = []
    for u, pie in list(zip(urls, pies))[:MAXIMO]:
        if not str(u).startswith('https://'): continue
        try:
            datos = baja(u)
            leidas.append((es_documento(datos), -oscuro(datos), len(leidas), u, pie, datos))
        except Exception as ex:
            print('  foto que no se pudo leer:', u, ex)
    # Safety Gate mezcla sin pie el producto, el folleto y el embalaje: con varias fotos no se afirma cuál es el producto
    varias = base == 'safety-gate' and len(urls) > 1   # las que anuncia la fuente, aunque solo se haya podido leer una
    if varias: leidas.sort(key=lambda x: x[:3])   # solo orden: delante las que no son dibujo/documento y tienen más objeto oscuro
    out = []
    for doc, _, _, u, pie, datos in leidas:
        try:
            src = f"{CARPETA}/{e['id'][:40]}-{len(out) + 1}.webp"
            ancho, alto, peso = webp(datos, src)
        except Exception as ex:
            print('  foto que no se pudo leer:', u, ex); continue
        if doc: rol, pie = 'revisar', f'{pie}: dibujo o documento, no es una foto del producto'
        elif varias: rol, pie = 'alerta', f'{pie} (producto, embalaje o documentación)'
        else: rol = 'modelo'
        out.append({'src': src, 'modo': 'guardada', 'rol': rol, 'alt': pie, 'pie': pie, 'base': base, 'credito': credito,
                    'licencia': licencia, 'url_origen': e['url'], 'url_imagen': u, 'ancho': ancho, 'alto': alto, 'bytes': peso})
    return out


NO_FOTO = r'logo|badge|(?<![a-z])icon|banner|label|\btag\b|etiqueta|serial'
ARTICULOS = {'mochilas', 'mochila', 'avalancha', 'arnés', 'casco', 'cuerda', 'sistema', 'modelo', 'modelos', 'airbag', 'avalanche', 'backpack',
             'backpacks', 'harness', 'recall', 'safety', 'notice', 'litric', 'para', 'todos', 'todas'}   # «LiTRIC» es el sistema, no el modelo


class Pagina(HTMLParser):
    """Texto e imágenes de la página, en el orden en que aparecen."""
    def __init__(self):
        super().__init__(); self.piezas, self.mudo = [], 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ('script', 'style', 'svg', 'noscript'): self.mudo += 1
        if tag == 'img':
            u = a.get('src') or ''
            if not u or u.startswith('data:'):
                u = a.get('data-src') or (a.get('srcset') or a.get('data-srcset') or '').split(',')[0].strip().split(' ')[0]
            if u: self.piezas.append(('img', u, a.get('alt') or ''))

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'svg', 'noscript') and self.mudo: self.mudo -= 1

    def handle_data(self, d):
        d = ' '.join(d.split())
        if d and not self.mudo: self.piezas.append(('txt', d, ''))


def claves_de(e):
    marca = re.sub(r'[^a-z0-9]', '', e['marca'].lower())
    return {w for w in re.findall(r'[^\W_]{4,}', e.get('modelo', '').lower()) if w not in GENERICAS | ARTICULOS and w not in marca}


def del_fabricante(e, pagina, t):
    """Fotos de la página oficial: valen como «modelo» solo si el nombre del modelo está en la imagen o en el rótulo de al lado."""
    P = Pagina(); P.feed(t); claves = claves_de(e)
    nombra = lambda x: any(re.search(r'(?<![a-z0-9])' + re.escape(k) + r'(?![a-z])', x.lower()) for k in claves)
    imgs = [i for i, p in enumerate(P.piezas) if p[0] == 'img']

    def rotulo(i, paso):
        j = i + paso
        if 0 <= j < len(P.piezas) and P.piezas[j][0] == 'txt' and len(P.piezas[j][1]) <= 60 and nombra(P.piezas[j][1]): return P.piezas[j][1]
        return ''
    # el rótulo va siempre al mismo lado de las fotos: se elige el lado que nombra más fotos, para no dar a una el de la vecina
    paso = 1 if sum(bool(rotulo(i, 1)) for i in imgs) >= sum(bool(rotulo(i, -1)) for i in imgs) else -1
    out, vistas = [], set()
    for i in imgs:
        _, src, alt = P.piezas[i]
        u = urllib.parse.urljoin(pagina, src)
        camino = urllib.parse.unquote(urllib.parse.urlsplit(u).path).lower()
        archivo = camino.rsplit('/', 1)[-1]
        pie = rotulo(i, paso) or (alt if nombra(alt) else '') or (archivo if nombra(archivo) else '')
        if not pie or not u.startswith('https://') or u in vistas or camino.endswith('.svg') or re.search(NO_FOTO, archivo + ' ' + alt.lower() + ' ' + pie.lower()):
            continue
        vistas.add(u)
        # el servidor de imágenes de Sanity (Arc'teryx) da originales de varios miles de píxeles: se pide a su ancho de web
        if urllib.parse.urlsplit(u).netloc == 'cdn.sanity.io' and not re.search(r'[?&]w=', u): u += ('&' if '?' in u else '?') + 'w=1200&fm=jpg&bg=ffffff'
        if not M.permitido(u): continue
        try:
            if es_documento(baja(u)): continue
        except Exception as ex:
            print('  foto que no se pudo leer:', u, ex); continue
        if pie == archivo: pie = 'modelo afectado'
        pie = f"{e['marca']}: {pie}"
        out.append({'src': u, 'modo': 'incrustada', 'rol': 'modelo', 'alt': pie, 'pie': pie, 'base': 'fabricante', 'credito': f"Foto: {e['marca']}, comunicado oficial",
                    'licencia': f"Imagen publicada por {e['marca']} en su comunicado; se muestra desde su web, sin copiarla.", 'url_origen': pagina})
        if len(out) >= MAXIMO: break
    return out


def busca_ficha(e, inicio):
    """Sigue los enlaces del aviso (máx. 6 páginas, 2 saltos) hasta una página con fotos rotuladas. Devuelve (fotos, mejor enlace)."""
    cola, vistas, mejor = [(inicio, 0)], set(), None
    while cola and len(vistas) < 6:
        url, salto = cola.pop(0)
        if url in vistas or not url.startswith('https://') or not M.permitido(url): continue
        vistas.add(url)
        if urllib.parse.urlsplit(url).path.lower().endswith('.pdf'): continue
        try:
            t = baja(url, 3_000_000).decode('utf-8', 'replace')
        except Exception as ex:
            print('  ficha que no se pudo leer:', url, ex); continue
        icar = 'alpine-rescue.org' in url
        if icar:
            t = t[t.find('<article'):].split('</article>')[0]
        else:
            L = del_fabricante(e, url, t)
            print('  ficha', url, 'imágenes:', len(re.findall(r'<img\b', t, re.I)), 'rotuladas:', len(L))
            if L: return L, mejor
        if salto >= 2: continue
        for u, texto in M.enlaces(url, t):
            if re.search(r'theuiaa|/articles/\d+--|/(?:privacy|cookie)', u) and not u.lower().endswith('.pdf'): continue
            enlace = {'url': u, 'tipo': 'pdf' if '.pdf' in u.lower() else 'html'}
            if icar and re.search(r'details.*english', texto, re.I): mejor = enlace
            elif re.search(r'recall (?:notice )?page|recall notice', texto, re.I): mejor = enlace
            cola.append((u, salto + 1))
    return [], mejor


def pon_fotos(e, datos):
    """Añade e['fotos'] o e['foto_boton'] desde los datos de la fuente. Devuelve True si la ficha CAMBIA."""
    urls, antes = datos.get('fotos') or [], json.dumps([e.get('fotos'), e.get('foto_boton')])
    mejor = None
    try:
        if e['fuente'] == 'safety-gate' and urls:
            caso = datos.get('caso', '')
            L = guardadas(e, urls, [f"Foto {i} de la alerta" for i in range(1, len(urls) + 1)], 'safety-gate', f'Foto: Safety Gate (UE), alerta {caso}'.strip(), LIC_SG)
        elif e['fuente'] == 'cpsc' and urls:
            L = guardadas(e, [f.get('url') for f in urls], [f.get('pie') or 'Modelo afectado' for f in urls], 'cpsc', 'Foto: CPSC (EE. UU.), aviso de retirada', LIC_CPSC)
        elif datos.get('pagina_fabricante'):
            L, mejor = busca_ficha(e, datos['pagina_fabricante'])
        else:
            L = []
    except Exception as ex:
        print('  sin fotos por un error:', e['url'], ex); L = []
    if L: e['fotos'] = L; e.pop('foto_boton', None)
    elif not e.get('fotos'):
        b = e.get('foto_boton')
        if mejor and (not b or b.get('url') in (e.get('url'), e.get('url_fabricante'))):
            e['foto_boton'] = {**mejor, 'motivo': 'Las fotos de los modelos están en la ficha oficial; aquí no se copian.'}
        elif not b:
            e['foto_boton'] = {'url': datos.get('pagina_fabricante') or e['url'], 'motivo': 'La foto está en el comunicado oficial.'}
    return json.dumps([e.get('fotos'), e.get('foto_boton')]) != antes


def completa(D):
    """Avisos de Safety Gate y CPSC ya publicados sin ninguna foto: se piden a la fuente. Devuelve cuántos se completaron."""
    sin = [a for a in D['avisos'] if not a.get('fotos')]
    sg = {a['url']: a for a in sin if 'safety-gate-alerts' in a['url']}
    cp = {M.norm_u(a['url']): a for a in sin if 'cpsc.gov/recalls/' in a['url'].lower()}
    hechos = 0
    # retiradas recientes sin foto del producto ni de la alerta: se reintenta desde la ICAR o la web del fabricante
    for a in D['avisos']:
        if str(a.get('fecha', '')) < '2026-12' or any(f.get('rol') in ('modelo', 'alerta') for f in a.get('fotos') or []): continue
        if a['url'] in sg or 'cpsc.gov' in a['url']: continue
        inicio = a['url'] if 'alpine-rescue.org' in a['url'] else a.get('url_fabricante') or (a.get('foto_boton') or {}).get('url') or a['url']
        a.setdefault('fuente', 'fabricante')
        if pon_fotos(a, {'pagina_fabricante': inicio}): hechos += 1
    if sg:
        try:
            for i, w in enumerate(M.ET.fromstring(M.lee(M.SG_LISTA, 60)).iter('weeklyReport')):
                if not sg or i >= 160: break
                u = (w.findtext('URL') or w.findtext('url') or '').strip()
                for n in M.ET.fromstring(M.lee(u.replace('http://', 'https://'), 60)).iter('notifications'):
                    a = sg.pop((n.findtext('reference') or '').strip(), None)
                    if not a: continue
                    d = {'caso': (n.findtext('caseNumber') or '').strip(), 'fotos': [p.text.strip() for p in n.iter('picture') if p.text]}
                    if pon_fotos(dict_fuente(a, 'safety-gate'), d): hechos += 1
        except Exception as ex:
            print('  Safety Gate no respondió al completar fotos:', ex)
    if cp:
        try:
            for r in json.loads(baja('https://www.saferproducts.gov/RestWebServices/Recall?format=json&RecallDateStart=2015-01-01', 60_000_000)):
                a = cp.pop(M.norm_u(r.get('URL') or 'x'), None)
                if a and pon_fotos(dict_fuente(a, 'cpsc'), {'fotos': M.fotos_cpsc(r)}): hechos += 1
        except Exception as ex:
            print('  CPSC no respondió al completar fotos:', ex)
    return hechos


def dict_fuente(a, fuente):
    # los avisos escritos a mano pueden traer el nombre largo de la fuente; para pedir fotos vale la de su enlace
    a['fuente'] = fuente
    a.setdefault('id', 'aviso-' + re.sub(r'\W+', '-', a['url'].rstrip('/').rsplit('/', 1)[-1])[:30])
    return a


def apunta_sin_foto(D):
    motivo = lambda a: ('sin ninguna foto de la fuente' if not a.get('fotos') else 'varias fotos de la alerta sin pie: no se sabe cuál es el producto'
                        if any(f.get('rol') == 'alerta' for f in a['fotos']) else 'solo etiqueta, dibujo o documento, sin foto del producto')
    faltan = [{'id': a.get('id'), 'marca': a.get('marca'), 'modelo': a.get('modelo'), 'url': a.get('url'), 'motivo': motivo(a)}
              for a in D['avisos'] if not any(f.get('rol') == 'modelo' for f in a.get('fotos') or [])]
    json.dump({'_nota': 'Avisos sin foto del producto. Lo escribe herramientas/avisos_publica.py; no se sustituye por un dibujo sin decirlo.',
               'total': len(faltan), 'avisos': faltan}, open('propuestas/avisos-sin-foto.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return len(faltan)
