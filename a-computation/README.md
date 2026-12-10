# Stage A: from the raw dumps to the paper-level scores

The programs that computed the paper-level data (`data-raw/`) for the paper, under their original dated names, with their Slurm drivers. Only the
input and output locations were parameterised; the algorithms are untouched.
`bash run-stage-a.sh` prints the twelve steps below with the exact commands, inputs, outputs and resource use.

| Step | Program(s) | Input → output |
|---|---|---|
| A1 citing edges | `a1-extract-citing-edges.py` → `process_directory` of `2024-10-17-build-citing-database.py` | OpenAlex works JSONL (`OPENALEX_WORKS_DIR`) → `data-intermediate/citation-csv/<ddd>-citing.csv` (1,000 files) |
| A2 paper metadata | `2026-02-11-extract-paper-meta.{py,sh}` | works JSONL → `data-extracted/*.parquet` (authors, reference-list length, year, cited_by_count, domain, field) |
| A3 citation matrices | `2025-10-15-build-citation-matrices.{py,sh}` | A1 → `citation-network/{paper2local, citer-<dd>/citation-<dd>-<dd>-{csr,csc,T-csc}.npz}` (community = id % 100) |
| A4 community metadata | `2026-01-27-prepare-community-paper-meta.{py,sh}` | A2 + A3 → `citation-network/paper-meta/paper-meta-<dd>.parquet` (adds network in/out-degree) |
| A5 publication years | `2026-07-17-prepare-openalex-pubyear.py` | A4 → `citation-network/pub-year/*.npy`, `community_sizes.json` |
| A6 SciSciNet DI | `sciscinet/2026-06-26-Stage{A,B,C}-*.{py,sh}` then `2026-07-17-transfer-ssn-builtin-to-openalex.py` | SciSciNet V2 (`SCISCINET_DATA_DIR`) → `citation-network/sciscinet-builtin/builtin-<dd>.parquet` (the published disruption score, joined on the shared paper id) |
| A7 DI (ours) | `2026-08-15-StageE-compute-multiwindow-disrupt.py`, driver `2026-08-15-StageE-openalex.sh` (`ALGORITHM=nature2019`) | A3–A5 → `dscore/di-multi-nature2019-<date>/dscore-community-<i>.parquet`: D, N_F (ita), N_B (tau), N_R (kappa) at windows 2, 5, 10, 20, 30 years and unrestricted |
| A8 in-degrees | `2026-10-26-StageK-weighted-1D.{py,sh}`, `--mode=indegree` | A3 → `dscore/network-indegree/indegree-<dd>.npy` (weights of the weighted 1D) |
| A9 exact 1D | `2026-10-26-StageJ-exact-1D.{py,sh}` (imports the Stage E module) | A3–A5 + A8 → `dscore-exact-1D/<date>/dscore-community-<i>.parquet`: exact uniform 1D and citation-weighted 1D, six windows |
| A10 randomized networks | `2025-10-22-shuffle-citation-network.{py,sh}` | A3 → `citation-network-shuffled/replica-<r>/` (degree-preserving stub permutation; ten replicas) |
| A11 null scores | Stage E driver with `ALGORITHM=shuffledDI REPLICA=<r>`; `2026-10-30-StageL-shuffled-1D.sh` (Stage K in-degree + Stage J on the replica) + `2026-10-30-StageL-check-shuffled-1D.py` | A10 → `dscore/di-multi-shuffledDI-<date>-replica-<r>/`, `dscore-exact-1D-shuffled/<date>/replica-<r>/` (unrestricted window) |
| A12 export | `2026-12-09-data-publisher.{py,sh}` | A4, A6, A7, A9, A11 → `data-publish/data-raw/*.parquet`, `benchmarks.csv`; the statistical tables → `data-publish/data-stat/` |

Stage E writes per-batch shards (`dscore-community-<i>-batch-*.parquet`); the consolidate phase of Stage M (`b-collect/2026-11-20-StageM-collect-citation-strata.py`, its first task) compacts them into `dscore-community-<i>.parquet` + `.done`, as in production; Stage J consolidates itself (`--mode=consolidate`). The export (A12) reads consolidated files only.

Stage E also contains the `algo1` / `algo4` branches (a Monte-Carlo 1D and the reference-balancing variant); neither is
used by the published results, which rely on the exact 1D of Stage J. `2024-10-17-build-citing-database.py` also holds an
HDF5 conversion that is not part of the pipeline.

## Running

The drivers were written for a Slurm cluster: run on a login node they copy themselves into a run folder and `sbatch`
an array; inside a job they do the work and exit. Each step checks the previous step's outputs. Settings come from
the environment (`../code/env.sh`):

```bash
export DISRUPT_PROJECT_ROOT=/scratch/<you>/disrupt           # workspace, needs ~3 TB for the intermediate files
export OPENALEX_WORKS_DIR=/data/openalex-snapshot/data/works   # OpenAlex works dump (JSONL .gz; the paper used 2025-02-27)
export SCISCINET_DATA_DIR=/data/sciscinet-v2                 # SciSciNet V2 parquet files (sciscinet_papers.parquet, ...)
export DISRUPT_MODULE=anaconda3/2025.6 DISRUPT_CONDA_SH=/path/to/conda.sh DISRUPT_CONDA_ENV=disruptive   # or leave unset
export DISRUPT_LOGIN_NODE=1                                  # if your login node is not recognised by is_login_node
STEP=A7-DI bash run-stage-a.sh                               # prints the command; then run it
```

Resource use (production logs, della, 2026): A1 ~1 day on one core; A3 8 cores × 8 h; A7 an array of 150 jobs × 2 cores,
each under 24 h; A9 140 jobs × 2 cores × ~6 h; A10 ~1 h per replica; A11 per replica as A7 (unrestricted window only) plus
A9-sized Stage L; A12 121 jobs × 2 cores under 1 h. Intermediate storage ~3 TB (matrices and per-community score
tables); the published `data-raw/` is 36 GB.

Data sources: OpenAlex (CC0, <https://openalex.org>), snapshot of 27 February 2025; SciSciNet V2
(<https://github.com/kelloggcssi/SciSciNet>, BSD-3-Clause-Clear), parquet drop of 10 February 2026. Neither is
redistributed here.
