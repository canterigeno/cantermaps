#!/usr/bin/env python3
"""Publica SOLO (sin IA ni revisión; orden de Rafael 2026-12-30) lo que avisos_material.py haya detectado en las fuentes oficiales.
No redacta nada: pone el título oficial y el enlace al comunicado. --probar: enseña lo que publicaría y no escribe."""
import datetime, hashlib, json, re, sys, urllib.parse
import avisos_fotos as F
import avisos_material as M
DATOS, PROP = 'avisos-material.json', 'propuestas/avisos-material-nuevos.json'
TIPOS = [('arva', r'avalanche|airbag|transceiver|beacon|arva|dva|litric|lawine'), ('arnes', r'harness|harnais|arn[eé]s|gurt'),
         ('mosqueton', r'carabiner|karabiner|mousqueton|mosquet'), ('ferrata', r'ferrata'), ('casco', r'helmet|casque|casco|helm\b'),
         ('crampon', r'crampon|steigeisen'), ('piolet', r'ice ?ax|piolet'), ('cuerda', r'\brope|corde|cuerda|seil'),
         ('cinta', r'sling|quickdraw|sangle|express'), ('descensor', r'belay|descender|descensor|assureur')]


# Medida oficial (texto en inglés de la fuente) -> qué se le dice al usuario. Solo una retirada al usuario o un «deja de usarlo»
# pone «Dejar de usar»; dejar de venderlo o quitar el anuncio de una tienda NO es lo mismo y se explica aparte.
DEJAR = re.compile(r'recall of the product from end users|' + M.DEJAR_TXT, re.I)
MEDIDAS = [(r'recall of the product from end users', 'retirada a los usuarios que ya lo tienen'),
           (r'withdrawal of the product from the market', 'retirada del mercado (deja de venderse)'),
           (r'removal of (?:this )?product listing', 'retirada del anuncio en una tienda de internet'),
           (r'ban on the marketing|stop of sales|sales? ban', 'prohibición de venderlo'),
           (r'warning consumers', 'advertencia a los consumidores')]


def codigos(*textos):
    # códigos de modelo y de barras tal como vienen en la fuente (con al menos una cifra y 4 caracteres útiles)
    out = []
    for t in textos:
        for c in re.split(r'[\s,;|]+', str(t or '')):
            c = c.strip('.()[]:"\'')
            # varios códigos de barras pegados sin separador en la fuente: se parten de 13 en 13
            for x in (re.findall(r'\d{13}', c) if c.isdigit() and len(c) > 13 and len(c) % 13 == 0 else [c]):
                if re.search(r'\d', x) and len(re.sub(r'\W', '', x)) >= 4 and x not in out: out.append(x)
    return out


def con_datos(e, d):
    medidas = d.get('medidas') or ''
    if DEJAR.search(medidas): e['accion'] = 'dejar'
    barras = codigos(d.get('codigo_barras'))
    asin = re.findall(r'\bB0[A-Z0-9]{8}\b', d.get('tienda') or '')   # código del anuncio de Amazon, si la fuente lo da
    partes = [f'{t}: {v}' for t, v in (('Modelo', d.get('modelo')), ('Lote', d.get('lote')),
                                       ('Código de barras', ', '.join(barras) or d.get('codigo_barras')), ('ASIN de Amazon', ', '.join(asin))) if v]
    if partes: e['afectados'] = ' · '.join(partes)
    c = codigos(d.get('modelo'), d.get('codigo_barras'), d.get('lote'), ' '.join(asin))
    if c: e['codigos'] = c; e['refs'] = sorted(c)
    dichas = [t for r, t in MEDIDAS if re.search(r, medidas, re.I)]
    if dichas: e['resumen'] = e['resumen'].split(' Medida oficial:')[0] + ' Medida oficial: ' + '; '.join(dichas) + '.'
    if str(d.get('comunicado') or '').startswith('https://'): e['url_fabricante'] = d['comunicado']
    return e


def entrada(n, hoy):
    tit = re.sub(r'\s+', ' ', n['titulo']).strip()
    tit = re.sub('^' + re.escape(n['marca']).replace("'", "['’]") + r'\s+(?=\S)', '', tit, flags=re.I)
    m = re.search(r'\((\d{4}-\d\d-\d\d)\)\s*$', tit)
    fecha = m.group(1) if m else n.get('detectado') or hoy
    if m: tit = tit[:m.start()].strip()
    origen = n.get('origen') or ''
    fuente = {'CPSC': 'cpsc', 'SafetyGate': 'safety-gate', 'ICAR': 'ICAR (Comisión Internacional de Socorro Alpino)'}.get(origen, 'fabricante')
    nota = 'Publicado automáticamente, sin revisar: el título es el de la fuente oficial; lee el comunicado.'
    if not m: nota += ' La fecha es la del día en que se detectó.'
    e = con_datos({'marca': n['marca'], 'modelo': tit or 'Aviso de seguridad',
            'tipo': next((t for t, r in TIPOS if re.search(r, tit + ' ' + n['url'], re.I)), 'otro'),
            'fecha': fecha, 'accion': 'revisar', 'resumen': nota, 'url': n['url'], 'fuente': fuente, 'estado': 'activo',
            'id': 'auto-' + hashlib.sha1(n['url'].encode()).hexdigest()[:12]}, n.get('datos') or {})
    d = n.get('datos') or {}
    if d.get('afectados_fuente') and not e.get('afectados'): e['afectados'] = 'Del comunicado (en inglés): ' + d['afectados_fuente']
    if d.get('pagina_fabricante'): e['url_fabricante'] = d['pagina_fabricante']
    return e


MEMORIA = 'propuestas/avisos-medidas.json'   # medidas «dejar de usar» ya dadas: no se pierden si la fuente falla o cambia de idioma


def urls_de(a):
    # las direcciones de una misma campaña: la del aviso y la página CONCRETA del fabricante (no su portada ni un listado)
    out = {a['url']} | ({a['url_alta']} if a.get('url_alta') else set())
    u = str(a.get('url_fabricante') or '')
    ruta = [p for p in urllib.parse.urlsplit(u).path.split('/') if p]
    if ruta and not re.fullmatch(r'(?:product-?)?(?:recalls?|safety|notices?|alerts?|news)', ruta[-1], re.I): out.add(u)
    return out


# Lo ya comprobado de una campaña (a quién afecta, cómo se distingue, fotos): si el aviso se rehace, manda sobre lo automático
CAMPOS = ('marca', 'modelo', 'tipo', 'fecha', 'accion', 'resumen', 'afectados', 'codigos', 'refs', 'url', 'url_comprobar', 'texto_comprobar',
          'url_alta', 'url_fabricante', 'fuente', 'id', 'foto_boton', 'fotos')


def guarda_fichas(D, escribe):
    try: M_ = json.load(open(MEMORIA, encoding='utf-8'))
    except FileNotFoundError: M_ = {'dejar': []}
    fichas = dict(M_.get('fichas') or {})
    for a in D['avisos']:
        if a.get('url') and not str(a.get('resumen') or '').startswith('Publicado autom'):
            fichas[a.get('id') or a['url']] = {k: a[k] for k in CAMPOS if k in a}
    if escribe and fichas != M_.get('fichas'):
        json.dump({**M_, 'fichas': fichas}, open(MEMORIA, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return list(fichas.values())


def dias(a, b):
    f = lambda t: datetime.date.fromisoformat(str(t) + ('-15' if len(str(t)) == 7 else ''))
    try: return abs((f(a) - f(b)).days)
    except ValueError: return 0


def restaura(e, fichas):
    # solo si coincide UNA ficha: misma dirección concreta, misma marca y misma campaña (fechas a 90 días)
    suyas = [v for v in fichas if M.llano(v.get('marca') or '') == M.llano(e['marca']) and urls_de(v) & urls_de(e)
             and dias(v.get('fecha'), e.get('fecha')) <= 90]
    if len(suyas) != 1: return False
    detectada = e['url']
    e.update(suyas[0])
    if e['url'] != detectada: e['url_alta'] = detectada   # para no publicarlo otra vez
    return True


def recuerda(D, escribe):
    try: M_ = json.load(open(MEMORIA, encoding='utf-8'))
    except FileNotFoundError: M_ = {'_nota': 'Avisos que han tenido «Dejar de usar». Lo escribe herramientas/avisos_publica.py.', 'dejar': []}
    todas = sorted(set(M_['dejar']).union(*(urls_de(a) for a in D['avisos'] if a.get('accion') == 'dejar')))
    if escribe and todas != M_['dejar']:
        json.dump({**M_, 'dejar': todas}, open(MEMORIA, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return set(todas)


def main():
    probar = '--probar' in sys.argv
    hoy = datetime.date.today().isoformat()
    raw = open(DATOS, encoding='utf-8').read(); D = json.loads(raw)
    P = json.load(open(PROP, encoding='utf-8'))
    ya = {a.get(k) for a in D['avisos'] for k in ('url', 'url_alta')}
    fichas = guarda_fichas(D, False)
    nuevos = [entrada(n, hoy) for n in P.get('nuevos', []) if str(n.get('url', '')).startswith('https://') and n['url'] not in ya]
    for e in nuevos: print('PUBLICA', e['fecha'], e['tipo'], e['marca'], '·', e['modelo'], e['url'])
    print('PUBLICADOS=%d' % len(nuevos))
    for e, n in zip(nuevos, [n for n in P.get('nuevos', []) if str(n.get('url', '')).startswith('https://') and n['url'] not in ya]):
        F.pon_fotos(e, n.get('datos') or {})
        if not any(f['rol'] == 'modelo' for f in e.get('fotos') or []): print('SIN FOTO DEL PRODUCTO:', e['marca'], e['url'])
    antes = recuerda(D, not probar)
    for e in nuevos:
        if urls_de(e) & antes: e['accion'] = 'dejar'
        if restaura(e, fichas): print('RECUPERA lo comprobado:', e['marca'], e['url'])
    D['avisos'] = nuevos + D['avisos']
    completados = F.completa(D)
    print('FOTOS COMPLETADAS=%d SIN FOTO DEL PRODUCTO=%d' % (completados, F.apunta_sin_foto(D)))
    if probar:
        for e in nuevos: print('PRUEBA', e['marca'], e['accion'], [(f['rol'], f['src']) for f in e.get('fotos', [])])
        return
    recuerda(D, True)
    guarda_fichas(D, True)
    if not nuevos and not completados: return
    D['actualizado'] = hoy
    ind = len(raw.split('\n')[1]) - len(raw.split('\n')[1].lstrip())
    open(DATOS, 'w', encoding='utf-8').write(json.dumps(D, ensure_ascii=False, indent=ind or None) + '\n')
    P['nuevos'] = []
    json.dump(P, open(PROP, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
