#!/bin/bash
#SBATCH --job-name=prepare-paper-meta-sciscinet
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8        # Phase 1 DuckDB threads + Phase 2 worker pool
#SBATCH --mem-per-cpu=6G         # 8 x 6G = 48G. Phase 1's six 1.98e8-row intermediate
                                 # tables now live in an on-disk DuckDB (not RAM) and the
                                 # six-way join spills past memory_limit; Phase 2 workers
                                 # use ~<1GB each. Far below the old 128G -> short queue.
#SBATCH --time=8:00:00
#SBATCH --output=slurm-%j-%x.out
source "${DISRUPT_ENV_SH:-$(cd "$(dirname "$0")" && pwd)/../../code/env.sh}" || { echo "ERROR: cannot source code/env.sh (set DISRUPT_ENV_SH when running a copied driver)" >&2; exit 1; }   # DISRUPT_PROJECT_ROOT, disrupt_activate, is_login_node

# Stage C: per-community paper-meta + pub-year arrays.
# Phase 2 reads the Stage B matrices for network degrees, so START THIS AFTER Stage B
# has finished (or re-run with --skip-phase1 once the matrices are ready).

JOBNAME=prepare-paper-meta-sciscinet
ME=${0##*/}
ROOT_FOLDER=${ROOT_FOLDER:-$DISRUPT_PROJECT_ROOT}
export CODE_FOLDER=${CODE_FOLDER:-$(cd "$(dirname "$0")" && pwd)}   # this release: the scripts sit beside this driver; exported so a copy submitted from a run folder (sbatch --export=ALL) keeps it-sciscinet
WORK_FOLDER=$ROOT_FOLDER/experiment/$(date +'%Y-%m-%d')-$JOBNAME/
if is_login_node; then
    freeze_sources || exit 1; SELF=$CODE_FOLDER/${0##*/}; [ -f "$SELF" ] || SELF=$(readlink -f "$0")
    echo "running [$ME] on login node [$HOSTNAME]"
    mkdir -p $WORK_FOLDER
    cp $0 $WORK_FOLDER
    cd $WORK_FOLDER
    sbatch $ME
    squeue --me --format="%.9i %.40j %.9P %.4C %.10m %.7T %.9M %.10l %.5D %.19V %.R"
else
    echo "running [$ME] on [$HOSTNAME] in slurm"
    cd $WORK_FOLDER
    disrupt_activate || exit 1
    # memory-limit raised to 44GB: Phase 1 runs alone (before the Phase 2 pool) so it gets the
    # whole 48G box; more stays in RAM, ~12GiB less spills to the temp disk. The previous run
    # OOM'd not on RAM but on the temp-spill cap (institution-HHI spilled to 47.2GiB = the free
    # space on --temp-folder's filesystem). max_temp_directory_size is left at AUTO so DuckDB
    # won't overfill the disk. If it still fails: (a) point --temp-folder at a filesystem with
    # more free space, and/or (b) once you've confirmed real free space, add
    # --max-temp-size=<NNN>GB to use it. Check first:  df -h <temp-folder>
    python3 $CODE_FOLDER/2026-06-26-StageC-prepare-paper-meta-sciscinet.py \
        --cpus=${SLURM_CPUS_PER_TASK} --memory-limit=44GB --work-folder=$WORK_FOLDER
fi
