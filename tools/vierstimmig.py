#!/usr/bin/env python3
"""Vierstimmige Sätze (Sopran, Alt, Tenor, Bass) für die gemeinfreien Lieder, die nur „Melodie“ und „2-stimmig“ haben.

  python3 tools/vierstimmig.py [--choralbuch ORDNER] [--id ID …]     danach: python3 tools/freie_lieder.py

1. Gibt es zur selben Melodie schon einen gemeinfreien Satz, wird er übernommen (transponiert, an den Rhythmus des Liedes
   angepasst): aus einem anderen Lied des Verzeichnisses oder, mit --choralbuch, aus dem «Anhaltischen Choralbuch digital»
   (https://github.com/axelberndt/Anhaltisches-Choralbuch-digital, Sätze von Rudolf Haase, † 1916, Edition CC BY 4.0; ORDNER
   enthält die .mei-Dateien). Bedingung: Tonfolge der Melodie genau gleich, Umfänge singbar, Rhythmus sauber übertragbar.
2. Sonst wird ein schlichter Satz gerechnet (Status `ki`): Sopran = Melodie, unverändert; die Harmonien folgen den
   Gitarrenakkorden, wo ein Melodieton nicht dazu passt, einem verwandten Akkord. Viterbi über alle Lagen: Umfänge, keine
   Stimmkreuzung, keine Quint- und Oktavparallelen, Terz immer dabei, Leitton und Septime aufgelöst, kleine Schritte,
   Grundton im Bass am Schluss. Die Unterstimmen singen je Silbe einen Ton; bei Bindungen hält die Silbe, bis der Akkord wechselt.

Trägt das Arrangement „4-stimmig“ als letztes ein (vorhandene bleiben unverändert), setzt `updated` neu und schreibt den Verfasser
des Satzes in tools/freie_lieder_angaben.tsv. Braucht numpy. Gibt keine Liedtexte aus.
"""
import argparse, collections, datetime, difflib, glob, json, os, re, sys
import xml.etree.ElementTree as ET
from fractions import Fraction as F
import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
OUT = os.path.join(ROOT, 'dev', 'lieder')
ANGABEN = os.path.join(ROOT, 'tools', 'freie_lieder_angaben.tsv')
NAME = '4-stimmig'
STEP = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)
UMFANG = [(53, 74), (47, 69), (40, 62)]             # Alt, Tenor, Bass (harte Grenzen)
KOMFORT = [(57, 71), (50, 65), (43, 59)]
GEMEINFREIE_SETZER = {'Rudolf Haase': '1841–1916', 'Michael Praetorius': '1571–1621', 'Samuel Mareschal': '1554–1640',
                      'Johann Gottfried Schicht': '1753–1823'}


def midi(q):
    return STEP[q[0]] + q[1] + 12 * (q[2] + 1)


# ---------- lesen

def noten(xml, voice='1', part=0):
    """[(Beginn, Dauer, Ton|None, Silbe|None)] in Vierteln, Haltebögen zusammengefasst"""
    p, t0, out, div = ET.fromstring(xml.encode()).findall('part')[part], F(0), [], 24
    for m in p:
        t = end = t0
        for e in m:
            if e.tag == 'attributes' and e.find('divisions') is not None:
                div = int(e.findtext('divisions'))
            elif e.tag == 'backup':
                t -= F(int(e.findtext('duration')), div)
            elif e.tag == 'forward':
                t += F(int(e.findtext('duration')), div)
            elif e.tag == 'note':
                d = F(int(e.findtext('duration')), div)
                if e.findtext('voice') == voice:
                    if e.find('pitch') is None:
                        out.append([t, d, None, None])
                    else:
                        q = (e.findtext('pitch/step'), int(e.findtext('pitch/alter') or 0), int(e.findtext('pitch/octave')))
                        if any(x.get('type') == 'stop' for x in e.findall('tie')) and out and out[-1][2] == q:
                            out[-1][1] += d
                        else:
                            out.append([t, d, q, e.findtext('lyric/text')])
                t += d
            end = max(end, t)
        t0 = end
    return out


def takte(xml):
    """[(Beginn, Länge, Schläge, Schlagwert)] je Takt"""
    out, t, sig = [], F(0), (4, 4)
    for m in ET.fromstring(xml.encode()).findall('part')[0]:
        if m.find('attributes/time') is not None:
            sig = (int(m.findtext('attributes/time/beats')), int(m.findtext('attributes/time/beat-type')))
        n = sum(F(int(e.findtext('duration')), 24) for e in m if e.tag == 'note' and e.findtext('voice') == '1')
        out.append((t, n) + sig)
        t += n
    return out


def mei(path):
    """Choralbuch-Datei → [Sopran, Alt, Tenor, Bass] je [(Beginn, Dauer, Ton|None)], None bei Sonderfällen"""
    t = re.sub(r'<\?xml-model.*?\?>|<!DOCTYPE.*?>|\sxmlns(:\w+)?="[^"]*"', '', open(path, encoding='utf-8').read())
    root = ET.fromstring(t.replace('xml:id', 'id').replace('xlink:', '').encode())
    scores = list(root.iter('score'))
    if len(scores) != 1:
        return None
    ties = {x.get('endid', '').lstrip('#') for x in scores[0].iter('tie')}
    out, t0, ok = [[], [], [], []], F(0), True
    for m in scores[0].iter('measure'):
        end = t0
        for st in m.findall('staff'):
            for la in st.findall('layer'):
                i, pos = (int(st.get('n')) - 1) * 2 + int(la.get('n')) - 1, [t0]
                if i > 3:
                    return None

                def walk(e, f=F(1)):
                    nonlocal ok
                    for x in e:
                        if x.tag == 'app':
                            walk(x.find('lem') if x.find('lem') is not None else list(x)[0], f)
                        elif x.tag == 'choice':
                            walk(x.find('corr') if x.find('corr') is not None else list(x)[0], f)
                        elif x.tag in ('beam', 'lem', 'corr', 'supplied'):
                            walk(x, f)
                        elif x.tag == 'tuplet':
                            walk(x, F(int(x.get('numbase')), int(x.get('num'))))
                        elif x.tag in ('note', 'rest', 'space'):
                            if not (x.get('dur') or '').isdigit():
                                ok = False
                                continue
                            d, q = F(4, int(x.get('dur'))) * (2 - F(1, 2 ** int(x.get('dots') or 0))) * f, None
                            if x.tag == 'note':
                                ac = x.get('accid') or x.get('accid.ges')
                                for y in x.iter('accid'):
                                    ac = y.get('accid') or y.get('accid.ges') or ac
                                q = (x.get('pname').upper(), {None: 0, 'n': 0, 's': 1, 'f': -1, 'x': 2, 'ss': 2, 'ff': -2}[ac], int(x.get('oct')))
                            if q and out[i] and out[i][-1][2] == q and (x.get('tie') in ('m', 't') or x.get('id') in ties):
                                out[i][-1][1] += d
                            else:
                                out[i].append([pos[0], d, q])
                            pos[0] += d
                        elif x.tag not in ('clef', 'barLine', 'fermata', 'caesura'):
                            ok = False
                walk(la)
                end = max(end, pos[0])
        t0 = end
    return out if ok and all(out) else None


# ---------- Akkorde auf die Zeit legen

def akkord(c, capo):
    m = re.match(r'([A-H])(#|b|is|es|s)?(m?7?)', c)
    return None if not m else ((STEP.get(m[1], 11) + {'#': 1, 'is': 1, None: 0}.get(m[2], -1) + capo) % 12, m[3])


def buchstaben(s):
    return re.sub(r'[^0-9a-zA-ZÀ-ÿœŒ]', '', s).lower()


def akkorde(n, varianten):
    """Akkorde der ChordPro-Zeilen über die Silben auf die Noten legen → [(Beginn, Akkord|None)]; None = nicht zuzuordnen"""
    v = next((c for c in varianten if not c.get('capo')), varianten[0])
    capo, text, wo, cs = v.get('capo') or 0, '', [], []
    for z in re.split(r'(\[[^\]]*\])', v['chords']):
        if z.startswith('['):
            cs.append((len(text), akkord(z[1:-1], capo)))
        else:
            text += buchstaben(z)
    ges = ''
    for i, x in enumerate(n):
        if x[3] is not None:
            b = buchstaben(x[3])
            ges += b
            wo += [i] * len(b)
    # Notentext → Stelle im Liedtext; wiederholte Zeilen stehen im Liedtext nur einmal
    pos = [None] * len(ges)
    if text.startswith(ges):
        pos = list(range(len(ges)))
    else:
        for b in difflib.SequenceMatcher(None, ges, text[:len(ges) + 300], autojunk=False).get_matching_blocks():
            if b.size >= 3:
                pos[b.a:b.a + b.size] = range(b.b, b.b + b.size)
        i = 0
        while i < len(ges):
            j = i
            while j < len(ges) and pos[j] is None:
                j += 1
            while j - i >= 6:
                s = difflib.SequenceMatcher(None, ges[i:j], text, autojunk=False).find_longest_match(0, j - i, 0, len(text))
                if s.size < 6:
                    break
                pos[i + s.a:i + s.a + s.size] = range(s.b, s.b + s.size)
                if s.a >= 6:
                    j = i + s.a
                else:
                    i += s.a + s.size
            i = j + 1
    out, last = [], -1
    for k, q in enumerate(pos):
        if k and wo[k] == wo[k - 1] and q is not None and pos[k - 1] == q - 1:
            neu = [c for p, c in cs if p == q]
        elif q is None:
            if last is not None and (k + 4 < len(pos) and not any(pos[k:k + 5])):
                out.append((n[wo[k]][0], None))
                last = None
            continue
        elif k and pos[k - 1] == q - 1:
            neu = [c for p, c in cs if p == q]
        else:                                       # Sprung im Text: den dort geltenden Akkord nehmen
            neu = [c for p, c in cs if p <= q][-1:]
        neu = [c for c in neu if c]
        if not neu:
            continue
        i, last = wo[k], k
        if len(neu) == 1:
            out.append((n[i][0], neu[0]))
            continue
        j = i + 1
        while j < len(n) and n[j][3] is None and n[j][2]:
            j += 1
        for a, c in enumerate(neu):
            t = n[i + a * (j - i) // len(neu)][0] if j - i >= len(neu) else n[i][0] + (n[j - 1][0] + n[j - 1][1] - n[i][0]) * a / len(neu)
            if (t * 4).denominator == 1:
                out.append((t, c))
    d = {}
    for t, c in out:
        d[t] = c
    return sorted(d.items(), key=lambda x: x[0])


# ---------- Satz rechnen

ART = {'': (0, 4, 7), 'm': (0, 3, 7), '7': (0, 4, 7, 10), 'm7': (0, 3, 7, 10), 'o': (0, 3, 6)}


def stellen(n, ak, tk):
    """Stellen, an denen die Unterstimmen neu ansetzen: je Silbe, bei Bindungen auch bei neuem Akkord und bei langen Tönen auf dem Schlag"""
    def takt(t):
        return next((x for x in reversed(tk) if x[0] <= t), tk[0])

    def gewicht(t):
        b, l, z, w = takt(t)
        p = t - b
        if b == 0 and l < F(4 * z, w):
            p += F(4 * z, w) - l
        g = F(3, 2) if w == 8 and z % 3 == 0 else F(4, w)
        return 2 if p == 0 or (z == 4 and p == 2 * g) else 1 if (p / g).denominator == 1 else 0
    wechsel = {t for t, _ in ak}
    out = []
    for i, (t, d, q, s) in enumerate(n):
        if not q:
            continue
        # Triole mit Silbe mittendrin: jeder Ton einzeln, sonst gäbe es krumme Werte
        triole = d.denominator % 3 == 0 and any(x[3] is not None and x[0] // 1 == t // 1 and x[0] != t // 1 and x[1].denominator % 3 == 0 for x in n)
        neu = s is not None or triole or not out or not n[i - 1][2] or t in wechsel or (d >= 1 and gewicht(t))
        if neu:
            out.append(dict(t=t, e=t + d, s=[(t, midi(q))], pause=i > 0 and not n[i - 1][2], g=gewicht(t), kopf=t in wechsel, wort=s or ''))
        else:
            out[-1]['e'] = t + d
            out[-1]['s'].append((t, midi(q)))
        for w in sorted(wechsel):                   # Akkordwechsel im gehaltenen Ton
            if t < w < t + d and w - out[-1]['t'] >= F(1, 2) and t + d - w >= F(1, 2):
                out[-1]['e'] = w
                out.append(dict(t=w, e=t + d, s=[(w, midi(q))], pause=False, g=gewicht(w), kopf=True, wort=''))
    for a, b in zip(out, out[1:] + [None]):
        d = a['e'] - a['t']
        a['d'] = float(d)
        a['ende'] = b is None or b['pause'] or (d >= 1.5 and bool(re.search(r'[,.;:!?]', a['wort'])))
        a['ak'] = next((c for t, c in reversed(ak) if t <= a['t']), ak[0][1] if ak and ak[0][0] - a['t'] <= 8 else None)
    return out


def harmonien(st, i, tonika, moll, bekannt):
    """[(Akkord, Kosten)] für eine Stelle"""
    x, s, d = st[i], st[i]['s'][0][1], st[i]['d']
    vor = st[i - 1]['s'][-1][1] if i else None
    nach = (x['s'][1][1] if len(x['s']) > 1 else st[i + 1]['s'][0][1] if i + 1 < len(st) else None)
    schritt = (vor is not None and abs(vor - s) <= 2) + (nach is not None and abs(nach - s) <= 2)
    grad = ([(0, 'm'), (5, 'm'), (7, ''), (7, '7'), (3, ''), (8, ''), (10, ''), (2, 'o')] if moll
            else [(0, ''), (2, 'm'), (4, 'm'), (5, ''), (7, ''), (7, '7'), (9, 'm'), (11, 'o')])
    diat = [((tonika + g) % 12, a) for g, a in grad]
    pcs = lambda c: {(c[0] + k) % 12 for k in ART[c[1]]}
    G = x['ak']
    out = {}
    if G is None:
        for c in diat:
            if s % 12 in pcs(c):
                out[c] = {0: .2, 7: .4, 5: .5, 2: .9, 9: .9}.get((c[0] - tonika) % 12, 1.8)
        return list(out.items()) or [(diat[0], 3)]
    w = min(max(d, .5), 2)
    drin = s % 12 in pcs(G)
    if drin:
        k = 0
    else:                                           # Durchgang, Wechselnote oder Vorhalt über dem Akkord
        k = (.4 if d <= .5 and x['g'] == 0 else 1.8 if d <= 1 and x["g"] < 2 else 4.8 if d <= 1 else 7) + (0 if schritt == 2 else .8 if schritt else 3)
    out[G] = k
    if G[1] in ('7', 'm7'):
        o = (G[0], G[1][:-1])
        if s % 12 in pcs(o) or not drin:
            out[o] = k + .15
    if i == len(st) - 1:
        return list(out.items())
    for c in dict.fromkeys(diat + bekannt):
        if c in out or s % 12 not in pcs(c):
            continue
        gemein = len(pcs(c) & pcs(G))
        k = (1.3 if not drin else 2.6 * w) + (0 if gemein >= 2 else 1.6) + (.6 if x["kopf"] else 0) + (.8 if c[1] == 'o' else 0)
        k += .4 if c not in bekannt else 0
        out[c] = k
    return list(out.items())


def lagen(x, c, k0, tonika, letzte, erste):
    """Alle Lagen eines Akkords zur Melodie: Felder [a, t, b] und Kosten"""
    s, smin = x['s'][0][1], min(p for _, p in x['s'])
    pcs = [(c[0] + k) % 12 for k in ART[c[1]]]
    r, terz, quint = pcs[:3]
    sept = pcs[3] if len(pcs) > 3 else None
    leit = (tonika + 11) % 12
    im = s % 12 in pcs
    rows, cost = [], []
    B = [b for b in range(UMFANG[2][0], UMFANG[2][1] + 1) if b % 12 in pcs and b <= smin]
    T = [t for t in range(UMFANG[1][0], UMFANG[1][1] + 1) if t % 12 in pcs and t <= smin]
    A = [a for a in range(UMFANG[0][0], UMFANG[0][1] + 1) if a % 12 in pcs and a <= smin]
    for b in B:
        bp = b % 12
        kb = 0 if bp == r else (.9 if bp == terz else 5 if bp == quint else 2.5)
        if c[1] == 'o':
            kb = 0 if bp == terz else 3
        if bp != r and (x['ende'] or erste):
            kb += 2.5
        if letzte and bp != r:
            continue
        kb += .35 * max(0, KOMFORT[2][0] - b) + .5 * max(0, b - KOMFORT[2][1])
        for t in T:
            if t < b:
                continue
            kt = kb + .35 * max(0, KOMFORT[1][0] - t) + .4 * max(0, t - KOMFORT[1][1]) + (.12 * max(0, t - b - 12)) + (.9 if t == b else 0)
            for a in A:
                if a < t or a - t > 12 or s - a > 12:
                    continue
                v = [a % 12, t % 12, bp] + ([s % 12] if im else [])
                if terz not in v:
                    continue
                k = kt + .35 * max(0, KOMFORT[0][0] - a) + .4 * max(0, a - KOMFORT[0][1])
                k += (.9 if a == t else 0) + (.8 if a == s else 0) + .15 * max(0, s - a - 9)
                n3, nr, n5 = v.count(terz), v.count(r), v.count(quint)
                if v.count(leit) > 1 and (leit == terz or c[1] == 'o'):
                    k += 8
                elif n3 > 1:
                    k += (n3 - 1) * (.7 if c[1][:1] == 'm' else 1.3)
                k += (n5 - 1) * .5 if n5 > 1 else (.6 if n5 == 0 and len(v) == 4 else 0)
                k += 1.2 if nr == 0 and sept is None else 0
                k += .7 if nr > 2 else 0
                if sept is not None:
                    k += 5 * max(0, v.count(sept) - 1) + (.6 if v.count(sept) == 0 else 0)
                for y in (a, t, b):                 # Reibung mit der Melodie, auch mit ihren Durchgängen
                    for j, (_, p) in enumerate(x['s']):
                        if (p - y) % 12 in (1, 11) and not (c[1] == 'o'):
                            k += 1.8 if j == 0 else .5
                rows.append((a, t, b))
                cost.append(k + k0)
    return rows, cost


def satz(st, tonika, moll):
    """Viterbi → [(alt, tenor, bass, akkord)] je Stelle"""
    bekannt = list(dict.fromkeys(x['ak'] for x in st if x['ak']))
    leit = (tonika + 11) % 12
    schichten = []
    for i, x in enumerate(st):
        P, K, H = [], [], []
        for c, k in harmonien(st, i, tonika, moll, bekannt):
            p, q = lagen(x, c, k, tonika, i == len(st) - 1, i == 0)
            P += p; K += q; H += [c] * len(p)
        if not P:
            return None
        o = np.argsort(K, kind='stable')[:420]
        schichten.append((np.array(P)[o], np.array(K)[o], [H[j] for j in o]))
    ges, zeiger = schichten[0][1], []
    for i in range(1, len(st)):
        (P, _, HP), (Q, KQ, HQ) = schichten[i - 1], schichten[i]
        x, y = st[i - 1], st[i]
        s0, s1 = x['s'][-1][1], y['s'][0][1]
        p, q = P[:, None, :], Q[None, :, :]
        d = q - p
        ab = np.abs(d)
        M = np.zeros(d.shape[:2])
        for v in (0, 1):                            # Mittelstimmen ruhig
            z = ab[:, :, v]
            M += .13 * z + (z > 4) * .8 + (z > 5) * 1.5 + (z > 7) * 4 + (z == 6) * 1
        z = ab[:, :, 2]
        M += .05 * z + (z > 7) * .5 + (z > 9) * 3 + (z > 12) * 6 + (z == 6) * 2
        r0, r1 = np.array([h[0] for h in HP]), np.array([h[0] for h in HQ])
        wechsel = (r0[:, None] != r1[None, :])
        M += wechsel * (z == 0) * .5 + ~wechsel * (z == 0) * (y['g'] == 2) * .1
        if s1 != s0:
            M -= .15 * (np.sign(d[:, :, 2]) == -np.sign(s1 - s0))
        if y['d'] <= .5 and y['g'] == 0:
            M += wechsel * 1.3
        # Dominante → Subdominante vermeiden
        M += ((r0 == (tonika + 7) % 12)[:, None] & np.isin(r1, [(tonika + 5) % 12, (tonika + 2) % 12])[None, :]) * .9
        # Parallelen und verdeckte Parallelen
        f = .35 if y['pause'] else 1
        S0, S1 = np.full((len(P), 1, 1), s0), np.full((1, len(Q), 1), s1)
        p4, q4 = np.concatenate([S0, p], 2), np.concatenate([S1, q], 2)
        for u in range(4):
            for v in range(u + 1, 4):
                i0, i1 = (p4[:, :, u] - p4[:, :, v]) % 12, (q4[:, :, u] - q4[:, :, v]) % 12
                du, dv = q4[:, :, u] - p4[:, :, u], q4[:, :, v] - p4[:, :, v]
                bew = (du != 0) & (dv != 0)
                for iv in (0, 7):
                    gl = (i1 == iv) & bew
                    M += gl * (i0 == iv) * np.where(np.sign(du) == np.sign(dv), 25, 7) * f
                    if u == 0 and v == 3 and abs(s1 - s0) > 2:
                        M += gl * (i0 != iv) * (np.sign(du) == np.sign(dv)) * 1.2 * f
        if len(x['s']) > 1:                         # auch von Schwerpunkt zu Schwerpunkt
            a0 = x['s'][0][1]
            for v in range(3):
                i0, i1 = (a0 - p[:, :, v]) % 12, (s1 - q[:, :, v]) % 12
                M += ((i0 == i1) & ((i0 == 0) | (i0 == 7)) & (d[:, :, v] != 0) & (s1 != a0)) * 4 * f
        # Stimmen überholen sich nicht
        M += (q[:, :, 0] > s0) * .8 + (p[:, :, 0] > s1) * .8
        for v in (0, 1):
            M += (q[:, :, v + 1] > p[:, :, v]) * .8 + (p[:, :, v + 1] > q[:, :, v]) * .8
        # Leitton (Terz der Dominante) und Septime auflösen
        dur3 = np.array([(h[0] + 4) % 12 if h[1] in ('', '7') else -1 for h in HP])
        ziel = ((r0 + 5) % 12)[:, None] == r1[None, :]
        sept = np.array([(h[0] + ART[h[1]][3]) % 12 if len(ART[h[1]]) > 3 else -1 for h in HP])
        for v in range(3):
            lt = ((P[:, v] % 12) == dur3)[:, None] & ziel
            M += lt * (d[:, :, v] != 1) * np.where((d[:, :, v] == -4) & (v < 2), .7, 2.8) * f
            se = ((P[:, v] % 12) == sept)[:, None] & wechsel
            M += se * ~np.isin(d[:, :, v], (-1, -2, 0)) * 3 * f
            if moll:                                # übermässige Sekunde
                M += (z3 := (ab[:, :, v] == 3)) * (((P[:, v] % 12) == leit)[:, None] | ((Q[:, v] % 12) == leit)[None, :]) \
                    * (((P[:, v] % 12) == (tonika + 8) % 12)[:, None] | ((Q[:, v] % 12) == (tonika + 8) % 12)[None, :]) * 4
        G = ges[:, None] + M
        j = G.argmin(0)
        zeiger.append(j)
        ges = G[j, np.arange(len(Q))] + KQ
    j = int(ges.argmin())
    out = []
    for i in range(len(st) - 1, -1, -1):
        P, _, H = schichten[i]
        out.append((*map(int, P[j]), H[j]))
        if i:
            j = int(zeiger[i - 1][j])
    return out[::-1]


# ---------- schreiben

QUINTEN = 'FCGDAEB'


def ton_an(pos, m):
    """Stelle im Quintenzirkel (C = 0) und Tonhöhe → (Stufe, Vorzeichen, Oktave)"""
    s, al = QUINTEN[(pos + 1) % 7], (pos + 1) // 7
    return s, al, (m - al - STEP[s]) // 12 - 1


def schreibweise(m, c, fifths):
    """Ton m im Akkord c, geschrieben nach der Tonart"""
    root = min((p for p in range(-9, 16) if p * 7 % 12 == c[0]), key=lambda p: abs(p - fifths - 2))
    k = (m - c[0]) % 12
    return ton_an(root + {0: 0, 3: -3, 4: 4, 7: 1, 10: -2, 6: -6}[k], m)


WERTE = [(96, 'whole', 0), (72, 'half', 1), (48, 'half', 0), (36, 'quarter', 1), (24, 'quarter', 0), (18, 'eighth', 1), (12, 'eighth', 0),
         (9, '16th', 1), (6, '16th', 0), (3, '32nd', 0)]


def note_xml(q, dur, voice, stem, form='', tie=(False, False)):
    if not form:
        w = next(w for w in WERTE if w[0] == dur)
        form = f'<type>{w[1]}</type>' + '<dot/>' * w[2]
    if q is None:
        return f'<note><rest/><duration>{dur}</duration><voice>{voice}</voice>{form}</note>\n'
    al = f'<alter>{q[1]}</alter>' if q[1] else ''
    ties = ('<tie type="stop"/>' if tie[0] else '') + ('<tie type="start"/>' if tie[1] else '')
    m = re.match(r'(<type>.*?</type>(?:<dot/>)*(?:<time-modification>.*?</time-modification>)?)(.*)$', form)
    nota = ('<tied type="stop"/>' if tie[0] else '') + ('<tied type="start"/>' if tie[1] else '') + m[2]
    return (f'<note><pitch><step>{q[0]}</step>{al}<octave>{q[2]}</octave></pitch><duration>{dur}</duration>{ties}<voice>{voice}</voice>'
            f'{m[1]}<stem>{stem}</stem>' + (f'<notations>{nota}</notations>' if nota else '') + '</note>\n')


def zerlegen(d):
    out = []
    while d:
        w = next((w[0] for w in WERTE if w[0] <= d), None)
        if not w:
            return None
        out.append(w)
        d -= w
    return out


def partitur(xml2, stimmen):
    """Aus der Datei „2-stimmig“ (Melodie bleibt Zeichen für Zeichen) und Alt, Tenor, Bass [(Beginn, Dauer, Ton|None)] den Chorsatz bauen"""
    kopf, rest = xml2.split('<part id="P1">\n', 1)
    kopf = re.sub(r'<part-list>.*?</part-list>', '<part-list>\n<part-group type="start" number="1"><group-symbol>bracket</group-symbol></part-group>\n'
                  '<score-part id="P1"><part-name>Sopran/Alt</part-name></score-part>\n<score-part id="P2"><part-name>Tenor/Bass</part-name></score-part>\n'
                  '<part-group type="stop" number="1"/>\n</part-list>', kopf, flags=re.S)
    rest = rest.split('</part>')[0]
    P1, P2, t0 = '', '', 0
    for m in re.finditer(r'(<measure[^>]*>\n)(.*?)(</measure>\n)', rest, re.S):
        oben = re.split(r'<backup>.*?</backup>\n', m[2])[0]
        bar = ''.join(re.findall(r'<barline.*?</barline>\n', m[2]))
        oben = oben.replace(bar, '') if bar else oben
        attr = ''.join(re.findall(r'<attributes>.*?</attributes>\n', oben))
        formen, t = {}, t0                          # Notenwerte der Melodie, z.B. Triolen
        for z in re.findall(r'<note>.*?</note>\n', oben):
            d = int(re.search(r'<duration>(\d+)', z)[1])
            f = re.search(r'<type>.*?</type>(?:<dot/>)*(?:<time-modification>.*?</time-modification>)?', z)
            tu = re.search(r'<tuplet[^>]*/>', z)
            formen[t, d] = (f[0] if f else '') + (tu[0] if tu else '')
            t += d
        ende = t

        def stimme(ev, voice, stem):
            out, pos = '', t0
            for o, d, q in ev:
                a, b = int(o * 24), int((o + d) * 24)
                x, y = max(a, t0), min(b, ende)
                if x >= y:
                    continue
                if x != pos:
                    raise ValueError('Lücke')
                teile = [y - x] if (x, y - x) in formen or any(w[0] == y - x for w in WERTE) else zerlegen(y - x)
                if not teile:
                    raise ValueError('Notenwert')
                for w in teile:
                    out += note_xml(q, w, voice, stem, formen.get((x, w), ''), (x > a, x + w < b) if q else (False, False))
                    x += w
                pos = y
            if pos != ende:
                raise ValueError('Takt nicht voll')
            return out
        back = f'<backup><duration>{ende - t0}</duration></backup>\n'
        P1 += m[1] + oben + back + stimme(stimmen[0], 2, 'down') + bar + m[3]
        P2 += (m[1] + attr.replace('<sign>G</sign><line>2</line>', '<sign>F</sign><line>4</line>') + stimme(stimmen[1], 1, 'up') + back
               + stimme(stimmen[2], 2, 'down') + bar + m[3])
        t0 = ende
    return kopf + '<part id="P1">\n' + P1 + '</part>\n<part id="P2">\n' + P2 + '</part>\n</score-partwise>\n'


def rechnen(v):
    """→ MusicXML des gerechneten Satzes"""
    xml = v['arrangements'][1]['musicxml']
    n, tk = noten(xml), takte(xml)
    fifths, moll = int(re.search(r'<fifths>(-?\d+)', xml)[1]), '<mode>minor</mode>' in xml
    tonika = (fifths * 7 + (9 if moll else 0)) % 12
    st = stellen(n, akkorde(n, v['arrangements'][0]['chords']), tk)
    s = satz(st, tonika, moll)
    if not s:
        return None
    pausen = [(t, d, None) for t, d, q, _ in n if not q]
    return partitur(xml, [sorted([(x['t'], x['e'] - x['t'], schreibweise(y[k], y[3], fifths)) for x, y in zip(st, s)] + pausen, key=lambda e: e[0])
                          for k in range(3)])


# ---------- vorhandene Sätze übernehmen

def folge(n):
    p = [midi(x[2]) for x in n if x[2]]
    return tuple(b - a for a, b in zip(p, p[1:]))


def lieder():
    for f in sorted(glob.glob(os.path.join(OUT, '*', '*.json'))):
        d = json.load(open(f, encoding='utf-8'))
        for v in d['songs'][0]['versions']:
            yield f, d, d['songs'][0], v


def vorhandene(choralbuch):
    idx = collections.defaultdict(list)
    for f in sorted(glob.glob(os.path.join(choralbuch, '*.mei'))) if choralbuch else []:
        t = open(f, encoding='utf-8').read()
        wer = [re.sub('<.*?>', '', x).strip() for x in re.findall(r'role="composer_harmonization"[^>]*>(.*?)</persName>', t, re.S)]
        st = mei(f) if len(wer) == 1 and wer[0] in GEMEINFREIE_SETZER else None
        if st:
            nr, titel = os.path.basename(f)[:-4].split('_')[:2]
            idx[folge(st[0])].append((st, {'status': 'frei', 'note': f'Satz: {wer[0]} ({GEMEINFREIE_SETZER[wer[0]]}), gemeinfrei, aus: Anhaltisches '
                                           f'Choralbuch digital, Nr. {nr.lstrip("0")} (Axel Berndt, Thomas Weber, Aida Amiryan-Stein), CC BY 4.0'}, wer[0],
                                         'um 1900' if wer[0] == 'Rudolf Haase' else 'unbekannt'))
    for f, d, s, v in lieder():
        for a in v['arrangements']:
            if a['name'] == NAME and a['rights']['status'] == 'gemeinfrei' and a['musicxml'].count('<score-part ') == 2:
                st = [noten(a['musicxml'], x, p) for p in (0, 1) for x in '12']
                if all(st):
                    note = re.sub(r'\s*Gitarrenakkorde neu gesetzt mit Hilfe von KI\.?', '', a['rights'].get('note', '')).rstrip(' .')
                    idx[folge(st[0])].append(([[x[:3] for x in z] for z in st], {'status': 'gemeinfrei', 'note': f'{note}. Satz wie bei «{s["title"]}»'},
                                              a['credits']['arranger'], a['credits']['year']))
    return idx


def verschieben(q, quinten, halb):
    s, al, _ = q
    return ton_an(QUINTEN.index(s) - 1 + 7 * al + quinten, midi(q) + halb)


def uebernehmen(v, idx):
    """→ (MusicXML, Rechte, Verfasser, Jahr) oder None"""
    xml = v['arrangements'][1]['musicxml']
    n = noten(xml)
    ziel = [x for x in n if x[2]]
    beste = None
    for st, rechte, wer, jahr in idx.get(folge(n), []):
        quelle = [x for x in st[0] if x[2]]
        halb = midi(ziel[0][2]) - midi(quelle[0][2])
        fq = lambda q: QUINTEN.index(q[0]) - 1 + 7 * q[1]
        quinten = fq(ziel[0][2]) - fq(quelle[0][2])
        seg = []                                    # Zeit im Satz → Zeit im Lied, von Einsatz zu Einsatz
        for i, (a, b) in enumerate(zip(quelle, ziel)):
            na = quelle[i + 1][0] if i + 1 < len(quelle) else a[0] + a[1]
            nb = ziel[i + 1][0] if i + 1 < len(ziel) else b[0] + b[1]
            seg.append((a[0], na, b[0], b[0] + b[1], nb))
        rhythmus = all(a[1] - a[0] == b[4] - b[2] for a, b in zip(seg, seg))

        def zeit(t):
            for a, na, b, eb, nb in seg:
                if a <= t < na:
                    return b + (t - a) * (nb - b) / (na - a)
            return seg[-1][4] if t >= seg[-1][1] else None
        stimmen = []
        for z in st[1:]:
            ev = []
            for t, d, q in z:
                a, b = zeit(t), zeit(t + d)
                if a is None or b is None or b <= a or not q:
                    continue
                ev.append([a, b, verschieben(q, quinten, halb)])
            stimmen.append(ev)
        pausen = [(t, t + d) for t, d, q, _ in n if not q]
        gut = all(stimmen)
        neu = []
        for ev in stimmen if gut else []:
            for i, e in enumerate(ev):              # Pausen der Melodie gelten für alle, kleine Lücken füllen
                nx = ev[i + 1][0] if i + 1 < len(ev) else ziel[-1][0] + ziel[-1][1]
                e[1] = nx
                for a, b in pausen:
                    if e[0] < b and e[1] > a:
                        if e[0] >= a:
                            gut = False
                        e[1] = min(e[1], a)
            if ev[0][0] != ziel[0][0] or any(((e[1] - e[0]) * 4).denominator != 1 or (e[0] * 4).denominator != 1 or e[1] <= e[0] for e in ev):
                gut = False
            if any(abs(e[2][1]) > 1 for e in ev):
                gut = False
            neu.append(sorted([(a, b - a, q) for a, b, q in ev] + [(a, b - a, None) for a, b in pausen], key=lambda e: e[0]))
        if gut:
            lo = [min(midi(e[2]) for e in ev) for ev in stimmen]
            hi = [max(midi(e[2]) for e in ev) for ev in stimmen]
            gut = all(l >= g[0] and h <= g[1] for l, h, g in zip(lo, hi, UMFANG))
        if not gut:
            continue
        try:
            x = partitur(xml, neu)
        except ValueError:
            continue
        k = (0 if rhythmus else 1, max(0, 42 - lo[2]), abs(halb))
        if beste is None or k < beste[0]:
            beste = (k, x, rechte, wer, jahr, halb, rhythmus)
    if not beste:
        return None
    _, x, rechte, wer, jahr, halb, rhythmus = beste
    note = rechte['note'] + '. ' + (' und '.join((['Tonart'] if halb else []) + ([] if rhythmus else ['Rhythmus'])) + ' angepasst. ' if halb or not rhythmus else '')
    return x, {'status': rechte['status'], 'note': note + 'Der Satz hat zum Teil andere Harmonien als die Gitarrenakkorde.'}, wer, jahr


def eintragen(neu):
    """Verfasser des Satzes in die Angaben-Tabelle schreiben: {(id, Version): (wer, Jahr)}"""
    zeilen = open(ANGABEN, encoding='utf-8').read().split('\n')
    kopf = zeilen[0].split('\t')
    i, j = kopf.index('satz'), kopf.index('satzjahr')
    for k, z in enumerate(zeilen[1:], 1):
        w = z.split('\t')
        if len(w) == len(kopf) and (w[0], w[1]) in neu:
            w[i], w[j] = neu[w[0], w[1]]
            zeilen[k] = '\t'.join(w)
    open(ANGABEN, 'w', encoding='utf-8').write('\n'.join(zeilen))


def einer(auftrag):
    v, idx = auftrag
    u = uebernehmen(v, idx)
    if u:
        return u
    try:
        x = rechnen(v)
    except ValueError as e:
        return str(e)
    return (x, {'status': 'ki', 'note': 'Alt, Tenor und Bass neu gesetzt mit Hilfe von KI, nach den Gitarrenakkorden. Melodie unverändert. '
                + v['arrangements'][0]['rights']['note']}, 'Claude (KI)', '2026') if x else 'keine Lage gefunden'


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--choralbuch', default='')
    ap.add_argument('--id', nargs='*')
    ap.add_argument('--erneuern', action='store_true', help='früher gerechnete Sätze (Status ki) neu rechnen')
    arg = ap.parse_args()
    from multiprocessing import Pool
    idx = vorhandene(arg.choralbuch)
    arbeit = []
    for f, d, s, v in lieder():
        if arg.erneuern:
            v['arrangements'] = [a for a in v['arrangements'] if not (a['name'] == NAME and a.get('credits', {}).get('arranger') == 'Claude (KI)')]
        if [a['name'] for a in v['arrangements']] == ['Melodie', '2-stimmig'] and (not arg.id or s['id'] in arg.id):
            arbeit.append((f, d, s, v))
    jetzt = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    zahl, tab = collections.Counter(), {}
    with Pool() as pool:
        erg = pool.map(einer, [(v, {folge(noten(v['arrangements'][1]['musicxml'])): idx.get(folge(noten(v['arrangements'][1]['musicxml'])), [])})
                               for _, _, _, v in arbeit], chunksize=2)
    for (f, d, s, v), r in zip(arbeit, erg):
        if isinstance(r, str):
            print('Ausgelassen:', s['id'], v['name'], '–', r)
            zahl['ausgelassen'] += 1
            continue
        x, rechte, wer, jahr = r
        v['arrangements'].append({'name': NAME, 'rights': rechte, 'credits': {'arranger': wer, 'year': jahr}, 'musicxml': x,
                                  'chords': v['arrangements'][0]['chords']})
        s['updated'] = jetzt
        with open(f, 'w', encoding='utf-8') as h:
            h.write(json.dumps(d, ensure_ascii=False, separators=(',', ':')) + '\n')
        tab[s['id'], v['name'] if len(s['versions']) > 1 else ''] = (wer, jahr)
        zahl[rechte['status']] += 1
    eintragen(tab)
    print(dict(zahl), '– jetzt python3 tools/freie_lieder.py ausführen')


if __name__ == '__main__':
    main()
