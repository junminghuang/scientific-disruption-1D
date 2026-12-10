# Stage B: from the paper-level scores to the statistical tables

Reproduces the statistical tables (`data-stat/`) from the paper-level data (`data-raw/`) with the unchanged production programs.

```bash
python3 ../code/download-data.py raw          # 36 GB  (or: raw --parts 0 for a one-tenth smoke test)
bash run-stage-b.sh                            # rebuild -> benchmarks -> Stage M -> merged-c -> Stage H2 -> award statistics
python3 compare-with-published.py --date <today>     # every regenerated table against data-stat/, number by number
```

| Step | Program | Reads | Writes |
|---|---|---|---|
| rebuild | `rebuild-intermediate-from-data-raw.py` (new) | `data-raw/*.parquet` | `data-intermediate/{citation-network/paper-meta, citation-network/sciscinet-builtin, dscore/..., dscore-exact-1D/..., dscore-exact-1D-shuffled/...}` — the production folder layout, column names and run-folder names, so the programs below find their inputs as on the cluster |
| benchmarks | `split-benchmarks.py` (new) | `data-raw/benchmarks.csv` | `data-ground-truth/<benchmark>.csv` (six files) |
| Stage M | `2026-11-20-StageM-collect-citation-strata.{py,sh}` | the rebuilt tree | `data-intermediate/evaluation/<date>/di-<source>-<window>[-replica-<r>]-long.csv.gz` + `.stageF-busy/*.seeds`: grouped (sum, sum of squares, count) of every score by domain × decade × team size × reference count × in-network citers, for DI, exact 1D, weighted 1D, the SciSciNet score, and the ten null replicas (per replica and pooled) |
| merged-c | `2026-11-21-merged-c-groups-reflen1-v5.py` + `2026-10-30-design-table-analysis.py` | the Stage M tables | `evaluation/<date>-merged-c-groups-reflen1-v5/*.csv`: the citation-stratified curves and slopes of Figures 3–4 |
| Stage H2 | `2026-10-29-StageH2-exact-1D.{py,sh}` (+ `tests/`) | the rebuilt tree, `data-ground-truth/` | `validation/<date>-exact1D/<date>-<window>/stageH2-*.csv`: benchmark AUCs and ROC curves of DI, 1D, weighted 1D, reference count, citations (six windows; and the reflen ≥ 10 sample) |
| award | `2026-09-29-award-teamsize.py` | `paper-meta`, `data-ground-truth/` | `nobel-teamsize/<date>-award-teamsize-*.csv`: team sizes of award-winning papers vs their domain × decade cohort (Figure 1a) |

The published `data-stat/` is this output with the date prefixes removed and the Stage H2 folders renamed
`window-2y … window-unrestricted`, `window-unrestricted-ref10`.

### `data-raw` columns and their production names

| `data-raw` column | production column | meaning |
|---|---|---|
| `openalex_id` | `paper_id` (index) | `W` + the OpenAlex work id; the community of a paper is `paper_id % 100`, its published part `paper_id % 10` |
| `teamsize` | `teamsize` | number of authors |
| `reference_count` | `reflen` | length of the OpenAlex reference list (`referenced_works`) |
| `citation_count` | `citation_count` | OpenAlex `cited_by_count` (snapshot, all sources); the cohort filter "cited at least once" |
| `network_outdegree`, `network_indegree` | same | references / citers inside the article-only citation network |
| `domain`, `pub_year` | same | OpenAlex top-level domain (empty when unknown), publication year |
| `DI` | `sciscinet_disruption` | SciSciNet V2's published disruption index (null when the paper is not in SciSciNet) |
| `DI_HX`, `N_F`, `N_B`, `N_R` | `D_diInf`, `ita_diInf`, `tau_diInf`, `kappa_diInf` | our DI and its three counts, unrestricted window; `DI_HX_<W>y`, `N_*_<W>y` (SI file) = windows of W years |
| `oneD`, `oneD_<W>y` | `oneDu_diInf`, `oneDu_di<W>` | exact uniform 1D |
| `oneD_weighted` (SI, randomized files) | `oneDwc_diInf` | exact citation-weighted 1D, unrestricted window |
| `N_F + N_B` | `citers_<W>` | in-network citers (the citation stratum of Stage M) |

Rows: the 87,637,768 OpenAlex works with at least one author and at least one reference (`teamsize > 0`, `reflen > 0`),
the population every program here starts from. The manuscript's analysis cohort (domain known, published by 2019,
`citation_count ≥ 1`, at least one in-network citer, DI defined) has 53,162,290 papers; the text quotes 53,162,256,
the sum of per-cell counts that Stage M writes with four significant digits.

### Scale, smoke test, known limits

* Full run: `rebuild` writes ~40 GB (about 3 minutes per part, streaming, < 2 GB of memory); Stage M reads every
  community for 7 sources × up to 6 windows (hours on one core; the Slurm driver `2026-11-20-StageM-collect-citation-strata.sh`
  runs it as a 40-task array); Stage H2 and the award statistics take minutes.
* `PARTS=0 bash run-stage-b.sh` rebuilds communities 0, 10, …, 90 only (3.6 GB download). Stage M then runs on community 0,
  merged-c on whatever Stage M produced, the award statistics on community 0; Stage H2 **aborts by design** when the corpus
  is incomplete ("only 10/100 communities present — window ABORTED"), which is the correct behaviour on a partial rebuild.
* The citation-weighted 1D at finite windows was computed on the cluster but is not used in the paper and is not
  published; `rebuild-intermediate-from-data-raw.py` writes those columns as NaN. The published finite-window Stage H2
  tables (`data-stat/window-2y` … `window-30y`) therefore contain weighted-1D rows that a rerun cannot regenerate; every
  other row can.
* Merged-c reproduces the six published `merged-groups-*.csv` / `cohort-check.csv` / `extra-slopes.csv` exactly from the
  published Stage M tables (`--stat-folder data-publish/data-stat`), which is how it was checked for this release.
* `compare-with-published.py` names every exception it applies: the finite-window weighted-1D tables and rows, the two
  percentile columns of the builtin table (the production percentile reference set included SciSciNet-matched papers that
  `data-raw` does not carry), and the corpus-membership fields of the award statistics (same reason). Everything else, including
  every count, must agree exactly.
* One run = one fresh set of outputs: `run-stage-b.sh` refuses to start when any of its output paths exists (`OVERWRITE=1`
  removes them first), snapshots and verifies the released source tree and executes the snapshot.
