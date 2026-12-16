#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Regresijski test builderja na izmišljenem primeru examples/demo/. Deluje na čistem kloniranem repozitoriju.

Uporaba:  python3 tools/regresija.py [izhodni imenik]

Korak za korakom: skopira examples/demo/ v začasno mapo (ali v podani prazen imenik), ustvari manjkajoče slike
kot majhne sive PNG nadomestke (samo standardna knjižnica), zgradi .docx, preveri štetje in požene preveri.py.
Izhod 0 = REGRESIJA OK. Pričakovano: 5 slik (SEQ Slika), 4 tabele (SEQ Tabela), 10 enačb (SEQ Enacba),
0 REF brez zaznamka, preveri.py brez napak.
"""
import os
import re
import shutil
import struct
import sys
import tempfile
import zipfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_docx  # noqa: E402
import preveri  # noqa: E402

DEMO = os.path.join(os.path.dirname(HERE), 'examples', 'demo')
EXPECTED = {'Slika': 5, 'Tabela': 4, 'Enacba': 10}
PNG_W, PNG_H = 80, 60


def write_png(path, w=PNG_W, h=PNG_H, grey=200):
    """Enobarvni sivi PNG (8-bit, sivinska lestvica), samo zlib + struct."""
    def chunk(tag, data):
        c = struct.pack('>I', len(data)) + tag + data
        return c + struct.pack('>I', zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = b''.join(b'\x00' + bytes([grey]) * w for _ in range(h))
    png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 0, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as fh:
        fh.write(png)


def main():
    if len(sys.argv) > 2:
        raise SystemExit(__doc__)
    if len(sys.argv) == 2:
        work = os.path.abspath(sys.argv[1])
        if os.path.exists(work) and os.listdir(work):
            raise SystemExit('Izhodni imenik ni prazen: %s' % work)
    else:
        work = os.path.join(tempfile.mkdtemp(prefix='zpw_regresija_'), 'demo')
    shutil.copytree(DEMO, work, dirs_exist_ok=True)

    paths = set()
    for fn in sorted(os.listdir(os.path.join(work, 'osnutki'))):
        with open(os.path.join(work, 'osnutki', fn), encoding='utf-8') as fh:
            paths.update(re.findall(r'\[\[SLIKA[^\]]*?path="([^"]+)"', fh.read()))
    for p in sorted(paths):
        write_png(os.path.join(work, p))

    cfg, root = build_docx.load_project(os.path.join(work, 'PROJEKT.yaml'))
    res = build_docx.build(cfg, root, quiet=True)

    doc = zipfile.ZipFile(res['out']).read('word/document.xml').decode('utf-8')
    got = {k: len(re.findall(r'SEQ %s \\\* ARABIC' % k, doc)) for k in EXPECTED}
    bms = set(re.findall(r'<w:bookmarkStart w:id="\d+" w:name="([^"]+)"', doc))
    refs = re.findall(r'REF (\S+) \\h', doc)
    broken = [r for r in refs if r not in bms]
    print('dobljeno:', got, 'REF polj', len(refs), 'REF brez zaznamka', len(broken))
    print('pricakovano:', EXPECTED, 'REF brez zaznamka 0')

    try:
        preveri.main([os.path.join(work, 'PROJEKT.yaml'), '--brez-datoteke'])
        checker_ok = True
    except SystemExit as ex:
        checker_ok = not ex.code
    ok = got == EXPECTED and not broken and checker_ok
    print('REGRESIJA', 'OK' if ok else 'NI ENAKO')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
