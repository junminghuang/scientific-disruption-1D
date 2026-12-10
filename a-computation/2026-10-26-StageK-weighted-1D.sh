#!/bin/bash
#SBATCH --job-name=stageK-weighted-1D
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem-per-cpu=8G
#SBATCH --time=06:00:00
#SBATCH --output=slurm-%A_%a-%x.out

# Stage K: weighted 1D by direct sampling — Stage E algo1 with the kept reference drawn with
# p proportional to its in-network in-degree. m=30 seeds, diInf only (WINDOWS=2,5,10,20,30,inf also works).
# The .py imports the production Stage E module unchanged and replaces only the reference choice.
#
#   input  : data-intermediate/citation-network/{,paper-meta,pub-year}         (READ-ONLY)
#            code/2026-08-15-StageE-compute-multiwindow-disrupt.py      (imported, unchanged)
#            code/2026-10-26-StageK-weighted-1D.py                       (the .py; promote both to code/)
#   output : data-intermediate/dscore/network-indegree/indegree-<kk>.npy        (step 1, also used by Stage J)
#            data-intermediate/dscore/di-multi-algo1w-<RUN_DATE>-seed-<S>/      (step 2, Stage E layout)
#            experiment/<RUN_DATE>-stageK-weighted-1D/                           (logs, provenance)
#
# USAGE (login node, from code/):
#   SMOKE=1 ./<this>.sh                  # FIRST: one small test job (environment, data paths, in-degree,
#                                        # 3 batches of seed 0 in community 0 written to experiment/<today>-stageK-smoke/,
#                                        # checked against the production nature2019 run). Read its slurm .out:
#                                        # it must end with SMOKE CHECK PASSED. Output never touches the real run.
#   SMOKE=1 RUN_HERE=1 ./<this>.sh       # the same in the foreground (e.g. inside salloc)
#   ./<this>.sh                          # submits the in-degree job + the sampling array (afterok)
#   ./<this>.sh again                    # whenever STATUS shows batches left; at most 2 arrays queued at once
#   STATUS=1 ./<this>.sh                 # print how many batches are still missing, submit nothing
#   CONSOLIDATE=1 ./<this>.sh            # merge finished (seed, community) batches now (also done by every
#                                        # array instance on exit); the 1D collectors read merged files only
#
# RESTART (e.g. after the maintenance reboot): run the same command again. Finished batches are
# skipped by their .done; batches killed in flight are recomputed (their .busy is reclaimed after
# STALE seconds, default 1 h). RUN_DATE is FIXED below on purpose: the output folders are keyed by it,
# so a re-run on a later day must continue the same folders. Change it only to start a fresh run.
# Re-running with another BATCH_SIZE or WINDOWS on the same RUN_DATE is refused by the .py.
#
# SIZING. A batch costs ~100 x 100 shard loads whatever its size (2026-10-26 smoke: a 2,000-paper batch
# took 15 min, ~9 s per son community, i.e. almost pure I/O; 2026-07-17 algo1: 7.8 min for 50k). So
# batches are made LARGE: 100,000 focal ids -> 1,250 batches per seed, 37,500 for 30 seeds (half the
# loads of 50k). Memory: algo1 peaked at 3.1 GB per worker at 50k; 100k plus the shared in-degree
# vectors (~0.5 GB) should peak ~4.5-5 GB -> 8G per cpu. Check the [mem] USS/RSS lines of the first
# finished batch logs; if a worker is OOM-killed its batch is retried after STALE seconds.
# Estimate: ~10-20 min per batch -> ~6,000-12,000 worker-hours for 30 seeds; 200 instances x 2 workers
# ~ 20-40 h at the della per-user cap. della "short" QOS (< 24 h): at most 300 jobs per user INCLUDING
# pending ones, and 300 cores. One submission = 140 jobs x 2 cpus = 280 cores (room left for a Stage J
# smoke job), ~140 x 2 workers x 5.25 h ~ 1,500 worker-hours; the run needs ~4-8 submissions. Two
# submissions may be queued at once (280 jobs): the second starts as the first frees cores. Workers stop claiming new batches 45 min before the wall limit, so no batch is cut off.
# Queued array tasks that start after everything is done cancel themselves (scancel --state=PENDING).
# If work is still missing when the array has drained (STATUS=1 shows > 0), simply submit again.

source "${DISRUPT_ENV_SH:-$(cd "$(dirname "$0")" && pwd)/../code/env.sh}" || { echo "ERROR: cannot source code/env.sh (set DISRUPT_ENV_SH when running a copied driver)" >&2; exit 1; }   # DISRUPT_PROJECT_ROOT, disrupt_activate, is_login_node
ME=${0##*/}
SELF=$(readlink -f "$0")          # absolute: the script cds before copying/submitting itself
ROOT_FOLDER=${ROOT_FOLDER:-$DISRUPT_PROJECT_ROOT}
export CODE_FOLDER=${CODE_FOLDER:-$(cd "$(dirname "$0")" && pwd)}   # this release: the scripts sit beside this driver; exported so a copy submitted from a run folder (sbatch --export=ALL) keeps it
SCRIPT=$CODE_FOLDER/2026-10-26-StageK-weighted-1D.py
STAGE_E=$CODE_FOLDER/2026-08-15-StageE-compute-multiwindow-disrupt.py
CITATION_NET=$ROOT_FOLDER/data-intermediate/citation-network
DSCORE_BASE=$ROOT_FOLDER/data-intermediate/dscore
INDEGREE_FOLDER=$DSCORE_BASE/network-indegree

RUN_DATE=${RUN_DATE:-2026-10-26}       # fixed: keys the output folders across re-runs
SEEDS=${SEEDS:-0-29}
WINDOWS=${WINDOWS:-inf}
BATCH_SIZE=${BATCH_SIZE:-100000}
ARRAY=${ARRAY:-1-140}              # della short QOS: <= 300 jobs (queued + running) and <= 300 cores per user
CPUS=${CPUS:-2}
MEM_PER_CPU=${MEM_PER_CPU:-8G}
WALL=${WALL:-06:00:00}
STALE=${STALE:-3600}
WORK_FOLDER=$ROOT_FOLDER/experiment/$RUN_DATE-stageK-weighted-1D
MEAN_1D_CACHE=$ROOT_FOLDER/data-intermediate/dscore-mean-1d/2026-09-15-algo1-di5+inf-30seeds-mean
TODAY=$(TZ=America/New_York date +%F)
SMOKE_FOLDER=${SMOKE_FOLDER:-$ROOT_FOLDER/experiment/$TODAY-stageK-smoke}

COMMON_ARGS="--stage-e-module=$STAGE_E --citation_matrices_folder=$CITATION_NET
    --paper_meta_folder=$CITATION_NET/paper-meta --pub-year-folder=$CITATION_NET/pub-year
    --community-sizes-file=$CITATION_NET/pub-year/community_sizes.json
    --indegree-folder=$INDEGREE_FOLDER --dscore-base=$DSCORE_BASE --run-date=$RUN_DATE
    --seeds=$SEEDS --windows=$WINDOWS --batch_size=$BATCH_SIZE --stale-busy-seconds=$STALE
    --work-folder=$WORK_FOLDER"

activate () { disrupt_activate; }

wall_seconds () {    # HH:MM:SS or D-HH:MM:SS -> seconds
    local w=$1 d=0
    [[ $w == *-* ]] && { d=${w%%-*}; w=${w#*-}; }
    IFS=: read -r h m s <<< "$w"
    echo $(( d*86400 + 10#$h*3600 + 10#$m*60 + 10#${s:-0} ))
}

smoke_run () {       # in-degree (real folder, reused by the production run) + 3 tiny batches + checks
    set -o pipefail
    echo "smoke test on [$HOSTNAME]: python=$(command -v python3)"
    python3 -c 'import numpy, scipy, pandas, pyarrow; print("numpy", numpy.__version__, "scipy", scipy.__version__, "pandas", pandas.__version__)' || exit 1
    for f in "$SCRIPT" "$STAGE_E" "$CITATION_NET/pub-year/community_sizes.json" "$CITATION_NET/citer-00/citation-00-00-csc.npz" \
             "$CITATION_NET/paper-meta/paper-meta-00.parquet" "$CITATION_NET/pub-year/pub-year-00.npy"; do
        [ -e "$f" ] && echo "found $f" || { echo "ERROR: not found: $f" >&2; exit 1; }
    done
    ls -d "$DSCORE_BASE"/di-multi-nature2019-* || { echo "ERROR: no nature2019 run under $DSCORE_BASE" >&2; exit 1; }
    SMOKE_ARGS="--stage-e-module=$STAGE_E --citation_matrices_folder=$CITATION_NET
        --paper_meta_folder=$CITATION_NET/paper-meta --pub-year-folder=$CITATION_NET/pub-year
        --community-sizes-file=$CITATION_NET/pub-year/community_sizes.json --indegree-folder=$INDEGREE_FOLDER
        --dscore-base=$SMOKE_FOLDER/dscore --run-date=$RUN_DATE --seeds=0 --windows=inf --batch_size=2000
        --communities=0 --work-folder=$SMOKE_FOLDER/work"
    time python3 "$SCRIPT" --mode=indegree $SMOKE_ARGS --cpus=${SLURM_CPUS_PER_TASK:-4} || exit 1
    time python3 "$SCRIPT" --mode=sample $SMOKE_ARGS --cpus=${SLURM_CPUS_PER_TASK:-4} --max-tasks=3 || exit 1
    grep -h "\[batch\]" "$SMOKE_FOLDER"/work/stage-k-sample-*.log
    python3 "$SCRIPT" --mode=check $SMOKE_ARGS --reference-dscore-base=$DSCORE_BASE --mean-1d-cache=$MEAN_1D_CACHE
}

if [ "$SMOKE" = "1" ]; then
    mkdir -p "$SMOKE_FOLDER" "$INDEGREE_FOLDER" || exit 1
    cd "$SMOKE_FOLDER"
    if [ "$RUN_HERE" = "1" ] || [ -n "$SLURM_JOB_ID" ]; then
        activate; smoke_run; exit $?
    fi
    cp "$SELF" "$SMOKE_FOLDER/" || exit 1
    JID=$(sbatch --parsable --job-name=stageK-smoke --cpus-per-task=4 --mem-per-cpu=4G --time=02:00:00 \
        --output=slurm-%j-stageK-smoke.out --export=ALL,SMOKE=1 "$SMOKE_FOLDER/$ME") \
        || { echo "ERROR: sbatch failed" >&2; exit 1; }
    echo "smoke job $JID submitted; output: $SMOKE_FOLDER/slurm-$JID-stageK-smoke.out"
    exit
fi

if [ "$STATUS" = "1" ]; then
    activate
    python3 "$SCRIPT" --mode=status $COMMON_ARGS
    exit
fi

if [ "$CONSOLIDATE" = "1" ]; then
    activate
    python3 "$SCRIPT" --mode=consolidate $COMMON_ARGS
    exit
fi

if [ "$MODE" = "indegree" ]; then                               # compute node, step 1
    echo "running [$ME] in-degree on [$HOSTNAME]"
    cd "$WORK_FOLDER"; activate
    python3 "$SCRIPT" --mode=indegree $COMMON_ARGS --cpus=${SLURM_CPUS_PER_TASK:-1}
elif [ -n "$SLURM_ARRAY_TASK_ID" ]; then                        # compute node, step 2
    echo "running [$ME] array task $SLURM_ARRAY_TASK_ID on [$HOSTNAME]: SEEDS=$SEEDS WINDOWS=$WINDOWS"
    cd "$WORK_FOLDER"; activate
    DEADLINE=$(( $(date +%s) + $(wall_seconds "$WALL") - 2700 ))   # no new batch in the last 45 min
    python3 "$SCRIPT" --mode=sample $COMMON_ARGS --cpus=$SLURM_CPUS_PER_TASK --deadline-epoch=$DEADLINE
    # merge every fully computed (seed, community) into the Stage-F layout that the 1D collectors read
    python3 "$SCRIPT" --mode=consolidate $COMMON_ARGS
    # cancel queued siblings once nothing is missing
    if python3 "$SCRIPT" --mode=status $COMMON_ARGS | grep -q 'missing batches over seeds .*: 0$'; then
        echo "Stage K complete: cancelling PENDING siblings"; scancel --state=PENDING $SLURM_ARRAY_JOB_ID
    fi
elif is_login_node; then
    freeze_sources || exit 1; SELF=$CODE_FOLDER/${0##*/}; [ -f "$SELF" ] || SELF=$(readlink -f "$0")
    for f in "$SCRIPT" "$STAGE_E" "$CITATION_NET/pub-year/community_sizes.json"; do
        [ -f "$f" ] || { echo "ERROR: not found: $f" >&2; exit 1; }
    done
    mkdir -p "$WORK_FOLDER" "$INDEGREE_FOLDER" || { echo "ERROR: cannot create output folders" >&2; exit 1; }
    cp "$SELF" "$SCRIPT" "$WORK_FOLDER"
    cd "$WORK_FOLDER"
    DEP=""
    n_done=$(ls "$INDEGREE_FOLDER"/indegree-*.done 2>/dev/null | wc -l)
    if [ "$n_done" -lt 100 ]; then
        JID=$(sbatch --parsable --job-name=stageK-indegree --cpus-per-task=8 --mem-per-cpu=4G --time=03:00:00 \
              --output=slurm-%j-stageK-indegree.out --export=ALL,MODE=indegree,RUN_DATE=$RUN_DATE $ME)
        echo "submitted in-degree job $JID ($n_done/100 communities already done)"
        DEP="--dependency=afterok:$JID"
    fi
    if [ "$INDEGREE_ONLY" = "1" ]; then        # this release: the paper uses only step 1 (the in-degree files, weights of the weighted 1D)
        echo "INDEGREE_ONLY=1: the Monte-Carlo sampling array (step 2, not used by the paper) is not submitted"; exit 0
    fi
    export RUN_DATE SEEDS WINDOWS BATCH_SIZE WALL STALE   # not via --export=ALL,VAR=..: sbatch splits on commas
    sbatch $DEP --array=$ARRAY --cpus-per-task=$CPUS --mem-per-cpu=$MEM_PER_CPU --time=$WALL \
        --export=ALL $ME
    squeue --me --format="%.12i %.30j %.9P %.4C %.10m %.7T %.9M %.10l %.5D %.19V %.R"
else
    echo "not a login node and not inside Slurm: use STATUS=1, or submit from a login node" >&2
    exit 1
fi
