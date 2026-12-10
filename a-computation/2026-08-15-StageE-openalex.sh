#!/bin/bash
#SBATCH --job-name=compute-disrupt
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --array=1-150%150        # DEFAULT ONLY — the login-node self-submit overrides per algorithm.
#SBATCH --cpus-per-task=2        # DEFAULT ONLY — the login-node self-submit overrides per algorithm.
#SBATCH --time=23:00:00          # <24h => Princeton della "short" QOS. NOT overridden by the sbatch
                                 # command below, so this header IS the walltime — keep it here.
#SBATCH --output=slurm-%A_%a-%x.out
source "${DISRUPT_ENV_SH:-$(cd "$(dirname "$0")" && pwd)/../code/env.sh}" || { echo "ERROR: cannot source code/env.sh (set DISRUPT_ENV_SH when running a copied driver)" >&2; exit 1; }   # DISRUPT_PROJECT_ROOT, disrupt_activate, is_login_node

# Stage E on the OPENALEX network. Adds the shuffledDI (shuffled-null) branch.
#
# 2026-08-15: the shuffled null's internal codename changed algo5 -> shuffledDI, and Stage E's
# 0.0-for-undefined-D bug was fixed (see README > Conventions). Output folders are now named
# di-multi-shuffledDI-<date>-replica-<R>; pre-rename folders keep their old names on disk and are
# still discovered by Stage F through its LEGACY_FOLDER_ALIAS.
#
# PROMOTION: copy every 2026-08-15-* file into code/ KEEPING ITS BASENAME.
# This driver invokes 2026-08-15-StageE-compute-multiwindow-disrupt.py BY NAME. Do NOT
# "promote" by pasting new content into an older dated filename: on 2026-08-06 the Stage F driver
# was still pointing at the 07-17 collector, which knew nothing about the shuffled null, and the
# run collected zero of it without raising a single error.
#
#   inputs : data-intermediate/citation-network/{,paper-meta,pub-year}   (READ-ONLY)
#            data-intermediate/citation-network-shuffled/replica-<R>/     (shuffledDI only; from the
#                shuffle script — the .py selects it from --replica, no need to pass a folder)
#            data-intermediate/teamsize-reflen/algorithm4-reflen-transition.csv (algo4 only)
#   output : data-intermediate/dscore/di-multi-<algo>-<date>[-seed-<S>|-replica-<R>]/
#
#   ALGORITHM=nature2019 ./<this>.sh
#   for s in $(seq 0 9);  do ALGORITHM=algo1 SEED=$s ./<this>.sh; done
#   for s in $(seq 0 9);  do ALGORITHM=algo4 SEED=$s ./<this>.sh; done
#   for r in $(seq 0 9);  do ALGORITHM=shuffledDI REPLICA=$r ./<this>.sh; done   # shuffled null, DI∞
#
# shuffledDI = nature2019 computed on the fully-shuffled network at DI∞ only (finite windows are
# undefined on shuffled edges). Cost ≈ nature2019 (full reference lists), so it uses the
# nature2019 array tier. The .py forces --windows inf and reads citation-network-shuffled/replica-R.
#
# SIZING (2026-07-28). Measured from the archived 2026-07-17 nature2019 run: 2,500 batches @ 50k,
# 4,445 worker-hours, per-batch mean 107 min but heavily right-skewed (single max 8.6h). The earlier
# multi-submission pain was makespan > walltime (180 inst x 12h -> makespan 12-13.6h) plus a wasted
# first trip on an old script -- NOT total capacity. Fixes below: 23h wall + BATCH_SIZE=10000 (see the
# case block). Simulated 300-worker makespan by batch size: 50k -> 22.3h (thin), 25k -> 18.8h,
# 10k -> 17.4h (best), 5k -> 18.1h (overhead climbs back). 10000 wins: max batch 8.6h->1.75h, only
# +8% total work (fixed overhead is ~2 min/batch), makespan ~17h -> comfortable one-shot under 23h.

ME=${0##*/}
ROOT_FOLDER=${ROOT_FOLDER:-$DISRUPT_PROJECT_ROOT}
export CODE_FOLDER=${CODE_FOLDER:-$(cd "$(dirname "$0")" && pwd)}   # this release: the scripts sit beside this driver; exported so a copy submitted from a run folder (sbatch --export=ALL) keeps it
CITATION_NET=$ROOT_FOLDER/data-intermediate/citation-network
DSCORE_BASE=$ROOT_FOLDER/data-intermediate/dscore
RUN_DATE=${RUN_DATE:-$(date +'%Y-%m-%d')}
ALGORITHM=${ALGORITHM:-nature2019}     # nature2019 | algo1 | algo4 | shuffledDI
SEED=${SEED:-0}                        # algo1/algo4 RNG seed
REPLICA=${REPLICA:-0}                  # shuffledDI shuffled-network replica id
# Budget: 300 cores on the <24h short QOS = 150 instances x 2 cpus = 300 workers (each batch is
# single-threaded, so 150x2 and 75x4 both give 300 workers). Per-batch overhead is ~2 min (shard
# loading is ~1 s/citer-community), so shrinking BATCH_SIZE is nearly free and mostly improves load
# balancing. nature2019/shuffledDI are compute-heavy with a fat tail (one 50k batch hit 8.6h) -> BATCH_SIZE
# 10000 flattens it (max batch ~1.75h) and drops the 300-worker makespan to ~17h (5.6h under the 23h
# wall). algo1/algo4 thin the references, so they are already fast (~8 min/batch) and overhead-dominated
# -> keep 50000 (smaller batches would just add loading overhead) and fewer instances.
# Memory right-sized from the measured per-worker peak RSS (was 8G/cpu, ~3.4x over): nature2019 @50k
# peaked at 2.36G, and @10k the variable part shrinks ~5x -> ~1.2G typical / ~2.1G worst (the fixed
# shard-loading baseline can reach 1.8G on the densest community), so 3G/cpu (6G/instance) is safe and
# backfills far more easily. algo1/algo4 KEEP 4G/cpu: they peaked HIGHER (3.03G — they hold the full
# reference list plus the thinned copy while sampling), so trimming them would risk an OOM re-run.
# If a nature2019/shuffledDI batch ever OOMs, bump its MEM_PER_CPU to 4G.
case "$ALGORITHM" in
    nature2019)  CPUS=2; MEM_PER_CPU=3G; ARRAY=1-150%150; BATCH_SIZE=10000 ;;
    shuffledDI)       CPUS=2; MEM_PER_CPU=3G; ARRAY=1-150%150; BATCH_SIZE=10000 ;;  # DI∞ on full shuffled ref lists ≈ nature2019
    algo1|algo4) CPUS=2; MEM_PER_CPU=4G; ARRAY=1-75%75;   BATCH_SIZE=50000 ;;  # peaks 3.03G; light/uniform, 23h wall is the real fix
    *) echo "unknown ALGORITHM=$ALGORITHM (expected nature2019|algo1|algo4|shuffledDI)" >&2; exit 1 ;;
esac
TRANSITION_CSV=$ROOT_FOLDER/data-intermediate/teamsize-reflen/algorithm4-reflen-transition.csv

# Per-algorithm run tag / job name, and the algorithm-specific python args.
if [ "$ALGORITHM" = "nature2019" ]; then
    RUN_TAG=di-multi-nature2019-$RUN_DATE
JOBNAME=compute-disrupt-nature2019
    ALGO_ARG="--replicate-seed=$SEED"; WINDOWS=2,5,10,20,30,inf
elif [ "$ALGORITHM" = "shuffledDI" ]; then
    RUN_TAG=di-multi-shuffledDI-$RUN_DATE-replica-$REPLICA
    JOBNAME=compute-disrupt-shuffledDI-replica-$REPLICA
    ALGO_ARG="--replica=$REPLICA"; WINDOWS=inf              # .py forces inf + selects the replica folder
else
    RUN_TAG=di-multi-$ALGORITHM-$RUN_DATE-seed-$SEED
    JOBNAME=compute-disrupt-$ALGORITHM-$SEED
    ALGO_ARG="--replicate-seed=$SEED"; WINDOWS=2,5,10,20,30,inf
fi
DSCORE_FOLDER=$DSCORE_BASE/$RUN_TAG
WORK_FOLDER=$ROOT_FOLDER/experiment/$RUN_TAG-oa/
if is_login_node; then
    freeze_sources || exit 1; SELF=$CODE_FOLDER/${0##*/}; [ -f "$SELF" ] || SELF=$(readlink -f "$0")
    echo "running [$ME] on login node [$HOSTNAME]; submitting job-name=$JOBNAME array=$ARRAY ALGORITHM=$ALGORITHM SEED=$SEED REPLICA=$REPLICA RUN_DATE=$RUN_DATE cpus-per-task=$CPUS mem-per-cpu=$MEM_PER_CPU"
    mkdir -p $WORK_FOLDER
    # Pre-create the shared output dir ONCE here (serial, at submit) so the 150 array tasks never race
    # to mkdir it on GPFS (that burst is what gave the transient EACCES). Fail-fast: if this can't be
    # created, stop NOW at submit instead of discovering it hours into the queue.
    if ! mkdir -p "$DSCORE_FOLDER"; then
        echo "ERROR: cannot create $DSCORE_FOLDER — is data-intermediate/dscore writable?" >&2
        exit 1
    fi
    cp $0 $WORK_FOLDER
    cd $WORK_FOLDER
    sbatch --job-name=$JOBNAME --array=$ARRAY --cpus-per-task=$CPUS --mem-per-cpu=$MEM_PER_CPU \
        --export=ALL,RUN_DATE=$RUN_DATE,ALGORITHM=$ALGORITHM,SEED=$SEED,REPLICA=$REPLICA $ME
    squeue --me --format="%.9i %.40j %.9P %.4C %.10m %.7T %.9M %.10l %.5D %.19V %.R"
else
    echo "running [$ME] array task ${SLURM_ARRAY_TASK_ID} on [$HOSTNAME]: ALGORITHM=$ALGORITHM SEED=$SEED REPLICA=$REPLICA"
    cd $WORK_FOLDER
    disrupt_activate || exit 1
    # For shuffledDI the .py overrides --citation_matrices_folder to citation-network-shuffled/replica-$REPLICA
    # and forces windows=inf, so the --citation_matrices_folder / --windows passed here are ignored for it.
    python3 $CODE_FOLDER/2026-08-15-StageE-compute-multiwindow-disrupt.py \
        --algorithm=$ALGORITHM $ALGO_ARG --transition-csv=$TRANSITION_CSV \
        --windows=$WINDOWS --cpus=${SLURM_CPUS_PER_TASK} --batch_size=$BATCH_SIZE \
        --citation_matrices_folder=$CITATION_NET \
        --paper_meta_folder=$CITATION_NET/paper-meta \
        --pub-year-folder=$CITATION_NET/pub-year \
        --community-sizes-file=$CITATION_NET/pub-year/community_sizes.json \
        --dscore_folder=$DSCORE_FOLDER --work-folder=$WORK_FOLDER
    # Self-cancel: if this run of Stage E is now COMPLETE (every community either consolidated
    # or with all ceil(size/BATCH_SIZE) per-batch .done flags present), the queued-but-unstarted
    # siblings of this array have nothing to do — cancel them so they never occupy a node.
    # scancel --state=PENDING touches only pending elements; running peers are unaffected. A
    # strict completeness test (not "nothing claimable") so a batch orphaned by a dead peer's
    # stale .busy is still picked up by a later-starting sibling rather than cancelled away.
    python3 - "$DSCORE_FOLDER" "$CITATION_NET/pub-year/community_sizes.json" $BATCH_SIZE <<'EOF' \
        && scancel --state=PENDING $SLURM_ARRAY_JOB_ID
import json, math, sys
from pathlib import Path
folder, sizes, batch = Path(sys.argv[1]), json.load(open(sys.argv[2])), int(sys.argv[3])
for busy in folder.glob('*.busy'):     # a .busy WITHOUT its same-name .done = an unfinished
    if not busy.with_suffix('.done').exists():   # batch (in-flight or dead worker) -> keep the
        sys.exit(1)                    # queue; with .done present it is just an orphaned flag
                                       # (worker died between done.touch() and busy.unlink())
for i, size in enumerate(sizes):
    if (folder / f'dscore-community-{i}.done').exists():
        continue                       # Stage F already consolidated this community
    if len(list(folder.glob(f'dscore-community-{i}-batch-*.done'))) < math.ceil(size / batch):
        sys.exit(1)                    # incomplete -> leave pending siblings queued
print('Stage E complete: cancelling PENDING siblings of this array')
EOF
fi
