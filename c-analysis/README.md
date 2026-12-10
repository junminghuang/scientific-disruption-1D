# Stage C: from the statistical tables to the figures, SI tables and manuscript numbers

```bash
python3 ../code/download-data.py stat            # 0.8 GB: data-publish/data-stat/ (+ benchmarks.csv, manifest)
bash run-stage-c.sh                               # -> <workspace>/visualization/<run id>/<date>-*.pdf, <date>-numbers.tex, two SI tables
bash run-stage-c.sh --only figure1,main-puzzle    # a subset
COMPARE=/path/to/2026-11-21-numbers.tex bash run-stage-c.sh    # also compare the 37 regenerated macros with the manuscript's
```

A laptop needs a few minutes and about 3 GB of memory. On the first run the script pools the five-level Stage M tables
(by citation stratum) into a four-level cache next to `data-stat/` (`data-stat-pooled-reflen1-c1/`, regenerable).

| Program | Role |
|---|---|
| `2026-11-10-visualize.py` | the figure script of the submitted manuscript: Figures 1–4 and the team-size figure, SI figures, robustness figures, the two SI tables and `numbers.tex`; `--help` lists the figure names |
| `2026-08-15-visualize-openalex.py` | plotting library it builds on (panel functions, binning, colours from `code/disrupt.yaml`) |
| `2026-09-24-figure1.py` | Figure 1 panels (loaded by the figure script) |

### Inputs (all in `data-stat/`)

| Files | Produced by (Stage B) | Used for |
|---|---|---|
| `di-<source>-<window>[-replica-<r>]-long.csv.gz` (52) + `.stageF-busy/*.seeds` | Stage M | all mean-score curves; the seeds files are the replica lists of the pooled null tables (the script checks them) |
| `merged-groups-*.csv`, `cohort-check.csv`, `extra-slopes.csv` | merged-c | Figures 3–4 (citation-stratified curves), the slopes quoted in the text |
| `window-{2y,5y,10y,20y,30y,unrestricted}/stageH2-*.csv(.gz)`, `window-unrestricted-ref10/` | Stage H2 | Figure 4 ROC/AUC, the AUC robustness figures, the SI AUC table |
| `award-teamsize-{summary,by-group,papers}.csv` | award statistics | Figure 1a |

### Outputs

`<workspace>/visualization/<run id>/<date>-{figure1, main-puzzle, main-diagnose-debias, main-validation, main-teamsize-D}.pdf`
(main text), `<date>-SI-*.pdf` (SI and robustness figures), `<date>-si-reflen-teamsize-regression.tex` (SI regression
table), `<date>-si-validation-robustness.tex` (SI AUC table incl. the weighted-1D column), `<date>-numbers.tex`
(every number quoted in the manuscript as a LaTeX macro). Figures are redrawn from the tables; they are not expected to
be byte-identical to the submitted PDFs (fonts, dates), the numbers are.

### Verified for this release

Run on the published `data-stat/` with Python 3.14 / pandas 3.1 / matplotlib 3.11: all 14 figures drawn; the 37 macros
of `numbers.tex` identical to the manuscript's `2026-11-21-numbers.tex`; the SI AUC table identical to the submitted
table (si:tab:validation-robustness) including the weighted-1D column; the SI regression table identical.

### Changes from the production script

Default input folders point at the published `data-stat/` names (`window-2y` … instead of the dated cluster folders),
the two sibling modules are loaded from this folder, `disrupt.yaml` from `../code/`, and `validation_robustness_tex`
emits the weighted-1D column of the submitted SI table. No plotting or statistics code was altered.
