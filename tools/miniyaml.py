#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Majhen razclenjevalnik podmnozice YAML (samo standardna knjiznica; PyYAML ni vedno na voljo).

Podprto:
  - slovarji (`kljuc: vrednost`) in seznami (`- vrednost`) z zamikom (presledki),
  - tokovni zapis v eni vrstici: `[a, b, 1]` in `{k: v, k2: v2}` (gnezdeno tudi),
  - skalarji: "niz" / 'niz' / goli niz / cela in decimalna stevila / null / ~ / true / false,
  - komentarji `# ...` (zunaj narekovajev) in prazne vrstice,
  - `- k: v` (element seznama kot slovar), nadaljevanje slovarja v naslednjih vrstikah z zamikom.
Ni podprto: sidra, oznake, vecvrsticni nizi (| >), kompleksni kljuci.

Uporaba:  from miniyaml import load, load_file, dump_simple
"""
import re

_NUM = re.compile(r'^[-+]?\d+$')
_FLT = re.compile(r'^[-+]?(\d+\.\d*|\.\d+|\d+)([eE][-+]?\d+)?$')


def _strip_comment(s):
    out = []
    q = None
    for i, c in enumerate(s):
        if q:
            out.append(c)
            if c == q:
                q = None
            continue
        if c in '"\'':
            q = c
            out.append(c)
            continue
        if c == '#' and (i == 0 or s[i - 1] in ' \t'):
            break
        out.append(c)
    return ''.join(out).rstrip()


def _scalar(tok):
    t = tok.strip()
    if t == '' or t in ('null', '~', 'Null', 'NULL'):
        return None
    if t in ('true', 'True', 'TRUE'):
        return True
    if t in ('false', 'False', 'FALSE'):
        return False
    if len(t) >= 2 and t[0] == '"' and t[-1] == '"':
        return t[1:-1].replace('\\"', '"').replace('\\\\', '\\').replace('\\n', '\n')
    if len(t) >= 2 and t[0] == "'" and t[-1] == "'":
        return t[1:-1].replace("''", "'")
    if _NUM.match(t):
        return int(t)
    if _FLT.match(t):
        return float(t)
    return t


def _split_top(s, sep=','):
    parts, depth, q, cur = [], 0, None, []
    for c in s:
        if q:
            cur.append(c)
            if c == q:
                q = None
            continue
        if c in '"\'':
            q = c
            cur.append(c)
            continue
        if c in '[{':
            depth += 1
        elif c in ']}':
            depth -= 1
        if c == sep and depth == 0:
            parts.append(''.join(cur))
            cur = []
        else:
            cur.append(c)
    if ''.join(cur).strip() != '' or parts:
        parts.append(''.join(cur))
    return parts


def _find_colon(s):
    """Indeks prvega `:` zunaj narekovajev/oklepajev, za katerim je presledek ali konec."""
    q = None
    depth = 0
    for i, c in enumerate(s):
        if q:
            if c == q:
                q = None
            continue
        if c in '"\'':
            q = c
            continue
        if c in '[{':
            depth += 1
        elif c in ']}':
            depth -= 1
        elif c == ':' and depth == 0 and (i + 1 == len(s) or s[i + 1] in ' \t'):
            return i
    return -1


def _value(s):
    s = s.strip()
    if s.startswith('[') and s.endswith(']'):
        return [_value(p) for p in _split_top(s[1:-1])]
    if s.startswith('{') and s.endswith('}'):
        d = {}
        for p in _split_top(s[1:-1]):
            ci = _find_colon(p.strip())
            if ci < 0:
                raise ValueError('YAML: manjka dvopicje v {...}: ' + p)
            p = p.strip()
            d[_scalar(p[:ci])] = _value(p[ci + 1:])
        return d
    return _scalar(s)


def load(text):
    lines = []
    for raw in text.split('\n'):
        if '\t' in raw[:len(raw) - len(raw.lstrip())]:
            raise ValueError('YAML: tabulator v zamiku')
        s = _strip_comment(raw)
        if s.strip() == '':
            continue
        lines.append((len(s) - len(s.lstrip(' ')), s.strip()))
    if not lines:
        return {}
    if len(lines) == 1 and lines[0][1][0] in '[{' and _find_colon(lines[0][1]) < 0 or (
            len(lines) == 1 and lines[0][1] in ('{}', '[]')):
        return _value(lines[0][1])
    val, pos = _block(lines, 0, lines[0][0])
    if pos != len(lines):
        raise ValueError('YAML: nepricakovan zamik pri: ' + lines[pos][1])
    return val


def _block(lines, pos, indent):
    if lines[pos][1].startswith('- ') or lines[pos][1] == '-':
        return _list(lines, pos, indent)
    return _map(lines, pos, indent)


def _map(lines, pos, indent):
    d = {}
    while pos < len(lines):
        ind, s = lines[pos]
        if ind < indent:
            break
        if ind > indent:
            raise ValueError('YAML: nepricakovan zamik pri: ' + s)
        if s.startswith('- '):
            break
        ci = _find_colon(s)
        if ci < 0:
            raise ValueError('YAML: pricakovano `kljuc: vrednost` pri: ' + s)
        key = _scalar(s[:ci])
        rest = s[ci + 1:].strip()
        pos += 1
        if rest != '':
            d[key] = _value(rest)
        elif pos < len(lines) and (lines[pos][0] > indent or
                                   (lines[pos][0] == indent and lines[pos][1].startswith('- '))):
            d[key], pos = _block(lines, pos, lines[pos][0])
        else:
            d[key] = None
    return d, pos


def _list(lines, pos, indent):
    out = []
    while pos < len(lines):
        ind, s = lines[pos]
        if ind != indent or not (s.startswith('- ') or s == '-'):
            break
        rest = s[1:].strip()
        if rest == '':
            pos += 1
            if pos < len(lines) and lines[pos][0] > indent:
                v, pos = _block(lines, pos, lines[pos][0])
            else:
                v = None
            out.append(v)
            continue
        ci = _find_colon(rest)
        if ci > 0 and not rest.startswith(('[', '{', '"', "'")):
            # element seznama je slovar: `- k: v` + nadaljevanje z zamikom
            sub_indent = indent + 2
            new = [(sub_indent, rest)]
            j = pos + 1
            while j < len(lines) and lines[j][0] >= sub_indent:
                new.append(lines[j])
                j += 1
            v, p2 = _map(new, 0, sub_indent)
            if p2 != len(new):
                raise ValueError('YAML: nepricakovan zamik v elementu seznama pri: ' + new[p2][1])
            out.append(v)
            pos = j
        else:
            out.append(_value(rest))
            pos += 1
    return out, pos


def load_file(path):
    with open(path, encoding='utf-8') as fh:
        return load(fh.read())


# ---------------------------------------------------------------- izpis (za skelet in vrednosti)
def _fmt_scalar(v):
    if v is None:
        return 'null'
    if v is True:
        return 'true'
    if v is False:
        return 'false'
    if isinstance(v, (int, float)):
        return repr(v)
    s = str(v)
    if s == '' or re.search(r'[:#\[\]{},"\'&*!|>%@`]', s) or s != s.strip() or s.lower() in (
            'null', 'true', 'false', '~') or _NUM.match(s) or _FLT.match(s) or s.startswith('- '):
        return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'
    return s


def _fmt_flow(v):
    if isinstance(v, list):
        return '[' + ', '.join(_fmt_flow(x) for x in v) + ']'
    if isinstance(v, dict):
        return '{' + ', '.join('%s: %s' % (k, _fmt_flow(x)) for k, x in v.items()) + '}'
    return _fmt_scalar(v)


def dump_simple(d, indent=0):
    """Izpis slovarja: skalarji, tokovni seznami/slovarji; seznami slovarjev kot `- {..}`."""
    pad = ' ' * indent
    out = []
    for k, v in d.items():
        if isinstance(v, dict) and v and any(isinstance(x, (dict, list)) for x in v.values()):
            out.append('%s%s:' % (pad, k))
            out.append(dump_simple(v, indent + 2))
        elif isinstance(v, list) and v and any(isinstance(x, (dict, list)) for x in v):
            out.append('%s%s:' % (pad, k))
            for x in v:
                out.append('%s  - %s' % (pad, _fmt_flow(x)))
        else:
            out.append('%s%s: %s' % (pad, k, _fmt_flow(v)))
    return '\n'.join(out)


if __name__ == '__main__':
    import json
    import sys
    print(json.dumps(load_file(sys.argv[1]), ensure_ascii=False, indent=1))
