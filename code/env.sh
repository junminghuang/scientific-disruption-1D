# Shared shell settings for the released drivers (sourced by every .sh in a-computation/ and b-collect/).
#   DISRUPT_PROJECT_ROOT   data workspace (default: repository root; must hold data-publish/, data-intermediate/ ...)
#   DISRUPT_CONDA_SH       conda.sh to source before activating (default: none -> the current python3 is used)
#   DISRUPT_CONDA_ENV      conda environment name (default: disruptive)
#   DISRUPT_MODULE         `module load` argument on clusters that use Lmod (default: none)
# Production values (della, 2026): DISRUPT_MODULE=anaconda3/2025.6 DISRUPT_CONDA_SH=/usr/licensed/anaconda3/2025.6/etc/profile.d/conda.sh
_ENV_SH_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
export DISRUPT_ENV_SH=$_ENV_SH_DIR/env.sh          # drivers copied into a run folder (sbatch) find this file through the exported variable
export DISRUPT_PROJECT_ROOT=${DISRUPT_PROJECT_ROOT:-$(cd "$_ENV_SH_DIR/.." && pwd)}
export OPENALEX_WORKS_DIR=${OPENALEX_WORKS_DIR:-$DISRUPT_PROJECT_ROOT/data-openalex/works}   # A1/A2 input (OpenAlex works dump)
export SCISCINET_DATA_DIR=${SCISCINET_DATA_DIR:-$DISRUPT_PROJECT_ROOT/data-sciscinet}        # A6 input (SciSciNet V2 parquet files)
ROOT_FOLDER=${ROOT_FOLDER:-$DISRUPT_PROJECT_ROOT}
REPO_ROOT=$(cd "$_ENV_SH_DIR/.." && pwd)
disrupt_record_start () {    # EXECUTION-TIME RECORD (compute branch of a Slurm job): run folder of the ACTUAL start date, exclusive
    # snapshot of the batch script as executed, stdout/stderr log, metadata with the final exit status (EXIT trap). Called by
    # disrupt_activate when inside an allocation, so every driver's compute branch is covered without per-driver edits.
    [ -z "$DISRUPT_RECORDED" ] || return 0
    local day ts dir job id snap
    day=$(TZ=America/New_York date +%F); ts=$(TZ=America/New_York date +%Y-%m-%d-%H-%M-%S)
    job=${SLURM_JOB_NAME:-${DISRUPT_DRIVER_NAME:-driver}}; job=${job}
    id=${SLURM_ARRAY_JOB_ID:-${SLURM_JOB_ID:-local}}${SLURM_ARRAY_TASK_ID:+_$SLURM_ARRAY_TASK_ID}-$$
    for base in "$DISRUPT_PROJECT_ROOT/experiment" "$REPO_ROOT/experiment"; do
        dir=$base/$day-$job
        mkdir -p "$dir" 2>/dev/null && touch "$dir/.probe-$$" 2>/dev/null && { rm -f "$dir/.probe-$$"; break; }
        dir=""
    done
    [ -n "$dir" ] || { echo "ERROR: no writable run directory for the execution record" >&2; return 1; }
    snap=$dir/${DISRUPT_DRIVER_NAME:-driver}-exec-$ts-$id.sh
    ( set -o noclobber; cat "$0" > "$snap" ) 2>/dev/null || { echo "ERROR: cannot snapshot the executing script to $snap" >&2; return 1; }
    DISRUPT_RUN_LOG=$dir/$day-$job-$ts-$id.log; DISRUPT_RUN_META=$dir/$day-$job-$ts-$id-meta.txt
    ( set -o noclobber; : > "$DISRUPT_RUN_LOG" ) 2>/dev/null || { echo "ERROR: log exists: $DISRUPT_RUN_LOG" >&2; return 1; }
    exec > >(tee -a "$DISRUPT_RUN_LOG") 2>&1
    DISRUPT_RUN_START=$(TZ=America/New_York date -Iseconds); DISRUPT_RUN_SNAP=$snap; DISRUPT_RUN_ARGS="$*"
    disrupt_write_meta () { printf '%s\n' "start=$DISRUPT_RUN_START" "end=$(TZ=America/New_York date -Iseconds)" "timezone=America/New_York" \
        "status=$1" "host=$HOSTNAME" "slurm_job_id=${SLURM_JOB_ID:-}" "slurm_array_job_id=${SLURM_ARRAY_JOB_ID:-}" "slurm_array_task_id=${SLURM_ARRAY_TASK_ID:-}" \
        "driver=${DISRUPT_DRIVER_NAME:-}" "driver_args=$DISRUPT_RUN_ARGS" "executed_script_snapshot=$DISRUPT_RUN_SNAP" \
        "executed_script_sha256=$(sha256sum "$DISRUPT_RUN_SNAP" | cut -c1-64)" "code_folder=$CODE_FOLDER" \
        "frozen_source=${DISRUPT_FROZEN_SOURCE:-}" "frozen_source_sha256_list=${DISRUPT_FROZEN_SOURCE:+$DISRUPT_FROZEN_SOURCE.sha256}" \
        "workspace=$DISRUPT_PROJECT_ROOT" "cwd=$PWD" "log=$DISRUPT_RUN_LOG" "python=$(python3 --version 2>&1)" \
        "versions=$(python3 -c "import numpy,pandas; print(f\"numpy {numpy.__version__} pandas {pandas.__version__}\")" 2>/dev/null)" > "$DISRUPT_RUN_META"; }
    disrupt_write_meta running
    trap 'rc=$?; disrupt_write_meta "exit $rc"; echo "[record] exit $rc; $DISRUPT_RUN_META"' EXIT
    export DISRUPT_RECORDED=1
    echo "[record] $job: snapshot $snap; log $DISRUPT_RUN_LOG"
}
disrupt_activate () {        # fail-fast: a broken module/conda setting never falls through to another python.
    # Inside a Slurm allocation the execution record is opened first (actual start date, snapshot, log, exit status).
    if [ -n "$SLURM_JOB_ID" ]; then disrupt_record_start "$@" || return 1; fi
    if [ -n "$DISRUPT_MODULE" ]; then module load "$DISRUPT_MODULE" || return 1; fi
    if [ -n "$DISRUPT_CONDA_SH" ]; then
        source "$DISRUPT_CONDA_SH" || return 1
        conda activate "${DISRUPT_CONDA_ENV:-disruptive}" || return 1
    fi
    python3 -c 'import numpy, scipy, pandas, pyarrow' || { echo "ERROR: the python3 on PATH lacks numpy/scipy/pandas/pyarrow (see environment.yml)" >&2; return 1; }
}
is_login_node () {           # the production drivers submitted from the Princeton login nodes; set DISRUPT_LOGIN_NODE=1 elsewhere.
    [ -z "$SLURM_JOB_ID" ] || return 1          # inside an allocation never "login": a driver must compute, not resubmit itself
    [ "$DISRUPT_LOGIN_NODE" = "1" ] || [[ $HOSTNAME == tiger*.princeton.edu ]] || [[ $HOSTNAME == della*.princeton.edu ]] || [ "$HOSTNAME" = adroit5 ]
}
# The folder of the driver that sourced this file (its sibling scripts live there). Exported so that a driver copied into a
# run folder and submitted with sbatch --export=ALL still finds them. A driver may override it before sourcing.
export CODE_FOLDER=${CODE_FOLDER:-$(cd "$(dirname "${BASH_SOURCE[1]:-$0}")" && pwd)}
export DISRUPT_DRIVER_NAME=${DISRUPT_DRIVER_NAME:-$(basename "${BASH_SOURCE[1]:-$0}" .sh)}   # the driver that sourced this file
freeze_sources () {          # SUBMISSION-TIME FREEZE (login node): copy the component folder of the calling driver and <repo>/code into
    # <workspace>/experiment/<date>-frozen-source/<ts>-<pid>/, verify the copy, and point CODE_FOLDER / DISRUPT_ENV_SH at it.
    # The driver then sbatch-es ITSELF FROM THE FROZEN COPY (sbatch --export=ALL carries the two variables), so a queued job can
    # never pick up a later edit. Idempotent inside a job (already frozen) and when CODE_FOLDER already lies under a frozen tree.
    case "$CODE_FOLDER" in *"-frozen-source/"*) return 0;; esac
    [ -z "$SLURM_JOB_ID" ] || return 0
    local day ts dest comp
    day=$(TZ=America/New_York date +%F); ts=$(TZ=America/New_York date +%Y-%m-%d-%H-%M-%S)
    for base in "$DISRUPT_PROJECT_ROOT/experiment" "$REPO_ROOT/experiment"; do
        dest=$base/$day-frozen-source/$ts-$$
        mkdir -p "$dest" 2>/dev/null && touch "$dest/.probe" 2>/dev/null && { rm -f "$dest/.probe"; break; }
        dest=""
    done
    [ -n "$dest" ] || { echo "ERROR: no writable folder for the frozen source" >&2; return 1; }
    comp=${CODE_FOLDER##*/}                                  # a-computation | b-collect | sciscinet (nested)
    if [ "$comp" = "sciscinet" ]; then
        cp -r "$CODE_FOLDER/.." "$dest/a-computation" || return 1; comp=a-computation/sciscinet
    else
        cp -r "$CODE_FOLDER" "$dest/$comp" || return 1
    fi
    cp -r "$REPO_ROOT/code" "$dest/code" && cp "$REPO_ROOT/environment.yml" "$dest/" || return 1
    ( cd "$dest" && find . -type f ! -path '*/__pycache__/*' | sort | xargs sha256sum ) > "$dest.sha256" || return 1
    ( cd "$dest" && sha256sum -c --quiet "$dest.sha256" ) || { echo "ERROR: frozen source verification failed" >&2; return 1; }
    export CODE_FOLDER=$dest/$comp DISRUPT_ENV_SH=$dest/code/env.sh DISRUPT_FROZEN_SOURCE=$dest
    echo "[freeze] sources frozen at $dest (sha256 list $dest.sha256); jobs run from this copy"
}
