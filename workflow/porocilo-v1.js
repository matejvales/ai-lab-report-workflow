export const meta = {
  name: 'porocilo-v1',
  description: 'Znanstveno poročilo v1: priprava (1 agent, VPRASANJA.md) ali pisanje (pisci, gradnja, Gemini + Sonnet pregled); največ 4 agenti na zagon',
  whenToUse: 'Dva zagona iste skripte: args {projekt, mode: "priprava"} → VPRASANJA.md; po odgovorih args {projekt, mode: "pisanje"} → osnutki, docx, KONCNI_PREGLED.md',
  phases: [
    { title: 'Priprava', detail: '1 Sonnet: knjiga vrednosti, povzetki vaj, VPRASANJA.md' },
    { title: 'Pisanje', detail: '1-2 Sonnet pisca vzporedno (po vajah)' },
    { title: 'Pregled', detail: '1 Sonnet: Gemini pregled, gradnja, preveri.py, popravki (max 2 kroga); pogojno 1 popravljalec' },
  ],
}

// ---------------------------------------------------------------- parametri
// args: {projekt: "<pot do _porocilo>", mode: "priprava" | "pisanje",
//        vaje?: [1,2]      podmnožica vaj (privzeto vse iz PROJEKT.yaml),
//        lahko?: [6]       (priprava) vaje, za katere agent samo prebere navodila in zapiše manjkajoče predpostavke/izbire,
//        visoko?: [6]      (pisanje) vaje, ki jih piše ločen pisec z effort high,
//        repo: "<pot do repozitorija z orodji>"   (obvezen argument; neobvezna bližnjica je spremenljivka okolja ZPW_REPO,
//               ki deluje samo, če zagonsko okolje izpostavi process.env)}
// Skripta ne vsebuje podatkov o predmetu; vse je v PROJEKT.yaml in zapiskih.
const A = args || {}
const P = A.projekt
const MODE = A.mode
const REPO = A.repo || (typeof process !== 'undefined' && process.env && process.env.ZPW_REPO)
if (!P || !REPO || !['priprava', 'pisanje'].includes(MODE)) {
  return 'Napaka: args mora vsebovati {projekt: "<pot do _porocilo>", mode: "priprava"|"pisanje", repo: "<pot do repozitorija z orodji>"} (repo je lahko tudi spremenljivka okolja ZPW_REPO)'
}
const VAJE = Array.isArray(A.vaje) ? A.vaje : null
const VAJE_ARG = VAJE ? ` --vaje ${VAJE.join(',')}` : ''
const VAJE_TXT = VAJE ? VAJE.join(',') : 'vse iz PROJEKT.yaml'
const T = `${REPO}/tools`
const MODEL = 'sonnet'

const COMMON = `
PROJEKTNA MAPA: ${P}   (delaj samo v njej; izvorna mapa nad njo je samo za branje in je ne odpiraj).
Struktura: PROJEKT.yaml (edini vir projektnih podatkov), viri/INDEKS.md (vsi viri; ne uporabljaj ls/find po izvorni mapi),
besedilo/ (pdftotext, rtf, csv; oznake "=== stran N ==="), slike/ (pomanjšane slike, slike/skeni/ = strani skenov, slike/izrezi/),
zapiski/ (vajaN.md, vrednosti.yaml, sklepi.md, popravki.md), osnutki/, izhod/, pravila-pisanja.md, STATUS.md.
Orodja: ${T}/build_docx.py, ${T}/preveri.py (python3). Označbe osnutkov: ${REPO}/templates/README.md.
Ne beri nobenega obstoječega poročila (.docx) iz nadrejenih map: ne sme vplivati na delo.
STATUS.md: ob koncu vsakega dogodka dodaj ENO vrstico (samo dopisovanje):
  echo "$(date '+%Y-%m-%d %H:%M') | <faza> | <kaj> | <stanje preveri>" >> ${P}/STATUS.md
Končni odgovor je samo zahtevani objekt; kratek, brez besedila osnutkov.`

// ---------------------------------------------------------------- PRIPRAVA (1 agent)
if (MODE === 'priprava') {
  phase('Priprava')
  const lahko = Array.isArray(A.lahko) ? A.lahko : []
  const SCHEMA = { type: 'object', properties: {
    vrednosti: { type: 'number' }, nizka_ali_srednja: { type: 'number' },
    vprasanj: { type: 'number' }, izrezov: { type: 'number' },
    vaje_povzetih: { type: 'array', items: { type: 'number' } },
    predpostavke_null: { type: 'array', items: { type: 'string' } },
    opombe: { type: 'array', items: { type: 'string' } } },
    required: ['vrednosti', 'nizka_ali_srednja', 'vprasanj', 'vaje_povzetih', 'predpostavke_null'] }
  const r = await agent(`${COMMON}

NALOGA (faza priprava, enkratno branje virov): obseg vaj: ${VAJE_TXT}.${lahko.length ? ` Vaje samo za predpostavke: ${lahko.join(', ')} (preberi samo njihova navodila/zahteve v besedilo/; ne izvleči meritev).` : ''}
Preberi: PROJEKT.yaml, viri/INDEKS.md, pravila-pisanja.md, ${REPO}/templates/VPRASANJA.primer.md (oblika), besedilo/ virov teh vaj
(navodila in zapiski), strani skenov v slike/skeni/ (rokopis; odpri jih z orodjem Read za slike) in fotografije samo, kjer ime v INDEKS-u ne pove vsebine.
Zapiši:
1. zapiski/vrednosti.yaml: vsaka izmerjena/odčitana vrednost, ki bo šla v poročilo (tudi vsaka celica tabele rezultatov), kot
   id: {vrednost: "…", enota: …, vir: "V012 str. 3", zanesljivost: visoka|srednja|nizka, potrjeno: false, izrez: slike/izrezi/id.jpg}
   id oblike <veličina>_v<N> (npr. f_m_v1). Natipkano ali tabelarično besedilo v besedilo/ = visoka. Rokopis: visoka samo, če je številka nedvoumna in se ujema s še enim virom; sicer srednja ali nizka. Nikoli ne ugibaj: dvom = nizka.
   Vrednost "0" (npr. 0 A) je pravi podatek: če je vir ne kaže jasno, nizka.
2. slike/izrezi/<id>.jpg za vsako vrednost s srednjo ali nizko zanesljivostjo: izrez originala iz viri/ okoli številke
   (macOS: sips --cropToHeightWidth H W --cropOffset Y X <vir> --out <izrez>; po potrebi poskusi nekajkrat, izrez mora biti berljiv in majhen).
3. zapiski/vajaN.md za vsako vajo v obsegu: (a) zahteve in naloga iz navodil, (b) ključne enačbe (LaTeX), (c) kje v besedilo/ so podrobnosti,
   (d) inventar slik: relativna pot v slike/, predlagan id (sl-vN-…) in predlagan KRATEK napis (samostalniški izraz), (e) kaj so avtorji zapisali o rezultatih/zaključkih (citiraj vir),
   (f) kaj manjka. Ne piši besedila poročila.
4. PROJEKT.yaml: dopolni samo prazne podatke (npr. vaje[].naslov in strani, če jih vir določa) in v blok predpostavke dodaj ključe z vrednostjo null za vse predpostavke, ki jih navodila zahtevajo, a jih ni v virih (npr. urna postavka, čas na točko, cena opreme). Ostalih ključev ne spreminjaj.
5. VPRASANJA.md po vzorcu (največ 10 vprašanj; vsako s predlogom odgovora in vrstico "Odgovor:"): najprej vrednosti z nizko/srednjo zanesljivostjo, ki bodo v besedilu (z izrezom), nato vsaka predpostavka null, nato izbira metode/rešitve, če jo navodila puščajo odprto, nato zaključki, ki jih zapiski ne vsebujejo, nazadnje podatki naslovnice iz PROJEKT.yaml. Če je kandidatov več kot 10, združi sorodne in izpusti nepomembne (to navedi v opombe).
6. Zaženi: python3 ${T}/preveri.py ${P}${VAJE_ARG} --vrata --brez-datoteke (pričakovano je, da javlja nepotrjene vrednosti: to je namen) in dopiši vrstico v STATUS.md.
Vrni: število vrednosti, število nizkih/srednjih, število vprašanj, število izrezov, številke povzetih vaj, ključe predpostavk z null, opombe (največ 5).`,
    { label: 'priprava', model: MODEL, effort: 'medium', schema: SCHEMA })
  if (!r) return 'priprava: agent ni vrnil rezultata (glej STATUS.md)'
  return [
    'PRIPRAVA končana.',
    `vrednosti: ${r.vrednosti} (nizka/srednja: ${r.nizka_ali_srednja}), izrezov: ${r.izrezov ?? '-'}`,
    `vprašanj v VPRASANJA.md: ${r.vprasanj}`,
    `vaje povzete: ${r.vaje_povzetih.join(', ') || '-'}`,
    `predpostavke z null: ${r.predpostavke_null.join(', ') || 'nobena'}`,
    ...(r.opombe || []).slice(0, 5).map(o => `opomba: ${o}`),
    `naslednji korak: odgovori v ${P}/VPRASANJA.md, vnesi odgovore (PROJEKT.yaml, vrednosti.yaml: potrjeno: true), nato python3 ${T}/preveri.py ${P}${VAJE_ARG} --vrata, nato mode "pisanje".`,
  ].join('\n')
}

// ---------------------------------------------------------------- PISANJE
const WRITER_SCHEMA = { type: 'object', properties: {
  vaje: { type: 'array', items: { type: 'number' } },
  besede: { type: 'object' },
  preveri_osnutki_ok: { type: 'boolean' },
  sklepov: { type: 'number' },
  odprto: { type: 'array', items: { type: 'string' } } },
  required: ['vaje', 'preveri_osnutki_ok'] }
const REVIEW_SCHEMA = { type: 'object', properties: {
  preveri_ok: { type: 'boolean' }, napake: { type: 'number' }, opozorila: { type: 'number' },
  docx: { type: 'string' },
  gemini: { type: 'string', enum: ['ok', 'preskoceno'] },
  gemini_potrjenih: { type: 'number' }, gemini_zavrnjenih: { type: 'number' },
  popravljenih: { type: 'number' }, krogov: { type: 'number' },
  odprto: { type: 'array', items: { type: 'string' } } },
  required: ['preveri_ok', 'napake', 'opozorila', 'gemini'] }

phase('Pisanje')
// vaje za pisanje: iz args, sicer jih agent sam prebere iz PROJEKT.yaml (en pisec za vse)
const visoko = Array.isArray(A.visoko) ? A.visoko : []
let groups
if (VAJE) {
  const hi = VAJE.filter(v => visoko.includes(v))
  const rest = VAJE.filter(v => !visoko.includes(v))
  if (hi.length && rest.length) groups = [{ vaje: rest, effort: 'medium' }, { vaje: hi, effort: 'high' }]
  else if (hi.length) groups = [{ vaje: hi, effort: 'high' }]
  else if (rest.length >= 4) {
    const h = Math.ceil(rest.length / 2)
    groups = [{ vaje: rest.slice(0, h), effort: 'medium' }, { vaje: rest.slice(h), effort: 'medium' }]
  } else groups = [{ vaje: rest, effort: 'medium' }]
} else {
  groups = [{ vaje: null, effort: 'medium' }]
}

const writerPrompt = g => `${COMMON}

NALOGA (pisec): napiši osnutke za vaje: ${g.vaje ? g.vaje.join(', ') : 'vse iz PROJEKT.yaml/vaje'} v osnutki/vajaN.md (N = vaje[].st).
Najprej: python3 ${T}/preveri.py ${P}${g.vaje ? ` --vaje ${g.vaje.join(',')}` : ''} --vrata --brez-datoteke. Če javlja napake (nepotrjena vrednost, predpostavka null), NE piši: vrni preveri_osnutki_ok=false in v odprto navedi vzrok.
Vhod (samo ti viri): PROJEKT.yaml, pravila-pisanja.md (OBVEZNO v celoti; ista pravila bo preveril pregledovalec in skripta), zapiski/vajaN.md,
zapiski/vrednosti.yaml, VPRASANJA.md (odgovori avtorja veljajo), viri v besedilo/ po potrebi (poišči s grep, ne beri celih PDF), slike po zapiskih (poglej jih z Read, preden napišeš napis).
Oblika osnutka: prva vrstica "## Vaja N – <naslov iz PROJEKT.yaml>", podnaslovi "###", obvezno "### Zaključek"; označbe po ${REPO}/templates/README.md; poti slik relativne na koren projekta (slike/…);
izmerjene vrednosti SAMO kot {val:id}; predpostavke samo iz PROJEKT.yaml/predpostavke; kar zapiski ne vsebujejo (sklepani zaključki), zapiši tudi v zapiski/sklepi.md kot "- vaja N: kaj | zakaj".
Besedilo piši tako, da je znotraj razpona strani iz PROJEKT.yaml (privzeto 350 besed na stran).
Ob koncu poženi python3 ${T}/preveri.py ${P} --osnutki${g.vaje ? ` --vaje ${g.vaje.join(',')}` : ''} --brez-datoteke in popravi vse NAPAKE (opozorila preberi in popravi, kjer je smiselno). Gradnje docx ne poganjaj.
Dopiši vrstico v STATUS.md. Vrni: vaje, besede po vajah, ali je preveri za osnutke brez napak, število sklepanih zaključkov, odprte težave (največ 5).`

const written = await parallel(groups.map((g, i) => () =>
  agent(writerPrompt(g), { label: `pisec-${i + 1}`, model: MODEL, effort: g.effort, schema: WRITER_SCHEMA })))
const wr = written.filter(Boolean)
if (!wr.length) return 'pisanje: noben pisec ni vrnil rezultata (glej STATUS.md)'
const blocked = wr.filter(w => w.preveri_osnutki_ok === false)
if (blocked.length === wr.length) {
  // vsi pisci so obstali (npr. vrata): pregled bi bil zapravljen spawn
  return ['PISANJE ustavljeno: noben pisec ni dosegel osnutkov brez napak.',
    ...blocked.flatMap(b => b.odprto || []).slice(0, 5).map(o => `odprto: ${o}`),
    `glej ${P}/STATUS.md; popravi vzrok in zaženi znova`].join('\n')
}

// ---------------------------------------------------------------- PREGLED (1 agent) + pogojni popravljalec
phase('Pregled')
const rev = await agent(`${COMMON}

NALOGA (pregledovalec, ti nisi pisal osnutkov; obseg vaj: ${VAJE_TXT}). Piši samo v osnutki/, izhod/, zapiski/sklepi.md; vrednosti.yaml ne spreminjaj (sumljivo vrednost navedi v odprto).
KORAK 1 (OBVEZNO PRVI Bash klic): neodvisni Gemini pregled, samo branje, prek Antigravity CLI:
  bash ${T}/gemini_pregled.sh ${P} ${VAJE ? VAJE.join(',') : 'vse'} 600s
Skripta sama zapiše izhod/gemini-pregled.md in vrstico v STATUS.md; če jo agy ne uspe ali časovno prekine, vrne kodo 1: nadaljuj brez Geminija (gemini = "preskoceno"). Ne uporabljaj --dangerously-skip-permissions in ne kliči drugih Gemini orodij.
KORAK 2: zgradi in preveri: python3 ${T}/build_docx.py --projekt ${P}/PROJEKT.yaml${VAJE_ARG} ; python3 ${T}/preveri.py ${P}${VAJE_ARG} (izpis gre v izhod/preveri.txt).
KORAK 3: preveri VSAKO Gemini najdbo proti virom (besedilo/, vrednosti.yaml, zapiski/): Gemini se lahko moti. Potrjene popravi v osnutkih; zavrnjene zabeleži z razlogom.
  Nato sam pregledaj vsebino po seznamu: besedilo skladno z vrednosti.yaml, zaključki logični in skladni z rezultati, vaje[].obvezno izpolnjeno, nobene izmišljene številke, pravila-pisanja.md (opis vezja, napisi, enačbe).
KORAK 4: zanka popravkov, največ 2 kroga: popravi osnutke → ponovno build_docx.py + preveri.py → ponovi, dokler preveri.py ne vrne NAPAKE=0 (opozorila preberi, popravi smiselna).
KORAK 5: napiši ${P}/KONCNI_PREGLED.md, usmerjen seznam za avtorja, največ ~40 vrstic: (a) sklepani zaključki iz zapiski/sklepi.md, (b) vrednosti s srednjo zanesljivostjo, ki so uporabljene, (c) potrjene in zavrnjene Gemini najdbe (z razlogom), (d) besede po vajah in izpis štetij iz preveri.py, (e) odprte težave.
Dopiši vrstice v STATUS.md (gemini, gradnja, preveri).
Vrni: ali je zadnji preveri.py brez napak, število napak in opozoril, pot docx, gemini ok/preskoceno, potrjenih/zavrnjenih Gemini najdb, število popravkov, krogov, odprte težave (največ 5).`,
  { label: 'pregled', model: MODEL, effort: 'medium', schema: REVIEW_SCHEMA })

let fin = rev
let b3 = false
if (rev && !rev.preveri_ok) {
  // B3: pogojni popravljalec samo, če pregledovalec ni dosegel preveri.py brez napak
  b3 = true
  const f = await agent(`${COMMON}

NALOGA (popravljalec B3): pregledovalec ni dosegel preveri.py brez napak. Preberi ${P}/izhod/preveri.txt, popravi vsako NAPAKO v osnutki/ (vrednosti.yaml ne spreminjaj), zaženi
python3 ${T}/build_docx.py --projekt ${P}/PROJEKT.yaml${VAJE_ARG} in python3 ${T}/preveri.py ${P}${VAJE_ARG}. Največ 2 kroga. Dopiši vrstico v STATUS.md.
Vrni enako kot pregledovalec (gemini: "preskoceno", ker ga nisi poganjal).`,
    { label: 'popravljalec-b3', model: MODEL, effort: 'medium', schema: REVIEW_SCHEMA })
  if (f) fin = Object.assign({}, rev, f, { gemini: rev.gemini })
}

// ---------------------------------------------------------------- povzetek (največ 20 vrstic)
const out = ['PISANJE končano.']
out.push(`pisci: ${wr.map(w => `vaje ${w.vaje.join(',')} (besede ${JSON.stringify(w.besede || {})}, osnutki ${w.preveri_osnutki_ok ? 'OK' : 'NAPAKE'})`).join(' | ')}`)
if (blocked.length) out.push(`POZOR: ${blocked.length} pisec ni pisal ali ima napake: ${blocked.flatMap(b => b.odprto || []).slice(0, 3).join('; ')}`)
if (!fin) {
  out.push('pregled: agent ni vrnil rezultata (glej STATUS.md in izhod/preveri.txt)')
} else {
  out.push(`preveri.py: ${fin.preveri_ok ? 'OK' : 'NAPAKE'} (napake ${fin.napake}, opozorila ${fin.opozorila}); popravkov ${fin.popravljenih ?? '-'}, krogov ${fin.krogov ?? '-'}${b3 ? ', sprožen B3' : ''}`)
  out.push(`gemini: ${fin.gemini}${fin.gemini === 'ok' ? ` (potrjenih ${fin.gemini_potrjenih ?? '-'}, zavrnjenih ${fin.gemini_zavrnjenih ?? '-'})` : ''}`)
  out.push(`docx: ${fin.docx || P + '/izhod/'}`)
  for (const o of (fin.odprto || []).slice(0, 5)) out.push(`odprto: ${o}`)
}
out.push(`pregled za avtorja: ${P}/KONCNI_PREGLED.md ; dnevnik: ${P}/STATUS.md`)
return out.join('\n')
