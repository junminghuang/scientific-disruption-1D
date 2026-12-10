#!/bin/bash
# Stage A: the computation chain from the raw OpenAlex / SciSciNet dumps to the paper-level scores (data-raw/), as it was
# run for the paper. This is a SEQUENCED GUIDE with the exact commands; each step is a production program with its own
# Slurm driver (kept beside it, paths parameterised). The whole chain is a cluster job of several thousand node-hours
# and needs ~3 TB of intermediate storage; it is published so that every step can be read and re-run, not because a
# referee is expected to repeat it. Resource figures are from the production logs (experiment/ metadata, 2026).
#
# Configuration (environment, see ../code/env.sh):
#   DISRUPT_PROJECT_ROOT   workspace (default repository root)       OPENALEX_WORKS_DIR   OpenAlex works dump (JSONL .gz)
#   SCISCINET_DATA_DIR     SciSciNet V2 parquet files                 DISRUPT_MODULE / DISRUPT_CONDA_SH / DISRUPT_CONDA_ENV
# Each driver submits itself with sbatch when run on a login node (is_login_node, or DISRUPT_LOGIN_NODE=1) and runs the
# workload when it finds itself inside a Slurm job. `STEP=<name> bash run-stage-a.sh` prints the command of one step;
# `bash run-stage-a.sh` lists them all. Nothing here runs unattended: the steps depend on each other's completion.
set -o pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source "$HERE/../code/env.sh"
R=$DISRUPT_PROJECT_ROOT
I=$R/data-intermediate
step () { local name=$1; shift; if [ -z "$STEP" ] || [ "$STEP" = "$name" ]; then printf '\n[%s]\n' "$name"; printf '  %s\n' "$@"; fi; }

step A1-citing-edges \
  "python3 $HERE/a1-extract-citing-edges.py --openalex-works \${OPENALEX_WORKS_DIR} --out-folder $I/citation-csv" \
  "# 1,000 grouped CSVs (<ddd>-citing.csv); ~1 day, 1 core, 60 GB. Slurm driver: 2024-10-17-build-citing-database.sh"
step A2-paper-meta \
  "bash $HERE/2026-02-11-extract-paper-meta.sh" \
  "# OpenAlex works -> $R/data-extracted/*.parquet (teamsize, reference-list length, pub_year, cited_by_count, domain, field, HHI); 8 cores, ~3 h"
step A3-matrices \
  "bash $HERE/2025-10-15-build-citation-matrices.sh" \
  "# A1 CSVs -> $I/citation-network/{paper2local,citer-<dd>/}: 100x100 CSR/CSC/T-CSC shards (community = id % 100); 8 cores, ~8 h"
step A4-community-meta \
  "bash $HERE/2026-01-27-prepare-community-paper-meta.sh" \
  "# A2 + A3 -> $I/citation-network/paper-meta/paper-meta-<dd>.parquet (adds network_outdegree / network_indegree); 10 cores, ~1 h"
step A5-pub-year \
  "python3 $HERE/2026-07-17-prepare-openalex-pubyear.py" \
  "# A4 -> $I/citation-network/pub-year/pub-year-<dd>.npy + community_sizes.json (login node, minutes)"
step A6a-sciscinet-edges \
  "bash $HERE/sciscinet/2026-06-26-StageA-build-sciscinet-edges.sh" \
  "# SciSciNet V2 (SCISCINET_DATA_DIR) -> $R/data-intermediate-sciscinet/{edges-sharded,citation-network/paper2local}; DuckDB, 4 cores x 5 GB, ~2 h. WAIT for the job to finish."
step A6b-sciscinet-matrices \
  "bash $HERE/sciscinet/2026-06-26-StageB-build-citation-matrices-sciscinet.sh      # only after A6a has completed" \
  "# -> $R/data-intermediate-sciscinet/citation-network/citer-<dd>/ (the SciSciNet matrices feed Stage C's degree columns); 8 cores, ~8 h. WAIT."
step A6c-sciscinet-meta \
  "bash $HERE/sciscinet/2026-06-26-StageC-prepare-paper-meta-sciscinet.sh           # only after A6a and A6b have completed" \
  "# -> $R/data-intermediate-sciscinet/citation-network/paper-meta/paper-meta-<dd>.parquet incl. the published disruption column; 48 GB, ~3 h. WAIT."
step A6d-transfer-builtin \
  "python3 $HERE/2026-07-17-transfer-ssn-builtin-to-openalex.py              # login node, after A4 and A6c" \
  "# joins SciSciNet paper-meta-<dd> with OpenAlex paper-meta-<dd> on paper_id (SciSciNet V2 ids are OpenAlex ids) -> $I/citation-network/sciscinet-builtin/builtin-<dd>.parquet"
step A7-DI \
  "ALGORITHM=nature2019 RUN_DATE=2026-07-17 bash $HERE/2026-08-15-StageE-openalex.sh" \
  "# our DI at six windows -> $I/dscore/di-multi-nature2019-<RUN_DATE>/dscore-community-<i>-batch-*.parquet; array of 150 x 2 cores, <24 h each" \
  "python3 $HERE/a7-consolidate-stage-e.py $I/dscore/di-multi-nature2019-2026-07-17      # after the array has finished: shards -> dscore-community-<i>.parquet + .done" \
  "# (the consolidation is Stage M's consolidate_folder, imported unchanged; A9 consolidates itself with --mode=consolidate; A12 reads consolidated files only)"
step A8-indegree \
  "INDEGREE_ONLY=1 bash $HERE/2026-10-26-StageK-weighted-1D.sh   # submits step 1 of Stage K only; its Monte-Carlo sampling array (step 2) is NOT used by the paper" \
  "# A3 -> $I/dscore/network-indegree/indegree-<dd>.npy (all-time in-network in-degree of every paper = the weights of the weighted 1D)"
step A9-exact-1D \
  "RUN_DATE=2026-10-29 bash $HERE/2026-10-26-StageJ-exact-1D.sh" \
  "# exact uniform and citation-weighted 1D at six windows -> $I/dscore-exact-1D/<RUN_DATE>/dscore-community-<i>.parquet; array of 140 x 2 cores, ~6 h each"
step A10-shuffle \
  "for r in 0 1 2 3 4 5 6 7 8 9; do bash $HERE/2025-10-22-shuffle-citation-network.sh \$r; done   # the replica id is the positional argument" \
  "# degree-preserving randomized networks -> $I/citation-network-shuffled/replica-<r>/ (same shard layout as A3); 8 cores, ~1 h each"
step A11-null-scores \
  "for r in 0 1 2 3 4 5 6 7 8 9; do ALGORITHM=shuffledDI REPLICA=\$r RUN_DATE=2026-11-24 bash $HERE/2026-08-15-StageE-openalex.sh; REPLICA=\$r RUN_DATE=2026-10-30 bash $HERE/2026-10-30-StageL-shuffled-1D.sh; done" \
  "# null DI -> $I/dscore/di-multi-shuffledDI-<RUN_DATE>-replica-<r>/ (unrestricted window only); null 1D -> $I/dscore-exact-1D-shuffled/<RUN_DATE>/replica-<r>/" \
  "# (Stage L = Stage K in-degree on the replica + Stage J on the replica, then 2026-10-30-StageL-check-shuffled-1D.py)" \
  "python3 $HERE/a7-consolidate-stage-e.py $I/dscore/di-multi-shuffledDI-2026-11-24-replica-{0..9}     # null DI shards -> consolidated files (+ .done) before A12"
step A12-export \
  "bash $HERE/2026-12-09-data-publisher.sh       # or: python3 $HERE/2026-12-09-data-publisher.py --check-only" \
  "# A4, A6, A7, A9, A11 -> $R/data-publish/data-raw/{main,SI,randomized-replica-<r>}-part-<k>.parquet + benchmarks.csv, and data-stat/ from the production statistical tables;" \
  "# 121-task Slurm array (2 cores, 16 GB, <1 h each) + a merge job that checks the package; the published manifest lists every file's sha256." \
  "# The publisher PINS the production folders (null DI replicas 0,1 and 3-9 are the July 2026 algo5 runs = shuffledDI before its rename, replica 2 the" \
  "# 2026-11-24 rerun). After a fresh A11 run pass the generated folders instead, e.g. for every r:  --null-di-\$r $I/dscore/di-multi-shuffledDI-<RUN_DATE>-replica-\$r" \
  "# and --nature2019 / --exact-1D / --null-1D-base / --paper-meta / --builtin likewise (exact spellings: --help); every resolved path is logged and written to the manifest."
[ -z "$STEP" ] && printf '\nRun one step at a time after the previous one has completed (each driver checks its inputs).\n'
exit 0
