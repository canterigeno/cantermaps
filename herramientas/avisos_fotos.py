#!/usr/bin/env python3
"""Fotos de los avisos de material, sacadas SOLO por el script de la fuente oficial (orden de Rafael 2026-12-31 20:00-20:06).
Safety Gate y CPSC: se guardan en img/material/avisos/ (WebP <= 80 KB). Avisos recogidos de la ICAR: se muestran desde la
web del fabricante que la ICAR enlaza, sin copiarlas. La portada de la ICAR no se usa (suele ser un logotipo).
Si la fuente no da foto del producto, no se sustituye: queda apuntado en propuestas/avisos-sin-foto.json."""
import html, io, json, os, re, urllib.parse, urllib.request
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


def del_fabricante(e, pagina, titulo):
    # imágenes de la página del fabricante cuyo nombre de archivo o texto coincide con el producto del aviso
    if not M.permitido(pagina): return []
    marca = re.sub(r'[^a-z0-9]', '', e['marca'].lower())
    claves = {w for w in re.findall(r'[a-z0-9]{4,}', titulo.lower()) if w not in GENERICAS and w not in marca}
    t = baja(pagina).decode('utf-8', 'replace')
    if re.search(M.DEJAR_TXT, t, re.I): e['accion'] = 'dejar'
    productos, documentos, vistas = [], [], set()
    for m in re.finditer(r'<img\b[^>]*?\ssrc="([^"]+)"[^>]*>', t, re.I):
        u = urllib.parse.urljoin(pagina, html.unescape(m.group(1)))
        ruta = urllib.parse.unquote(urllib.parse.urlsplit(u).path).lower()
        alt = re.search(r'\salt="([^"]*)"', m.group(0))
        texto = ruta.rsplit('/', 1)[-1] + ' ' + (html.unescape(alt.group(1)).lower() if alt else '')
        if not u.startswith('https://') or ruta in vistas or ruta.endswith('.svg') or re.search(r'logo|badge|icon|banner', ruta): continue
        if not any(k in texto for k in claves) or not M.permitido(u): continue
        vistas.add(ruta)
        try:
            doc = es_documento(baja(u))
        except Exception as ex:
            print('  foto que no se pudo leer:', u, ex); continue
        pie = f"{e['marca']}: {'etiqueta o detalle del comunicado' if doc else 'modelo afectado'}"
        f = {'src': u, 'modo': 'incrustada', 'rol': 'revisar' if doc else 'modelo', 'alt': pie, 'pie': pie, 'base': 'fabricante',
             'credito': f"Foto: {e['marca']}, comunicado oficial", 'licencia': f"Imagen publicada por {e['marca']} en su comunicado; se muestra desde su web, sin copiarla.", 'url_origen': pagina}
        (documentos if doc else productos).append(f)
        if len(productos) >= MAXIMO: break
    return (productos + documentos)[:MAXIMO]


def pon_fotos(e, datos):
    """Añade e['fotos'] desde los datos de la fuente. Devuelve True si hay foto del PRODUCTO."""
    urls = datos.get('fotos') or []
    try:
        if e['fuente'] == 'safety-gate' and urls:
            caso = datos.get('caso', '')
            L = guardadas(e, urls, [f"Foto {i} de la alerta" for i in range(1, len(urls) + 1)], 'safety-gate', f'Foto: Safety Gate (UE), alerta {caso}'.strip(), LIC_SG)
        elif e['fuente'] == 'cpsc' and urls:
            L = guardadas(e, [f.get('url') for f in urls], [f.get('pie') or 'Modelo afectado' for f in urls], 'cpsc', 'Foto: CPSC (EE. UU.), aviso de retirada', LIC_CPSC)
        elif datos.get('pagina_fabricante'):
            L = del_fabricante(e, datos['pagina_fabricante'], datos.get('titulo_fuente') or e['modelo'])
        else:
            L = []
    except Exception as ex:
        print('  sin fotos por un error:', e['url'], ex); L = []
    if L: e['fotos'] = L; e.pop('foto_boton', None)
    else: e.setdefault('foto_boton', {'url': datos.get('pagina_fabricante') or e['url'], 'motivo': 'La foto está en el comunicado oficial.'})
    return any(f['rol'] == 'modelo' for f in L)


def completa(D):
    """Avisos de Safety Gate y CPSC ya publicados sin ninguna foto: se piden a la fuente. Devuelve cuántos se completaron."""
    sin = [a for a in D['avisos'] if not a.get('fotos')]
    sg = {a['url']: a for a in sin if 'safety-gate-alerts' in a['url']}
    cp = {M.norm_u(a['url']): a for a in sin if 'cpsc.gov/recalls/' in a['url'].lower()}
    hechos = 0
    for a in sin:   # retiradas de la ICAR: se reintenta con la web del fabricante
        if 'alpine-rescue.org' in a['url'] and a.get('url_fabricante'):
            if pon_fotos(a, {'pagina_fabricante': a['url_fabricante'], 'titulo_fuente': a['modelo']}): hechos += 1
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
