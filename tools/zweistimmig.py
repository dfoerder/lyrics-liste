#!/usr/bin/env python3
"""Aus einem Chorsatz (Übungsstimmen Sopran, Alt, Bass und meist Tenor) eine einfache 2-stimmige Fassung
ableiten: Melodie (= Sopran) und eine 2. Stimme im Rhythmus des Alts.

Aufruf: python3 tools/zweistimmig.py <sammlung.json> [--id ID …] [--ziel DATEI] [--name 2-stimmig] [--hauptname 4-stimmig]

Die 2. Stimme nimmt an jeder Stelle einen Ton aus dem Akkord, den alle vier Stimmen dort bilden, und
liegt möglichst eine Terz oder Sexte unter der Melodie. Gesucht wird die Tonfolge mit den kleinsten
Sprüngen (Viterbi über alle Alt-Einsätze); der Originalton des Alts wird bevorzugt, wo er gut passt.
Rhythmus und Silbenverteilung bleiben wie im Alt (mit --rhythmus-melodie ID wie in der Melodie).
Schlusston: Einklang mit der Melodie, wenn sie auf dem Grundton endet, sonst der Grundton darunter. Umfang G3–D5 (Männer singen eine Oktave tiefer).

Ergebnis je Lied: ein weiteres Arrangement der ersten Version (Datei mit Versionen) bzw. eine Fassung in song.arrangements (alte flache Datei) mit den Übungsstimmen „Melodie“ und „2. Stimme“
(MIDI, Zeitwerte unverändert aus Sopran/Alt) und, wenn das Lied einen Chorsatz als MusicXML hat, einem
System „Melodie/2. Stimme“ (Sopran/Alt-System des Chorsatzes mit den neuen Tönen). Hat die Hauptfassung
noch keinen Namen, heißt sie „4-stimmig“ (bzw. „3-stimmig“). Gibt keine Liedtexte aus. Ohne --ziel wird die
Sammlung überschrieben.
"""
import argparse
import copy
import base64
import json
import re
import struct
import xml.etree.ElementTree as ET
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
from lieder import flatten_song, stored, FILE_TYPE  # noqa: E402  (Lieder mit Versionen ↔ flaches Arbeitsobjekt)

LO, HI = 55, 74             # G3 … D5
NAMES = {'s': 'Sopran', 'a': 'Alt', 't': 'Tenor', 'b': 'Bass'}
# Kosten des Abstands Melodie → 2. Stimme (Halbtöne)
INTERVAL_COST = {3: 0, 4: 0, 8: .7, 9: .7, 15: 1.8, 16: 1.8, 7: 2.2, 5: 2.6, 12: 5, 0: 5, 10: 4, 6: 4,
                 2: 5, 1: 6, 11: 6, 13: 6, 14: 6}
SHARPS = [('C', 0), ('C', 1), ('D', 0), ('D', 1), ('E', 0), ('F', 0), ('F', 1), ('G', 0), ('G', 1), ('A', 0), ('A', 1), ('B', 0)]
FLATS = [('C', 0), ('D', -1), ('D', 0), ('E', -1), ('E', 0), ('F', 0), ('G', -1), ('G', 0), ('A', -1), ('A', 0), ('B', -1), ('B', 0)]


# ---------- MIDI lesen und schreiben (Ereignisse bleiben, nur Tonhöhen ändern sich)

def vlq_read(b, p):
    v = 0
    while True:
        c = b[p]; p += 1
        v = (v << 7) | (c & 0x7F)
        if not c & 0x80:
            return v, p


def vlq(n):
    out = [n & 0x7F]; n >>= 7
    while n:
        out.insert(0, (n & 0x7F) | 0x80); n >>= 7
    return bytes(out)


def parse_midi(raw):
    """→ (Kopf-Bytes, [Spur: [(Zeit, Bytes des Ereignisses ohne Running Status)]])"""
    hlen = struct.unpack('>I', raw[4:8])[0]
    head, pos, tracks = raw[:8 + hlen], 8 + hlen, []
    while pos + 8 <= len(raw):
        ln = struct.unpack('>I', raw[pos + 4:pos + 8])[0]
        data, pos = raw[pos + 8:pos + 8 + ln], pos + 8 + ln
        q = t = status = 0
        events = []
        while q < len(data):
            d, q = vlq_read(data, q)
            t += d
            c = data[q]
            if c == 0xFF:
                l, q2 = vlq_read(data, q + 2)
                events.append((t, data[q:q2 + l])); q = q2 + l
                continue
            if c in (0xF0, 0xF7):
                l, q2 = vlq_read(data, q + 1)
                events.append((t, data[q:q2 + l])); q = q2 + l
                continue
            if c & 0x80:
                status = c; q += 1
            n = 1 if status & 0xF0 in (0xC0, 0xD0) else 2
            events.append((t, bytes([status]) + data[q:q + n])); q += n
        tracks.append(events)
    return head, tracks


def write_midi(head, tracks):
    out = head
    for events in tracks:
        body, last = b'', 0
        for t, ev in sorted(events, key=lambda e: e[0]):   # stabil: Reihenfolge je Zeitpunkt bleibt
            body += vlq(t - last) + ev; last = t
        out += b'MTrk' + struct.pack('>I', len(body)) + body
    return out


def notes_of(tracks):
    """Alle Töne (Beginn, Ende, Tonhöhe) der Datei."""
    notes = []
    for events in tracks:
        open_ = {}
        for t, ev in events:
            hi = ev[0] & 0xF0
            if hi == 0x90 and ev[2] > 0:
                open_.setdefault(ev[1], []).append(t)
            elif hi == 0x80 or (hi == 0x90 and ev[2] == 0):
                if open_.get(ev[1]):
                    notes.append((open_[ev[1]].pop(0), t, ev[1]))
    return sorted(notes)


def from_uri(uri):
    return base64.b64decode(uri.split(',', 1)[1])


def to_uri(raw):
    return 'data:audio/midi;base64,' + base64.b64encode(raw).decode()


def rename_track(tracks, name):
    """Spurname (Meta 0x03) der Notenspur setzen."""
    for events in tracks:
        if any(ev[0] & 0xF0 == 0x90 for _, ev in events if ev[0] != 0xFF):
            nb = name.encode('utf-8')
            events[:] = [e for e in events if not (e[1][0] == 0xFF and e[1][1] == 0x03)]
            events.insert(0, (0, b'\xff\x03' + vlq(len(nb)) + nb))


# ---------- 2. Stimme wählen

def sounding(notes, t):
    return [p for s, e, p in notes if s <= t < e]


def choose(alto_onsets, notes_by_voice, div, scale=None):
    """alto_onsets: [(Zeit, Originalton)] → neue Töne (Viterbi: Akkordton, Terz/Sexte, kleine Sprünge)."""
    sop = notes_by_voice['Sopran']
    others = [n for v, ns in notes_by_voice.items() for n in ns]
    layers = []
    for k, (t, orig) in enumerate(alto_onsets):
        top = sounding(sop, t)
        sp = max(top) if top else None
        pcs = {p % 12 for p in sounding(others, t)} | {orig % 12}
        low = sounding(others, t)
        bass = min(low) % 12 if low else None
        if sp is not None and scale and len(pcs) == 1:
            # Alle Stimmen im Einklang: Töne des ersten Hauptdreiklangs (I, V, IV), der den Melodieton enthält
            # (unter F in F-Dur also A oder C, nicht das D)
            tonic = scale_tonic(scale)
            for root in (tonic, (tonic + 7) % 12, (tonic + 5) % 12):
                triad = {root, (root + 4) % 12, (root + 7) % 12}
                if sp % 12 in triad:
                    pcs |= triad
                    break
        elif sp is not None and scale and len(pcs) == 2 and orig == sp:
            # Sopran und Alt im Einklang: leitereigene Terz unter der Melodie nur, wenn sie mit den
            # klingenden Tönen einen Dreiklang über dem Basston bildet (kein a über C–E)
            for i in (3, 4):
                c = (sp - i) % 12
                if c in scale and is_triad_on(pcs | {c}, bass):
                    pcs.add(c)
        if k == len(alto_onsets) - 1 and sp is not None:
            # Schlusston: Einklang, wenn die Melodie auf dem Grundton (Basston) endet, sonst der Grundton darunter
            if bass is None or sp % 12 == bass:
                end = sp
            else:
                end = next((q for q in range(sp - 1, LO - 1, -1) if q % 12 == bass), orig)
            layers.append([(end if LO <= end <= HI else orig, 0)])
            continue
        if sp is None:                                   # Melodie pausiert: Alt-Ton behalten
            layers.append([(orig, 0)])
            continue
        cands = []
        for p in range(LO, min(HI, sp) + 1):
            if p % 12 not in pcs and p != orig:
                continue
            cost = INTERVAL_COST.get(sp - p, 6 + (sp - p - 16))
            if p == orig:
                cost -= 1.2
            cands.append((p, cost))
        if not cands:
            cands = [(orig, 0)]
        layers.append(cands)
    # Viterbi
    best = [{p: (c, None) for p, c in layers[0]}]
    for k in range(1, len(layers)):
        row = {}
        for p, c in layers[k]:
            prev, val = min(((q, best[-1][q][0] + leap_cost(abs(p - q))) for q in best[-1]), key=lambda x: x[1])
            row[p] = (val + c, prev)
        best.append(row)
    p = min(best[-1], key=lambda q: best[-1][q][0])
    out = [p]
    for k in range(len(best) - 1, 0, -1):
        p = best[k][p][1]
        out.append(p)
    return out[::-1]


def scale_tonic(scale):
    """Grundton der Dur-Tonleiter (die Tonklasse, deren große Terz und Quinte auch in der Leiter liegen, mit Leitton)."""
    return next(t for t in range(12) if {t, (t + 4) % 12, (t + 7) % 12, (t + 11) % 12} <= scale and (t + 5) % 12 in scale)


def is_triad_on(pcs, root):
    """Bilden die Tonklassen einen Dur- oder Moll-Dreiklang (oder Teil davon) mit root als Grundton?"""
    return root is not None and any(pcs <= {root, (root + third) % 12, (root + 7) % 12} for third in (3, 4))


def leap_cost(d):
    return {0: 0, 1: .3, 2: .4, 3: 1.2, 4: 1.5, 5: 2.2, 7: 3}.get(d, 2 + d * .5)


# ---------- MusicXML: Sopran/Alt-System behalten, Alt-Töne ersetzen

def playback_order(measures):
    """Takt-Reihenfolge beim Singen: einfache Wiederholungen mit 1./2. Schluss (je zweimal)."""
    order, i, start, passed, n = [], 0, 0, set(), len(measures)
    pass_no = 1
    while i < n and len(order) < 4 * n:
        m = measures[i]
        rep_f = m.find("barline/repeat[@direction='forward']")
        if rep_f is not None and i not in passed:
            start, pass_no = i, 1
        ending = m.find('barline/ending')
        nums = {int(x) for x in re.findall(r'\d+', ending.get('number', ''))} if ending is not None else None
        if nums and pass_no not in nums:
            i += 1
            continue
        order.append(i)
        rep_b = m.find("barline/repeat[@direction='backward']")
        if rep_b is not None and (i, start) not in passed:
            passed.add((i, start))
            passed.add(start)
            pass_no = 2
            i = start
            continue
        i += 1
    return order


def melody_rhythm_voice(measure):
    """Stimme 2 eines Takts durch eine Kopie der Melodie (Stimme 1) ersetzen – gleicher Rhythmus, Hals nach unten."""
    kids = list(measure)
    for el in kids:
        if el.tag == 'backup' or (el.tag == 'note' and el.findtext('voice') == '2'):
            measure.remove(el)
    v1 = [el for el in measure.findall('note') if el.findtext('voice') == '1']
    if not v1:
        return
    length = sum(int(n.findtext('duration') or 0) for n in v1 if n.find('chord') is None)
    backup = ET.SubElement(measure, 'backup')
    ET.SubElement(backup, 'duration').text = str(length)
    for n in v1:
        if n.find('chord') is not None:
            continue
        c = copy.deepcopy(n)
        c.find('voice').text = '2'
        for tag in ('lyric', 'beam'):
            for el in c.findall(tag):
                c.remove(el)
        st = c.find('stem')
        if st is not None:
            st.text = 'down'
        # vor dem Taktstrich einordnen
        bar = measure.find('barline[@location="right"]')
        if bar is not None:
            measure.remove(bar)
            measure.append(c)
            measure.append(bar)
        else:
            measure.append(c)


def rewrite_xml(xml, new_pitches, fifths_default=0, melody_rhythm=False):
    head = xml[:xml.index('<score-partwise')]
    root = ET.fromstring(xml[len(head):])
    plist = root.find('part-list')
    parts = {sp.get('id'): sp for sp in plist.findall('score-part')}
    target = next((pid for pid, sp in parts.items() if re.match(r'Sopran\s*/\s*Alt', sp.findtext('part-name') or '')), None)
    if not target:
        raise ValueError('kein System „Sopran/Alt“')
    for pid, sp in parts.items():
        if pid != target:
            plist.remove(sp)
    parts[target].find('part-name').text = 'Melodie/2. Stimme'
    for part in root.findall('part'):
        if part.get('id') != target:
            root.remove(part)
    part = root.find(f"part[@id='{target}']")
    if melody_rhythm:
        for m in part.findall('measure'):
            melody_rhythm_voice(m)
    fifths = int(part.findtext('.//key/fifths') or fifths_default)
    spell = FLATS if fifths < 0 else SHARPS
    k, current = -1, None
    measures = part.findall('measure')
    order = playback_order(measures)
    seen = set()
    for mi in order:
        measure = measures[mi]
        again = mi in seen
        seen.add(mi)
        for note in list(measure.findall('note')):
            if note.findtext('voice') != '2' or note.find('rest') is not None:
                continue
            if note.find('chord') is not None:            # zweiter Ton eines Akkords: weglassen
                measure.remove(note)
                continue
            tie_stop = any(t.get('type') == 'stop' for t in note.findall('tie'))
            if not tie_stop:
                k += 1
                if k >= len(new_pitches):
                    raise ValueError('mehr Alt-Töne in den Noten als in der MIDI-Datei')
                current = new_pitches[k]
            if again:
                continue
            step, alter = spell[current % 12]
            pitch = note.find('pitch')
            for child in list(pitch):
                pitch.remove(child)
            ET.SubElement(pitch, 'step').text = step
            if alter:
                ET.SubElement(pitch, 'alter').text = str(alter)
            ET.SubElement(pitch, 'octave').text = str(current // 12 - 1)
            acc = note.find('accidental')
            if acc is not None:
                note.remove(acc)
    if k + 1 != len(new_pitches):
        raise ValueError(f'{k + 1} Alt-Töne in den Noten, {len(new_pitches)} in der MIDI-Datei')
    return head + ET.tostring(root, encoding='unicode') + '\n'


# ---------- je Lied

def make_two_voice(song, name, melody_rhythm=False, unison=()):
    voices = {v['name']: v for v in song.get('voices', [])}
    if not {'Sopran', 'Alt', 'Bass'} <= set(voices):
        return None, 'kein Chorsatz (Sopran, Alt, Bass fehlen)'
    parsed = {n: parse_midi(from_uri(voices[n]['midi'])) for n in ('Sopran', 'Alt', 'Tenor', 'Bass') if n in voices}
    div = struct.unpack('>H', parsed['Alt'][0][12:14])[0]
    notes = {n: notes_of(tr) for n, (_, tr) in parsed.items()}
    # Einsätze der 2. Stimme: im Rhythmus des Alts – oder der Melodie (dann gilt der dort klingende Alt-Ton
    # als Originalton). Bei Akkorden nur der oberste Ton.
    src = 'Sopran' if melody_rhythm else 'Alt'
    onsets = {}
    for s, e, p in notes[src]:
        onsets[s] = max(onsets.get(s, 0), p)
    if melody_rhythm:
        alto = [(t, max(sounding(notes['Alt'], t) or [p])) for t, p in sorted(onsets.items())]
    else:
        alto = sorted(onsets.items())
    fifths = key_fifths(parsed, song.get('musicxml'))
    tonic = (fifths * 7) % 12
    scale = {(tonic + i) % 12 for i in (0, 2, 4, 5, 7, 9, 11)}
    new = choose(alto, notes, div, scale)
    # Einklang von Hand: an diesen Stellen (Takt, Schlag in Vierteln) singt die 2. Stimme den Melodieton
    if unison:
        bar_q = bar_quarters(parsed)
        for bar, beat in unison:
            tick = round(((bar - 1) * bar_q + (beat - 1)) * div)
            for k, (t, _) in enumerate(alto):
                if t == tick and sounding(notes['Sopran'], t):
                    new[k] = max(sounding(notes['Sopran'], t))
    mapping = dict(zip([t for t, _ in alto], new))
    # Alt-MIDI umschreiben: Note-on am Einsatz bekommt den neuen Ton, das passende Note-off ebenso
    head, tracks = parsed[src]
    tracks = [list(ev) for ev in tracks]
    for events in tracks:
        open_, out = {}, []
        for t, ev in events:
            hi = ev[0] & 0xF0
            if hi == 0x90 and ev[2] > 0:
                if ev[1] != onsets.get(t):                       # unterer Akkordton im Alt: weglassen
                    open_.setdefault(ev[1], []).append(None)
                    continue
                np_ = mapping[t]
                open_.setdefault(ev[1], []).append(np_)
                out.append((t, bytes([ev[0], np_, ev[2]])))
            elif hi == 0x80 or (hi == 0x90 and ev[2] == 0):
                np_ = open_[ev[1]].pop(0) if open_.get(ev[1]) else ev[1]
                if np_ is None:
                    continue
                out.append((t, bytes([ev[0], np_, ev[2]])))
            else:
                out.append((t, ev))
        events[:] = out
    rename_track(tracks, '2. Stimme')
    second = write_midi(head, tracks)
    sh, st = parsed['Sopran']
    st = [list(ev) for ev in st]
    rename_track(st, 'Melodie')
    melody = write_midi(sh, st)
    arr = {'name': name, 'voices': [{'name': 'Melodie', 'midi': to_uri(melody)}, {'name': '2. Stimme', 'midi': to_uri(second)}]}
    note = ''
    if song.get('musicxml'):
        try:
            arr['musicxml'] = rewrite_xml(song['musicxml'], new, melody_rhythm=melody_rhythm)
        except ValueError as e:
            note = f' – Noten nicht erzeugt ({e})'
    else:
        note = ' – ohne Noten (Lied hat keinen Chorsatz als MusicXML)'
    changed = sum(1 for (_, o), n in zip(alto, new) if o != n)
    sp = notes['Sopran']
    ints = [max(sounding(sp, t)) - n for (t, _), n in zip(alto, new) if sounding(sp, t)]
    thirds = sum(1 for i in ints if i % 12 in (3, 4, 8, 9))
    lo, hi = min(new), max(new)
    info = (f'{len(new)} Töne, {changed} anders als im Alt, {thirds * 100 // max(1, len(ints))} % Terzen/Sexten, '
            f'Umfang {pname(lo)}–{pname(hi)}' + note)
    return arr, info


def bar_quarters(parsed):
    for _, tracks in parsed.values():
        for events in tracks:
            for _, ev in events:
                if ev[0] == 0xFF and ev[1] == 0x58:
                    return ev[3] * 4 / (2 ** ev[4])
    return 4


def key_fifths(parsed, xml):
    for _, tracks in parsed.values():
        for events in tracks:
            for _, ev in events:
                if ev[0] == 0xFF and ev[1] == 0x59:
                    return struct.unpack('b', ev[3:4])[0]
    m = re.search(r'<fifths>(-?\d+)</fifths>', xml or '')
    return int(m.group(1)) if m else 0


def pname(p):
    return ['C', 'Cis', 'D', 'Es', 'E', 'F', 'Fis', 'G', 'Gis', 'A', 'B', 'H'][p % 12] + str(p // 12 - 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('datei', type=Path)
    ap.add_argument('--id', nargs='+')
    ap.add_argument('--ziel', type=Path)
    ap.add_argument('--name', default='2-stimmig')
    ap.add_argument('--hauptname')
    ap.add_argument('--einklang', nargs='+', default=[], metavar='ID:TAKT.SCHLAG',
                    help='2. Stimme singt hier den Melodieton, z.B. tochter-zion:2.3 (Takt 2, 3. Viertel)')
    ap.add_argument('--rhythmus-melodie', nargs='+', default=[], metavar='ID',
                    help='bei diesen Liedern singt die 2. Stimme im Rhythmus der Melodie statt des Alts')
    a = ap.parse_args()
    data = json.loads(a.datei.read_text(encoding='utf-8'))
    structured = data.get('type') == FILE_TYPE or any(s.get('versions') for s in data['songs'])
    data['songs'] = [flatten_song(s) for s in data['songs']]   # erste Version / erstes Arrangement flach
    done = 0
    for s in data['songs']:
        if a.id and s['id'] not in a.id:
            continue
        uni = [tuple(float(x) for x in spec.split(':', 1)[1].split('.', 1)) for spec in a.einklang
               if spec.split(':', 1)[0] == s['id']]
        arr, info = make_two_voice(s, a.name, s['id'] in a.rhythmus_melodie, uni)
        if not arr:
            if a.id:
                print(f'– {s["title"]}: {info}')
            continue
        names = {v['name'] for v in s['voices']}
        if not s.get('arrangementName') or a.hauptname:
            s['arrangementName'] = a.hauptname or ('4-stimmig' if 'Tenor' in names else '3-stimmig')
        if s.get('chords'):   # Akkorde des Haupt-Arrangements gelten auch hier (gleicher Text)
            arr['chords'] = [{'name': (s.get('_rest') or {}).get('chords_name') or 'Standard', 'chords': s['chords'],
                              **({'capo': s['capo']} if s.get('capo') else {})}]
        s['arrangements'] = [x for x in s.get('arrangements', []) if x['name'].casefold() != a.name.casefold()] + [arr]
        print(f'✓ {s["title"]}: {info}')
        done += 1
    target = a.ziel or a.datei
    out = stored(data) if structured else data
    target.write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{done} Fassungen „{a.name}“ → {target}')


if __name__ == '__main__':
    main()
