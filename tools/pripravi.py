#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pripravi.py: deterministična priprava projektne mape (brez LLM).

Iz izvorne mape (samo branje!) naredi <izvorna mapa>/_porocilo/:
  viri/          klonirane kopije z ASCII imeni (APFS klon, brez dodatnega prostora) + INDEKS.md
  besedilo/      pdftotext (enkrat, oznake "=== stran N ==="), rtf/docx -> txt, xlsx -> csv
  slike/         pomanjšane slike (sips -Z 1800), slike/skeni/ = strani skeniranih PDF (150 dpi)
  zapiski/       vrednosti.yaml (prazna), popravki.md
  osnutki/ izhod/  prazna
  PROJEKT.yaml   skelet (ne prepiše obstoječega), STATUS.md, pravila-pisanja.md (kopija predloge)

Uporaba:
  python3 tools/pripravi.py <izvorna mapa> [--cilj <mapa>] [--izkljuci 'Porocilo_*' ...]

Idempotentno: stanje je v viri/.stanje.json; drugi zagon ne podvaja, doda samo nove ali spremenjene vire.
Preskoči: Icon, .DS_Store, ~$*, skrite datoteke, prazne datoteke, mapo _porocilo.
"""
import argparse
import csv
import fnmatch
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import zipfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
IMG_EXT = {'.jpg', '.jpeg', '.png', '.heic', '.gif', '.tif', '.tiff'}
SKIP_NAMES = {'Icon', 'Icon\r', '.DS_Store'}
MIN_CHARS_PAGE = 50
MAX_SKEN_PAGES = 60


def nfc(s):
    return unicodedata.normalize('NFC', s)


def slugify(s, maxlen=60):
    s = nfc(s).replace('đ', 'd').replace('Đ', 'D')
    s = unicodedata.normalize('NFKD', s)
    s = ''.join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r'[^A-Za-z0-9]+', '_', s).strip('_').lower()
    return s[:maxlen].strip('_') or 'datoteka'


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def clone(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.exists(dst):
        os.remove(dst)
    r = run(['cp', '-c', src, dst])
    if r.returncode != 0:
        shutil.copy2(src, dst)


# ---------------------------------------------------------------- razvrščanje
VAJA_RE = re.compile(r'[Vv]aj[ae][\s_]*(\d+)(?:\s*[-–]\s*(\d+))?')


def vaja_of(rel):
    """Številka vaje iz imena datoteke, sicer iz map (poti); '1-5' za obseg; '' če ni."""
    parts = rel.split('/')
    for cand in [parts[-1]] + parts[:-1][::-1]:
        m = VAJA_RE.search(cand)
        if m:
            return m.group(1) + ('-' + m.group(2) if m.group(2) else '')
    return ''


def vrsta_of(rel):
    comps = [slugify(c) for c in rel.split('/')[:-1]]
    for c in comps:
        if 'slik' in c and 'skript' in c:
            return 'sken'
    for c in comps:
        if 'slik' in c or 'foto' in c:
            return 'foto'
    return 'vir'


def strip_prefix(stem):
    return re.sub(r'^[Vv]aja[\s_]*\d+[\s_\-]*', '', stem)


# ---------------------------------------------------------------- izpeljava besedila
def pdf_text(path):
    r = run(['pdftotext', '-layout', path, '-'])
    if r.returncode != 0:
        return None
    pages = r.stdout.split('\f')
    if pages and pages[-1].strip() == '':
        pages = pages[:-1]
    return pages


def pdf_pages_count(path):
    r = run(['pdfinfo', path])
    m = re.search(r'^Pages:\s+(\d+)', r.stdout or '', re.M)
    return int(m.group(1)) if m else None


def xlsx_to_csvs(path):
    """Vrne [(ime lista, besedilo csv)] samo s standardno knjižnico."""
    ns = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
          'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
    z = zipfile.ZipFile(path)
    sst = []
    if 'xl/sharedStrings.xml' in z.namelist():
        root = ET.fromstring(z.read('xl/sharedStrings.xml'))
        for si in root.findall('m:si', ns):
            sst.append(''.join(t.text or '' for t in si.iter('{%s}t' % ns['m'])))
    wb = ET.fromstring(z.read('xl/workbook.xml'))
    rels = ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
    rmap = {r.get('Id'): r.get('Target') for r in rels}
    out = []
    for sh in wb.find('m:sheets', ns):
        rid = sh.get('{%s}id' % ns['r'])
        target = rmap.get(rid, '')
        target = target.lstrip('/')
        if not target.startswith('xl/'):
            target = 'xl/' + target
        root = ET.fromstring(z.read(target))
        rows = []
        for row in root.iter('{%s}row' % ns['m']):
            cells = {}
            for c in row.findall('m:c', ns):
                ref = c.get('r') or ''
                col = re.match(r'[A-Z]+', ref).group(0)
                idx = 0
                for ch in col:
                    idx = idx * 26 + (ord(ch) - 64)
                t = c.get('t')
                v = c.find('m:v', ns)
                if t == 's' and v is not None:
                    val = sst[int(v.text)]
                elif t == 'inlineStr':
                    val = ''.join(x.text or '' for x in c.iter('{%s}t' % ns['m']))
                else:
                    val = v.text if v is not None and v.text is not None else ''
                cells[idx] = val
            if cells:
                rows.append([cells.get(i, '') for i in range(1, max(cells) + 1)])
        buf = io.StringIO()
        csv.writer(buf, lineterminator='\n').writerows(rows)
        out.append((sh.get('name'), buf.getvalue()))
    return out


def img_dims(path):
    r = run(['sips', '-g', 'pixelWidth', '-g', 'pixelHeight', path])
    w = re.search(r'pixelWidth:\s*(\d+)', r.stdout or '')
    h = re.search(r'pixelHeight:\s*(\d+)', r.stdout or '')
    return (int(w.group(1)), int(h.group(1))) if w and h else None


# ---------------------------------------------------------------- glavno
def collect(src, cilj, izkljuci):
    files, warn = [], []
    cilj_abs = os.path.abspath(cilj)
    for dp, dns, fns in os.walk(src):
        dns[:] = sorted(d for d in dns if os.path.abspath(os.path.join(dp, d)) != cilj_abs and not d.startswith('.'))
        for fn in sorted(fns):
            full = os.path.join(dp, fn)
            if fn in SKIP_NAMES or fn.startswith('Icon') and os.path.getsize(full) == 0 or fn.startswith('~$') \
                    or fn.startswith('.'):
                continue
            rel = nfc(os.path.relpath(full, src))
            if any(fnmatch.fnmatch(fn, p) or fnmatch.fnmatch(rel, p) for p in izkljuci):
                warn.append('izključeno (--izkljuci): %s' % rel)
                continue
            if os.path.getsize(full) == 0:
                warn.append('prazna datoteka preskočena: %s' % rel)
                continue
            files.append((rel, full))
    files.sort(key=lambda x: x[0])
    return files, warn


def empty_dirs(src, cilj):
    """Podmape, ki po preskoku Icon/.DS_Store ne vsebujejo nobene uporabne datoteke."""
    out = []
    cilj_abs = os.path.abspath(cilj)
    for dp, dns, fns in os.walk(src):
        if os.path.abspath(dp) == cilj_abs or os.path.abspath(dp).startswith(cilj_abs + os.sep):
            continue
        if dp == src:
            continue
        useful = [f for f in fns if f not in SKIP_NAMES and not f.startswith('Icon') and not f.startswith('.')
                  and not f.startswith('~$')]
        if not useful and not dns:
            out.append(nfc(os.path.relpath(dp, src)))
    return sorted(out)


SKELET = '''# PROJEKT.yaml: edini vir projektnih podatkov (skelet iz pripravi.py; vrednosti null izpolni avtor)
# Vse poti so relativne na imenik, kjer leži ta datoteka.
predmet: null
ustanova: [null, null]            # npr. [Institucija (ime), Enota (ime)]
naslov: Poročilo laboratorijskih vaj
podnaslov: null
avtorji: []                       # npr. [Ime Priimek, Ime Priimek]
mentor: {oznaka: Asistent, ime: null}
kraj_datum: null                  # npr. Kraj, mesec leto
prepovedano_v_besedilu: []        # besede, ki se v besedilu ne smejo pojaviti (imena, ki jih ne omenjamo)
izhod: izhod/Porocilo.docx
osnutki: osnutki
vrednosti: zapiski/vrednosti.yaml
# Deli (naslovi 1. ravni). Brez delov izbriši ali pusti prazen seznam.
deli: []
#  - {naslov: "Del I: Laboratorijske vaje 1–5", vaje: [1, 2, 3, 4, 5]}
# Vaje v vrstnem redu pisanja. strani = [min, max] strani na vajo (razpon za preverjanje besed).
# obvezno = vsebine, ki jih vaja mora imeti (preveri pisec in pregledovalec).
vaje:
%(vaje)s
# Predpostavke za izračune (urna postavka, čas na točko, cene ...). null = avtor jih mora potrditi
# v VPRASANJA.md; pisec brez vrednosti ne sme izmisliti številke.
predpostavke: {}
oblika: {pisava: Calibri, velikost: 11, robovi_cm: 2.5, nova_stran_na_vajo: true, dodatne_enote: []}
'''


def main():
    ap = argparse.ArgumentParser(description='Pripravi projektno mapo _porocilo/ iz izvorne mape.')
    ap.add_argument('izvor', help='izvorna mapa (samo branje)')
    ap.add_argument('--cilj', help='ciljna mapa (privzeto <izvor>/_porocilo)')
    ap.add_argument('--izkljuci', action='append', default=[], help='glob imen/poti, ki se izpustijo (ponovljivo)')
    a = ap.parse_args()

    src = os.path.abspath(a.izvor)
    if not os.path.isdir(src):
        raise SystemExit('Izvorna mapa ne obstaja: %s' % src)
    cilj = os.path.abspath(a.cilj) if a.cilj else os.path.join(src, '_porocilo')
    for d in ('viri', 'besedilo', 'slike/skeni', 'slike/izrezi', 'zapiski', 'osnutki', 'izhod'):
        os.makedirs(os.path.join(cilj, d), exist_ok=True)

    state_path = os.path.join(cilj, 'viri', '.stanje.json')
    state = {}
    if os.path.exists(state_path):
        with open(state_path, encoding='utf-8') as fh:
            state = json.load(fh)
    entries = state.get('viri', {})   # rel -> {id, kopija, md5, ...}

    files, warn = collect(src, cilj, a.izkljuci)
    used_names = {e['kopija'] for e in entries.values()}
    by_md5 = {}
    for rel, e in entries.items():
        if not e.get('dvojnik_od'):
            by_md5.setdefault(e['md5'], e['id'])
    next_id = max([int(e['id'][1:]) for e in entries.values()] + [0]) + 1
    new_count = 0
    stats = {'pdf': 0, 'sken_pdf': 0, 'skeni_strani': 0, 'slike': 0, 'dvojniki': 0, 'xlsx': 0, 'rtf': 0}

    for rel, full in files:
        h = md5(full)
        old = entries.get(rel)
        if old and old['md5'] == h:
            continue
        e = {'md5': h, 'izvor': rel}
        ext = os.path.splitext(rel)[1].lower()
        st = vaja_of(rel)
        e['vaja'] = st
        e['vrsta'] = vrsta_of(rel)
        if old:
            e['id'] = old['id']
        else:
            e['id'] = 'V%03d' % next_id
            next_id += 1
        new_count += 1
        if h in by_md5 and by_md5[h] != e['id']:
            e['dvojnik_od'] = by_md5[h]
            e['kopija'] = ''
            entries[rel] = e
            stats['dvojniki'] += 1
            continue
        by_md5[h] = e['id']
        stem = strip_prefix(os.path.splitext(os.path.basename(rel))[0])
        pre = ('vaja%s' % st.replace('-', 'do')) if st else 'splosno'
        base = '%s_%s_%s' % (pre, e['vrsta'], slugify(stem))
        name, n = base + ext, 1
        clash = False
        while name in used_names:
            n += 1
            name = '%s_%d%s' % (base, n, ext)
            clash = True
        used_names.add(name)
        e['kopija'] = name
        e['trk'] = clash
        clone(full, os.path.join(cilj, 'viri', name))
        stem_c = os.path.splitext(name)[0]
        izp, opomba = [], []
        if clash:
            opomba.append('slug se je ujemal z drugo datoteko (različna vsebina, md5): pripona _%d' % n)
        if ext == '.pdf':
            pages = pdf_text(full)
            npg = len(pages) if pages is not None else pdf_pages_count(full)
            e['velikost'] = '%s str.' % npg
            stats['pdf'] += 1
            if pages is not None:
                empty = [i for i, p in enumerate(pages, 1) if len(re.sub(r'\s', '', p)) < MIN_CHARS_PAGE]
                txt = ''.join('=== stran %d ===\n%s\n' % (i, p.rstrip()) for i, p in enumerate(pages, 1))
                with open(os.path.join(cilj, 'besedilo', stem_c + '.txt'), 'w', encoding='utf-8') as fh:
                    fh.write(txt)
                izp.append('besedilo/%s.txt' % stem_c)
                if empty and len(empty) * 2 >= len(pages):
                    opomba.append('SKEN (pdftotext prazen na %d/%d str.); strani kot slike' % (len(empty), len(pages)))
                    stats['sken_pdf'] += 1
                    todo = empty[:MAX_SKEN_PAGES]
                    for pn in todo:
                        outp = os.path.join(cilj, 'slike', 'skeni', '%s-%02d' % (stem_c, pn))
                        run(['pdftoppm', '-r', '150', '-jpeg', '-f', str(pn), '-l', str(pn), '-singlefile', full, outp])
                        stats['skeni_strani'] += 1
                    izp.append('slike/skeni/%s-NN.jpg (%d str.)' % (stem_c, len(todo)))
                elif empty:
                    opomba.append('prazne strani (brez besedila): %s' % ','.join(map(str, empty[:12])))
            else:
                opomba.append('pdftotext ni uspel')
        elif ext in IMG_EXT:
            stats['slike'] += 1
            dm = img_dims(full)
            e['velikost'] = '%dx%d' % dm if dm else ''
            keep_png = ext == '.png'
            outp = os.path.join(cilj, 'slike', stem_c + ('.png' if keep_png else '.jpg'))
            cmd = ['sips', '-Z', '1800'] + ([] if keep_png else ['-s', 'format', 'jpeg', '-s', 'formatOptions', '85'])
            r = run(cmd + [full, '--out', outp])
            if r.returncode == 0:
                izp.append('slike/%s' % os.path.basename(outp))
            else:
                opomba.append('sips ni uspel')
        elif ext in ('.rtf', '.docx', '.doc', '.odt'):
            r = run(['textutil', '-convert', 'txt', '-stdout', full])
            e['velikost'] = '%d B' % os.path.getsize(full)
            if r.returncode == 0:
                with open(os.path.join(cilj, 'besedilo', stem_c + '.txt'), 'w', encoding='utf-8') as fh:
                    fh.write(r.stdout)
                izp.append('besedilo/%s.txt' % stem_c)
                stats['rtf'] += 1
            else:
                opomba.append('textutil ni uspel')
        elif ext in ('.xlsx', '.xlsm'):
            e['velikost'] = '%d B' % os.path.getsize(full)
            try:
                sheets = xlsx_to_csvs(full)
                for i, (sn, text) in enumerate(sheets, 1):
                    cn = '%s.csv' % stem_c if len(sheets) == 1 else '%s__%s.csv' % (stem_c, slugify(sn))
                    with open(os.path.join(cilj, 'besedilo', cn), 'w', encoding='utf-8') as fh:
                        fh.write(text)
                    izp.append('besedilo/' + cn)
                stats['xlsx'] += 1
            except Exception as ex:  # noqa: BLE001
                opomba.append('xlsx ni uspel: %s' % ex)
        elif ext in ('.txt', '.md', '.csv', '.tsv'):
            e['velikost'] = '%d B' % os.path.getsize(full)
            shutil.copyfile(full, os.path.join(cilj, 'besedilo', name))
            izp.append('besedilo/' + name)
        else:
            e['velikost'] = '%d B' % os.path.getsize(full)
            opomba.append('neznana vrsta: samo kopija')
        e['izpeljano'] = izp
        e['opomba'] = opomba
        entries[rel] = e

    # ---- INDEKS.md (vedno znova iz stanja: deterministično)
    praz = empty_dirs(src, cilj)
    rows = sorted(entries.items(), key=lambda kv: kv[1]['id'])
    lines = ['# INDEKS virov', '',
             '_Ustvari `tools/pripravi.py`. Agenti berejo samo ta indeks in `besedilo/`; po izvorni mapi ne iščejo._', '',
             '| id | izvirna pot | kopija (viri/) | vrsta | strani/velikost | vaja | izpeljano | opomba |',
             '|---|---|---|---|---|---|---|---|']
    for rel, e in rows:
        op = list(e.get('opomba', []))
        if e.get('dvojnik_od'):
            op.append('dvojnik od %s' % e['dvojnik_od'])
        lines.append('| %s | %s | %s | %s | %s | %s | %s | %s |' % (
            e['id'], rel.replace('|', '/'), e['kopija'] or '-', e['vrsta'], e.get('velikost', ''), e['vaja'] or '-',
            '<br>'.join(e.get('izpeljano', [])) or '-', '; '.join(op) or ''))
    if praz or warn:
        lines += ['', '## Opozorila', '']
        lines += ['- prazna podmapa (brez uporabnih datotek): `%s`' % d for d in praz]
        lines += ['- %s' % w for w in warn]
    with open(os.path.join(cilj, 'viri', 'INDEKS.md'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')
    state['viri'] = entries
    with open(state_path, 'w', encoding='utf-8') as fh:
        json.dump(state, fh, ensure_ascii=False, indent=1, sort_keys=True)

    # ---- skelet (nikoli ne prepiše obstoječega)
    vs = sorted({e['vaja'] for e in entries.values() if re.fullmatch(r'\d+', e['vaja'] or '')}, key=int)
    vaje_yaml = '\n'.join('  - {st: %s, naslov: null, strani: null, obvezno: []}' % v for v in vs) or '  []'
    created = []
    for rel, content in (
            ('PROJEKT.yaml', SKELET % {'vaje': vaje_yaml}),
            ('STATUS.md', '# STATUS\n\nEna vrstica na dogodek: `čas | faza | kaj | stanje preveri`.\n\n'
                          '%s | pripravi | skelet in indeks (%d virov)\n' % (time.strftime('%Y-%m-%d %H:%M'), len(entries))),
            ('zapiski/vrednosti.yaml', '# Knjiga vrednosti: ena vrstica na izmerjeno vrednost (zapiše faza priprava).\n'
                                       '# id: {vrednost: "950", enota: Hz, vir: "V012 str. 3", zanesljivost: visoka|srednja|nizka,\n'
                                       '#      potrjeno: false, izrez: slike/izrezi/id.jpg}\n'
                                       '# V osnutkih: {val:id} -> "950 Hz". Gate: potrjeno: true ali zanesljivost: visoka.\n{}\n'),
            ('zapiski/popravki.md', '# Popravki avtorja (po pregledu)\n\n- \n')):
        p = os.path.join(cilj, rel)
        if not os.path.exists(p):
            with open(p, 'w', encoding='utf-8') as fh:
                fh.write(content)
            created.append(rel)
    tpl = os.path.join(REPO, 'templates', 'pravila-pisanja.md')
    dst = os.path.join(cilj, 'pravila-pisanja.md')
    if os.path.exists(tpl) and not os.path.exists(dst):
        shutil.copyfile(tpl, dst)
        created.append('pravila-pisanja.md')

    n_skeni = len([f for f in os.listdir(os.path.join(cilj, 'slike', 'skeni'))]) if os.path.isdir(
        os.path.join(cilj, 'slike', 'skeni')) else 0
    n_slike = len([f for f in os.listdir(os.path.join(cilj, 'slike')) if os.path.isfile(os.path.join(cilj, 'slike', f))])
    n_bes = len(os.listdir(os.path.join(cilj, 'besedilo')))
    n_kop = len([f for f in os.listdir(os.path.join(cilj, 'viri')) if not f.startswith('.') and f != 'INDEKS.md'])
    print('cilj: %s' % cilj)
    print('viri v indeksu: %d (kopij v viri/: %d, dvojnikov: %d); novih/spremenjenih ta zagon: %d' % (
        len(entries), n_kop, sum(1 for e in entries.values() if e.get('dvojnik_od')), new_count))
    print('besedilo/: %d datotek; slike/: %d pomanjšanih; slike/skeni/: %d strani (%d skeniranih PDF)' % (
        n_bes, n_slike, n_skeni, stats['sken_pdf']))
    print('trki imen rešeni s pripono: %d; prazne podmape: %d; opozorila: %d' % (
        sum(1 for e in entries.values() if e.get('trk')), len(praz), len(warn)))
    for p in praz:
        print('  prazna podmapa:', p)
    if created:
        print('ustvarjeno: ' + ', '.join(created))
    print('vaje v virih: %s' % (', '.join(vs) or '-'))


if __name__ == '__main__':
    main()
