#!/bin/bash
#SBATCH --job-name=data-publisher
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --array=0-120            # 121 disjoint pieces of data-publish/ (see TASK MAP); all may run at once
#SBATCH --cpus-per-task=2
#SBATCH --mem=16G
#SBATCH --time=1:00:00
#SBATCH --signal=TERM@60         # 60 s before the limit: the publisher removes its temp file and lock, exits 143
#SBATCH --output=slurm-%A_%a-%x.out

# 2026-12-09-data-publisher.sh: Slurm driver of 2026-12-09-data-publisher.py, the script that builds the
# public data package data-publish/ (data-raw + data-stat) from the pinned production folders. The publisher is
# sequential and streams one community at a time (~1 GB), so the wall clock is cut by running its disjoint pieces as
# one Slurm array (each piece = whole output files, never partial), then folding the per-task manifests into one.
#
# TASK MAP (array index -> publisher arguments; every task writes files no other task touches, under its own lock)
#     0          --what benchmarks stat                      benchmarks.csv + the whole data-stat/ tree
#     1..10      --what main        --parts (i-1)            data-raw/main-part-<k>.parquet
#    11..20      --what SI          --parts (i-11)           data-raw/SI-part-<k>.parquet
#    21..120     --what randomized  --parts k --replicas r   data-raw/randomized-replica-<r>-part-<k>.parquet
#                                   r = (i-21) div 10, k = (i-21) mod 10
#   merge job    --merge-manifests  (--dependency=afterany:<array>): one code identity across all manifests, full
#                inventory (121 data-raw + every data-stat file of the plan), byte counts, parquet footer rows + schema,
#                digit-wise row agreement, nothing unlisted on disk; exit 2 + 'package INCOMPLETE' otherwise
#
# FROZEN CODE: at submission this driver copies the publisher and itself into the submission run folder with a timestamp
# and submits/executes those frozen copies, so queued tasks never pick up a later edit; their sha256 go into the launch
# record and every task re-checks the publisher's hash before running. The merge rejects manifests from different hashes.
#
# ARCHIVE: each task (and the merge job) at its actual start, BEFORE reading anything else: NY date ->
# experiment/<run-date>-data-publisher/ (fallback project/experiment/... on permission errors only), exclusive
# snapshot of the batch script exactly as executed, wrapper log, wrapper metadata with the exit status (also for failures
# such as a missing launch record or a broken conda); the publisher adds its own snapshot, log and metadata there. Slurm's bootstrap stdout goes to the
# submission-date folder (sbatch cannot know the start date).
#
#   ./<this>.sh                        # login node: freeze code, --check-only pre-flight (~1-2 min, writes nothing), submit
#                                      # the 121-task array + the dependent merge job
#   CHECK=0 ./<this>.sh                # skip the pre-flight
#   ARRAY=5,17,42 ./<this>.sh          # re-submit selected tasks only (after a failure), then MERGE=1 ./<this>.sh
#   OVERWRITE=1 ARRAY=... ./<this>.sh  # rebuild pieces whose files exist (after a killed task, or a deliberate rebuild)
#   MERGE=1 ./<this>.sh                # only submit the merge job   (MERGE=1 LOCAL=1 ./<this>.sh runs it on the login node)
#   EXTRA="--allow-missing-scores" ./<this>.sh   # pass-through flags for the publisher (escape hatches; logged by the .py)
#   OUT_DIR=/scratch/.../data-publish ./<this>.sh  # another destination (default <ROOT_FOLDER>/data-publish)
#   ROOT_FOLDER=... PUBLISHER=... CONDA_SH=... CONDA_ENV=...   # explicit defaults below
#
# Memory: ~1 GB per task measured on the synthetic tree; 16 GB is the requested ceiling. CPUs: pyarrow's pool is capped
# through OMP_NUM_THREADS. Time: 1 h per task is the budget, not an estimate; nothing was timed at server scale. A task
# that hits the limit gets TERM, removes its temp file and lock and writes no manifest; the file it was writing is not
# left behind, but files it had already finished may be (task 0: benchmarks.csv and part of data-stat/; any task killed
# between the rename and the manifest). Re-submit the index with OVERWRITE=1 ARRAY=<i> to rebuild those. A SIGKILL (OOM)
# leaves <OUT_DIR>/.lock-<file> and possibly a temp file; check the job is dead, remove the lock by hand (never a
# live one), re-submit: the next attempt removes its predecessor's temp under the lock.

JOBNAME=data-publisher
SRC_NAME=2026-12-09-data-publisher     # creation-date/helper prefix of this driver; $0 is 'slurm_script' inside a job
ME=$SRC_NAME.sh
ROOT_FOLDER=${ROOT_FOLDER:-${DISRUPT_PROJECT_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}}   # this release: the data workspace
CODE_FOLDER=$ROOT_FOLDER/code
CONDA_SH=${CONDA_SH:-${DISRUPT_CONDA_SH:-}}        # production: /usr/licensed/anaconda3/2025.6/etc/profile.d/conda.sh on della
CONDA_ENV=${CONDA_ENV:-${DISRUPT_CONDA_ENV:-disruptive}}
pick () { for f in "$@"; do [ -f "$f" ] && { echo "$f"; return; }; done; echo "${!#}"; }
PUBLISHER=${PUBLISHER:-$(cd "$(dirname "$0")" && pwd)/2026-12-09-data-publisher.py}   # this release: beside this driver
OUT_DIR=${OUT_DIR:-$ROOT_FOLDER/data-publish}
OVERWRITE=${OVERWRITE:-0}
EXTRA=${EXTRA:-}
[ "$OVERWRITE" = "1" ] && OVERWRITE_FLAG=--overwrite || OVERWRITE_FLAG=

now_date () { TZ=America/New_York date +%F; }
now_ts ()   { TZ=America/New_York date +%Y-%m-%d-%H-%M-%S; }
sha ()      { sha256sum "$1" | cut -c1-64; }
run_dir () {                        # experiment/<date>-data-publisher; fallback project/experiment/... ONLY on a
    local d err                     # permission / read-only error; any other failure (full disk, bad path) is fatal
    for d in "$ROOT_FOLDER/experiment/$1-$JOBNAME" "$ROOT_FOLDER/project/experiment/$1-$JOBNAME"; do
        if err=$( { mkdir -p "$d" && touch "$d/.probe-$$"; } 2>&1 ); then rm -f "$d/.probe-$$"; echo "$d"; return 0; fi
        case "$err" in *"ermission denied"*|*"ead-only file system"*|*"not permitted"*) continue;; esac
        echo "ERROR: cannot create run directory $d: $err" >&2; return 1
    done
    echo "ERROR: no writable run directory under $ROOT_FOLDER/experiment or project/experiment (permissions)" >&2; return 1
}
uid () { echo "$(TZ=America/New_York date +%N | cut -c1-6)-$$-${RANDOM}"; }   # sub-second + pid + random: unique per invocation
freeze () {                         # exclusive copy: never overwrite an earlier snapshot
    ( set -o noclobber; cat "$1" > "$2" ) 2>/dev/null || { echo "ERROR: cannot create snapshot $2 (exists or unwritable)" >&2; return 1; }
}
task_args () {                      # array index -> publisher arguments (TASK MAP above)
    local i=$1
    if   [ "$i" -eq 0 ];   then echo "--what benchmarks stat"
    elif [ "$i" -le 10 ];  then echo "--what main --parts $((i-1))"
    elif [ "$i" -le 20 ];  then echo "--what SI --parts $((i-11))"
    elif [ "$i" -le 120 ]; then echo "--what randomized --parts $(( (i-21) % 10 )) --replicas $(( (i-21) / 10 ))"
    else echo "ERROR: array index $i outside 0..120" >&2; return 1
    fi
}
activate () {                       # fail-fast: a broken module/conda never falls through to another python
    if [ -f "$CONDA_SH" ]; then
        if [ -n "$DISRUPT_MODULE" ] && type module &>/dev/null; then module load "$DISRUPT_MODULE" || return 1; fi
        source "$CONDA_SH" || return 1
        conda activate "$CONDA_ENV" || return 1
    elif [ -n "$SLURM_JOB_ID" ] && [ "$ALLOW_SYSTEM_PYTHON" != "1" ]; then
        echo "ERROR: $CONDA_SH not found; set CONDA_SH or ALLOW_SYSTEM_PYTHON=1" >&2; return 1
    fi
    export OMP_NUM_THREADS=${SLURM_CPUS_PER_TASK:-2}      # pyarrow sizes its thread pool from this
    export PYTHONUNBUFFERED=1
}

# ============================================================================ inside a Slurm job (array task or merge job)
if [ -n "$SLURM_JOB_ID" ] || [ "$LOCAL_JOB" = "1" ]; then
    # 1. archive before anything can fail: run folder of the ACTUAL start date, exact batch script, wrapper log, metadata
    RUN_DATE=$(now_date); TS=$(now_ts); UID_=$(uid); RUN_DIR=$(run_dir "$RUN_DATE") || exit 1
    TASK=${SLURM_ARRAY_TASK_ID:-}; [ "$MERGE_JOB" = "1" ] && TAG=merge || TAG=task${TASK:-none}
    IDS="${SLURM_ARRAY_JOB_ID:-${SLURM_JOB_ID:-local}}${TASK:+_$TASK}"
    STAMP="$RUN_DIR/$RUN_DATE-$JOBNAME-wrapper-$TS-$UID_-$IDS"
    EXEC_SNAPSHOT="$RUN_DIR/$SRC_NAME-exec-$TS-$UID_-$IDS.sh"
    freeze "$0" "$EXEC_SNAPSHOT" || exit 1
    ( set -o noclobber; : > "$STAMP.log" ) 2>/dev/null || { echo "ERROR: log $STAMP.log exists" >&2; exit 1; }
    exec > >(tee -a "$STAMP.log") 2>&1
    START=$(TZ=America/New_York date -Iseconds); ARGS=; FROZEN_PY=; FROZEN_PY_SHA=; FROZEN_SH=
    write_meta () {
        printf '%s\n' "start=$START" "end=$(TZ=America/New_York date -Iseconds)" "timezone=America/New_York" "status=$1" \
            "host=$HOSTNAME" "slurm_job_id=${SLURM_JOB_ID:-}" "slurm_array_job_id=${SLURM_ARRAY_JOB_ID:-}" "slurm_array_task_id=${TASK:-}" \
            "args=$ARGS $OVERWRITE_FLAG $EXTRA" "frozen_py=$FROZEN_PY" "frozen_py_sha256=$FROZEN_PY_SHA" "frozen_sh=$FROZEN_SH" \
            "launch_env=${LAUNCH_ENV:-}" "executed_script_snapshot=$EXEC_SNAPSHOT" "executed_script_sha256=$(sha "$EXEC_SNAPSHOT")" \
            "out_dir=$OUT_DIR" "log=$STAMP.log" > "$STAMP-meta.txt"
    }
    fail () { echo "ERROR: $1" >&2; write_meta "failed: $1"; exit "${2:-1}"; }
    write_meta running
    echo "running [$ME] $TAG on [$HOSTNAME] at $START; archive $RUN_DIR"
    # 2. launch record, frozen publisher, arguments
    [ -n "$LAUNCH_ENV" ] && [ -f "$LAUNCH_ENV" ] || fail "launch record LAUNCH_ENV='${LAUNCH_ENV:-}' missing"
    FROZEN_PY=$(sed -n 's/^FROZEN_PY=//p' "$LAUNCH_ENV"); FROZEN_PY_SHA=$(sed -n 's/^FROZEN_PY_SHA=//p' "$LAUNCH_ENV")
    FROZEN_SH=$(sed -n 's/^FROZEN_SH=//p' "$LAUNCH_ENV")
    if [ "$MERGE_JOB" = "1" ]; then ARGS="--merge-manifests"; else ARGS=$(task_args "$TASK") || fail "bad array index '$TASK'"; fi
    echo "  $ARGS $OVERWRITE_FLAG $EXTRA"
    echo "  frozen publisher $FROZEN_PY"
    [ -f "$FROZEN_PY" ] || fail "frozen publisher missing"
    [ "$(sha "$FROZEN_PY")" = "$FROZEN_PY_SHA" ] || fail "frozen publisher hash changed since submission"
    activate || fail "environment activation failed"
    cd "$RUN_DIR" || fail "cd $RUN_DIR"
    python3 "$FROZEN_PY" --root "$ROOT_FOLDER" --out-dir "$OUT_DIR" $ARGS $OVERWRITE_FLAG $EXTRA
    RC=$?
    write_meta "exit $RC"; echo "[$ME] exit $RC"; exit $RC

# ============================================================================ login node: freeze, pre-flight, submit
elif [ "$DISRUPT_LOGIN_NODE" = "1" ] || [[ $HOSTNAME == tiger*.princeton.edu ]] || [[ $HOSTNAME == della*.princeton.edu ]] || [ "$HOSTNAME" == adroit5 ] || [ "$LOCAL_SUBMIT" = "1" ]; then
    SELF=$(readlink -f "$0")
    RUN_DATE=$(now_date); TS=$(now_ts); UID_=$(uid); WORK_FOLDER=$(run_dir "$RUN_DATE") || exit 1
    # the submission itself is an execution: snapshot, log and metadata with the final exit status (EXIT trap)
    SUB="$WORK_FOLDER/$RUN_DATE-$JOBNAME-submit-$TS-$UID_"
    freeze "$SELF" "$WORK_FOLDER/$SRC_NAME-submit-exec-$TS-$UID_.sh" || exit 1
    ( set -o noclobber; : > "$SUB.log" ) 2>/dev/null || { echo "ERROR: log $SUB.log exists" >&2; exit 1; }
    exec > >(tee -a "$SUB.log") 2>&1
    SUB_START=$(TZ=America/New_York date -Iseconds); SUB_STATUS=running
    sub_meta () { printf '%s\n' "start=$SUB_START" "end=$(TZ=America/New_York date -Iseconds)" "timezone=America/New_York" "status=$1" \
        "host=$HOSTNAME" "mode=${MERGE:+merge-}${DRY_RUN:+dry-run-}${ARRAY:+array-$ARRAY-}submission" "args=$*" "driver=$SELF" "driver_sha256=$(sha "$SELF")" \
        "publisher=$PUBLISHER" "frozen_py=${FROZEN_PY:-}" "frozen_sh=${FROZEN_SH:-}" "launch_env=${LAUNCH_ENV:-}" \
        "array_job=${JOBID:-}" "merge_job=${MERGEID:-}" "out_dir=$OUT_DIR" "log=$SUB.log" > "$SUB-meta.txt"; }
    sub_meta running; trap 'rc=$?; sub_meta "exit $rc"; echo "[$ME] submission exit $rc; archive $SUB-meta.txt"' EXIT
    echo "running [$ME] on login node [$HOSTNAME] at $SUB_START"
    echo "  PUBLISHER=$PUBLISHER"
    echo "  OUT_DIR=$OUT_DIR   OVERWRITE=$OVERWRITE   EXTRA=${EXTRA:-(none)}"
    echo "  run folder $WORK_FOLDER"
    [ -f "$PUBLISHER" ] || { echo "ERROR: not found: $PUBLISHER" >&2; exit 1; }
    PYBASE=${PUBLISHER##*/}
    FROZEN_PY="$WORK_FOLDER/${PYBASE%.py}-frozen-$TS-$UID_.py"; FROZEN_SH="$WORK_FOLDER/$SRC_NAME-frozen-$TS-$UID_.sh"
    freeze "$PUBLISHER" "$FROZEN_PY" && freeze "$SELF" "$FROZEN_SH" && chmod a-w "$FROZEN_PY" "$FROZEN_SH" || exit 1
    export LAUNCH_ENV="$WORK_FOLDER/$RUN_DATE-$JOBNAME-launch-$TS-$UID_.env"
    ( set -o noclobber; : > "$LAUNCH_ENV" ) || exit 1
    printf '%s\n' "ROOT_FOLDER=$ROOT_FOLDER" "OUT_DIR=$OUT_DIR" "OVERWRITE=$OVERWRITE" "EXTRA=$EXTRA" "PUBLISHER=$PUBLISHER" \
        "PUBLISHER_SHA=$(sha "$PUBLISHER")" "DRIVER=$SELF" "DRIVER_SHA=$(sha "$SELF")" \
        "FROZEN_PY=$FROZEN_PY" "FROZEN_PY_SHA=$(sha "$FROZEN_PY")" "FROZEN_SH=$FROZEN_SH" "FROZEN_SH_SHA=$(sha "$FROZEN_SH")" \
        "SUBMITTED=$(TZ=America/New_York date -Iseconds)" "HOST=$HOSTNAME" "ARRAY=${ARRAY:-0-120}" > "$LAUNCH_ENV"
    echo "  frozen: $FROZEN_PY ($(sed -n 's/^FROZEN_PY_SHA=//p' "$LAUNCH_ENV" | cut -c1-12)…)   launch record $LAUNCH_ENV"
    SBATCH_COMMON=(--signal=TERM@60 --cpus-per-task=2 --mem=16G)
    if [ "$MERGE" = "1" ]; then
        if [ "$LOCAL" = "1" ]; then
            MERGE_JOB=1 LOCAL_JOB=1 bash "$FROZEN_SH"; exit $?          # the job branch archives itself; the EXIT trap records ours
        fi
        sbatch "${SBATCH_COMMON[@]}" --export=ALL,MERGE_JOB=1 --array=0 --job-name=$JOBNAME-merge --time=0:30:00 \
            "--output=$WORK_FOLDER/slurm-%A-%x.out" "$FROZEN_SH"
        exit $?
    fi
    if [ "${CHECK:-1}" = "1" ]; then
        activate || { echo "ERROR: environment activation failed" >&2; exit 1; }
        echo "--- pre-flight: --check-only with the frozen publisher (pinned sources, schemas, .done markers, seeds; writes nothing)"
        ( cd "$WORK_FOLDER" && python3 "$FROZEN_PY" --root "$ROOT_FOLDER" --out-dir "$OUT_DIR" --check-only $EXTRA ) \
            || { echo "ERROR: pre-flight failed; nothing submitted" >&2; exit 1; }
    fi
    if [ "$OVERWRITE" != "1" ] && [ -d "$OUT_DIR/data-raw" ] && [ -n "$(ls -A "$OUT_DIR/data-raw" 2>/dev/null)" ] && [ -z "$ARRAY" ]; then
        echo "ERROR: $OUT_DIR/data-raw is not empty; use ARRAY=<ids> for a re-run of selected tasks, OVERWRITE=1 to rebuild, or another OUT_DIR" >&2
        exit 1
    fi
    if [ "$DRY_RUN" = "1" ]; then echo "DRY_RUN=1: would sbatch --array=${ARRAY:-0-120} $FROZEN_SH and the merge job"; exit 0; fi
    ARRAY_SPEC=${ARRAY:-0-120}
    JOBID=$(sbatch --parsable "${SBATCH_COMMON[@]}" --export=ALL --array="$ARRAY_SPEC" "--output=$WORK_FOLDER/slurm-%A_%a-%x.out" "$FROZEN_SH") || exit 1
    echo "  array job $JOBID (tasks $ARRAY_SPEC)"
    MERGEID=$(sbatch --parsable "${SBATCH_COMMON[@]}" --export=ALL,MERGE_JOB=1 --dependency=afterany:$JOBID --array=0 \
                     --job-name=$JOBNAME-merge --time=0:30:00 "--output=$WORK_FOLDER/slurm-%A-%x.out" "$FROZEN_SH") || exit 1
    echo "  merge job $MERGEID (after the array; exit 2 and 'package INCOMPLETE' in its log if anything is missing or inconsistent)"
    squeue --me --format="%.12i %.30j %.9P %.4C %.10m %.7T %.9M %.10l %.5D %.19V %.R" | head -20
else
    echo "not a login node and not inside Slurm; submit from della" >&2
    exit 1
fi
