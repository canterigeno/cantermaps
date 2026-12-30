#!/usr/bin/env python3
"""Rehace con los datos oficiales (modelo, códigos, medidas) los avisos de Safety Gate ya publicados solos (id «auto-…»).
No toca los escritos a mano ni los corregidos a mano (campo «a_mano»). --probar: enseña y no escribe."""
import json, re, sys, xml.etree.ElementTree as ET
import avisos_material as M
import avisos_publica as P

D = json.load(open(M.DATOS, encoding='utf-8'))
faltan = {a['url']: a for a in D['avisos'] if str(a.get('id', '')).startswith('auto-') and a.get('fuente') == 'safety-gate' and not a.get('a_mano')}
for w in ET.fromstring(M.lee(M.SG_LISTA, 60)).iter('weeklyReport'):
    if not faltan: break
    u = (w.findtext('URL') or w.findtext('url') or '').strip()
    for n in ET.fromstring(M.lee(u.replace('http://', 'https://'), 60)).iter('notifications'):
        g = lambda k: re.sub(r'\s+', ' ', n.findtext(k) or '').strip()
        a = faltan.pop(g('reference'), None)
        if not a: continue
        P.con_datos(a, M.datos_sg(g))
        print(a['accion'], a['marca'], a.get('afectados', ''))
print('SIN ENCONTRAR=%d' % len(faltan))
if '--probar' not in sys.argv:
    open(M.DATOS, 'w', encoding='utf-8', newline='\n').write(json.dumps(D, ensure_ascii=False, indent=1) + '\n')
