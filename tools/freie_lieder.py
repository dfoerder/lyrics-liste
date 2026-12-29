#!/usr/bin/env python3
"""Gemeinfreie Lieder für den Download in der App aufbereiten (öffentlich, Ordner dev/lieder).

  python3 tools/freie_lieder.py <lieder-datei.json> …   Lieder aufnehmen oder erneuern, Katalog neu schreiben
  python3 tools/freie_lieder.py                         nur den Katalog neu schreiben

Aufgenommen wird nur, was in tools/freie_lieder.tsv einer Sammlung und Gruppe zugeordnet ist und bei Lied, Versionen
und Arrangements den Rechte-Status „gemeinfrei“, „frei“ oder „ki“ hat. Alles andere bricht ab: Der Ordner ist öffentlich,
geschützte Texte gehören nie hinein.

Je Lied entsteht dev/lieder/<sammlung>/<id>.json (eine ganz normale Lieder-Datei), dazu dev/lieder/katalog.json mit den
Angaben zum Stöbern (ohne Texte und Noten), damit die App nicht alles laden muss.
"""
import json, os, re, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
OUT = os.path.join(ROOT, 'dev', 'lieder')
TSV = os.path.join(ROOT, 'tools', 'freie_lieder.tsv')
FILE_TYPE = 'lyrics-liste-sammlung-v3'
FREE = {'gemeinfrei', 'frei', 'ki'}

SAMMLUNGEN = [('weihnachten', 'Weihnachtslieder'), ('gesangbuch', 'Gesangbuch'),
              ('englisch', 'Englische Kirchenlieder'), ('volkslieder', 'Volkslieder')]
KIRCHE = [('advent', 'Advent'), ('weihnachten', 'Weihnachten und Jahreswechsel'), ('passion', 'Passion'),
          ('ostern', 'Ostern und Auffahrt'), ('pfingsten', 'Pfingsten'), ('lob', 'Lob und Dank'),
          ('vertrauen', 'Vertrauen und Trost'), ('glaube', 'Glaube und Umkehr'), ('gottesdienst', 'Gottesdienst und Bibel'),
          ('sakramente', 'Taufe, Abendmahl, Trauung'), ('sendung', 'Gemeinde und Nachfolge'),
          ('schoepfung', 'Schöpfung und Jahreszeiten'), ('tageszeit', 'Morgen und Abend'), ('ewigkeit', 'Abschied und Ewigkeit')]
GRUPPEN = {'weihnachten': [('advent', 'Advent'), ('weihnachten', 'Weihnachten'), ('winter', 'Weihnachtsbaum, Nikolaus und Winter')],
           'gesangbuch': KIRCHE, 'englisch': KIRCHE,
           'volkslieder': [('schweiz', 'Deutschschweiz'), ('frankreich', 'Romandie und Frankreich'),
                           ('italien', 'Tessin und Italien'), ('deutschland', 'Deutschland')]}
SPRACHEN = [('de', 'Deutsch'), ('gsw', 'Schweizerdeutsch'), ('fr', 'Französisch'), ('it', 'Italienisch'), ('en', 'Englisch')]
THEMEN = [('abendmahl', 'Abendmahl'), ('ewigkeit', 'Abschied und Ewigkeit'), ('advent', 'Advent'), ('beruf', 'Arbeit und Alpleben'),
          ('erzaehlung', 'Balladen und Erzähllieder'), ('sendung', 'Gemeinde und Nachfolge'), ('glaube', 'Glaube und Umkehr'),
          ('gottesdienst', 'Gottesdienst und Bibel'), ('heimat', 'Heimat und Berge'), ('jahreswechsel', 'Jahreswechsel'),
          ('kinder', 'Kinder'), ('lebensweisheit', 'Lebensweisheit'), ('liebe', 'Liebe'), ('lob', 'Lob und Dank'),
          ('tageszeit', 'Morgen und Abend'), ('schoepfung', 'Natur und Jahreszeiten'), ('ostern', 'Ostern und Auffahrt'),
          ('passion', 'Passion'), ('pfingsten', 'Pfingsten'), ('psalmen', 'Psalmen'), ('humor', 'Scherz und Geselligkeit'),
          ('geschichte', 'Soldaten und Geschichte'), ('spiritual', 'Spirituals und Folk Hymns'), ('taufe', 'Taufe'),
          ('trauung', 'Trauung'), ('vertrauen', 'Vertrauen und Trost'), ('wandern', 'Wandern und Reisen'), ('weihnachten', 'Weihnachten')]
LISTEN = {'weihnachten': 'Weihnachtslieder (gemeinfrei)', 'gesangbuch': 'Gesangbuch (gemeinfrei)',
          'englisch': 'Englische Kirchenlieder (gemeinfrei)', 'volkslieder': 'Volkslieder (gemeinfrei)'}
FELDER = ('id', 'title', 'writers', 'updated', 'rights', 'versions')


def zuordnung():
    out = {}
    with open(TSV, encoding='utf-8') as f:
        next(f)
        for n, line in enumerate(f, 2):
            if not line.strip():
                continue
            sid, sam, grp, spr, themen = line.rstrip('\n').split('\t')
            themen = [t for t in themen.split(',') if t]
            ok = (re.fullmatch(r'[a-z0-9-]+', sid) and sid not in out and sam in GRUPPEN and grp in dict(GRUPPEN[sam])
                  and spr in dict(SPRACHEN) and themen and all(t in dict(THEMEN) for t in themen))
            if not ok:
                sys.exit(f'{TSV}, Zeile {n}: ungültige oder doppelte Zuordnung ({sid})')
            out[sid] = (sam, grp, spr, themen)
    return out


def rechte(song):
    """Alle Rechte-Angaben eines Liedes; das Lied und jedes Arrangement müssen eine haben."""
    out = [song.get('rights')]
    for v in song['versions']:
        if v.get('rights'):
            out.append(v['rights'])
        out += [a.get('rights') for a in v.get('arrangements', [])]
    return out


def dump(obj, path):
    text = json.dumps(obj, ensure_ascii=False, separators=(',', ':')) + '\n'
    if os.path.exists(path) and open(path, encoding='utf-8').read() == text:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def aufnehmen(datei, zu):
    data = json.load(open(datei, encoding='utf-8'))
    if data.get('type') != FILE_TYPE:
        sys.exit(f'{datei}: keine Lieder-Datei im Aufbau v3')
    for s in data['songs']:
        if s['id'] not in zu:
            sys.exit(f'{s["id"]}: fehlt in tools/freie_lieder.tsv')
        for r in rechte(s):
            if not r or r.get('status') not in FREE:
                sys.exit(f'{s["id"]}: nicht als frei bestätigt ({(r or {}).get("status", "ohne Angabe")}) – nichts veröffentlicht')
        song = {k: s[k] for k in FELDER if k in s}
        dump({'type': FILE_TYPE, 'version': 3, 'created': data.get('created', ''), 'lists': [], 'songs': [song]},
             os.path.join(OUT, zu[s['id']][0], s['id'] + '.json'))


def erste_zeile(song):
    zeilen = [z.strip() for z in song['versions'][0]['lyrics'].split('\n')]
    return next((z for z in zeilen if z and not re.fullmatch(r'(strophe|refrain|chorus|vers|verse)?\s*\d*[.:]?', z, re.I)), '')


def katalog(zu):
    lieder = []
    for sid, (sam, grp, spr, themen) in zu.items():
        path = os.path.join(OUT, sam, sid + '.json')
        if not os.path.exists(path):
            print('Noch keine Datei:', sid)
            continue
        s = json.load(open(path, encoding='utf-8'))['songs'][0]
        arr = [a for v in s['versions'] for a in v.get('arrangements', [])]
        namen = {a['name'] for a in arr}
        notes = ' '.join(r.get('note', '') for r in rechte(s))
        e = {'id': sid, 't': s['title'], 'w': s.get('writers', ''), 'f': erste_zeile(s), 's': sam, 'g': grp, 'l': spr, 'th': themen,
             'u': s.get('updated', ''), 'b': os.path.getsize(path)}
        nr = re.search(r'Reformierten Gesangbuch Nr\.\s*(\d+)', notes)
        if nr:
            e['rg'] = int(nr[1])
        e['m'] = [k for k, ok in (('noten', any(a.get('musicxml') for a in arr)), ('zwei', '2-stimmig' in namen),
                                  ('chor', bool(namen & {'SATB', 'SAB'})), ('akkorde', any(a.get('chords') for a in arr))) if ok]
        lic = [c for c in ('CC BY-NC 4.0', 'CC BY 4.0') if c in notes]
        if lic:
            e['c'] = lic
        lieder.append(e)
    lieder.sort(key=lambda e: e['id'])
    paare = lambda l: [{'id': k, 'name': n} for k, n in l]
    dump({'type': 'lyrics-liste-katalog', 'version': 1,
          'sammlungen': [{'id': k, 'name': n, 'liste': LISTEN[k], 'gruppen': paare(GRUPPEN[k])} for k, n in SAMMLUNGEN],
          'sprachen': paare(SPRACHEN), 'themen': paare(THEMEN), 'lieder': lieder}, os.path.join(OUT, 'katalog.json'))
    for sam, _ in SAMMLUNGEN:   # was nicht (mehr) zugeordnet ist, melden, nicht löschen
        d = os.path.join(OUT, sam)
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if zu.get(f[:-5], ('',))[0] != sam:
                print('Nicht im Katalog:', sam + '/' + f)
    print(len(lieder), 'Lieder im Katalog')


if __name__ == '__main__':
    z = zuordnung()
    for datei in sys.argv[1:]:
        aufnehmen(datei, z)
    katalog(z)
