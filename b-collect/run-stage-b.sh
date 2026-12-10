#!/bin/bash
# Stage B: rebuild the statistical tables (data-stat/) from the published paper-level data (data-raw/), with the unchanged
# production programs. One sequential driver for a workstation; the Slurm drivers of the production run sit beside it
# (2026-11-20-StageM-collect-citation-strata.sh etc.) for a cluster.
#
#   python3 ../code/download-data.py raw            # 36 GB into <ROOT>/data-publish/data-raw (once)
#   bash run-stage-b.sh                              # everything below; ~40 GB more under <ROOT>/data-intermediate
#   STEPS=rebuild,benchmarks bash run-stage-b.sh     # a subset of: rebuild benchmarks stageM mergedc stageH2 award
#   OVERWRITE=1 STEPS=stageM,mergedc bash ...      # re-run statistics steps, first removing exactly their earlier outputs
#                                                   # (the rebuilt input tree is never deleted: a full rebuild needs a new workspace)
#   PARTS=0 bash run-stage-b.sh                      # smoke test on one tenth of the data (statistics are then partial;
#                                                   # Stage H2 refuses a partial corpus by design)
# Outputs (compare with the published data-stat/):
#   <ROOT>/data-intermediate/evaluation/<date>/di-*-long.csv.gz + .stageF-busy/*.seeds   (Stage M)
#   <ROOT>/data-intermediate/evaluation/<date>-merged-c-groups-reflen1-v5/*.csv       (merged-c)
#   <ROOT>/data-intermediate/validation/<date>-exact1D/<date>-<window>/stageH2-*.csv  (Stage H2, six windows)
#   <ROOT>/data-intermediate/validation/<date>-exact1D-reflen10/<date>-diInf/          (Stage H2, reflen >= 10)
#   <ROOT>/data-intermediate/nobel-teamsize/<date>-award-teamsize-*.csv                (Figure 1 statistics)
set -o pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source "$HERE/../code/env.sh"
# ---- archive first (AGENTS.md): this driver, the whole released source tree and the configuration are snapshotted, and
# stdout/stderr are logged, before the environment is checked or any input is read. One folder per execution.
RUN_TS=$(TZ=America/New_York date +%Y-%m-%d-%H-%M-%S); RUN_DATE=${RUN_TS:0:10}; RUN_ID=$RUN_TS-$$-$RANDOM
RUN_DIR=""
for base in "$DISRUPT_PROJECT_ROOT/experiment" "$HERE/../experiment"; do
    d=$base/$RUN_DATE-b-collect
    if mkdir -p "$d" 2>/dev/null && touch "$d/.probe-$$" 2>/dev/null; then rm -f "$d/.probe-$$"; RUN_DIR=$d; break; fi
done
[ -n "$RUN_DIR" ] || { echo "ERROR: no writable run directory under $DISRUPT_PROJECT_ROOT/experiment" >&2; exit 1; }
SNAP=$RUN_DIR/source-$RUN_ID; mkdir "$SNAP" || exit 1
cp -r "$HERE" "$HERE/../code" "$SNAP/" && cp "$HERE/../environment.yml" "$SNAP/" || { echo "ERROR: could not snapshot the source tree into $SNAP" >&2; exit 1; }
( cd "$SNAP" && find . -type f ! -path '*/__pycache__/*' | sort | xargs sha256sum ) > "$RUN_DIR/source-$RUN_ID.sha256" || { echo "ERROR: could not hash the snapshot" >&2; exit 1; }
( cd "$SNAP" && sha256sum -c --quiet "$RUN_DIR/source-$RUN_ID.sha256" ) || { echo "ERROR: snapshot verification failed" >&2; exit 1; }
EXEC=$SNAP/b-collect                       # every program below runs FROM THE SNAPSHOT: a later edit cannot change this run
export DISRUPT_ENV_SH=$SNAP/code/env.sh
LOG=$RUN_DIR/b-collect-$RUN_ID.log; META=$RUN_DIR/b-collect-$RUN_ID-meta.txt
exec > >(tee -a "$LOG") 2>&1
START=$(TZ=America/New_York date -Iseconds); CLI_ARGS="$*"
write_meta () { printf '%s\n' "start=$START" "end=$(TZ=America/New_York date -Iseconds)" "timezone=America/New_York" "status=$1" "host=$HOSTNAME" \
    "args=$CLI_ARGS" "cwd=$PWD" "workspace=$DISRUPT_PROJECT_ROOT" "source_snapshot=$SNAP" "source_sha256_list=$RUN_DIR/source-$RUN_ID.sha256" "log=$LOG" \
    "python=$(python3 --version 2>&1)" "versions=$(python3 -c "import numpy,pandas,pyarrow; print(f\"numpy {numpy.__version__} pandas {pandas.__version__} pyarrow {pyarrow.__version__}\")" 2>/dev/null)" > "$META"; }
write_meta running; trap 'rc=$?; write_meta "exit $rc"; echo "[run] exit $rc; archive $RUN_DIR (id $RUN_ID)"' EXIT
echo "[run] $RUN_ID: snapshot $SNAP"
disrupt_activate || exit 1
ROOT=$DISRUPT_PROJECT_ROOT
I=$ROOT/data-intermediate
STEPS=${STEPS:-rebuild,benchmarks,stageM,mergedc,stageH2,award}
PARTS=${PARTS:-all}
DATE=${DATE:-$RUN_DATE}
[ "$PARTS" = "all" ] || echo "SMOKE TEST (PARTS=$PARTS): outputs are partial statistics, not the published tables; Stage H2 windows abort by design"
has () { case ",$STEPS," in *",$1,"*) return 0;; *) return 1;; esac; }
echo "Stage B: ROOT=$ROOT  steps=$STEPS  parts=$PARTS  date=$DATE"

# ---- one run = one fresh set of outputs, checked per requested step. Stage M skips tables that already exist, so a stale
#      table could pass as this run's: the outputs of every requested step must be absent. OVERWRITE=1 removes ONLY the
#      regenerated statistics folders of the requested steps; the rebuilt input tree (data-intermediate/{citation-network,dscore*},
#      data-ground-truth) is never deleted here: for a full rebuild use a new DISRUPT_PROJECT_ROOT.
declare -a STAGE_OUT=() INPUT_OUT=()
has rebuild    && INPUT_OUT+=("$I/citation-network" "$I/dscore" "$I/dscore-exact-1D" "$I/dscore-exact-1D-shuffled")
has benchmarks && INPUT_OUT+=("$ROOT/data-ground-truth")
has stageM     && STAGE_OUT+=("$I/evaluation/$DATE")
has mergedc    && STAGE_OUT+=("$I/evaluation/$DATE-merged-c-groups-reflen1-v5")
has stageH2    && STAGE_OUT+=("$I/validation/$DATE-exact1D" "$I/validation/$DATE-exact1D-reflen10")
has award      && STAGE_OUT+=("$I/nobel-teamsize")
occupied_in=(); for d in "${INPUT_OUT[@]}"; do [ -e "$d" ] && occupied_in+=("$d"); done
occupied_st=(); for d in "${STAGE_OUT[@]}"; do [ -e "$d" ] && occupied_st+=("$d"); done
if [ ${#occupied_in[@]} -gt 0 ]; then
    echo "ERROR: the rebuilt input tree already exists in this workspace (never overwritten by this driver; use a new DISRUPT_PROJECT_ROOT, or STEPS= without rebuild/benchmarks to reuse it):" >&2
    printf '  %s\n' "${occupied_in[@]}" >&2; exit 1
fi
if [ ${#occupied_st[@]} -gt 0 ]; then
    if [ "$OVERWRITE" = "1" ]; then
        echo "OVERWRITE=1: removing the statistics outputs of an earlier run for the requested steps:"; printf '  %s\n' "${occupied_st[@]}"; rm -rf -- "${occupied_st[@]}" || exit 1
    else
        echo "ERROR: outputs of an earlier run are present for the requested steps (use another DATE=, a new workspace, or OVERWRITE=1 to remove exactly these):" >&2
        printf '  %s\n' "${occupied_st[@]}" >&2; exit 1
    fi
fi
if ! has rebuild; then      # reusing a rebuilt tree: it must be there and complete for the requested work
    for d in "$I/citation-network/paper-meta" "$I/dscore"; do [ -d "$d" ] || { echo "ERROR: $d missing: run with STEPS including rebuild first" >&2; exit 1; }; done
fi
if has rebuild; then
    python3 "$EXEC/rebuild-intermediate-from-data-raw.py" --parts "$PARTS" || exit 1
fi
if has benchmarks; then
    python3 "$EXEC/split-benchmarks.py" --overwrite || exit 1
fi
if has stageM; then
    STAT=$I/evaluation/$DATE
    mkdir -p "$STAT"
    EXTRA=""; [ "$PARTS" != "all" ] && EXTRA="--communities ${PARTS%%,*}-${PARTS%%,*}"   # one community of a smoke test
    python3 "$EXEC/2026-11-20-StageM-collect-citation-strata.py" \
        --dscore-base "$I/dscore" --paper_meta_folder "$I/citation-network/paper-meta" \
        --exact-base "$I/dscore-exact-1D" --shuffled-exact-base "$I/dscore-exact-1D-shuffled" \
        --builtin-folder "$I/citation-network/sciscinet-builtin" \
        --community-sizes-file "$I/citation-network/pub-year/community_sizes.json" \
        --stat_folder "$STAT" --work_folder "$ROOT/experiment/$DATE-StageM-run" $EXTRA || exit 1
    echo "Stage M tables: $STAT"
fi
if has mergedc; then
    STAT=${STAT:-$I/evaluation/$DATE}
    python3 "$EXEC/2026-11-21-merged-c-groups-reflen1-v5.py" --stat-folder "$STAT" \
        --compare "$ROOT/data-publish/data-stat" --out "$I/evaluation/$DATE-merged-c-groups-reflen1-v5" || exit 1
fi
if has stageH2; then
    [ "$PARTS" = "all" ] || echo "NOTE: Stage H2 aborts a window whose corpus is incomplete (partial rebuild); expect 'window ABORTED'"
    mkdir -p "$ROOT/experiment/$DATE-stageH2-exact-1D"
    DEFENDING_LOG_DIR=$ROOT/experiment/$DATE-stageH2-exact-1D python3 "$EXEC/2026-10-29-StageH2-exact-1D.py" \
        --date "$DATE" --out-base "$I/validation/$DATE-exact1D" --exact-1d-folder "$I/dscore-exact-1D/2026-10-29" \
        --dscore-base "$I/dscore" --ground-truth-dir "$ROOT/data-ground-truth" --builtin-folder "$I/citation-network/sciscinet-builtin" \
        --paper-meta-folder "$I/citation-network/paper-meta" --data-cutoff-year 2025 --max-pub-year 2019 --min-citation 1 --cpus 2 \
        $( [ "$PARTS" = "all" ] || echo --allow-partial ) || { [ "$PARTS" = "all" ] && { echo "ERROR: Stage H2 (six windows) failed" >&2; exit 1; }; echo "Stage H2 (six windows) aborted on the partial corpus (expected in a smoke test)"; }
    DEFENDING_LOG_DIR=$ROOT/experiment/$DATE-stageH2-exact-1D python3 "$EXEC/2026-10-29-StageH2-exact-1D.py" \
        --windows diInf --date "$DATE" --out-base "$I/validation/$DATE-exact1D-reflen10" --exact-1d-folder "$I/dscore-exact-1D/2026-10-29" \
        --dscore-base "$I/dscore" --ground-truth-dir "$ROOT/data-ground-truth" --builtin-folder "$I/citation-network/sciscinet-builtin" \
        --paper-meta-folder "$I/citation-network/paper-meta" --data-cutoff-year 2025 --max-pub-year 2019 --min-reflen 10 --min-citation 1 --cpus 2 \
        $( [ "$PARTS" = "all" ] || echo --allow-partial ) || { [ "$PARTS" = "all" ] && { echo "ERROR: Stage H2 (reflen >= 10) failed" >&2; exit 1; }; echo "Stage H2 (reflen >= 10) aborted on the partial corpus (expected in a smoke test)"; }
fi
if has award; then
    N=100; [ "$PARTS" = "all" ] || N=1
    python3 "$EXEC/2026-09-29-award-teamsize.py" --paper-meta-folder "$I/citation-network/paper-meta" \
        --out-dir "$I/nobel-teamsize" --communities $N || exit 1
fi
echo "Stage B done (run $RUN_ID). Compare with the published tables:  python3 $EXEC/compare-with-published.py --date $DATE$( [ "$PARTS" = "all" ] || echo ' --allow-missing   # smoke test')"
