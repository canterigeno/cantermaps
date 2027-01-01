#!/usr/bin/env python3
"""Avisos de material (CanterMaps v3.54, 2026-12-10 23:53, chat CanterMaps avisos de material).

Desde 2026-12-30 (Rafael: mejor pocas bases bien mantenidas) solo lee dos bases oficiales y deja lo nuevo en
propuestas/avisos-material-nuevos.json («nuevos»); avisos_publica.py lo publica solo:
  - Safety Gate (Unión Europea), informes semanales en XML,
  - CPSC (EE. UU.), API pública de retiradas.
Ya no rastrea las páginas de cada marca ni RappelConso.

Uso:  python3 herramientas/avisos_material.py [--comprobar]   (--comprobar: no escribe nada)
Salida: «NUEVOS=N» en la última línea (y en $GITHUB_OUTPUT si existe).
"""
import datetime, html, json, os, re, sys, urllib.parse, urllib.request, urllib.robotparser
import xml.etree.ElementTree as ET

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATOS = os.path.join(RAIZ, 'avisos-material.json')
PROP = os.path.join(RAIZ, 'propuestas', 'avisos-material-nuevos.json')
DESC = os.path.join(RAIZ, 'propuestas', 'avisos-material-descartados.json')   # lo quitado a mano al revisar (2026-12-13): no se vuelve a proponer
UA = 'CanterMapsAvisosMaterial/1.0 (+https://cantermaps.com; revisión semanal de avisos de seguridad)'
CLAVE_ENLACE = re.compile(r'recall|safety|security|alert|notice|rappel|richiamo|r%C3%BCckruf|rueckruf|ruckruf|retirada|aviso|warn|inspection|inspec', re.I)
# 2026-12-13 12:36 (Rafael: «quitar el ruido» de la revisión automática): un enlace solo se propone si su TÍTULO o su dirección dicen
# claramente que es un aviso (retirada, llamada a inspección, aviso de seguridad…) y no es una página genérica (tienda, cuenta, idioma, legal…).
FUERTE = re.compile(r'recall|r[üu]ckruf|rueckruf|r%C3%BCckruf|rappel|richiamo|retirada|retiro|call[- ]for|inspection|inspecci|inspektion|'
                    r'safety[- ](?:notice|alert|warning|information|check|bulletin)|product[- ](?:warning|notice|review|alert)|'
                    r'sicherheits(?:hinweis|warnung|info)|avis de s[ée]curit|avviso di sicurezza|aviso de seguridad|stop using|do not use', re.I)
RUIDO_T = re.compile(r'^(?:view|read|see|learn|more|here|click|aqu[ií]|ver|leer|m[áa]s|download|descargar|pdf|en|es|fr|de|it|english|español|'
                     r'français|deutsch|italiano|login|log in|sign in|account|cart|shop|store|eu shop|us store|contact|newsletter|faq|help|'
                     r'legal notice|privacy|cookies?|terms.*|imprint|impressum)\b', re.I)
RUIDO_U = re.compile(r'/(?:collections?|shop|store|cart|account|login|signin|register|checkout|legal|privacy|cookies?|terms|impressum|'
                     r'imprint|contact|newsletter|careers?|jobs|blog|news-?letter|academy|courses?|training|search)(?:/|$|\?)', re.I)


INDICE_T = re.compile(r'^(?:product |climbing equipment |safety )?(?:recalls?|alerts?|notices?)$|^ppe inspection$|^safety$', re.I)


def parece_aviso(u, t):
    t = (t or '').strip()
    if RUIDO_U.search(urllib.parse.urlsplit(u).path) or INDICE_T.match(t): return False   # páginas genéricas o listados (no un aviso concreto)
    if re.search(r'/(?:safety|recalls?|alerts?)/[^/]+\.pdf$', u, re.I): return True   # PDF dentro de una carpeta de avisos (p. ej. UIAA documents/safety)
    if len(t) < 6 or RUIDO_T.match(t):   # título vacío o genérico («View now», «Login», «Français»…): solo si la DIRECCIÓN es claramente un aviso
        return bool(FUERTE.search(urllib.parse.unquote(u)))
    return bool(FUERTE.search(t) or FUERTE.search(urllib.parse.unquote(u)))


def ya_publicado(marca, titulo, D):
    # mismo aviso con otro enlace: misma marca y algún modelo publicado (palabra de ≥4 letras o código) aparece en el título
    t = (titulo or '').lower(); m = (marca or '').lower()
    for a in D.get('avisos', []):
        if m and m not in (a.get('marca') or '').lower(): continue
        for w in re.findall(r'[a-z0-9][a-z0-9.+-]{3,}', (a.get('modelo') or '').lower()):
            if w not in ('para', 'with', 'and', 'del', 'los', 'las', 'serie', 'series', 'model', 'modelo', 'generación', 'generation') and w in t: return True
    return False
CPSC_PAL = ['carabiner', 'harness', 'climbing', 'belay', 'avalanche', 'transceiver', 'crampon', 'ice axe', 'via ferrata',
            'lanyard', 'climbing rope', 'helmet climbing', 'descender', 'ascender', 'quickdraw', 'climbing protection']
CPSC_MARCAS = ['petzl', 'black diamond', 'edelrid', 'dmm', 'mammut', 'beal', 'camp', 'climbing technology', 'grivel', 'salewa',
               'wild country', 'ocun', 'singing rock', 'kong', 'austrialpin', 'fixe', 'faders', 'edelweiss', 'simond', 'decathlon',
               'ortovox', 'pieps', 'arva', 'metolius', 'trango', 'mad rock', 'sterling', 'bluewater', 'cypher']

RC_PAL = ['mousqueton', 'harnais escalade', 'corde escalade', 'casque escalade', 'crampon', 'piolet', 'via ferrata', 'ARVA', 'DVA avalanche',
          'descendeur', 'airbag avalanche', 'baudrier', 'assureur', 'canyoning', 'parapente', 'slackline', 'longe de sécurité', 'antichute']
# solo material de deporte/trabajo en altura; se descartan comida, coches, cosmética, juguetes y llaveros
RC_FILTRO = (r'escalad|alpinis|montagne|mousqueton|harnais|baudrier|crampon|piolet|ferrata|\barva\b|avalanche|descendeur|assureur|'
             r'canyon|sp[ée]l[ée]o|parapente|slackline|antichute|longe de s[ée]curit|arbor|[ée]lagage|corde (?:d|de )?(?:escalade|rappel)')
RC_NO = re.compile(r'alimentation|automobile|beaut|hygi|jouet|puericulture|puériculture|porte-cl|peluche|thon|maison', re.I)


SG_LISTA = 'https://ec.europa.eu/safety-gate-alerts/api/download/weeklyReport/list/xml/en'
SG_DESDE = os.environ.get('SG_DESDE') or '2026-01-01'   # todo 2026; los que ya están en la web se saltan (repetido)
SG_PROD = re.compile(r'carabiner|quickdraw|climbing|mountaineer|avalanche|crampon|ice (?:axe|anchor|screw)|via ferrata|belay|descender', re.I)
SG_NO = re.compile(r'key ?ring|key ?chain|\btoys?\b|trampoline|hammock|keyring|playground|paddle ?board|kayak|batter', re.I)
SG_MARCAS = re.compile(r'\b(?:' + '|'.join(re.escape(m) for m in CPSC_MARCAS if m not in ('camp', 'decathlon')) + r')\b', re.I)


GENERICAS = {'para','with','from','and','serie','series','model','modelo','safety','climbing','harness','carabiner','belay','system','triple','double','pack','avalanche','transceiver','product','other','desde','hasta','todos','only','incluye','vendidos'}


def repetido(marca, detalle, D):
    # el mismo aviso ya está en la web (p. ej. puesto desde el comunicado del fabricante): misma marca y algún modelo o código en común
    pal = lambda t: set(re.findall(r'[a-z0-9]{4,}', t.lower()))
    m = pal(marca) or {marca.lower()}
    d = pal(detalle)
    for a in D.get('avisos', []):
        am = pal(a.get('marca') or '')
        if not (m & am): continue
        comun = pal((a.get('modelo') or '') + ' ' + str(a.get('afectados') or '')) & d
        if {w for w in comun - GENERICAS - m - am if not re.fullmatch(r'20\d\d', w)}: return True
    return False


def datos_sg(g):
    # lo que hace falta para que el aviso se pueda buscar y para no confundir retirada, cese de venta y retirada del anuncio
    d = {'modelo': g('type_numberOfModel'), 'lote': g('batchNumber'), 'codigo_barras': g('barcode'), 'medidas': g('measures'),
         'caso': g('caseNumber'), 'comunicado': g('URLrecall'), 'tienda': g('onlineTrader')}
    return {k: v for k, v in d.items() if v}


def safety_gate(propone, D):
    lista = ET.fromstring(lee(SG_LISTA, 60))
    leidos = montana = 0
    for w in lista.iter('weeklyReport'):
        u = (w.findtext('URL') or w.findtext('url') or '').strip()
        if not u: continue
        informe = ET.fromstring(lee(u.replace('http://', 'https://'), 60))
        fechas = []
        for n in informe.iter('notifications'):
            g = lambda k: re.sub(r'\s+', ' ', n.findtext(k) or '').strip()
            d = g('publicationDate').split('-')
            fecha = f'{d[2]}-{d[1]}-{d[0]}' if len(d) == 3 else ''
            fechas.append(fecha); leidos += 1
            if fecha < SG_DESDE: continue
            cat, prod, marca = g('category'), g('product'), g('brand')
            todo = ' '.join((prod, g('name'), g('description')))
            if SG_NO.search(prod) or cat.lower() == 'toys': continue
            equipo = re.search(r'protective|sport', cat, re.I)
            if not (SG_PROD.search(todo) or (equipo and SG_MARCAS.search(marca))): continue
            montana += 1
            if repetido(marca, ' '.join((todo, g('type_numberOfModel'), g('barcode'))), D): continue
            tit = ' — '.join(x for x in (prod, g('name')[:100]) if x)
            propone(marca or 'Sin marca', g('reference'), f'{tit} ({fecha})', 'SafetyGate', {**datos_sg(g), 'fotos': [p.text.strip() for p in n.iter('picture') if p.text]})
        if leidos == 0: raise ValueError('informe sin avisos: ¿ha cambiado el formato?')
        if not fechas or max(fechas) < SG_DESDE or leidos > 7000: break
    if not leidos: raise ValueError('lista de informes vacía')
    return leidos, montana


ICAR_LISTA = 'https://www.alpine-rescue.org/topics/33--warnings-and-recalls'
ICAR_MARCAS = CPSC_MARCAS + ["arc'teryx", 'namah', 'skylotec', 'tendon', 'camp']


def llano(t):
    return re.sub(r'[^a-z0-9]', '', t.lower())


# Orden de dejar de usar, tal como la escriben fuentes y fabricantes (inglés, alemán, francés y castellano)
DEJAR_TXT = (r'stop(?:ped)? (?:the )?us(?:e|ing)|do not (?:continue (?:to )?)?us(?:e|ing)|(?:discontinue|cease)d? (?:the )?(?:use|using)|'
             r'no longer (?:be )?used?\b|nicht (?:mehr|weiter) (?:zu )?(?:verwenden|benutzen)|ne (?:plus|pas) (?:l\W)?utiliser|cesser d\Wutiliser|'
             r'dej(?:e|ar) de (?:usar|utilizar)|(?:verwende|benutze|nutze)\w*\b[^.!?]{0,80}?\bab sofort nicht mehr\b')
COMUNES = GENERICAS | {'recall', 'recalls', 'backpack', 'backpacks', 'airbag', 'airbags', 'notice', 'inspection', 'alert', 'warning', 'units', 'some', 'certain'}


# palabras que dicen QUÉ es, no qué modelo; si el título solo trae estas, se compara por tipo de material
GENERO = {'technical': None, 'rope': 'cuerda', 'ropes': 'cuerda', 'axes': 'piolet', 'harness': 'arnes', 'harnesses': 'arnes', 'carabiner': 'mosqueton',
          'carabiners': 'mosqueton', 'helmet': 'casco', 'helmets': 'casco', 'crampon': 'crampon', 'crampons': 'crampon', 'transceiver': 'arva',
          'transceivers': 'arva', 'sling': 'cinta', 'slings': 'cinta', 'avalanche': 'arva', 'airbag': 'arva', 'airbags': 'arva'}


def mismo_aviso(marca, titulo, fecha, D):
    # mismo aviso ya recogido: misma marca y misma campaña (fecha a 90 días) Y un modelo o código del título en común;
    # si el título no nombra ningún modelo («Technical ice axes»), el mismo tipo de material; nunca solo por marca y fecha
    pal = lambda t: set(re.findall(r'[a-z0-9]{4,}', str(t).lower()))
    todo = pal(titulo) - pal(marca)
    propias = {w for w in todo - COMUNES - set(GENERO) if not re.fullmatch(r'20\d\d', w)}
    tipos = {GENERO[w] for w in todo & set(GENERO) if GENERO[w]}
    for a in D.get('avisos', []):
        if llano(marca) not in llano(a.get('marca') or ''): continue
        f = re.fullmatch(r'(\d{4}-\d\d)(-\d\d)?', str(a.get('fecha')))
        if f and abs((datetime.date.fromisoformat(f.group(1) + (f.group(2) or '-15')) - fecha).days) > 90: continue
        suyas = pal(' '.join(str(a.get(k) or '') for k in ('modelo', 'afectados', 'codigos')))
        if propias & suyas: return True
        if not propias and (a.get('tipo') in tipos or tipos & {GENERO.get(w) for w in suyas}): return True
    return False


def icar(propone, D):
    """Retiradas que la ICAR recoge de los fabricantes (cubre lo que no está en Safety Gate ni CPSC, p. ej. mochilas airbag)."""
    rutas = []
    for u in re.findall(r'href="(/articles/\d+--[^"]*recall[^"]*)"', lee(ICAR_LISTA, 40), re.I):
        if u not in rutas: rutas.append(u)
    if not rutas: raise ValueError('lista sin retiradas: ¿ha cambiado el formato?')
    for ruta in rutas[:20]:
        url = 'https://www.alpine-rescue.org' + ruta
        pag = lee(url, 40)
        plano = lambda s: re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', s))).strip()
        t = re.search(r'<title>(.*?)</title>', pag, re.S)
        f = re.search(r'class="article-header--date"[^>]*>(.*?)</', pag, re.S)
        if not t or not f: continue
        titulo = plano(t.group(1)).split(' · ')[0]
        try:
            fecha = datetime.datetime.strptime(plano(f.group(1)), '%d %b %Y').date()
        except ValueError:
            continue
        if fecha.isoformat() < SG_DESDE: continue
        marca = next((m for m in ICAR_MARCAS if llano(m) in llano(titulo)), '')
        if not marca: continue
        marca = marca.upper() if marca in ('dmm', 'arva') else marca.title().replace("'T", "'t")
        if mismo_aviso(marca, titulo, fecha, D): continue
        cuerpo = pag[pag.find('<article'):]
        cuerpo = re.sub(r'<(script|style|svg)\b.*?</\1>', ' ', cuerpo.split('</article>')[0], flags=re.S)
        texto = plano(cuerpo)
        frases = [x for x in re.split(r'(?<=[.!])(?<!\b\d\.)(?<!\b\d\d\.)(?<!\d(?:st|nd|rd|th)\.)\s+', texto) if re.search(r'affected|sold from|sales period|stop using|batch', x, re.I)]
        ajenos = [u for u in re.findall(r'href="(https?://[^"]+)"', cuerpo)
                  if not re.search(r'alpine-rescue|theuiaa|petzl\.com/?$|pax-bags|woolpower|kohlbrat', u)]
        datos = {'titulo_fuente': titulo, 'afectados_fuente': ' '.join(frases)[:600]}
        if re.search(DEJAR_TXT, texto, re.I): datos['medidas'] = 'stop using'
        if ajenos: datos['pagina_fabricante'] = html.unescape(ajenos[0]).replace('http://', 'https://').split('?')[0]
        tit = re.sub(r'^\s*(?:product )?recalls?\s*[-:–]\s*', '', titulo, flags=re.I)
        propone(marca, url, f'{tit} ({fecha.isoformat()})', 'ICAR', datos)


def fotos_cpsc(r):
    return [{'url': i.get('URL'), 'pie': (i.get('Caption') or '')[:160]} for i in r.get('Images') or [] if i.get('URL')]


def lee(url, tiempo=25):
    r = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'en,es;q=0.8'})
    with urllib.request.urlopen(r, timeout=tiempo) as f:
        return f.read(3_000_000).decode('utf-8', 'replace')


_robots = {}
def permitido(url):
    p = urllib.parse.urlsplit(url); base = p.scheme + '://' + p.netloc
    if base not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            rp.parse(lee(base + '/robots.txt', 15).splitlines())
        except Exception:
            rp = None   # sin robots.txt legible: se permite (norma habitual)
        _robots[base] = rp
    rp = _robots[base]
    return True if rp is None else rp.can_fetch(UA, url)


def enlaces(url, txt):
    for m in re.finditer(r'<a\b[^>]*href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', txt, re.I | re.S):
        u = urllib.parse.urljoin(url, html.unescape(m.group(1)).strip())
        t = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html.unescape(m.group(2)))).strip()
        if u.startswith('http') and (CLAVE_ENLACE.search(u) or CLAVE_ENLACE.search(t)):
            yield u.split('#')[0], t[:160]


def norm_u(u):
    p = urllib.parse.urlsplit(u.strip())
    return (p.netloc.lower().replace('www.', '') + re.sub(r'/(?:[a-z]{2}(?:[-_][a-z]{2})?)/', '/', p.path.rstrip('/').lower()))


def main():
    comprobar = '--comprobar' in sys.argv
    D = json.load(open(DATOS, encoding='utf-8'))
    P = json.load(open(PROP, encoding='utf-8')) if os.path.exists(PROP) else {'pendientes': [], 'nuevos': []}
    P.setdefault('nuevos', []); P.setdefault('descartados', [])
    conocidos = {norm_u(a['url']) for a in D['avisos']} | {norm_u(a.get(k) or 'x') for a in D['avisos'] for k in ('url_comprobar', 'url_alta')}
    conocidos |= {norm_u(n['url']) for n in P['nuevos'] + P['descartados'] if n.get('url')}
    conocidos |= {norm_u(f['url']) for f in D.get('fuentes', []) if f.get('url')}
    if os.path.exists(DESC):   # 2026-12-13 12:20 (tarea avisos de material): lo ya revisado y quitado (ruido, ya publicado, fuera de alcance, publicado)
        for d in json.load(open(DESC, encoding='utf-8')).get('descartados', []):
            # «ya publicado» de la ICAR solo vale mientras el aviso siga en la web (lo cubre icar() por marca y fecha): así, si se borra, el script lo rehace
            if d.get('clasificacion') == 'ya_publicado' and 'alpine-rescue.org' in str(d.get('url')): continue
            if d.get('url'): conocidos.add(norm_u(d['url']))
            for u in re.findall(r'https?://\S+', str(d.get('texto') or '')): conocidos.add(norm_u(u.rstrip(').,;')))
    for a in D['avisos']:   # también las páginas de origen de las fotos y del botón de foto
        for u in [(a.get('foto_boton') or {}).get('url')] + [f.get('url_origen') for f in a.get('fotos', [])]:
            if u: conocidos.add(norm_u(u))
    for s in P.get('pendientes', []):
        if isinstance(s, dict): s = ' '.join(str(v) for v in s.values())   # desde 2026-12-13 las dudas son objetos (marca, que, url, duda)
        for u in re.findall(r'https?://\S+', str(s)): conocidos.add(norm_u(u.rstrip(').,;')))
    hoy = datetime.date.today().isoformat(); nuevos = []; problemas = []

    def propone(marca, url, titulo, origen, datos=None):
        k = norm_u(url)
        if k in conocidos: return
        if origen not in ('CPSC', 'SafetyGate', 'ICAR') and not parece_aviso(url, titulo): return   # 2026-12-13: sin ruido
        if origen not in ('SafetyGate', 'ICAR') and ya_publicado(marca, titulo, D): return   # ante la duda, mejor repetido que perdido
        conocidos.add(k); nuevos.append({'detectado': hoy, 'marca': marca, 'url': url, 'titulo': titulo, 'origen': origen, 'estado': 'por revisar', **({'datos': datos} if datos else {})})

    # CPSC (EE. UU.): API pública de retiradas, últimos 400 días
    desde = (datetime.date.today() - datetime.timedelta(days=400)).isoformat()
    for pal in CPSC_PAL:
        api = 'https://www.saferproducts.gov/RestWebServices/Recall?format=json&RecallDateStart=' + desde + '&ProductName=' + urllib.parse.quote(pal)
        try:
            for r in json.loads(lee(api, 40)):
                tit = r.get('Title') or ''; txt = (tit + ' ' + json.dumps(r.get('Products', []))).lower()
                marca = next((m for m in CPSC_MARCAS if m in txt), '')
                if not marca and not re.search(r'climb|carabiner|harness|avalanche|crampon|ice ax|belay|ferrata', txt): continue
                medidas = ' '.join(str(x.get('Name') or x.get('Option') or '') for k in ('Remedies', 'RemedyOptions') for x in (r.get(k) or []))
                propone(marca.title() or 'CPSC', r.get('URL') or '', tit[:160] + ' (' + (r.get('RecallDate') or '')[:10] + ')', 'CPSC',
                        {'medidas': (medidas + ' ' + str(r.get('Description') or '')).strip(), 'fotos': fotos_cpsc(r)})
        except Exception as e:
            problemas.append(f'CPSC «{pal}»: {e}')

    # Safety Gate (UE): informes semanales oficiales en XML (datos abiertos, CC0)
    try:
        leidos, montana = safety_gate(propone, D)
        print(f'Safety Gate: {leidos} avisos leídos, {montana} de montaña desde {SG_DESDE}')
    except Exception as ex:
        problemas.append(f'Safety Gate: {ex}')

    try:
        # lo detectado en esta pasada o pendiente de publicar cuenta también, para no repetir entre fuentes
        ya = [{'marca': n.get('marca'), 'modelo': n.get('titulo'), 'fecha': (re.findall(r'\((\d{4}-\d\d-\d\d)\)', n.get('titulo') or '') or [''])[-1],
               'afectados': (n.get('datos') or {}).get('modelo')} for n in P['nuevos'] + nuevos]
        icar(propone, {'avisos': D['avisos'] + ya})
    except Exception as ex:
        problemas.append(f'ICAR: {ex}')

    print(f'Fuentes con problemas: {len(problemas)}'); [print('  -', p) for p in problemas]
    for n in nuevos: print('NUEVO', n['marca'], n['url'], '·', n['titulo'])
    if not comprobar:
        P['nuevos'] = P['nuevos'] + nuevos; P['ultima_revision'] = hoy; P['problemas_ultima_revision'] = problemas
        json.dump(P, open(PROP, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'NUEVOS={len(nuevos)}')
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as g: g.write(f'nuevos={len(nuevos)}\n')


if __name__ == '__main__':
    main()
