# ai-lab-report-workflow

An agentic workflow that turns a folder of lab sources (instructions, scanned handwritten notes, photos, measurements) into a Word report (.docx) with real cross-references, numbered captions and equations.

The point is the division of labour: deterministic scripts do everything a script can do, agents read the sources once and write the text, a second model reviews the draft, and the author confirms uncertain numbers before anything is written. Fixing a wrong number is a one-line edit and a rebuild, with no agent involved.

## Workflow

```mermaid
flowchart LR
  S[Source folder] --> P[pripravi.py<br/>index, text, images]
  P --> A[Agent: preparation<br/>values book, questions]
  A --> Q[VPRASANJA.md<br/>author answers]
  Q --> G[preveri.py --vrata<br/>gate: unconfirmed values]
  G --> W[Agents: writing<br/>1-2 writers in parallel]
  W --> R[Review by a second model<br/>+ independent Gemini pass]
  R --> B[build_docx.py + preveri.py]
  B --> D[.docx + KONCNI_PREGLED.md]
  D --> F[Author review]
  F -->|number| V[edit vrednosti.yaml, rebuild]
  F -->|text| E[edit draft, rebuild]
```

Stages in order: preparation, questions, gate, writing, review by a second model, fixes. A single run uses at most four agents.

1. **Preparation** (`tools/pripravi.py`, no agent): copies sources into `_porocilo/` with ASCII names, writes an index, extracts PDF text once, renders scanned pages.
2. **Values book** (agent 1): reads the sources once, records every measured value with its source and a reliability grade in `zapiski/vrednosti.yaml`, crops unclear handwritten numbers, and writes at most ten questions to `VPRASANJA.md`.
3. **Questions**: the author confirms or corrects uncertain values and assumptions (hourly rate, time per measurement point, and so on).
4. **Gate** (`tools/preveri.py --vrata`): writing does not start while any value is unconfirmed or any assumption is null.
5. **Writing** (agents 2-3): drafts in Markdown with markup for figures, tables, equations and references. Measured numbers can only be inserted as `{val:id}`.
6. **Review** (agent 4): runs an independent Gemini pass (read-only, optional), checks each finding against the sources, builds the .docx, runs the checker and fixes errors, at most two rounds.
7. **Fixes**: a wrong number is a one-line change in `vrednosti.yaml` plus a rebuild; text changes go into the Markdown draft.

## Quick start

Requirements:

- Python 3, standard library only
- macOS for `pripravi.py` (`sips`, `textutil`)
- `pdftotext` and `pdftoppm` (poppler)
- an agent runtime that provides the `agent`, `parallel` and `phase` functions to `workflow/porocilo-v1.js` (written for the Claude Code Workflow tool)
- optional: the `agy` CLI for the independent Gemini review (the step is skipped without it)

```bash
export ZPW_REPO=/path/to/this/repository   # shell shortcut for the commands below

# 1. prepare the project folder next to the sources
python3 "$ZPW_REPO/tools/pripravi.py" "/path/to/sources"

# 2. fill in _porocilo/PROJEKT.yaml (see templates/PROJEKT.primer.yaml), then run the workflow:
#    args: { repo, projekt: "<_porocilo>", mode: "priprava" }  -> VPRASANJA.md
#    `repo` (path to this repository) is a required argument; the ZPW_REPO environment variable is an optional
#    fallback that only works if the agent runtime exposes `process.env` to the script
# 3. answer VPRASANJA.md, then check the gate
python3 "$ZPW_REPO/tools/preveri.py" "/path/to/sources/_porocilo" --vrata

# 4. run the workflow with mode: "pisanje"; the result is _porocilo/izhod/*.docx

# after any manual change
python3 "$ZPW_REPO/tools/build_docx.py" --projekt "/path/to/sources/_porocilo/PROJEKT.yaml"
python3 "$ZPW_REPO/tools/preveri.py" "/path/to/sources/_porocilo"
```

Try the toolchain first, without any sources or API keys (clean clone, one command):

```bash
git clone https://github.com/matejvales/ai-lab-report-workflow.git && cd ai-lab-report-workflow && python3 tools/regresija.py
```

The step-by-step procedure is in `skill/SKILL.md`.

## Repository structure

| Path | Content |
|---|---|
| `tools/pripravi.py` | source folder to `_porocilo/` (ASCII names, index, text, images, project skeleton) |
| `tools/build_docx.py` | Markdown drafts with markup to .docx: SEQ captions, REF cross-references, bookmarks, OMML equations, table of contents |
| `tools/preveri.py` | single checker: `--vrata` (gate), `--osnutki` (drafts), `--docx` (built document) |
| `tools/gemini_pregled.sh` | independent read-only review through the `agy` CLI |
| `tools/regresija.py` | regression test of the builder on `examples/demo/` |
| `tools/miniyaml.py` | small YAML parser, no dependencies |
| `workflow/porocilo-v1.js` | workflow script, two runs: `priprava` and `pisanje` |
| `templates/` | writing rules, `PROJEKT.yaml` and questions examples, markup reference, review prompt |
| `skill/SKILL.md` | procedure for an agent that drives the workflow |
| `examples/demo/` | fictional example project (three exercises, values book) used by the regression test |
| `docs/` | `ARCHITECTURE.md` (design and decisions), `CHANGELOG.md` |

## Verification

```bash
python3 tools/preveri.py <_porocilo> --osnutki --docx      # checks on a project
python3 tools/regresija.py                                 # builder regression, works on a clean clone
```

`preveri.py` checks markup leftovers, missing figure files, unknown or late references, reference order, caption length, equation length, forbidden words, decimal points and units, word counts per exercise, and, for a built .docx, field and bookmark consistency. `regresija.py` copies `examples/demo/` to a temporary directory, creates small grey PNG placeholders for the figures (standard library only), builds the .docx, expects 5 figures, 4 tables, 10 equations and no reference without a bookmark, and runs `preveri.py` on the result (0 errors required). It prints `REGRESIJA OK` and exits 0 on success. Pass an empty directory as an argument to keep the output.

## Example output

`examples/demo/` is a fictional project with three short exercises (NTC thermistor calibration, RC step response, repeated-measurement statistics). The regression run turns it into `izhod/demo.docx`: a cover page, two parts, a table of contents, three exercises with numbered captions, 10 numbered display equations plus inline math (25 OMML objects in total), 37 live REF cross-reference fields with bookmarks, and values taken from `zapiski/vrednosti.yaml` through `{val:id}`. A rendered screenshot is not included because it needs a word processor.

## Language

The tool produces reports in Slovenian. Prompts, writing rules, markup messages and the example drafts are in Slovenian; the code and this README are not tied to it, but changing the report language means translating `templates/` and the prompts in `workflow/porocilo-v1.js`.

## Limitations

- Preparation uses macOS tools (`sips`, `textutil`); other systems need replacements.
- The workflow script depends on an agent runtime with `agent`, `parallel` and `phase`; it was not run on anything else.
- Reading handwriting is the weakest step. The design reduces the risk (reliability grades, crops, author confirmation, gate) but does not remove it.
- The independent review sends sources and drafts to a third-party service. Use it for lab reports only, never for private or financial data.
- Output is a single .docx layout (cover page, parts, table of contents); other layouts need changes in `build_docx.py`.

## Rolling back

- List versions (once tags exist): `git tag`
- Inspect a version: `git checkout <tag>`; to work from it: `git switch -c fix <tag>`
- Undo one change and keep history: `git revert <hash>`

Images, .docx, .pdf and `_arhiv/` are not tracked (`.gitignore`).

## License

MIT, see `LICENSE`.
