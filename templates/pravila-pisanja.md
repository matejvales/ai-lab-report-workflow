# Pravila pisanja poročila

Berejo jih vsi pisci in pregledovalec. Pravilo z oznako **[P]** preveri `tools/preveri.py` samodejno; ostala preveri
pregledovalec po seznamu. Pravila so zapisana zato, ker jih je v v0 pregled moral iskati naknadno (7
ročnih popravkov po prvi različici je vsak zdaj pravilo, oznaka M1 do M7).

## A. Številke in viri (najpomembnejše)

1. **Izmerjene vrednosti samo iz `zapiski/vrednosti.yaml`** z oznako `{val:id}`; builder jo zamenja z »vrednost enota«
   (decimalna vejica, nedeljiv presledek). `{val:id:n}` = samo število, `{val:id:u}` = samo enota. Številke izmerjenih
   vrednosti nikoli ne tipkaj v besedilo. **[P]** vsak `{val:}` mora obstajati in biti potrjen
   (`potrjeno: true` ali `zanesljivost: visoka`). Tako je popravek tipa napačno prebrane vrednosti (npr. 550 → 950 Hz) ena vrstica v YAML in ponovna
   gradnja. **(M1)**
2. **Ročno pisane vrednosti (skeni) so nezanesljive.** Vsako vrednost, ki jo je treba brati z rokopisa, zapiši v
   `vrednosti.yaml` z zanesljivostjo; kar ni »visoka«, gre avtorju v vprašanja z izrezom slike. Piscu ni dovoljeno
   ugibati ali zaokrožati. **(M1)**
3. **Ničle in odsotnost:** vrednost »0« (npr. tok 0 A, odmik, prazen tek) je izmerjen podatek, ne privzetek. Brez
   vira ne piši ničle, vprašaj. **(M4)**
4. **Predpostavke** (urna postavka, čas na merilno točko, čas na merjenec, cene, amortizacija, letna količina) samo iz
   `PROJEKT.yaml/predpostavke`. Če je vrednost `null`, ne piši številke: zapiši vprašanje v `zapiski/sklepi.md`.
   **[P]** (vrata) predpostavka null ustavi pisanje. **(M2, M3)**
5. **Izračunane vrednosti** izračunaj s skripto (ne v glavi) in navedi formulo. Merilne čase metod vzemi iz
   `vrednosti.yaml`, ne iz spomina.
6. **Sklepani zaključki** (kjer zapiski molčijo) so dovoljeni, a vsak gre v `zapiski/sklepi.md` (ena vrstica: vaja,
   kaj, zakaj) za končni pregled avtorja.

## B. Slog in obseg

7. **Opis vezja ali postavitve:** največ 3 stavki, samo kar je potrebno za razumevanje meritve. Teorijo iz skripte
   povzemi z enim stavkom in sklicem na skripto; ne prepisuj je in ne razlagaj delovanja komponent. **(M5)**
8. **Obseg:** `PROJEKT.yaml/vaje[].strani` je razpon strani na vajo; privzeto 350 besed na stran (z mesti za slike).
   **[P]** nad zgornjo mejo (strani × besed × 1,2) = napaka, pod spodnjo (× 0,8) = opozorilo. Zahteva »vsaj N strani«
   brez zgornje meje ni dovoljena: vedno piši v razponu.
9. **Zaključek** vsake vaje je podnaslov `### Zaključek`: rezultat, razlog, kaj je šlo narobe, kako bi popravili; en
   odstavek na točko. **[P]** opozorilo, če podnaslova ni.
10. **Jezik:** slovenščina, strokovni register, preteklik za opravljeno delo, 1. oseba množine (»izmerili smo«).
    Brez kratic, ki jih bralec ne pozna; kratico razloži ob prvi uporabi.
11. **Enote in zapis:** SI enote s presledkom (»5 V«), decimalna vejica, tisočice z nedeljivim presledkom.
    **[P]** opozorilo za `\d.\d` v besedilu in za število, prilepljeno na enoto (»5V«).
12. **Prepovedane besede** iz `PROJEKT.yaml/prepovedano_v_besedilu` se ne smejo pojaviti nikjer. **[P]** napaka.

## C. Slike, tabele, enačbe

13. **Napis slike:** en samostalniški izraz, kaj slika prikazuje; brez odčitkov, številk meritev in razlage; do 12
    besed. Razlaga sodi v besedilo ob sklicu. Napis ne vsebuje »Slika N:« (builder doda). **[P]** opozorilo nad 90
    znakov, nad 12 besed, ob številki z enoto, ob končni piki; napaka ob predponi »Slika N«. **(M6)**
14. **Napis tabele:** enako kot slike, stoji nad tabelo.
15. **Enačbe:** ena relacija na enačbo; daljšo izpeljavo razbij v več oštevilčenih enačb, tako da ni treba lomiti
    vrstice. **[P]** opozorilo, če je LaTeX daljši od 70 znakov. Simboli so razloženi s »kjer je …«. Podmnožica LaTeX:
    `\frac \sqrt \mathrm \left \right \cdot \pi \omega \Delta`, indeksi `_`, `^`, `\sum`. **(M7)**
16. **Sklici:** vsaka slika, tabela in enačba je v besedilu omenjena z `{ref:id}` pred objektom ali tik za njim.
    Prvi sklici si sledijo po številkah (slika 3 se ne sklicuje pred sliko 2). **[P]** neznan sklic, nesklicano,
    sklic prepozno in nepravilen vrstni red = napaka.
17. **Slike:** poti relativne na koren projekta (`slike/vaja2_foto_tehtnica.jpg`), id unikaten in dosleden
    (`sl-vN-…`, `tab-vN-…`, `en-vN-…`), širina do širine besedila. **[P]** datoteka obstaja.
18. **Označbe** so natančno po `templates/README.md`: atributi v dvojnih narekovajih, oznaka na začetku vrstice.
    **[P]** ostanki oznak (`[[`, `\frac`, neparni `$`, `**`) so napaka.
19. **Naslovi:** prva vrstica osnutka je `## Vaja N – <naslov iz PROJEKT.yaml>`; podnaslovi `###`, `####`.
    Naslov 1. ravni (deli) doda builder iz `PROJEKT.yaml/deli`; v osnutkih ga ni.

## Izvor pravil: popravki po prvi različici (v0)

| # | Popravek v v0 | Pravilo |
|---|---|---|
| M1 | napačno prebrana ročna vrednost 550 → 950 Hz | 1, 2 |
| M2 | časi metod pri vaji 6 | 4, 5 |
| M3 | urna postavka pri vaji 6 | 4 |
| M4 | 0 A pri vaji 2 | 3 |
| M5 | preveč blebetanja o vezju | 7 |
| M6 | predetajlni napisi slik | 13 |
| M7 | prelomljena enačba | 15 |
