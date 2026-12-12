# Corpus of Early Medieval Legal Texts

This repository contains the software framework (scripts and metadata)
for working with a corpus of early medieval legal texts (5th-11th c.).

The source texts are not distributed here for copyright reasons (see
the "Copyright" section).

## Getting started

These instructions assume you have downloaded the repository to your
computer. If you have never used Python or Git, follow the steps in
order.

### Step 0. What to install

- **Python** (version 3.8 or newer). Download from
  https://www.python.org/downloads/ .
  On Windows, make sure to check "Add Python to PATH" at the bottom of
  the installer.
- **Git**. Download from https://git-scm.com/ .
- **VS Code** (Visual Studio Code) - a convenient code editor.

### Step 1. Clone the repository and open it

Open a terminal (Command Prompt or PowerShell on Windows) and run:

    git clone https://github.com/VLDK299/Corpus-of-Early-Medieval-Legal-Texts.git
    cd Corpus-of-Early-Medieval-Legal-Texts

Open this folder in VS Code (File -> Open Folder).

### Step 2. Create a virtual environment

A virtual environment isolates the project's libraries from the rest
of the system.

Windows (PowerShell):

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1

If PowerShell complains about the execution policy, run:

    Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass

macOS / Linux:

    python3 -m venv .venv
    source .venv/bin/activate

### Step 3. Prepare the source texts (important!)

Because of copyright, the repository does not include the texts
themselves. The scripts need them from somewhere, so you must add them
manually:

1. Create a `raw` folder in the project root.
2. Place `anglo_saxon_laws_DOE_2000.txt` there (available from the
   Dictionary of Old English).
3. Create the folder `texts/continental/continental_raw`.
4. Place the `.txt` files of the continental law codes there (see the
   editions listed in `metadata.tsv`).

The folders `texts/anglo_saxon/`, `texts/continental/`, and
`word_forms/` are created automatically by the scripts.

### Step 4. Build the corpus

Run these commands in the terminal, in order:

    # 1. Clean the sources and produce the corpus files
    python scripts/clean_doe.py
    python scripts/clean_latin.py

    # 2. Count tokens and word forms
    python scripts/count_tokens.py
    python scripts/word_forms.py

Note on `clean_latin.py`: by default the script does NOT overwrite
files that already exist in `texts/continental/`. If you have edited a
text by hand, re-running the script will print `SKIP` and keep your
version. To overwrite a specific file, use `--only <doc_id>`. To
overwrite everything, use `--force`. This is what makes manual edits
to the texts safe across runs.

### Step 5. Verify that everything works

    python scripts/validate.py

If you see `Result: OK` at the end, the corpus was assembled correctly
and is ready to use. (Older versions of the validator print the final
line in Russian as `Результат: OK`; both mean the same.)

The validator is designed to survive growth and manual edits:

- Adding or removing a text does NOT require editing the validator.
- Files in `texts/` or `word_forms/` that have no matching row in
  `metadata.tsv` (orphans) are reported as warnings, not errors.
- A missing `.txt` for an existing metadata row is reported as an
  error - that is a real inconsistency.
- If you want to pin the total number of tokens for regression
  purposes, pass `--expect-total-tokens <N>`.

## Queries (concordances and collocations)

The scripts are run from the VS Code terminal. Important: you must be
in the project root (where `metadata.tsv` and `texts/` live), and the
virtual environment (`.venv`) must be activated.

### Option A: via the VS Code Run and Debug panel

1. Open the Run and Debug panel (the triangle-and-bug icon on the
   left).
2. Choose a configuration from `.vscode/launch.json`.
3. Press F5. The output appears in the "Terminal" tab.
4. For a new word, copy a block in `.vscode/launch.json`, change
   `"name"` and `"args"`.

### Option B: from the terminal

Run the commands directly in the VS Code terminal.

| What you need        | Example command                                                   |
|----------------------|-------------------------------------------------------------------|
| A specific word form | `python scripts/concordance.py "wergeld" -i`                      |
| All spelling variants| `python scripts/concordance.py -V wergeld -i`                     |
| A pattern (regex)    | `python scripts/concordance.py '^werg[ei]ld\w*$' -r -i`           |
| A phrase (2+ words)  | `python scripts/concordance.py "si quis" -i -n 5000`              |
| Collocations         | `python scripts/collocations.py -V cyning -i --min-ll 3.84`       |
| Search in a horizon  | `python scripts/concordance.py -V wergeld -i --horizon II`        |
| Collocations horizon | `python scripts/collocations.py -V cyning -i -s insular --horizon III` |

Regex in PowerShell goes in single quotes. In double quotes, `$` may
be swallowed as a variable.

## Useful flags

### For concordance (concordance.py)

- `-s <subcorpus>` - restrict the search to one subcorpus. Valid
  values come from `subcorpora.tsv` (see "Subcorpora configuration"
  below), plus `both` (the default).
- `-n 5000` - how many lines to show (default 100).
- `--tsv` and `-o result.tsv` - save the result as a table for Excel.
- `-w 7` - context width in words (default 5).
- `--horizon II` or `--horizon II III` - filter by chronological
  horizon (see the section below).

### For collocations (collocations.py)

- `-n 5` - minimum co-occurrence frequency (default 3). Careful:
  for concordance, `-n` means "how many to show"; for collocations
  it means "minimum frequency".
- `-t 50` - how many collocates to display (default 100).
- `--min-ll 3.84` - drop statistically insignificant results
  (p < 0.05).
- `-m mi` or `-m tscore` - choose a metric (default LL).
- `--horizon II` or `--horizon II III` - filter by chronological
  horizon (see the section below).
- `-s <subcorpus>` - same as for concordance; valid values are read
  from `subcorpora.tsv`.

## Searching by chronological horizon

Both scripts support the `--horizon` filter, which restricts the
selection to one or more chronological horizons. Values: `I`, `II`,
`III`, `IV`. The flag may be given multiple times - all listed
horizons are then processed.

| Horizon | Dates    | Continental subcorpus                                                                  | Insular subcorpus                                              |
|---------|----------|----------------------------------------------------------------------------------------|----------------------------------------------------------------|
| I       | 475-599  | CodEur, EdTheod, LexSal (Pactus), LexRomBur                                            | -                                                              |
| II      | 600-700  | LexRib, EdRoth, LexVis                                                                 | LawAbt, LawHl, LawWiProl, LawWi, LawIneRb, LawIne              |
| III     | 700-900  | LexAlam, LexBaj, CapSax, CapPartSax, LegSax, LexFris, LexCham, LexThur                  | LawAfRb, LawAfEl, LawAf_1, LawAGu                              |
| IV      | 900-1087 | -                                                                                      | 63 insular documents                                           |

### Examples

    # wergeld, horizon II only (both traditions)
    python scripts/concordance.py -V wergeld -i --horizon II

    # cyning in horizons II and III (insular tradition)
    python scripts/concordance.py -V cyning -i -s insular --horizon II III

    # collocations of lex in horizon III (continental)
    python scripts/collocations.py -V lex -i -s continental --horizon III --min-ll 3.84

    # collocations of wergeld in horizon III (both traditions)
    python scripts/collocations.py -V wergeld -i --horizon III --min-ll 3.84

### Interpretation notes

- Asymmetric coverage. The continental subcorpus covers only horizons
  I-III; horizon IV is used to study the internal dynamics of the
  insular tradition. Direct comparison of horizons III and IV is
  limited by the chronological shift.
- Weight of LexVis. The Visigothic code (~38% of the whole corpus,
  ~47% of the continental subcorpus) belongs to horizon II. For
  aggregate statistics within horizon II, it is advisable to compute
  frequencies both with and without LexVis, to check whether it skews
  the figures.
- Header line. The `collocations.py` output header `# node=...` now
  includes a `horizons=...` field listing the horizons used (`all`
  if no filter is set). This makes runs unambiguous when saving to a
  file.
- Small texts. Texts under 200 tokens (e.g. LawWiProl, LawF, LawPax)
  technically fall into a horizon, but their normalized frequencies
  are unstable. Exclude them from aggregate figures.

## Collocation metrics reference

`collocations.py` prints a table with the following columns:

| Column    | Meaning                                                                                       |
|-----------|-----------------------------------------------------------------------------------------------|
| f_node    | How many times the queried node occurred in the corpus.                                        |
| N         | Total number of tokens in the subcorpus.                                                       |
| collocate | The neighbouring word.                                                                         |
| f_obs     | How many times the neighbour occurred next to the node (O11).                                  |
| f_exp     | How many times it would be expected by chance (E11).                                           |
| ll        | Log-likelihood (main significance metric). > 3.84 = p < 0.05, > 10.83 = p < 0.001.             |
| mi        | Mutual Information (strength of association). Inflated on rare words.                          |
| tscore    | T-score. Good for finding typical (frequent) associations.                                     |
| dice      | Dice coefficient. Symmetric, in [0, 1]. Convenient for comparing different nodes.              |

If `LL = n/a`, the node is too frequent (`et`, `si`) and the maths
does not converge. Use other metrics (`-m mi`).

## Spelling variants (-V)

Vulgar Latin and Old English produce many spelling variants
(`wergeld` / `wergild` / `weregild`). Instead of writing complex
regexes, use the `-V` flag.

It takes a base word and looks up all of its forms in `variants.tsv`.

`-V wergeld -i` will find `wergeld`, `wergild`, `weregeld`, etc.

To add a new word, open `variants.tsv` and append a row: the
`base_word` and a comma-separated list of `variants`.

`exact=yes` - match exact variants only (no case endings).
`exact=no` - match with any endings (adds `\w*`).

## Subcorpora configuration

The mapping from a subcorpus name to its directories is defined in
`subcorpora.tsv` at the project root:

    subcorpus     texts_dir     word_forms_dir  refs_dir          raw_dir
    insular       anglo_saxon   insular         anglo_saxon/refs
    continental   continental   continental                       texts/continental/continental_raw

The columns are tab-separated. Their meaning:

- `subcorpus` - the name used in `metadata.tsv` and as a value for
  `-s/--subcorpus` in `concordance.py` and `collocations.py`.
- `texts_dir` - where the cleaned texts live, under `texts/`.
- `word_forms_dir` - where frequency lists live, under `word_forms/`.
- `refs_dir` - optional, where `.refs.tsv` line-reference files live
  under `texts/` (used by the insular subcorpus).
- `raw_dir` - optional, where the raw texts for `clean_latin.py` are
  read from (relative to the project root).

If `subcorpora.tsv` is absent, the scripts fall back to built-in
defaults (the current `insular` and `continental`) and print a WARN.
This means the file is optional; but if you plan to grow the corpus,
adding it early is recommended.

### Adding a new subcorpus

1. Add a row to `subcorpora.tsv` with the new name and directories.
2. Create `texts/<texts_dir>/` and place the cleaned `.txt` files
   there (or add raw files and run `clean_latin.py --subcorpus
   <name>`).
3. Add corresponding rows to `metadata.tsv` with the same
   `subcorpus` value.
4. Re-run `count_tokens.py`, `word_forms.py`, `validate.py`.

No code changes are required. `concordance.py` and
`collocations.py` will accept `-s <new_name>` on the next run.

### Stability guarantees

- All scripts read `metadata.tsv` and other TSVs with `utf-8-sig`,
  so a BOM (for example after saving in Excel) does not break
  parsing.
- All scripts read `subcorpora.tsv` with `utf-8-sig` too.
- The writer of `metadata.tsv` (`count_tokens.py`) writes plain
  UTF-8 without a BOM, so the file remains clean for downstream
  tools.

## Project structure

- `raw/` - raw DOE source files (not committed).
- `texts/` - cleaned texts and line references.
- `word_forms/` - word frequency lists.
- `logs/` - reports (`tokens_report.tsv`, `word_forms_report.tsv`,
  `clean_latin_log.tsv`).
- `scripts/` - Python scripts.
- `metadata.tsv` - the main table of text attributes.
- `inventory.tsv` - the register of texts.
- `subcorpora.tsv` - the subcorpus directory map (see above).
- `variants.tsv` - spelling variants.
- `.vscode/launch.json` - Run and Debug buttons in VS Code.

## Internal documents

- `decisions.md` and `log.md` - working decision logs, not intended
  for publication.
- `.vscode/launch.local.json` and `launch.backup.json` - personal
  configurations, not committed.

## Copyright and licenses

This repository has a dual status:

1. The code (`scripts/`) and metadata (`*.tsv`) are distributed under
   the MIT license. You may freely use, modify, and redistribute the
   code, provided the original copyright notice is preserved (see
   the `LICENSE` file).
2. The source texts are NOT distributed. The Dictionary of Old
   English texts and several continental editions are protected by
   copyright. To work with the corpus, you must obtain the source
   files yourself.

## How to cite

If you use the scripts, metadata, or architecture of this corpus in
your research, please use the template in `CITATION.cff` (the
"Cite this repository" button on the right side of GitHub), or
cite as:

> Lebedev V. 2026. Corpus of Early Medieval Legal Texts: Framework
> and Metadata. GitHub.
> https://github.com/VLDK299/Corpus-of-Early-Medieval-Legal-Texts.