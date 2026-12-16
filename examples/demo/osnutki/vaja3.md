## Vaja 3 – Obdelava meritev

### Namen vaje

Namen vaje je na ponovljenih meritvah iste napetosti izračunati povprečje, standardni odklon in standardno negotovost povprečja ter prikazati rezultat z negotovostjo.

### Izvedba

Napetost referenčnega vira smo izmerili {val:n_v3:n}-krat zapored z istim multimetrom (slika {ref:sl-v3-postavitev}). Odčitki so v tabeli {ref:tab-v3-odcitki}.

[[SLIKA path="slike/vaja3_postavitev.png" id="sl-v3-postavitev" sirina="8" napis="Merjenje napetosti referenčnega vira"]]

[[TABELA id="tab-v3-odcitki" napis="Ponovljeni odčitki napetosti"]]

| Zaporedna meritev | Napetost (V) |
|---|---|
| 1 | 4,998 |
| 2 | 5,001 |
| 3 | 5,000 |
| 4 | 4,999 |
| 5 | 5,002 |

### Rezultati

Povprečje $U_m$ izračunamo po enačbi ({ref:en-v3-povprecje}), standardni odklon pa po enačbi ({ref:en-v3-odklon}).

[[ENACBA id="en-v3-povprecje" latex="U_m = \frac{1}{n} \sum_{i=1}^{n} U_i"]]

[[ENACBA id="en-v3-odklon" latex="s = \sqrt{\frac{\sum (U_i - U_m)^2}{n - 1}}"]]

Pri tem je $n$ število odčitkov in $U_i$ posamezni odčitek. Standardna negotovost povprečja je $u = s / \sqrt{n}$. Rezultat zapišemo kot povprečje z negotovostjo, zaokroženo na eno veljavno števko, in ga primerjamo z nazivno vrednostjo vira. Za prikazane odčitke je $U_m \approx 5{,}000\ \mathrm{V}$ in $s \approx 0{,}0016\ \mathrm{V}$.

### Zaključek

Razpršenost odčitkov je majhna, zato je negotovost povprečja bistveno manjša od ločljivosti merilnika. Za zanesljivejšo oceno bi bilo treba upoštevati tudi sistematične prispevke, na primer umerjenost multimetra, temperaturo okolice in odvisnost referenčnega vira od bremena.
