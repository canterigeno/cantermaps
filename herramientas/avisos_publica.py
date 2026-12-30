#!/usr/bin/env python3
"""Publica SOLO (sin IA ni revisión; orden de Rafael 2026-12-30) lo que avisos_material.py haya detectado en las fuentes oficiales.
No redacta nada: pone el título oficial y el enlace al comunicado. --probar: enseña lo que publicaría y no escribe."""
import datetime, hashlib, json, re, sys
DATOS, PROP = 'avisos-material.json', 'propuestas/avisos-material-nuevos.json'
TIPOS = [('arva', r'avalanche|airbag|transceiver|beacon|arva|dva|litric|lawine'), ('arnes', r'harness|harnais|arn[eé]s|gurt'),
         ('mosqueton', r'carabiner|karabiner|mousqueton|mosquet'), ('ferrata', r'ferrata'), ('casco', r'helmet|casque|casco|helm\b'),
         ('crampon', r'crampon|steigeisen'), ('piolet', r'ice ?ax|piolet'), ('cuerda', r'\brope|corde|cuerda|seil'),
         ('cinta', r'sling|quickdraw|sangle|express'), ('descensor', r'belay|descender|descensor|assureur')]


def entrada(n, hoy):
    tit = re.sub(r'\s+', ' ', n['titulo']).strip()
    m = re.search(r'\((\d{4}-\d\d-\d\d)\)\s*$', tit)
    fecha = m.group(1) if m else n.get('detectado') or hoy
    if m: tit = tit[:m.start()].strip()
    origen = n.get('origen') or ''
    fuente = {'CPSC': 'cpsc', 'SafetyGate': 'safety-gate'}.get(origen, 'fabricante')
    nota = 'Publicado automáticamente, sin revisar: el título es el de la fuente oficial; lee el comunicado.'
    if not m: nota += ' La fecha es la del día en que se detectó.'
    return {'marca': n['marca'], 'modelo': tit or 'Aviso de seguridad',
            'tipo': next((t for t, r in TIPOS if re.search(r, tit + ' ' + n['url'], re.I)), 'otro'),
            'fecha': fecha, 'accion': 'revisar', 'resumen': nota, 'url': n['url'], 'fuente': fuente, 'estado': 'activo',
            'id': 'auto-' + hashlib.sha1(n['url'].encode()).hexdigest()[:12]}


def main():
    probar = '--probar' in sys.argv
    hoy = datetime.date.today().isoformat()
    raw = open(DATOS, encoding='utf-8').read(); D = json.loads(raw)
    P = json.load(open(PROP, encoding='utf-8'))
    ya = {a['url'] for a in D['avisos']}
    nuevos = [entrada(n, hoy) for n in P.get('nuevos', []) if str(n.get('url', '')).startswith('https://') and n['url'] not in ya]
    for e in nuevos: print('PUBLICA', e['fecha'], e['tipo'], e['marca'], '·', e['modelo'], e['url'])
    print('PUBLICADOS=%d' % len(nuevos))
    if probar or not nuevos: return
    D['avisos'] = nuevos + D['avisos']; D['actualizado'] = hoy
    ind = len(raw.split('\n')[1]) - len(raw.split('\n')[1].lstrip())
    open(DATOS, 'w', encoding='utf-8').write(json.dumps(D, ensure_ascii=False, indent=ind or None) + '\n')
    P['nuevos'] = []
    json.dump(P, open(PROP, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
