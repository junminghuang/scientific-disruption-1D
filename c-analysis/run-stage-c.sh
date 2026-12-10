#!/bin/bash
# Stage C: every figure, SI table and manuscript number of the paper from the published statistical tables (data-stat/).
#
#   python3 ../code/download-data.py stat     # 0.8 GB into <ROOT>/data-publish (data-stat/, benchmarks.csv, manifest)
#   bash run-stage-c.sh                        # all figures -> <ROOT>/visualization/<run id>/<date>-*.pdf, <date>-numbers.tex, SI tables
#   bash run-stage-c.sh --only figure1,main-puzzle          # a subset (names: see 2026-11-10-visualize.py --help)
#   COMPARE=path/to/2026-11-21-numbers.tex bash run-stage-c.sh   # also diff the regenerated macros against the manuscript's
#
# Inputs are read from <ROOT>/data-publish/data-stat (flat); the script pools the five-level Stage M tables into a
# four-level cache at <ROOT>/data-publish/data-stat-pooled-reflen1-c1 on the first run (regenerable, ~1 minute).
# A laptop needs a few minutes and ~3 GB of memory. Every run archives the released source tree, its log and metadata
# under <ROOT>/experiment/<date>-c-analysis/ (and the figure script keeps its own archive under <date>-visualize/).
set -o pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source "$HERE/../code/env.sh"
# ---- archive first (AGENTS.md): this driver, the whole released source tree and the configuration are snapshotted, and
# stdout/stderr are logged, before the environment is checked or any input is read. One folder per execution.
RUN_TS=$(TZ=America/New_York date +%Y-%m-%d-%H-%M-%S); RUN_DATE=${RUN_TS:0:10}; RUN_ID=$RUN_TS-$$-$RANDOM
RUN_DIR=""
for base in "$DISRUPT_PROJECT_ROOT/experiment" "$HERE/../experiment"; do
    d=$base/$RUN_DATE-c-analysis
    if mkdir -p "$d" 2>/dev/null && touch "$d/.probe-$$" 2>/dev/null; then rm -f "$d/.probe-$$"; RUN_DIR=$d; break; fi
done
[ -n "$RUN_DIR" ] || { echo "ERROR: no writable run directory under $DISRUPT_PROJECT_ROOT/experiment" >&2; exit 1; }
SNAP=$RUN_DIR/source-$RUN_ID; mkdir "$SNAP" || exit 1
cp -r "$HERE" "$HERE/../code" "$SNAP/" && cp "$HERE/../environment.yml" "$SNAP/" || { echo "ERROR: could not snapshot the source tree into $SNAP" >&2; exit 1; }
( cd "$SNAP" && find . -type f ! -path '*/__pycache__/*' | sort | xargs sha256sum ) > "$RUN_DIR/source-$RUN_ID.sha256" || { echo "ERROR: could not hash the snapshot" >&2; exit 1; }
( cd "$SNAP" && sha256sum -c --quiet "$RUN_DIR/source-$RUN_ID.sha256" ) || { echo "ERROR: snapshot verification failed" >&2; exit 1; }
EXEC=$SNAP/c-analysis                       # every program below runs FROM THE SNAPSHOT: a later edit cannot change this run
export DISRUPT_ENV_SH=$SNAP/code/env.sh
LOG=$RUN_DIR/c-analysis-$RUN_ID.log; META=$RUN_DIR/c-analysis-$RUN_ID-meta.txt
exec > >(tee -a "$LOG") 2>&1
START=$(TZ=America/New_York date -Iseconds); CLI_ARGS="$*"
write_meta () { printf '%s\n' "start=$START" "end=$(TZ=America/New_York date -Iseconds)" "timezone=America/New_York" "status=$1" "host=$HOSTNAME" \
    "args=$CLI_ARGS" "cwd=$PWD" "workspace=$DISRUPT_PROJECT_ROOT" "source_snapshot=$SNAP" "source_sha256_list=$RUN_DIR/source-$RUN_ID.sha256" "log=$LOG" \
    "python=$(python3 --version 2>&1)" "versions=$(python3 -c "import numpy,pandas,pyarrow; print(f\"numpy {numpy.__version__} pandas {pandas.__version__} pyarrow {pyarrow.__version__}\")" 2>/dev/null)" > "$META"; }
write_meta running; trap 'rc=$?; write_meta "exit $rc"; echo "[run] exit $rc; archive $RUN_DIR (id $RUN_ID)"' EXIT
echo "[run] $RUN_ID: snapshot $SNAP"
disrupt_activate || exit 1
python3 -c 'import matplotlib, yaml' || { echo "ERROR: matplotlib / pyyaml missing (see environment.yml)" >&2; exit 1; }
ROOT=$DISRUPT_PROJECT_ROOT
for f in "$ROOT/data-publish/data-stat/di-nature2019-diInf-long.csv.gz" "$ROOT/data-publish/data-stat/window-unrestricted/stageH2-auc.csv" \
         "$ROOT/data-publish/data-stat/merged-groups-curves-vs-reflen.csv" "$ROOT/data-publish/data-stat/award-teamsize-summary.csv" \
         "$ROOT/data-publish/data-stat/.stageF-busy/di-shuffledDI-diInf-long.csv.gz.seeds"; do
    [ -f "$f" ] || { echo "ERROR: missing $f -- run: python3 $HERE/../code/download-data.py stat" >&2; exit 1; }
done
OUT_ARG=(); case " $* " in *" --out-dir"*|*" --out-dir="*) ;; *) OUT_ARG=(--out-dir "$ROOT/visualization/$RUN_ID"); esac   # one folder per invocation
mkdir -p "${OUT_ARG[1]:-$ROOT/visualization}"
VIZ_LOG=$RUN_DIR/visualize-$RUN_ID.log
MPLBACKEND=Agg python3 "$EXEC/2026-11-10-visualize.py" "${OUT_ARG[@]}" "$@" 2>&1 | tee "$VIZ_LOG"; RC=${PIPESTATUS[0]}
[ "$RC" = 0 ] || exit $RC
NUMBERS=$(grep -o 'wrote [^ ]*-numbers.tex' "$VIZ_LOG" | tail -1 | cut -d' ' -f2)   # the file THIS invocation wrote (not the newest on disk)
echo "figures and tables written by this run:"; grep -o 'wrote [^ ]*' "$VIZ_LOG" | cut -d' ' -f2 | sort -u
if [ -n "$COMPARE" ]; then
    [ -n "$NUMBERS" ] || { echo "ERROR: this run wrote no numbers.tex (pass --only without excluding it)" >&2; exit 1; }
    python3 - "$NUMBERS" "$COMPARE" <<'EOF'
import re, sys
def macros(p):
    out = {}
    for line in open(p, encoding='utf-8'):
        m = re.match(r'\\newcommand\{\\(\w+)\}\{(.*)\}\s*$', line.strip())
        if m: out[m.group(1)] = m.group(2)
    return out
new, old = macros(sys.argv[1]), macros(sys.argv[2])
diff = [k for k in new if k in old and new[k] != old[k]]
print(f'numbers.tex: {len(new)} regenerated macros, {len(old)} in the manuscript file, '
      f'{sum(1 for k in new if k in old and new[k] == old[k])} identical, {len(diff)} different')
for k in diff: print(f'  {k}: manuscript {old[k]!r} -> regenerated {new[k]!r}')
missing = sorted(set(old) - set(new)); extra = sorted(set(new) - set(old))
if missing: print('  only in the manuscript file:', missing)
if extra: print('  only regenerated:', extra)
sys.exit(0 if not diff and not missing and not extra else 1)
EOF
fi
