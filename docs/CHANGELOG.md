# Changelog

## v1.0

- `tools/build_docx.py`: parametriziran iz `PROJEKT.yaml` (poti, avtorji, mentor, naslovnica, deli, oblika, enote), poti slik relativne na koren projekta, `{val:id}` iz `zapiski/vrednosti.yaml`, stikalo `--vaje`, brez trdo kodiranih poti. Regresija na izmišljenem primeru `examples/demo/`: 5 slik, 4 tabele, 10 enačb, 0 neveljavnih REF.
- `tools/pripravi.py`: deterministična priprava `_porocilo/` (ASCII imena, md5 dvojniki, trki slugov, `INDEKS.md`, pdftotext enkrat, skeni, xlsx v csv, skelet `PROJEKT.yaml`, idempotentno).
- `tools/preveri.py`: en preverjalnik (vrata, osnutki, docx).
- `tools/miniyaml.py`, `tools/regresija.py`, `tools/gemini_pregled.sh` (neodvisni pregled prek `agy --sandbox`, samo branje).
- `templates/`: `pravila-pisanja.md` (pravila M1 do M7 iz popravkov po v0), `PROJEKT.primer.yaml`, `VPRASANJA.primer.md`, `gemini-pregled-prompt.md`.
- `workflow/porocilo-v1.js`: dva zagona (priprava, pisanje), največ 4 agenti, povzetek do 20 vrstic, `STATUS.md`. Pot do repozitorija z orodji je argument `repo` ali spremenljivka okolja `ZPW_REPO`.
- `skill/SKILL.md`: potek za nov predmet.
- Znana napaka v0, ki jo `preveri.py` ujame: prvi sklic tabele 16 stoji pred tabelama 14 in 15.

## v0.1

- Prvo stanje delovnega toka, zajeto iz prve izdelave poročila (laboratorijske vaje iz meritev): skripte za gradnjo in preverjanje .docx ter workflow v0.

## Javna različica

- Repozitorij brez zgodovine; odstranjene so interne delovne datoteke, enkratne skripte iz v0 (`tools/stari/`) in workflow v0. Dokumentacija je nepoosebljena; zasnova je v `docs/ARCHITECTURE.md`.
