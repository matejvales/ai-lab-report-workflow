## Vaja 2 – Merjenje odziva RC člena

### Namen vaje

Namen vaje je bil izmeriti odziv RC člena prvega reda na skočno vzbujanje in v frekvenčnem prostoru ter primerjati izmerjeno časovno konstanto z izračunano. Časovna konstanta je podana z enačbo ({ref:en-v2-tau}).

[[ENACBA id="en-v2-tau" latex="\tau = R \cdot C"]]

### Izvedba

Člen z uporom 1 kΩ in kondenzatorjem 1 μF smo vzbujali s pravokotnim signalom iz funkcijskega generatorja in odziv opazovali na osciloskopu (slika {ref:sl-v2-postavitev}). Časovno konstanto smo odčitali pri času, ko napetost doseže 63 % končne vrednosti (slika {ref:sl-v2-odziv}).

[[SLIKA path="slike/vaja2_postavitev.png" id="sl-v2-postavitev" sirina="8" napis="Merilna postavitev za RC člen"]]

[[SLIKA path="slike/vaja2_odziv.png" id="sl-v2-odziv" sirina="9" napis="Skočni odziv RC člena"]]

### Rezultati

Izmerjena časovna konstanta je {val:tau_v2}. Odziv na skok opišemo z enačbo ({ref:en-v2-skok}), mejno frekvenco pa izračunamo po enačbi ({ref:en-v2-fc}).

[[ENACBA id="en-v2-skok" latex="u(t) = U_0 \left( 1 - e^{-t/\tau} \right)"]]

[[ENACBA id="en-v2-fc" latex="f_c = \frac{1}{2 \pi \tau}"]]

Iz izmerjene časovne konstante sledi mejna frekvenca približno {val:fc_v2}. Fazni zasuk pri frekvenci $f$ je podan z enačbo ({ref:en-v2-faza}), ojačenje v decibelih pa z enačbo ({ref:en-v2-db}).

[[ENACBA id="en-v2-faza" latex="\varphi = -\arctan\left( 2 \pi f \tau \right)"]]

[[ENACBA id="en-v2-db" latex="A_{\mathrm{dB}} = -10 \log \left( 1 + (2 \pi f \tau)^2 \right)"]]

Rezultati frekvenčne meritve so v tabeli {ref:tab-v2-frekvence}, primerjava z izračunom pa v tabeli {ref:tab-v2-primerjava}.

[[TABELA id="tab-v2-frekvence" napis="Ojačenje in fazni zasuk pri izbranih frekvencah"]]

| Frekvenca (Hz) | Ojačenje (dB) | Fazni zasuk (°) |
|---|---|---|
| 50 | -0,4 | -18 |
| 156 | -3,0 | -45 |
| 500 | -10,4 | -72 |
| 1500 | -19,6 | -84 |

[[TABELA id="tab-v2-primerjava" napis="Izmerjena in izračunana časovna konstanta"]]

| Veličina | Izračunano | Izmerjeno |
|---|---|---|
| Časovna konstanta (ms) | 1,00 | 1,02 |
| Mejna frekvenca (Hz) | 159 | 156 |

### Zaključek

Izmerjena časovna konstanta se ujema z izračunano znotraj tolerance elementov. Mejna frekvenca, pri kateri ojačenje pade za 3 dB, je v mejah merilne negotovosti enaka izračunani.
