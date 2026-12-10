#!/bin/bash
#SBATCH --job-name=award-teamsize
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=16G
#SBATCH --time=02:00:00
#SBATCH --output=slurm-%A-%x.out

# Award-paper vs corpus team size, without the pub_year >= 1950 floor.
#
# Login node: submits this file. Compute node: runs the python beside it in
# code/one-time-task/. Data paths come from code/utils.py (ROOT, PAPER_META_FOLDER).
# Ground truth is read from code/disrupt.yaml.
# CSVs go to data-intermediate/nobel-teamsize/, named with the run date.
#
#   ./code/one-time-task/2026-09-29-award-teamsize.sh

source "${DISRUPT_ENV_SH:-$(cd "$(dirname "$0")" && pwd)/../code/env.sh}" || { echo "ERROR: cannot source code/env.sh (set DISRUPT_ENV_SH when running a copied driver)" >&2; exit 1; }   # DISRUPT_PROJECT_ROOT, disrupt_activate, is_login_node
JOBNAME=award-teamsize
ME=${0##*/}
PY=2026-09-29-award-teamsize.py
ROOT_FOLDER=${ROOT_FOLDER:-$DISRUPT_PROJECT_ROOT}
SCRIPT_FOLDER=${CODE_FOLDER}        # this release: anchored (exported by env.sh / freeze_sources), not the copied driver's folder
RUN_DATE=$(TZ=America/New_York date +%F)
WORK_FOLDER=$ROOT_FOLDER/experiment/$RUN_DATE-$JOBNAME
PAPER_META=$ROOT_FOLDER/data-intermediate/citation-network/paper-meta

if [ ! -d "$PAPER_META" ]; then
    echo "paper-meta not found at $PAPER_META"
    echo "Run this on della. paper-meta is not on the laptop."
    exit 1
fi
if [ ! -f "$SCRIPT_FOLDER/$PY" ]; then
    echo "missing $SCRIPT_FOLDER/$PY"
    exit 1
fi

if is_login_node; then

    freeze_sources || exit 1; SELF=$CODE_FOLDER/${0##*/}; [ -f "$SELF" ] || SELF=$(readlink -f "$0")
    echo "running [$ME] on login node [$HOSTNAME]; submitting"
    mkdir -p "$WORK_FOLDER"
    cp "$0" "$WORK_FOLDER/"
    cd "$WORK_FOLDER" || exit 1
    sbatch --export=ALL --cpus-per-task=1 --mem=16G --time=02:00:00 "$ME"
    squeue --me --format="%.9i %.40j %.9P %.4C %.10m %.7T %.9M %.10l %.5D %.19V %.R"
else
    echo "running [$ME] on [$HOSTNAME]"
    cd "$WORK_FOLDER" || exit 1
    disrupt_activate || exit 1
    python3 "$SCRIPT_FOLDER/$PY"
fi
