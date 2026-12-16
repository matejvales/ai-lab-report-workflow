---
name: znanstveno-porocilo
description: Napiše znanstveno ali laboratorijsko poročilo v Wordu (.docx) iz mape z viri (navodila, skeni, fotografije, meritve) za nov predmet. Uporabi na ukaz /znanstveno-porocilo, »napiši poročilo za vaje«, »naredi laboratorijsko poročilo« ali ko uporabnik poda mapo z navodili in meritvami. Ne uporabi za članke brez podatkov in za urejanje že končanega docx.
---

# Znanstveno poročilo v1

Repozitorij z orodji (v nadaljevanju `$REPO`): pot do kloniranega repozitorija; hkrati jo nastavi kot spremenljivko okolja `ZPW_REPO` ali jo podaj workflowu kot `repo`.
Princip: **drago ni pisanje, ampak ponavljanje.** Zato: skripta dela, kar zna skripta; avtor odgovori enkrat vnaprej;
v celotnem poteku največ 4 agenti na zagon (Sonnet), glavni pogovor ne bere osnutkov ne docx.

## Pred začetkom

- Seja naj bo čista (`/clear`): glavni pogovor ima ~6 obratov in naj ostane majhen.
- Izvorna mapa (navodila, skeni, slike) se nikoli ne spreminja; vse nastane v `<izvorna mapa>/_porocilo/`.
- Gemini pregled gre prek Antigravity CLI `agy` (Google račun uporabnika). Podatki gredo Googlu: primerno za
  laboratorijska poročila, **nikoli** za zasebne ali finančne podatke. Če `agy` ne deluje, se pregled preskoči.

## Koraki

### 1. Priprava mape (skripta, 0 agentov)
```
python3 $REPO/tools/pripravi.py "<izvorna mapa>" [--izkljuci 'Porocilo_*']
```
Naredi `_porocilo/` (viri z ASCII imeni + `INDEKS.md`, `besedilo/`, `slike/`, skelet `PROJEKT.yaml`, `STATUS.md`).
`--izkljuci` uporabi za stara poročila v mapi (ne smejo vplivati na novo). Preberi izpis (števila, prazne podmape, trki imen).

### 2. Izpolni PROJEKT.yaml
Odpri `_porocilo/PROJEKT.yaml` in izpolni (primer: `$REPO/templates/PROJEKT.primer.yaml`): predmet, ustanova, naslov,
avtorji, mentor, kraj/datum, `vaje[]` (st, naslov, `strani: [min, max]`, `obvezno`), `deli[]`, `prepovedano_v_besedilu`.
Manjkajoče podatke vprašaj avtorja, ne ugibaj. Preveri: `python3 $REPO/tools/preveri.py <_porocilo> --vrata`
(napake zaradi nepotrjenih vrednosti so v tej fazi pričakovane).

### 3. Workflow, mode "priprava" (1 agent)
```
Workflow({ scriptPath: "$REPO/workflow/porocilo-v1.js",
           args: { repo: "$REPO", projekt: "<_porocilo>", mode: "priprava", vaje: [..obseg..], lahko: [..vaje samo za predpostavke..] } })
```
Agent prebere vire enkrat in zapiše `zapiski/vrednosti.yaml` (z zanesljivostjo), `zapiski/vajaN.md`, izreze negotovih
številk v `slike/izrezi/` in `VPRASANJA.md` (največ 10 vprašanj, vsako s predlogom). Vrne ≤ 20 vrstic.
`lahko` je neobvezen: vaje, za katere agent le prebere zahteve in vpraša po manjkajočih predpostavkah.

### 4. Vprašanja avtorju (človeški pregled 1, ~5 min)
Pokaži avtorju `VPRASANJA.md` (po vrsti, s predlogi in izrezi: odpri izreze z Read, če jih ne vidi). Odgovore vpiši:
- vrednosti: popravi `vrednost` in nastavi `potrjeno: true` v `zapiski/vrednosti.yaml`;
- predpostavke: v `PROJEKT.yaml/predpostavke` (kar ni potrebno: `ni_potrebno`, nikoli ne pusti `null`);
- naslovnica in izbira metode: v `PROJEKT.yaml` oziroma v `zapiski/vajaN.md`;
- zapiši odgovore tudi v `VPRASANJA.md` (vrstica `Odgovor:`) kot sled.

### 5. Vrata
```
python3 $REPO/tools/preveri.py <_porocilo> [--vaje 1,2] --vrata
```
Mora biti `NAPAKE=0`. Če ni, dopolni odgovore. **Ne piši, dokler vrata ne prepustijo.**

### 6. Workflow, mode "pisanje" (2–4 agenti)
```
Workflow({ scriptPath: "$REPO/workflow/porocilo-v1.js",
           args: { repo: "$REPO", projekt: "<_porocilo>", mode: "pisanje", vaje: [..], visoko: [..zahtevne vaje..] } })
```
1–2 pisca (vzporedno) napišejo osnutke po `pravila-pisanja.md` in sami poženejo `preveri.py --osnutki`.
Pregledovalec (ni pisec) najprej požene neodvisni Gemini pregled (`tools/gemini_pregled.sh`, samo branje),
vsako najdbo preveri proti virom (Gemini se lahko moti) in popravi le potrjene, zgradi docx, požene `preveri.py`
in popravlja največ 2 kroga. Pogojno 1 popravljalec, če `preveri.py` ostane rdeč. Vrne ≤ 20 vrstic.
Med tekom ne poizvedujem; napredek je v `_porocilo/STATUS.md`.

### 7. Končni pregled avtorja (človeški pregled 2)
Pokaži avtorju pot do `izhod/*.docx` in vsebino `KONCNI_PREGLED.md` (sklepani zaključki, srednje zanesljive vrednosti,
potrjene in zavrnjene Gemini najdbe, besede po vajah). Avtor popravke zapiše v `zapiski/popravki.md` ali jih sporoči sproti.

### 8. Popravki po pregledu
- **Napačna številka:** popravek v `zapiski/vrednosti.yaml`, nato `python3 $REPO/tools/build_docx.py --projekt <_porocilo>/PROJEKT.yaml` (0 agentov).
- **Besedilo:** ročni popravek v `osnutki/vajaN.md` ali en Sonnet agent z `zapiski/popravki.md`; potem
  `build_docx.py` in `preveri.py`. Besedila v Wordu se ne ureja, ker bi se ob naslednji gradnji izgubilo.
- Po vsakem popravku zaženi `preveri.py` in šele nato obvesti avtorja.

## Pravila za agenta, ki vodi potek

- Glavni pogovor ne prebere nobenega osnutka ne docx; bere samo povzetke workflowa, `VPRASANJA.md`, `KONCNI_PREGLED.md`.
- Nikoli ne vnesi številk namesto avtorja: nepotrjena vrednost ostane nepotrjena.
- Za agente v tem poteku zadošča srednje zmogljiv model (v workflowu je nastavljen `sonnet`); večji modeli niso potrebni.
- Če Workflow pade ali `preveri.py` ostane rdeč po popravkih, ustavi se in sporoči avtorju, kaj in zakaj.

## Orodja (povzetek)

| Orodje | Kaj |
|---|---|
| `tools/pripravi.py` | struktura, kopije, besedilo, slike, indeks |
| `tools/build_docx.py --projekt` | osnutki → .docx (SEQ, REF, OMML, kazalo), `{val:id}` iz vrednosti.yaml |
| `tools/preveri.py [--vrata\|--osnutki\|--docx]` | vsa deterministična preverjanja |
| `tools/gemini_pregled.sh` | neodvisni Gemini pregled (agy, samo branje) |
| `tools/regresija.py` | regresijski test builderja na primeru `examples/demo/` |
| `templates/` | pravila pisanja, primeri PROJEKT/VPRASANJA, označbe osnutkov, Gemini prompt |
