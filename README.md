# Large scientific teams are more, not less, disruptive — code

Code and data for

> Junming Huang and Yu Xie. *Large scientific teams are more, not less, disruptive.* (manuscript, 2026; arXiv:2610.07329)

The repository holds the complete analysis code. The data (37 GB) are hosted at
**<https://www.junminghuang.com/disrupt/>** and described in [Data](#data) below.

| Folder | What it does | Starts from | Runs on |
|---|---|---|---|
| `demo/` | how the exact 1D is computed, on a 10-paper toy network (the worked example of the paper) | the toy CSV in the folder | a laptop, seconds |
| `a-computation/` | **A → B**: from the OpenAlex and SciSciNet dumps to the paper-level scores of 87.6 million papers | the raw dumps (not redistributed) | a Slurm cluster, thousands of node-hours |
| `b-collect/` | **B → C**: from the paper-level scores to the statistical tables | `data-raw/` (36 GB download) | a workstation, hours |
| `c-analysis/` | **C → E**: from the statistical tables to every figure, SI table and number of the manuscript | `data-stat/` (0.8 GB download) | a laptop, minutes |
| `code/` | shared library (`utils.py`, `common.py`), the experiment configuration `disrupt.yaml`, the data downloader | | |

Most readers want **C → E**: download `data-stat/` (every file is linked in [DATA-FILES.md](DATA-FILES.md)) and regenerate the figures. Readers who want to audit the statistics
re-run **B → C** on `data-raw/`. **A → B** is published so that every computation can be read and re-run; it is not a
laptop job (see `a-computation/README.md`).

## Installation

**System requirements.** Any Linux or macOS machine with Python 3.12 and conda (or pip); no non-standard hardware. The
release was tested on Linux (the production runs on the Slurm cluster of Princeton University, the B → C smoke test and the
C → E reproduction on an Ubuntu workstation). `demo/` and C → E run on a laptop (C → E needs the 0.8 GB `data-stat/`
download and about one minute); B → C needs 36 GB of download, about 50 GB of free disk and several hours on one core;
A → B is the production computation on the full OpenAlex dump (thousands of core-hours, Slurm drivers included).
Installation takes a few minutes (`conda env create`); the demo runs in under one second.

```bash
git clone https://github.com/junminghuang/scientific-disruption-1D.git
cd scientific-disruption-1D
conda env create -f environment.yml          # Python 3.12.7, numpy 1.26.4, pandas 2.2.2, scipy 1.14.1, matplotlib 3.9.2, pyarrow 19
conda activate disruptive
python3 demo/OneD.py                         # no data needed
```

`environment.yml` pins the versions of the production runs. Under newer versions (Python 3.14 / pandas 3.1 / pyarrow 26 /
matplotlib 3.11) the C → E path regenerated all 37 manuscript numbers identically, and the B → C programs ran on one tenth
of the data; a full B → C rerun under either environment has not been performed (see the verification table below).

### The data workspace

All programs read and write under one **workspace** folder, `DISRUPT_PROJECT_ROOT`. By default it is the repository root,
so after cloning you only download the data into it:

```
<workspace>/
  data-publish/data-stat/        downloaded (C → E input)                 code/download-data.py stat
  data-publish/data-raw/         downloaded (B → C input)                 code/download-data.py raw
  data-ground-truth/             written by b-collect/split-benchmarks.py (from data-raw/benchmarks.csv)
  data-intermediate/             written by B → C (rebuilt paper-level tree, regenerated tables)
  visualization/                 written by C → E (figures, SI tables, numbers.tex)
  experiment/                    run archives: every execution stores the exact script, a log and metadata here
```

To keep the data elsewhere: `export DISRUPT_PROJECT_ROOT=/big/disk/disrupt` before running anything. The shell drivers
source `code/env.sh`, which also reads `DISRUPT_CONDA_SH` / `DISRUPT_CONDA_ENV` / `DISRUPT_MODULE` (how to activate the
environment inside a batch job; unset = use the `python3` on `PATH`).

## Data

**Every data file has its own download link in [DATA-FILES.md](DATA-FILES.md)** (257 files, full URLs, sizes and sha256).
The files are plain downloads from `https://www.junminghuang.com/disrupt/`, no login. The three files most readers start with:

* <https://www.junminghuang.com/disrupt/data-raw/main-part-0.parquet> — the paper-level table, first of ten parts (258 MB)
* <https://www.junminghuang.com/disrupt/data-raw/benchmarks.csv> — the six curated breakthrough benchmarks (0.2 MB)
* <https://www.junminghuang.com/disrupt/2026-12-09-data-publisher-manifest-merged.json> — sizes and sha256 of all files (1.5 MB)

Layout and sizes:

```
data-raw/   main-part-{0..9}.parquet                     10 files x 258 MB    paper-level, real citation network
            SI-part-{0..9}.parquet                       10 files x 750 MB    paper-level, finite citation windows and weighted 1D
            randomized-replica-{0..9}-part-{0..9}.parquet 100 files x 259 MB   paper-level, the ten degree-preserving randomized networks
            benchmarks.csv                               0.2 MB               the six curated breakthrough benchmarks (1,939 rows)
data-stat/  136 files, 0.8 GB                            every statistical table behind the figures (see c-analysis/README.md)
2026-12-09-data-publisher-manifest-merged.json    bytes and sha256 of every file above
```

Part *k* of a paper-level table holds the papers whose OpenAlex id ends in the digit *k*; the ten parts together are one
table of 87,637,768 papers (OpenAlex works with at least one author and at least one reference). Column definitions are
in `b-collect/README.md` and in `a-computation/2026-12-09-data-publisher.py` (the program that wrote the files).

**Download with verification** (fetches by the manifest, checks every sha256, resumes an interrupted download):

```bash
python3 code/download-data.py --list              # inventory and sizes
python3 code/download-data.py stat                # 0.8 GB: data-stat/, benchmarks.csv, the manifest   -> enough for C -> E
python3 code/download-data.py raw --parts 0       #  3.6 GB: one tenth of data-raw                        -> B -> C smoke test
python3 code/download-data.py raw                 # 36 GB: all of data-raw                                -> B -> C
python3 code/download-data.py all --dest /big/disk/disrupt/data-publish
```

**Download by hand**: open the links in [DATA-FILES.md](DATA-FILES.md), or with any HTTP client, e.g.

```bash
mkdir -p data-publish/data-raw
curl -L -o data-publish/data-raw/main-part-0.parquet https://www.junminghuang.com/disrupt/data-raw/main-part-0.parquet
curl -L -o data-publish/manifest.json https://www.junminghuang.com/disrupt/2026-12-09-data-publisher-manifest-merged.json
sha256sum data-publish/data-raw/main-part-0.parquet      # compare with "files" -> "data-raw/main-part-0.parquet" -> "sha256"
```

Keep the folder layout (`data-publish/data-raw/...`, `data-publish/data-stat/...`) when downloading by hand: the programs look
for the files there. The `data-stat/` folder contains hidden files (`.stageF-busy/*.seeds`, the replica lists of the pooled
null tables) that browsers and `wget -r` skip; they are listed in DATA-FILES.md and fetched by `download-data.py`.

Reading a paper-level table in Python:

```python
import pandas as pd
main = pd.read_parquet('data-publish/data-raw/main-part-0.parquet')        # 8.8 M rows: openalex_id, teamsize, domain, pub_year,
# reference_count, citation_count, network_outdegree, network_indegree, oneD, DI, DI_HX, N_B, N_F, N_R
```

## Reproduction paths

**C → E (figures and numbers).** `bash c-analysis/run-c-to-e.sh` reads `data-stat/` and writes the five main-text figures,
the SI figures, two SI tables and `numbers.tex` (the 37 numbers quoted in the manuscript) to `visualization/`.
`COMPARE=<path to the manuscript's numbers.tex> bash c-analysis/run-c-to-e.sh` prints a macro-by-macro comparison.

**B → C (statistics).** `bash b-collect/run-b-to-c.sh` rebuilds the production intermediate tree from `data-raw/`
(`rebuild-intermediate-from-data-raw.py`, the only new program on this path) and then runs the unchanged production
programs: Stage M (grouped statistics by domain × decade × team size × reference count × citation stratum, for every
score, window and null replica), the merged-c analysis (the citation-stratified curves of Figures 3–4), Stage H2
(benchmark AUCs) and the award team-size statistics (Figure 1). `python3 b-collect/compare-with-published.py --date <date>`
compares every regenerated table with `data-stat/`. `PARTS=0 bash b-collect/run-b-to-c.sh` is a one-tenth smoke test.

**A → B (scores).** `bash a-computation/run-a-to-b.sh` prints the twelve steps with their exact commands, inputs,
outputs and resource use; each step is a production program with a Slurm driver.

## What was verified for this release, and what was not

| Path | Verified | Not verified |
|---|---|---|
| demo | `OneD.py` runs; 1D of paper 4 = 0.0250 as in the worked example | — |
| C → E | full run on the published `data-stat/` (Python 3.14, pandas 3.1, matplotlib 3.11): 14 figures, both SI tables, `numbers.tex` with all 37 macros identical to the manuscript's `2026-11-21-numbers.tex`; the SI AUC table identical to the submitted one including the weighted-1D column | byte identity of the PDFs (fonts, dates) |
| B → C | `rebuild-intermediate-from-data-raw.py` on one tenth of `data-raw/` (part 0: communities 0, 10, …, 90), then Stage M on community 0 (all 52 tables produced, same columns as the published ones, counts exactly 1.00 % of the published totals), the award statistics on community 0, Stage H2's partial-corpus refusal; merged-c on the published Stage M tables reproduces the six published merged-c tables exactly | a full ten-part rebuild and the full Stage M / Stage H2 run (36 GB download, ~40 GB rebuilt, hours); the regenerated tables were therefore not compared with `data-stat/` beyond structure and counts |
| A → B | every program compiles and its driver parses; the data publisher (A12) is the program that produced the published files (run on the cluster 2026-12-09) | any recomputation from the OpenAlex / SciSciNet dumps |

So: the figures and numbers of the manuscript are reproduced from the published statistics; the statistics are
reproduced from the published paper-level data by construction (unchanged programs on a faithfully rebuilt input tree,
tested on one tenth of the data); the paper-level data are the cluster output of the published programs.

## What was changed for publication

The scientific programs are the production files, under their original dated names. The release changes only how
they find their inputs: cluster paths and host names became `DISRUPT_PROJECT_ROOT`-relative paths, `module load` /
`conda activate` lines became `disrupt_activate` (`code/env.sh`), personal identifiers were removed, and the two
newest input locations (the published `data-stat/` folder names) were added to the figure script. One substantive addition: the
SI table of benchmark AUCs now also emits its weighted-1D column, which the submitted table carries but the
2026-11-10 formatter did not (`c-analysis/2026-11-10-visualize.py`, `validation_robustness_tex`).

New programs written for the release: `code/download-data.py`, `code/env.sh`, `a-computation/a1-extract-citing-edges.py`,
`b-collect/rebuild-intermediate-from-data-raw.py`, `b-collect/split-benchmarks.py`, `b-collect/compare-with-published.py`,
`code/archive.py` (execution record of the small programs), and the three `run-*.sh` drivers. The two
workstation drivers snapshot the released source tree, verify the snapshot and execute it, log to
`experiment/<date>-{b-collect,c-analysis}/`, and refuse to write into outputs of an earlier run.

## Licence

Code: MIT (`LICENSE`). Data: CC BY 4.0; the `DI` column of `main-part-*.parquet` is SciSciNet V2's published disruption
score (BSD-3-Clause-Clear, Northwestern University / Kellogg CSSI), redistributed with attribution. OpenAlex is CC0.

## Contact

Junming Huang, Princeton University.
