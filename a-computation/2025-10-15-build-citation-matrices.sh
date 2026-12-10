#!/bin/bash
#SBATCH --job-name=build-citation-matrices
#SBATCH --nodes=1                # node count
#SBATCH --ntasks=1               # total number of tasks across all nodes. a task is an instance of a running program
#SBATCH --cpus-per-task=8        # cpu-cores per task (>1 if multi-threaded tasks)
#SBATCH --mem-per-cpu=4G         # memory per cpu-core (4G per cpu-core is default)
#SBATCH --time=8:00:00           # total run time limit (HH:MM:SS).
#SBATCH --output=slurm-%j-%x.out # format this output file as slurm-[job id]-[job name].out


# After 'Phase 1' is done (building paper2local), 
# launch multiple sessions of `2025-10-15-build-citation-matrices.sh` to speed up.


# this is a template bash script used for Slurm high performance computing platform like Princeton and Peking University
source "${DISRUPT_ENV_SH:-$(cd "$(dirname "$0")" && pwd)/../code/env.sh}" || { echo "ERROR: cannot source code/env.sh (set DISRUPT_ENV_SH when running a copied driver)" >&2; exit 1; }   # DISRUPT_PROJECT_ROOT, disrupt_activate, is_login_node
JOBNAME=build-citation-matrices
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
    echo "python3 $CODE_FOLDER/2025-10-15-build-citation-matrices.py --cpus=${SLURM_CPUS_PER_TASK} --work-folder=$WORK_FOLDER"
    python3 $CODE_FOLDER/2025-10-15-build-citation-matrices.py --cpus=${SLURM_CPUS_PER_TASK} --work-folder=$WORK_FOLDER
fi



# Phase 1: Partitioning papers by last-digit communities in parallel...
# ================================================================================
#                               Slurm Job Statistics                              
# ================================================================================
#          Job ID: 1430610
#    User/Account: <redacted>
#        Job Name: build-citation-matrices
#           State: COMPLETED
#           Nodes: 1
#       CPU Cores: 1
#      CPU Memory: 24GB
#   QOS/Partition: short/cpu
#         Cluster: della
#      Start Time: Thu Oct 16, 2025 at 4:39 PM
#        Run Time: 01:05:41
#      Time Limit: 20:00:00

#                               Overall Utilization                               
# ================================================================================
#   CPU utilization  [|||||||||||||||||||||||||||||||||||||||||||||||96%]
#   CPU memory usage (Value was erroneously found to be >100%)

#                               Detailed Utilization                              
# ================================================================================
#   CPU utilization per node (CPU time used/run time)
#       della-i13n14: 01:03:28/01:05:41 (efficiency=96.6%)

#   CPU memory usage per node - used/allocated
#       della-i13n14: 24.5GB/24GB 

# Phase 2: Building 100x100 CSR/CSC blocks in parallel...
# ================================================================================
#                               Slurm Job Statistics                              
# ================================================================================
#          Job ID: 4119702
#    User/Account: <redacted>
#        Job Name: build-citation-matrices
#           State: COMPLETED
#           Nodes: 1
#       CPU Cores: 4
#      CPU Memory: 16GB (4GB per CPU-core)
#   QOS/Partition: short/cpu
#         Cluster: della
#      Start Time: Sat Jan 24, 2026 at 12:39 AM
#        Run Time: 02:00:00
#      Time Limit: 08:00:00

#                               Overall Utilization                               
# ================================================================================
#   CPU utilization  [|||||||||||||||||||||||||||||||||||||||||||||||97%]
#   CPU memory usage [|||||||||||||||||||                            39%]

#                               Detailed Utilization                              
# ================================================================================
#   CPU utilization per node (CPU time used/run time)
#       della-r3c2n5: 07:48:40/08:00:00 (efficiency=97.6%)

#   CPU memory usage per node - used/allocated
#       della-r3c2n5: 6.3GB/16GB (1.6GB/4GB per core of 4)