#!/bin/bash
#SBATCH --job-name=build-citation-matrices-sciscinet
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem-per-cpu=4G
#SBATCH --time=8:00:00
#SBATCH --output=slurm-%j-%x.out

# Stage B: build the 100x100 csr/csc/T-csc shards from edges-sharded.
# Depends on Stage A. Launch several instances of this script to parallelize blocks
# (the .busy/.done flags de-duplicate work across instances). Runs concurrently with Stage C.

source "${DISRUPT_ENV_SH:-$(cd "$(dirname "$0")" && pwd)/../../code/env.sh}" || { echo "ERROR: cannot source code/env.sh (set DISRUPT_ENV_SH when running a copied driver)" >&2; exit 1; }   # DISRUPT_PROJECT_ROOT, disrupt_activate, is_login_node
JOBNAME=build-citation-matrices-sciscinet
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
    python3 $CODE_FOLDER/2026-06-26-StageB-build-citation-matrices-sciscinet.py \
        --cpus=${SLURM_CPUS_PER_TASK} --work-folder=$WORK_FOLDER
fi
