#!/bin/bash
#SBATCH --job-name=StageM
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --array=1-40%40          # self-generating task runner; raise to 1-80%80 to halve wall clock
#SBATCH --cpus-per-task=1
#SBATCH --mem-per-cpu=8G
#SBATCH --time=3:00:00
#SBATCH --output=slurm-%A_%a-%x.out

# 2026-11-20-StageM-collect-citation-strata.sh: the standard Stage M driver from 2026-11-20 on. Dated fork of
# code/2026-10-30-StageM-collect-citation-strata.sh (untouched); calls 2026-11-20-StageM-collect-citation-strata.py,
# whose DEFAULTS are the production values, so this script passes only what Slurm needs to agree on across array tasks.
#
#   tables  : data-intermediate/evaluation/2026-10-30/di-<algo>-<window>[-targetreflen][-seed-S|-replica-R]-long.csv.gz
#             (gzip; the 10-30 collector's .csv done-markers no longer match this folder, hence the new collector)
#   sources : nature2019 shuffledDI (Stage E)  1Du 1Dwc (Stage J)  shuffled1Du shuffled1Dwc (Stage L)  builtin
#             = the collector's DEFAULT_ALGORITHMS; ALGORITHMS=algo1,... adds the seed-averaged MC sources or the nok scores
#   logs    : experiment/$RUN_DATE-StageM-run/ (snapshot + log + meta.json per array task, written by the .py)
#
# Every table already present is skipped; a replica/seed average is rebuilt only when it is older than one of its
# per-replica tables or was built from a different replica set (.seeds manifest in <STAT_FOLDER>/.stageF-busy/).
# So the SAME command re-pools shuffled1Du/shuffled1Dwc after Stage L adds replicas, and collects a new Stage J run
# when one appears. For the 2026-11-20 re-pool alone (two averages over 10 replicas, ~3 min) no Slurm is needed:
#
#   python3 code/2026-11-20-StageM-collect-citation-strata.py --algorithms=shuffled1Du,shuffled1Dwc
#
#   ./<this>.sh                      # submit the array: scan the default sources, collect/re-pool what is missing or stale
#   PLAN=1 ./<this>.sh               # print per algorithm what a run would do (existence only, not staleness), no submit
#   ALGORITHMS=algo1 ./<this>.sh     # add a non-default source
#   STAT_FOLDER=... WORK_FOLDER=... WINDOWS=... CITATION_VARIABLE=citation_count   # overrides, as before

source "${DISRUPT_ENV_SH:-$(cd "$(dirname "$0")" && pwd)/../code/env.sh}" || { echo "ERROR: cannot source code/env.sh (set DISRUPT_ENV_SH when running a copied driver)" >&2; exit 1; }   # DISRUPT_PROJECT_ROOT, disrupt_activate, is_login_node
JOBNAME=StageM
ME=${0##*/}
SELF=$(readlink -f "$0")
ROOT_FOLDER=${ROOT_FOLDER:-$DISRUPT_PROJECT_ROOT}
export CODE_FOLDER=${CODE_FOLDER:-$(cd "$(dirname "$0")" && pwd)}   # this release: the scripts sit beside this driver; exported so a copy submitted from a run folder (sbatch --export=ALL) keeps it
# The collector: promoted copy in code/ first, the visualization task draft as fallback.
pick () { for f in "$@"; do [ -f "$f" ] && { echo "$f"; return; }; done; echo "${!#}"; }
COLLECTOR=$CODE_FOLDER/2026-11-20-StageM-collect-citation-strata.py

export RUN_DATE=${RUN_DATE:-$(TZ=America/New_York date +%F)}
export WINDOWS=${WINDOWS:-di2,di5,di10,di20,di30,diInf}
export CITATION_VARIABLE=${CITATION_VARIABLE:-citers}
export ALLOW_PARTIAL=${ALLOW_PARTIAL:-0}
export ALGORITHMS=${ALGORITHMS:-}                 # empty = the collector's DEFAULT_ALGORITHMS
export STAT_FOLDER=${STAT_FOLDER:-$ROOT_FOLDER/data-intermediate/evaluation/2026-10-30}
export WORK_FOLDER=${WORK_FOLDER:-$ROOT_FOLDER/experiment/$RUN_DATE-StageM-run}
[ "$ALLOW_PARTIAL" = "1" ] && PARTIAL_FLAG=--allow-partial || PARTIAL_FLAG=
ALGO_FLAG=${ALGORITHMS:+--algorithms=$ALGORITHMS}

if [ -n "$SLURM_ARRAY_TASK_ID" ]; then
    echo "running [$ME] array task $SLURM_ARRAY_TASK_ID on [$HOSTNAME]: WINDOWS=$WINDOWS CITATION_VARIABLE=$CITATION_VARIABLE ALGORITHMS=${ALGORITHMS:-(default)}"
    # Settings arrive through the exported environment (never --export=ALL,VAR=a,b: sbatch splits on commas).
    case "$WINDOWS" in *,*|di*) ;; *) echo "ERROR: WINDOWS looks truncated: '$WINDOWS'" >&2; exit 1;; esac
    # Compare against what the login node recorded at submission. LAUNCH_ENV has no commas and survives any export.
    if [ -n "$LAUNCH_ENV" ]; then
        [ -f "$LAUNCH_ENV" ] || { echo "ERROR: launch record $LAUNCH_ENV missing" >&2; exit 1; }
        for v in WINDOWS CITATION_VARIABLE STAT_FOLDER ALGORITHMS; do
            want=$(sed -n "s/^$v=//p" "$LAUNCH_ENV")
            [ "${!v}" = "$want" ] || { echo "ERROR: $v in the job ('${!v}') differs from the submitted value ('$want')" >&2; exit 1; }
        done
        echo "launch settings verified against $LAUNCH_ENV"
    fi
    cd "$WORK_FOLDER"
    disrupt_activate || exit 1
    python3 "$COLLECTOR" --windows="$WINDOWS" --citation-variable="$CITATION_VARIABLE" $ALGO_FLAG \
        --stat_folder="$STAT_FOLDER" --work_folder="$WORK_FOLDER" $PARTIAL_FLAG
elif is_login_node; then
    freeze_sources || exit 1; SELF=$CODE_FOLDER/${0##*/}; [ -f "$SELF" ] || SELF=$(readlink -f "$0")
    echo "running [$ME] on login node [$HOSTNAME]; ${PLAN:+planning only}${PLAN:-submitting}"
    echo "  WINDOWS=$WINDOWS   CITATION_VARIABLE=$CITATION_VARIABLE   ALGORITHMS=${ALGORITHMS:-(default)}"
    echo "  STAT_FOLDER=$STAT_FOLDER"
    echo "  WORK_FOLDER=$WORK_FOLDER"
    for f in "$COLLECTOR" "$REPO_ROOT/code/disrupt.yaml"; do
        [ -f "$f" ] || { echo "ERROR: not found: $f" >&2; exit 1; }
    done
    if [ "$PLAN" = "1" ]; then
        disrupt_activate || exit 1
        python3 "$COLLECTOR" --plan --windows="$WINDOWS" --citation-variable="$CITATION_VARIABLE" $ALGO_FLAG \
            --stat_folder="$STAT_FOLDER" --work_folder="${TMPDIR:-/tmp}/stageM-plan-$$"
        exit $?
    fi
    mkdir -p "$WORK_FOLDER" "$STAT_FOLDER" || { echo "ERROR: cannot create $WORK_FOLDER or $STAT_FOLDER" >&2; exit 1; }
    cp "$SELF" "$COLLECTOR" "$WORK_FOLDER"
    cd "$WORK_FOLDER"
    export LAUNCH_ENV="$WORK_FOLDER/launch-$(date +%Y%m%d-%H%M%S).env"
    printf '%s\n' "WINDOWS=$WINDOWS" "CITATION_VARIABLE=$CITATION_VARIABLE" "STAT_FOLDER=$STAT_FOLDER" "ALGORITHMS=$ALGORITHMS" > "$LAUNCH_ENV"
    echo "  launch record: $LAUNCH_ENV"
    sbatch --export=ALL "$WORK_FOLDER/$ME"
    squeue --me --format="%.12i %.30j %.9P %.4C %.10m %.7T %.9M %.10l %.5D %.19V %.R"
else
    echo "not a login node and not inside Slurm; submit from della" >&2
    exit 1
fi
