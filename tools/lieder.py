#!/usr/bin/env python3
"""Pflegt die private Lieder-Sammlung der Lyrics-Liste (privat/familien-lieder.json).

Songtexte kommen aus der Zwischenablage (oder --text-datei) und werden nie
ausgegeben – das Skript meldet nur Zusammenfassungen (Abschnitte, Zeilenzahlen,
entfernte Zeilen). Zum Ansehen gibt es `vorschau` (HTML im Browser).

Befehle:
  hinzufuegen   Lied aus der Zwischenablage formatieren und speichern
  bearbeiten    Angaben (Titel, Songwriter, Interpret, Jahr) ändern
  entfernen     Lied löschen (auch aus allen Listen)
  liste         Lieder einer Liste hinzufügen/entfernen, Liste löschen
  uebersicht    Alle Lieder und Listen (ohne Text)
  noten         Noten (GIF/PNG/JPEG/PDF) an ein Lied hängen oder entfernen
  stimmen       MIDI-Dateien je Stimme (Sopran, Alt, …) zum Üben anhängen oder entfernen
  vorschau      Formatierte Texte als HTML im Browser öffnen
  export        Datei für den Versand erzeugen (privat/versand/…)
"""
import argparse
import base64
import datetime
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FILE = ROOT / 'privat' / 'familien-lieder.json'
FILE_TYPE = 'lyrics-liste-sammlung-v3'   # wie in der App: Lieder mit Versionen (ältere App-Stände lehnen sie ab)
FILE_TYPES = (FILE_TYPE, 'lyrics-liste-sammlung')   # alte flache Dateien werden weiter gelesen
UTF8_ENV = dict(os.environ, LANG='en_US.UTF-8', LC_ALL='en_US.UTF-8')


class Fehler(Exception):
    pass


# ---------------------------------------------------------------- Sammlung

def empty_collection():
    return {'type': FILE_TYPE, 'version': 3, 'created': today(), 'lists': [], 'songs': []}


# ---------------------------------------------------------------- Aufbau eines Liedes (seit 15.12.2026)
# In der Datei: Lied {id, title, writers, rights?, tags, updated, versions}
#   Version {name, performer, year, lyrics, link?, writers?, rights?, from?, credits?, chords?, arrangements?}
#     Akkorde {name, chords, capo?}   (gelten für alle Arrangements der Version, seit 29.12.2026)
#     Arrangement {name, rights?, credits?, musicxml?, voices?, scores?, chords?}   (chords nur bei abweichenden Harmonien)
# In Dateien stehen die Akkorde der Version zusätzlich an jedem Arrangement (expand_chords), weil ältere App-Stände nur
# diese lesen; share_chords fasst sie beim Lesen wieder zusammen. Beides genau wie shareChords/expandChords in der App.
# Die Befehle hier arbeiten wie bisher mit einem flachen Lied: erste Version (performer, year, lyrics, link),
# erstes Arrangement (scores, voices, musicxml, Name in arrangementName), die ersten Akkorde der Version (chords, capo)
# und die weiteren Arrangements der ersten Version in arrangements (chords nur, wenn sie eigene haben).
# Eigene Akkorde des ersten Arrangements liegen in _rest.main_chords.
# Angaben nur der ersten Version (writers, rights, from, credits) liegen in _rest.version_fields, credits des ersten
# Arrangements in _rest.main_credits (credits = Urheber und Jahre, siehe CLAUDE.md).
# Rechte (rights = {status?, note?}): am Lied in rights, am ersten Arrangement flach in arrangementRights.
# Weitere Versionen und Akkord-Varianten liegen unverändert in _rest. load() macht flach, save() baut zurück.

DEFAULT_NAME = 'Standard'
MEDIA_KEYS = ('scores', 'voices', 'musicxml')
VERSION_FIELDS = ('writers', 'rights', 'from', 'credits')   # an der Version, hier nur durchgereicht
RIGHTS = {'gemeinfrei': 'Gemeinfrei', 'geschuetzt': 'Urheberrechtlich geschützt (©)', 'eigen': 'Eigenes Werk',
          'ki': 'Eigenes Werk, mit Hilfe von KI',
          'erlaubnis': 'Geschützt, mit Erlaubnis / Lizenz', 'frei': 'Freie Lizenz', 'unklar': 'Unklar'}   # wie in der App


def rights_text(r):
    return ' · '.join(x for x in (RIGHTS.get((r or {}).get('status')), (r or {}).get('note')) if x)


def plain_name(n):
    """„SATB“/„SAB“ → „4-stimmig“/„3-stimmig“ (Entscheid 29.12.2026, wie plainArrangementName in der App)."""
    return re.sub(r'(?<!\w)(SATB|SAB)(?!\w)', lambda m: '4-stimmig' if len(m[1]) == 4 else '3-stimmig', n or '', flags=re.I)


def plain_names(s):
    if s.get('arrangementName'):
        s['arrangementName'] = plain_name(s['arrangementName'])
    for v in [s] + list(s.get('versions') or []):
        for a in v.get('arrangements') or []:
            if a.get('name'):
                a['name'] = plain_name(a['name'])


def _filled(a):
    return any(a.get(k) for k in MEDIA_KEYS + ('rights', 'credits', 'chords'))


def share_chords(v):
    """Akkorde einmal an die Version; Arrangements behalten nur abweichende eigene (siehe shareChords in der App)."""
    def keys(chords):
        return [(c.get('name') or DEFAULT_NAME, c.get('chords'), c.get('capo') or 0) for c in chords]
    arrs = [{k: x for k, x in a.items() if k != 'chords' or x} for a in v.get('arrangements') or []]
    if isinstance(v.get('chords'), list):
        shared = v['chords']

        def same(own, base):
            return keys(own) == keys(base)
    else:
        def same(own, base):
            return set(keys(own)) <= set(keys(base))
        with_chords = [a for a in arrs if a.get('chords')]
        with_notes = [a for a in with_chords if any(a.get(k) for k in MEDIA_KEYS + ('rights', 'credits'))]
        shared, best = [], 0
        for a in with_notes or with_chords:
            n = sum(same(x['chords'], a['chords']) for x in with_chords)
            if n > best:
                shared, best = a['chords'], n
    for a in arrs:
        if a.get('chords') and same(a['chords'], shared):
            del a['chords']
    filled = [a for a in arrs if _filled(a)]
    needed = next((a for a in arrs if not _filled(a)), None) if shared and filled and all(a.get('chords') for a in filled) else None
    arrs = [a for a in arrs if _filled(a) or a is needed]
    out = {k: x for k, x in v.items() if k not in ('chords', 'arrangements')}
    if shared or any(a.get('chords') for a in arrs):
        out['chords'] = shared
    if arrs:
        out['arrangements'] = arrs
    return out


def expand_chords(v):
    if not v.get('chords'):
        return v
    arrs = v.get('arrangements') or [{'name': DEFAULT_NAME}]
    return {**v, 'arrangements': [a if a.get('chords') else {**a, 'chords': v['chords']} for a in arrs]}


def flatten_song(s):
    plain_names(s)
    if not isinstance(s.get('versions'), list) or not s['versions']:
        return s                                    # alte flache Datei
    out = {k: s[k] for k in ('id', 'title', 'writers', 'rights', 'partial', 'tags', 'updated', 'edited') if k in s}
    v = share_chords(s['versions'][0])
    out.update(performer=v.get('performer', ''), year=v.get('year', ''), lyrics=v.get('lyrics', ''))
    if v.get('link'):
        out['link'] = v['link']
    arrs = v.get('arrangements') or []
    fields = {k: v[k] for k in VERSION_FIELDS if v.get(k)}
    rest = {'version': v.get('name') or DEFAULT_NAME, 'versions': [share_chords(x) for x in s['versions'][1:]], 'chords_name': DEFAULT_NAME, 'chords_more': []}
    if arrs:
        a = arrs[0]
        out.update({k: a[k] for k in MEDIA_KEYS if a.get(k)})
        if a.get('rights'):
            out['arrangementRights'] = a['rights']
        if a.get('name') and a['name'] != DEFAULT_NAME:
            out['arrangementName'] = a['name']
        if a.get('chords'):
            rest['main_chords'] = a['chords']
        if a.get('credits'):
            rest['main_credits'] = a['credits']
        if arrs[1:]:
            out['arrangements'] = [dict(x) for x in arrs[1:]]
    if fields:
        rest['version_fields'] = fields
    ch = v.get('chords') or []
    if ch:
        out['chords'] = ch[0]['chords']
        if ch[0].get('capo'):
            out['capo'] = ch[0]['capo']
        rest['chords_name'] = ch[0].get('name') or DEFAULT_NAME
        rest['chords_more'] = ch[1:]
    out['_rest'] = rest
    return out


def fold_song(s):
    """Flaches Arbeitsobjekt → Lied im neuen Aufbau. Akkorde, die nicht (mehr) zum Text passen, fallen weg."""
    rest = s.get('_rest') or {}
    lyrics = s.get('lyrics', '')

    def fitting(chords, where):
        ok = [c for c in chords if c.get('chords') and strip_chords(c['chords']) == lyrics]
        if len(ok) < len(chords):
            print(f'HINWEIS: {s.get("id")}: {len(chords) - len(ok)} Akkord-Variante(n) bei {where} passen nicht zum Text und fallen weg.')
        return ok
    main = {'name': s.get('arrangementName') or DEFAULT_NAME}
    main.update({k: s[k] for k in MEDIA_KEYS if s.get(k)})
    if s.get('arrangementRights'):
        main['rights'] = s['arrangementRights']
    if rest.get('main_credits'):
        main['credits'] = rest['main_credits']
    chords = ([{'name': rest.get('chords_name') or DEFAULT_NAME, 'chords': s['chords'], **({'capo': s['capo']} if s.get('capo') else {})}]
              if s.get('chords') else []) + list(rest.get('chords_more') or [])
    chords = fitting(chords, 'der Version')
    if rest.get('main_chords'):
        main['chords'] = fitting(rest['main_chords'], main['name'])
    arrs = [main]
    for a in s.get('arrangements') or []:
        a = dict(a)
        if a.get('chords'):
            a['chords'] = fitting(a['chords'], a.get('name'))
        arrs.append(a)
    v = {'name': rest.get('version') or DEFAULT_NAME, 'performer': s.get('performer', ''), 'year': s.get('year', ''), 'lyrics': lyrics}
    if s.get('link'):
        v['link'] = s['link']
    v.update(rest.get('version_fields') or {})
    v = share_chords({**v, 'chords': chords, 'arrangements': arrs})
    out = {k: s[k] for k in ('id', 'title', 'writers', 'rights', 'partial', 'tags', 'updated') if k in s}
    out.setdefault('writers', '')
    out['versions'] = [expand_chords(x) for x in [v] + list(rest.get('versions') or [])]
    return out


def export_song(s):
    """Für die Versanddatei: Lied im neuen Aufbau (ohne edited)."""
    return {k: v for k, v in fold_song(s).items() if k != 'edited'}


def stored(data):
    """Sammlung so, wie sie in die Datei kommt (Lieder im neuen Aufbau)."""
    return dict(data, type=FILE_TYPE, version=3, songs=[fold_song(s) for s in data['songs']])


def today():
    return datetime.date.today().isoformat()


def now_stamp():
    """Zeitstempel der Textfassung (UTC, wie in der App) – zeigt beim Import, welche Fassung neuer ist."""
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def stamp_time(s):
    try:
        return datetime.datetime.strptime(s or '', '%Y-%m-%dT%H:%M:%SZ')
    except ValueError:
        return datetime.datetime.min


CONTENT_KEYS = ('title', 'performer', 'writers', 'year', 'lyrics', 'chords', 'capo')


def same_content(a, b):
    return all((a.get(k) or '') == (b.get(k) or '') for k in CONTENT_KEYS)


def stamp(song, old=None):
    """Neuer Zeitstempel, wenn sich Text oder Angaben gegenüber old geändert haben."""
    if old is not None and same_content(song, old) and old.get('updated'):
        song['updated'] = old['updated']
    else:
        song['updated'] = now_stamp()


def load(path):
    if not path.exists():
        return empty_collection()
    data = json.loads(path.read_text(encoding='utf-8'))
    if data.get('type') not in FILE_TYPES:
        raise Fehler(f'{path} ist keine Lieder-Sammlung.')
    data.setdefault('lists', [])
    data.setdefault('songs', [])
    data['songs'] = [flatten_song(s) for s in data['songs']]
    return data


def save(path, data):
    data['created'] = today()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(stored(data), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def find_song(data, song_id):
    for s in data['songs']:
        if s['id'] == song_id:
            return s
    return None


def require_song(data, song_id):
    s = find_song(data, song_id)
    if not s:
        raise Fehler(f'Kein Lied mit der id "{song_id}". `uebersicht` zeigt alle ids.')
    return s


def find_list(data, name):
    key = slugify(name)
    for l in data['lists']:
        if l['id'] == key or l['name'].casefold() == name.casefold():
            return l
    return None


def tag_names(data, song):
    """Tags eines Liedes als „Kategorie: Name“, alphabetisch."""
    cats = {c['id']: c['name'] for c in data.get('tagCategories', [])}
    tags = {t['id']: t for t in data.get('tags', [])}
    return sorted(f'{cats.get(tags[i]["categoryId"], "?")}: {tags[i]["name"]}' for i in song.get('tags', []) if i in tags)


def merge_tag_defs(data, incoming, tag_ids):
    """Tag-Definitionen (und ihre Kategorien) aus der App-Datei ergänzen; vorhandene bleiben."""
    new_tags = [t for t in incoming.get('tags') or [] if t.get('id') in tag_ids]
    if not new_tags:
        return
    have_tags = {t['id'] for t in data.setdefault('tags', [])}
    have_cats = {c['id'] for c in data.setdefault('tagCategories', [])}
    for t in new_tags:
        if t['id'] not in have_tags:
            data['tags'].append({'id': t['id'], 'name': t['name'], 'categoryId': t['categoryId']})
            have_tags.add(t['id'])
    need = {t['categoryId'] for t in new_tags}
    for c in incoming.get('tagCategories') or []:
        if c.get('id') in need and c['id'] not in have_cats:
            data['tagCategories'].append({'id': c['id'], 'name': c['name']})
            have_cats.add(c['id'])


def slugify(text):
    text = text.replace('ß', 'ss')
    for a, b in (('ä', 'ae'), ('ö', 'oe'), ('ü', 'ue'), ('Ä', 'Ae'), ('Ö', 'Oe'), ('Ü', 'Ue')):
        text = text.replace(a, b)
    text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')


def lieder(n):
    return f'{n} Lied' if n == 1 else f'{n} Lieder'


def song_line(s):
    extra = ' · '.join(x for x in (s.get('performer'), s.get('year')) if x)
    return f'"{s["title"]}"' + (f' – {extra}' if extra else '')


# ---------------------------------------------------------------- Formatieren

SECTION_NAMES = [
    (r'pre-?chorus|prechorus|pre-?refrain', 'Pre-Chorus'),
    (r'verse|vers|strophe', 'Strophe'),
    (r'chorus|refrain|kehrvers', 'Refrain'),
    (r'bridge', 'Bridge'),
    (r'intro', 'Intro'),
    (r'outro|ending|ende|schluss|tag|coda', 'Schluss'),
    (r'interlude|zwischenspiel|zwischenteil|instrumental', 'Zwischenteil'),
]
LABEL_RE = re.compile(
    r'^[\[\(]?\s*(' + '|'.join(p for p, _ in SECTION_NAMES) + r')\s*(\d+)?\s*[\]\)]?'
    r'\s*(?:[\(\[]?\s*(?:(\d+)\s*[x×]|[x×]\s*(\d+))\s*[\)\]]?)?\s*:?\s*$', re.I)

CHORD = (r'[A-H](?:#|b|♯|♭)?(?:maj|min|dim|aug|sus|add|m|M|°|\+)?\d*'
         r'(?:(?:sus|add|maj|b|#)\d+)*(?:/[A-H](?:#|b|♯|♭)?)?')
CHORD_RE = re.compile(CHORD)
CHORD_FILLER = {'|', '||', '/', '-', '–', '(', ')', '.', '..', '...', 'N.C.', 'NC'}
INLINE_CHORD_RE = re.compile(r'\[(' + CHORD + r')\]')
REPEAT_TAIL_RE = re.compile(r'\s*[\(\[]\s*(?:(\d+)\s*[x×]|[x×]\s*(\d+))\s*[\)\]]\s*$|\s+(?:(\d+)[x×]|[x×](\d+))\s*$')

FOOTER_START_RE = re.compile(
    r'^(ccli|©|\(c\)|copyright|for use solely|nur zur verwendung|alle rechte|all rights reserved)', re.I)
# Nur mit Doppelpunkt bzw. "by" direkt dahinter – "Musik von Engeln …" ist eine Liedzeile
CREDIT_RE = re.compile(
    r'^(words (?:and|&) music|text (?:und|&) musik|worte (?:und|&) musik|words|music|lyrics|'
    r'text|worte|melodie|musik|übersetzung|übertragung|translation)\s*(?::|by\b)', re.I)
HINT_NAMES = {'writers': 'Songwriter', 'jahr_copyright': '© Jahr', 'ccli_nummer': 'CCLI'}
PAGE_RE = re.compile(r'^(seite|page)\s*\d+(\s*(von|of|/)\s*\d+)?$', re.I)
DIRECTIVE_RE = re.compile(r'^\{[^}]*\}$')


def is_chord_line(line):
    tokens = line.split()
    if not tokens:
        return False
    chords = 0
    for t in tokens:
        if CHORD_RE.fullmatch(t):
            chords += 1
        elif t not in CHORD_FILLER and not re.fullmatch(r'[\(\[]?[x×]?\d+[x×]?[\)\]]?', t):
            return False
    return chords > 0


def normalize_label(line):
    m = LABEL_RE.match(line.strip())
    if not m:
        return None
    word = m.group(1).lower()
    for pattern, name in SECTION_NAMES:
        if re.fullmatch(pattern, word):
            break
    label = name + (f' {m.group(2)}' if m.group(2) else '')
    rep = m.group(3) or m.group(4)
    return label + (f' ({rep}x)' if rep else '')


def comparable(text):
    return re.sub(r'[^a-z0-9äöüß]+', '', text.casefold())


def same_title(a, b):
    """Gleicher Liedtitel, Zusätze in Klammern wie "(Live)" ignoriert."""
    strip = lambda t: comparable(re.sub(r'[\(\[].*?[\)\]]', '', t))
    return strip(a) == strip(b)


def is_title_line(line, title):
    strip = lambda t: comparable(re.sub(r'[\(\[].*?[\)\]]', '', t))
    return comparable(line) == comparable(title) or strip(line) == strip(title)


def clean_lyrics(raw, title=''):
    """Formatiert einen eingefügten Songtext. Gibt (text, bericht) zurück."""
    report = {'akkordzeilen': 0, 'fusszeilen': [], 'titelzeile': False, 'sonstige': 0, 'hinweise': {}}
    text = raw.replace('\r\n', '\n').replace('\r', '\n').replace(' ', ' ').replace('\t', ' ')
    lines = [re.sub(r' {2,}', ' ', l).strip() for l in text.split('\n')]

    # Fußzeile (CCLI, ©, Nutzungsbedingungen …) ab der ersten Markierung in der zweiten Hälfte abschneiden
    nonblank = [i for i, l in enumerate(lines) if l]
    if nonblank:
        half = nonblank[len(nonblank) // 2]
        for i, l in enumerate(lines):
            if i >= half and FOOTER_START_RE.match(l):
                report['fusszeilen'] = [x for x in lines[i:] if x]
                lines = lines[:i]
                break

    out = []
    first_content = True
    for l in lines:
        if not l:
            out.append('')
            continue
        if first_content and title and is_title_line(l, title):
            report['titelzeile'] = True
            first_content = False
            continue
        first_content = False
        if CREDIT_RE.match(l):
            report['fusszeilen'].append(l)
            continue
        if PAGE_RE.match(l) or DIRECTIVE_RE.match(l):
            report['sonstige'] += 1
            continue
        if is_chord_line(l):
            report['akkordzeilen'] += 1
            continue
        label = normalize_label(l)
        if label:
            out.append(label)
            continue
        if INLINE_CHORD_RE.search(l):
            report['akkordzeilen'] += 1
            l = re.sub(r' {2,}', ' ', INLINE_CHORD_RE.sub('', l)).strip()
            if not l:
                continue
        m = REPEAT_TAIL_RE.search(l)
        if m:
            rep = next(g for g in m.groups() if g)
            l = l[:m.start()].rstrip() + f' ({rep}x)'
        out.append(l)

    # Songwriter-Zeile im SongSelect-Stil ("A | B | C") direkt vor der Fußzeile
    tail = [i for i, l in enumerate(out) if l]
    if tail and ' | ' in out[tail[-1]]:
        report['fusszeilen'].insert(0, out.pop(tail[-1]))

    # Leerzeilen: vor jedem Abschnittsnamen genau eine, direkt danach keine, sonst max. eine
    result = []
    for l in out:
        if l and normalize_label(l) == l:
            while result and result[-1] == '':
                result.pop()
            if result:
                result.append('')
            result.append(l)
        elif l == '':
            if result and result[-1] != '' and normalize_label(result[-1]) != result[-1]:
                result.append('')
        else:
            result.append(l)
    while result and result[-1] == '':
        result.pop()

    report['hinweise'] = footer_hints(report['fusszeilen'])
    return '\n'.join(result), report


def footer_hints(footer):
    hints = {}
    names = []
    for l in footer:
        m = CREDIT_RE.match(l)
        if ' | ' in l:
            parts = l.split('|')
        elif m:
            rest = re.sub(r'\(.*?\)|\b\d{4}\b', '', l[m.end():])
            parts = re.split(r',|&|\bund\b|\band\b|/', rest)
        else:
            parts = []
        for part in parts:
            name = part.strip(' .:;')
            if name and name not in names:
                names.append(name)
    if names:
        hints['writers'] = ', '.join(names)
    for l in footer:
        m = re.search(r'(?:©|\(c\)|copyright)\s*(\d{4})', l, re.I)
        if m and 'jahr_copyright' not in hints:
            hints['jahr_copyright'] = m.group(1)
        m = re.search(r'ccli[^0-9]*(?:song|lied)[^0-9]*(\d{4,9})', l, re.I)
        if m:
            hints['ccli_nummer'] = m.group(1)
    return hints


def describe(lyrics):
    """Abschnitte mit Zeilenzahlen – ohne den Text selbst."""
    sections, current, count = [], None, 0
    for l in lyrics.split('\n'):
        if l and normalize_label(l) == l:
            if current is not None or count:
                sections.append((current or '(ohne Namen)', count))
            current, count = l, 0
        elif l:
            count += 1
    if current is not None or count:
        sections.append((current or '(ohne Namen)', count))
    total = sum(c for _, c in sections)
    return total, sections


def stanza_sizes(lyrics):
    """Zeilen je Block zwischen Leerzeilen (Abschnittsnamen zählen nicht mit)."""
    blocks = [b for b in re.split(r'\n\s*\n', lyrics) if b.strip()]
    return [sum(1 for l in b.split('\n') if l.strip() and normalize_label(l) != l) for b in blocks]


IMAGE_TYPES = [(b'GIF87a', 'image/gif'), (b'GIF89a', 'image/gif'), (b'\x89PNG', 'image/png'),
               (b'\xff\xd8\xff', 'image/jpeg')]


PDF_SCALE = '2'   # 144 dpi


def image_uri(raw, name):
    mime = next((m for sig, m in IMAGE_TYPES if raw.startswith(sig)), None)
    if not mime:
        raise Fehler(f'{name} ist kein GIF-, PNG- oder JPEG-Bild und kein PDF.')
    if len(raw) > 1_000_000:
        print(f'WARNUNG: {name} ist {len(raw) // 1024} KB groß – die Lieder-Datei wird dadurch deutlich größer.')
    return f'data:{mime};base64,' + base64.b64encode(raw).decode('ascii')


def pdf_pages(path):
    """Jede PDF-Seite als PNG rendern (ganze Seite, ohne Zuschnitt) – siehe pdf_seiten.swift."""
    with tempfile.TemporaryDirectory() as tmp:
        res = subprocess.run(['swift', str(ROOT / 'tools' / 'pdf_seiten.swift'), str(path), tmp, PDF_SCALE],
                             capture_output=True, text=True)
        if res.returncode != 0:
            raise Fehler(f'PDF {path.name} konnte nicht in Bilder umgewandelt werden: {res.stderr.strip()[:300]}')
        pages = [Path(line) for line in res.stdout.split() if line.endswith('.png')]
        if not pages:
            raise Fehler(f'PDF {path.name} hat keine Seiten.')
        return [image_uri(pg.read_bytes(), f'{path.name} Seite {i + 1}') for i, pg in enumerate(pages)]


def read_scores(path):
    """Notenbild(er) unverändert als data-URIs (Taizé: nur Originalfassung erlaubt).
    Bilder werden Byte für Byte übernommen, PDFs seitenweise als PNG gerendert."""
    p = Path(path).expanduser()
    try:
        raw = p.read_bytes()
    except OSError as err:
        raise Fehler(f'Notendatei nicht lesbar: {err}')
    if raw.startswith(b'%PDF'):
        uris = pdf_pages(p)
        print(f'PDF {p.name}: {len(uris)} {"Seite" if len(uris) == 1 else "Seiten"} als Bild übernommen')
        return uris
    return [image_uri(raw, p.name)]


def scores_info(song):
    """z.B. '1 Seite, 42 KB' – ohne Bildinhalt."""
    scores = song.get('scores') or []
    if not scores:
        return ''
    size = sum(len(x) * 3 // 4 for x in scores) // 1024
    return f'{len(scores)} {"Seite" if len(scores) == 1 else "Seiten"}, {size} KB'


def read_input(args):
    if args.text_datei:
        try:
            return Path(args.text_datei).read_text(encoding='utf-8')
        except OSError as err:
            raise Fehler(f'Textdatei nicht lesbar: {err}')
    res = subprocess.run(['pbpaste'], capture_output=True, env=UTF8_ENV)
    return res.stdout.decode('utf-8', errors='replace')


# ---------------------------------------------------------------- Befehle

def cmd_hinzufuegen(args, data):
    raw = read_input(args)
    if not raw.strip():
        raise Fehler('Die Zwischenablage ist leer. Bitte den Liedtext kopieren und nochmal versuchen.')
    if raw.lstrip().startswith(('{', '[')) and '"type"' in raw:
        raise Fehler('In der Zwischenablage liegt JSON statt eines Liedtexts.')
    if re.fullmatch(r'\s*https?://\S+\s*', raw):
        raise Fehler('In der Zwischenablage liegt nur ein Link statt eines Liedtexts.')

    # Bei Kanons/Taizé-Gesängen ist die erste Zeile oft gleich dem Titel, gehört aber zum Text
    lyrics, rep = clean_lyrics(raw, '' if args.titelzeile_behalten else args.titel)
    song_id = args.id or slugify(args.titel + (' ' + args.interpret if args.interpret else ''))
    existing = find_song(data, song_id)
    if existing and not args.ersetzen:
        raise Fehler(f'Es gibt schon {song_line(existing)} (id {song_id}). '
                     'Mit --ersetzen aktualisieren oder mit --id eine andere id vergeben.')
    duplicate = next((s for s in data['songs'] if s.get('lyrics') == lyrics and s['id'] != song_id), None)

    # Beim Ersetzen bleiben Angaben erhalten, die nicht neu mitgegeben werden
    keep = existing or {}
    pick = lambda value, field: value.strip() if value is not None else keep.get(field, '')
    song = {'id': song_id, 'title': args.titel.strip(), 'writers': pick(args.songwriter, 'writers'),
            'performer': pick(args.interpret, 'performer'), 'year': pick(args.jahr, 'year'), 'lyrics': lyrics}
    scores = [u for f in args.noten for u in read_scores(f)] if args.noten else keep.get('scores', [])
    if scores:
        song['scores'] = scores
    if keep.get('voices'):
        song['voices'] = keep['voices']
    link = pick(args.link, 'link')
    if link:
        song['link'] = check_link(link)
    if keep.get('musicxml'):
        song['musicxml'] = keep['musicxml']
    keep_arrangements(song, keep)
    if keep.get('tags'):
        song['tags'] = keep['tags']
    if keep.get('chords'):
        if strip_chords(keep['chords']) == lyrics:
            song['chords'] = keep['chords']
            if keep.get('capo'):
                song['capo'] = keep['capo']
        else:
            print('HINWEIS: Die Akkorde wurden entfernt, weil sich der Text geändert hat.')

    total, sections = describe(lyrics)
    status = 'Probelauf – nichts gespeichert' if args.probelauf else ('aktualisiert' if existing else 'neu')
    print(f'{song_line(song)} (id: {song_id}) – {status}')
    if song['writers']:
        print(f'Songwriter: {song["writers"]}')
    if sections and any(name != '(ohne Namen)' for name, _ in sections):
        print(f'Text: {total} Zeilen in {len(sections)} Abschnitten: '
              + ', '.join(f'{n} ({c if c else "Wiederholung"})' for n, c in sections))
    else:
        sizes = stanza_sizes(lyrics)
        print(f'Text: {total} Zeilen in {len(sizes)} {"Strophe" if len(sizes) == 1 else "Strophen"} (durch Leerzeilen getrennt): '
              + ', '.join(map(str, sizes)) + ' Zeilen')
    if max(stanza_sizes(lyrics) or [0]) > 12:
        print('HINWEIS: Ein Block hat mehr als 12 Zeilen ohne Leerzeile – vermutlich fehlen '
              'Leerzeilen zwischen den Strophen. In der App wirkt das wie ein langer Block.')
    removed = []
    if rep['akkordzeilen']:
        removed.append(f'{rep["akkordzeilen"]} Zeilen mit Akkorden')
    if rep['fusszeilen']:
        removed.append(f'{len(rep["fusszeilen"])} Fußzeilen')
    if rep['titelzeile']:
        removed.append('Titelzeile')
    if rep['sonstige']:
        removed.append(f'{rep["sonstige"]} sonstige (Seitenzahlen, Steuerzeilen)')
    print('Entfernt: ' + (', '.join(removed) if removed else 'nichts'))
    if song.get('scores'):
        print(f'Noten: {scores_info(song)}' + (' (neu)' if args.noten else ' (beibehalten)'))
    if song.get('voices'):
        print(f'Stimmen: {voices_info(song)} (beibehalten)')
    if song.get('link'):
        print(f'Link: {song["link"]}' + ('' if args.link else ' (beibehalten)'))
    for l in rep['fusszeilen']:
        print(f'  Fußzeile: {l[:100]}')
    h = rep['hinweise']
    if h:
        print('Hinweise aus der Fußzeile: ' + '; '.join(f'{HINT_NAMES[k]}: {v}' for k, v in h.items()))
    if total < 4:
        print('WARNUNG: sehr kurzer Text – war wirklich der Liedtext in der Zwischenablage?')
    if duplicate:
        print(f'WARNUNG: identischer Text wie bei {song_line(duplicate)} – vermutlich wurde der neue Text nicht kopiert.')
    others = [s for s in data['songs'] if s['id'] != song_id and same_title(s['title'], song['title'])]
    for s in others:
        print(f'ANDERE VERSION in der Sammlung: {song_line(s)} (id {s["id"]})')
    if song['year'] and not re.fullmatch(r'\d{4}', song['year']):
        print(f'WARNUNG: Jahr "{song["year"]}" ist keine vierstellige Jahreszahl.')
    if not song['writers']:
        print('Songwriter: leer (nur aus Fußzeile oder Angabe des Nutzers übernehmen)')

    # Interpret und Jahr bestimmen die Version und damit den Text – deshalb Pflicht
    missing = [n for n, k in (('Interpret', 'performer'), ('Jahr', 'year')) if not song[k]]
    if missing and not args.ohne_version:
        message = (f'{" und ".join(missing)} {"fehlt" if len(missing) == 1 else "fehlen"}. '
                   'Sie bestimmen die Version und damit den Text. Mit --interpret/--jahr angeben '
                   '(oder --ohne-version für Texte ohne bestimmte Aufnahme, z.B. aus dem Liederbuch).')
        if args.probelauf:
            print('PFLICHT: ' + message)
        else:
            raise Fehler(message)

    if args.probelauf:
        return False
    stamp(song, existing)
    if existing:
        data['songs'][data['songs'].index(existing)] = song
    else:
        data['songs'].append(song)
    for name in args.liste or []:
        add_to_list(data, name, [song_id])
        print(f'In Liste "{name}" aufgenommen')
    return True


def check_link(url):
    url = url.strip()
    if not re.fullmatch(r'https://\S+', url):
        raise Fehler(f'Link muss mit https:// beginnen und darf keine Leerzeichen enthalten: {url}')
    return url


def add_to_list(data, name, ids):
    l = find_list(data, name)
    if not l:
        l = {'id': slugify(name), 'name': name, 'songIds': []}
        data['lists'].append(l)
    for i in ids:
        require_song(data, i)
        if i not in l['songIds']:
            l['songIds'].append(i)
    return l


def cmd_bearbeiten(args, data):
    s = require_song(data, args.id)
    before = dict(s)
    for field, value in (('title', args.titel), ('writers', args.songwriter),
                         ('performer', args.interpret), ('year', args.jahr)):
        if value is not None:
            s[field] = value.strip()
    if args.link is not None:
        if args.link.strip():
            s['link'] = check_link(args.link)
        else:
            s.pop('link', None)                  # --link "" entfernt den Link
    if not same_content(s, before):
        s['updated'] = now_stamp()
    print(f'Geändert: {song_line(s)}' + (f' | Songwriter: {s["writers"]}' if s['writers'] else '')
          + (f' | Link: {s["link"]}' if s.get('link') else ''))
    return True


def cmd_entfernen(args, data):
    s = require_song(data, args.id)
    data['songs'].remove(s)
    for l in data['lists']:
        if s['id'] in l['songIds']:
            l['songIds'].remove(s['id'])
            print(f'Aus Liste "{l["name"]}" entfernt')
    print(f'Gelöscht: {song_line(s)}')
    return True


def cmd_liste(args, data):
    if args.loeschen:
        l = find_list(data, args.name)
        if not l:
            raise Fehler(f'Keine Liste "{args.name}".')
        data['lists'].remove(l)
        print(f'Liste "{l["name"]}" gelöscht (Lieder bleiben in der Sammlung)')
        return True
    l = add_to_list(data, args.name, args.hinzufuegen or [])
    for i in args.entfernen or []:
        if i in l['songIds']:
            l['songIds'].remove(i)
    print(f'Liste "{l["name"]}": {lieder(len(l["songIds"]))}')
    for i in l['songIds']:
        print(f'  {song_line(find_song(data, i))}')
    return True


VOICE_SUFFIXES = {'s': 'Sopran', 'a': 'Alt', 't': 'Tenor', 'b': 'Bass'}
VOICE_ORDER = ['Sopran', 'Alt', 'Tenor', 'Bass']


def voice_name(path):
    """Stimmname aus dem Dateinamen: …-s.mid → Sopran, -a Alt, -t Tenor, -b Bass,
    sonst der Teil nach dem letzten Bindestrich (z.B. …-bariton.mid → Bariton)."""
    tail = path.stem.rsplit('-', 1)[-1]
    return VOICE_SUFFIXES.get(tail.lower(), tail[:1].upper() + tail[1:])


def read_midi(path):
    p = Path(path).expanduser()
    try:
        raw = p.read_bytes()
    except OSError as err:
        raise Fehler(f'MIDI-Datei nicht lesbar: {err}')
    if not raw.startswith(b'MThd'):
        raise Fehler(f'{p.name} ist keine MIDI-Datei.')
    return p, raw


def midi_uri(raw):
    return 'data:audio/midi;base64,' + base64.b64encode(raw).decode('ascii')


def read_voice(path, name=None):
    p, raw = read_midi(path)
    return {'name': name or voice_name(p), 'midi': midi_uri(raw)}


# Spurnamen in mehrstimmigen MIDI-Dateien (z.B. Taizé „4voix“) → Stimmnamen der App
TRACK_NAMES = {'soprano': 'Sopran', 'sopran': 'Sopran', 'alto': 'Alt', 'alt': 'Alt', 'tenor': 'Tenor',
               'bass': 'Bass', 'base': 'Bass', 'basse': 'Bass', 'solist': 'Solist', 'solo': 'Solist'}


def split_voices(path):
    """Mehrstimmige MIDI-Datei (Format 1, eine Spur je Stimme) in einzelne Stimmen aufteilen.
    Jede Stimme = Steuerspur (Tempo/Takt) + ihre Notenspur, Noten unverändert."""
    import struct
    p, raw = read_midi(path)
    hlen = struct.unpack('>I', raw[4:8])[0]
    fmt, ntracks, div = struct.unpack('>HHH', raw[8:14])
    if fmt != 1:
        raise Fehler(f'{p.name} hat MIDI-Format {fmt} – aufteilen geht nur bei Format 1 (eine Spur je Stimme).')
    chunks, pos = [], 8 + hlen
    while pos + 8 <= len(raw) and len(chunks) < ntracks:
        size = struct.unpack('>I', raw[pos + 4:pos + 8])[0]
        chunks.append(raw[pos:pos + 8 + size])
        pos += 8 + size

    def info(chunk):
        """(Spurname, enthält Noten?) – einfacher Durchlauf durch die Ereignisse."""
        data, q, status, tname, notes = chunk[8:], 0, 0, '', False
        def vlq():
            nonlocal q
            v = 0
            while q < len(data):
                c = data[q]; q += 1; v = (v << 7) | (c & 0x7F)
                if not c & 0x80:
                    break
            return v
        while q < len(data):
            vlq()
            c = data[q]
            if c == 0xFF:
                typ = data[q + 1]; q += 2; ln = vlq()
                if typ == 0x03:
                    try:
                        tname = data[q:q + ln].decode('utf-8').strip()
                    except UnicodeDecodeError:
                        tname = data[q:q + ln].decode('latin-1').strip()
                q += ln
                continue
            if c in (0xF0, 0xF7):
                q += 1; q += vlq()
                continue
            if c & 0x80:
                status = c; q += 1
            hi = status & 0xF0
            d2 = data[q + 1] if hi not in (0xC0, 0xD0) else 0
            if hi == 0x90 and d2 > 0:
                notes = True
            q += 1 if hi in (0xC0, 0xD0) else 2
        return tname, notes

    conductor = chunks[0]
    voices = []
    for i, chunk in enumerate(chunks[1:], 1):
        tname, notes = info(chunk)
        if not notes:
            continue
        key = tname.lower()
        m = re.fullmatch(r'voice\s*(\d+)', key)
        name = TRACK_NAMES.get(key) or (f'Stimme {m.group(1)}' if m else (tname or f'Stimme {i}'))
        midi = raw[:8 + hlen][:10] + struct.pack('>H', 2) + raw[12:8 + hlen] + conductor + chunk
        voices.append({'name': name, 'midi': midi_uri(midi)})
    if len(voices) < 2:
        raise Fehler(f'{p.name}: nur {len(voices)} Notenspur gefunden – nichts aufzuteilen.')
    return voices


def voices_info(song):
    """z.B. 'Sopran, Alt, Tenor, Bass (3 KB)' – ohne Inhalt."""
    voices = song.get('voices') or []
    if not voices:
        return ''
    size = max(1, sum(len(v['midi']) * 3 // 4 for v in voices) // 1024)
    return f'{", ".join(v["name"] for v in voices)} ({size} KB)'


def cmd_stimmen(args, data):
    s = require_song(data, args.id)
    if args.entfernen:
        s.pop('voices', None)
        print(f'Stimmen entfernt: {song_line(s)}')
        return True
    if not args.dateien:
        raise Fehler('Bitte mindestens eine MIDI-Datei angeben (oder --entfernen).')
    if args.name and len(args.name) != len(args.dateien):
        raise Fehler('--name muss so oft angegeben werden, wie es MIDI-Dateien gibt.')
    if args.aufteilen:
        if len(args.dateien) != 1:
            raise Fehler('--aufteilen erwartet genau eine mehrstimmige MIDI-Datei.')
        voices = split_voices(args.dateien[0])
    else:
        voices = [read_voice(f, args.name[i] if args.name else None) for i, f in enumerate(args.dateien)]
    names = [v['name'] for v in voices]
    if len(set(names)) != len(names):
        raise Fehler(f'Stimmnamen doppelt: {", ".join(names)} – mit --name eindeutig benennen.')
    order = {n: i for i, n in enumerate(VOICE_ORDER)}
    voices.sort(key=lambda v: order.get(v['name'], len(order)))
    s['voices'] = voices
    print(f'Stimmen gesetzt: {song_line(s)} – {voices_info(s)}')
    return True


def cmd_noten(args, data):
    s = require_song(data, args.id)
    if args.entfernen:
        s.pop('scores', None)
        print(f'Noten entfernt: {song_line(s)}')
        return True
    if not args.bilder:
        raise Fehler('Bitte mindestens ein Notenbild angeben (oder --entfernen).')
    s['scores'] = [u for f in args.bilder for u in read_scores(f)]
    print(f'Noten gesetzt: {song_line(s)} – {scores_info(s)}')
    return True


def cmd_uebersicht(args, data):
    print(f'{lieder(len(data["songs"]))}, {len(data["lists"])} Listen (Stand {data.get("created", "?")})')
    for s in sorted(data['songs'], key=lambda s: s['title'].casefold()):
        total, _ = describe(s.get('lyrics', ''))
        stanzas = len(stanza_sizes(s.get('lyrics', '')))
        lists = [l['name'] for l in data['lists'] if s['id'] in l['songIds']]
        print(f'  [{s["id"]}] {song_line(s)} | {s.get("writers") or "Songwriter fehlt"} | '
              f'{total} Zeilen in {stanzas} {"Strophe" if stanzas == 1 else "Strophen"}'
              + (f' | Noten: {scores_info(s)}' if s.get('scores') else '')
              + (f' | Stimmen: {voices_info(s)}' if s.get('voices') else '')
              + (f' | Akkorde: {chords_info(s)}' if s.get('chords') else '')
              + (f' | MusicXML: {len(s["musicxml"].encode()) // 1024} KB' if s.get('musicxml') else '')
              + (f' | Arrangements: {arrangements_info(s)}' if s.get('arrangements') else '')
              + (f' | {rest_info(s)}' if rest_info(s) else '')
              + (f' | Rechte: {rights_text(s["rights"])}' if s.get('rights') else '')
              + (f' | Rechte Arrangement: {rights_text(s["arrangementRights"])}' if s.get('arrangementRights') else '')
              + (' | Link' if s.get('link') else '')
              + (f' | Listen: {", ".join(lists)}' if lists else '')
              + (f' | Tags: {", ".join(tag_names(data, s))}' if s.get('tags') else ''))
    for l in data['lists']:
        print(f'Liste "{l["name"]}": {lieder(len(l["songIds"]))}')
    for c in sorted(data.get('tagCategories', []), key=lambda c: c['name'].casefold()):
        tags = sorted((t for t in data.get('tags', []) if t['categoryId'] == c['id']), key=lambda t: t['name'].casefold())
        parts = [f'{t["name"]} ({sum(t["id"] in s.get("tags", []) for s in data["songs"])})' for t in tags]
        print(f'Tag-Kategorie "{c["name"]}": ' + (', '.join(parts) or 'keine Tags'))
    return False


def cmd_vorschau(args, data):
    songs = [require_song(data, i) for i in args.ids] if args.ids else \
        sorted(data['songs'], key=lambda s: s['title'].casefold())
    parts = []
    for s in songs:
        body = []
        for l in s.get('lyrics', '').split('\n'):
            if not l:
                body.append('<div class="gap"></div>')
            elif normalize_label(l) == l:
                body.append(f'<div class="label">{html.escape(l)}</div>')
            else:
                body.append(f'<div class="line">{html.escape(l)}</div>')
        # wie in der App: ohne Interpret steht der Songwriter vorne, ohne Beschriftung
        meta = ' · '.join(x for x in (s.get('performer') or s.get('writers'), s.get('year')) if x)
        images = ''.join(f'<img src="{src}" alt="Noten">' for src in s.get('scores') or [])
        parts.append(f'<section><h2>{html.escape(s["title"])}</h2>'
                     f'<div class="meta">{html.escape(meta)}</div>'
                     f'<div class="meta small">{"Songwriter: " + html.escape(s["writers"]) if s.get("writers") and s.get("performer") else ""}</div>'
                     + (f'<p><a href="{html.escape(s["link"])}" target="_blank">▶ Song spielen</a></p>' if s.get('link') else '')
                     + f'{images}<div class="lyrics">{"".join(body)}</div></section>')
    page = ('<!DOCTYPE html><html lang="de"><meta charset="utf-8"><title>Vorschau</title><style>'
            'body{font-family:-apple-system,sans-serif;background:#f4f6f7;color:#20313a;max-width:640px;margin:0 auto;padding:1rem}'
            'section{background:#fff;border:1px solid #dfe4e6;border-radius:.7rem;padding:1rem 1.2rem;margin-bottom:1rem}'
            'h2{margin:0 0 .15rem}.meta{color:#8b9aa2;font-size:.9rem}.small{font-size:.8rem;margin-bottom:1rem}'
            '.lyrics{font-size:1.08rem;line-height:1.55}.line{padding-left:1em;text-indent:-1em}.gap{height:.9em}'
            '.label{font-size:.72rem;font-weight:700;text-transform:uppercase;letter-spacing:.06em;color:#2a6a7a}'
            'img{display:block;width:100%;height:auto;border:1px solid #dfe4e6;border-radius:.4rem;margin-bottom:.8rem}'
            '</style>' + ''.join(parts) + '</html>')
    out = args.datei.parent / 'vorschau.html'
    out.write_text(page, encoding='utf-8')
    subprocess.run(['open', str(out)])
    print(f'Vorschau mit {len(songs)} Lied(ern) geöffnet: {out}')
    return False


def validate(data):
    problems = []
    ids = set()
    for s in data['songs']:
        if not s.get('id') or not s.get('title'):
            problems.append(f'Lied ohne id oder Titel: {s.get("title") or s.get("id") or "?"}')
        if s.get('id') in ids:
            problems.append(f'Doppelte id: {s["id"]}')
        ids.add(s.get('id'))
        if s.get('chords') and strip_chords(s['chords']) != s.get('lyrics'):
            problems.append(f'{song_line(s)}: Akkorde passen nicht mehr zum Text')
        if s.get('link') and not re.fullmatch(r'https://\S+', s['link']):
            problems.append(f'{song_line(s)}: Link muss mit https:// beginnen')
        if not s.get('lyrics') and not s.get('scores'):
            problems.append(f'{song_line(s)} hat weder Text noch Noten')
        names = [a.get('name', '') for a in s.get('arrangements', [])]
        if s.get('arrangements') and (not all(names) or len({n.casefold() for n in names + [main_arrangement(s)]}) != len(names) + 1):
            problems.append(f'{song_line(s)}: Fassungen brauchen eindeutige Namen ({", ".join([main_arrangement(s)] + names)})')
        for a in s.get('arrangements', []):
            if not (a.get('musicxml') or a.get('voices') or a.get('scores')):
                problems.append(f'{song_line(s)}: Fassung "{a.get("name")}" hat weder Noten noch Stimmen')
    for l in data['lists']:
        for i in l['songIds']:
            if i not in ids:
                problems.append(f'Liste "{l["name"]}" enthält unbekannte id {i}')
    cat_ids = {c['id'] for c in data.get('tagCategories', [])}
    tag_ids = {t['id'] for t in data.get('tags', [])}
    for t in data.get('tags', []):
        if t['categoryId'] not in cat_ids:
            problems.append(f'Tag "{t["name"]}" gehört zu keiner bekannten Kategorie')
    for s in data['songs']:
        for i in s.get('tags', []):
            if i not in tag_ids:
                problems.append(f'{song_line(s)}: unbekannter Tag {i}')
    return problems


def diff(old, new):
    old_songs = {s['id']: s for s in old.get('songs', [])}
    new_songs = {s['id']: s for s in new['songs']}
    added = [new_songs[i] for i in new_songs if i not in old_songs]
    removed = [old_songs[i] for i in old_songs if i not in new_songs]
    strip = lambda s: {k: v for k, v in s.items() if k != 'updated'}   # nur Zeitstempel neu → keine Änderung
    changed = [new_songs[i] for i in new_songs if i in old_songs and strip(new_songs[i]) != strip(old_songs[i])]
    old_lists = {l['id']: l for l in old.get('lists', [])}
    lists = []
    for l in new['lists']:
        if l['id'] not in old_lists:
            lists.append(f'neue Liste "{l["name"]}"')
        elif l != old_lists[l['id']]:
            lists.append(f'Liste "{l["name"]}" geändert')
    for i, l in old_lists.items():
        if i not in {x['id'] for x in new['lists']}:
            lists.append(f'Liste "{l["name"]}" entfernt')
    return added, changed, removed, lists


def export_order(path):
    """Sortierschlüssel für Versanddateien; ältere Namen ohne Uhrzeit zählen als 00:00."""
    m = re.fullmatch(r'familien-lieder-(\d{4}-\d{2}-\d{2})(?:-(\d{2}-\d{2}))?\.json', path.name)
    return (m.group(1), m.group(2) or '00-00') if m else ('', path.name)


def cmd_export(args, data):
    if not data['songs']:
        raise Fehler('Die Sammlung ist leer – erst Lieder hinzufügen.')
    problems = validate(data)
    if problems:
        raise Fehler('Die Sammlung hat Fehler, nichts exportiert:\n  ' + '\n  '.join(problems))
    send_dir = args.datei.parent / 'versand'
    send_dir.mkdir(parents=True, exist_ok=True)
    # Uhrzeit im Namen, damit mehrere Versände am selben Tag eigene Dateien bekommen
    target = send_dir / f'familien-lieder-{datetime.datetime.now():%Y-%m-%d-%H-%M}.json'
    previous = sorted((p for p in send_dir.glob('familien-lieder-*.json') if p != target), key=export_order)
    out = dict(data, type=FILE_TYPE, version=3, created=today(), songs=[export_song(s) for s in data['songs']])
    target.write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    print(f'Export: {target} ({target.stat().st_size // 1024} KB)')
    print(f'Inhalt: {lieder(len(data["songs"]))}, {len(data["lists"])} Listen, Stand {today()}')
    if previous:
        old = json.loads(previous[-1].read_text(encoding='utf-8'))
        added, changed, removed, lists = diff(old, out)
        print(f'Seit dem letzten Versand ({previous[-1].name}):')
        if not (added or changed or removed or lists):
            print('  keine Änderungen')
        for label, items in (('neu', added), ('geändert', changed), ('entfernt', removed)):
            for s in items:
                print(f'  {label}: {song_line(s)}')
        for l in lists:
            print(f'  {l}')
    else:
        print('Erster Versand – bisher gibt es keine frühere Datei in privat/versand/.')
    return False


# ---------------------------------------------------------------- Ordner privat/data

# Ein Lied im Ordner = gleicher Dateiname mit .txt (Kopf + Text), .pdf (Noten), .mid (Stimmen).
# Varianten: Noten als Bild (name.png / name-noten.png), Stimmen einzeln (name-s/-a/-t/-b.mid).
DEFAULT_DATA = ROOT / 'privat' / 'data'
SCAN_EXT = {'.pdf', '.mid', '.txt', '.png', '.gif', '.jpg', '.jpeg', '.akkorde'}
IMAGE_EXT = {'.png', '.gif', '.jpg', '.jpeg'}
IGNORE_DIRS = {'alt', 'mp3'}          # Ablage-Unterordner, keine Lieder
VOICE_TAIL = re.compile(r'-(s|a|t|b)$', re.I)


def state_path(args):
    return args.datei.parent / 'data-import.json'


def load_state(args):
    p = state_path(args)
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}


def save_state(args, state):
    state_path(args).write_text(json.dumps(state, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')


# ---------------------------------------------------------------- Akkorde (Gitarre)
# song['chords'] = derselbe Text wie song['lyrics'], mit Akkorden im ChordPro-Format davor: „Her[E]bei“.
# Ohne die [..]-Teile muss er genau song['lyrics'] ergeben. song['capo'] = Bund des Kapodasters (fehlt = 0).
# Quelle ist eine Muster-Datei name.akkorde neben der .txt – so wird der Liedtext nie abgetippt:
#
#     # Akkorde vom Blatt, E-Dur, ohne Kapo
#     kapo: 0
#     1: bei=E Gläub=H7 fröh=E phie=(H7) las=E las= las=fis
#     2: Kö=E Eh=H7 …
#
# Je Strophe (Nummer = Block im Text) Paare Suchtext=Akkord. Gesucht wird der Reihe nach ab dem
# letzten Treffer; der Akkord steht vor dem Suchtext. „las=“ ohne Akkord überspringt ein Vorkommen.

CHORD_MARK = re.compile(r'\[[^\]\n]*\]')


def strip_chords(text):
    return CHORD_MARK.sub('', text or '')


def read_chord_spec(path):
    capo, stanzas = 0, {}
    for n, line in enumerate(Path(path).read_text(encoding='utf-8').splitlines(), 1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        key, sep, val = line.partition(':')
        key = key.strip().lower()
        if not sep:
            raise Fehler(f'{Path(path).name}, Zeile {n}: erwartet „kapo: 0“ oder „1: Suchtext=Akkord …“')
        if key == 'kapo':
            capo = int(val.strip() or 0)
            continue
        m = re.fullmatch(r'z(\d+)/(\d+)', key)
        if m:                             # Zeilenmuster: gilt für jede Strophe, ohne Liedtext
            marks = {}
            for tok in val.split():
                syl, eq, chord = tok.partition('=')
                if not eq or not syl.isdigit() or not chord:
                    raise Fehler(f'{Path(path).name}, Zeile {n}: „{tok}“ – erwartet Silbe=Akkord')
                marks[int(syl)] = chord.split(',')
            stanzas.setdefault(0, {})[int(m.group(1))] = (int(m.group(2)), marks)
            continue
        if not key.isdigit():
            raise Fehler(f'{Path(path).name}, Zeile {n}: „{key}“ ist keine Strophennummer')
        pairs = []
        for tok in val.split():
            needle, eq, chord = tok.rpartition('=')
            if not eq or not needle:
                raise Fehler(f'{Path(path).name}, Zeile {n}: „{tok}“ – erwartet Suchtext=Akkord')
            pairs.append((needle, chord))
        stanzas[int(key)] = pairs
    return capo, stanzas


SYLLABLE = re.compile(r'au|äu|eu|ei|ai|ie|aa|ee|oo|[aeioäöüy]|(?<!q)u', re.I)
ONSET = re.compile(r'(sch|ch|ck|ph|th|qu|.)$', re.I)
SECTION_LINE = re.compile(r'(strophe|refrain|bridge|intro|schluss|pre-chorus)(\s*\d+)?:?', re.I)


def syllable_starts(line):
    """Beginn jeder Silbe einer deutschen Liedzeile (Zählung nach Vokalen, ohne Silbentrennung im Wörterbuch)."""
    starts = []
    for word in re.finditer(r'[^\W\d_]+', line):
        last_end = None
        for v in SYLLABLE.finditer(word.group()):
            if last_end is None:
                starts.append(word.start())
            else:
                gap = word.group()[last_end:v.start()]
                starts.append(word.start() + v.start() - (len(ONSET.search(gap).group()) if gap else 0))
            last_end = v.end()
    return starts


def apply_line_chords(lyrics, pattern):
    """Zeilenmuster {Zeile: (Silbenzahl, {Silbe: [Akkorde]})} auf jede Strophe anwenden → ChordPro-Text."""
    out, stanza, line_no = [], 0, 0
    for line in lyrics.split('\n'):
        if not line.strip():
            line_no = 0
            out.append(line)
            continue
        if line_no == 0:
            stanza += 1
        if SECTION_LINE.fullmatch(line.strip()):
            out.append(line)
            continue
        line_no += 1
        if line_no not in pattern:
            raise Fehler(f'Akkorde: kein Muster für Zeile {line_no} (Strophe {stanza})')
        count, marks = pattern[line_no]
        starts = syllable_starts(line)
        if len(starts) != count:
            raise Fehler(f'Akkorde, Strophe {stanza}, Zeile {line_no}: {len(starts)} Silben gezählt, erwartet {count}')
        for syl, chords in sorted(marks.items(), reverse=True):
            idx = starts[syl - 1]
            line = line[:idx] + ''.join(f'[{c}]' for c in chords) + line[idx:]
        out.append(line)
    result = '\n'.join(out)
    assert strip_chords(result) == lyrics
    return result


def apply_chords(lyrics, stanzas):
    """Akkorde aus dem Muster in den Text setzen → ChordPro-Text."""
    if 0 in stanzas:
        return apply_line_chords(lyrics, stanzas[0])
    blocks = [(m.start(), m.end()) for m in re.finditer(r'(?:^.+$\n?)+', lyrics, re.M)]
    inserts = []
    for n, pairs in sorted(stanzas.items()):
        if not 1 <= n <= len(blocks):
            raise Fehler(f'Akkorde für Strophe {n}, der Text hat aber nur {len(blocks)} Strophen')
        cursor, end = blocks[n - 1]
        for needle, chord in pairs:
            idx = lyrics.find(needle, cursor, end)
            if idx < 0:
                raise Fehler(f'Akkorde, Strophe {n}: „{needle}“ nicht gefunden (nach dem vorherigen Treffer)')
            if chord:
                inserts.append((idx, chord))
            cursor = idx + len(needle)
    out = lyrics
    for idx, chord in sorted(inserts, reverse=True):
        out = out[:idx] + f'[{chord}]' + out[idx:]
    assert strip_chords(out) == lyrics
    return out


def chords_info(song):
    if not song.get('chords'):
        return ''
    n = len(CHORD_MARK.findall(song['chords']))
    return f'{n} Akkorde' + (f', Kapo {song["capo"]}' if song.get('capo') else ', ohne Kapo')


def scan_groups(daten):
    """Dateien unter privat/data nach Liedname gruppieren (Schlüssel: Unterordner/Name)."""
    groups = {}
    for f in sorted(daten.rglob('*')):
        if not f.is_file() or f.name.startswith('.') or f.suffix.lower() not in SCAN_EXT:
            continue
        rel_dir = f.parent.relative_to(daten)
        if any(part.lower() in IGNORE_DIRS for part in rel_dir.parts):
            continue
        stem, ext = f.stem, f.suffix.lower()
        kind = ext
        m = VOICE_TAIL.search(stem) if ext == '.mid' else None
        if m:
            stem, kind = stem[:m.start()], 'stimme'
        elif ext in IMAGE_EXT:
            stem, kind = (stem[:-6] if stem.endswith('-noten') else stem), 'bild'
        key = stem if str(rel_dir) == '.' else str(rel_dir / stem)
        key = unicodedata.normalize('NFC', key)   # macOS liefert Umlaute zerlegt (NFD)
        g = groups.setdefault(key, {'txt': None, 'pdf': None, 'mid': None, 'akkorde': None, 'bild': [], 'stimmen': []})
        if kind in ('bild', 'stimme'):
            g['bild' if kind == 'bild' else 'stimmen'].append(f)
        else:
            g[ext[1:]] = f
    return groups


def group_files(g):
    return [f for f in (g['txt'], g['pdf'], g['mid'], g.get('akkorde')) if f] + g['bild'] + g['stimmen']


def file_hashes(g):
    import hashlib
    return {f.name: hashlib.sha1(f.read_bytes()).hexdigest() for f in group_files(g)}


def parse_song_txt(path):
    """Kopf: „Titel, Person, Jahr“ in der ersten Zeile (oder Titel / Jahr / Person in bis zu 3 Zeilen),
    danach eine Leerzeile und der Liedtext."""
    lines = path.read_text(encoding='utf-8').replace('\r\n', '\n').split('\n')
    while lines and not lines[0].strip():
        lines.pop(0)
    head = []
    while lines and lines[0].strip():
        head.append(lines.pop(0).strip())
    if not head:
        raise Fehler(f'{path.name}: Datei ist leer.')
    first = head[0]
    for pattern, order in ((r'(.+),\s*([^,]+?),\s*(\d{4})', 'tpj'), (r'(.+),\s*(\d{4}),\s*([^,]+)', 'tjp'),
                           (r'(.+),\s*(\d{4})', 'tj')):
        m = re.fullmatch(pattern, first)
        if m:
            parts = dict(zip(order, m.groups()))
            title, person, year = parts['t'], parts.get('p', ''), parts['j']
            body = head[1:] + lines          # falls die Leerzeile nach dem Kopf fehlt
            break
    else:
        # Titel in Zeile 1, darunter „Person, Jahr“ (oder Person und Jahr in eigenen Zeilen)
        rest = [x.strip() for line in head[1:] for x in line.split(',') if x.strip()]
        years = [x for x in rest if re.fullmatch(r'\d{4}', x)]
        if 2 <= len(head) <= 3 and years:
            year, title = years[0], head[0]
            person = ', '.join(x for x in rest if x != year)
            body = lines
        else:
            raise Fehler(f'{path.name}: Kopfzeile nicht erkannt. Erwartet z.B. „Titel, Person, 1768“ '
                         'in der ersten Zeile, dann eine Leerzeile und den Text.')
    lyrics = '\n'.join(body).strip('\n')
    if not lyrics.strip():
        raise Fehler(f'{path.name}: kein Liedtext unter der Kopfzeile.')
    return title.strip().rstrip(','), person.strip(), year, lyrics


def cmd_scan(args, data):
    daten = args.daten
    if not daten.exists():
        raise Fehler(f'Ordner {daten} gibt es nicht.')
    state, groups = load_state(args), scan_groups(daten)
    neu, geaendert, unvollst, bekannt = [], [], [], 0
    for key, g in sorted(groups.items()):
        missing = [n for n, ok in (('.txt', g['txt']), ('.pdf', g['pdf'] or g['bild']), ('.mid', g['mid'] or g['stimmen']))
                   if not ok]
        if state.get(key, {}).get('ignoriert'):
            continue
        if key in state:
            old, cur = state[key].get('hashes', {}), file_hashes(g)
            changes = sorted(n for n in set(old) | set(cur) if old.get(n) != cur.get(n))
            if changes:
                geaendert.append(f'{key} → {state[key]["id"]}: ' + ', '.join(
                    f'{n} ({"neu" if n not in old else "entfernt" if n not in cur else "geändert"})' for n in changes))
            else:
                bekannt += 1
            continue
        if not g['txt'] and not g['pdf']:
            continue                          # z.B. lose MIDI-Datei – kein Lied
        if not g['txt']:
            unvollst.append(f'{key}: .txt fehlt')
            continue
        try:
            title, person, year, lyrics = parse_song_txt(g['txt'])
        except Fehler as err:
            unvollst.append(f'{key}: {err}')
            continue
        sid = slugify(title)
        hint = f' – ACHTUNG: id „{sid}“ gibt es schon ({song_line(find_song(data, sid))})' if find_song(data, sid) else ''
        neu.append(f'{key} → „{title}“ · {person or "ohne Person"} · {year}'
                   + (f' (fehlt: {", ".join(missing)})' if missing else '') + hint)
    print(f'Ordner {daten}: {len(groups)} Dateigruppen, {bekannt} schon eingelesen und unverändert')
    for label, items in (('NEU', neu), ('GEÄNDERT', geaendert), ('UNVOLLSTÄNDIG', unvollst)):
        for item in items:
            print(f'{label}: {item}')
    if not (neu or geaendert or unvollst):
        print('Nichts Neues.')
    return False


def cmd_aus_ordner(args, data):
    groups = scan_groups(args.daten)
    g = groups.get(args.gruppe)
    if not g:
        raise Fehler(f'Kein Lied „{args.gruppe}“ in {args.daten}. `scan` zeigt alle Namen.')
    if not g['txt']:
        raise Fehler(f'{args.gruppe}: .txt mit Titel und Text fehlt.')
    title, person, year, raw = parse_song_txt(g['txt'])
    state = load_state(args)
    sid = args.id or (state.get(args.gruppe, {}).get('id')) or slugify(title)
    existing = find_song(data, sid)
    if existing and not args.ersetzen:
        raise Fehler(f'Es gibt schon {song_line(existing)} (id {sid}). Mit --ersetzen aktualisieren.')
    # Eine Zeile, die nur aus einem Link besteht (z.B. Spotify), wird zum Link des Liedes
    urls = re.findall(r'^[ \t]*(https://\S+)[ \t]*$', raw, re.M)
    raw = re.sub(r'^[ \t]*https?://\S+[ \t]*$', '', raw, flags=re.M)
    lyrics, rep = clean_lyrics(raw, '')      # Kopfzeile ist schon abgetrennt – erste Liedzeile bleibt
    song = {'id': sid, 'title': title, 'writers': person, 'performer': '', 'year': year, 'lyrics': lyrics}

    if g['pdf']:
        song['scores'] = read_scores(g['pdf'])
    elif g['bild']:
        song['scores'] = [u for f in sorted(g['bild']) for u in read_scores(f)]
    elif existing and existing.get('scores'):
        song['scores'] = existing['scores']
    if g['mid']:
        try:
            voices = split_voices(g['mid'])
        except Fehler:
            voices = [read_voice(g['mid'], 'Alle')]   # einstimmige Datei: als eine Stimme
    elif g['stimmen']:
        voices = [read_voice(f) for f in g['stimmen']]
        order = {n: i for i, n in enumerate(VOICE_ORDER)}
        voices.sort(key=lambda v: order.get(v['name'], len(order)))
    else:
        voices = existing.get('voices') if existing else None
    if voices:
        song['voices'] = voices
    if urls:
        song['link'] = re.sub(r'\?si=\S*$', '', urls[0])   # Spotify-Tracking-Anhang weglassen
    elif existing and existing.get('link'):
        song['link'] = existing['link']
    if g.get('akkorde'):
        capo, spec = read_chord_spec(g['akkorde'])
        song['chords'] = apply_chords(lyrics, spec)
        if capo:
            song['capo'] = capo
    if existing and existing.get('musicxml'):
        song['musicxml'] = existing['musicxml']
    keep_arrangements(song, existing)
    if existing and existing.get('tags'):
        song['tags'] = existing['tags']   # Tags kommen aus der App und bleiben beim Neu-Einlesen
    if not g.get('akkorde') and existing and existing.get('chords') and strip_chords(existing['chords']) == lyrics:
        song['chords'] = existing['chords']
        if existing.get('capo'):
            song['capo'] = existing['capo']

    total, _ = describe(lyrics)
    sizes = stanza_sizes(lyrics)
    status = 'Probelauf – nichts gespeichert' if args.probelauf else ('aktualisiert' if existing else 'neu')
    print(f'{song_line(song)} (id: {sid}) – {status}')
    print(f'Kopf: Titel „{title}“, Person „{person or "-"}“, Jahr {year}')
    print(f'Text: {total} Zeilen in {len(sizes)} {"Strophe" if len(sizes) == 1 else "Strophen"}: '
          + ', '.join(map(str, sizes)) + ' Zeilen')
    if max(sizes or [0]) > 12:
        print('HINWEIS: Ein Block hat mehr als 12 Zeilen ohne Leerzeile – vermutlich fehlen Leerzeilen zwischen den Strophen.')
    if rep['akkordzeilen'] or rep['fusszeilen'] or rep['sonstige']:
        print(f'Entfernt: {rep["akkordzeilen"]} Akkordzeilen, {len(rep["fusszeilen"])} Fußzeilen, {rep["sonstige"]} sonstige')
    print('Noten: ' + (scores_info(song) or 'keine'))
    print('Stimmen: ' + (voices_info(song) or 'keine'))
    if song.get('chords'):
        print('Akkorde: ' + chords_info(song) + ('' if g.get('akkorde') else ' (beibehalten)'))
    elif existing and existing.get('chords'):
        print('HINWEIS: Die Akkorde wurden entfernt, weil sich der Text geändert hat – .akkorde-Datei anlegen/prüfen.')
    if song.get('link'):
        print(f'Link: {song["link"]}' + ('' if urls else ' (beibehalten)'))
    others = [s for s in data['songs'] if s['id'] != sid and same_title(s['title'], title)]
    for s in others:
        print(f'ANDERE VERSION in der Sammlung: {song_line(s)} (id {s["id"]})')
    if args.probelauf:
        return False
    stamp(song, existing)
    if existing:
        data['songs'][data['songs'].index(existing)] = song
    else:
        data['songs'].append(song)
    for name in args.liste or []:
        add_to_list(data, name, [sid])
        print(f'In Liste "{name}" aufgenommen')
    state[args.gruppe] = {'id': sid, 'hashes': file_hashes(g)}
    save_state(args, state)
    return True


def cmd_verknuepfen(args, data):
    """Vorhandenes Lied mit einer Dateigruppe verbinden (ohne neu einzulesen)."""
    s = require_song(data, args.id)
    g = scan_groups(args.daten).get(args.gruppe)
    if not g:
        raise Fehler(f'Kein Lied „{args.gruppe}“ in {args.daten}.')
    state = load_state(args)
    state[args.gruppe] = {'id': s['id'], 'hashes': file_hashes(g)}
    save_state(args, state)
    print(f'Verknüpft: {args.gruppe} → {song_line(s)}')
    return False


def cmd_akkorde(args, data):
    """Akkorde aus einer Muster-Datei in den Text eines vorhandenen Liedes setzen (oder entfernen)."""
    s = require_song(data, args.id)
    if args.entfernen:
        s.pop('chords', None)
        s.pop('capo', None)
        print(f'Akkorde entfernt: {song_line(s)}')
        return True
    if not args.muster:
        raise Fehler('Muster-Datei angeben (name.akkorde) oder --entfernen.')
    capo, spec = read_chord_spec(Path(args.muster).expanduser())
    s['chords'] = apply_chords(s.get('lyrics', ''), spec)
    if capo:
        s['capo'] = capo
    else:
        s.pop('capo', None)
    s['updated'] = now_stamp()
    per = ['Zeilenmuster für alle Strophen'] if 0 in spec else [f'Str. {n}: {len(pairs) - sum(1 for _, c in pairs if not c)}' for n, pairs in sorted(spec.items())]
    print(f'Akkorde gesetzt: {song_line(s)} – {chords_info(s)} ({", ".join(per)})')
    return True


def cmd_musicxml(args, data):
    """Noten als MusicXML anhängen – die App zeichnet sie dann selbst statt des Notenbilds."""
    s = require_song(data, args.id)
    if args.entfernen:
        s.pop('musicxml', None)
        print(f'MusicXML entfernt: {song_line(s)}')
        return True
    if not args.xml_datei:
        raise Fehler('MusicXML-Datei angeben oder --entfernen.')
    path = Path(args.xml_datei).expanduser()
    xml = path.read_text(encoding='utf-8')
    if 'score-partwise' not in xml[:2000]:
        raise Fehler(f'{path.name} ist keine MusicXML-Partitur (score-partwise).')
    s['musicxml'] = xml
    print(f'MusicXML gesetzt: {song_line(s)} – {path.name}, {len(xml.encode()) // 1024} KB'
          + (' (das Notenbild bleibt zum Vergleich)' if s.get('scores') else ''))
    return True


MAIN_ARRANGEMENT = 'Standard'   # wie in der App, wenn die Hauptfassung keinen Namen hat


def main_arrangement(s):
    return s.get('arrangementName') or MAIN_ARRANGEMENT


def arrangements_info(s):
    """z.B. '4-stimmig (Haupt), 2-stimmig [Noten, Stimmen: Melodie, 2. Stimme]' – ohne Inhalt."""
    parts = [f'{main_arrangement(s)} (Haupt)']
    for a in s.get('arrangements', []):
        what = [w for w in ('Noten' if a.get('musicxml') else '', 'Notenbild' if a.get('scores') else '',
                            f'Stimmen: {", ".join(v["name"] for v in a.get("voices", []))}' if a.get('voices') else '',
                            'eigene Akkorde' if a.get('chords') else '',
                            f'Rechte: {rights_text(a["rights"])}' if a.get('rights') else '') if w]
        parts.append(f'{a["name"]} [{", ".join(what)}]')
    return ', '.join(parts)


def rest_info(s):
    """Weitere Versionen und Akkord-Varianten (nur Namen)."""
    r = s.get('_rest') or {}
    parts = []
    if r.get('version') and r['version'] != DEFAULT_NAME or r.get('versions'):
        parts.append('Versionen: ' + ', '.join([r.get('version') or DEFAULT_NAME] + [v.get('name') or DEFAULT_NAME for v in r.get('versions') or []]))
    if r.get('chords_more'):
        parts.append('Akkord-Varianten: ' + ', '.join([r.get('chords_name') or DEFAULT_NAME] + [c.get('name') or DEFAULT_NAME for c in r['chords_more']]))
    return ' | '.join(parts)


def keep_arrangements(song, old):
    """Arrangements, weitere Versionen und Akkord-Varianten bleiben beim Neu-Einlesen eines Liedes erhalten."""
    if old and old.get('arrangements'):
        song['arrangements'] = old['arrangements']
    if old and old.get('arrangementName'):
        song['arrangementName'] = old['arrangementName']
    for key in ('rights', 'arrangementRights'):
        if old and old.get(key):
            song[key] = old[key]
    if old and old.get('_rest'):                     # weitere Versionen, Akkord-Varianten, Namen
        song['_rest'] = old['_rest']


def read_arrangement_voices(files, split):
    """Eine Datei: mehrstimmig aufteilen, sonst als eine Stimme „Melodie“; mehrere Dateien: je Datei eine Stimme."""
    if len(files) == 1:
        try:
            return split_voices(files[0])
        except Fehler:
            if split:
                raise
            return [read_voice(files[0], 'Melodie')]
    voices = [read_voice(f) for f in files]
    order = {n: i for i, n in enumerate(VOICE_ORDER)}
    voices.sort(key=lambda v: order.get(v['name'], len(order)))
    return voices


def cmd_fassung(args, data):
    """Weitere Fassung eines Liedes (z.B. „2-stimmig“ neben „4-stimmig“): eigene Noten und Übungsstimmen,
    Text und Akkorde gelten für alle. Die Hauptfassung sind Noten/Stimmen des Liedes selbst."""
    s = require_song(data, args.id)
    changed = False
    if args.hauptname is not None:
        if args.hauptname.strip():
            s['arrangementName'] = args.hauptname.strip()
        else:
            s.pop('arrangementName', None)
        changed = True
    if args.name:
        name = args.name.strip()
        arrs = s.setdefault('arrangements', [])
        a = next((x for x in arrs if x['name'].casefold() == name.casefold()), None)
        if args.entfernen:
            if not a:
                raise Fehler(f'{song_line(s)} hat keine Fassung "{name}".')
            arrs.remove(a)
            print(f'Fassung entfernt: {song_line(s)} – {name}')
        else:
            if name.casefold() == main_arrangement(s).casefold():
                raise Fehler(f'"{name}" ist der Name der Hauptfassung – deren Noten setzen musicxml/stimmen/noten.')
            if not (args.musicxml or args.midi or args.bilder):
                raise Fehler('Bitte --musicxml, --midi und/oder --bilder angeben (oder --entfernen).')
            if not a:
                a = {'name': name}
                arrs.append(a)
            if args.musicxml:
                path = Path(args.musicxml).expanduser()
                xml = path.read_text(encoding='utf-8')
                if 'score-partwise' not in xml[:2000]:
                    raise Fehler(f'{path.name} ist keine MusicXML-Partitur (score-partwise).')
                a['musicxml'] = xml
            if args.midi:
                a['voices'] = read_arrangement_voices(args.midi, args.aufteilen)
            if args.bilder:
                a['scores'] = [u for f in args.bilder for u in read_scores(f)]
            print(f'Fassung gesetzt: {song_line(s)} – {name}')
        if not arrs:
            s.pop('arrangements', None)
            s.pop('arrangementName', None)
        changed = True
    if not changed:
        raise Fehler('Fassungsname oder --hauptname angeben.')
    if s.get('arrangements'):
        print(f'Fassungen: {arrangements_info(s)}')
    return True


def cmd_ignorieren(args, data):
    """Dateigruppe beim Scan übergehen (z.B. Sammeldateien, die kein einzelnes Lied sind)."""
    state = load_state(args)
    state[args.gruppe] = {'ignoriert': True}
    save_state(args, state)
    print(f'Wird beim Scan übergangen: {args.gruppe}')
    return False


# ---------------------------------------------------------------- Aus der App übernehmen

APP_FIELDS = (('title', 'Titel'), ('performer', 'Interpret'), ('writers', 'Songwriter'), ('year', 'Jahr'), ('lyrics', 'Text'))
APP_EXTRAS = (('chords', 'Akkorde'), ('musicxml', 'MusicXML'), ('arrangements', 'Arrangements'),
              ('rights', 'Rechte'), ('arrangementRights', 'Rechte am Arrangement'))
REST_NAME = 'weitere Versionen/Akkord-Varianten/Namen/Urheberangaben'   # nur übernehmen, wenn die Datei sie hat; nie ausgeben


def complete_partial(song, old):
    """Nach Rechten ausgewählte Datei (partial): Arrangements, die auf dem Mac da sind und in der Datei
    fehlen, bleiben erhalten (wie completePartial in der App)."""
    if not song.get('partial') or not old:
        return song
    mac = {v.get('name'): share_chords(v) for v in fold_song(old).get('versions') or []}
    versions = []
    for v in song.get('versions') or []:
        have = mac.get(v.get('name'))
        if not have:
            versions.append(v)
            continue
        v = share_chords(v)
        mine, chords = v.get('arrangements') or [], v.get('chords') or []
        before, mac_chords = have.get('arrangements') or [], have.get('chords') or []
        if have.get('lyrics') != v.get('lyrics'):   # Akkorde passen nur zum gleichen Text
            before, mac_chords = [{k: x for k, x in a.items() if k != 'chords'} for a in before], []
        own = {a.get('name') for a in before if a.get('chords')}
        using = [a for a in mine if not a.get('chords')]
        if not chords:
            chords = mac_chords
        elif mac_chords and using and all(a.get('name') in own for a in using):
            # Datei eines älteren App-Stands: hier sind das eigene Akkorde dieser Arrangements
            mine = [a if a.get('chords') else {**a, 'chords': chords} for a in mine]
            chords = mac_chords
        by_name = {a.get('name'): a for a in mine}
        names = {a.get('name') for a in before}
        merged = [by_name.get(a.get('name'), a) for a in before] + [a for a in mine if a.get('name') not in names]
        versions.append(share_chords({**v, 'chords': chords, 'arrangements': merged}))
    return {**song, 'versions': versions}


def keep_fields(song, old):
    """Ältere App-Stände kennen Rechte und Urheberangaben der Version nicht: Was der Datei fehlt, bleibt wie auf dem Mac."""
    rest, before = song.get('_rest'), (old or {}).get('_rest') or {}
    if not rest or rest.get('version') != before.get('version'):
        return song
    fields = {**(before.get('version_fields') or {}), **(rest.get('version_fields') or {})}
    if fields:
        rest['version_fields'] = fields
    if main_arrangement(song) == main_arrangement(old) and before.get('main_credits'):
        rest.setdefault('main_credits', before['main_credits'])
    credits = {a['name']: a['credits'] for a in old.get('arrangements') or [] if a.get('credits')}
    for a in song.get('arrangements') or []:
        if a['name'] in credits:
            a.setdefault('credits', credits[a['name']])
    versions = {v.get('name'): v for v in before.get('versions') or []}
    for v in rest.get('versions') or []:
        have = versions.get(v.get('name')) or {}
        for k in VERSION_FIELDS:
            if have.get(k):
                v.setdefault(k, have[k])
        credits = {a.get('name'): a['credits'] for a in have.get('arrangements') or [] if a.get('credits')}
        for a in v.get('arrangements') or []:
            if a.get('name') in credits:
                a.setdefault('credits', credits[a['name']])
    return song


def cmd_uebernehmen(args, data):
    """Lieder aus einer Datei, die ein Familienmitglied aus der App weitergegeben hat, zeigen
    und auf Wunsch übernehmen: neue Lieder anlegen, geänderte Angaben/Texte übernehmen."""
    path = Path(args.app_datei).expanduser()
    try:
        incoming = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as err:
        raise Fehler(f'{path}: nicht lesbar ({err})')
    if incoming.get('type') not in FILE_TYPES or not isinstance(incoming.get('songs'), list):
        raise Fehler(f'{path.name} ist keine Lieder-Datei der Lyrics-Liste.')
    incoming['songs'] = [keep_fields(flatten_song(complete_partial(s, find_song(data, s.get('id')))), find_song(data, s.get('id')))
                         for s in incoming['songs'] if isinstance(s, dict)]
    wanted = set(args.id or [])
    new, changed, same = [], [], 0
    for s in incoming['songs']:
        if not s.get('id') or not s.get('title'):
            continue
        old = find_song(data, s['id'])
        if not old:
            new.append(s)
            continue
        diffs = [name for key, name in APP_FIELDS if (s.get(key) or '') != (old.get(key) or '')]
        diffs += [name for key, name in APP_EXTRAS if s.get(key) and s[key] != old.get(key)]
        if s.get('_rest') and s['_rest'] != old.get('_rest'):
            diffs.append(REST_NAME)
        new_tags = [t for t in s.get('tags') or [] if t not in old.get('tags', [])]
        # Nur neue Tags sind keine neuere Fassung – sie kommen auch dazu, wenn der Mac neuer ist
        if diffs and stamp_time(old.get('updated')) > stamp_time(s.get('updated')):
            diffs.append('MAC_NEUER')
        if new_tags:
            diffs.append('Tags')
        if diffs:
            changed.append((s, old, diffs))
        else:
            same += 1
    print(f'{path.name}: {lieder(len(incoming["songs"]))} – {len(new)} neu, {len(changed)} geändert, {same} gleich wie auf dem Mac')
    for s in new:
        total, _ = describe(s.get('lyrics', ''))
        print(f'  NEU: [{s["id"]}] {song_line(s)} | {s.get("writers") or "Songwriter fehlt"} | {total} Zeilen')
        for other in data['songs']:
            if same_title(other['title'], s['title']):
                print(f'       gleicher Titel wie [{other["id"]}] {song_line(other)} – evtl. eine bearbeitete Fassung davon')
    for s, old, diffs in changed:
        info = []
        for key, name in APP_FIELDS:
            if name not in diffs:
                continue
            if key == 'lyrics':
                a, _ = describe(old.get('lyrics', ''))
                b, _ = describe(s.get('lyrics', ''))
                info.append(f'Text ({a} → {b} Zeilen)')
            else:
                info.append(f'{name}: „{old.get(key) or "–"}“ → „{s.get(key) or "–"}“')
        info += [name for _, name in APP_EXTRAS if name in diffs] + [REST_NAME] * (REST_NAME in diffs)
        if 'Tags' in diffs:
            tag_def = {t.get('id'): t for t in incoming.get('tags') or []}
            names = [tag_def.get(t, {}).get('name', t) for t in s.get('tags') or [] if t not in old.get('tags', [])]
            info.append('neue Tags: ' + ', '.join(names))
        when = f' | Fassung App {s.get("updated") or "ohne Zeitstempel"}, Mac {old.get("updated") or "ohne Zeitstempel"}'
        warn = (' | ACHTUNG: die Fassung auf dem Mac ist neuer – bei --alle übergangen'
                + (' (die neuen Tags kommen trotzdem dazu)' if 'Tags' in diffs else '') + ', nur mit --id'
                if 'MAC_NEUER' in diffs else '')
        print(f'  GEÄNDERT: [{s["id"]}] {song_line(old)}: ' + '; '.join(info) + when + warn)
    if not (args.alle or wanted):
        if new or changed:
            print('Nichts übernommen. Mit --alle alles übernehmen oder mit --id <id> … einzelne Lieder.')
        return False
    applied = 0
    for s in new:
        if args.alle or s['id'] in wanted:
            song = {k: (s.get(k) or '') for k in ('id', 'title', 'writers', 'performer', 'year', 'lyrics')}
            song['updated'] = s.get('updated') or now_stamp()
            for extra in ('scores', 'voices', 'link', 'chords', 'capo', 'musicxml', 'arrangements', 'arrangementName', 'rights', 'arrangementRights', 'partial', '_rest'):
                if s.get(extra):
                    song[extra] = s[extra]
            if s.get('tags'):
                song['tags'] = list(dict.fromkeys(s['tags']))
                merge_tag_defs(data, incoming, set(song['tags']))
            data['songs'].append(song)
            for name in args.liste or []:
                add_to_list(data, name, [song['id']])
            print(f'Übernommen (neu): {song_line(song)}' + (f' → Listen: {", ".join(args.liste)}' if args.liste else ''))
            applied += 1
    for s, old, diffs in changed:
        if (s['id'] in wanted or args.alle) and 'Tags' in diffs:
            # Tags vereinigen (Mac + App); Text und Angaben bleiben davon unberührt
            old['tags'] = list(dict.fromkeys(old.get('tags', []) + list(s['tags'])))
            merge_tag_defs(data, incoming, set(old['tags']))
            if diffs == ['Tags'] or 'MAC_NEUER' in diffs and s['id'] not in wanted:
                print(f'Übernommen (Tags): {song_line(old)}: {", ".join(tag_names(data, old))}')
                applied += 1
                continue
        if s['id'] in wanted or (args.alle and 'MAC_NEUER' not in diffs):
            for key, _ in APP_FIELDS:
                old[key] = s.get(key) or ''
            for key in ('musicxml', 'rights', 'arrangementRights'):
                if s.get(key):
                    old[key] = s[key]
            if s.get('arrangements'):
                old['arrangements'] = s['arrangements']
                old.pop('arrangementName', None)
                if s.get('arrangementName'):
                    old['arrangementName'] = s['arrangementName']
            if s.get('chords'):
                old['chords'] = s['chords']
                old.pop('capo', None)
                if s.get('capo'):
                    old['capo'] = s['capo']
            if s.get('_rest'):
                old['_rest'] = s['_rest']
            if old.get('chords') and strip_chords(old['chords']) != old['lyrics']:
                old.pop('chords')
                old.pop('capo', None)
                print(f'HINWEIS: {old["id"]}: Text geändert, die Akkorde auf dem Mac passen nicht mehr und fallen weg.')
            old['updated'] = s.get('updated') or now_stamp()
            print(f'Übernommen (geändert): {song_line(old)}')
            applied += 1
    unknown = wanted - {s['id'] for s in new} - {s['id'] for s, _, _ in changed}
    for i in sorted(unknown):
        print(f'HINWEIS: {i} ist weder neu noch geändert – nichts zu tun.')
    return applied > 0


# ---------------------------------------------------------------- CLI

def main(argv=None):
    p = argparse.ArgumentParser(description='Lieder-Sammlung der Lyrics-Liste pflegen.')
    p.add_argument('--datei', type=Path, default=DEFAULT_FILE, help='Sammlungsdatei (Standard: privat/familien-lieder.json)')
    p.add_argument('--daten', type=Path, default=DEFAULT_DATA, help='Ordner mit Lied-Dateien (Standard: privat/data)')
    sub = p.add_subparsers(dest='befehl', required=True)

    a = sub.add_parser('hinzufuegen', help='Lied aus der Zwischenablage aufnehmen')
    a.add_argument('--titel', required=True)
    a.add_argument('--songwriter')
    a.add_argument('--interpret')
    a.add_argument('--jahr')
    a.add_argument('--id', help='eigene id (Standard: aus Titel + Interpret)')
    a.add_argument('--liste', action='append', help='in diese Liste aufnehmen (mehrfach möglich)')
    a.add_argument('--ersetzen', action='store_true', help='vorhandenes Lied mit gleicher id überschreiben')
    a.add_argument('--probelauf', action='store_true', help='nur zeigen, was passieren würde')
    a.add_argument('--noten', action='append', metavar='BILD',
                   help='Noten anhängen: GIF/PNG/JPEG oder PDF (alle Seiten), mehrfach möglich')
    a.add_argument('--titelzeile-behalten', action='store_true',
                   help='erste Zeile nicht als Titelzeile entfernen, auch wenn sie dem Titel gleicht')
    a.add_argument('--ohne-version', action='store_true',
                   help='Interpret/Jahr dürfen fehlen (Text ohne bestimmte Aufnahme, z.B. Liederbuch)')
    a.add_argument('--text-datei', help='Text aus Datei statt Zwischenablage')
    a.add_argument('--link', help='Link zum Anhören (Spotify, YouTube, …), Knopf „Song spielen“ in der App')

    b = sub.add_parser('bearbeiten', help='Angaben eines Liedes ändern')
    b.add_argument('id')
    b.add_argument('--titel')
    b.add_argument('--songwriter')
    b.add_argument('--interpret')
    b.add_argument('--jahr')
    b.add_argument('--link', help='Link zum Anhören setzen; --link "" entfernt ihn')

    e = sub.add_parser('entfernen', help='Lied löschen')
    e.add_argument('id')

    l = sub.add_parser('liste', help='Liste bearbeiten (wird bei Bedarf angelegt)')
    l.add_argument('name')
    l.add_argument('--hinzufuegen', nargs='+', metavar='ID')
    l.add_argument('--entfernen', nargs='+', metavar='ID')
    l.add_argument('--loeschen', action='store_true', help='ganze Liste löschen')

    n = sub.add_parser('noten', help='Notenbilder eines Liedes setzen oder entfernen')
    n.add_argument('id')
    n.add_argument('bilder', nargs='*', metavar='BILD')
    n.add_argument('--entfernen', action='store_true', help='Noten des Liedes entfernen')

    m = sub.add_parser('stimmen', help='MIDI-Dateien je Stimme setzen oder entfernen')
    m.add_argument('id')
    m.add_argument('dateien', nargs='*', metavar='MIDI',
                   help='MIDI-Dateien; Stimme aus dem Namensende: -s Sopran, -a Alt, -t Tenor, -b Bass')
    m.add_argument('--name', action='append', help='Stimmname je Datei in gleicher Reihenfolge (statt aus dem Dateinamen)')
    m.add_argument('--aufteilen', action='store_true',
                   help='eine mehrstimmige MIDI-Datei (eine Spur je Stimme, z.B. Taizé 4voix) in Stimmen aufteilen')
    m.add_argument('--entfernen', action='store_true', help='Stimmen des Liedes entfernen')

    sub.add_parser('scan', help='privat/data nach neuen oder geänderten Liedern durchsuchen')
    o = sub.add_parser('aus-ordner', help='Lied aus privat/data einlesen (.txt + .pdf + .mid)')
    o.add_argument('gruppe', help='Name wie von `scan` angezeigt, z.B. "taize/Ubi caritas"')
    o.add_argument('--liste', action='append', help='in diese Liste aufnehmen (mehrfach möglich)')
    o.add_argument('--ersetzen', action='store_true', help='vorhandenes Lied aktualisieren')
    o.add_argument('--id', help='eigene id (Standard: aus dem Titel)')
    o.add_argument('--probelauf', action='store_true', help='nur zeigen, was passieren würde')
    k = sub.add_parser('verknuepfen', help='vorhandenes Lied mit einer Dateigruppe verbinden')
    k.add_argument('gruppe')
    k.add_argument('id')
    k2 = sub.add_parser('akkorde', help='Gitarrenakkorde aus einer Muster-Datei (.akkorde) setzen')
    k2.add_argument('id')
    k2.add_argument('muster', nargs='?', metavar='DATEI')
    k2.add_argument('--entfernen', action='store_true')

    x = sub.add_parser('musicxml', help='Noten als MusicXML anhängen (App zeichnet sie selbst)')
    x.add_argument('id')
    x.add_argument('xml_datei', nargs='?', metavar='DATEI')
    x.add_argument('--entfernen', action='store_true')

    fa = sub.add_parser('fassung', help='weitere Fassung (z.B. 2-stimmig) mit eigenen Noten/Stimmen setzen oder entfernen')
    fa.add_argument('id')
    fa.add_argument('name', nargs='?', help='Name der Fassung, z.B. "2-stimmig"')
    fa.add_argument('--musicxml', metavar='DATEI')
    fa.add_argument('--midi', nargs='+', metavar='DATEI', help='eine mehrstimmige Datei (eine Spur je Stimme) oder einzelne Dateien')
    fa.add_argument('--aufteilen', action='store_true', help='mehrstimmige MIDI-Datei muss aufgeteilt werden')
    fa.add_argument('--bilder', nargs='+', metavar='DATEI', help='Notenbilder/PDF dieser Fassung')
    fa.add_argument('--hauptname', metavar='NAME', help='Name der Hauptfassung, z.B. 4-stimmig ("" entfernt ihn)')
    fa.add_argument('--entfernen', action='store_true')

    i = sub.add_parser('ignorieren', help='Dateigruppe beim Scan übergehen')
    i.add_argument('gruppe')

    u = sub.add_parser('uebernehmen', help='neue/geänderte Lieder aus einer App-Datei zeigen und übernehmen')
    u.add_argument('app_datei', metavar='DATEI', help='aus der App weitergegebene Datei (z.B. aus WhatsApp gesichert)')
    u.add_argument('--alle', action='store_true', help='alle neuen und geänderten Lieder übernehmen')
    u.add_argument('--id', nargs='+', help='nur diese Lieder übernehmen')
    u.add_argument('--liste', action='append', help='neue Lieder in diese Liste aufnehmen (mehrfach möglich)')

    sub.add_parser('uebersicht', help='alle Lieder und Listen ohne Text')
    v = sub.add_parser('vorschau', help='formatierte Texte im Browser ansehen')
    v.add_argument('ids', nargs='*')
    sub.add_parser('export', help='Datei für den Versand erzeugen')

    args = p.parse_args(argv)
    if getattr(args, 'gruppe', None):
        args.gruppe = unicodedata.normalize('NFC', args.gruppe)
    commands = {'hinzufuegen': cmd_hinzufuegen, 'bearbeiten': cmd_bearbeiten, 'entfernen': cmd_entfernen,
                'liste': cmd_liste, 'noten': cmd_noten, 'stimmen': cmd_stimmen, 'scan': cmd_scan,
                'aus-ordner': cmd_aus_ordner, 'verknuepfen': cmd_verknuepfen, 'ignorieren': cmd_ignorieren, 'akkorde': cmd_akkorde, 'musicxml': cmd_musicxml, 'fassung': cmd_fassung, 'uebernehmen': cmd_uebernehmen, 'uebersicht': cmd_uebersicht, 'vorschau': cmd_vorschau, 'export': cmd_export}
    try:
        data = load(args.datei)
        if commands[args.befehl](args, data):
            save(args.datei, data)
            print(f'Gespeichert: {args.datei} ({lieder(len(data["songs"]))}, {len(data["lists"])} Listen)')
    except Fehler as err:
        print(f'FEHLER: {err}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
