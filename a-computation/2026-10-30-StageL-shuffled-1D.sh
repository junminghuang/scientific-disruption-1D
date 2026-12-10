#!/bin/bash
#SBATCH --job-name=StageL
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem-per-cpu=8G
#SBATCH --time=06:00:00
#SBATCH --output=slurm-%A_%a-%x.out

# Stage L: exact uniform AND weighted 1D on a SHUFFLED replica of the citation network (the degree-preserving
# null), at the all-time window only. A wrapper around the production Stage J
# (code/2026-10-26-StageJ-exact-1D.py) pointed at citation-network-shuffled/replica-<R>; no existing
# script is modified. Stage J computes oneDu (uniform) and oneDwc (in-degree weighted) in one pass.
#
# WHY. The decomposition table (2026-10-29/30): on the null, DI = c/(c + sum_r K_r) still falls with reflen
# while 1D = E_r[c/(c+K_r)] has no reflen term; both keep the citation-count channel c. Stage M then
# stratifies every cell by c. Prediction written before the run: at fixed c, shuffled 1D is flat in reflen
# and in team size; shuffledDI falls in both; unconditionally shuffled 1D RISES through c.
#
# WINDOW: inf ONLY (2026-10-30 ruling). The shuffle keeps each paper's year but randomises the edges, so
# a citation's time stamp carries no meaning and a citation window is undefined on the null. Stage E's
# shuffledDI run made the same choice. Not an env knob on purpose.
#
# IN-DEGREE. The weighted 1D needs the replica's own in-degree files (Stage J aborts if a reference has
# in-degree 0 in the files; the shuffle preserves in-degree only within the coalesce tolerance). They live
# in <replica>/network-indegree/ and are produced by Stage K --mode=indegree (INDEGREE=1 below, or by hand).
#
#   input  : data-intermediate/citation-network-shuffled/replica-<R>/            csr, csc, T-csc shards
#            data-intermediate/citation-network-shuffled/replica-<R>/network-indegree/   indegree-<kk>.npy
#            data-intermediate/citation-network/{paper-meta,pub-year}            real meta (the null keeps them)
#   output : data-intermediate/dscore-exact-1D-shuffled/<RUN_DATE>/replica-<R>/
#                dscore-community-<i>.parquet + .done (100 = finished); columns oneDu_diInf, oneDu_sd_diInf,
#                oneDwc_diInf, citers_diInf (= ita+tau), nref_defined_diInf, network_outdegree, teamsize, reflen,
#                citation_count, pub_year; index paper_id.   Stage M reads this base.
#            experiment/<RUN_DATE>-StageL-shuffled-1D-run/                 logs, provenance copies
#   THE BASE NAME IS DELIBERATE: it matches neither di-multi-algo1-<date>-seed-<S> nor dscore-exact-1D/<date>,
#   so neither the seed resolver nor Stage F can mistake the null for the real 1D.
#
# USAGE (login node):
#   INDEGREE=1 ./<this>.sh      step 1 (if <replica>/network-indegree lacks 100 .done): Stage K indegree job
#   SMOKE=1    ./<this>.sh      step 2: 2 batches x 5,000 papers of community 0, then the
#                               alignment check against shuffledDI of the same replica (must end with PASS)
#   ./<this>.sh                 step 3: production array (ARRAY=1-140, 2 cpus, 6 h); re-run until STATUS=1
#                               shows "missing batches: 0"; array tasks consolidate as they go
#   STATUS=1 | CONSOLIDATE=1 | CHECK=1 ./<this>.sh   (STATUS also prints total/done/remaining batches + ETA)
#   REPLICA=3 ./<this>.sh       another replica (default 0)
# RESTART: same command again; done batches / consolidated communities are skipped (Stage J semantics).
# SIZING: Stage J production (6 windows, 20k batches) measured median ~9 min, max ~1 h per batch, ~1,000
# core-hours; one window is cheaper. The smoke [batch] lines give the real per-batch time before you submit.

source "${DISRUPT_ENV_SH:-$(cd "$(dirname "$0")" && pwd)/../code/env.sh}" || { echo "ERROR: cannot source code/env.sh (set DISRUPT_ENV_SH when running a copied driver)" >&2; exit 1; }   # DISRUPT_PROJECT_ROOT, disrupt_activate, is_login_node
ME=${0##*/}
SELF=$(readlink -f "$0")
ROOT_FOLDER=${ROOT_FOLDER:-$DISRUPT_PROJECT_ROOT}
export CODE_FOLDER=${CODE_FOLDER:-$(cd "$(dirname "$0")" && pwd)}   # this release: the scripts sit beside this driver; exported so a copy submitted from a run folder (sbatch --export=ALL) keeps it
pick () { for f in "$@"; do [ -f "$f" ] && { echo "$f"; return; }; done; echo "${!#}"; }
STAGE_J=$(pick $CODE_FOLDER/2026-10-26-StageJ-exact-1D.py $ROOT_FOLDER/project/2026-10-26-StageJ-exact-1D.py)
STAGE_K=$(pick $CODE_FOLDER/2026-10-26-StageK-weighted-1D.py $ROOT_FOLDER/project/2026-10-26-StageK-weighted-1D.py)
STAGE_E=$CODE_FOLDER/2026-08-15-StageE-compute-multiwindow-disrupt.py
# Imported scripts: the promoted copy in code/ first, the draft copy as fallback. Nothing is written there.
CHECKER=$(pick $CODE_FOLDER/2026-10-30-StageL-check-shuffled-1D.py $ROOT_FOLDER/project/2026-10-30-StageL-check-shuffled-1D.py)
CITATION_NET=$ROOT_FOLDER/data-intermediate/citation-network
DSCORE_BASE=$ROOT_FOLDER/data-intermediate/dscore

export REPLICA=${REPLICA:-0}
export RUN_DATE=${RUN_DATE:-2026-10-30}        # keys the output folder across re-runs
WINDOWS=inf                                    # fixed: time stamps are meaningless on the shuffled network
export BATCH_SIZE=${BATCH_SIZE:-20000}
export WALL=${WALL:-06:00:00}
export RESERVE=${RESERVE:-4000}
SHUFFLED_NET=$ROOT_FOLDER/data-intermediate/citation-network-shuffled/replica-$REPLICA
INDEGREE_FOLDER=$SHUFFLED_NET/network-indegree
OUT_BASE=${OUT_BASE:-$ROOT_FOLDER/data-intermediate/dscore-exact-1D-shuffled/$RUN_DATE}
OUT_FOLDER=$OUT_BASE/replica-$REPLICA
WORK_FOLDER=$ROOT_FOLDER/experiment/$RUN_DATE-StageL-shuffled-1D-run
ARRAY=${ARRAY:-1-140}
CPUS=${CPUS:-2}
MEM_PER_CPU=${MEM_PER_CPU:-8G}
TODAY=$(TZ=America/New_York date +%F)
export SMOKE_BATCH=${SMOKE_BATCH:-5000}
export SMOKE_TASKS=${SMOKE_TASKS:-2}
export SMOKE_FOLDER=${SMOKE_FOLDER:-$ROOT_FOLDER/experiment/$TODAY-StageL-smoke-r$REPLICA-b$SMOKE_BATCH}

# Stage J and Stage K share these (Stage K's extra required flags are inert in --mode=indegree).
COMMON_ARGS="--stage-e-module=$STAGE_E --citation_matrices_folder=$SHUFFLED_NET
    --paper_meta_folder=$CITATION_NET/paper-meta --pub-year-folder=$CITATION_NET/pub-year
    --community-sizes-file=$CITATION_NET/pub-year/community_sizes.json
    --indegree-folder=$INDEGREE_FOLDER --work-folder=$WORK_FOLDER"
J_ARGS="$COMMON_ARGS --out-folder=$OUT_FOLDER --windows=$WINDOWS --batch_size=$BATCH_SIZE"
K_ARGS="$COMMON_ARGS --dscore-base=$WORK_FOLDER/unused-stageK-dscore-base --run-date=$RUN_DATE --windows=inf"
CHECK_ARGS="--dscore-base=$DSCORE_BASE --replica=$REPLICA --windows=diInf
    --shuffled-indegree-folder=$INDEGREE_FOLDER --real-indegree-folder=$DSCORE_BASE/network-indegree"

activate () { disrupt_activate; }
wall_seconds () {
    local w=$1 d=0
    [[ $w == *-* ]] && { d=${w%%-*}; w=${w#*-}; }
    IFS=: read -r h m s <<< "$w"
    echo $(( d*86400 + 10#$h*3600 + 10#$m*60 + 10#${s:-0} ))
}
assert_env () {   # settings travel through the exported environment (never --export=ALL,VAR=a,b)
    [ "$WINDOWS" = "inf" ] || { echo "ERROR: WINDOWS='$WINDOWS'; Stage L is inf-only" >&2; exit 1; }
}
preflight () {
    for f in "$STAGE_J" "$STAGE_K" "$STAGE_E" "$CHECKER" "$CITATION_NET/pub-year/community_sizes.json"; do
        [ -f "$f" ] || { echo "ERROR: not found: $f" >&2; exit 1; }
    done
    [ -d "$SHUFFLED_NET" ] || { echo "ERROR: shuffled replica not found: $SHUFFLED_NET" >&2; exit 1; }
    for kind in csr csc T-csc; do      # Stage J reads all three; the 2025-10-22 shuffler writes all three
        [ -f "$SHUFFLED_NET/citer-00/citation-00-00-$kind.npz" ] || { echo "ERROR: no $kind shard under $SHUFFLED_NET/citer-00" >&2; exit 1; }
    done
    # Either spelling (shuffledDI, or the pre-rename 'algo5'); `ls -d a b` would fail whenever ONE glob is empty.
    found=0; for d in "$DSCORE_BASE"/di-multi-shuffledDI-*-replica-$REPLICA "$DSCORE_BASE"/di-multi-algo5-*-replica-$REPLICA; do [ -d "$d" ] && found=1; done
    [ "$found" = 1 ] || echo "WARNING: no shuffledDI/algo5 Stage E folder for replica $REPLICA under $DSCORE_BASE; the CHECK will fail"
}
indegree_done () { [ "$(ls "$INDEGREE_FOLDER"/indegree-*.done 2>/dev/null | wc -l)" -eq 100 ]; }

# ---------------------------------------------------------------- step 1: in-degree of the replica (Stage K)
if [ "$INDEGREE" = "1" ]; then
    if [ -n "$SLURM_JOB_ID" ] || [ "$RUN_HERE" = "1" ]; then
        cd "$WORK_FOLDER"; activate
        echo "in-degree of $SHUFFLED_NET -> $INDEGREE_FOLDER"
        time python3 "$STAGE_K" --mode=indegree $K_ARGS --cpus=${SLURM_CPUS_PER_TASK:-4} || exit 1
        indegree_done && echo "IN-DEGREE COMPLETE (100/100)" || { echo "ERROR: in-degree incomplete" >&2; exit 1; }
        exit
    fi
    preflight; mkdir -p "$WORK_FOLDER" "$INDEGREE_FOLDER" || exit 1
    cp "$SELF" "$WORK_FOLDER/"; cd "$WORK_FOLDER"
    JID=$(sbatch --parsable --job-name=StageL-indegree --cpus-per-task=4 --mem-per-cpu=8G --time=02:00:00 \
        --output=slurm-%j-StageL-indegree.out --export=ALL,INDEGREE=1 "$WORK_FOLDER/$ME") || exit 1
    echo "in-degree job $JID submitted; then SMOKE=1 $ME"
    exit
fi

# ---------------------------------------------------------------- step 2: smoke + alignment check
if [ "$SMOKE" = "1" ]; then
    if [ -n "$SLURM_JOB_ID" ] || [ "$RUN_HERE" = "1" ]; then
        assert_env; cd "$SMOKE_FOLDER"; activate
        python3 -c 'import numpy, scipy, pandas, pyarrow' || exit 1
        indegree_done || { echo "ERROR: in-degree files incomplete in $INDEGREE_FOLDER; run INDEGREE=1 first" >&2; exit 1; }
        SMOKE_ARGS="$COMMON_ARGS --out-folder=$SMOKE_FOLDER/exactJ --windows=$WINDOWS --batch_size=$SMOKE_BATCH
            --communities=0 --work-folder=$SMOKE_FOLDER/work"
        time python3 "$STAGE_J" --mode=compute $SMOKE_ARGS --cpus=${SLURM_CPUS_PER_TASK:-$SMOKE_TASKS} --max-tasks=$SMOKE_TASKS || exit 1
        grep -h "\[batch\]" "$SMOKE_FOLDER"/work/stage-j-*.log
        python3 "$CHECKER" --shuffled-1d-folder="$SMOKE_FOLDER/exactJ" $CHECK_ARGS --communities=0 --report="$SMOKE_FOLDER/check-report.json"
        exit $?
    fi
    preflight; mkdir -p "$SMOKE_FOLDER" "$WORK_FOLDER" || exit 1
    cp "$SELF" "$SMOKE_FOLDER/"; cd "$SMOKE_FOLDER"
    JID=$(sbatch --parsable --job-name=StageL-smoke --cpus-per-task=$SMOKE_TASKS --mem-per-cpu=$MEM_PER_CPU --time=04:00:00 \
        --output=slurm-%j-StageL-smoke.out --export=ALL,SMOKE=1 "$SMOKE_FOLDER/$ME") || exit 1
    echo "smoke job $JID submitted; output: $SMOKE_FOLDER/slurm-$JID-StageL-smoke.out (must end with CHECK PASSED)"
    exit
fi

if [ "$STATUS" = "1" ]; then
    activate; python3 "$STAGE_J" --mode=status $J_ARGS
    # Batch progress + ETA. total = sum_i ceil(size_i / BATCH_SIZE); a consolidated community counts all its
    # batches as done (consolidation deletes the per-batch .done files). The clock starts at the earliest
    # "Program ... starts." line of the per-batch logs in WORK_FOLDER (Stage J writes one log per batch, appended
    # on restarts). ETA = remaining / (done / elapsed); consolidation is ignored.
    python3 - "$OUT_FOLDER" "$WORK_FOLDER" "$CITATION_NET/pub-year/community_sizes.json" "$BATCH_SIZE" <<'EOF'
import json, math, os, re, sys, time
from datetime import datetime, timedelta
from pathlib import Path
out, work, sizes_file, batch = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4])
sizes = json.loads(sizes_file.read_text())
sizes = [sizes[str(i)] if isinstance(sizes, dict) else sizes[i] for i in range(len(sizes))]
per_comm = [math.ceil(n / batch) for n in sizes]
total = sum(per_comm)
present = {e.name for e in os.scandir(out)} if out.is_dir() else set()
consolidated = [i for i in range(len(sizes)) if f'dscore-community-{i}.done' in present]
done_loose = sum(1 for n in present if n.startswith('exactJ-community-') and n.endswith('.done'))
done = sum(per_comm[i] for i in consolidated) + done_loose
now = time.time()
running = sum(1 for n in present if n.startswith('exactJ-community-') and n.endswith('.busy')
              and now - (out / n).stat().st_mtime < 9000)          # Stage J's --stale-busy-seconds default
remaining = total - done
print(f'batches: total {total:,} | done {done:,} ({done / total:.1%}; {len(consolidated)} communities consolidated) '
      f'| remaining {remaining:,} | running now {running}')
starts, batch_secs = [], []
pat = re.compile(r'^\[(\d{4}-[A-Za-z]{3}-\d{2} \d{2}:\d{2}:\d{2})\]')
for log in work.glob('exactJ-community-*.log'):
    with log.open(errors='replace') as h:
        for line in h:
            m = pat.match(line)
            if m and 'starts.' in line:
                starts.append(datetime.strptime(m.group(1), '%Y-%b-%d %H:%M:%S')); break
for log in work.glob('stage-j-*.log'):
    if 'consolidate' in log.name: continue
    with log.open(errors='replace') as h:
        for line in h:
            m = re.search(r'\[batch\] .*: ok \(\d+ rows, (\d+)s,', line)
            if m: batch_secs.append(int(m.group(1)))
if not starts:
    print('ETA: no per-batch log in', work, '(nothing started yet)'); sys.exit()
first = min(starts); elapsed = datetime.now() - first
if done == 0 or remaining <= 0:
    print(f'earliest batch started {first:%Y-%m-%d %H:%M:%S} ({elapsed} ago); '
          + ('all batches done' if remaining <= 0 else 'no batch finished yet, no ETA'))
    sys.exit()
rate = done / elapsed.total_seconds()                          # batches per second since the first start
eta = timedelta(seconds=remaining / rate)
line = f'earliest batch started {first:%Y-%m-%d %H:%M:%S}, elapsed {str(elapsed).split(".")[0]}, ' \
       f'{rate * 3600:.1f} batches/h -> remaining {str(eta).split(".")[0]}, ' \
       f'finish ~{(datetime.now() + eta):%Y-%m-%d %H:%M}'
if batch_secs:
    batch_secs.sort(); med = batch_secs[len(batch_secs) // 2]
    line += f'  [per-batch median {med}s, max {batch_secs[-1]}s over {len(batch_secs):,} logged]'
print(line)
EOF
    exit
fi
if [ "$CONSOLIDATE" = "1" ]; then activate; python3 "$STAGE_J" --mode=consolidate $J_ARGS; exit; fi
if [ "$CHECK" = "1" ]; then
    activate
    python3 "$CHECKER" --shuffled-1d-folder="$OUT_FOLDER" $CHECK_ARGS --require-complete \
        --report="$WORK_FOLDER/$TODAY-StageL-check-replica-$REPLICA.json"
    exit $?
fi

# ---------------------------------------------------------------- step 3: production
if [ -n "$SLURM_ARRAY_TASK_ID" ]; then
    assert_env
    echo "running [$ME] array task $SLURM_ARRAY_TASK_ID on [$HOSTNAME]: replica $REPLICA, windows $WINDOWS, batch $BATCH_SIZE"
    cd "$WORK_FOLDER"; activate
    indegree_done || { echo "ERROR: in-degree files incomplete in $INDEGREE_FOLDER" >&2; exit 1; }
    DEADLINE=$(( $(date +%s) + $(wall_seconds "$WALL") - RESERVE ))
    python3 "$STAGE_J" --mode=compute $J_ARGS --cpus=$SLURM_CPUS_PER_TASK --deadline-epoch=$DEADLINE
    python3 "$STAGE_J" --mode=consolidate $J_ARGS
    if python3 "$STAGE_J" --mode=status $J_ARGS | grep -q '^missing batches: 0 '; then
        echo "Stage L replica $REPLICA complete: cancelling PENDING siblings"; scancel --state=PENDING $SLURM_ARRAY_JOB_ID
    fi
elif is_login_node; then
    freeze_sources || exit 1; SELF=$CODE_FOLDER/${0##*/}; [ -f "$SELF" ] || SELF=$(readlink -f "$0")
    preflight
    DEP=""
    if ! indegree_done; then
        JID=$(squeue --me -h -n StageL-indegree -o %i | head -1)
        [ -n "$JID" ] || { echo "ERROR: in-degree incomplete in $INDEGREE_FOLDER and no StageL-indegree job queued; run INDEGREE=1 first" >&2; exit 1; }
        DEP="--dependency=afterok:$JID"; echo "waiting on in-degree job $JID"
    fi
    mkdir -p "$WORK_FOLDER" "$OUT_FOLDER" || { echo "ERROR: cannot create $OUT_FOLDER (mkdir -m 755 the dscore-exact-1D-shuffled base by hand)" >&2; exit 1; }
    cp "$SELF" "$STAGE_J" "$CHECKER" "$WORK_FOLDER"
    cd "$WORK_FOLDER"
    echo "  replica=$REPLICA windows=$WINDOWS batch=$BATCH_SIZE out=$OUT_FOLDER"
    # Settings travel through the exported environment, never through --export=ALL,VAR=a,b (sbatch splits on commas).
    sbatch $DEP --array=$ARRAY --cpus-per-task=$CPUS --mem-per-cpu=$MEM_PER_CPU --time=$WALL --export=ALL "$WORK_FOLDER/$ME"
    squeue --me --format="%.12i %.30j %.9P %.4C %.10m %.7T %.9M %.10l %.5D %.19V %.R"
else
    echo "not a login node and not inside Slurm: use STATUS=1, or submit from a login node" >&2
    exit 1
fi
