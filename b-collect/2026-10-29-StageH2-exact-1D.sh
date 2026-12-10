#!/bin/bash
#SBATCH --job-name=stageH2-exact-1D
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem-per-cpu=16G
#SBATCH --time=06:00:00
#SBATCH --output=slurm-%j-%x.out

# Stage H2 (AUC/ROC on the six award benchmarks) with the EXACT 1D of Stage J. Same specification as
# the 2026-09-24 run (builtin-DI in the common sample, citation >= 1, pub_year <= 2019,
# window completeness at 2025): scorer '1D' = exact uniform, '1Dwc' = exact weighted.
# reflen filter = the .py default, reflen >= 1 (2026-11-10 ruling; the 2026-10-30 run used 5).
# Special runs only: MIN_REFLEN=5 ./<this>.sh (Petersen-style SI robustness).
#
#   input  : data-intermediate/dscore-exact-1D/<RUN_DATE>/  (Stage J, 100 .done, all six windows)
#            data-intermediate/dscore/di-multi-nature2019-*/, citation-network/sciscinet-builtin/,
#            data-ground-truth/*.csv
#   output : data-intermediate/validation/<STAT_DATE>-exact1D/<STAT_DATE>-<window>/stageH2-*.csv
#            (NEW folder; refused if it exists. The 30-seed run in validation/2026-09-24/ is untouched.)
#   log    : experiment/<STAT_DATE>-stageH2-exact-1D/
# USAGE (login node, from code/):   ./<this>.sh   (all six windows by default; special runs: WINDOWS=diInf ./<this>.sh)
# Then StageZ / Figure 1 with --validation-folder=<the output folder above>.

source "${DISRUPT_ENV_SH:-$(cd "$(dirname "$0")" && pwd)/../code/env.sh}" || { echo "ERROR: cannot source code/env.sh (set DISRUPT_ENV_SH when running a copied driver)" >&2; exit 1; }   # DISRUPT_PROJECT_ROOT, disrupt_activate, is_login_node
ME=${0##*/}
SELF=$(readlink -f "$0")
ROOT_FOLDER=${ROOT_FOLDER:-$DISRUPT_PROJECT_ROOT}
export CODE_FOLDER=${CODE_FOLDER:-$(cd "$(dirname "$0")" && pwd)}   # this release: the scripts sit beside this driver; exported so a copy submitted from a run folder (sbatch --export=ALL) keeps it
SCRIPT=$CODE_FOLDER/2026-10-29-StageH2-exact-1D.py
TESTS=$CODE_FOLDER/tests      # H2's data-free self-tests (shipped)
CITATION_NET=$ROOT_FOLDER/data-intermediate/citation-network
export RUN_DATE=${RUN_DATE:-2026-10-29}
[ -n "$WINDOWS" ] && export WINDOWS        # unset in production: the .py default (all six windows) applies
[ -n "$MIN_REFLEN" ] && export MIN_REFLEN  # unset in production: the .py default (reflen >= 1) applies
export STAT_DATE=${STAT_DATE:-$(TZ=America/New_York date +%F)}
export EXACT=$ROOT_FOLDER/data-intermediate/dscore-exact-1D/$RUN_DATE
export OUT_BASE=${OUT_BASE:-$ROOT_FOLDER/data-intermediate/validation/$STAT_DATE-exact1D}
export WORK_FOLDER=$ROOT_FOLDER/experiment/$STAT_DATE-stageH2-exact-1D

if [ -n "$SLURM_JOB_ID" ]; then
    cd "$WORK_FOLDER" || exit 1
    disrupt_activate || exit 1
    for t in 2026-09-14-test-streaming-auc.py 2026-09-24-test-eligibility-ledger.py; do
        if [ -f "$TESTS/$t" ]; then python3 "$TESTS/$t" || { echo "ERROR: self-test $t FAILED" >&2; exit 1; }; fi
    done
    DEFENDING_LOG_DIR=$WORK_FOLDER python3 "$SCRIPT" \
        ${WINDOWS:+--windows=$WINDOWS} --date="$STAT_DATE" --out-base="$OUT_BASE" \
        --exact-1d-folder="$EXACT" \
        --dscore-base=$ROOT_FOLDER/data-intermediate/dscore \
        --ground-truth-dir=$ROOT_FOLDER/data-ground-truth \
        --builtin-folder=$CITATION_NET/sciscinet-builtin \
        --paper-meta-folder=$CITATION_NET/paper-meta \
        --data-cutoff-year=2025 --max-pub-year=2019 ${MIN_REFLEN:+--min-reflen=$MIN_REFLEN} --min-citation=1 --cpus=2
else
    for f in "$SCRIPT" "$EXACT/dscore-community-99.done"; do
        [ -e "$f" ] || { echo "ERROR: not found: $f" >&2; exit 1; }
    done
    [ -e "$OUT_BASE" ] && { echo "ERROR: $OUT_BASE exists; refusing to overwrite (set STAT_DATE or OUT_BASE)" >&2; exit 1; }
    mkdir -p "$WORK_FOLDER" "$OUT_BASE" || { echo "ERROR: cannot create $OUT_BASE (data-intermediate is chmod 500: mkdir -m 755 it by hand)" >&2; exit 1; }
    cp "$SELF" "$SCRIPT" "$WORK_FOLDER/"
    JID=$(sbatch --parsable --export=ALL --chdir="$WORK_FOLDER" "$WORK_FOLDER/$ME") || { echo "ERROR: sbatch failed" >&2; exit 1; }
    echo "Stage H2 exact job $JID; output $OUT_BASE; log $WORK_FOLDER/slurm-$JID-stageH2-exact-1D.out"
fi
