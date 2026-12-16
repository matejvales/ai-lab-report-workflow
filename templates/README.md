# Označbe v osnutkih

Osnutek je navaden Markdown z nekaj dodatnimi označbami. `tools/build_docx.py` jih prebere in zgradi .docx. Syntaksa je vzeta iz `build_docx.py` (funkcije `load_blocks`, `attrs`, `parse_row`, `TOKEN`, `drawing`).

## Odstavki in naslovi

- `##` je naslov vaje, `###` in `####` sta podnaslova.
- Prazna vrstica loči odstavke. Več zaporednih vrstic brez prazne vrstice se zlije v en odstavek (presledki).

## Slika

```
[[SLIKA path="/pot/do/slike.jpg" id="sl-v1-orodja" sirina="7.5" napis="Delovno mesto za izdelavo SMD vezja"]]
```

- `path`: pot do slike, relativna na koren projekta (`slike/vaja2_foto_tehtnica.jpg`); absolutne poti še delujejo (osnutki v `examples/demo/` imajo poti `slike/...`, relativne na `examples/demo/`; slike ustvari `tools/regresija.py`).
- `id`: unikaten; na sliko se sklicujemo z `{ref:id}`.
- `sirina`: širina v cm, največ 16.
- `napis`: napis pod sliko.
- `par="1"` na prvi od dveh zaporednih slik ju postavi v vrsto druga ob drugi (parser preverja `par == '1'` in da je naslednji blok slika).

## Tabela

```
[[TABELA id="tab-v1-rezultati" napis="Ocenjene, simulirane in izmerjene vrednosti vezja"]]
| Veličina | Simulirano | Izmerjeno |
|---|---|---|
| U | 0,5 V | 0,52 V |
```

- Oznaka mora biti na začetku vrstice. Tabelne vrstice so takoj za oznako (prazne vrstice vmes so dovoljene).
- Vrstica z `---` (vezna vrstica) se izpusti.
- `napis` je napis tabele.

## Enačba

```
[[ENACBA id="en-v1-ojacenje" latex="A = \frac{U_{\mathrm{izh}}}{U_{\mathrm{vh}}}"]]
```

- `latex`: podmnožica LaTeX, ki jo `build_docx.py` pretvori v OMML (Word).

## Sklic

- `{ref:id}` v besedilu se zamenja s številko slike, tabele ali enačbe (Word REF polje). Zapiši sam: `slika {ref:sl-v4-graf}`.
- Številke se dodelijo po vrstnem redu pojavitve v osnutkih.

## Vrstični slog

- `$...$`: vrstična enačba (LaTeX podmnožica).
- `**...**`: krepko.

## Pasti

- Vrednosti atributov so v dvojnih narekovajih. Dvojni narekovaj znotraj vrednosti (`napis`, `latex`) poruši razčlenjevanje.
- `{ref:id}`, ki nima ustrezne oznake z istim `id`, sproži napako `Neznan sklic`.
- Oznaka `[[SLIKA`, `[[TABELA` ali `[[ENACBA` mora biti prva na vrstici (po odmikih).

## Vrednosti (v1)

- `{val:id}` se ob gradnji zamenja z vrednostjo iz `zapiski/vrednosti.yaml`: »950 Hz« (decimalna vejica, nedeljiv
  presledek). `{val:id:n}` je samo število, `{val:id:u}` samo enota. Neznan `id` sproži napako gradnje; nepotrjeno
  vrednost ujame `tools/preveri.py`.
- Izmerjenih številk se ne tipka v besedilo; vedno `{val:id}`. Zapis v `vrednosti.yaml`:
  `f_m_v1: {vrednost: "950", enota: Hz, vir: "V030", zanesljivost: visoka, potrjeno: true}`.
