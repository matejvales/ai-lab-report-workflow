# Arhitektura in zasnovne odločitve

Dokument povzema zasnovo delovnega toka za laboratorijska poročila: kaj je bilo v prvi različici (v0) drago ali nezanesljivo, kako to rešuje v1, kakšna je struktura projektne mape in katera pravila veljajo za pisce. Ocene so označene: **izmerjeno** (preverjeno v datotekah ali na zagonu), **sklep** (izpeljano, ni izmerjeno).

## 1. Težave prve različice (v0)

Prva različica je bila lahek workflow: pisci po vajah, sestavljalec .docx in neodvisni pregledovalec. Poraba in kakovost sta bili slabši od pričakovane iz teh razlogov:

| # | Težava | Posledica |
|---|---|---|
| 1 | Okoli 12 agentov na poročilo. Vsak zagon agenta ima približno 100k žetonov fiksnega konteksta (**izmerjeno**: 8 trivialnih ukazov je dalo približno 110k žetonov). | Približno 1,2M žetonov samo za zagone (**sklep**). |
| 2 | Glavna zanka z velikim kontekstom je vsak obrat draga, tudi ko samo posreduje. | Poraba brez prispevka k rezultatu. |
| 3 | Vprašanja avtorju so bila postavljena pred delom, a ne tista, ki so pozneje povzročila popravke (nejasne ročne vrednosti, urna postavka, čas na merilno točko). | Za vsak tak podatek je bil potreben krog popravek, preverba, popravek. |
| 4 | Ni bilo knjige vrednosti: vsak pisec je sam bral rokopis, brez ocene zanesljivosti in potrditve. | Napačno prebrana številka (550 namesto 950 Hz) se je razširila v besedilo, zaključek in tabelo. |
| 5 | Pisci niso imeli pravil, ki jih je imel pregledovalec (dolžina napisov, obseg opisa vezja, razbijanje enačb, zgornja meja obsega). | Pregled je moral najti, kar bi pravilo preprečilo. |
| 6 | Oblikovne napake (številčenje, sklici, ostanki oznak) je iskal LLM; nastalo je 8 enkratnih skript s trdo kodiranimi potmi. | Deterministične preverbe so stale žetone. |
| 7 | Neodvisni pregled ni tekel, kot je bilo mišljeno: ključ za zunanji model je manjkal, ocene je dal isti model. | Izgubljena zagona in lažna neodvisnost. |
| 8 | Delo je bilo v začasni mapi seje, osnutki pa so vsebovali absolutne poti do nje. | Po čiščenju bi bil projekt izgubljen. |
| 9 | Podatki predmeta (avtorji, časi, zahteve) so bili vpisani v skripto workflowa in builderja. | Workflow ni ponovno uporaben za drug predmet. |
| 10 | Neurejena izvorna mapa (presledki, šumniki, skoraj enaka imena različnih datotek) se je raziskovala vsakič znova. | Klici `ls`/`find` in ugibanje v vsakem agentu. |

Obdržano iz v0: Markdown osnutki z označbami in deterministični builder (popravek je urejanje besedila in ponovna gradnja), krog pisec, preverjevalec s seznamom, `pdftotext` kot najcenejše branje PDF.

## 2. Načela v1

1. Čim manj zagonov agentov, ker fiksni kontekst prevlada nad izbiro modela.
2. Vse, kar zna skripta, dela skripta (priprava, gradnja, preverjanje oblike).
3. Avtor odgovori enkrat, vnaprej, in sicer na vprašanja, ki jih viri ne pojasnijo.
4. Glavni pogovor ne bere osnutkov ne .docx; predaja med fazami gre prek datotek.

## 3. Potek

```
tools/pripravi.py <izvorna mapa>              0 agentov   struktura, indeks, besedilo, slike
Workflow mode "priprava"                      1 agent     vrednosti.yaml, zapiski/vajaN.md, izrezi, VPRASANJA.md
  avtor odgovori; vnos v PROJEKT.yaml in vrednosti.yaml
tools/preveri.py --vrata                      0 agentov   ustavi, če je vrednost nepotrjena ali predpostavka null
Workflow mode "pisanje"                       2-3 agenti  pisci (vzporedno) in pregledovalec
  pregledovalec: Gemini pregled, preverba najdb proti virom, gradnja, preveri.py, največ 2 kroga popravkov
  pogojno 1 popravljalec, če preveri.py ostane rdeč
avtor pregleda KONCNI_PREGLED.md; popravki: vrednost = vrstica v YAML + gradnja, besedilo = osnutek + gradnja
```

Skupaj 4 agenti, največ 6. Vsak agent zapiše eno vrstico v `STATUS.md`, vrnjeni povzetek workflowa ima največ 20 vrstic. Pregledovalec ni pisec; sme popravljati, ker s tem prihrani zagon. Vsebinsko sodbo prepušča modelu, oblikovno skripti. Zunanji (Gemini) pregled je neobvezen: če ukaz `agy` ni na voljo ali preseže čas, se korak zapiše v `STATUS.md` in preskoči.

Dve točki človeškega pregleda:

1. **Po pripravi: `VPRASANJA.md`** (največ 10 vprašanj). Vsako ima predlog odgovora. Vrstni red: vrednosti z nizko ali srednjo zanesljivostjo (z izrezom slike), predpostavke za izračune, izbira metode, manjkajoči zaključki, podatki naslovnice.
2. **Po pisanju: `KONCNI_PREGLED.md`**: sklepani zaključki, srednje zanesljive vrednosti, potrjene in zavrnjene najdbe zunanjega pregleda, število besed po vajah.

## 4. Struktura projektne mape

Projekt je ob izvorni mapi (`<izvorna mapa>/_porocilo/`), izvirniki se ne spreminjajo.

```
_porocilo/
  PROJEKT.yaml        parametri; edini vir projektnih podatkov
  STATUS.md           dnevnik faz, ena vrstica na dogodek
  VPRASANJA.md        vprašanja avtorju in odgovori
  KONCNI_PREGLED.md   usmerjen seznam za končni pregled
  viri/               kopije z ASCII imeni; INDEKS.md = tabela vseh virov
  besedilo/           pdftotext izvozi (enkrat), rtf v txt, xlsx v csv; oznake "=== stran N ==="
  slike/              pomanjšane kopije; skeni/ (strani skeniranih PDF), izrezi/ (negotove ročne vrednosti)
  zapiski/            vajaN.md (povzetek navodil), vrednosti.yaml, sklepi.md, popravki.md
  osnutki/            vajaN.md (označbe po templates/README.md)
  izhod/              <ime>.docx, preveri.txt, gemini-pregled.md
```

`PROJEKT.yaml` vsebuje predmet, ustanovo, naslov, avtorje, mentorja, kraj in datum, besede, ki se ne smejo pojaviti (`prepovedano_v_besedilu`), delitev na dele, seznam vaj (številka, naslov, razpon strani, obvezne vsebine), predpostavke (`null` pomeni, da jih mora potrditi avtor) in obliko dokumenta. Primer: `templates/PROJEKT.primer.yaml`.

Knjiga vrednosti (`zapiski/vrednosti.yaml`) za vsako vrednost hrani vrednost, enoto, vir, zanesljivost (`visoka`, `srednja`, `nizka`) in potrditev:

```yaml
f_m_v1: {vrednost: "950", enota: Hz, vir: "V030", zanesljivost: visoka, potrjeno: true}
```

V besedilu se uporablja samo `{val:f_m_v1}`; builder jo zamenja z »950 Hz« (decimalna vejica, nedeljivi presledek).

### Priprava (`tools/pripravi.py`)

Deterministično in idempotentno: ime kopije je `vaja<N>_<vrsta>_<slug>.<ext>`, trki slugov se razrešijo s pripono `_2` (različni datoteki z enakim slugom ostaneta obe), enaka vsebina (md5) je ena kopija z oznako dvojnika, PDF besedilo se izvozi enkrat, strani brez besedila se izrišejo kot slike, xlsx gre v csv, prazne podmape so opozorila. Agenti berejo samo `INDEKS.md` in `besedilo/`.

## 5. Pravila pisanja

Pravila so v `templates/pravila-pisanja.md`; berejo jih pisci in pregledovalec, tista z oznako [P] preveri tudi `preveri.py`. Povzetek: številke samo prek `{val:id}`; vrednosti z rokopisa imajo zanesljivost in potrditev; ničla je izmerjen podatek, ne privzetek; predpostavke samo iz `PROJEKT.yaml`; sklepani zaključki gredo v `zapiski/sklepi.md`; opis vezja največ tri stavke; obseg v razponu strani z zgornjo mejo; kratki napisi slik brez odčitkov; ena relacija na enačbo; vsak objekt ima sklic v besedilu in prvi sklici si sledijo po številkah.

## 6. Parametrizacija builderja

Builder (`tools/build_docx.py --projekt PROJEKT.yaml`) ne vsebuje podatkov predmeta. Iz `PROJEKT.yaml` bere osnutke, izhod, naslovnico, dele, obliko in dodatne enote. Poti slik v osnutkih so relativne na koren projekta. Splošno ostane v kodi: označbe, pretvorba LaTeX v OMML, SEQ in REF polja, zaznamki, kazalo, slike v paru, tabele, nedeljivi presledki pred enotami.

## 7. Zavrnjena orodja

- **Graf znanja nad viri:** gradnja grafa je stala približno 1,18M vhodnih in 218k izhodnih žetonov, poizvedbe 173k proti 143k pri `pdftotext` + `grep`, oba pristopa 8/8 pravilno (**izmerjeno**, en tek). Korpus je majhen in se prebere enkrat, zato se graf ne povrne.
- **Proxy za krajšanje izpisa ukazov:** 109,9k proti 110,9k žetonov (približno 1 %, en tek, v šumu). Prihranek je samo pri `git` in `ls`, ki jih potek skoraj ne uporablja.

Pravi vzvod sta število zagonov agentov in to, da agent ne raziskuje mape.

## 8. Rezultat testa v1

Test na dveh vajah laboratorijskih vaj iz meritev (izmerjeno): priprava 1 agent (približno 202k žetonov, 46 vrednosti, 10 vprašanj, ujeta past 950 Hz), pisanje 2 agenta (približno 276k žetonov), `preveri.py` 0 napak v enem krogu, neodvisni pregled 12 najdb (11 potrjenih, 1 zavrnjena). Skupaj približno 625k žetonov in 4 zagoni agentov. Napake iz v0 se niso ponovile. Znani pomanjkljivosti testa: čas iz vaje 6 je bil spet prebran dvoumno, predpostavke o času na merilno točko priprava ni vprašala. Poraba v0 ni bila beležena, zato je primerjava po številu zagonov in krogov popravkov, ne po žetonih.

## 9. Možne izboljšave (neizkušeno)

1. Skripta za vnos odgovorov iz `VPRASANJA.md` v `vrednosti.yaml` in `PROJEKT.yaml` (prihrani en agent, približno 147k žetonov).
2. Priprava vedno vpraša za čase in predpostavke, ki jih rokopis ne pojasni.
3. Preverba, da zapisani potrjeni zaključki niso v nasprotju z osnutkom.
4. Beleženje porabe (število agentov, žetoni) v `STATUS.md`.
5. Zunanji model tudi za fazo priprave (dolgi PDF); izmeriti kakovost in prihranek.
6. Celoten tek vseh vaj in test z ločenim pisalcem višje zahtevnosti za najzahtevnejšo vajo.
