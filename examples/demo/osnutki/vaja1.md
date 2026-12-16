## Vaja 1 – Umerjanje temperaturnega senzorja NTC

### Namen vaje

Namen vaje je bil umeriti termistor NTC z nazivnim uporom {val:r25_v1} pri 25 °C in iz meritev določiti konstanto $\beta$. Odvisnost upora od temperature opišemo z enačbo ({ref:en-v1-ntc}).

[[ENACBA id="en-v1-ntc" latex="R = R_{25} e^{\beta \left( \frac{1}{T} - \frac{1}{T_{25}} \right)}"]]

kjer je $R_{25}$ upor pri temperaturi $T_{25} = 298{,}15\ \mathrm{K}$, $T$ pa absolutna temperatura.

### Izvedba

Termistor smo skupaj z referenčnim termometrom potopili v vodno kopel (slika {ref:sl-v1-kopel}). Upor smo merili z multimetrom (slika {ref:sl-v1-multimeter}), temperaturo kopeli pa smo v korakih po 10 °C dvigali od 20 °C do 60 °C. Pri vsaki točki smo počakali, da se odčitka ustalita.

[[SLIKA par="1" path="slike/vaja1_kopel.png" id="sl-v1-kopel" sirina="7.5" napis="Vodna kopel z referenčnim termometrom"]]

[[SLIKA path="slike/vaja1_multimeter.png" id="sl-v1-multimeter" sirina="7.5" napis="Meritev upora termistorja"]]

### Rezultati

Izmerjene vrednosti so v tabeli {ref:tab-v1-meritve}. Iz njih po enačbi ({ref:en-v1-beta}) izračunamo konstanto $\beta$ za vsak par točk.

[[TABELA id="tab-v1-meritve" napis="Upor termistorja pri različnih temperaturah"]]

| Temperatura (°C) | Upor (kΩ) | Napovedan upor (kΩ) |
|---|---|---|
| 20 | 12,71 | 12,69 |
| 30 | 8,12 | 8,13 |
| 40 | 5,38 | 5,37 |
| 50 | 3,62 | 3,63 |
| 60 | 2,52 | 2,52 |

[[ENACBA id="en-v1-beta" latex="\beta = \frac{\ln (R_1 / R_2)}{1 / T_1 - 1 / T_2}"]]

Povprečna vrednost konstante je {val:beta_v1}, kar se z navedbo proizvajalca ujema z odstopanjem {val:odstopanje_v1}. Odstopanje računamo po enačbi ({ref:en-v1-odstopanje}).

[[ENACBA id="en-v1-odstopanje" latex="\delta = \frac{X_1 - X_0}{X_0} \cdot 100\ \%"]]

kjer je $X_1$ izmerjena in $X_0$ nazivna vrednost.

Odstopanje je majhno, zato lahko model z eno konstanto $\beta$ v obravnavanem območju štejemo za zadosten.

### Zaključek

Umerjanje je potrdilo, da se upor termistorja v območju od 20 °C do 60 °C dobro opiše z enačbo ({ref:en-v1-ntc}). Največji vir negotovosti je zakasnitev ustalitve pri hitrem spreminjanju temperature kopeli. Za natančnejšo oceno bi kopel mešali in temperaturo odčitavali večkrat pri isti točki.
