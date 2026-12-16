# VPRASANJA (največ 10, približno 5 minut)

Faza priprava vpiše sem samo to, kar bi avtor lahko pojasnil in česar ni mogoče prebrati iz virov. Vsako vprašanje
ima predlog, da je odgovor pogosto samo »da«. Avtor odgovori v vrstico `Odgovor:`; glavna zanka nato prenese
odgovore v `PROJEKT.yaml` (predpostavke, naslovnica) in `zapiski/vrednosti.yaml` (`potrjeno: true`, popravljena
vrednost). Predpostavka, ki za to poročilo ni potrebna (npr. vaja ni v obsegu), dobi odgovor »ni_potrebno«
(vrata dovolijo vsak odgovor razen null). Vrstni red: vrednosti z izrezi, predpostavke, izbira metode, manjkajoči zaključki, naslovnica.

## V1 [vrednost] f_m_v1: mejna frekvenca, vaja 1
- Prebrano: **550 Hz** (zanesljivost: nizka), vir V030 (`slike/vaja1_sken_tabela_rezultatov_meritev.jpg`)
- Izrez: `slike/izrezi/f_m_v1.jpg`
- Predlog: potrdi 550 Hz
- Odgovor:

## V2 [predpostavka] urna_postavka_eur
- V navodilih ni; potrebna za strošek merilne metode (vaja 6).
- Predlog: ni predloga (izmišljene cene niso dovoljene); če vaja ni v obsegu, odgovori »ni potrebno«.
- Odgovor:

## V3 [predpostavka] cas_na_tocko_s
- Čas merilne točke pri ročni metodi; v zapiskih ni.
- Predlog: 30 s (ocena), potrdi ali popravi.
- Odgovor:

## V4 [metoda] izbira metode, vaja 6
- Navodila izbire ne določajo. Predlog agenta: metoda 3 (PXI), ker …
- Odgovor:

## V5 [zaključek] vaja 3 nima zapisanega zaključka
- Predlog: »avtomatizacija meritev prek LXI skrajša čas, a zahteva poznavanje ukazov SCPI«. Se strinjaš?
- Odgovor:

## V6 [naslovnica] podatki
- Iz PROJEKT.yaml: avtorji …, mentor …, kraj in datum … Je prav?
- Odgovor:

<!-- Oznake vrst: [vrednost] [predpostavka] [metoda] [zaključek] [naslovnica]. Id vrednosti = ključ v vrednosti.yaml. -->
