#!/bin/bash
#SBATCH --job-name=prepare-community-paper-meta      # Job name
#SBATCH --output=prepare-community-paper-meta-%j.out  # Standard output log (%j = job ID)
#SBATCH --error=prepare-community-paper-meta-%j.err   # Standard error log
#SBATCH --time=1:00:00             # Time limit (15 min)
#SBATCH --ntasks=1                 # Run on a single CPU
#SBATCH --cpus-per-task=10         # 10 parallel workers
#SBATCH --mem-per-cpu=2G           # memory per cpu-core (4G per cpu-core is default)

source "${DISRUPT_ENV_SH:-$(cd "$(dirname "$0")" && pwd)/../code/env.sh}" || { echo "ERROR: cannot source code/env.sh (set DISRUPT_ENV_SH when running a copied driver)" >&2; exit 1; }   # DISRUPT_PROJECT_ROOT, disrupt_activate, is_login_node
JOBNAME=prepare-community-paper-meta
ME=${0##*/}   # this bash file's name
ROOT_FOLDER=${ROOT_FOLDER:-$DISRUPT_PROJECT_ROOT}
WORK_FOLDER=$ROOT_FOLDER/experiment/$(date +'%Y-%m-%d')-$JOBNAME/
if is_login_node; then  # run on login node
    freeze_sources || exit 1; SELF=$CODE_FOLDER/${0##*/}; [ -f "$SELF" ] || SELF=$(readlink -f "$0")
    echo "running [$ME] on login node [$HOSTNAME]"

    echo "mkdir -p $WORK_FOLDER"
    mkdir -p $WORK_FOLDER
    echo "cp $0 $WORK_FOLDER"
    cp $0 $WORK_FOLDER  # $0 is the full path to this bash file from the current folder
    
    echo "cd $ROOT_FOLDER/code"
    cd $ROOT_FOLDER/code

    echo "cd $ROOT_FOLDER/common"
    cd $ROOT_FOLDER/common
    
    echo "cd $WORK_FOLDER"
    cd $WORK_FOLDER
    echo "sbatch $ME"
    sbatch $ME

    echo 'squeue --me --format="%.9i %.40j %.9P %.4C %.10m %.7T %.9M %.10l %.5D %.19V %.R"'
    squeue --me --format="%.9i %.40j %.9P %.4C %.10m %.7T %.9M %.10l %.5D %.19V %.R"
else  # tiger-xxxxxx, della-vis2: run in slurm
    echo "running [$ME] on [$HOSTNAME] in slurm"
    cd $WORK_FOLDER
    disrupt_activate || exit 1
    echo "python3 $CODE_FOLDER/2026-01-27-prepare-community-paper-meta.py --cpus=${SLURM_CPUS_PER_TASK}"
    python3 $CODE_FOLDER/2026-01-27-prepare-community-paper-meta.py --cpus=${SLURM_CPUS_PER_TASK}
fi



# [2026-Feb-12 18:04:29][prepare-community-paper-meta][INFO][2026-01-27-prepare-community-paper-meta.py:287] ================================================================================
# [2026-Feb-12 18:04:29][prepare-community-paper-meta][INFO][2026-01-27-prepare-community-paper-meta.py:288] Processing complete!
# [2026-Feb-12 18:04:29][prepare-community-paper-meta][INFO][2026-01-27-prepare-community-paper-meta.py:289] Successfully processed: 100/100 communities
# [2026-Feb-12 18:04:29][prepare-community-paper-meta][INFO][2026-01-27-prepare-community-paper-meta.py:290] Total papers: 123,430,139
# [2026-Feb-12 18:04:29][prepare-community-paper-meta][INFO][2026-01-27-prepare-community-paper-meta.py:291] Total with metadata: 121,479,949 (98.4%)
# [2026-Feb-12 18:04:29][prepare-community-paper-meta][INFO][2026-01-27-prepare-community-paper-meta.py:292] Elapsed time: 0:25:59.527968
# [2026-Feb-12 18:04:29][prepare-community-paper-meta][INFO][2026-01-27-prepare-community-paper-meta.py:293] Output files saved to: <ROOT>/disruptive/data-intermediate/citation-network/paper-meta
# [2026-Feb-12 18:04:29][prepare-community-paper-meta][INFO][2026-01-27-prepare-community-paper-meta.py:294] ================================================================================
