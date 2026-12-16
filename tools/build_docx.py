#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Builder poročila v .docx (v1, parametriziran iz PROJEKT.yaml).

Lahka razlicica: samo standardna knjiznica Pythona (zipfile + surovi OOXML), brez python-docx
in brez latex2mathml / MML2OMML.XSL. Enacbe so prave OMML (m:oMath), zgrajene iz LaTeX
z lastnim majhnim razclenjevalnikom, ki pokrije podmnozico LaTeX, uporabljeno v osnutkih.

Uporaba:
  python3 build_docx.py --projekt <PROJEKT.yaml>            zgradi .docx (pot in vse ostalo iz YAML)
        [--vaje 1,2]            samo podmnozica vaj (privzeto vse iz PROJEKT.yaml/vaje)
        [--osnutki DIR]         drug imenik osnutkov (privzeto PROJEKT.yaml/osnutki ali "osnutki")
        [--izhod POT]           drugo pot izhodne datoteke
        [--strani strani.json]  predpomnjene stevilke strani za kazalo
        [--tiho]                brez izpisa opozoril o vrstnem redu sklicev

Vse poti v PROJEKT.yaml so relativne na imenik, kjer lezi PROJEKT.yaml (koren projekta). Poti slik v osnutkih
so prav tako relativne na koren (npr. slike/vaja2_foto_tehtnica.jpg); absolutne poti delujejo se naprej.
V besedilu osnutkov se {val:id} zamenja z vrednostjo iz zapiski/vrednosti.yaml ("950 Hz").
"""
import json
import os
import re
import struct
import sys
import time
import zipfile
from xml.sax.saxutils import escape as _esc

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import miniyaml  # noqa: E402

ROOT = '.'          # koren projekta (nastavi configure)
CFG = {}            # PROJEKT.yaml

TEXT_W = 9072  # 16 cm v dvajsetinkah tocke (A4, robovi 2,5 cm); nastavi configure()
TEXT_CM = 16.0
NBSP = ' '

VAL_RE = re.compile(r'\{val:([\w.\-]+)(?::([nu]))?\}')


def configure(cfg, root):
    """Nastavi globalne parametre iz PROJEKT.yaml (oblika, koren)."""
    global ROOT, CFG, TEXT_W, TEXT_CM
    ROOT = root
    CFG = cfg
    ob = cfg.get('oblika') or {}
    margin = int(round(float(ob.get('robovi_cm', 2.5)) * 566.929))
    TEXT_W = 11906 - 2 * margin
    TEXT_CM = round(TEXT_W / 566.929, 2)
    set_units(ob.get('dodatne_enote') or [])


def resolve_path(p):
    """Pot slike: absolutna ostane, relativna je relativna na koren projekta."""
    return p if os.path.isabs(p) else os.path.normpath(os.path.join(ROOT, p))


def load_values(path):
    """zapiski/vrednosti.yaml -> {id: {vrednost, enota, zanesljivost, potrjeno, ...}}"""
    if not path or not os.path.exists(path):
        return {}
    d = miniyaml.load_file(path) or {}
    if isinstance(d.get('vrednosti'), dict):
        d = d['vrednosti']
    return {k: v for k, v in d.items() if isinstance(v, dict)}


def fmt_value(rec, part=None):
    """Vrednost za besedilo: decimalna vejica, nbsp pred enoto."""
    v = rec.get('vrednost')
    s = '' if v is None else str(v).replace('.', ',')
    u = rec.get('enota') or ''
    if part == 'n':
        return s
    if part == 'u':
        return u
    return s + (NBSP + u if u else '')


def subst_values(text, vals):
    def rep(m):
        vid = m.group(1)
        if vid not in vals:
            raise KeyError('Neznana vrednost {val:%s} (ni v zapiski/vrednosti.yaml)' % vid)
        return fmt_value(vals[vid], m.group(2))
    return VAL_RE.sub(rep, text)


def esc(s):
    return _esc(s)


# ---------------------------------------------------------------- osnutki -> bloki
ATTR = re.compile(r'(\w+)="([^"]*)"')


def attrs(line):
    return dict(ATTR.findall(line))


def parse_row(line):
    s = line.strip()
    if s.startswith('|'):
        s = s[1:]
    if s.endswith('|'):
        s = s[:-1]
    return [c.strip() for c in s.split('|')]


def load_blocks(drafts, vals=None):
    """drafts: [(st_vaje, pot)] -> seznam blokov. Naslov vaje (##) nosi st. vaje kot 4. element."""
    blocks = []
    for st, path in drafts:
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
        if vals is not None:
            text = subst_values(text, vals)
        lines = text.split('\n')
        para = []

        def flush():
            if para:
                blocks.append(('p', ' '.join(x.strip() for x in para)))
                para.clear()

        i = 0
        while i < len(lines):
            s = lines[i].strip()
            if not s:
                flush()
                i += 1
                continue
            m = re.match(r'^(#{2,4}) (.*)$', s)
            if m:
                flush()
                lvl = len(m.group(1))  # ## -> 2 (vaja), ### -> 3, #### -> 4
                blocks.append(('h', lvl, m.group(2).strip(), st))
                i += 1
                continue
            if s.startswith('[[SLIKA'):
                flush()
                blocks.append(('fig', attrs(s)))
                i += 1
                continue
            if s.startswith('[[ENACBA'):
                flush()
                blocks.append(('eq', attrs(s)))
                i += 1
                continue
            if s.startswith('[[TABELA'):
                flush()
                a = attrs(s)
                i += 1
                while i < len(lines) and not lines[i].strip():
                    i += 1
                rows = []
                while i < len(lines) and lines[i].strip().startswith('|'):
                    rows.append(parse_row(lines[i]))
                    i += 1
                rows = [r for r in rows if not all(re.fullmatch(r':?-{2,}:?', c) for c in r)]
                blocks.append(('tab', a, rows))
                continue
            para.append(s)
            i += 1
        flush()
    return blocks


# ---------------------------------------------------------------- stevilcenje in sklici
class Ctx:
    def __init__(self, blocks):
        self.num = {}      # id -> stevilka
        self.kind = {}     # id -> 'fig'|'tab'|'eq'
        self.bm = {}       # id -> ime zaznamka
        self.bm_id = 100
        self.next_bm = 500000000
        self.img_rels = {}  # pot -> (rId, ime datoteke v word/media)
        self.docpr = 0
        cnt = {'fig': 0, 'tab': 0, 'eq': 0}
        for b in blocks:
            if b[0] in ('fig', 'eq'):
                k, a = b[0], b[1]
            elif b[0] == 'tab':
                k, a = 'tab', b[1]
            else:
                continue
            cnt[k] += 1
            self.num[a['id']] = cnt[k]
            self.kind[a['id']] = k
            self.next_bm += 1
            self.bm[a['id']] = '_Ref%d' % self.next_bm
        self.counts = cnt

    def new_bm_id(self):
        self.bm_id += 1
        return self.bm_id


# ---------------------------------------------------------------- LaTeX -> OMML
GREEK = {'omega': 'ω', 'pi': 'π', 'varphi': 'φ', 'phi': 'φ', 'delta': 'δ', 'tau': 'τ', 'Omega': 'Ω',
         'mu': 'μ', 'alpha': 'α', 'beta': 'β', 'theta': 'θ', 'lambda': 'λ', 'sigma': 'σ', 'Delta': 'Δ'}
SYMS = {'cdot': '⋅', 'parallel': '∥', 'Rightarrow': '⇒', 'approx': '≈', 'pm': '±', 'leq': '≤', 'geq': '≥',
        'times': '×', 'to': '→', 'circ': '°', 'infty': '∞', 'neq': '≠'}
FUNCS = {'log', 'ln', 'sin', 'cos', 'tan', 'arctan', 'arcsin', 'arccos', 'exp', 'lim', 'max', 'min'}
SPACES = {'quad': ' ', 'qquad': '  ', ',': ' ', ' ': NBSP, ';': ' ', '!': '', ':': ' '}
MFONT = '<w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/></w:rPr>'


class LatexParser:
    def __init__(self, src):
        self.s = src
        self.i = 0

    def peek(self):
        while self.i < len(self.s) and self.s[self.i] in ' \t\n':
            self.i += 1
        return self.s[self.i] if self.i < len(self.s) else ''

    def seq(self, stop=()):
        nodes = []
        while True:
            c = self.peek()
            if not c or c in stop:
                break
            if c == '\\' and self.s.startswith('\\right', self.i) and '\\right' in stop:
                break
            nodes.append(self.atom_with_scripts())
        return nodes

    def atom_with_scripts(self):
        base = self.atom()
        sub = sup = None
        while self.peek() in ('_', '^'):
            op = self.s[self.i]
            self.i += 1
            arg = self.arg()
            if op == '_':
                sub = arg
            else:
                sup = arg
        if sub is not None or sup is not None:
            return ('script', base, sub, sup)
        return base

    def arg(self):
        c = self.peek()
        if c == '{':
            self.i += 1
            nodes = self.seq(stop=('}',))
            self.i += 1  # }
            return nodes
        return [self.atom()]

    def atom(self):
        c = self.peek()
        if c == '':
            return ('t', '', False)
        if c == '{':
            return ('grp', self.arg())
        if c == '\\':
            return self.command()
        if c in '_^':  # skript brez osnove
            return ('t', '', False)
        self.i += 1
        return ('ch', c)

    def command(self):
        self.i += 1  # backslash
        if self.i >= len(self.s):
            return ('t', '', False)
        c = self.s[self.i]
        if not c.isalpha():
            self.i += 1
            if c == '%':
                return ('ch', '%')
            if c in SPACES:
                return ('t', SPACES[c], False)
            return ('ch', c)
        j = self.i
        while j < len(self.s) and self.s[j].isalpha():
            j += 1
        name = self.s[self.i:j]
        self.i = j
        if name == 'frac':
            return ('frac', self.arg(), self.arg())
        if name == 'sqrt':
            return ('sqrt', self.arg())
        if name in ('mathrm', 'text', 'textrm', 'operatorname'):
            return ('plain', self.arg())
        if name == 'left':
            d1 = self.delim_char()
            inner = self.seq(stop=('\\right',))
            if self.s.startswith('\\right', self.i):
                self.i += len('\\right')
            d2 = self.delim_char()
            return ('delim', d1, d2, inner)
        if name == 'sum':
            return ('sum',)
        if name in GREEK:
            return ('t', GREEK[name], False)
        if name in SYMS:
            return ('t', SYMS[name], False)
        if name in SPACES:
            return ('t', SPACES[name], False)
        if name in FUNCS:
            return ('t', name, True)
        raise ValueError('Neznan LaTeX ukaz: \\' + name)

    def delim_char(self):
        c = self.peek()
        self.i += 1
        return '' if c == '.' else c


def flatten(nodes, plain=False):
    out = []
    for n in nodes:
        k = n[0]
        if k == 'ch':
            out.append(('t', '−' if n[1] == '-' else n[1], plain))
        elif k == 't':
            out.append(('t', n[1], n[2] or plain))
        elif k == 'grp':
            out.extend(flatten(n[1], plain))
        elif k == 'plain':
            out.extend(flatten(n[1], True))
        else:
            out.append(n + (plain,))
    return out


def mrun(text, plain):
    if not text:
        return ''
    sty = '<m:rPr><m:sty m:val="p"/></m:rPr>' if plain else ''
    return '<m:r>%s%s<m:t xml:space="preserve">%s</m:t></m:r>' % (sty, MFONT, esc(text))


def render_seq(nodes, plain=False, script=False):
    flat = flatten(nodes, plain)
    if script and not plain:
        texts = [t for t in flat if t[0] == 't']
        if len(texts) == len(flat) and len(flat) >= 2 and all(
                len(t[1]) == 1 and t[1].isascii() and t[1].isalpha() for t in flat):
            flat = [('t', t[1], True) for t in flat]
    out = []
    buf, bufp = '', None

    def flush():
        nonlocal buf, bufp
        if buf:
            out.append(mrun(buf, bufp))
        buf, bufp = '', None

    i = 0
    while i < len(flat):
        n = flat[i]
        k = n[0]
        if k == 't':
            if bufp is not None and bufp != n[2]:
                flush()
            buf += n[1]
            bufp = n[2]
            i += 1
            continue
        flush()
        if k == 'sum' or (k == 'script' and n[1][0] == 'sum'):
            sub = n[2] if k == 'script' else None
            sup = n[3] if k == 'script' else None
            j = i + 1
            body = []
            while j < len(flat) and not (flat[j][0] == 't' and flat[j][1] == '='):
                body.append(flat[j])
                j += 1
            out.append('<m:nary><m:naryPr><m:chr m:val="∑"/><m:limLoc m:val="undOvr"/></m:naryPr>'
                       '<m:sub>%s</m:sub><m:sup>%s</m:sup><m:e>%s</m:e></m:nary>' % (
                           render_seq(sub or [], False, True), render_seq(sup or [], False, True),
                           render_flat(body)))
            i = j
            continue
        out.append(render_node(n))
        i += 1
    flush()
    return ''.join(out)


def render_flat(flat):
    # flat so ze obdelani zetoni (t, ...) ali strukturni z dodanim plain na koncu
    nodes = []
    for t in flat:
        if t[0] == 't':
            nodes.append(('t', t[1], t[2]))
        else:
            nodes.append(t[:-1])
    return render_seq(nodes)


def render_node(n):
    k = n[0]
    plain = n[-1]
    if k == 'frac':
        return '<m:f><m:num>%s</m:num><m:den>%s</m:den></m:f>' % (
            render_seq(n[1], plain), render_seq(n[2], plain))
    if k == 'sqrt':
        return ('<m:rad><m:radPr><m:degHide m:val="1"/></m:radPr><m:deg></m:deg><m:e>%s</m:e></m:rad>'
                % render_seq(n[1], plain))
    if k == 'delim':
        return ('<m:d><m:dPr><m:begChr m:val="%s"/><m:endChr m:val="%s"/></m:dPr><m:e>%s</m:e></m:d>'
                % (esc(n[1]), esc(n[2]), render_seq(n[3], plain)))
    if k == 'script':
        base = render_seq([n[1]], plain)
        sub, sup = n[2], n[3]
        if sub is None and sup is not None:
            fl = flatten(sup)
            if len(fl) == 1 and fl[0][0] == 't' and fl[0][1] == '°':
                return base + mrun('°', True)  # stopinja je ze dvignjen znak, brez zgornjega indeksa
        if sub is not None and sup is not None:
            return ('<m:sSubSup><m:e>%s</m:e><m:sub>%s</m:sub><m:sup>%s</m:sup></m:sSubSup>'
                    % (base, render_seq(sub, False, True), render_seq(sup, False, True)))
        if sub is not None:
            return '<m:sSub><m:e>%s</m:e><m:sub>%s</m:sub></m:sSub>' % (base, render_seq(sub, False, True))
        return '<m:sSup><m:e>%s</m:e><m:sup>%s</m:sup></m:sSup>' % (base, render_seq(sup, False, True))
    raise ValueError('Neznano vozlisce: %r' % (n,))


def latex_to_omml_body(latex):
    p = LatexParser(latex)
    nodes = p.seq()
    if p.i < len(p.s) and p.peek():
        raise ValueError('Nerazclenjen LaTeX: ' + latex[p.i:])
    return render_seq(nodes)


# ---------------------------------------------------------------- inline in polja
NB_UNITS = (r'V|mV|µV|μV|A|mA|Hz|kHz|MHz|s|ms|µs|min|EUR|dB|°C|kΩ|Ω|MΩ|mΩ|pF|nF|µF|μF|mF|g|kg|W|h|ur|mm|cm|m')
NB_RE = re.compile(r'(?<=\d) (?=(?:%s)(?![\w]))' % NB_UNITS)
NB_PCT = re.compile(r'(?<=\d) (?=%)')
NB_AFTER_MATH = re.compile(r'^ (?=(?:%s)(?![\w]))' % NB_UNITS)
TOKEN = re.compile(r'(\*\*.+?\*\*|\$[^$]+\$|\{ref:[^}]+\})')


def set_units(extra):
    """Privzeti seznam enot + oblika.dodatne_enote iz PROJEKT.yaml."""
    global NB_RE, NB_AFTER_MATH
    units = NB_UNITS + ''.join('|' + re.escape(str(u)) for u in extra)
    NB_RE = re.compile(r'(?<=\d) (?=(?:%s)(?![\w]))' % units)
    NB_AFTER_MATH = re.compile(r'^ (?=(?:%s)(?![\w]))' % units)


def nbsp_fix(t):
    t = NB_RE.sub(NBSP, t)
    return NB_PCT.sub(NBSP, t)


def rpr(bold=False, italic=False, size=None):
    s = ''
    if bold:
        s += '<w:b/>'
    if italic:
        s += '<w:i/>'
    if size:
        s += '<w:sz w:val="%d"/><w:szCs w:val="%d"/>' % (size, size)
    return '<w:rPr>%s</w:rPr>' % s if s else ''


def run(text, bold=False, italic=False, size=None, fix=True):
    if text == '':
        return ''
    if fix:
        text = nbsp_fix(text)
    return '<w:r>%s<w:t xml:space="preserve">%s</w:t></w:r>' % (rpr(bold, italic, size), esc(text))


def field(instr, result, bold=False, size=None):
    rp = rpr(bold, False, size)
    return ('<w:r>%s<w:fldChar w:fldCharType="begin"/></w:r>'
            '<w:r>%s<w:instrText xml:space="preserve"> %s </w:instrText></w:r>'
            '<w:r>%s<w:fldChar w:fldCharType="separate"/></w:r>'
            '<w:r>%s<w:t>%s</w:t></w:r>'
            '<w:r>%s<w:fldChar w:fldCharType="end"/></w:r>') % (rp, rp, instr, rp, rp, esc(str(result)), rp)


class Renderer:
    def __init__(self, ctx):
        self.ctx = ctx
        self.refs_used = []

    def inline(self, text, bold=False, size=None):
        out = []
        prev_math = False
        for part in TOKEN.split(text):
            if not part:
                continue
            is_math = part.startswith('$') and part.endswith('$') and len(part) > 2
            if prev_math and not is_math:
                # presledek med vrstično formulo in enoto naj ne bo prelomljiv
                part = NB_AFTER_MATH.sub(NBSP, part)
            prev_math = is_math
            if part.startswith('**') and part.endswith('**') and len(part) > 4:
                out.append(self.inline(part[2:-2], True, size))
            elif is_math:
                # noBreak: vrstična formula (npr. "δ = −0,90 %") se ne sme prelomiti med dve vrstici
                out.append('<m:oMath><m:box><m:boxPr><m:noBreak m:val="1"/></m:boxPr><m:e>%s</m:e></m:box></m:oMath>'
                           % latex_to_omml_body(part[1:-1]))
            elif part.startswith('{ref:'):
                rid = part[5:-1]
                if rid not in self.ctx.num:
                    raise KeyError('Neznan sklic: ' + rid)
                self.refs_used.append(rid)
                out.append(field('REF %s \\h \\* MERGEFORMAT' % self.ctx.bm[rid], self.ctx.num[rid], bold, size))
            else:
                out.append(run(part, bold, False, size))
        return ''.join(out)

    # -- zaznamek okoli stevilke SEQ
    def seq_with_bookmark(self, label, rid):
        n = self.ctx.num[rid]
        bid = self.ctx.new_bm_id()
        return ('<w:bookmarkStart w:id="%d" w:name="%s"/>%s<w:bookmarkEnd w:id="%d"/>'
                % (bid, self.ctx.bm[rid], field('SEQ %s \\* ARABIC' % label, n), bid))

    def para(self, inner, style=None, ppr_extra=''):
        ps = '<w:pStyle w:val="%s"/>' % style if style else ''
        ppr = '<w:pPr>%s%s</w:pPr>' % (ps, ppr_extra) if (ps or ppr_extra) else ''
        return '<w:p>%s%s</w:p>' % (ppr, inner)


# ---------------------------------------------------------------- slike
def image_size(path):
    with open(path, 'rb') as fh:
        d = fh.read()
    if d[:8] == b'\x89PNG\r\n\x1a\n':
        w, h = struct.unpack('>II', d[16:24])
        return w, h
    if d[:2] == b'\xff\xd8':
        i = 2
        while i < len(d):
            if d[i] != 0xFF:
                i += 1
                continue
            marker = d[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack('>HH', d[i + 5:i + 9])
                return w, h
            seglen = struct.unpack('>H', d[i + 2:i + 4])[0]
            i += 2 + seglen
    raise ValueError('Neznana oblika slike: ' + path)


def drawing(ctx, path, width_cm, descr):
    path = resolve_path(path)
    if path not in ctx.img_rels:
        idx = len(ctx.img_rels) + 1
        ext = os.path.splitext(path)[1].lower()
        ctx.img_rels[path] = ('rIdImg%d' % idx, 'image%d%s' % (idx, ext))
    rid, name = ctx.img_rels[path]
    pw, ph = image_size(path)
    width_cm = min(float(width_cm), TEXT_CM)
    w_emu = int(width_cm * 360000)
    h_emu = int(w_emu * ph / pw)
    max_h = int(17.0 * 360000)
    if h_emu > max_h:
        w_emu = int(w_emu * max_h / h_emu)
        h_emu = max_h
    ctx.docpr += 1
    return ('<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
            '<wp:extent cx="%d" cy="%d"/><wp:effectExtent l="0" t="0" r="0" b="0"/>'
            '<wp:docPr id="%d" name="Slika %d" descr="%s"/>'
            '<wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr>'
            '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            '<pic:pic><pic:nvPicPr><pic:cNvPr id="%d" name="%s"/><pic:cNvPicPr/></pic:nvPicPr>'
            '<pic:blipFill><a:blip r:embed="%s"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="%d" cy="%d"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
            '</a:graphicData></a:graphic></wp:inline></w:drawing></w:r>') % (
        w_emu, h_emu, ctx.docpr, ctx.docpr, _esc(descr, {'"': '&quot;'}), ctx.docpr, esc(name), rid, w_emu, h_emu)


# ---------------------------------------------------------------- tabele
def plain_text(s):
    s = re.sub(r'\$([^$]*)\$', r'\1', s)
    s = s.replace('**', '')
    s = re.sub(r'\{ref:[^}]+\}', '0', s)
    s = re.sub(r'\\[a-zA-Z]+', '', s).replace('{', '').replace('}', '').replace('_', '')
    return s


def col_widths(rows):
    ncol = len(rows[0])
    wts = []
    for j in range(ncol):
        cells = [plain_text(r[j]) for r in rows if j < len(r)]
        longest_word = max(len(w) for c in cells for w in (c.split() or ['']))
        maxlen = max(len(c) for c in cells)
        wts.append(max(longest_word + 2, min(maxlen, 34), 5))
    tot = float(sum(wts))
    w = [int(TEXT_W * x / tot) for x in wts]
    w[-1] += TEXT_W - sum(w)
    return w


def render_table(R, caption_attrs, rows):
    ctx = R.ctx
    rid = caption_attrs['id']
    cap = R.para(

        run('Tabela ') + R.seq_with_bookmark('Tabela', rid) + run(': ') + R.inline(caption_attrs['napis']),
        'Caption', '<w:keepNext/><w:spacing w:before="240" w:after="80"/>')
    ncol = len(rows[0])
    size = 20 if ncol <= 4 else (18 if ncol <= 6 else 16)
    widths = col_widths(rows)
    grid = ''.join('<w:gridCol w:w="%d"/>' % w for w in widths)
    # poravnava po stolpcih: dolgo besedilo levo, kratke vrednosti na sredino
    col_left = []
    for ci in range(ncol):
        body = [plain_text(r[ci]) for r in rows[1:] if ci < len(r)]
        longest = max([len(c) for c in body] or [0])
        wordy = ci == 0 and any(re.search(r'[^\W\d_]{3,}', c) for c in body)
        col_left.append((longest > 22 and (ncol < 4 or ci == 0)) or wordy)
    trs = []
    for ri, r in enumerate(rows):
        r = r + [''] * (ncol - len(r))
        tcs = []
        for ci, cell in enumerate(r):
            hdr = ri == 0
            txt_len = len(plain_text(cell))
            jc = 'center' if (hdr or not col_left[ci]) else 'left'
            shade = '<w:shd w:val="clear" w:color="auto" w:fill="D9E2F3"/>' if hdr else ''
            p = ('<w:p><w:pPr><w:keepNext/><w:spacing w:before="40" w:after="40" w:line="240" w:lineRule="auto"/>'
                 '<w:jc w:val="%s"/></w:pPr>%s</w:p>') % (jc, R.inline(cell, bold=hdr, size=size))
            if ri == len(rows) - 1:
                p = p.replace('<w:keepNext/>', '', 1)
            tcs.append('<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa"/>%s<w:vAlign w:val="center"/></w:tcPr>%s</w:tc>'
                       % (widths[ci], shade, p))
        trpr = '<w:trPr><w:cantSplit/>%s</w:trPr>' % ('<w:tblHeader/>' if ri == 0 else '')
        trs.append('<w:tr>%s%s</w:tr>' % (trpr, ''.join(tcs)))
    tbl = ('<w:tbl><w:tblPr><w:tblStyle w:val="TableGrid"/><w:tblW w:w="%d" w:type="dxa"/><w:jc w:val="center"/>'
           '<w:tblBorders>'
           '<w:top w:val="single" w:sz="6" w:space="0" w:color="000000"/>'
           '<w:left w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
           '<w:bottom w:val="single" w:sz="6" w:space="0" w:color="000000"/>'
           '<w:right w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
           '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
           '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
           '</w:tblBorders><w:tblLayout w:type="fixed"/>'
           '<w:tblCellMar><w:left w:w="70" w:type="dxa"/><w:right w:w="70" w:type="dxa"/></w:tblCellMar>'
           '<w:tblLook w:val="04A0" w:firstRow="1" w:lastRow="0" w:firstColumn="0" w:lastColumn="0" w:noHBand="0" w:noVBand="1"/>'
           '</w:tblPr><w:tblGrid>%s</w:tblGrid>%s</w:tbl>') % (TEXT_W, grid, ''.join(trs))
    spacer = '<w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="120" w:lineRule="exact"/></w:pPr></w:p>'
    return cap + tbl + spacer


def render_figure(R, a):
    ctx = R.ctx
    rid = a['id']
    descr = plain_text(a['napis'])
    pic = R.para(drawing(ctx, a['path'], a['sirina'], descr), None,
                 '<w:keepNext/><w:keepLines/><w:spacing w:before="200" w:after="60" w:line="240" w:lineRule="auto"/>'
                 '<w:jc w:val="center"/>')
    cap = R.para(run('Slika ') + R.seq_with_bookmark('Slika', rid) + run(': ') + R.inline(a['napis']),
                 'Caption', '<w:spacing w:before="60" w:after="240"/>')
    return pic + cap


def render_figure_pair(R, a1, a2):
    """Dve sliki ena ob drugi (atribut par="1" pri prvi sliki): tabela brez robov, v zgornji vrstici sliki,
    v spodnji napisa s poljem SEQ in zaznamkom kot pri samostojni sliki."""
    ctx = R.ctx
    half = TEXT_W // 2
    pics, caps = [], []
    for a in (a1, a2):
        w = min(float(a['sirina']), round(TEXT_CM * 0.475, 2))
        pic_ppr = ('<w:keepNext/><w:keepLines/><w:spacing w:before="200" w:after="60" w:line="240" w:lineRule="auto"/>'
                   '<w:jc w:val="center"/>')
        pics.append('<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa"/><w:vAlign w:val="bottom"/></w:tcPr>%s</w:tc>' % (
            half, R.para(drawing(ctx, a['path'], w, plain_text(a['napis'])), None, pic_ppr)))
        cap = R.para(run('Slika ') + R.seq_with_bookmark('Slika', a['id']) + run(': ') + R.inline(a['napis']),
                     'Caption', '<w:spacing w:before="60" w:after="240"/>')
        caps.append('<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa"/><w:vAlign w:val="top"/></w:tcPr>%s</w:tc>' % (half, cap))
    return ('<w:tbl><w:tblPr><w:tblW w:w="%d" w:type="dxa"/><w:jc w:val="center"/><w:tblLayout w:type="fixed"/>'
            '<w:tblCellMar><w:left w:w="60" w:type="dxa"/><w:right w:w="60" w:type="dxa"/></w:tblCellMar>'
            '<w:tblLook w:val="0000" w:firstRow="0" w:lastRow="0" w:firstColumn="0" w:lastColumn="0" w:noHBand="1" w:noVBand="1"/>'
            '</w:tblPr><w:tblGrid><w:gridCol w:w="%d"/><w:gridCol w:w="%d"/></w:tblGrid>'
            '<w:tr><w:trPr><w:cantSplit/></w:trPr>%s</w:tr><w:tr><w:trPr><w:cantSplit/></w:trPr>%s</w:tr></w:tbl>'
            '<w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="120" w:lineRule="exact"/></w:pPr></w:p>'
            % (TEXT_W, half, half, ''.join(pics), ''.join(caps)))


def render_equation(R, a, next_is_para):
    rid = a['id']
    body = latex_to_omml_body(a['latex'])
    omp = ('<m:oMathPara><m:oMathParaPr><m:jc m:val="center"/></m:oMathParaPr><m:oMath>%s</m:oMath></m:oMathPara>'
           % body)
    cell_ppr = '<w:spacing w:before="120" w:after="120" w:line="240" w:lineRule="auto"/>'
    c1, c2, c3 = 800, TEXT_W - 1600, 800
    num_runs = run('(') + R.seq_with_bookmark('Enacba', rid) + run(')')
    tbl = ('<w:tbl><w:tblPr><w:tblW w:w="%d" w:type="dxa"/><w:jc w:val="center"/><w:tblLayout w:type="fixed"/>'
           '<w:tblCellMar><w:left w:w="0" w:type="dxa"/><w:right w:w="0" w:type="dxa"/></w:tblCellMar>'
           '<w:tblLook w:val="0000" w:firstRow="0" w:lastRow="0" w:firstColumn="0" w:lastColumn="0" w:noHBand="1" w:noVBand="1"/>'
           '</w:tblPr><w:tblGrid><w:gridCol w:w="%d"/><w:gridCol w:w="%d"/><w:gridCol w:w="%d"/></w:tblGrid>'
           '<w:tr><w:trPr><w:cantSplit/></w:trPr>'
           '<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa"/><w:vAlign w:val="center"/></w:tcPr>'
           '<w:p><w:pPr>%s</w:pPr></w:p></w:tc>'
           '<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa"/><w:vAlign w:val="center"/></w:tcPr>'
           '<w:p><w:pPr><w:keepNext/>%s<w:jc w:val="center"/></w:pPr>%s</w:p></w:tc>'
           '<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa"/><w:vAlign w:val="center"/></w:tcPr>'
           '<w:p><w:pPr>%s<w:jc w:val="right"/></w:pPr>%s</w:p></w:tc>'
           '</w:tr></w:tbl>') % (TEXT_W, c1, c2, c3, c1, cell_ppr, c2, cell_ppr, omp, c3, cell_ppr, num_runs)
    if next_is_para:
        return tbl
    return tbl + '<w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="120" w:lineRule="exact"/></w:pPr></w:p>'


# ---------------------------------------------------------------- naslovna in kazalo
def title_page():
    def p(text, size, bold=False, before=0, after=0, color=None, style=None):
        rp = '<w:rPr>%s%s<w:sz w:val="%d"/><w:szCs w:val="%d"/></w:rPr>' % (
            '<w:b/>' if bold else '', '<w:color w:val="%s"/>' % color if color else '', size, size)
        ppr = '<w:pPr>%s<w:spacing w:before="%d" w:after="%d"/><w:jc w:val="center"/></w:pPr>' % (
            '<w:pStyle w:val="%s"/>' % style if style else '', before, after)
        return '<w:p>%s<w:r>%s<w:t xml:space="preserve">%s</w:t></w:r></w:p>' % (ppr, rp, esc(text))

    cfg = CFG
    out = []
    ust = [str(x) for x in (cfg.get('ustanova') or [])]
    for i, line in enumerate(ust):
        if i == 0:
            out.append(p(line, 36, True, 0, 60, '1F3864'))
        else:
            out.append(p(line, 28, False, 0, 0, '1F3864'))
    out.append('<w:p><w:pPr><w:pBdr><w:bottom w:val="single" w:sz="12" w:space="1" w:color="1F3864"/></w:pBdr>'
               '<w:spacing w:before="120" w:after="0"/></w:pPr></w:p>')
    if cfg.get('predmet'):
        out.append(p(str(cfg['predmet']), 32, False, 2200, 240))
    out.append(p(str(cfg.get('naslov') or ''), 52, True, 240, 240, '1F3864', 'Title'))
    if cfg.get('podnaslov'):
        out.append(p(str(cfg['podnaslov']), 24, False, 0, 0))
    avt = [str(a) for a in (cfg.get('avtorji') or [])]
    if avt:
        label = 'Avtor:' if len(avt) == 1 else ('Avtorja:' if len(avt) == 2 else 'Avtorji:')
        out.append(p(label, 24, False, 2600, 0))
        for i, a in enumerate(avt):
            out.append(p(a, 28, True, 60 if i == 0 else 0, 0))
    mentorji = cfg.get('mentor')
    if isinstance(mentorji, dict):
        mentorji = [mentorji]
    for m in (mentorji or []):
        if m and m.get('ime'):
            out.append(p('%s:' % (m.get('oznaka') or 'Mentor'), 24, False, 360, 0))
            out.append(p(str(m['ime']), 28, True, 60, 0))
    if cfg.get('kraj_datum'):
        out.append(p(str(cfg['kraj_datum']), 24, False, 1400, 0))
    return ''.join(out)


def page_break():
    return '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'


def toc(headings, pages):
    """headings: [(level, text, bookmark)]; pages: dict bookmark->str"""
    out = ['<w:p><w:pPr><w:pStyle w:val="TOCHeading"/><w:pageBreakBefore/></w:pPr><w:r><w:t>Kazalo vsebine</w:t></w:r></w:p>']
    n = len(headings)
    for idx, (lvl, text, bm) in enumerate(headings):
        pg = pages.get(bm, '')
        inner = ''
        if idx == 0:
            inner += ('<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
                      '<w:r><w:instrText xml:space="preserve"> TOC \\o "1-3" \\h \\z \\u </w:instrText></w:r>'
                      '<w:r><w:fldChar w:fldCharType="separate"/></w:r>')
        inner += ('<w:hyperlink w:anchor="%s" w:history="1">'
                  '<w:r><w:t xml:space="preserve">%s</w:t></w:r><w:r><w:tab/></w:r>'
                  '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
                  '<w:r><w:instrText xml:space="preserve"> PAGEREF %s \\h </w:instrText></w:r>'
                  '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
                  '<w:r><w:t>%s</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>'
                  '</w:hyperlink>') % (bm, esc(text), bm, esc(str(pg)))
        out.append('<w:p><w:pPr><w:pStyle w:val="TOC%d"/></w:pPr>%s</w:p>' % (lvl, inner))
    out.append('<w:p><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>')
    return ''.join(out)


# ---------------------------------------------------------------- sestava dokumenta
NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
      'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" '
      'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"')


def build_body(blocks, ctx, pages):
    R = Renderer(ctx)
    # kazalo potrebuje seznam naslovov vnaprej
    headings = []
    hcount = 0
    # deli[]: del se zacne pred prvo (v osnutkih prisotno) vajo, ki ji pripada
    parts = [(str(p['naslov']), [int(x) for x in (p.get('vaje') or [])]) for p in (CFG.get('deli') or [])]
    part_for = {}   # st vaje -> indeks dela
    for pi, (_, vs) in enumerate(parts):
        for v in vs:
            part_for.setdefault(v, pi)
    emitted = set()
    new_page_per_vaja = (CFG.get('oblika') or {}).get('nova_stran_na_vajo', True) is not False

    def part_before(b):
        """Naslov dela, ki se zacne pred tem blokom (ali None)."""
        if b[0] == 'h' and b[1] == 2 and len(b) > 3 and b[3] in part_for:
            pi = part_for[b[3]]
            if pi not in emitted:
                emitted.add(pi)
                return parts[pi][0]
        return None

    # naslovi: deli (nivo 1), vaje (2), podpoglavja (3)
    seq = []
    for b in blocks:
        if b[0] == 'h':
            ptitle = part_before(b)
            if ptitle:
                seq.append((1, ptitle))
            if b[1] in (2, 3):
                seq.append((b[1], b[2]))
    emitted.clear()
    for lvl, text in seq:
        hcount += 1
        headings.append((lvl, text, '_Toc%d' % (700000 + hcount)))
    hq = list(headings)

    body = [title_page(), toc(headings, pages), ]

    def heading(lvl, text, page_break_before):
        lvl_, txt, bm = hq.pop(0)
        assert lvl_ == lvl and txt == text, (lvl_, lvl, txt, text)
        bid = ctx.new_bm_id()
        ppr = '<w:pageBreakBefore/>' if page_break_before else ''
        return ('<w:p><w:pPr><w:pStyle w:val="Heading%d"/>%s</w:pPr>'
                '<w:bookmarkStart w:id="%d" w:name="%s"/>%s<w:bookmarkEnd w:id="%d"/></w:p>'
                % (lvl, ppr, bid, bm, R.inline(text), bid))

    first_after_part = False
    skip_next = False
    # kazalo se konca z odstavkom polja; Del I se zacne na novi strani
    for idx, b in enumerate(blocks):
        k = b[0]
        if k == 'h':
            lvl, text = b[1], b[2]
            ptitle = part_before(b)
            if lvl == 2 and ptitle:
                body.append(heading(1, ptitle, True))
                body.append(heading(2, text, False))
            elif lvl == 2:
                body.append(heading(2, text, new_page_per_vaja))
            elif lvl == 3:
                body.append(heading(3, text, False))
            else:
                body.append('<w:p><w:pPr><w:pStyle w:val="Heading4"/></w:pPr>%s</w:p>' % R.inline(text))
        elif k == 'p':
            body.append('<w:p>%s</w:p>' % R.inline(b[1]))
        elif k == 'fig':
            if skip_next:
                skip_next = False
                continue
            if b[1].get('par') == '1' and idx + 1 < len(blocks) and blocks[idx + 1][0] == 'fig':
                body.append(render_figure_pair(R, b[1], blocks[idx + 1][1]))
                skip_next = True
            else:
                body.append(render_figure(R, b[1]))
        elif k == 'tab':
            body.append(render_table(R, b[1], b[2]))
        elif k == 'eq':
            nxt = blocks[idx + 1][0] if idx + 1 < len(blocks) else None
            body.append(render_equation(R, b[1], nxt == 'p'))
    return ''.join(body), headings, R


def sect_pr():
    m = (11906 - TEXT_W) // 2
    return ('<w:sectPr><w:footerReference w:type="default" r:id="rIdFooter1"/>'
            '<w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="%d" w:right="%d" w:bottom="%d" w:left="%d" w:header="708" w:footer="708" w:gutter="0"/>'
            '<w:titlePg/></w:sectPr>') % (m, m, m, m)


def styles_xml():
    """STYLES z oblika.pisava / velikost in sirino besedila iz PROJEKT.yaml."""
    ob = CFG.get('oblika') or {}
    font = str(ob.get('pisava', 'Calibri'))
    size = int(round(float(ob.get('velikost', 11)) * 2))
    s = STYLES.replace('w:ascii="Calibri" w:hAnsi="Calibri" w:eastAsia="Calibri" w:cs="Calibri"',
                       'w:ascii="%s" w:hAnsi="%s" w:eastAsia="%s" w:cs="%s"' % ((font,) * 4))
    s = s.replace('<w:sz w:val="22"/><w:szCs w:val="22"/><w:lang', '<w:sz w:val="%d"/><w:szCs w:val="%d"/><w:lang' % (size, size))
    s = s.replace('w:pos="9062"', 'w:pos="%d"' % (TEXT_W - 10))
    s = s.replace('<w:tab w:val="center" w:pos="4536"/><w:tab w:val="right" w:pos="9072"/>',
                  '<w:tab w:val="center" w:pos="%d"/><w:tab w:val="right" w:pos="%d"/>' % (TEXT_W // 2, TEXT_W))
    return s


def core_xml():
    avt = ', '.join(str(a) for a in (CFG.get('avtorji') or []))
    title = str(CFG.get('naslov') or '')
    if CFG.get('predmet'):
        title += ' – ' + str(CFG['predmet'])
    when = str((CFG.get('oblika') or {}).get('datum_iso') or time.strftime('%Y-%m-%dT08:00:00Z', time.gmtime()))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            '<dc:title>%s</dc:title><dc:creator>%s</dc:creator><dc:language>sl-SI</dc:language>'
            '<dcterms:created xsi:type="dcterms:W3CDTF">%s</dcterms:created>'
            '<dcterms:modified xsi:type="dcterms:W3CDTF">%s</dcterms:modified>'
            '</cp:coreProperties>') % (esc(title), esc(avt), when, when)


STYLES = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:docDefaults>
<w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:eastAsia="Calibri" w:cs="Calibri"/><w:sz w:val="22"/><w:szCs w:val="22"/><w:lang w:val="sl-SI" w:eastAsia="sl-SI" w:bidi="ar-SA"/></w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault>
</w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/><w:pPr><w:jc w:val="both"/></w:pPr></w:style>
<w:style w:type="character" w:default="1" w:styleId="DefaultParagraphFont"><w:name w:val="Default Paragraph Font"/><w:uiPriority w:val="1"/><w:semiHidden/></w:style>
<w:style w:type="table" w:default="1" w:styleId="TableNormal"><w:name w:val="Normal Table"/><w:uiPriority w:val="99"/><w:semiHidden/><w:tblPr><w:tblInd w:w="0" w:type="dxa"/><w:tblCellMar><w:top w:w="0" w:type="dxa"/><w:left w:w="108" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/><w:right w:w="108" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style>
<w:style w:type="numbering" w:default="1" w:styleId="NoList"><w:name w:val="No List"/><w:uiPriority w:val="99"/><w:semiHidden/></w:style>
<w:style w:type="table" w:styleId="TableGrid"><w:name w:val="Table Grid"/><w:basedOn w:val="TableNormal"/><w:uiPriority w:val="39"/><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr><w:tblPr><w:tblBorders><w:top w:val="single" w:sz="4" w:space="0" w:color="000000"/><w:left w:val="single" w:sz="4" w:space="0" w:color="000000"/><w:bottom w:val="single" w:sz="4" w:space="0" w:color="000000"/><w:right w:val="single" w:sz="4" w:space="0" w:color="000000"/><w:insideH w:val="single" w:sz="4" w:space="0" w:color="000000"/><w:insideV w:val="single" w:sz="4" w:space="0" w:color="000000"/></w:tblBorders></w:tblPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:uiPriority w:val="9"/><w:qFormat/><w:pPr><w:keepNext/><w:keepLines/><w:spacing w:before="240" w:after="240"/><w:jc w:val="left"/><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:bCs/><w:color w:val="1F3864"/><w:sz w:val="36"/><w:szCs w:val="36"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:uiPriority w:val="9"/><w:qFormat/><w:pPr><w:keepNext/><w:keepLines/><w:spacing w:before="240" w:after="160"/><w:jc w:val="left"/><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/><w:bCs/><w:color w:val="1F3864"/><w:sz w:val="30"/><w:szCs w:val="30"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading3"><w:name w:val="heading 3"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:uiPriority w:val="9"/><w:qFormat/><w:pPr><w:keepNext/><w:keepLines/><w:spacing w:before="240" w:after="100"/><w:jc w:val="left"/><w:outlineLvl w:val="2"/></w:pPr><w:rPr><w:b/><w:bCs/><w:color w:val="2F5496"/><w:sz w:val="26"/><w:szCs w:val="26"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading4"><w:name w:val="heading 4"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:uiPriority w:val="9"/><w:qFormat/><w:pPr><w:keepNext/><w:keepLines/><w:spacing w:before="200" w:after="80"/><w:jc w:val="left"/><w:outlineLvl w:val="3"/></w:pPr><w:rPr><w:b/><w:bCs/><w:i/><w:iCs/><w:sz w:val="23"/><w:szCs w:val="23"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:uiPriority w:val="10"/><w:qFormat/><w:pPr><w:jc w:val="center"/></w:pPr></w:style>
<w:style w:type="paragraph" w:styleId="Caption"><w:name w:val="caption"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:uiPriority w:val="35"/><w:qFormat/><w:pPr><w:spacing w:before="60" w:after="200" w:line="240" w:lineRule="auto"/><w:jc w:val="center"/></w:pPr><w:rPr><w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="TOCHeading"><w:name w:val="TOC Heading"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:uiPriority w:val="39"/><w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="0" w:after="240"/><w:jc w:val="left"/></w:pPr><w:rPr><w:b/><w:bCs/><w:color w:val="1F3864"/><w:sz w:val="36"/><w:szCs w:val="36"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="TOC1"><w:name w:val="toc 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:autoRedefine/><w:uiPriority w:val="39"/><w:pPr><w:tabs><w:tab w:val="right" w:leader="dot" w:pos="9062"/></w:tabs><w:spacing w:before="160" w:after="60"/><w:jc w:val="left"/></w:pPr><w:rPr><w:b/><w:bCs/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="TOC2"><w:name w:val="toc 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:autoRedefine/><w:uiPriority w:val="39"/><w:pPr><w:tabs><w:tab w:val="right" w:leader="dot" w:pos="9062"/></w:tabs><w:spacing w:before="60" w:after="40"/><w:ind w:left="220"/><w:jc w:val="left"/></w:pPr></w:style>
<w:style w:type="paragraph" w:styleId="TOC3"><w:name w:val="toc 3"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:autoRedefine/><w:uiPriority w:val="39"/><w:pPr><w:tabs><w:tab w:val="right" w:leader="dot" w:pos="9062"/></w:tabs><w:spacing w:before="0" w:after="20" w:line="240" w:lineRule="auto"/><w:ind w:left="440"/><w:jc w:val="left"/></w:pPr><w:rPr><w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr></w:style>
<w:style w:type="character" w:styleId="Hyperlink"><w:name w:val="Hyperlink"/><w:uiPriority w:val="99"/><w:unhideWhenUsed/></w:style>
<w:style w:type="paragraph" w:styleId="Footer"><w:name w:val="footer"/><w:basedOn w:val="Normal"/><w:uiPriority w:val="99"/><w:pPr><w:tabs><w:tab w:val="center" w:pos="4536"/><w:tab w:val="right" w:pos="9072"/></w:tabs><w:spacing w:after="0" w:line="240" w:lineRule="auto"/><w:jc w:val="center"/></w:pPr></w:style>
</w:styles>'''

SETTINGS = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">
<w:zoom w:percent="100"/>
<w:defaultTabStop w:val="708"/>
<w:characterSpacingControl w:val="doNotCompress"/>
<w:updateFields w:val="true"/>
<w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat>
<m:mathPr><m:mathFont m:val="Cambria Math"/><m:brkBin m:val="before"/><m:brkBinSub m:val="--"/><m:smallFrac m:val="0"/><m:dispDef/><m:lMargin m:val="0"/><m:rMargin m:val="0"/><m:defJc m:val="centerGroup"/><m:wrapIndent m:val="1440"/><m:intLim m:val="subSup"/><m:naryLim m:val="undOvr"/></m:mathPr>
<w:themeFontLang w:val="sl-SI"/>
<w:decimalSymbol w:val=","/>
<w:listSeparator w:val=";"/>
</w:settings>'''

FOOTER = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
          '<w:p><w:pPr><w:pStyle w:val="Footer"/><w:jc w:val="center"/></w:pPr>'
          '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
          '<w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
          '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
          '<w:r><w:t>2</w:t></w:r>'
          '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p></w:ftr>')

APP = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
       '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
       '<Application>Microsoft Office Word</Application></Properties>')

ROOT_RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
             '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
             '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
             '</Relationships>')




# ---------------------------------------------------------------- projekt, gradnja
def load_project(path):
    path = os.path.abspath(path)
    cfg = miniyaml.load_file(path) or {}
    return cfg, os.path.dirname(path)


def draft_list(cfg, root, osnutki_dir=None, subset=None):
    """[(st_vaje, pot osnutka)] po vrstnem redu iz PROJEKT.yaml/vaje (ali po imenih vajaN.md)."""
    od = osnutki_dir or os.path.join(root, cfg.get('osnutki') or 'osnutki')
    if not os.path.isabs(od):
        od = os.path.join(root, od)
    sts = [int(v['st']) for v in (cfg.get('vaje') or [])]
    if not sts:
        found = []
        if os.path.isdir(od):
            for fn in os.listdir(od):
                m = re.fullmatch(r'vaja(\d+)\.md', fn)
                if m:
                    found.append(int(m.group(1)))
        sts = sorted(found)
    if subset:
        sts = [s for s in sts if s in subset]
    return [(s, os.path.join(od, 'vaja%d.md' % s)) for s in sts]


def values_path(cfg, root):
    return os.path.join(root, cfg.get('vrednosti') or 'zapiski/vrednosti.yaml')


def ref_order_problems(blocks):
    """Vrstni red prvih sklicev: sklic naj bo pred objektom ali tik za njim."""
    order = {}
    first_ref = {}
    for idx, b in enumerate(blocks):
        texts = []
        if b[0] == 'p':
            texts = [b[1]]
        elif b[0] in ('fig', 'tab'):
            texts = [b[1]['napis']]
            if b[0] == 'tab':
                texts += [c for r in b[2] for c in r]
        for t in texts:
            for rid in re.findall(r'\{ref:([^}]+)\}', t):
                own = b[0] in ('fig', 'tab') and b[1]['id'] == rid
                if not own:
                    first_ref.setdefault(rid, idx)
        if b[0] in ('fig', 'tab', 'eq'):
            order[b[1]['id']] = idx
    out = []
    for rid, tidx in order.items():
        if rid not in first_ref:
            out.append('PROBLEM: nikoli ne sklicano: %s' % rid)
        elif first_ref[rid] > tidx + 2:
            out.append('PROBLEM: prvi sklic prepozno: %s (cilj blok %d, sklic blok %d)' % (rid, tidx, first_ref[rid]))
        elif first_ref[rid] > tidx:
            out.append('OPOMBA: prvi sklic tik za ciljem: %s (cilj blok %d, sklic blok %d)' % (rid, tidx, first_ref[rid]))
    return out


def build(cfg, root, osnutki_dir=None, izhod=None, subset=None, pages_file=None, quiet=False):
    configure(cfg, root)
    vals = load_values(values_path(cfg, root))
    drafts = draft_list(cfg, root, osnutki_dir, subset)
    if not drafts:
        raise SystemExit('Ni osnutkov za gradnjo (preveri PROJEKT.yaml/vaje in imenik osnutkov).')
    for st, p in drafts:
        if not os.path.exists(p):
            raise SystemExit('Manjka osnutek vaje %d: %s' % (st, p))
    blocks = load_blocks(drafts, vals)
    ctx = Ctx(blocks)
    out_path = izhod or cfg.get('izhod') or 'izhod/porocilo.docx'
    if not os.path.isabs(out_path):
        out_path = os.path.join(root, out_path)
    pages = {}
    pf = pages_file or os.path.join(os.path.dirname(out_path), 'strani.json')
    if os.path.exists(pf):
        try:
            with open(pf, encoding='utf-8') as fh:
                pages = json.load(fh)
        except Exception:
            pages = {}
    body, headings, R = build_body(blocks, ctx, pages)
    document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document %s><w:body>%s%s</w:body></w:document>'
                % (NS, body, sect_pr()))

    rels = ['<Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>',
            '<Relationship Id="rIdSettings" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>',
            '<Relationship Id="rIdFooter1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>']
    for path, (rid, name) in ctx.img_rels.items():
        rels.append('<Relationship Id="%s" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/%s"/>' % (rid, name))
    doc_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s</Relationships>'
                % ''.join(rels))
    content_types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                     '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                     '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                     '<Default Extension="xml" ContentType="application/xml"/>'
                     '<Default Extension="jpg" ContentType="image/jpeg"/>'
                     '<Default Extension="jpeg" ContentType="image/jpeg"/>'
                     '<Default Extension="png" ContentType="image/png"/>'
                     '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                     '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
                     '<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>'
                     '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
                     '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
                     '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
                     '</Types>')

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with zipfile.ZipFile(out_path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', content_types)
        z.writestr('_rels/.rels', ROOT_RELS)
        z.writestr('word/document.xml', document)
        z.writestr('word/_rels/document.xml.rels', doc_rels)
        z.writestr('word/styles.xml', styles_xml())
        z.writestr('word/settings.xml', SETTINGS)
        z.writestr('word/footer1.xml', FOOTER)
        z.writestr('docProps/core.xml', core_xml())
        z.writestr('docProps/app.xml', APP)
        for path, (rid, name) in ctx.img_rels.items():
            with open(path, 'rb') as fh:
                z.writestr('word/media/' + name, fh.read())

    with open(os.path.join(os.path.dirname(out_path), 'build_headings.json'), 'w', encoding='utf-8') as fh:
        json.dump(headings, fh, ensure_ascii=False)
    problems = ref_order_problems(blocks)
    print('OK', out_path)
    print('slike', ctx.counts['fig'], 'tabele', ctx.counts['tab'], 'enacbe', ctx.counts['eq'],
          'slikovne datoteke', len(ctx.img_rels))
    if not quiet:
        for p in problems:
            print(p)
    return {'out': out_path, 'counts': dict(ctx.counts), 'images': len(ctx.img_rels), 'problems': problems}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description='Zgradi .docx iz osnutkov (PROJEKT.yaml)')
    ap.add_argument('--projekt', required=True, help='pot do PROJEKT.yaml')
    ap.add_argument('--vaje', help='podmnozica vaj, npr. 1,2')
    ap.add_argument('--osnutki', help='imenik osnutkov (privzeto iz PROJEKT.yaml)')
    ap.add_argument('--izhod', help='pot izhodnega .docx')
    ap.add_argument('--strani', help='JSON: zaznamek kazala -> stevilka strani')
    ap.add_argument('--tiho', action='store_true', help='brez opozoril o vrstnem redu sklicev')
    a = ap.parse_args(argv)
    cfg, root = load_project(a.projekt)
    subset = [int(x) for x in a.vaje.split(',')] if a.vaje else None
    build(cfg, root, a.osnutki, a.izhod, subset, a.strani, a.tiho)


if __name__ == '__main__':
    main()
