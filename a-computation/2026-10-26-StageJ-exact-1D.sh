#!/bin/bash
#SBATCH --job-name=stageJ-exact-1D
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem-per-cpu=8G
#SBATCH --time=06:00:00
#SBATCH --output=slurm-%A_%a-%x.out

# Stage J: exact uniform and weighted 1D by enumerating every reference, all citation windows,
# whole population. REPLACES Stage K's 30 weighted draws (2026-10-27): one weighted draw almost always
# lands on the paper's most-cited reference, so a single draw already costs ~90% of the full
# enumeration (smoke batches: sum of drawn in-degrees / sum of all in-degrees = 0.90); exact is ~27x
# cheaper than 30 draws and has no Monte-Carlo noise. Needs Stage K's in-degree files (Stage K step 1):
# submit Stage K first, or wait until data-intermediate/dscore/network-indegree/ has 100 .done files.
#
#   input  : data-intermediate/citation-network/{,paper-meta,pub-year}   (READ-ONLY)
#            data-intermediate/dscore/network-indegree/                  (from Stage K)
#            code/2026-08-15-StageE-compute-multiwindow-disrupt.py (imported helpers)
#            code/2026-10-26-StageJ-exact-1D.py                    (the .py; promote both to code/)
#   output : data-intermediate/dscore-exact-1D/<RUN_DATE>/dscore-community-<i>.parquet + .done (100 when
#            finished; per-batch exactJ-*.parquet until a community is complete). Uniform 1D = oneD_<window>,
#            weighted 1D = oneDw_<window>, both exact, windows diInf, di2, di5, di10, di20, di30
#            experiment/<RUN_DATE>-stageJ-exact-1D/   (logs, provenance)
#
# USAGE (login node, from code/):
#   SMOKE=1 ./<this>.sh   FIRST (after Stage K's smoke test, which builds the in-degree files): 2 batches of
#                         5,000 papers of community 0 -> experiment/<today>-stageJ-smoke/, checked against the
#                         production nature2019 run and the 30-seed uniform 1D mean; must end SMOKE CHECK PASSED.
#                         Its [batch] lines give the real per-batch time -> size ARRAY / WALL from them.
#   ./<this>.sh   (production: windows and batch size come from the .py defaults — all six windows, 20k)
#   ARRAY=1-60 ./<this>.sh   |   special runs only: WINDOWS=inf ./<this>.sh, BATCH_SIZE=50000 ./<this>.sh
#                      run it again whenever STATUS shows batches left; at most 2 arrays queued at once
#                      (della short QOS: <= 300 jobs queued + running, <= 300 cores per user)
#                      STATUS=1 ./<this>.sh       (missing-batch count only)
#                      CONSOLIDATE=1 ./<this>.sh  (merge finished communities; array tasks also do this)
#                      SAVE_EDGES=1 ./<this>.sh   (also the per-edge table: ~1.5e9 rows, tens of GB)
# RESTART: run the same command again; done batches and consolidated communities are skipped. A running
# batch refreshes its .busy every 2 min, so a live batch is never reclaimed; a killed one is reclaimed
# after the .py's --stale-busy-seconds default (9,000 s = 2.5 h, > 2x the longest batch).
#
# SIZING (measured 2026-10-27, 3,264 batches of 20k at di2 only): median 364 s, p99 774 s, max 2,515 s;
# shard loading ~150 s of that; peak RSS median 3.4 GB, max 4.6 GB per worker (8G/cpu is safe). The
# 20k smoke test with all six windows took 552 s, so expect ~1.5x: median ~9 min, max ~1 h, about
# 6,200 batches = ~1,000 core-hours = one or two submissions of 140 jobs x 2 cpus x 6 h. No new batch
# starts in the last RESERVE seconds (4,000 s) of a job, which covers the longest batch seen.
# If a batch OOMs the instance aborts and the batch is retried: re-submit with MEM_PER_CPU=12G.

source "${DISRUPT_ENV_SH:-$(cd "$(dirname "$0")" && pwd)/../code/env.sh}" || { echo "ERROR: cannot source code/env.sh (set DISRUPT_ENV_SH when running a copied driver)" >&2; exit 1; }   # DISRUPT_PROJECT_ROOT, disrupt_activate, is_login_node
ME=${0##*/}
SELF=$(readlink -f "$0")          # absolute: the script cds before copying/submitting itself
ROOT_FOLDER=${ROOT_FOLDER:-$DISRUPT_PROJECT_ROOT}
export CODE_FOLDER=${CODE_FOLDER:-$(cd "$(dirname "$0")" && pwd)}   # this release: the scripts sit beside this driver; exported so a copy submitted from a run folder (sbatch --export=ALL) keeps it
SCRIPT=$CODE_FOLDER/2026-10-26-StageJ-exact-1D.py
STAGE_E=$CODE_FOLDER/2026-08-15-StageE-compute-multiwindow-disrupt.py
CITATION_NET=$ROOT_FOLDER/data-intermediate/citation-network
DSCORE_BASE=$ROOT_FOLDER/data-intermediate/dscore
INDEGREE_FOLDER=$DSCORE_BASE/network-indegree

RUN_DATE=${RUN_DATE:-2026-10-29}       # fixed: keys the output folder across re-runs (2026-10-27 = di2 only, see below)
# WINDOWS / BATCH_SIZE: unset in production, so the .py defaults (all six windows, 20k) apply. Set them
# only for special runs; they are then passed as --windows / --batch_size.
ARRAY=${ARRAY:-1-140}          # della short QOS: <= 300 jobs (queued + running), <= 300 cores per user
CPUS=${CPUS:-2}
MEM_PER_CPU=${MEM_PER_CPU:-8G}
WALL=${WALL:-06:00:00}
RESERVE=${RESERVE:-4000}         # no new batch in the last ~67 min: > the longest batch (2,515 s at di2, ~3,800 s est. all windows)
OUT_FOLDER=$ROOT_FOLDER/data-intermediate/dscore-exact-1D/$RUN_DATE   # no randomness: the date only records the run
WORK_FOLDER=$ROOT_FOLDER/experiment/$RUN_DATE-stageJ-exact-1D
EDGE_ARG=""; [ "$SAVE_EDGES" = "1" ] && EDGE_ARG="--save-edges"
MEAN_1D_CACHE=$ROOT_FOLDER/data-intermediate/dscore-mean-1d/2026-09-15-algo1-di5+inf-30seeds-mean
TODAY=$(TZ=America/New_York date +%F)
SMOKE_BATCH=${SMOKE_BATCH:-5000}   # smoke batch size; one folder per size (run-config.json pins it)
SMOKE_TASKS=${SMOKE_TASKS:-2}      # smoke batches = smoke cpus
SMOKE_FOLDER=${SMOKE_FOLDER:-$ROOT_FOLDER/experiment/$TODAY-stageJ-smoke-b$SMOKE_BATCH}

COMMON_ARGS="--stage-e-module=$STAGE_E --citation_matrices_folder=$CITATION_NET
    --paper_meta_folder=$CITATION_NET/paper-meta --pub-year-folder=$CITATION_NET/pub-year
    --community-sizes-file=$CITATION_NET/pub-year/community_sizes.json
    --indegree-folder=$INDEGREE_FOLDER --out-folder=$OUT_FOLDER
    --work-folder=$WORK_FOLDER $EDGE_ARG ${STALE:+--stale-busy-seconds=$STALE}
    ${WINDOWS:+--windows=$WINDOWS} ${BATCH_SIZE:+--batch_size=$BATCH_SIZE}"

activate () { disrupt_activate; }

wall_seconds () {
    local w=$1 d=0
    [[ $w == *-* ]] && { d=${w%%-*}; w=${w#*-}; }
    IFS=: read -r h m s <<< "$w"
    echo $(( d*86400 + 10#$h*3600 + 10#$m*60 + 10#${s:-0} ))
}

smoke_run () {
    echo "smoke test on [$HOSTNAME]: python=$(command -v python3)"
    python3 -c 'import numpy, scipy, pandas, pyarrow; print("numpy", numpy.__version__, "scipy", scipy.__version__)' || exit 1
    n_done=$(ls "$INDEGREE_FOLDER"/indegree-*.done 2>/dev/null | wc -l)
    [ "$n_done" -eq 100 ] || { echo "ERROR: in-degree files $n_done/100 in $INDEGREE_FOLDER — run Stage K's SMOKE=1 first" >&2; exit 1; }
    SMOKE_ARGS="--stage-e-module=$STAGE_E --citation_matrices_folder=$CITATION_NET
        --paper_meta_folder=$CITATION_NET/paper-meta --pub-year-folder=$CITATION_NET/pub-year
        --community-sizes-file=$CITATION_NET/pub-year/community_sizes.json --indegree-folder=$INDEGREE_FOLDER
        --out-folder=$SMOKE_FOLDER/exactJ ${WINDOWS:+--windows=$WINDOWS} --batch_size=$SMOKE_BATCH --communities=0
        --work-folder=$SMOKE_FOLDER/work"
    time python3 "$SCRIPT" --mode=compute $SMOKE_ARGS --cpus=${SLURM_CPUS_PER_TASK:-$SMOKE_TASKS} --max-tasks=$SMOKE_TASKS || exit 1
    grep -h "\[batch\]" "$SMOKE_FOLDER"/work/stage-j-*.log
    python3 "$SCRIPT" --mode=check $SMOKE_ARGS --reference-dscore-base=$DSCORE_BASE --mean-1d-cache=$MEAN_1D_CACHE
}

if [ "$SMOKE" = "1" ]; then
    mkdir -p "$SMOKE_FOLDER" || exit 1
    cd "$SMOKE_FOLDER"
    if [ "$RUN_HERE" = "1" ] || [ -n "$SLURM_JOB_ID" ]; then
        activate; smoke_run; exit $?
    fi
    cp "$SELF" "$SMOKE_FOLDER/" || exit 1
    JID=$(sbatch --parsable --job-name=stageJ-smoke --cpus-per-task=$SMOKE_TASKS --mem-per-cpu=${MEM_PER_CPU} --time=04:00:00 \
        --output=slurm-%j-stageJ-smoke.out --export=ALL,SMOKE=1,SMOKE_BATCH=$SMOKE_BATCH,SMOKE_TASKS=$SMOKE_TASKS,SMOKE_FOLDER=$SMOKE_FOLDER "$SMOKE_FOLDER/$ME") \
        || { echo "ERROR: sbatch failed" >&2; exit 1; }
    echo "smoke job $JID submitted; output: $SMOKE_FOLDER/slurm-$JID-stageJ-smoke.out"
    exit
fi

if [ "$STATUS" = "1" ]; then
    activate; python3 "$SCRIPT" --mode=status $COMMON_ARGS; exit
fi
if [ "$CONSOLIDATE" = "1" ]; then
    activate; python3 "$SCRIPT" --mode=consolidate $COMMON_ARGS; exit
fi

if [ -n "$SLURM_ARRAY_TASK_ID" ]; then
    echo "running [$ME] array task $SLURM_ARRAY_TASK_ID on [$HOSTNAME]"
    echo "windows: ${WINDOWS:-.py default (all six)}; batch size: ${BATCH_SIZE:-.py default (20k)}"
    cd "$WORK_FOLDER"; activate
    DEADLINE=$(( $(date +%s) + $(wall_seconds "$WALL") - RESERVE ))
    python3 "$SCRIPT" --mode=compute $COMMON_ARGS --cpus=$SLURM_CPUS_PER_TASK --deadline-epoch=$DEADLINE
    python3 "$SCRIPT" --mode=consolidate $COMMON_ARGS
    if python3 "$SCRIPT" --mode=status $COMMON_ARGS | grep -q '^missing batches: 0 '; then
        echo "Stage J complete: cancelling PENDING siblings"; scancel --state=PENDING $SLURM_ARRAY_JOB_ID
    fi
elif is_login_node; then
    freeze_sources || exit 1; SELF=$CODE_FOLDER/${0##*/}; [ -f "$SELF" ] || SELF=$(readlink -f "$0")
    for f in "$SCRIPT" "$STAGE_E" "$CITATION_NET/pub-year/community_sizes.json"; do
        [ -f "$f" ] || { echo "ERROR: not found: $f" >&2; exit 1; }
    done
    n_done=$(ls "$INDEGREE_FOLDER"/indegree-*.done 2>/dev/null | wc -l)
    DEP=""
    if [ "$n_done" -lt 100 ]; then
        JID=$(squeue --me -h -n stageK-indegree -o %i | head -1)
        [ -n "$JID" ] || { echo "ERROR: in-degree incomplete ($n_done/100) and no stageK-indegree job queued; submit Stage K first" >&2; exit 1; }
        DEP="--dependency=afterok:$JID"; echo "waiting on Stage K in-degree job $JID"
    fi
    mkdir -p "$WORK_FOLDER" "$OUT_FOLDER" || { echo "ERROR: cannot create output folders" >&2; exit 1; }
    cp "$SELF" "$SCRIPT" "$WORK_FOLDER"
    cd "$WORK_FOLDER"
    # Settings travel through the environment (never --export=ALL,VAR=...: sbatch splits on commas, which
    # truncated WINDOWS to '2' on 2026-10-27). WINDOWS/BATCH_SIZE are normally unset: .py defaults apply.
    export RUN_DATE WALL RESERVE SAVE_EDGES
    [ -n "$STALE" ] && export STALE
    [ -n "$WINDOWS" ] && export WINDOWS
    [ -n "$BATCH_SIZE" ] && export BATCH_SIZE
    sbatch $DEP --array=$ARRAY --cpus-per-task=$CPUS --mem-per-cpu=$MEM_PER_CPU --time=$WALL \
        --export=ALL $ME
    squeue --me --format="%.12i %.30j %.9P %.4C %.10m %.7T %.9M %.10l %.5D %.19V %.R"
else
    echo "not a login node and not inside Slurm: use STATUS=1, or submit from a login node" >&2
    exit 1
fi
