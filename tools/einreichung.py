#!/usr/bin/env python3
"""Eingereichte Lieder (App: „Lied einreichen“) prüfen und auf Freigabe ins öffentliche Verzeichnis dev/lieder aufnehmen.

  python3 tools/einreichung.py pruefen   <nummer|datei>              Prüfbericht (Markdown, ohne Liedtext)
  python3 tools/einreichung.py aufnehmen <nummer|datei> [--auch-normal]
  python3 tools/einreichung.py selbsttest

<nummer> = GitHub-Issue von dfoerder/lyrics-liste, <datei> = direkt geschickte Datei. Im Issue steckt das Lied entweder im Text
(gzip + base64url zwischen den Marken) oder in einer angehängten .txt/.json-Datei. Der Inhalt kommt von Fremden: Es wird nur
übernommen, was hier Feld für Feld geprüft ist, und nichts davon ausgeführt.

Ablauf auf GitHub (.github/workflows/einreichung.yml): neues Issue → `pruefen` schreibt einen Kommentar und setzt ein Etikett;
klebt der Besitzer das Etikett „aufnehmen“ an, läuft `aufnehmen`.
"""
import base64, hashlib, html, json, os, re, shutil, subprocess, sys, tempfile, urllib.request, zlib
import xml.etree.ElementTree as ET
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import freie_lieder as fl

REPO = 'dfoerder/lyrics-liste'
MARKE = 'lyrics-liste-einreichung'
MAX = 3_000_000
APP = 'https://dfoerder.github.io/lyrics-liste/dev/'
STEP = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)


class Fehler(Exception):
    pass


def http(url, kopf=None):
    r = urllib.request.Request(url, headers={'User-Agent': MARKE, **(kopf or {})})
    with urllib.request.urlopen(r, timeout=60) as h:
        d = h.read(MAX + 1)
    if len(d) > MAX:
        raise Fehler('Die Datei ist zu gross.')
    return d


def issue(nr):
    kopf = {'Accept': 'application/vnd.github+json'}
    if os.environ.get('GH_TOKEN'):
        kopf['Authorization'] = 'Bearer ' + os.environ['GH_TOKEN']
    return json.loads(http(f'https://api.github.com/repos/{REPO}/issues/{int(nr)}', kopf))


def aus_text(body):
    """Issue-Text → Bytes der Lieder-Datei"""
    m = re.search(MARKE + r':v1:([A-Za-z0-9_-]+)', body or '')
    if m:
        try:
            z = zlib.decompressobj(31)
            roh = z.decompress(base64.urlsafe_b64decode(m[1] + '=' * (-len(m[1]) % 4)), MAX)
            if z.unconsumed_tail or not z.eof:
                raise ValueError
            return roh
        except ValueError:
            raise Fehler('Die Lied-Daten im Text sind beschädigt.')
        except zlib.error:
            raise Fehler('Die Lied-Daten im Text sind beschädigt.')
    urls = re.findall(r'\((https://github\.com/user-attachments/files/\d+/[\w.%-]+\.(?:txt|json))\)', body or '')
    if not urls:
        raise Fehler('Es fehlt noch die Datei: Bitte die Datei „einreichung-….txt“, die die App gespeichert hat, hier anhängen (Issue bearbeiten).')
    return http(urls[-1])


def text(x, n, was, leer=False):
    if x is None:
        x = ''
    if not isinstance(x, str) or len(x) > n or re.search(r'[\x00-\x08\x0b-\x1f\u202a-\u202e\u2066-\u2069]', x):
        raise Fehler(f'{was}: ungültig oder zu lang.')
    if not x.strip() and not leer:
        raise Fehler(f'{was}: fehlt.')
    return x


def zeile(x, n, was, leer=False):
    return re.sub(r'\s+', ' ', text(x, n, was, leer)).strip()


def rechte(r, was):
    r = r if isinstance(r, dict) else {}
    if r.get('status') not in fl.FREE:
        raise Fehler(f'{was}: nicht als frei angegeben.')
    note = zeile(r.get('note'), 600, was, True)
    return {'status': r['status'], **({'note': note} if note else {})}


def noten(xml, was):
    xml = text(xml.replace('\r\n', '\n') if isinstance(xml, str) else xml, 1_500_000, was)
    if '<!ENTITY' in xml:
        raise Fehler(f'{was}: unerlaubter Inhalt.')
    xml = re.sub(r'<!DOCTYPE[^>\[]*>\s*', '', xml, count=1)
    try:
        root = ET.fromstring(xml.encode())
    except (ET.ParseError, ValueError):
        raise Fehler(f'{was}: die MusicXML-Datei ist nicht lesbar.')
    if root.tag != 'score-partwise' or xml.count('<part-list>') != 1 or root.find('part/measure') is None:
        raise Fehler(f'{was}: keine brauchbare MusicXML-Partitur.')
    return xml


def akkorde(l, lyrics, was):
    out = []
    for c in l if isinstance(l, list) else []:
        t = text(c.get('chords'), 30000, was)
        if re.sub(r'\[[^\]\n]*\]', '', t) != lyrics:
            raise Fehler(f'{was}: der Text unter den Akkorden stimmt nicht mit dem Liedtext überein.')
        e = {'name': zeile(c.get('name') or 'Standard', 60, was), 'chords': t}
        if isinstance(c.get('capo'), int) and 0 < c['capo'] <= 12:
            e['capo'] = c['capo']
        out.append(e)
    return out[:6]


def lesen(roh):
    """Bytes → (Lied, Angaben); baut beides aus geprüften Feldern neu auf"""
    try:
        d = json.loads(roh.decode('utf-8'))
        s, a = d['songs'][0], d['submission']
        v = s['versions'][0]
        c = v['credits']
        assert d['type'] == fl.FILE_TYPE and len(d['songs']) == 1 and len(s['versions']) == 1 and isinstance(a, dict) and isinstance(c, dict)
    except (ValueError, KeyError, IndexError, TypeError, AssertionError, RecursionError):
        raise Fehler('Das ist keine Datei aus „Lied einreichen“.')
    sid = s.get('id')
    if not isinstance(sid, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,79}', sid):
        raise Fehler('Ungültige Kennung des Liedes.')
    if a.get('sammlung') not in dict(fl.SAMMLUNGEN):
        raise Fehler('Die Kategorie fehlt.')
    if a.get('sprache') not in dict(fl.SPRACHEN):
        raise Fehler('Die Sprache fehlt.')
    themen = a.get('themen')
    if not isinstance(themen, list) or not themen or not all(isinstance(t, str) and t in dict(fl.THEMEN) for t in themen):
        raise Fehler('Das Thema fehlt.')
    lyrics = text(v.get('lyrics'), 20000, 'Liedtext')
    ver = {'name': 'Standard', 'performer': '', 'year': zeile(v.get('year'), 40, 'Jahr', True), 'lyrics': lyrics,
           'credits': {k: zeile(c.get(k), 200, n) for k, n in (('text', 'Autor des Textes'), ('textYear', 'Jahr des Textes'),
                                                               ('melody', 'Komponist der Melodie'), ('melodyYear', 'Jahr der Melodie'))}}
    vc = akkorde(v.get('chords'), lyrics, 'Akkorde')
    if vc:
        ver['chords'] = vc
    arrs = []
    for x in (v.get('arrangements') or [])[:8]:
        name = zeile(x.get('name') or 'Standard', 60, 'Arrangement')
        if name in [y['name'] for y in arrs]:
            raise Fehler('Zwei Arrangements haben den gleichen Namen.')
        y = {'name': name, 'rights': rechte(x.get('rights'), f'Rechte am Arrangement „{name}“')}
        xc = x.get('credits') if isinstance(x.get('credits'), dict) else {}
        if name != 'Melodie':
            y['credits'] = {'arranger': zeile(xc.get('arranger') or 'unbekannt', 200, 'Satz'), 'year': zeile(xc.get('year') or 'unbekannt', 60, 'Satz')}
        if x.get('musicxml'):
            y['musicxml'] = noten(x['musicxml'], f'Noten „{name}“')
        ac = akkorde(x.get('chords'), lyrics, f'Akkorde „{name}“')
        if ac:
            y['chords'] = ac
        arrs.append(y)
    if arrs:
        ver['arrangements'] = arrs
    song = {'id': sid, 'title': zeile(s.get('title'), 160, 'Titel'), 'writers': zeile(s.get('writers'), 300, 'Songwriter', True),
            'updated': s['updated'] if re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', str(s.get('updated'))) else '2026-01-01T00:00:00Z',
            'rights': rechte(s.get('rights'), 'Rechte am Lied'), 'versions': [ver]}
    return song, {'sammlung': a['sammlung'], 'sprache': a['sprache'], 'themen': list(dict.fromkeys(themen))[:5], 'quelle': zeile(a.get('quelle'), 300, 'Quelle')}


def schluessel(t):
    return re.sub(r'[^a-z0-9]', '', fl.slug(re.sub(r"['’‘`´]", '', t))) or t.lower()


def tonfolge(xml):
    """Tonschritte der ersten Stimme (Haltebögen zusammengefasst)"""
    p = ET.fromstring(xml.encode()).find('part')
    erste, out = None, []
    for n in p.iter('note'):
        if n.find('pitch') is None or n.find('chord') is not None or n.find('grace') is not None:
            continue
        erste = erste or n.findtext('voice') or '1'
        if (n.findtext('voice') or '1') != erste or any(t.get('type') == 'stop' for t in n.findall('tie')):
            continue
        q = n.find('pitch')
        out.append(STEP.get(q.findtext('step'), 0) + round(float(q.findtext('alter') or 0)) + 12 * int(q.findtext('octave')))
    return tuple(b - a for a, b in zip(out, out[1:]))


def pruefen(song, ang):
    """→ (Probleme, Hinweise, Fakten)"""
    p, h, v = [], [], song['versions'][0]
    kat = json.load(open(os.path.join(fl.OUT, 'katalog.json'), encoding='utf-8'))['lieder']
    if any(e['id'] == song['id'] for e in kat):
        p.append('Dieses Lied ist schon im Verzeichnis. Eine Änderung daran wird nicht automatisch übernommen.')
    gleich = [e['t'] for e in kat if schluessel(e['t']) == schluessel(song['title']) and e['id'] != song['id']]
    if gleich:
        p.append('Im Verzeichnis gibt es schon ein Lied mit diesem Titel.')
    anfang = schluessel(fl.erste_zeile(song))[:28]
    aehnlich = [e['t'] for e in kat if len(anfang) >= 14 and schluessel(e['f'])[:28] == anfang and e['t'] not in gleich and e['id'] != song['id']]
    if aehnlich:
        p.append('Gleicher Textanfang wie: ' + ', '.join(aehnlich[:3]))
    xmls = [(a['name'], a['musicxml']) for a in v.get('arrangements', []) if a.get('musicxml')]
    if xmls:
        f = tonfolge(xmls[0][1])[:16]
        treffer = []
        for e in kat if len(f) == 16 else []:
            d = json.load(open(os.path.join(fl.OUT, e['s'], e['id'] + '.json'), encoding='utf-8'))
            if any(tonfolge(a['musicxml'])[:16] == f for w in d['songs'][0]['versions'] for a in w.get('arrangements', [])[:1] if a.get('musicxml')):
                treffer.append(e['t'])
        if treffer:
            h.append('Die Melodie beginnt gleich wie bei: ' + ', '.join(treffer[:4]))
    else:
        h.append('Ohne Noten.')
    if not v.get('chords') and not any(a.get('chords') for a in v.get('arrangements', [])):
        h.append('Ohne Gitarrenakkorde.')
    c = v['credits']
    angaben = ' '.join([*c.values(), ang['quelle'], song['writers']] + [x.get('note', '') for x in [song['rights']] + [a['rights'] for a in v.get('arrangements', [])]])
    if re.search(r'©|\(c\)|copyright|ccli|all rights reserved|alle rechte', angaben + ' ' + v['lyrics'], re.I):
        p.append('In den Angaben oder im Text steht ein Copyright-Vermerk.')
    for k, n in (('text', 'Text'), ('melody', 'Melodie')):
        jahre = [int(j) for j in re.findall(r'\b(1[0-9]{3}|20[0-9]{2})\b', c[k + 'Year'])]
        if song['rights']['status'] == 'gemeinfrei' and jahre and max(jahre) >= 1930:
            (h if c[k].lower().startswith('überliefert') else p).append(f'{n} von {max(jahre)}: Frei ist das erst 70 Jahre nach dem Tod der Urheber. Todesjahr prüfen.')
        elif re.fullmatch(r'unbekannt|unknown|inconnu|sconosciuto|\?+|-+', c[k], re.I):
            h.append(f'{n}: Urheber unbekannt.')
    zeilen = [z for z in v['lyrics'].split('\n') if z.strip()]
    if len(zeilen) < 4:
        h.append('Sehr kurzer Text, vielleicht unvollständig.')
    return p, h, [('Titel', song['title']), ('Kategorie', dict(fl.SAMMLUNGEN)[ang['sammlung']]), ('Sprache', dict(fl.SPRACHEN)[ang['sprache']]),
                  ('Thema', ', '.join(dict(fl.THEMEN)[t] for t in ang['themen'])),
                  ('Text', fl.wer_wann(c['text'], c['textYear'])), ('Melodie', fl.wer_wann(c['melody'], c['melodyYear'])),
                  ('Rechte', fl.STATUS[song['rights']['status']] + (': ' + song['rights']['note'] if song['rights'].get('note') else '')),
                  ('Quelle', ang['quelle']), ('Noten', ', '.join(n for n, _ in xmls) or 'keine'), ('Umfang', f'{len(zeilen)} Zeilen Text')]


def md(x):
    """Fremder Text im Kommentar: keine Links, Erwähnungen oder Formatierung"""
    x = html.escape(re.sub(r'https?://', '', x), quote=False)
    return re.sub(r'([\\`*_\[\]()#|~!])', r'\\\1', x).replace('@', '@\u200b')


def bericht(song, ang, nr, roh, im_text=True):
    p, h, fakten = pruefen(song, ang)
    z = ['### ' + ('⚠️ Bitte genau anschauen' if p else '✅ Sieht gut aus'), '']
    z += ['- **Problem:** ' + md(x) for x in p] + ['- Hinweis: ' + md(x) for x in h] + ['', '| | |', '|---|---|']
    z += [f'| {k} | {md(w)} |' for k, w in fakten] + ['']
    if nr:
        z += [f'**Anschauen:** [In der App öffnen]({APP}?einreichung={nr})' if im_text else
              '**Anschauen:** die angehängte Datei herunterladen und in der App unter ⋯ → „Lieder importieren“ öffnen.', '']
    z += ['Diese Prüfung ist automatisch. Ob die Rechte wirklich frei sind, muss der Besitzer selbst entscheiden.',
          'Zum Aufnehmen das Etikett **aufnehmen** setzen (nur der Besitzer), sonst das Issue schliessen.', '', f'<!-- {MARKE}:{hashlib.sha256(roh).hexdigest()} -->']
    return '\n'.join(z), not p


def aufnehmen(song, ang, auch_normal=False):
    if any(l.split('\t')[0] == song['id'] for l in open(fl.TSV, encoding='utf-8')):
        raise Fehler('Dieses Lied ist schon im Verzeichnis.')
    normal = os.path.join(fl.ROOT, 'lieder')
    gleich = auch_normal and subprocess.run(['diff', '-rq', fl.OUT, normal], capture_output=True).returncode == 0
    v = song['versions'][0]
    c = v['credits']
    satz = next((a['credits'] for a in reversed(v.get('arrangements', [])) if a.get('credits')), {'arranger': '', 'year': ''})
    anhaengen(fl.TSV, [song['id'], ang['sammlung'], ang['sprache'], ','.join(ang['themen'])])
    anhaengen(fl.ANGABEN, [song['id'], '', c['text'], c['textYear'], c['melody'], c['melodyYear'], satz['arranger'], satz['year'], 'Einreichung: ' + ang['quelle']])
    with tempfile.TemporaryDirectory() as t:
        d = os.path.join(t, 'lied.json')
        json.dump({'type': fl.FILE_TYPE, 'version': 3, 'created': song['updated'][:10], 'lists': [], 'songs': [song]}, open(d, 'w', encoding='utf-8'), ensure_ascii=False)
        fl.aufnehmen(d, fl.zuordnung())
    fl.katalog(fl.zuordnung())
    if gleich:
        shutil.rmtree(normal)
        shutil.copytree(fl.OUT, normal)
    print('Aufgenommen' + (' (DEV und normale Version).' if gleich else ' (nur DEV).'))


def anhaengen(path, werte):
    t = open(path, encoding='utf-8').read()
    with open(path, 'a', encoding='utf-8') as f:
        f.write(('' if t.endswith('\n') else '\n') + '\t'.join(re.sub(r'\s+', ' ', w) for w in werte) + '\n')


def holen(quelle):
    if quelle.isdigit():
        i = issue(quelle)
        return aus_text(i.get('body')), quelle, MARKE + ':v1:' in (i.get('body') or '')
    roh = open(quelle, 'rb').read(MAX + 1)
    return roh, '', False


def selbsttest():
    k = {'text': 'Anna Muster', 'textYear': '1850', 'melody': 'überliefert', 'melodyYear': 'unbekannt'}
    d = {'type': fl.FILE_TYPE, 'version': 3, 'created': '2026-12-29', 'lists': [],
         'submission': {'sammlung': 'kirchenlieder-de', 'sprache': 'de', 'themen': ['lob'], 'quelle': 'Test @dfoerder [x](http://x)'},
         'songs': [{'id': 'app-test-ab12', 'title': 'Testlied zum Prüfen', 'writers': 'Anna Muster', 'updated': '2026-12-29T10:00:00Z', 'rights': {'status': 'gemeinfrei'},
                    'versions': [{'name': 'Standard', 'lyrics': 'eins\nzwei\ndrei\nvier', 'credits': k}]}]}
    roh = json.dumps(d).encode()
    co = zlib.compressobj(9, zlib.DEFLATED, 31)
    body = f'Hallo\n{MARKE}:v1:' + base64.urlsafe_b64encode(co.compress(roh) + co.flush()).decode().rstrip('=') + '\n'
    assert aus_text(body) == roh
    t, ok = bericht(*lesen(roh), '1', roh)
    assert ok and '@dfoerder' not in t and 'http://x' not in t, t
    for weg in (lambda x: x['songs'][0]['rights'].update(status='geschuetzt'), lambda x: x['submission'].update(sammlung='../x'),
                lambda x: x['songs'][0].update(id='../../x'), lambda x: x['submission'].update(quelle='')):
        x = json.loads(roh)
        weg(x)
        try:
            lesen(json.dumps(x).encode())
        except Fehler:
            continue
        raise AssertionError('sollte abgelehnt werden')
    print('Selbsttest in Ordnung')


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ('pruefen', 'aufnehmen', 'selbsttest'):
        sys.exit(__doc__)
    if sys.argv[1] == 'selbsttest':
        return selbsttest()
    try:
        roh, nr, im_text = holen(sys.argv[2])
        song, ang = lesen(roh)
        if sys.argv[1] == 'pruefen':
            t, ok = bericht(song, ang, nr, roh, im_text)
            print(t)
            sys.exit(0 if ok else 3)
        soll = os.environ.get('GEPRUEFT', '')
        if nr and not soll.endswith(hashlib.sha256(roh).hexdigest()):
            raise Fehler('Das Lied wurde seit der Prüfung geändert. Bitte die neue Prüfung abwarten und das Etikett nochmals setzen.')
        aufnehmen(song, ang, '--auch-normal' in sys.argv)
    except Fehler as e:
        print('### ❌ So geht es noch nicht\n\n' + md(str(e)))
        sys.exit(2)


if __name__ == '__main__':
    main()
