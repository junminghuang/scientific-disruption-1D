#!/bin/bash
#SBATCH --job-name=build-citing-database    # create a short name for your job
#SBATCH --nodes=1                # node count
#SBATCH --ntasks=1               # total number of tasks across all nodes. a task is an instance of a running program
#SBATCH --cpus-per-task=1        # cpu-cores per task (>1 if multi-threaded tasks). needs 12 cpus to calculate nabla. needs 1 cpu to simulate.
#SBATCH --mem-per-cpu=8G         # memory per cpu-core (4G per cpu-core is default)
#SBATCH --time=20:00:00          # total run time limit (HH:MM:SS)

# https://researchcomputing.princeton.edu/computational-hardware/tiger/tutorials
# https://hpcc.usc.edu/support/documentation/slurm/
# statistics from previous experiments (State: COMPLETED): total mem 8GB, total CPU 2, total GPU >= 1, total time 1-4 hr

source "${DISRUPT_ENV_SH:-$(cd "$(dirname "$0")" && pwd)/../code/env.sh}" || { echo "ERROR: cannot source code/env.sh (set DISRUPT_ENV_SH when running a copied driver)" >&2; exit 1; }   # DISRUPT_PROJECT_ROOT, disrupt_activate, is_login_node
disrupt_activate || exit 1
cd "$CODE_FOLDER"
python3 "$CODE_FOLDER/a1-extract-citing-edges.py" --openalex-works="${OPENALEX_WORKS_DIR:-$ROOT_FOLDER/data-openalex/works}" --out-folder="$ROOT_FOLDER/data-intermediate/citation-csv"   # this release: explicit wrapper (the original __main__ had the extraction commented out)