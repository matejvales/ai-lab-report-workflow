#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
preveri.py: en sam preverjevalnik za osnutke, vrata in izdelani .docx.
Deterministično, 0 žetonov. LLM pregled sodi samo vsebino; vse, kar zna skripta, preveri ta datoteka.

Uporaba:
  python3 tools/preveri.py <_porocilo | PROJEKT.yaml> [--vrata] [--osnutki] [--docx [POT]] [--vaje 1,2] [--json]
  brez stikal: projekt + vrata + osnutki + docx (če obstaja)

Stikala:
  --vrata     PROJEKT.yaml izpolnjen, knjiga vrednosti: vsaka vrednost potrjena ali zanesljivost visoka,
              predpostavke brez null (ustavi pisanje, če kaj manjka)
  --osnutki   osnutki: oznake, sklici, slike obstajajo, ostanki oznak, napisi (pravila-pisanja.md [P]), enačbe,
              {val:} potrjene, prepovedane besede, decimalna pika, enote brez presledka, obseg besed (strani)
  --docx      izdelan .docx: XML, SEQ/REF/zaznamki, predpomnjene številke, vrstni red sklicev, ostanki oznak,
              štetja se ujemajo z osnutki
Izhod: NAPAKA (izid != 0), OPOZORILO (ne ustavi). Izpis gre tudi v izhod/preveri.txt.
Izhodna koda: 0 = brez napak, 1 = napake.
"""
import argparse
import json
import os
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_docx as B  # noqa: E402
import miniyaml  # noqa: E402

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
M = '{http://schemas.openxmlformats.org/officeDocument/2006/math}'

CAP_MAX_CHARS = 90
CAP_MAX_WORDS = 12
EQ_MAX_LATEX = 70
DEFAULT_WORDS_PER_PAGE = 350
UNIT_RE = r'(?:mV|µV|μV|kHz|MHz|Hz|mA|µA|kΩ|MΩ|mΩ|Ω|pF|nF|µF|μF|mF|dB|°C|ms|µs|min|EUR|kg|mm|cm|V|A|s|g|W|h)'
# enojne črke (V, A, s, g, W, h) samo za do 3-mestna števila: "5522A" je oznaka modela, ne 5522 A
_NUM = r'(?:\d{1,3}(?:,\d+)?|\d+(?:,\d+)?(?=\s?(?:mV|µV|μV|kHz|MHz|Hz|mA|µA|kΩ|MΩ|mΩ|Ω|pF|nF|µF|μF|mF|dB|°C|ms|µs|min|EUR|kg|mm|cm)))'
NOSPACE_UNIT = re.compile(r'(?<![\w.,])' + _NUM + UNIT_RE + r'(?![\w])')
MEAS_IN_CAPTION = re.compile(r'(?<![\w.,])' + _NUM + r'\s?' + UNIT_RE + r'(?![\w])')
LEFTOVER = ['[[', ']]', '{val:', '\\frac', '\\mathrm', '\\cdot', '\\left', '\\right', 'TODO', '???', 'XXX']


def leftovers(t):
    """Ostanki oznak izven vrstične matematike ({ref:} je legitimen v osnutkih)."""
    t2 = re.sub(r'\$[^$]*\$', ' ', t)
    return [tok for tok in LEFTOVER if tok in t2]


class Report:
    def __init__(self):
        self.err, self.warn, self.info = [], [], []

    def e(self, where, msg):
        self.err.append('NAPAKA    [%s] %s' % (where, msg))

    def w(self, where, msg):
        self.warn.append('OPOZORILO [%s] %s' % (where, msg))


def norm(s):
    s = unicodedata.normalize('NFKD', s.lower())
    return ''.join(c for c in s if not unicodedata.combining(c))


def confirmed(rec):
    return rec.get('potrjeno') is True or str(rec.get('zanesljivost') or '').lower() in ('visoka', 'high')


def find_project(arg):
    p = os.path.abspath(arg)
    if os.path.isdir(p):
        p = os.path.join(p, 'PROJEKT.yaml')
    if not os.path.exists(p):
        raise SystemExit('PROJEKT.yaml ne obstaja: %s' % p)
    return p


# ---------------------------------------------------------------- vrata
def check_project(cfg, rep, subset=None):
    for k in ('predmet', 'naslov'):
        if not cfg.get(k):
            rep.e('projekt', 'PROJEKT.yaml: `%s` ni izpolnjen' % k)
    ust = [u for u in (cfg.get('ustanova') or []) if u]
    if not ust:
        rep.e('projekt', 'PROJEKT.yaml: `ustanova` ni izpolnjena')
    if not [a for a in (cfg.get('avtorji') or []) if a]:
        rep.e('projekt', 'PROJEKT.yaml: `avtorji` je prazen')
    men = cfg.get('mentor')
    men = men if isinstance(men, list) else [men]
    if not any(isinstance(m, dict) and m.get('ime') for m in men):
        rep.w('projekt', 'PROJEKT.yaml: `mentor.ime` ni izpolnjen (naslovnica bo brez mentorja)')
    if not cfg.get('kraj_datum'):
        rep.w('projekt', 'PROJEKT.yaml: `kraj_datum` ni izpolnjen')
    if not (cfg.get('vaje') or []):
        rep.e('projekt', 'PROJEKT.yaml: `vaje` je prazen seznam')
    for v in cfg.get('vaje') or []:
        if subset and int(v.get('st', 0)) not in subset:
            continue
        if not v.get('naslov'):
            rep.e('projekt', 'vaja %s: `naslov` ni izpolnjen' % v.get('st'))
        if not v.get('strani'):
            rep.w('projekt', 'vaja %s: `strani` ni izpolnjen (obseg besed se ne preverja)' % v.get('st'))


def check_gate(cfg, root, vals, rep):
    for vid, rec in sorted(vals.items()):
        if not confirmed(rec):
            rep.e('vrata', 'vrednost `%s` (%s %s, zanesljivost %s) ni potrjena' % (
                vid, rec.get('vrednost'), rec.get('enota') or '', rec.get('zanesljivost')))
    for k, v in (cfg.get('predpostavke') or {}).items():
        if v is None:
            rep.e('vrata', 'predpostavka `%s` je null (avtor jo mora potrditi v VPRASANJA.md)' % k)


# ---------------------------------------------------------------- osnutki
def plain(s):
    s = re.sub(r'\$[^$]*\$', ' ', s)
    s = re.sub(r'\{ref:[^}]*\}', ' ', s)
    return s.replace('**', '')


def words(s):
    return len(re.findall(r'\w+', plain(s)))


def check_drafts(cfg, root, vals, subset, rep, osn_dir=None):
    B.configure(cfg, root)
    drafts = B.draft_list(cfg, root, osn_dir, subset)
    counts = {'fig': 0, 'tab': 0, 'eq': 0}
    per_vaja = {}
    if not drafts:
        rep.e('osnutki', 'ni vaj za preverjanje')
        return counts, per_vaja, []
    present = []
    for st, p in drafts:
        if not os.path.exists(p):
            rep.e('vaja %d' % st, 'manjka osnutek %s' % os.path.relpath(p, root))
        else:
            present.append((st, p))
    forb = [str(x) for x in (cfg.get('prepovedano_v_besedilu') or []) if x]
    # {val:} ids iz surovega besedila
    used_vals = {}
    for st, p in present:
        with open(p, encoding='utf-8') as fh:
            raw = fh.read()
        for m in B.VAL_RE.finditer(raw):
            used_vals.setdefault(m.group(1), set()).add(st)
        for w in forb:
            if norm(w) in norm(raw):
                rep.e('vaja %d' % st, 'prepovedana beseda `%s` v osnutku' % w)
    eff = dict(vals)
    for vid, sts in sorted(used_vals.items()):
        if vid not in vals:
            rep.e('vaja %s' % ','.join(map(str, sorted(sts))), '{val:%s} ni v knjigi vrednosti' % vid)
            eff[vid] = {'vrednost': '?'}
        elif not confirmed(vals[vid]):
            rep.e('vaja %s' % ','.join(map(str, sorted(sts))),
                  '{val:%s} je uporabljena, a ni potrjena (zanesljivost %s)' % (vid, vals[vid].get('zanesljivost')))
    try:
        blocks = B.load_blocks(present, eff)
    except Exception as ex:  # noqa: BLE001
        rep.e('osnutki', 'razčlenjevanje ni uspelo: %s' % ex)
        return counts, per_vaja, []

    # --- bloki, ID-ji, atributi
    ids = {}
    cur = None
    cur_h = None
    for idx, b in enumerate(blocks):
        k = b[0]
        if k == 'h' and b[1] == 2:
            cur = b[3]
            cur_h = b[2]
            per_vaja.setdefault(cur, {'besede': 0, 'zakljucek': False})
        where = 'vaja %s' % cur if cur is not None else 'osnutki'
        if k == 'h' and 'zakljuc' in norm(b[2]) and cur is not None:
            per_vaja[cur]['zakljucek'] = True
        if k == 'p':
            if cur is not None:
                per_vaja[cur]['besede'] += words(b[1])
            t = b[1]
            for tok in leftovers(t):
                rep.e(where, 'ostanek oznake `%s` v odstavku: «%s…»' % (tok, t[:60]))
            if t.count('$') % 2:
                rep.e(where, 'liho število $ v odstavku: «%s…»' % t[:60])
            if t.count('**') % 2:
                rep.e(where, 'liho število ** v odstavku: «%s…»' % t[:60])
            if re.search(r'</?\w+>', t):
                rep.w(where, 'HTML oznaka v odstavku: «%s…»' % t[:60])
            outside = re.sub(r'\$[^$]*\$', ' ', t)
            m = re.search(r'\d\.\d', outside)
            if m:
                rep.w(where, 'decimalna pika namesto vejice: «…%s…»' % outside[max(0, m.start() - 15):m.end() + 15])
            m = NOSPACE_UNIT.search(outside)
            if m:
                rep.w(where, 'enota brez presledka: «%s»' % m.group(0))
        elif k in ('fig', 'tab', 'eq'):
            a = b[1]
            kind = {'fig': 'slika', 'tab': 'tabela', 'eq': 'enačba'}[k]
            need = {'fig': ('path', 'id', 'sirina', 'napis'), 'tab': ('id', 'napis'), 'eq': ('id', 'latex')}[k]
            miss = [x for x in need if not a.get(x)]
            if miss:
                rep.e(where, '%s: manjka atribut %s (%s)' % (kind, ', '.join(miss), a.get('id') or '?'))
                continue
            counts[k] += 1
            if a['id'] in ids:
                rep.e(where, 'podvojen id `%s`' % a['id'])
            ids[a['id']] = k
            if k == 'fig':
                p = B.resolve_path(a['path'])
                if not os.path.exists(p):
                    rep.e(where, 'slika `%s`: datoteka ne obstaja (%s)' % (a['id'], a['path']))
                if os.path.isabs(a['path']):
                    rep.w(where, 'slika `%s`: absolutna pot (naj bo relativna na koren projekta)' % a['id'])
                try:
                    if float(a['sirina']) > B.TEXT_CM + 0.01:
                        rep.w(where, 'slika `%s`: širina %s cm presega širino besedila (%s cm)' % (a['id'], a['sirina'], B.TEXT_CM))
                except ValueError:
                    rep.e(where, 'slika `%s`: sirina ni število' % a['id'])
            if k in ('fig', 'tab'):
                cap = a['napis']
                if re.match(r'^\s*(Slika|Tabela)\s+\d', cap, re.I):
                    rep.e(where, 'napis `%s` se začne z «Slika N»/«Tabela N» (builder doda sam)' % a['id'])
                if len(cap) > CAP_MAX_CHARS:
                    rep.w(where, 'napis `%s` ima %d znakov (> %d): skrajšaj, razlaga sodi v besedilo' % (a['id'], len(cap), CAP_MAX_CHARS))
                if words(cap) > CAP_MAX_WORDS:
                    rep.w(where, 'napis `%s` ima %d besed (> %d)' % (a['id'], words(cap), CAP_MAX_WORDS))
                if MEAS_IN_CAPTION.search(plain(cap)):
                    rep.w(where, 'napis `%s` vsebuje številko z enoto (odčitek sodi v besedilo): «%s»' % (
                        a['id'], MEAS_IN_CAPTION.search(plain(cap)).group(0)))
                if cap.rstrip().endswith('.'):
                    rep.w(where, 'napis `%s` se konča s piko' % a['id'])
                for tok in leftovers(cap):
                    rep.e(where, 'ostanek `%s` v napisu `%s`' % (tok, a['id']))
                for mm in re.finditer(r'\$([^$]+)\$', cap):
                    _try_latex(mm.group(1), where, rep)
            if k == 'eq':
                lx = a['latex']
                if len(lx) > EQ_MAX_LATEX:
                    rep.w(where, 'enačba `%s`: LaTeX dolg %d znakov (> %d), razbij v več enačb' % (a['id'], len(lx), EQ_MAX_LATEX))
                _try_latex(lx, where, rep)
            if k == 'tab':
                rows = b[2]
                if not rows:
                    rep.e(where, 'tabela `%s` nima vrstic' % a['id'])
                else:
                    n0 = len(rows[0])
                    for r in rows:
                        if len(r) != n0:
                            rep.w(where, 'tabela `%s`: vrstica ima %d celic namesto %d' % (a['id'], len(r), n0))
                            break
                    for r in rows:
                        for c in r:
                            for tok in leftovers(c):
                                rep.e(where, 'ostanek `%s` v tabeli `%s`' % (tok, a['id']))
                            for mm in re.finditer(r'\$([^$]+)\$', c):
                                _try_latex(mm.group(1), where, rep)
    # inline matematika v odstavkih
    cur = None
    for b in blocks:
        if b[0] == 'h' and b[1] == 2:
            cur = b[3]
        if b[0] == 'p':
            for mm in re.finditer(r'\$([^$]+)\$', b[1]):
                _try_latex(mm.group(1), 'vaja %s' % cur, rep)
    # sklici
    for b in blocks:
        texts = [b[1]] if b[0] == 'p' else ([b[1].get('napis', '')] + ([c for r in b[2] for c in r] if b[0] == 'tab' else [])
                                             if b[0] in ('fig', 'tab') else [])
        for t in texts:
            for rid in re.findall(r'\{ref:([^}]+)\}', t):
                if rid not in ids:
                    rep.e('osnutki', 'neznan sklic {ref:%s}' % rid)
    for line in B.ref_order_problems(blocks):
        if line.startswith('PROBLEM'):
            rep.e('sklici', line[len('PROBLEM: '):])
        else:
            rep.w('sklici', line[len('OPOMBA: '):])
    # zaključek, obseg besed
    bps = float((cfg.get('oblika') or {}).get('besed_na_stran') or DEFAULT_WORDS_PER_PAGE)
    for v in cfg.get('vaje') or []:
        st = int(v['st'])
        if st not in per_vaja:
            continue
        pv = per_vaja[st]
        if not pv['zakljucek']:
            rep.w('vaja %d' % st, 'ni podnaslova «Zaključek»')
        s = v.get('strani')
        if isinstance(s, list) and len(s) == 2 and all(isinstance(x, (int, float)) for x in s):
            lo, hi = s[0] * bps * 0.8, s[1] * bps * 1.2
            pv['razpon'] = [int(lo), int(hi)]
            if pv['besede'] > hi:
                rep.e('vaja %d' % st, 'besed %d presega zgornjo mejo %d (strani %s×%d besed ×1,2)' % (pv['besede'], hi, s, bps))
            elif pv['besede'] < lo:
                rep.w('vaja %d' % st, 'besed %d pod spodnjo mejo %d (strani %s)' % (pv['besede'], lo, s))
    return counts, per_vaja, blocks


def _try_latex(lx, where, rep):
    try:
        B.latex_to_omml_body(lx)
    except Exception as ex:  # noqa: BLE001
        rep.e(where, 'LaTeX `%s`: %s' % (lx[:50], ex))


# ---------------------------------------------------------------- docx
def check_docx(path, cfg, counts, rep):
    if not os.path.exists(path):
        rep.e('docx', 'datoteka ne obstaja: %s' % path)
        return {}
    z = zipfile.ZipFile(path)
    names = z.namelist()
    for n in names:
        if n.endswith('.xml') or n.endswith('.rels'):
            try:
                ET.fromstring(z.read(n))
            except ET.ParseError as ex:
                rep.e('docx', 'XML neveljaven: %s (%s)' % (n, ex))
    doc = z.read('word/document.xml').decode('utf-8')
    root = ET.fromstring(doc.encode('utf-8'))
    text = ''.join(t.text or '' for t in root.iter(W + 't')) + ''.join(t.text or '' for t in root.iter(M + 't'))
    for tok in ['[[', ']]', '{ref:', '{val:', '$', '\\frac', '\\mathrm', 'TODO', '???']:
        n = text.count(tok)
        if n:
            rep.e('docx', 'ostanek `%s`: %d×' % (tok, n))
    for w in [str(x) for x in (cfg.get('prepovedano_v_besedilu') or []) if x]:
        if norm(w) in norm(text):
            rep.e('docx', 'prepovedana beseda `%s` v dokumentu' % w)
    # dogodki v vrstnem redu
    ev = []

    def walk(e):
        t = e.tag
        if t == W + 'bookmarkStart':
            ev.append(('bs', e.get(W + 'name'), e.get(W + 'id')))
        elif t == W + 'fldChar':
            ev.append(('fc', e.get(W + 'fldCharType')))
        elif t == W + 'instrText':
            ev.append(('it', e.text or ''))
        elif t == W + 't':
            ev.append(('t', e.text or ''))
        for c in e:
            walk(c)
    walk(root)
    cnt, seq_of, pend, order, stack = {}, {}, [], [], []
    for item in ev:
        k = item[0]
        if k == 'bs' and (item[1] or '').startswith('_Ref'):
            pend.append(item[1])
        elif k == 'fc':
            if item[1] == 'begin':
                stack.append({'i': '', 'r': '', 's': 'i'})
            elif item[1] == 'separate' and stack:
                stack[-1]['s'] = 'r'
            elif item[1] == 'end' and stack:
                f = stack.pop()
                ins = f['i'].strip()
                m = re.match(r'SEQ (\S+)', ins)
                if m:
                    lab = m.group(1)
                    cnt[lab] = cnt.get(lab, 0) + 1
                    if f['r'].strip() != str(cnt[lab]):
                        rep.e('docx', 'SEQ %s: predpomnjena številka %r != %d' % (lab, f['r'], cnt[lab]))
                    for b in pend:
                        seq_of[b] = (lab, cnt[lab])
                    pend = []
                    order.append(('def', lab, cnt[lab]))
                m = re.match(r'REF (\S+)', ins)
                if m:
                    order.append(('ref', m.group(1), f['r']))
        elif k == 'it' and stack:
            stack[-1]['i'] += item[1]
        elif k == 't' and stack and stack[-1]['s'] == 'r':
            stack[-1]['r'] += item[1]
    bms = {}
    for it in ev:
        if it[0] == 'bs':
            bms.setdefault(it[1], []).append(it[2])
    dup_names = [n for n, v in bms.items() if len(v) > 1]
    if dup_names:
        rep.e('docx', 'podvojeni zaznamki: %s' % dup_names[:5])
    allids = [i for v in bms.values() for i in v]
    if len(allids) != len(set(allids)):
        rep.e('docx', 'podvojeni id zaznamkov')
    refs = re.findall(r'REF (\S+) \\h', doc)
    broken = [r for r in refs if r not in bms]
    if broken:
        rep.e('docx', 'REF brez zaznamka: %s' % broken[:8])
    pr = re.findall(r'PAGEREF (\S+) \\h', doc)
    if [r for r in pr if r not in bms]:
        rep.e('docx', 'PAGEREF brez zaznamka')
    first = {}
    seen = set()
    for o in order:
        if o[0] == 'def':
            seen.add((o[1], o[2]))
        else:
            s = seq_of.get(o[1])
            if not s:
                continue
            if o[2].strip() != str(s[1]):
                rep.e('docx', 'REF %s kaže %r namesto %d' % (o[1], o[2], s[1]))
            first.setdefault(s, 'pred' if s not in seen else 'po')
    last_first = {}
    pos = 0
    for o in order:
        pos += 1
        if o[0] == 'ref' and seq_of.get(o[1]):
            last_first.setdefault(seq_of[o[1]], pos)
    for lab in sorted(cnt):
        items = sorted((last_first.get((lab, n), 10 ** 9), n) for n in range(1, cnt[lab] + 1))
        nums = [n for _, n in items]
        if nums != sorted(nums):
            rep.e('docx', '%s: prvi sklici niso po vrstnem redu številk: %s' % (lab, nums))
    for s in sorted(seq_of.values()):
        if s not in first:
            rep.e('docx', 'nesklicano: %s %d' % s)
        elif first[s] == 'po':
            rep.w('docx', 'prvi sklic po objektu: %s %d' % s)
    # slike
    rels = z.read('word/_rels/document.xml.rels').decode('utf-8')
    for rid in re.findall(r'r:embed="([^"]+)"', doc):
        if 'Id="%s"' % rid not in rels:
            rep.e('docx', 'manjka relacija slike %s' % rid)
    nblip = len(re.findall(r'<a:blip ', doc))
    nmedia = len([n for n in names if n.startswith('word/media/')])
    if nblip and nmedia == 0:
        rep.e('docx', 'slike v dokumentu, a brez media/')
    st = z.read('word/settings.xml').decode('utf-8')
    if 'w:updateFields w:val="true"' not in st:
        rep.w('docx', 'updateFields ni vključen (polja se v Wordu ne osvežijo sama)')
    got = {'fig': cnt.get('Slika', 0), 'tab': cnt.get('Tabela', 0), 'eq': cnt.get('Enacba', 0)}
    if counts and any(counts.values()):
        for k, lab in (('fig', 'slik'), ('tab', 'tabel'), ('eq', 'enačb')):
            if got[k] != counts[k]:
                rep.e('docx', 'število %s v docx (%d) != osnutki (%d): docx je zastarel, ponovi gradnjo' % (lab, got[k], counts[k]))
    return {'slike': got['fig'], 'tabele': got['tab'], 'enacbe': got['eq'], 'ref': len(refs),
            'oMath': len(re.findall(r'<m:oMath>', doc)), 'media': nmedia}


# ---------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser(description='Preveri projekt poročila (osnutki, docx, vrata).')
    ap.add_argument('projekt', help='mapa _porocilo ali pot do PROJEKT.yaml')
    ap.add_argument('--vrata', action='store_true')
    ap.add_argument('--osnutki', action='store_true')
    ap.add_argument('--docx', nargs='?', const='', default=None)
    ap.add_argument('--vaje', help='podmnožica vaj, npr. 1,2')
    ap.add_argument('--osnutki-dir', help='drug imenik osnutkov')
    ap.add_argument('--json', action='store_true', help='izpiši povzetek kot JSON (zadnja vrstica)')
    ap.add_argument('--brez-datoteke', action='store_true', help='ne piši izhod/preveri.txt')
    a = ap.parse_args(argv)

    ppath = find_project(a.projekt)
    cfg = miniyaml.load_file(ppath) or {}
    root = os.path.dirname(ppath)
    B.configure(cfg, root)
    subset = [int(x) for x in a.vaje.split(',')] if a.vaje else None
    vals = B.load_values(B.values_path(cfg, root))
    rep = Report()
    do_all = not (a.vrata or a.osnutki or a.docx is not None)
    docx_path = None
    if a.docx is not None or do_all:
        docx_path = a.docx or cfg.get('izhod') or 'izhod/porocilo.docx'
        if not os.path.isabs(docx_path):
            docx_path = os.path.join(root, docx_path)
        if do_all and not os.path.exists(docx_path):
            docx_path = None

    summary = {}
    if a.vrata or do_all:
        check_project(cfg, rep, subset)
        check_gate(cfg, root, vals, rep)
    counts = None
    if a.osnutki or do_all or docx_path:
        counts, per_vaja, _ = check_drafts(cfg, root, vals, subset, rep, a.osnutki_dir)
        summary['osnutki'] = {'slike': counts['fig'], 'tabele': counts['tab'], 'enacbe': counts['eq'],
                              'besede': {str(k): v['besede'] for k, v in sorted(per_vaja.items())}}
    if docx_path:
        summary['docx'] = check_docx(docx_path, cfg, counts, rep)

    lines = rep.err + rep.warn
    lines.append('---')
    if 'osnutki' in summary:
        s = summary['osnutki']
        lines.append('OSNUTKI: slike %d, tabele %d, enačbe %d, besede po vajah %s' % (
            s['slike'], s['tabele'], s['enacbe'], s['besede'] or '-'))
    if 'docx' in summary and summary['docx']:
        d = summary['docx']
        lines.append('DOCX: slike %(slike)d, tabele %(tabele)d, enačbe %(enacbe)d, REF %(ref)d, OMML %(oMath)d, media %(media)d' % d)
    lines.append('vrednosti v knjigi: %d (nepotrjenih: %d)' % (len(vals), sum(1 for r in vals.values() if not confirmed(r))))
    lines.append('IZID: %s | NAPAKE=%d OPOZORILA=%d' % ('OK' if not rep.err else 'NAPAKE', len(rep.err), len(rep.warn)))
    out = '\n'.join(lines)
    print(out)
    if a.json:
        print(json.dumps({'napake': len(rep.err), 'opozorila': len(rep.warn), **summary}, ensure_ascii=False))
    if not a.brez_datoteke:
        od = os.path.join(root, 'izhod')
        if os.path.isdir(od):
            with open(os.path.join(od, 'preveri.txt'), 'w', encoding='utf-8') as fh:
                fh.write(out + '\n')
    sys.exit(1 if rep.err else 0)


if __name__ == '__main__':
    main()
