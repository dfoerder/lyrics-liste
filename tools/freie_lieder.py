#!/usr/bin/env python3
"""Gemeinfreie Lieder für den Download in der App aufbereiten (öffentlich, Ordner dev/lieder).

  python3 tools/freie_lieder.py <lieder-datei.json> …   Lieder aufnehmen oder erneuern, Katalog neu schreiben
  python3 tools/freie_lieder.py                         nur den Katalog neu schreiben

Aufgenommen wird nur, was in tools/freie_lieder.tsv einer Sammlung zugeordnet ist und bei Lied, Versionen
und Arrangements den Rechte-Status „gemeinfrei“, „frei“ oder „ki“ hat. Alles andere bricht ab: Der Ordner ist öffentlich,
geschützte Texte gehören nie hinein.

Je Lied entsteht dev/lieder/<sammlung>/<id>.json (eine ganz normale Lieder-Datei), dazu dev/lieder/katalog.json mit den
Angaben zum Stöbern (ohne Texte und Noten), damit die App nicht alles laden muss. Zusätzlich die Noten für MuseScore & Co.:
dev/lieder/musicxml/<sammlung>/<id>[-<version>]-<arrangement>.musicxml, mit Urhebern, Rechten und Lizenz im Dateikopf.

Dazu dev/lieder/klein/<sammlung>/<id>.json: dasselbe ohne Noten (Text und Akkorde), damit die App dafür nicht die grosse Datei holen muss.

Urheber und Erscheinungsjahre stehen in tools/freie_lieder_angaben.tsv (eine Zeile je Lied und Version). Das Skript trägt sie bei
jedem Lauf als `credits` in die Lieder ein; ändert sich etwas, bekommt das Lied einen neuen Textstand (`updated`). Was keine
Quelle hat, heisst dort „unbekannt“, ungefähre Jahre „um …“, „vor …“ oder „spätestens …“ (Todesjahr oder frühester bekannter Druck).
"""
import datetime, json, os, re, sys, unicodedata
from xml.sax.saxutils import escape

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
OUT = os.path.join(ROOT, 'dev', 'lieder')
TSV = os.path.join(ROOT, 'tools', 'freie_lieder.tsv')
ANGABEN = os.path.join(ROOT, 'tools', 'freie_lieder_angaben.tsv')
FILE_TYPE = 'lyrics-liste-sammlung-v3'
FREE = {'gemeinfrei', 'frei', 'ki'}

SAMMLUNGEN = [('kirchenlieder-de', 'Deutsche Kirchenlieder'), ('kirchenlieder-en', 'Englische Kirchenlieder'),
              ('weihnachten-de', 'Deutsche Weihnachtslieder'), ('weihnachten-en', 'Englische Weihnachtslieder'),
              ('volkslieder-de', 'Deutsche Volkslieder'), ('volkslieder-ch', 'Schweizer Volkslieder'),
              ('volkslieder-fr-it', 'Französische und italienische Volkslieder')]
SPRACHEN = [('de', 'Deutsch'), ('gsw', 'Schweizerdeutsch'), ('fr', 'Französisch'), ('it', 'Italienisch'), ('en', 'Englisch')]
THEMEN = [('abendmahl', 'Abendmahl'), ('ewigkeit', 'Abschied und Ewigkeit'), ('advent', 'Advent'), ('beruf', 'Arbeit und Alpleben'),
          ('erzaehlung', 'Balladen und Erzähllieder'), ('sendung', 'Gemeinde und Nachfolge'), ('glaube', 'Glaube und Umkehr'),
          ('gottesdienst', 'Gottesdienst und Bibel'), ('heimat', 'Heimat und Berge'), ('jahreswechsel', 'Jahreswechsel'),
          ('kinder', 'Kinder'), ('lebensweisheit', 'Lebensweisheit'), ('liebe', 'Liebe'), ('lob', 'Lob und Dank'),
          ('tageszeit', 'Morgen und Abend'), ('schoepfung', 'Natur und Jahreszeiten'), ('ostern', 'Ostern und Auffahrt'),
          ('passion', 'Passion'), ('pfingsten', 'Pfingsten'), ('psalmen', 'Psalmen'), ('humor', 'Scherz und Geselligkeit'),
          ('geschichte', 'Soldaten und Geschichte'), ('spiritual', 'Spirituals und Folk Hymns'), ('taufe', 'Taufe'),
          ('trauung', 'Trauung'), ('vertrauen', 'Vertrauen und Trost'), ('wandern', 'Wandern und Reisen'), ('weihnachten', 'Weihnachten')]
STATUS = {'gemeinfrei': 'Gemeinfrei', 'frei': 'Freie Lizenz', 'ki': 'Neuer Satz mit Hilfe von KI'}
LIZENZEN = {'CC BY-NC 4.0': 'https://creativecommons.org/licenses/by-nc/4.0/', 'CC BY 4.0': 'https://creativecommons.org/licenses/by/4.0/'}
FELDER = ('id', 'title', 'writers', 'updated', 'rights', 'versions')


def zuordnung():
    out = {}
    with open(TSV, encoding='utf-8') as f:
        next(f)
        for n, line in enumerate(f, 2):
            if not line.strip():
                continue
            sid, sam, spr, themen = line.rstrip('\n').split('\t')
            themen = [t for t in themen.split(',') if t]
            ok = (re.fullmatch(r'[a-z0-9-]+', sid) and sid not in out and sam in dict(SAMMLUNGEN)
                  and spr in dict(SPRACHEN) and themen and all(t in dict(THEMEN) for t in themen))
            if not ok:
                sys.exit(f'{TSV}, Zeile {n}: ungültige oder doppelte Zuordnung ({sid})')
            out[sid] = (sam, spr, themen)
    return out


def angaben():
    """(id, Version) → Angaben; Version leer, wenn das Lied nur eine hat."""
    out = {}
    with open(ANGABEN, encoding='utf-8') as f:
        namen = next(f).rstrip('\n').split('\t')
        for n, line in enumerate(f, 2):
            w = [x.strip() for x in line.rstrip('\n').split('\t')]
            z = dict(zip(namen, w))
            if len(w) != len(namen) or (w[0], w[1]) in out or not all(z[k] for k in ('text', 'textjahr', 'melodie', 'melodiejahr', 'quelle')):
                sys.exit(f'{ANGABEN}, Zeile {n}: unvollständig oder doppelt ({w[0]})')
            out[w[0], w[1]] = z
    return out


def mit_angaben(song, tab):
    """Trägt die Urheberangaben ein. Reihenfolge der Felder wie in der App (parseVersion). → geändert?"""
    vorher = json.dumps(song, ensure_ascii=False)
    for v in song['versions']:
        z = tab.get((song['id'], v['name'] if len(song['versions']) > 1 else ''))
        if not z:
            sys.exit(f'{song["id"]}: Version „{v["name"]}“ fehlt in tools/freie_lieder_angaben.tsv')
        rest = {k: v.pop(k) for k in ('chords', 'arrangements') if k in v}
        v.pop('credits', None)
        v['credits'] = {'text': z['text'], 'textYear': z['textjahr'], 'melody': z['melodie'], 'melodyYear': z['melodiejahr']}
        v.update(rest)
        for i, a in enumerate(rest.get('arrangements', [])):
            c = None
            if a['name'] == '2-stimmig':
                c = {'arranger': '2. Stimme: Claude (KI)', 'year': '2026'}
            elif a['name'] != 'Melodie':
                if not z['satz']:
                    sys.exit(f'{song["id"]}: Angabe zum Satz „{a["name"]}“ fehlt')
                c = {'arranger': z['satz'], 'year': z['satzjahr'] or 'unbekannt'}
            neu = {k: a[k] for k in ('name', 'rights') if k in a}
            if c:
                neu['credits'] = c
            neu.update({k: x for k, x in a.items() if k not in ('name', 'rights', 'credits')})
            rest['arrangements'][i] = neu
    return json.dumps(song, ensure_ascii=False) != vorher


def wer_wann(wer, jahr):
    if not jahr:
        return wer
    jahr = 'Jahr unbekannt' if jahr == 'unbekannt' else jahr
    return f'{wer}, {jahr}' if wer.endswith(')') else f'{wer} ({jahr})'


def rechte(song):
    """Alle Rechte-Angaben eines Liedes; das Lied und jedes Arrangement müssen eine haben."""
    out = [song.get('rights')]
    for v in song['versions']:
        if v.get('rights'):
            out.append(v['rights'])
        out += [a.get('rights') for a in v.get('arrangements', [])]
    return out


def dump(obj, path):
    schreiben(json.dumps(obj, ensure_ascii=False, separators=(',', ':')) + '\n', path)


def schreiben(text, path):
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


def slug(s):
    s = s.lower()
    for a, b in (('ä', 'ae'), ('ö', 'oe'), ('ü', 'ue'), ('ß', 'ss')):
        s = s.replace(a, b)
    s = unicodedata.normalize('NFD', s)
    return re.sub(r'[^a-z0-9]+', '-', ''.join(c for c in s if not unicodedata.combining(c))).strip('-')


def dateikopf(song, version, arr):
    """<identification>: Urheber, Rechte samt Lizenz-Adresse und Quelle – die Datei kann einzeln weitergegeben werden."""
    lied = version.get('rights') or song['rights']
    note, anote = lied.get('note', ''), arr['rights'].get('note', '')
    # Die Gitarrenakkorde stehen nicht in der Notendatei
    anote = re.sub(r'\s*((Gitarrena|A)kkorde neu gesetzt|Gitarrenakkorde nach [^.]*) mit Hilfe von KI\.?', '', anote).replace('2. Stimme und Gitarrenakkorde neu', '2. Stimme neu')
    anote = anote.replace('2. Stimme und Akkorde neu', '2. Stimme neu').rstrip()
    if anote and anote[-1] not in '.!?':
        anote += '.'
    # Lied mit zwei Melodien: „Hamburg: Text: … — Rockingham: Text: …“, nur der Teil dieser Version gilt
    for teil in note.split(' — '):
        if teil.startswith(version['name'] + ': '):
            note = teil[len(version['name']) + 2:]
    c, ac = version['credits'], arr.get('credits')
    urheber = [('lyricist', wer_wann(c['text'], c['textYear'])), ('composer', wer_wann(c['melody'], c['melodyYear']))]
    if ac:
        urheber.append(('arranger', wer_wann(ac['arranger'], ac['year'])))
    rechte_text = STATUS[arr['rights']['status']] + (': ' + anote if anote else '')
    urls = [u for k, u in LIZENZEN.items() if k in anote]
    if urls:
        rechte_text += ' Lizenz: ' + ', '.join(urls)
    return ('<identification>' + ''.join(f'<creator type="{k}">{escape(v)}</creator>' for k, v in urheber)
            + f'<rights>{escape(rechte_text)}</rights>' + (f'<source>{escape(note)}</source>' if note else '') + '</identification>\n')


def musicxml(song, sam):
    """Je Version und Arrangement eine eigene Notendatei. → Pfade"""
    out = []
    for v in song['versions']:
        for a in v.get('arrangements', []):
            if not a.get('musicxml'):
                continue
            teile = [song['id']] + ([slug(v['name'])] if len(song['versions']) > 1 else []) + [slug(a['name'])]
            xml = re.sub(r'<identification>.*?</identification>\s*', '', a['musicxml'], count=1, flags=re.S)
            if xml.count('<part-list>') != 1:
                sys.exit(f'{song["id"]}: unerwarteter Aufbau der Noten')
            path = os.path.join(OUT, 'musicxml', sam, '-'.join(teile) + '.musicxml')
            if path in out:
                sys.exit(f'{song["id"]}: zwei Notendateien mit gleichem Namen')
            schreiben(xml.replace('<part-list>', dateikopf(song, v, a) + '<part-list>'), path)
            out.append(path)
    return out


def erste_zeile(song):
    zeilen = [z.strip() for z in song['versions'][0]['lyrics'].split('\n')]
    return next((z for z in zeilen if z and not re.fullmatch(r'(strophe|refrain|chorus|vers|verse)?\s*\d*[.:]?', z, re.I)), '')


def klein(song):
    """Dasselbe Lied nur mit Text und Gitarrenakkorden, ohne Noten – für „Nur Text“ und „Text und Akkorde“ beim Laden in der App.
    Vom ersten Arrangement mit Akkorden bleiben Name, Rechte und Urheber (der Vermerk gilt auch für die Akkorde), die Akkorde kommen
    an die Version. partial: Es fehlt etwas, die App nimmt deshalb vorhandene Noten nicht weg und kann sie später ergänzen."""
    versions = []
    for v in song['versions']:
        a = next((a for a in v.get('arrangements', []) if a.get('chords')), None)
        chords = v.get('chords') or (a or {}).get('chords') or []
        n = {k: x for k, x in v.items() if k not in ('arrangements', 'chords')}
        if chords:
            n['chords'] = chords
            if a:
                n['arrangements'] = [{k: a[k] for k in ('name', 'rights', 'credits') if a.get(k)}]
        versions.append(n)
    return {**song, 'partial': True, 'versions': versions}


def katalog(zu):
    lieder, noten, tab, neu = [], set(), angaben(), 0
    jetzt = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    for sid, (sam, spr, themen) in zu.items():
        path = os.path.join(OUT, sam, sid + '.json')
        if not os.path.exists(path):
            print('Noch keine Datei:', sid)
            continue
        datei = json.load(open(path, encoding='utf-8'))
        s = datei['songs'][0]
        if mit_angaben(s, tab):
            s['updated'] = jetzt
            dump(datei, path)
            neu += 1
        noten.update(musicxml(s, sam))
        kpath = os.path.join(OUT, 'klein', sam, sid + '.json')
        dump({**datei, 'songs': [klein(s)]}, kpath)
        arr = [a for v in s['versions'] for a in v.get('arrangements', [])]
        namen = {a['name'] for a in arr}
        notes = ' '.join(r.get('note', '') for r in rechte(s))
        e = {'id': sid, 't': s['title'], 'w': s.get('writers', ''), 'f': erste_zeile(s), 's': sam, 'l': spr, 'th': themen,
             'u': s.get('updated', ''), 'b': os.path.getsize(path), 'k': os.path.getsize(kpath)}
        nr = re.search(r'Reformierten Gesangbuch Nr\.\s*(\d+)', notes)
        if nr:
            e['rg'] = int(nr[1])
        e['m'] = [k for k, ok in (('noten', any(a.get('musicxml') for a in arr)), ('zwei', '2-stimmig' in namen),
                                  ('chor', bool(namen & {'4-stimmig', '3-stimmig'})), ('akkorde', any(a.get('chords') for a in arr))) if ok]
        lic = [c for c in ('CC BY-NC 4.0', 'CC BY 4.0') if c in notes]
        if lic:
            e['c'] = lic
        lieder.append(e)
    lieder.sort(key=lambda e: e['id'])
    paare = lambda l: [{'id': k, 'name': n} for k, n in l]
    dump({'type': 'lyrics-liste-katalog', 'version': 1,
          'sammlungen': [{'id': k, 'name': n, 'liste': n + ' (gemeinfrei)'} for k, n in SAMMLUNGEN],
          'sprachen': paare(SPRACHEN), 'themen': paare(THEMEN), 'lieder': lieder}, os.path.join(OUT, 'katalog.json'))
    for sam, _ in SAMMLUNGEN:   # was nicht (mehr) zugeordnet ist, melden, nicht löschen
        d = os.path.join(OUT, sam)
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if zu.get(f[:-5], ('',))[0] != sam:
                print('Nicht im Katalog:', sam + '/' + f)
        d = os.path.join(OUT, 'klein', sam)
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if zu.get(f[:-5], ('',))[0] != sam:
                print('Nicht im Katalog:', 'klein/' + sam + '/' + f)
        d = os.path.join(OUT, 'musicxml', sam)
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if os.path.join(d, f) not in noten:
                print('Notendatei ohne Lied:', sam + '/' + f)
    for sid in sorted({k for k, _ in tab} - set(zu)):
        print('Angaben ohne Lied:', sid)
    print(neu, 'Lieder mit neuen Angaben,', len(lieder), 'Lieder im Katalog,', len(noten), 'Notendateien')


if __name__ == '__main__':
    z = zuordnung()
    for datei in sys.argv[1:]:
        aufnehmen(datei, z)
    katalog(z)
