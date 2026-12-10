#!/bin/bash
#SBATCH --job-name=extract-paper-meta
#SBATCH --nodes=1                # node count
#SBATCH --ntasks=1               # total number of tasks across all nodes. a task is an instance of a running program
#SBATCH --cpus-per-task=8        # cpu-cores per task (>1 if multi-threaded tasks)
#SBATCH --mem-per-cpu=4G         # memory per cpu-core (4G per cpu-core is default)
#SBATCH --time=3:00:00           # total run time limit (HH:MM:SS).
#SBATCH --output=slurm-%j-%x.out # format this output file as slurm-[job id]-[job name].out

# Submit: bash 2026-02-11-extract-paper-meta.sh
source "${DISRUPT_ENV_SH:-$(cd "$(dirname "$0")" && pwd)/../code/env.sh}" || { echo "ERROR: cannot source code/env.sh (set DISRUPT_ENV_SH when running a copied driver)" >&2; exit 1; }   # DISRUPT_PROJECT_ROOT, disrupt_activate, is_login_node
JOBNAME=extract-paper-meta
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
    
    # Submit job
    echo "sbatch --job-name=$JOBNAME $ME"
    sbatch --job-name=$JOBNAME $ME

    echo 'squeue --me --format="%.9i %.45j %.9P %.4C %.10m %.7T %.9M %.10l %.5D %.19V %.R"'
    squeue --me --format="%.9i %.45j %.9P %.4C %.10m %.7T %.9M %.10l %.5D %.19V %.R"
else  # tiger-xxxxxx, della-vis2: run in slurm
    echo "running [$ME] on [$HOSTNAME] in slurm"
    
    cd $WORK_FOLDER
    disrupt_activate || exit 1
    cd "$CODE_FOLDER"
    echo "python3 2026-02-11-extract-paper-meta.py --cpus=${SLURM_CPUS_PER_TASK} --work-folder $WORK_FOLDER"
    python3 2026-02-11-extract-paper-meta.py --cpus=${SLURM_CPUS_PER_TASK} --work-folder "$WORK_FOLDER" --data-dir "${OPENALEX_WORKS_DIR:-$ROOT_FOLDER/data-openalex/works}"
fi