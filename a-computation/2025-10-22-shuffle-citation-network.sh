#!/bin/bash
#SBATCH --job-name=shuffle-citation-network
#SBATCH --nodes=1                # node count
#SBATCH --ntasks=1               # total number of tasks across all nodes. a task is an instance of a running program
#SBATCH --cpus-per-task=8        # cpu-cores per task (>1 if multi-threaded tasks)
#SBATCH --mem-per-cpu=2G         # memory per cpu-core (4G per cpu-core is default)
#SBATCH --time=1:00:00          # total run time limit (HH:MM:SS). Increased for 100x100=10000 shards
#SBATCH --output=slurm-%j-%x.out # format this output file as slurm-[job id]-[job name].out

# Shuffle citation network with degree-preserving randomization
#
# Usage:
#   ./2025-10-22-shuffle-citation-network.sh          # Run with replica=0 (default)
#   ./2025-10-22-shuffle-citation-network.sh 0        # Run with replica=0
#   ./2025-10-22-shuffle-citation-network.sh 1        # Run with replica=1
#   ./2025-10-22-shuffle-citation-network.sh 2        # Run with replica=2
#   ...
#   for replica in $(seq 0 49); do bash 2025-10-22-shuffle-citation-network.sh $replica; done
#
# Arguments:
#   $1 - replica: integer for reproducibility. used as global seed to generate per-shard local seed. (default: 0)

# Parse arguments
source "${DISRUPT_ENV_SH:-$(cd "$(dirname "$0")" && pwd)/../code/env.sh}" || { echo "ERROR: cannot source code/env.sh (set DISRUPT_ENV_SH when running a copied driver)" >&2; exit 1; }   # DISRUPT_PROJECT_ROOT, disrupt_activate, is_login_node
REPLICA=${1:-0}

JOBNAME=shuffle-citation-network-${REPLICA}
ME=${0##*/}   # this bash file's name
ROOT_FOLDER=${ROOT_FOLDER:-$DISRUPT_PROJECT_ROOT}
WORK_FOLDER=$ROOT_FOLDER/experiment/$(date +'%Y-%m-%d')-$JOBNAME/

if is_login_node; then  # run on login node

    freeze_sources || exit 1; SELF=$CODE_FOLDER/${0##*/}; [ -f "$SELF" ] || SELF=$(readlink -f "$0")
    echo "running [$ME] on login node [$HOSTNAME]"
    echo "Replica: $REPLICA"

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
    
    # Submit job with replica as argument
    echo "sbatch --job-name=$JOBNAME $ME $REPLICA"
    sbatch --job-name=$JOBNAME $ME $REPLICA

    echo 'squeue --me --format="%.9i %.40j %.9P %.4C %.10m %.7T %.9M %.10l %.5D %.19V %.R"'
    squeue --me --format="%.9i %.40j %.9P %.4C %.10m %.7T %.9M %.10l %.5D %.19V %.R"
else  # tiger-xxxxxx, della-vis2: run in slurm
    echo "running [$ME] on [$HOSTNAME] in slurm"
    echo "Replica: $REPLICA"
    
    cd $WORK_FOLDER
    disrupt_activate || exit 1
    
    echo "python3 $CODE_FOLDER/2025-10-22-shuffle-citation-network.py --replica=${REPLICA} --shuffled_matrices_folder=$ROOT_FOLDER/data-intermediate/citation-network-shuffled/ --cpus=${SLURM_CPUS_PER_TASK} --work-folder=$WORK_FOLDER"
    python3 $CODE_FOLDER/2025-10-22-shuffle-citation-network.py --replica=${REPLICA} --shuffled_matrices_folder=$ROOT_FOLDER/data-intermediate/citation-network-shuffled/ --cpus=${SLURM_CPUS_PER_TASK} --work-folder=$WORK_FOLDER
fi



# ================================================================================
#                               Slurm Job Statistics                              
# ================================================================================
#          Job ID: 4345554
#    User/Account: <redacted>
#        Job Name: shuffle-citation-network-0
#           State: COMPLETED
#           Nodes: 1
#       CPU Cores: 8
#      CPU Memory: 16GB (2GB per CPU-core)
#   QOS/Partition: short/cpu
#         Cluster: della
#      Start Time: Fri Jan 30, 2026 at 8:31 PM
#        Run Time: 00:13:16
#      Time Limit: 12:00:00

#                               Overall Utilization                               
# ================================================================================
#   CPU utilization  [|||||||||||||||||||||||||||||||||||||||||||||  91%]
#   CPU memory usage [||||||||||||||||||||||||||||||||||             68%]

#                               Detailed Utilization                              
# ================================================================================
#   CPU utilization per node (CPU time used/run time)
#       della-i13n5: 01:37:32/01:46:08 (efficiency=91.9%)

#   CPU memory usage per node - used/allocated
#       della-i13n5: 10.9GB/16GB (1.4GB/2GB per core of 8)

#                                      Notes                                      
# ================================================================================
#   * See the URL below for various job metrics plotted as a function of time:
#       (job statistics URL of the cluster portal, removed)

#   * Have a nice day!