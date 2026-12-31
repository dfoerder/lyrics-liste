#!/usr/bin/env python3
"""Prüft die Übersetzungen der Oberfläche in dev/index.html (oder der angegebenen Datei): Texte in tl('…') ohne Eintrag
in I18N, unvollständige Einträge, falsche Platzhalter {0} und Einträge, die niemand mehr benutzt."""
import json, pathlib, re, sys

path = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).parent.parent / 'dev' / 'index.html'
html = path.read_text(encoding='utf-8')
table = lambda name: json.loads(re.search(r'const ' + name + r' = (\{\n.*?\n\});', html, re.S).group(1))
texts = table('I18N')
code = html[html.index('<script type="text/babel"'):]
used = {m.replace("\\'", "'").replace('\\n', '\n') for m in re.findall(r"\btl\('((?:[^'\\]|\\.)*)'", code)}
bad = 0
for t in sorted(used - texts.keys()):
    print('OHNE ÜBERSETZUNG:', t); bad += 1
for t in sorted(texts.keys() - used):
    print('unbenutzt:', t)
marks = lambda s: sorted(re.findall(r'\{\d\}', s))
for name in ('I18N', 'I18N_NAMES', 'I18N_CATALOG'):
    for t, tr in table(name).items():
        if len(tr) != 3 or not all(x.strip() for x in tr) or any(marks(x) != marks(t) for x in tr):
            print('FEHLERHAFT:', t); bad += 1
catalog = json.loads((path.parent / 'lieder' / 'katalog.json').read_text(encoding='utf-8'))
names = {x['name'] for k in ('sammlungen', 'sprachen', 'themen') for x in catalog[k]}
for t in sorted(names - table('I18N_CATALOG').keys()):
    print('LIEDERVERZEICHNIS ohne Übersetzung:', t); bad += 1
for topic, h in table('HELP').items():
    if len({len(h[l]) for l in ('de', 'en', 'fr', 'it')}) != 1 or len({tuple(re.findall(r'\[\[(.*?)\]\]', ' '.join(h[l]))) for l in ('de', 'en', 'fr', 'it')}) != 1:
        print('HILFE: Sprachen passen nicht zusammen:', topic); bad += 1
    for label in {x for l in ('de', 'en', 'fr', 'it') for x in re.findall(r'\[\[(.*?)\]\]', ' '.join(h[l]))} - used:
        print(f'HILFE „{topic}“: Bezeichnung gibt es in der App nicht:', label); bad += 1
print(f'{len(used)} Texte, {bad} Fehler')
sys.exit(1 if bad else 0)
