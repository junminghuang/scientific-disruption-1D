#!/bin/bash
#SBATCH --job-name=build-sciscinet-edges
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4        # DuckDB threads
#SBATCH --mem-per-cpu=5G         # 4 x 5G = 20G. Real magnitudes (first run): 1.98e8 articles,
                                 # 1.6e9 edges. Peak is now A2's article-id hash (~8-10GB);
                                 # A3 was restructured to per-community node sets (<1GB), so it
                                 # no longer does the 1.98e8-key global distinct that OOM'd at
                                 # 24GB. articles/edges live in an on-disk db (not RAM) and
                                 # DuckDB spills past memory_limit to temp_directory. Still a
                                 # low mem/core ratio + modest total -> backfills -> short queue.
                                 # Dial down once a successful run reports MaxRSS.
#SBATCH --time=12:00:00
#SBATCH --output=slurm-%j-%x.out
source "${DISRUPT_ENV_SH:-$(cd "$(dirname "$0")" && pwd)/../../code/env.sh}" || { echo "ERROR: cannot source code/env.sh (set DISRUPT_ENV_SH when running a copied driver)" >&2; exit 1; }   # DISRUPT_PROJECT_ROOT, disrupt_activate, is_login_node

# Stage 0 + Stage A: doctype audit, article-only edges, paper2local, edges-sharded.
# Run this FIRST. Stage B and Stage C depend only on its outputs and then run concurrently.

JOBNAME=build-sciscinet-edges
ME=${0##*/}
ROOT_FOLDER=${ROOT_FOLDER:-$DISRUPT_PROJECT_ROOT}
export CODE_FOLDER=${CODE_FOLDER:-$(cd "$(dirname "$0")" && pwd)}   # this release: the scripts sit beside this driver; exported so a copy submitted from a run folder (sbatch --export=ALL) keeps it-sciscinet
WORK_FOLDER=$ROOT_FOLDER/experiment/$(date +'%Y-%m-%d')-$JOBNAME/
if is_login_node; then  # login node
    freeze_sources || exit 1; SELF=$CODE_FOLDER/${0##*/}; [ -f "$SELF" ] || SELF=$(readlink -f "$0")
    echo "running [$ME] on login node [$HOSTNAME]"
    mkdir -p $WORK_FOLDER
    cp $0 $WORK_FOLDER
    cd $WORK_FOLDER
    sbatch $ME
    squeue --me --format="%.9i %.40j %.9P %.4C %.10m %.7T %.9M %.10l %.5D %.19V %.R"
else  # compute node
    echo "running [$ME] on [$HOSTNAME] in slurm"
    cd $WORK_FOLDER
    disrupt_activate || exit 1
    # memory-limit kept ~4GB under the 16G allocation as headroom for the non-DuckDB work
    # (pyarrow reads, np.sort, the per-community paper2local dict). DuckDB spills the rest
    # to temp_directory; articles/edges are backed by an on-disk db under
    # data-intermediate-sciscinet/ (also the A1/A2 resume checkpoint), so peak RAM no longer
    # scales with the ~1e9-row edge table. Resubmitting this job RESUMES (A1/A2/A3/A4 each
    # skip if already done); add --fresh to force a clean rebuild.
    python3 $CODE_FOLDER/2026-06-26-StageA-build-sciscinet-edges.py \
        --cpus=${SLURM_CPUS_PER_TASK} --memory-limit=16GB --work-folder=$WORK_FOLDER
fi
