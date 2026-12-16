#!/bin/bash
# Neodvisni Gemini pregled osnutkov prek Antigravity CLI (agy), samo branje.
# Uporaba: tools/gemini_pregled.sh <_porocilo> [vaje, npr. 1,2] [timeout, privzeto 600s]
# Izhod: <_porocilo>/izhod/gemini-pregled.md (stdout od agy); napake v izhod/gemini-err.txt.
# Izhodna koda: 0 = pregled narejen, 1 = preskočeno/ni uspelo (nikoli kritično: delovni tok nadaljuje).
# Podatki gredo Googlu (Gemini): primerno za laboratorijska poročila, NIKOLI za zasebne/finančne podatke.
# Brez --dangerously-skip-permissions: --sandbox prepove pisanje in ukaze (preverjeno: pisanje datoteke je zavrnjeno).
PROJ="${1:?pot do _porocilo}"
VAJE="${2:-vse}"
TMO="${3:-600s}"
HERE="$(cd "$(dirname "$0")/.." && pwd)"
LOG() { echo "$(date '+%Y-%m-%d %H:%M') | pregled | $1" >> "$PROJ/STATUS.md"; }

if ! command -v agy >/dev/null 2>&1; then LOG "gemini preskočen: agy ni nameščen"; echo "agy ni nameščen"; exit 1; fi
mkdir -p "$PROJ/izhod"
OUT="$PROJ/izhod/gemini-pregled.md"
ERR="$PROJ/izhod/gemini-err.txt"
PROMPT="$(sed "s/@VAJE@/$VAJE/g" "$HERE/templates/gemini-pregled-prompt.md")"
( cd "$PROJ" && agy -p "$PROMPT" --add-dir "$PROJ" --sandbox --print-timeout "$TMO" ) > "$OUT.tmp" 2> "$ERR"
RC=$?
if [ $RC -ne 0 ] || [ ! -s "$OUT.tmp" ]; then
  rm -f "$OUT.tmp"
  LOG "gemini preskočen (koda $RC): $(head -c 160 "$ERR" | tr '\n' ' ')"
  echo "gemini ni uspel (koda $RC), glej izhod/gemini-err.txt"
  exit 1
fi
mv "$OUT.tmp" "$OUT"
LOG "gemini pregled narejen: izhod/gemini-pregled.md ($(grep -c '^### G' "$OUT") najdb)"
echo "OK $OUT"
