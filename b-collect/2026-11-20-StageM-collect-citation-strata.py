#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 2026-11-20-StageM-collect-citation-strata.py — the standard Stage M collector from 2026-11-20 on.
# Dated fork of project/DnoR/2026-11-05-StageMnok-collect-citation-strata.py (itself the
# code/2026-10-30 Stage M + gzip + nok sources); both ancestors are left untouched. Future Stage M changes go HERE.
"""2026-11-20 STANDARD STAGE M (replaces code/2026-10-30-StageM-collect-citation-strata.py)

WHY. evaluation/2026-10-30 now holds every long table gzip-compressed (<name>-long.csv.gz). The 10-30 collector names
its done-markers <name>-long.csv, so against a gzipped folder it sees NOTHING as done and would re-collect all ~380
(algorithm, window, seed) tasks from parquet and write a second, uncompressed copy of every table. The 11-05 nok fork
already reads and writes .csv.gz; this file makes it the default pipeline, so that

    python3 2026-11-20-StageM-collect-citation-strata.py          # no arguments

does the right thing: scan the standard sources, skip every table that is already in evaluation/2026-10-30, collect
what is missing, and rebuild a replica/seed AVERAGE whenever it is older than one of its per-replica tables or was
built from a different replica set (its .seeds manifest in <stat_folder>/.stageF-busy/). The first use is the
2026-11-20 re-pool of shuffled1Du/shuffled1Dwc: replica-1..9 landed on 2026-11-19 but the pooled tables still carry
n_seeds = 1.

WHAT CHANGED vs the 2026-11-05 fork (nothing in the collection or averaging arithmetic)
  1. Defaults (all ROOT-relative, ROOT from code/utils.py):
       --algorithms          nature2019,shuffledDI,1Du,1Dwc,shuffled1Du,shuffled1Dwc,builtin   (DEFAULT_ALGORITHMS)
                             algo1/algo4 (30/24 seeds x 6 windows: 180 + 144 averages per rebuild, and algo4 is out of
                             the paper since 2026-11-10) and the nok sources stay available by name, not by default.
       --windows             di2,di5,di10,di20,di30,diInf  (unchanged: the shuffled sources are diInf-only by schema,
                             so this costs nothing; a diInf-only default would silently stop collecting di2..di30
                             for nature2019/1Du/1Dwc when a new Stage J run appears)
       --stat_folder         data-intermediate/evaluation/2026-10-30           (was evaluation/<today>-citation)
       --work_folder         experiment/<run-date>-StageM-run           (was the stat folder; falls back to
                             project/experiment/... when experiment/ is not writable)
       --community-sizes-file data-intermediate/citation-network/pub-year/community_sizes.json  (was .../community_sizes.json)
       --bins-yaml           code/disrupt.yaml  (was 3 parents up from this file, wrong once the file sits in code/)
       --shuffled-exact-base, --exact-base, --dscore-base, --builtin-folder, --paper_meta_folder, --data-cutoff-year
                             unchanged (they already were the values the 10-30 .sh passed).
  2. Every execution archives itself (AGENTS.md): before any task is claimed the running source and code/disrupt.yaml
     are copied into the work folder as <source>-<run-id>.py / disrupt-<run-id>.yaml, the log is
     <run-date>-StageM-run-<run-id>.log, and <run-date>-StageM-run-<run-id>-meta.json records
     start/end, argv, snapshot sha256, hostname, Slurm ids, versions and the exit status. <run-id> =
     <timestamp>-task<SLURM_ARRAY_TASK_ID> (or -pid<pid>), so array tasks never collide.
  3. Re-pool semantics are the 10-30 step (3) unchanged: an average is rebuilt iff it is missing, older than any
     contributing per-seed table, or its .seeds manifest differs from the replica set found under the source base.
     The shuffledDI average therefore also rebuilds on a folder whose .stageF-busy has no manifest.

---- the 2026-11-05 header follows ----
2026-11-05 fork of 2026-11-03-StageMnok-collect-citation-strata.py: every long table is written gzip-compressed as
<name>-long.csv.gz (pandas.read_csv reads it unchanged by path). Nothing else changed.


WHAT CHANGED (2026-11-03, the "no-R" (nok) scores)
  1. Two Stage E sources derived from counts already on disk (no new network computation):
        DInok          = (ita - tau) / (ita + tau)  from the nature2019 folder   -> di-DInok-<W>-long.csv
        shuffledDInok  = the same from each shuffledDI replica                   -> di-shuffledDInok-diInf-replica-<R>-long.csv
                                                                                    + the replica average
     NaN when ita + tau = 0 (they then drop out of `count`, exactly like an isolated D). ita/tau/kappa and the
     frac_* shares are carried as for DI, so mean_frac_* still describe the cell. On the shuffled network
     N_B ~ 0, so shuffledDInok ~ 1 everywhere: that flatness is the union channel being invisible, not a result.
  2. Four Stage J-nok sources (2026-11-03-StageJnok-exact-1D-nok.py):
        1Dnok, 1Dwcnok                 oneDnok_<W> / oneDwcnok_<W>  <--nok-exact-base>/<date>/<--nok-sample>/
        shuffled1Dnok, shuffled1Dwcnok the same on a shuffled replica <--nok-shuffled-base>/<date>/replica-<R>/
     Newest <date> whose folder holds every community of --communities (consolidated .done) wins.
  3. --communities (default all): collect ONLY these communities, for every source. The 1% pilot is
     --communities=0, so DI, 1D, builtin and the nok scores are all tabulated on the same papers. A folder
     counts as complete when the listed communities are; the D-percentile reference distribution is that of
     the listed communities. Output goes to its own --stat_folder (the .sh uses ...-nok-pilot-c0-citation).
------------------------------------------------------------------------------------------------------------

STAGE M: Stage F with a fifth grouping level, the focal's CITATION COUNT, and four new score sources.
Dated fork of 2026-09-20-StageF-collect-multiwindow-result.py (production Stage F), which — like
every earlier collector — is left untouched. Everything not listed under WHAT CHANGED is the 09-20
collector verbatim; its own docstring follows below.

WHY (2026-10-29/30 decomposition). An observed reflen or team-size gradient of a score is
GENUINE + MECHANICAL(reference count) + MECHANICAL(citation count via the first two). The shuffled null
removes GENUINE, 1D removes the reference-count term, and only CONDITIONING ON CITATION COUNT removes
the third — in the null, DI = c/(c + sum_r K_r) and 1D = E_r[c/(c + K_r)] both move with c, and c rises
x3.8 from reflen 5 to 50 and x2.4 from solo to 10+ authors. So every cell must also be a citation
stratum, and every cell must report its mean c so the strata can be checked for residual drift.

WHAT CHANGED
  1. GROUP_COLS = (domain, pub_decade, teamsize_group, reflen_group, citation_group). The citation bins are
     code/disrupt.yaml `grouping.citation_count` (20 near-equal-frequency bins, 1 ... 141+), read at start-up
     (--bins-yaml). The stratifier is chosen by --citation-variable:
        citers          (default) in-network citers of the focal IN THE WINDOW = ita_W + tau_W for Stage E
                        sources, citers_W for Stage J sources, nature2019's ita_diInf + tau_diInf for builtin.
                        This is the c that appears in the null formulas, and it is the SAME number for a paper
                        in the real and in the shuffled network (the shuffle preserves in-degree), so strata
                        align paper-by-paper across sources. A leading '0' bin holds focals with no in-network
                        citer in the window (they can still have a D when kappa > 0); nothing is dropped.
        citation_count  the SciSciNet meta count (all-time, includes out-of-network citers).
  2b. Seed/replica averages keep `count` and `n_seeds` exact (Stage F rounded them to 4 significant figures).
  2. New stat column `citers` -> mean_citers / std_citers in every output row (also under citation_count
     stratification), so a cell's mean c is always available.
  3. New sources, same two-pass machinery:
        1Du, 1Dwc                 exact uniform / weighted 1D (Stage J) on the REAL network:
                                  --exact-base/<date>/dscore-community-<i>.parquet (newest complete <date>)
        shuffled1Du, shuffled1Dwc the same on the SHUFFLED network (Stage L):
                                  --shuffled-exact-base/<date>/replica-<R>/ ; replicas are collected one by
                                  one and averaged like shuffledDI (token 'replica')
        builtin                   SciSciNet's own score (--builtin-folder/builtin-<dd>.parquet joined with
                                  paper-meta), window label 'builtin', written as di-nature2019-builtin-long.csv
                                  exactly as the 2026-09-24 collector named it
     For the 1D sources ita/tau/kappa (hence mean_frac_*) are NaN: an average over references has no single
     N_F/N_B/N_R. `citers` is filled for them.
  4. Windows are taken from the parquet SCHEMA of each source (whatever D_<W> / oneDu_<W> columns exist),
     intersected with --windows. That replaces the hard-coded "shuffledDI is diInf only" rule: the shuffled
     sources (shuffledDI, shuffled1Du, shuffled1Dwc) exist at diInf only, because time stamps carry no meaning
     on a shuffled network, and the schema says so.
  5. Output goes to a NEW folder (default data-intermediate/evaluation/<date>-citation). Files keep Stage F's
     names, di-<algo>-<window>[-targetreflen][-seed-S|-replica-R]-long.csv, but carry FIVE index columns, so
     the 4-level readers (2026-09-14-longcsv.py, StageZ) must NOT be pointed at this folder as-is:
     collapse citation_group count-weighted first (sum(count*mean)/sum(count) is exact for every mean_*).

READING THE OUTPUT. Marginal curves (D vs reflen, D vs team size) are count-weighted collapses over the other
levels. The citation-stratified curves hold citation_group fixed. Row k of the design table (shuffled1Du at
fixed c) is predicted flat in both reflen and team size; shuffledDI at fixed c is predicted to FALL in both.

    python3 2026-10-30-StageM-collect-citation-strata.py --algorithms=nature2019,shuffledDI,1Du,shuffled1Du
        --windows=diInf --dscore-base=... --exact-base=... --shuffled-exact-base=... --builtin-folder=...
        --paper_meta_folder=... --community-sizes-file=... --stat_folder=... --work_folder=...

------------------------------------------------------------------------------------------------------------
The 2026-09-20 Stage F docstring:

Dated fork of 2026-09-04-StageF-collect-multiwindow-result.py. The 09-04 collector — and
every earlier one — is left untouched.

WHAT CHANGED (2026-09-20 ruling): the population floor `pub_year >= 1950` is REMOVED. One line.

Why: that floor was never about data quality. It was there to keep thin pre-1950 cells from making
the decade panels wobble. The post-2019 ceiling is a different animal — it removes a real artefact,
the decade-composition (Simpson) reversal that turns the pooled Health and Life Sciences team-size
curves negative under an unrestricted window. A floor that fixes no artefact but does shrink the
sample is an invitation to ask what else was selected, so it goes, and the project reports its
whole span.

Two consequences to expect, neither a problem but both worth seeing rather than discovering:
  * `pub_decade` will now emit 1900, 1910, ... bins (and whatever older years survive Stage E's
    metadata checks). They are DELIBERATELY left as separate bins here rather than merged into a
    single "pre-1950": merging is a display choice, trivial to do at plot time count-weighted, and
    doing it here would throw away the composition we would need to justify the merge.
  * Pass 1 (the D-percentile reference distribution) never had the 1950 floor, while Pass 2 did.
    Removing it from Pass 2 therefore makes the two passes AGREE more closely than before, not
    less. They still differ — Pass 2 also requires a domain, teamsize >= 1 and reflen >= 1 — which
    is pre-existing and out of scope here; the run now logs both populations so the gap is a number
    rather than a footnote.

ALSO REMOVED (2026-09-20): the six country/institution concentration variables — countries_count,
country_hhi, country_hhi_normalized, institutions_count, institution_hhi,
institution_hhi_normalized — i.e. twelve mean_/std_ columns. Designed early, never used by any
analysis or figure, and not free: they cost a four-column paper-meta read per community and a
normalization pass over every chunk. The paper-meta read is now one column (`domain`).

The component fractions this fork inherits from the 09-04 edition are unchanged and still emitted:
mean_frac_ita / mean_frac_tau / mean_frac_kappa (and their std_*), from the paper-level shares.

Everything below this line is the 09-04 collector verbatim except the two edits noted above.

This edition adds paper-level component fractions

    frac_ita = ita / (ita+tau+kappa)   (NaN when the denominator is 0, matching D)
    frac_tau = tau / (ita+tau+kappa)
    frac_kappa = kappa / (ita+tau+kappa)

so the long-CSV carries mean_frac_* = mean of per-paper N_F/Σ (etc.). That is the quantity
whose difference equals mean_D; the older mean_ita/mean_tau/mean_kappa ratio-of-means does not.
mean_ita / mean_tau / mean_kappa themselves are unchanged.

Stage F of the SciSciNet migration. Adapted from 2026-03-04-collect-result.py for the
multi-window dscore parquets produced by 2026-06-26-StageE-compute-multiwindow-disrupt.py,
and extended (2026-06-28) for the algorithm dimension (nature2019 / algo1 / algo4).

Each dscore parquet (per community, batch) has, per window W in {di2, di5, di10, diInf},
columns D_<W>, ita_<W>, tau_<W>, kappa_<W>, plus shared focal columns teamsize, reflen,
citation_count, pub_year, network_outdegree (index = paper_id). algo1/algo4 parquets also
carry diagnostic columns (keep_total, ...) — the collector simply does not load them.

Layout (one run per seed, per the OpenAlex model):
  nature2019 -> network-based-dscore/di-multi-nature2019-<date>/      (one folder, no seed)
  algo1/algo4-> network-based-dscore/di-multi-<algo>-<date>-seed-<S>/ (one folder per replicate)
Stage F takes NO run date and NO single algorithm/seed: every instance scans ALL algorithms across ALL
dates (Stage E is compute-heavy and spans several days, so a given algorithm's seeds land under different
<date>s) and SELF-GENERATES tasks. Each seed is normally computed once; if a seed appears under multiple
dates, the latest date's folder wins.

PARALLEL TASK RUNNER (like Stage E): launch a SLURM job array of small 1-cpu/6G instances; each claims
one task at a time via a .busy flag, runs it, then looks for the next. Three task kinds, in priority order:
  1. consolidation (PHASE 1): merge one COMPLETE folder's per-batch dscore-community-<i>-batch-*.parquet
                            into dscore-community-<i>.parquet (+ .done), deleting the shards. Runs BEFORE
                            that folder is read, so the repeated per-window reads hit one parquet/community
                            instead of many shards. DESTRUCTIVE — collection of the same folder waits until
                            this finishes (see below), which is what keeps deletion from racing a reader.
                            Skip with --no-consolidate (collection then reads the shards directly).
  2. per-seed collection  : one (algorithm, window, seed) -> di-<algo>-<window>[-var]-seed-<S>-long.csv
                            (the expensive two-pass streaming aggregate). Eligible once its folder is
                            COMPLETE and (with consolidation on) fully consolidated; incomplete folders are
                            skipped unless --allow-partial (in-flight inspection, reads shards, no consolidation).
  3. cross-seed average   : di-<algo>-<window>[-var]-long.csv, eligible once ALL seeds Stage E has
                            produced (the resolve_seed_folders scan) are collected; rebuilt unless it
                            already covers EXACTLY that seed set (a .seeds manifest lists the seeds it was
                            built from) AND is newer than every contributing seed CSV. The manifest, not
                            mtime alone, is what catches a seed added during an earlier build.
A finished per-seed / average CSV is its OWN done marker (written atomically via tmp+os.replace, so a
crash never leaves a half-written CSV) and is skipped next time. In-flight tasks hold a .busy under
evaluation/<date>/.stageF-busy/; a .busy older than STALE_BUSY_SECONDS (2h) is presumed dead and
reclaimed. A task that FAILS (raises) or produces no output (an empty aggregate / a folder with no
parquets under --allow-partial) leaves a .error sibling there so it is not re-claimed in a tight loop
(and its dependent average correctly stays un-eligible); delete the .error to retry. Because collection
is gated behind a folder's consolidation, a worker with nothing claimable but a peer still holding a
fresh .busy WAITS and rescans (WAIT_POLL_SECONDS) rather than exiting; it exits only when nothing is
claimable and nothing is in flight (so too many array instances is still harmless). nature2019 has no
replicate, so its per-seed output IS the unsuffixed di-nature2019-<window>-long.csv and it has no
separate average task.

Output per (algorithm, window), under evaluation/<date>/:
  - di-<algo>-<window>-seed-<S>-long.csv   per seed (algo1/algo4)
  - di-<algo>-<window>-long.csv            cross-seed average (algo1/algo4) / the single run (nature2019)
PER-WINDOW PUB-YEAR CUTOFF: a W-year window is only fully observed for focals published early enough
that all their sons through year+W are in the snapshot. So at window W we keep only focals with
pub_year <= DATA_CUTOFF_YEAR - W (default cutoff 2025 -> di2<=2023, di5<=2020, di10<=2015, di20<=2005,
di30<=1995); diInf keeps every year. The cutoff is applied to BOTH the D-percentile reference
distribution and the grouped stats. Override the snapshot year with --data-cutoff-year.

The cross-tab index is (domain, pub_decade, teamsize_group, reflen_group). reflen_group uses
the FULL article-only focal->father reflen (the dscore `reflen` column), window-independent.
For algo4 ONLY, two groupings are emitted so the visualization can choose which to use:
  - di-algo4-<window>-long.csv             grouped by the original (source) reflen
  - di-algo4-<window>-targetreflen-long.csv grouped by the resampled target_reflen
and BOTH files carry mean_reflen AND mean_target_reflen as stats (both reflens recorded).

Replicate handling (review decision): each seed folder is aggregated INDEPENDENTLY, then the
per-seed grouped stats are averaged across seeds. Replicate-level paper rows are never pooled
as if independent. For algo1 the grouping variables (domain/decade/teamsize/reflen) are
seed-invariant, so `count` is identical across seeds and `n_seeds` records how many seeds
contributed to each group.
"""

from __future__ import annotations

import argparse
import atexit
import datetime
import errno
import hashlib
import json
import gzip
import io
import os
import platform
import re
import shutil
import socket
import time
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import List, Optional, Set, Tuple

import sys

import numpy as np
import pandas as pd

# `from utils import *` works unchanged when this file sits in code/, because Python puts the
# script's own directory on sys.path and utils.py is its sibling. This fork runs from
# project/<task>/ instead, where it is not — so locate code/ by walking up from this file
# until a directory containing code/utils.py appears. Written as a search rather than a fixed
# number of parents so the same line keeps working if the file is promoted into code/ later, or
# moved one level deeper.
for _candidate in Path(__file__).resolve().parents:          # this release: <repo>/code/utils.py (DISRUPT_PROJECT_ROOT = data workspace)
    if (_candidate / 'code' / 'utils.py').is_file():
        if str(_candidate / 'code') not in sys.path:
            sys.path.insert(0, str(_candidate / 'code'))
        break
else:                                      # already in code/, or a layout we do not recognise
    pass

from utils import *                                                             # noqa: E402
from utils import (ROOT, CITATION_NETWORK_FOLDER, PAPER_META_FOLDER, TEAMSIZE,   # noqa: E402
                   OBSERVATIONAL_REFLEN, prepare_logger, estimate_finish_time)

DSCORE_BASE_FOLDER = ROOT / 'data-intermediate/dscore'
STATISTICS_FOLDER = ROOT / 'data-intermediate/evaluation/2026-10-30'          # 2026-11-20: THE Stage M folder (gzipped)
COMMUNITY_SIZES_FILE = CITATION_NETWORK_FOLDER / 'pub-year' / 'community_sizes.json'   # 2026-11-20: the OpenAlex file

# ---- 2026-11-20: run archiving (AGENTS.md: snapshot + logs + metadata for EVERY execution) ----
HELPER = 'run'
JOB_NAME = 'StageM-run'                       # run directory experiment/<run-date>-StageM-run/
RUN_TZ = ZoneInfo('America/New_York')
RUN_START = datetime.datetime.now(RUN_TZ)     # fixed at import = execution start; the run date never changes mid-run
RUN_DATE = RUN_START.strftime('%Y-%m-%d')
RUN_RECORD: dict = {}                         # filled by archive_run(); finalised at exit


def default_work_folder() -> Path:
    """experiment/<run-date>-StageM-run under ROOT, or project/experiment/... when the project
    experiment/ cannot be written (permission or read-only mount). The write is attempted, not pre-checked."""
    last_error = None
    for base in (ROOT / 'experiment', Path(__file__).resolve().parents[1] / 'experiment'):
        folder = base / f'{RUN_DATE}-{JOB_NAME}'
        try:
            folder.mkdir(parents=True, exist_ok=True)
            probe = folder / f'.write-probe-{os.getpid()}'
            probe.touch()
            probe.unlink()
            return folder
        except OSError as exc:
            if exc.errno not in (errno.EACCES, errno.EPERM, errno.EROFS):
                raise
            last_error = exc
    raise RuntimeError(f'no writable run directory for the snapshot and logs ({last_error}); stopping before any work')


def archive_run(work_folder: Path, args, worker_tag: str) -> str:
    """Copy the executing source and code/disrupt.yaml into work_folder, start the metadata record and register
    its completion at interpreter exit. Returns the run id shared by snapshot, log and metadata."""
    run_id = f'{RUN_START:%Y-%m-%d-%H-%M-%S}-{worker_tag}'
    source = Path(__file__).resolve()
    snapshot = work_folder / f'{source.stem}-{run_id}{source.suffix}'
    shutil.copy2(source, snapshot)
    yaml_snapshot = None
    if args.bins_yaml.is_file():
        yaml_snapshot = work_folder / f'{args.bins_yaml.stem}-{run_id}{args.bins_yaml.suffix}'
        shutil.copy2(args.bins_yaml, yaml_snapshot)
    RUN_RECORD.update({
        'run_id': run_id, 'status': 'running',
        'start': RUN_START.isoformat(), 'timezone': 'America/New_York', 'run_date': RUN_DATE,
        'command': [os.path.realpath(__import__('sys').executable)] + __import__('sys').argv,
        'arguments': {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(args).items()},
        'source': str(source), 'snapshot': str(snapshot),
        'snapshot_sha256': hashlib.sha256(snapshot.read_bytes()).hexdigest(),
        'config_snapshot': str(yaml_snapshot) if yaml_snapshot else None,
        'working_directory': os.getcwd(), 'hostname': socket.gethostname(),
        'slurm': {k: os.environ[k] for k in ('SLURM_JOB_ID', 'SLURM_ARRAY_JOB_ID', 'SLURM_ARRAY_TASK_ID') if k in os.environ},
        'versions': {'python': platform.python_version(), 'pandas': pd.__version__, 'numpy': np.__version__},
        'inputs': {'stat_folder': str(args.stat_folder), 'dscore_base': str(args.dscore_base),
                   'exact_base': str(args.exact_base), 'shuffled_exact_base': str(args.shuffled_exact_base),
                   'builtin_folder': str(args.builtin_folder)},
        'outputs': {'stat_folder': str(args.stat_folder), 'work_folder': str(work_folder)},
    })
    RUN_RECORD['_path'] = work_folder / f'{RUN_DATE}-{JOB_NAME}-{run_id}-meta.json'
    _write_run_record()
    atexit.register(_finalize_run_record)
    return run_id


def _write_run_record() -> None:
    path = RUN_RECORD['_path']
    body = {k: v for k, v in RUN_RECORD.items() if not k.startswith('_')}
    tmp = path.parent / f'{path.name}.{os.getpid()}.tmp'
    tmp.write_text(json.dumps(body, indent=2))
    os.replace(tmp, path)


def _finalize_run_record() -> None:
    """atexit: a run that never reached the normal end (uncaught exception, kill, Slurm time-out) keeps
    status 'running' until here and is recorded as 'failed-or-killed'."""
    if RUN_RECORD.get('status') == 'running':
        RUN_RECORD['status'] = 'failed-or-killed'
    RUN_RECORD['end'] = datetime.datetime.now(RUN_TZ).isoformat()
    _write_run_record()

# Shared focal columns present in every dscore parquet (window-independent).
SHARED_DSCORE_COLUMNS = ['teamsize', 'reflen', 'citation_count', 'pub_year']

# Last publication year with COMPLETE forward citations in the SciSciNet snapshot (data through end
# of this year). A focal published in year Y needs its sons through Y+W observed for a W-year window
# to be fully measured, so at window W we keep only focals with pub_year <= DATA_CUTOFF_YEAR - W
# (see window_cutoff_year). The all-time window diInf is never truncated. Override with --data-cutoff-year.
DATA_CUTOFF_YEAR = 2025

# paper-meta columns merged in. 2026-09-20: trimmed to `domain`, the only one still used — the
# country/institution concentration variables were dropped (see META_STAT_COLUMNS). That also cuts
# the per-community paper-meta read from five columns to one.
META_COLUMNS_FROM_PAPER_META = [
    'domain',
]

# 2026-09-20: the six country/institution concentration variables are REMOVED
#     countries_count, country_hhi, country_hhi_normalized,
#     institutions_count, institution_hhi, institution_hhi_normalized
# i.e. twelve mean_/std_ columns. They were designed early and never used in any analysis or
# figure; computing them cost a four-column paper-meta read per community plus a normalization
# pass over every chunk. Nothing else in the pipeline references them.
#
# `D` MUST STAY FIRST: `count` in the output is the non-NaN count of the FIRST stat column, and
# every aggregation downstream treats `count` as "papers with a D".
META_STAT_COLUMNS = [
    'D', 'frac_ita', 'frac_tau', 'frac_kappa', 'D_percentile', 'ita', 'tau', 'kappa',
    'teamsize', 'reflen', 'pub_year', 'citation_count',
    'citers',          # Stage M: in-network citers in the window (ita+tau / citers_W); mean_citers = the cell's c
]

# -------------------------------------------------------------------------------------------
# NEVER-CITED FOCALS ARE NOT PART OF THE STUDY POPULATION.
# A paper with zero citations carries no disruption signal: nothing has built on it, so nothing
# could have bypassed its references either. Stage F drops every focal with
# citation_count < MIN_CITATION_COUNT from BOTH passes — the global D distribution behind
# D_percentile AND the grouped statistics — so the filter can never put a paper's percentile and
# its group's mean on different populations. A missing (NaN) citation_count counts as 0 and is
# dropped: we do not score what we cannot verify.
# This is a study-population decision, not a tuning knob. See README > Conventions.
# -------------------------------------------------------------------------------------------
MIN_CITATION_COUNT = 1

GROUP_COLS = ['domain', 'pub_decade', 'teamsize_group', 'reflen_group', 'citation_group']   # Stage M: 5 levels

# ------------------------------------------------------------------------------------------------
# Stage M: citation-count strata and the score-source families
# ------------------------------------------------------------------------------------------------
DEFAULT_BINS_YAML = Path(__file__).resolve().parents[1] / 'code' / 'disrupt.yaml'   # this release: <repo>/code/disrupt.yaml
CITATION_VARIABLE = 'citers'                 # or 'citation_count'; set from --citation-variable in main()

STAGE_E_ALGORITHMS = ['nature2019', 'algo1', 'algo4', 'shuffledDI',          # D_<W>, ita_<W>, tau_<W>, kappa_<W>
                      'DInok', 'shuffledDInok']                                # nok: D <- (ita - tau)/(ita + tau)
NOK_STAGE_E_SOURCE = {'DInok': 'nature2019', 'shuffledDInok': 'shuffledDI'}   # nok score -> folder it is read from
STAGE_J_ALGORITHMS = {'1Du': 'oneDu', '1Dwc': 'oneDwc',                      # oneD*_<W>, citers_<W>
                      'shuffled1Du': 'oneDu', 'shuffled1Dwc': 'oneDwc',
                      '1Dnok': 'oneDnok', '1Dwcnok': 'oneDwcnok',              # Stage J-nok (2026-11-03)
                      'shuffled1Dnok': 'oneDnok', 'shuffled1Dwcnok': 'oneDwcnok'}
BUILTIN_ALGORITHM = 'builtin'                                                # sciscinet_disruption, window 'builtin'
SINGLE_RUN_ALGORITHMS = {'nature2019', '1Du', '1Dwc', BUILTIN_ALGORITHM,     # no seed/replica label, no average
                         'DInok', '1Dnok', '1Dwcnok'}
REPLICA_TOKEN_ALGORITHMS = {'shuffledDI', 'shuffled1Du', 'shuffled1Dwc',     # ...-replica-<R>, else ...-seed-<S>
                            'shuffledDInok', 'shuffled1Dnok', 'shuffled1Dwcnok'}
BUILTIN_WINDOW = 'builtin'
BUILTIN_SCORE_COLUMN = 'sciscinet_disruption'
BUILTIN_META_COLUMNS = ['teamsize', 'reflen', 'citation_count', 'pub_year']
_BUILTIN_RE = re.compile(r'builtin-(\d+)\.parquet$')

# Folders resolved once in main() (module globals so the fork-based workers inherit them).
EXACT_BASE: Optional[Path] = None            # data-intermediate/dscore-exact-1D            (Stage J, real network)
SHUFFLED_EXACT_BASE: Optional[Path] = None   # data-intermediate/dscore-exact-1D-shuffled   (Stage L)
BUILTIN_FOLDER: Optional[Path] = None        # data-intermediate/citation-network/sciscinet-builtin
NATURE_FOLDER_FOR_BUILTIN: Optional[Path] = None   # newest di-multi-nature2019-<date>: the builtin rows' citers
NOK_EXACT_BASE: Optional[Path] = None          # data-intermediate/dscore-exact-1D-nok          (Stage J-nok, real)
NOK_SAMPLE = 'community-0'                     # its sample subfolder
NOK_SHUFFLED_BASE: Optional[Path] = None       # data-intermediate/dscore-exact-1D-nok-shuffled (Stage J-nok, shuffled)
COMMUNITIES: Optional[List[int]] = None        # --communities; None = all


class CITATION_BINS:
    """Citation-count bins from disrupt.yaml `grouping.citation_count`: "1, 2, ..., 7-8, ..., 141+".

    Loaded once by `CITATION_BINS.load(path, with_zero_bin)`. A label is 'a', 'a-b' or 'a+'. The bins must be
    contiguous from 1 upward; with_zero_bin prepends a '0' bin (needed for the `citers` stratifier, where a
    focal with citation_count >= 1 can still have zero in-network citers in a window)."""
    BIN_DEFS: List[Tuple[int, int, str]] = []
    LABELS: List[str] = []
    _lows: np.ndarray = np.zeros(0, dtype=np.int64)

    @staticmethod
    def parse(spec: str) -> List[Tuple[int, int, str]]:
        defs = []
        for token in [t.strip() for t in spec.split(',') if t.strip()]:
            if token.endswith('+'):
                low = int(token[:-1]); defs.append((low, 10**9, token))
            elif '-' in token:
                low, high = token.split('-', 1); defs.append((int(low), int(high), token))
            else:
                defs.append((int(token), int(token), token))
        for (lo, hi, lab), (lo2, _, lab2) in zip(defs, defs[1:]):
            assert hi + 1 == lo2, f'citation bins not contiguous: {lab} then {lab2}'
        return defs

    @staticmethod
    def read_yaml_spec(path: Path) -> str:
        text = path.read_text()
        try:
            import yaml                                           # PyYAML is in the disruptive env
            return str(yaml.safe_load(text)['grouping']['citation_count'])
        except ImportError:                                       # fall back to the one line we need
            m = re.search(r'^\s*citation_count:\s*"([^"]+)"', text, re.M)
            assert m, f'grouping.citation_count not found in {path}'
            return m.group(1)

    @classmethod
    def load(cls, path: Path, with_zero_bin: bool) -> None:
        defs = cls.parse(cls.read_yaml_spec(path))
        assert defs[0][0] == 1, f'citation bins must start at 1, got {defs[0]}'
        if with_zero_bin:
            defs = [(0, 0, '0')] + defs
        cls.BIN_DEFS = defs
        cls.LABELS = [d[2] for d in defs]
        cls._lows = np.array([d[0] for d in defs], dtype=np.int64)

    @classmethod
    def to_bin(cls, values) -> np.ndarray:
        """Vectorised value -> label. Values below the first bin raise (they cannot occur after the filters)."""
        v = np.asarray(values, dtype=np.int64)
        assert len(cls._lows), 'CITATION_BINS.load() was not called'
        idx = np.searchsorted(cls._lows, v, side='right') - 1
        if (idx < 0).any():
            raise ValueError(f'citation value below the first bin ({cls._lows[0]}): min {v.min()}')
        return np.asarray(cls.LABELS, dtype=object)[idx]


def source_family(algorithm: str) -> str:
    if algorithm in STAGE_E_ALGORITHMS:
        return 'stageE'
    if algorithm in STAGE_J_ALGORITHMS:
        return 'stageJ'
    if algorithm == BUILTIN_ALGORITHM:
        return 'builtin'
    raise ValueError(f'unknown algorithm {algorithm}')
_COMMUNITY_RE = re.compile(r'dscore-community-(\d+)')
_DONE_RE = re.compile(r'dscore-community-(\d+)-batch-([\d,]+)-([\d,]+)\.done$')


def find_community_ids(folder: Path) -> List[str]:
    """Sorted unique community ids from dscore parquet filenames."""
    ids: Set[str] = set()
    for parquet in folder.glob('dscore-community-*.parquet'):
        match = _COMMUNITY_RE.search(parquet.stem)
        if match:
            ids.add(match.group(1))
    if COMMUNITIES is not None:                                    # 2026-11-03: --communities
        ids = {c for c in ids if int(c) in COMMUNITIES}
    return sorted(ids, key=int)


def community_is_tiled(folder: Path, community_id: int, size: int) -> bool:
    """True iff the per-batch .done intervals of one community sort into a gapless [0, size) cover."""
    if size == 0:
        return True
    intervals = []
    for done in folder.glob(f'dscore-community-{community_id}-batch-*.done'):
        match = _DONE_RE.search(done.name)
        if match:
            intervals.append((int(match.group(2).replace(',', '')), int(match.group(3).replace(',', ''))))
    pos = 0
    for start, end in sorted(intervals):
        if start != pos:
            return False
        pos = end
    return pos == size


def community_dscore_parquets(folder: Path, community_id) -> List[Path]:
    """All dscore parquets for one community: the consolidated dscore-community-<i>.parquet if present,
    else the per-batch dscore-community-<i>-batch-*.parquet. The exact-name glob avoids the 6-vs-60
    collision (dscore-community-6.parquet does not match dscore-community-6-batch-*)."""
    consolidated = folder / f'dscore-community-{community_id}.parquet'
    if consolidated.exists():
        return [consolidated]
    return sorted(folder.glob(f'dscore-community-{community_id}-batch-*.parquet'))


def is_folder_complete(folder: Path, community_sizes: List[int], logger) -> bool:
    """True iff every community is either CONSOLIDATED (community-level .done present) or has per-batch
    .done ranges that tile [0, community_size). Used to refuse collecting an in-flight Stage E run
    (unless --allow-partial)."""
    incomplete = []
    for cid, size in enumerate(community_sizes):
        if size == 0 or (COMMUNITIES is not None and cid not in COMMUNITIES):
            continue
        if (folder / f'dscore-community-{cid}.done').exists():
            continue                                   # already consolidated -> complete
        if not community_is_tiled(folder, cid, size):
            incomplete.append(cid)
    if incomplete:
        logger.warning(f"  {folder.name}: INCOMPLETE — {len(incomplete)} communities not fully tiled "
                       f"(e.g. {incomplete[:5]})")
        return False
    return True


def load_community_window(folder: Path, community_id: str, window_suffix: str,
                          extra_columns: tuple = ()) -> pd.DataFrame:
    """Load a community's dscore for one window, renaming D_<W>/ita_<W>/... → D/ita/....

    extra_columns lets algo4 also pull its `target_reflen` diagnostic column (for the
    target-reflen grouping / stat); ignored by nature2019 / algo1."""
    window_columns = [f'D_{window_suffix}', f'ita_{window_suffix}',
                      f'tau_{window_suffix}', f'kappa_{window_suffix}']
    frames = []
    for parquet in community_dscore_parquets(folder, community_id):    # consolidated file or per-batch shards
        frames.append(pd.read_parquet(parquet, columns=window_columns + SHARED_DSCORE_COLUMNS + list(extra_columns)))
    if not frames:
        return pd.DataFrame()
    chunk = pd.concat(frames, axis=0)
    chunk = chunk.rename(columns={f'D_{window_suffix}': 'D', f'ita_{window_suffix}': 'ita',
                                  f'tau_{window_suffix}': 'tau', f'kappa_{window_suffix}': 'kappa'})
    chunk['citers'] = chunk['ita'].astype('float64') + chunk['tau'].astype('float64')   # Stage M: c in the window
    return chunk


def nok_from_counts(chunk: pd.DataFrame) -> pd.DataFrame:
    """2026-11-03: D <- DI^nok = (ita - tau) / (ita + tau); NaN where ita + tau = 0 (or the counts are NaN)."""
    if len(chunk) == 0:
        return chunk
    a = chunk['ita'].to_numpy(dtype=np.float64); b = chunk['tau'].to_numpy(dtype=np.float64)
    c = a + b
    with np.errstate(invalid='ignore', divide='ignore'):
        chunk['D'] = np.where(c > 0, (a - b) / np.where(c > 0, c, 1.0), np.nan)
    return chunk


def load_exact_window(prefix: str, folder: Path, community_id: str, window_suffix: str,
                      extra_columns: tuple = ()) -> pd.DataFrame:
    """Stage M: Stage J / Stage L parquet (consolidated dscore-community-<i>.parquet) for one window.
    D <- <prefix>_<W> (oneDu = exact uniform 1D, oneDwc = exact weighted 1D); citers <- citers_<W>;
    ita/tau/kappa <- NaN (an average over references has no single N_F/N_B/N_R)."""
    frames = []
    for parquet in community_dscore_parquets(folder, community_id):
        frames.append(pd.read_parquet(parquet, columns=[f'{prefix}_{window_suffix}', f'citers_{window_suffix}']
                                      + SHARED_DSCORE_COLUMNS + list(extra_columns)))
    if not frames:
        return pd.DataFrame()
    chunk = pd.concat(frames, axis=0)
    chunk = chunk.rename(columns={f'{prefix}_{window_suffix}': 'D', f'citers_{window_suffix}': 'citers'})
    chunk['citers'] = chunk['citers'].astype('float64')
    for col in ('ita', 'tau', 'kappa'):
        chunk[col] = np.nan
    return chunk


def load_builtin_window(folder: Path, community_id: str, window_suffix: str,
                        extra_columns: tuple = ()) -> pd.DataFrame:
    """Stage M: SciSciNet's own disruption score. builtin-<dd>.parquet (index paper_id, sciscinet_disruption)
    joined with paper-meta (teamsize, reflen, citation_count, pub_year) and, for `citers`, with nature2019's
    ita_diInf + tau_diInf (the builtin score is all-time, so the all-time in-degree is its c). Papers absent
    from the nature2019 run (none should be, after the filters) get citers = NaN and are dropped later."""
    assert window_suffix == BUILTIN_WINDOW, window_suffix
    dd = str(community_id).zfill(2)
    path = folder / f'builtin-{dd}.parquet'
    if not path.is_file():
        return pd.DataFrame()
    builtin = pd.read_parquet(path)
    if 'paper_id' in builtin.columns:
        builtin = builtin.set_index('paper_id')
    builtin.index = builtin.index.astype('int64')
    meta = pd.read_parquet(PAPER_META_FOLDER_FOR_BUILTIN / f'paper-meta-{dd}.parquet', columns=BUILTIN_META_COLUMNS)
    if 'paper_id' in meta.columns:
        meta = meta.set_index('paper_id')
    meta.index = meta.index.astype('int64')
    chunk = meta.join(builtin[[BUILTIN_SCORE_COLUMN]], how='inner').rename(columns={BUILTIN_SCORE_COLUMN: 'D'})
    chunk['D'] = chunk['D'].astype('float64')
    for col in ('ita', 'tau', 'kappa'):
        chunk[col] = np.nan
    nature = NATURE_FOLDER_FOR_BUILTIN / f'dscore-community-{int(community_id)}.parquet'
    if NATURE_FOLDER_FOR_BUILTIN is not None and nature.is_file():
        n = pd.read_parquet(nature, columns=['ita_diInf', 'tau_diInf'])
        chunk['citers'] = (n['ita_diInf'].astype('float64') + n['tau_diInf'].astype('float64')).reindex(chunk.index)
    else:
        chunk['citers'] = np.nan
    return chunk


PAPER_META_FOLDER_FOR_BUILTIN: Path = PAPER_META_FOLDER      # overridden from --paper_meta_folder in main()


def load_window_for(algorithm: str, folder: Path, community_id: str, window_suffix: str,
                    extra_columns: tuple = ()) -> pd.DataFrame:
    """Stage M: dispatch on the source family; every frame comes back with D, ita, tau, kappa, citers and
    the SHARED_DSCORE_COLUMNS, indexed by paper_id."""
    family = source_family(algorithm)
    if family == 'stageE':
        chunk = load_community_window(folder, community_id, window_suffix, extra_columns)
        return nok_from_counts(chunk) if algorithm in NOK_STAGE_E_SOURCE else chunk
    if family == 'stageJ':
        return load_exact_window(STAGE_J_ALGORITHMS[algorithm], folder, community_id, window_suffix, extra_columns)
    return load_builtin_window(folder, community_id, window_suffix, extra_columns)


def find_source_community_ids(algorithm: str, folder: Path) -> List[str]:
    """Stage M: community ids of a source folder (builtin-<dd>.parquet for builtin, dscore-community-* otherwise)."""
    if source_family(algorithm) == 'builtin':
        ids = {str(int(m.group(1))) for p in folder.glob('builtin-*.parquet') for m in [_BUILTIN_RE.search(p.name)] if m}
        if COMMUNITIES is not None:
            ids = {c for c in ids if int(c) in COMMUNITIES}
        return sorted(ids, key=int)
    return find_community_ids(folder)


def available_windows(algorithm: str, folder: Path, requested: List[str]) -> List[str]:
    """Stage M: the requested windows whose columns exist in the source's parquet schema (first consolidated or
    batch parquet found). shuffledDI (Stage E, windows=inf) thus yields ['diInf']; a Stage L run with six windows
    yields all six; builtin is always ['builtin']."""
    family = source_family(algorithm)
    if family == 'builtin':
        return [BUILTIN_WINDOW]
    import pyarrow.parquet as pq
    probe = None
    for cid in find_community_ids(folder):
        parquets = community_dscore_parquets(folder, cid)
        if parquets:
            probe = parquets[0]; break
    if probe is None:
        return []
    names = set(pq.read_schema(probe).names)
    prefix = 'D' if family == 'stageE' else STAGE_J_ALGORITHMS[algorithm]
    return [w for w in requested if f'{prefix}_{w}' in names]


# StreamingGroupedStats is reused verbatim from 2026-03-04-collect-result.py.
class StreamingGroupedStats:
    """Accumulate (count, sum, sum-of-squares) per group across chunks; derive mean/std."""

    def __init__(self, group_cols: List[str], stat_cols: List[str]):
        self.group_cols = group_cols
        self.stat_cols = stat_cols
        self._count = None
        self._sum = None
        self._sumsq = None

    def update(self, chunk: pd.DataFrame) -> None:
        numeric_cols = [c for c in self.stat_cols if c in chunk.columns]
        if not numeric_cols:
            return
        grouped = chunk.groupby(self.group_cols, observed=True)
        chunk_count = grouped[numeric_cols].count()
        chunk_sum = grouped[numeric_cols].sum()
        sq = chunk[numeric_cols].pow(2)
        for group_col in self.group_cols:
            sq[group_col] = chunk[group_col].values
        chunk_sumsq = sq.groupby(self.group_cols, observed=True)[numeric_cols].sum()
        del sq
        if self._count is None:
            self._count, self._sum, self._sumsq = chunk_count, chunk_sum, chunk_sumsq
        else:
            self._count = self._count.add(chunk_count, fill_value=0)
            self._sum = self._sum.add(chunk_sum, fill_value=0)
            self._sumsq = self._sumsq.add(chunk_sumsq, fill_value=0)

    def finalize(self, round_sig: bool = True) -> pd.DataFrame:
        if self._count is None:
            return pd.DataFrame()
        parts = []
        for col in self.stat_cols:
            if col not in self._sum.columns:
                continue
            n, s, sq = self._count[col], self._sum[col], self._sumsq[col]
            mean = s / n
            var = (sq - s ** 2 / n) / (n - 1)
            std = np.sqrt(var.clip(lower=0))
            parts.append(mean.rename(f'mean_{col}'))
            parts.append(std.rename(f'std_{col}'))
        first_col = next((c for c in self.stat_cols if c in self._count.columns), None)
        if first_col is not None:
            parts.append(self._count[first_col].rename('count'))
        result = pd.concat(parts, axis=1)
        if round_sig:
            result = round_floats(result)
        return result


def round_floats(frame: pd.DataFrame) -> pd.DataFrame:
    """Round float columns to 4 significant figures (display convention from the OpenAlex collector)."""
    float_cols = frame.select_dtypes(include='float').columns
    frame = frame.copy()
    frame[float_cols] = frame[float_cols].apply(
        lambda c: c.map(lambda x: float(f'{x:.4g}') if pd.notna(x) else x))
    return frame


def descending_percentile(values: np.ndarray, sorted_d: np.ndarray, num_d: int) -> np.ndarray:
    """Replicate pandas `rank(method='average', ascending=False, pct=True) * 100`, but as a
    pure function of the D value via searchsorted against the sorted global distribution.

    For value x, with lo = #(d < x) and hi = #(d <= x): the average ascending 1-based rank
    is (lo + hi + 1) / 2; the descending rank is num_d + 1 - that; percentile = desc/num_d*100.
    Ties get the same averaged percentile, exactly as pandas' 'average' method. NaN -> NaN
    (excluded from the distribution, matching rank(na_option='keep')).
    """
    if num_d == 0:
        return np.full(len(values), np.nan)
    lo = np.searchsorted(sorted_d, values, side='left')
    hi = np.searchsorted(sorted_d, values, side='right')
    ascending_rank = (lo + hi + 1) / 2.0
    percentile = (num_d + 1 - ascending_rank) / num_d * 100.0
    percentile[np.isnan(values)] = np.nan
    return percentile


def window_cutoff_year(window_suffix: str, data_cutoff_year: int) -> Optional[int]:
    """Latest focal pub_year whose W-year window is FULLY observed given data through data_cutoff_year.

    A focal published in year Y counts sons through year Y+W, so the window is complete only if
    Y+W <= data_cutoff_year, i.e. Y <= data_cutoff_year - W. Focals published later have a truncated
    window and are dropped for THIS window. diInf (the all-time window) is never truncated -> None.
    Examples with data_cutoff_year=2025: di2 -> 2023, di5 -> 2020, di10 -> 2015, di20 -> 2005,
    di30 -> 1995, diInf -> None."""
    if window_suffix in ('diInf', BUILTIN_WINDOW):               # Stage M: builtin is all-time too
        return None
    return data_cutoff_year - int(window_suffix[2:])          # 'di20' -> 20


def collect_folder_window(window_suffix: str, folder: Path, paper_meta_folder: Path,
                          community_ids: List[str], logger, data_cutoff_year: int = DATA_CUTOFF_YEAR,
                          reflen_group_col: str = 'reflen', extra_stat_cols: tuple = (),
                          algorithm: str = 'nature2019') -> Tuple[pd.DataFrame, int]:
    """Two-pass streaming grouped stats for ONE seed folder and ONE window.

    Returns (grouped-stat DataFrame indexed by GROUP_COLS, total_papers). Not written here —
    the caller writes per-seed files and the cross-seed average.

    A per-window pub-year cutoff is applied FIRST (both passes): at window W a focal published after
    data_cutoff_year - W has an incomplete observation window (its sons up to Y+W are not all in the
    snapshot), so it is excluded from BOTH the D-percentile reference distribution and the grouped
    stats. diInf keeps every year (see window_cutoff_year).

    reflen_group_col chooses which reflen the cross-tab bins on: 'reflen' (the full article-only
    focal->father out-degree; used for nature2019/algo1 and algo4's source grouping) or
    'target_reflen' (algo4's resampled length; the OpenAlex convention). extra_stat_cols adds
    columns to also summarize (e.g. 'target_reflen' for algo4, so BOTH reflens are recorded and
    the visualization can choose which to use). Eligibility is always filtered on the original
    'reflen' >= 1.
    """
    stat_cols = list(META_STAT_COLUMNS) + [c for c in extra_stat_cols if c not in META_STAT_COLUMNS]
    cutoff_year = window_cutoff_year(window_suffix, data_cutoff_year)   # None for diInf
    if cutoff_year is not None:
        logger.info(f"  {folder.name} {window_suffix}: pub_year cutoff <= {cutoff_year} "
                    f"(data through {data_cutoff_year}; W={window_suffix[2:]})")
    # ---- Pass 1: global D distribution for the percentile (index-free; searchsorted in Pass 2) ----
    d_values_list = []
    for community_id in community_ids:
        chunk = load_window_for(algorithm, folder, community_id, window_suffix)
        if len(chunk) > 0:
            if cutoff_year is not None:
                chunk = chunk[chunk['pub_year'] <= cutoff_year]    # complete-window focals only
            # Same study population as Pass 2, or the percentiles would rank against a different set.
            chunk = chunk[chunk['citation_count'].fillna(0) >= MIN_CITATION_COUNT]
            d = chunk['D'].to_numpy()
            d_values_list.append(d[~np.isnan(d)])
        del chunk
    sorted_d = np.sort(np.concatenate(d_values_list)) if d_values_list else np.empty(0, dtype=float)
    del d_values_list
    num_d = len(sorted_d)

    # ---- Pass 2: streaming grouped stats ----
    stats = StreamingGroupedStats(GROUP_COLS, stat_cols)
    start_time = datetime.datetime.now()
    total_papers = 0
    n_uncited = 0
    n_strat_missing = 0                                           # Stage M
    n_pre1950 = 0
    earliest_year = 10**6
    for i, community_id in enumerate(community_ids):
        chunk = load_window_for(algorithm, folder, community_id, window_suffix,
                                extra_columns=tuple(extra_stat_cols))
        if len(chunk) == 0:
            continue
        meta = pd.read_parquet(paper_meta_folder / f'paper-meta-{community_id.zfill(2)}.parquet',
                               columns=META_COLUMNS_FROM_PAPER_META)
        for col in META_COLUMNS_FROM_PAPER_META:
            chunk[col] = meta[col].reindex(chunk.index)
        del meta
        chunk['D_percentile'] = descending_percentile(chunk['D'].to_numpy(), sorted_d, num_d)

        # 2026-09-20: the country/institution HHI normalization that used to sit here is gone
        # together with the six variables it produced. See META_STAT_COLUMNS.

        n_uncited += int((chunk['citation_count'].fillna(0) < MIN_CITATION_COUNT).sum())
        # Count what the dropped floor lets in, so the decision to merge (or not merge) the early
        # decades rests on a measured share rather than an assumption that it is negligible.
        _year = chunk['pub_year']
        n_pre1950 += int((_year.notna() & (_year < 1950)).sum())
        if _year.notna().any():
            earliest_year = min(earliest_year, int(_year[_year.notna()].min()))
        # 2026-09-20: the `pub_year >= 1950` floor that used to sit on the next line is GONE.
        # `notna()` stays — a focal with no year has no decade and cannot be binned.
        mask = (chunk['domain'].notna() & (chunk['domain'] != '')
                & chunk['pub_year'].notna()
                & (chunk['teamsize'] >= 1) & (chunk['reflen'] >= 1)
                & (chunk['citation_count'].fillna(0) >= MIN_CITATION_COUNT))   # never-cited: out
        if cutoff_year is not None:                              # incomplete-window focals excluded
            mask &= (chunk['pub_year'] <= cutoff_year)
        # Stage M: the stratifier must be known. For `citers` this only bites where a source lacks the
        # value (builtin rows absent from the nature2019 run); Stage E/J sources always carry it once
        # pub_year is known. Counted and logged so a population change can never pass silently.
        strat_missing = mask & chunk[CITATION_VARIABLE].isna()
        n_strat_missing += int(strat_missing.sum())
        mask &= ~strat_missing
        filtered = chunk.loc[mask].copy()
        del chunk
        if len(filtered) == 0:
            continue
        filtered['pub_decade'] = (filtered['pub_year'].astype(int) // 10) * 10
        filtered['teamsize_group'] = filtered['teamsize'].map(TEAMSIZE.teamsize2bin)
        filtered['reflen_group'] = filtered[reflen_group_col].astype(int).map(OBSERVATIONAL_REFLEN.reflen2bin)
        # Stage M: the citation stratum. `citers` is an int-valued float (ita+tau); citation_count is int.
        filtered['citation_group'] = CITATION_BINS.to_bin(np.rint(filtered[CITATION_VARIABLE].to_numpy(dtype=np.float64)))
        # Paper-level component shares. Isolated focals (Σ=0) get NaN, matching Stage E's D=NaN,
        # so StreamingGroupedStats' per-column count() averages f/b/D over the same papers and
        # mean_frac_ita - mean_frac_tau = mean_D. Do NOT fill 0: that would pull the fraction
        # means toward zero while mean_D still drops those rows.
        denom = (filtered['ita'] + filtered['tau'] + filtered['kappa']).to_numpy(dtype=np.float64)
        with np.errstate(invalid='ignore', divide='ignore'):
            frac_ita = filtered['ita'].to_numpy(dtype=np.float64) / denom
            frac_tau = filtered['tau'].to_numpy(dtype=np.float64) / denom
            frac_kappa = filtered['kappa'].to_numpy(dtype=np.float64) / denom
        ok = denom > 0
        filtered['frac_ita'] = np.where(ok, frac_ita, np.nan)
        filtered['frac_tau'] = np.where(ok, frac_tau, np.nan)
        filtered['frac_kappa'] = np.where(ok, frac_kappa, np.nan)
        stats.update(filtered)
        total_papers += len(filtered)
        del filtered
        if (i + 1) % 10 == 0 or (i + 1) == len(community_ids):
            estimate_finish_time(logger, start_time, i + 1, len(community_ids),
                                 header=f"{folder.name} {window_suffix} Pass 2")
    logger.info(f"  {folder.name} {window_suffix}: citation filter (>= {MIN_CITATION_COUNT}) "
                f"excluded {n_uncited:,} never-cited focal(s); {total_papers:,} papers kept")
    logger.info(f"  {folder.name} {window_suffix}: stratifier {CITATION_VARIABLE!r} missing on {n_strat_missing:,} "
                f"otherwise-eligible focal(s) (dropped; expect 0 except builtin)")
    logger.info(f"  {folder.name} {window_suffix}: no pub_year floor — "
                f"{n_pre1950:,} pre-1950 focal(s) seen before the other filters "
                f"({100.0 * n_pre1950 / max(1, total_papers):.3f}% of kept), "
                f"earliest year {earliest_year if earliest_year < 10**6 else 'n/a'}. "
                f"Percentile reference distribution: {num_d:,} papers (Pass 1) vs "
                f"{total_papers:,} kept (Pass 2).")
    del sorted_d
    return stats.finalize(), total_papers


def average_across_seeds(per_seed_results: List[pd.DataFrame]) -> pd.DataFrame:
    """Average the per-seed grouped-stat tables element-wise per group (review decision: aggregate per seed
    then average across seeds, never pool raw rows). Adds n_seeds = #seeds contributing per group."""
    stacked = pd.concat(per_seed_results, axis=0)
    grouped = stacked.groupby(level=GROUP_COLS)
    averaged = grouped.mean()
    averaged['n_seeds'] = grouped.size()
    # Stage M: Stage F rounded EVERY float here, including `count` (a float after mean()), so a seed-averaged
    # cell of 1,234,567 papers read 1,235,000. Keep count and n_seeds exact; round the statistics only.
    exact_cols = [c for c in ('count', 'n_seeds') if c in averaged.columns]
    rounded = round_floats(averaged.drop(columns=exact_cols))
    for c in exact_cols:
        rounded[c] = averaged[c]
    return rounded[list(averaged.columns)]


def read_grouped_csv(path: Path) -> pd.DataFrame:
    """Reload a per-seed long.csv into a GROUP_COLS-indexed frame so that CACHED and freshly-computed
    seeds average identically (every input to average_across_seeds goes through the same CSV
    round-trip). The bin labels are strings; pub_decade is left to integer inference."""
    df = pd.read_csv(path, dtype={'domain': str, 'teamsize_group': str, 'reflen_group': str,
                                  'citation_group': str})                       # Stage M: 5th level
    return df.set_index(GROUP_COLS)


def consolidate_folder(folder: Path, community_sizes: List[int], logger) -> None:
    """Compact each FULLY-TILED community into one parquet + one .done, deleting the per-batch shards.

    For community i whose per-batch .done ranges tile [0, size): merge dscore-community-i-batch-*.parquet
    into dscore-community-i.parquet (atomic tmp+replace), write dscore-community-i.done, then delete the
    per-batch .parquet/.done/.busy. Idempotent: a community with dscore-community-i.done already present
    is skipped. Partially-tiled communities are left untouched (safe under --allow-partial)."""
    consolidated = 0
    for cid in range(NUM_COMMUNITIES):
        done = folder / f'dscore-community-{cid}.done'
        if done.exists():
            continue                                       # already consolidated
        size = community_sizes[cid] if cid < len(community_sizes) else 0
        batch_parquets = sorted(folder.glob(f'dscore-community-{cid}-batch-*.parquet'))
        if size == 0 or not batch_parquets:
            continue
        if not community_is_tiled(folder, cid, size):
            logger.warning(f"  consolidate: community {cid} not fully tiled [0,{size}) — leaving shards in place")
            continue
        merged = pd.concat([pd.read_parquet(p) for p in batch_parquets], axis=0)
        tmp = folder / f'dscore-community-{cid}.parquet.tmp'
        merged.to_parquet(tmp, index=True)
        tmp.replace(folder / f'dscore-community-{cid}.parquet')   # atomic publish
        done.touch()
        for shard in batch_parquets:
            shard.unlink(missing_ok=True)
        for pattern in (f'dscore-community-{cid}-batch-*.done', f'dscore-community-{cid}-batch-*.busy'):
            for flag in folder.glob(pattern):
                flag.unlink(missing_ok=True)
        consolidated += 1
        logger.info(f"  consolidated community {cid}: {len(batch_parquets)} batches -> "
                    f"dscore-community-{cid}.parquet ({len(merged):,} rows)")
    logger.info(f"consolidation of {folder.name}: {consolidated} community(ies) compacted")


_DATE_RE = r'\d{4}-\d{2}-\d{2}'

# 2026-08-15 RENAME: the shuffled null was internally called `algo5` until that codename was found
# to also mean something else (D_real - D_shuffled, the 2026-01..04 pipeline). It is `shuffledDI`
# from now on. Stage E runs produced BEFORE the rename are still on disk as
# di-multi-algo5-<date>-replica-<R>, so DISCOVERY accepts both spellings while every OUTPUT file is
# written with the new name only. Delete this alias once those folders have been renamed.
LEGACY_FOLDER_ALIAS = {'shuffledDI': 'algo5'}


def exact_folder_complete(folder: Path) -> bool:
    """A Stage J(-nok) folder holds a consolidated .done for every community of --communities (all 100 by default)."""
    wanted = COMMUNITIES if COMMUNITIES is not None else range(NUM_COMMUNITIES)
    return folder.is_dir() and all((folder / f'dscore-community-{i}.done').exists() for i in wanted)


def resolve_seed_folders(algorithm: str, base: Path) -> List[Tuple[str, Path]]:
    """Resolve the dscore folder(s) for an algorithm across ALL run dates. Returns [(seed_label, folder)].

    Stage E is compute-heavy and often spans several days, so different seeds of one algorithm land in
    di-multi-<algo>-<date>-seed-<S> folders with different <date>s. We therefore IGNORE the date and
    collect every seed, returning one folder per seed. Each seed is normally computed exactly once; if
    the same seed is found under multiple dates (e.g. an un-pinned resubmit), we keep the folder with
    the LATEST date (ISO YYYY-MM-DD names sort chronologically). Likewise nature2019 (no seed): if
    several di-multi-nature2019-<date> folders exist, the latest is used.
    """
    if algorithm in NOK_STAGE_E_SOURCE:                          # 2026-11-03: same folders as DI / shuffledDI
        return resolve_seed_folders(NOK_STAGE_E_SOURCE[algorithm], base)
    if algorithm in ('1Dnok', '1Dwcnok'):                        # <NOK_EXACT_BASE>/<date>/<NOK_SAMPLE>/
        if NOK_EXACT_BASE is None or not NOK_EXACT_BASE.is_dir():
            return []
        cands = sorted(d / NOK_SAMPLE for d in NOK_EXACT_BASE.iterdir()
                       if d.is_dir() and re.fullmatch(_DATE_RE, d.name) and exact_folder_complete(d / NOK_SAMPLE))
        return [('', cands[-1])] if cands else []
    if algorithm in ('shuffled1Dnok', 'shuffled1Dwcnok'):        # <NOK_SHUFFLED_BASE>/<date>/replica-<R>/
        if NOK_SHUFFLED_BASE is None or not NOK_SHUFFLED_BASE.is_dir():
            return []
        latest_n: dict = {}
        for d in NOK_SHUFFLED_BASE.iterdir():
            if not (d.is_dir() and re.fullmatch(_DATE_RE, d.name)):
                continue
            for r in d.glob('replica-*'):
                m = re.fullmatch(r'replica-(\d+)', r.name)
                if r.is_dir() and m and exact_folder_complete(r) and (
                        int(m.group(1)) not in latest_n or d.name > latest_n[int(m.group(1))][0]):
                    latest_n[int(m.group(1))] = (d.name, r)
        return [(f'replica-{k}', latest_n[k][1]) for k in sorted(latest_n)]
    if algorithm == 'nature2019':
        cands = sorted(d for d in base.glob('di-multi-nature2019-*')
                       if d.is_dir() and re.fullmatch(rf'di-multi-nature2019-{_DATE_RE}', d.name))
        return [('', cands[-1])] if cands else []
    # ---- Stage M sources ----
    if algorithm in ('1Du', '1Dwc'):
        # Stage J: <EXACT_BASE>/<date>/dscore-community-<i>.parquet; newest COMPLETE date (100 .done) wins.
        if EXACT_BASE is None or not EXACT_BASE.is_dir():
            return []
        cands = sorted(d for d in EXACT_BASE.iterdir()
                       if d.is_dir() and re.fullmatch(_DATE_RE, d.name) and exact_folder_complete(d))
        return [('', cands[-1])] if cands else []
    if algorithm in ('shuffled1Du', 'shuffled1Dwc'):
        # Stage L: <SHUFFLED_EXACT_BASE>/<date>/replica-<R>/ ; per replica the newest date wins.
        if SHUFFLED_EXACT_BASE is None or not SHUFFLED_EXACT_BASE.is_dir():
            return []
        latest_r: dict[int, Tuple[str, Path]] = {}
        for d in SHUFFLED_EXACT_BASE.iterdir():
            if not (d.is_dir() and re.fullmatch(_DATE_RE, d.name)):
                continue
            for r in d.glob('replica-*'):
                m = re.fullmatch(r'replica-(\d+)', r.name)
                if r.is_dir() and m and (int(m.group(1)) not in latest_r or d.name > latest_r[int(m.group(1))][0]):
                    latest_r[int(m.group(1))] = (d.name, r)
        return [(f'replica-{s}', latest_r[s][1]) for s in sorted(latest_r)]
    if algorithm == BUILTIN_ALGORITHM:
        return [('', BUILTIN_FOLDER)] if BUILTIN_FOLDER is not None and BUILTIN_FOLDER.is_dir() else []
    # algo1/algo4 replicate over RNG seeds (...-seed-<S>); shuffledDI replicates over shuffled-network
    # replicas (...-replica-<R>). Same collect/average machinery, distinct label token.
    token = 'replica' if algorithm in REPLICA_TOKEN_ALGORITHMS else 'seed'
    latest: dict[int, Tuple[str, Path]] = {}   # id -> (date_str, folder), keeping the latest date
    for folder_name in (algorithm, LEGACY_FOLDER_ALIAS.get(algorithm)):
        if folder_name is None:
            continue                                   # no pre-rename spelling for this algorithm
        for d in base.glob(f'di-multi-{folder_name}-*-{token}-*'):
            m = re.fullmatch(rf'di-multi-{folder_name}-({_DATE_RE})-{token}-(\d+)', d.name)
            if not d.is_dir() or not m:
                continue
            date_str, rep = m.group(1), int(m.group(2))
            if rep not in latest or date_str > latest[rep][0]:
                latest[rep] = (date_str, d)            # a re-run under the new name wins on date
    return [(f'{token}-{s}', latest[s][1]) for s in sorted(latest)]


def grouping_variants(algorithm: str) -> List[Tuple[str, str]]:
    """Return [(file_suffix, reflen_group_col)] grouping variants for an algorithm.

    nature2019/algo1: group by the original full reflen only.
    algo4: emit BOTH — the original (source) reflen AND the resampled target_reflen — so the
    visualization can later decide which to use (user's call). The '' (source) variant keeps the
    same di-<algo>-<window>-long.csv name as the other algorithms for direct comparability.
    """
    if algorithm == 'algo4':
        return [('', 'reflen'), ('targetreflen', 'target_reflen')]
    return [('', 'reflen')]


LONG_SUFFIX = "-long.csv.gz"          # 2026-11-05: gzip (mtime 0, so a rewrite of the same table is byte-identical)


def long_csv_name(algorithm: str, window_suffix: str, variant_suffix: str,
                  seed_label: Optional[str] = None) -> str:
    """di-<algo>-<window>[-<variant>][-<seed>]-long.csv.gz."""
    if algorithm == BUILTIN_ALGORITHM:                 # Stage M: keep the 2026-09-24 file name
        algorithm = 'nature2019'
    parts = [f"di-{algorithm}-{window_suffix}"]
    if variant_suffix:
        parts.append(variant_suffix)
    if seed_label:
        parts.append(seed_label)
    return "-".join(parts) + LONG_SUFFIX


ALL_ALGORITHMS = ['nature2019', 'algo1', 'algo4', 'shuffledDI',                    # Stage F's four
                  '1Du', '1Dwc', 'shuffled1Du', 'shuffled1Dwc', BUILTIN_ALGORITHM,    # Stage M's five
                  'DInok', 'shuffledDInok', '1Dnok', '1Dwcnok', 'shuffled1Dnok', 'shuffled1Dwcnok']   # 2026-11-03
# 2026-11-20: what a no-argument run scans. algo1/algo4 (expensive seed averages; algo4 out of the paper) and the
# nok sources are accepted by --algorithms but not scanned by default.
DEFAULT_ALGORITHMS = ['nature2019', 'shuffledDI', '1Du', '1Dwc', 'shuffled1Du', 'shuffled1Dwc', BUILTIN_ALGORITHM]
STALE_BUSY_SECONDS = 7200          # a .busy older than this is presumed dead (crashed/timed-out worker) and reclaimed
WAIT_POLL_SECONDS = 30             # when the only work left is blocked behind another worker's fresh .busy
                                   # (e.g. a folder still consolidating), sleep this long and rescan rather
                                   # than exit — so workers don't quit while collection is still gated.


def claim_busy(busy_path: Path) -> bool:
    """Atomically claim a task by creating its .busy (O_CREAT|O_EXCL); a .busy older than
    STALE_BUSY_SECONDS is presumed dead and stolen. Returns True iff THIS process now owns the task."""
    stamp = f"{socket.gethostname()} pid={os.getpid()} {datetime.datetime.now():%Y-%m-%d %H:%M:%S}"
    try:
        fd = os.open(busy_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        os.write(fd, (stamp + "\n").encode()); os.close(fd)
        return True
    except FileExistsError:
        try:
            age = time.time() - busy_path.stat().st_mtime
        except FileNotFoundError:
            return False                                    # vanished mid-check; a later scan retries
        if age <= STALE_BUSY_SECONDS:
            return False                                    # a live worker owns it
        try:
            busy_path.unlink()                              # steal the dead claim, then race to re-create
        except FileNotFoundError:
            pass
        try:
            fd = os.open(busy_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            os.write(fd, (stamp + " (reclaimed)\n").encode()); os.close(fd)
            return True
        except FileExistsError:
            return False                                    # another worker reclaimed first


def error_marker(busy_path: Path) -> Path:
    """The .error sibling of a task's .busy. A task that FAILED or produced no output writes this so
    next_task stops re-claiming it in a tight loop (a permanently-failing task would otherwise spin and
    block its average). Delete the .error file (or re-run after fixing the cause) to retry the task."""
    return busy_path.with_name(busy_path.name[:-len('.busy')] + '.error')


def fresh_busy_exists(busy_dir: Path) -> bool:
    """True if some task is actively claimed (a .busy younger than STALE_BUSY_SECONDS). Used to decide
    whether to wait-and-rescan (another worker may unblock gated work) vs exit (nothing is happening)."""
    now = time.time()
    for b in busy_dir.glob('*.busy'):
        try:
            if now - b.stat().st_mtime <= STALE_BUSY_SECONDS:
                return True
        except FileNotFoundError:
            continue                                        # released mid-scan; ignore
    return False


def write_csv_atomic(frame: pd.DataFrame, path: Path) -> None:
    """Write via a per-pid tmp then os.replace, so a long.csv appears only when COMPLETE. A crash
    mid-write leaves a .tmp (ignored), never a half-written CSV that 'CSV exists == done' would trust."""
    tmp = path.parent / f'{path.name}.{os.getpid()}.tmp'
    # gzip with an empty name and mtime 0 in the header: the bytes depend on the table only (not on the pid in tmp)
    with open(tmp, 'wb') as raw, gzip.GzipFile(filename='', mode='wb', fileobj=raw, mtime=0) as gz, \
            io.TextIOWrapper(gz, encoding='utf-8', newline='') as handle:
        frame.to_csv(handle)
    os.replace(tmp, path)


def is_complete_cached(folder: Path, community_sizes, known_complete: Set[Path], logger) -> bool:
    """is_folder_complete with a positive cache: once complete, a folder stays complete (Stage E has
    finished it), so we never re-glob its 100 communities again this worker."""
    if folder in known_complete:
        return True
    if is_folder_complete(folder, community_sizes, logger):
        known_complete.add(folder)
        return True
    return False


def collection_ready(folder: Path, args, community_sizes, busy_dir: Path,
                     known_complete: Set[Path], logger) -> bool:
    """Is `folder` ready to be READ by a per-seed collection task?
      * --allow-partial: yes — read whatever in-flight batches exist (completeness not required).
      * otherwise the folder must be complete; and when consolidation is enabled it must ALSO be done
        compacting (no per-batch shards remain), so a collection read never races the destructive
        shard-deletion. Exception: if consolidation permanently failed (its .error is present) we fall
        back to reading the batch/partial state directly (community_dscore_parquets handles a mixed
        folder), since no consolidator will touch it anymore."""
    if args.allow_partial:
        return True
    if not is_complete_cached(folder, community_sizes, known_complete, logger):
        return False
    if not args.consolidate:
        return True                                                     # no consolidation phase; read batches
    if not any(folder.glob('dscore-community-*-batch-*.parquet')):
        return True                                                     # fully consolidated
    if error_marker(busy_dir / f'consolidate-{folder.name}.busy').exists():
        return True                                                     # consolidation gave up; read as-is
    return False                                                        # wait for consolidation to finish


def next_task(args, windows, community_sizes, busy_dir: Path, known_complete: Set[Path], logger) -> Optional[dict]:
    """Scan every algorithm and return the FIRST task this worker can CLAIM (its .busy just created),
    or None if nothing is currently claimable. Priority within an algorithm: (1) consolidation
    (phase 1 — compact batches BEFORE the reads), (2) per-seed collection, (3) cross-seed average."""
    for algorithm in args.algorithms:
        is_nature = algorithm in SINGLE_RUN_ALGORITHMS      # Stage M: one run, no label, no average
        is_builtin = algorithm == BUILTIN_ALGORITHM
        seed_folders = [(s, f) for s, f in resolve_seed_folders(algorithm, args.dscore_base) if f.exists()]
        if not seed_folders:
            continue
        # Stage M: windows come from the source's parquet schema (shuffledDI -> diInf only; Stage L -> whatever
        # it computed; builtin -> 'builtin'), intersected with --windows.
        algo_windows = available_windows(algorithm, seed_folders[0][1], windows)
        if not algo_windows:
            continue
        variants = grouping_variants(algorithm)
        extra_stat_cols = ('target_reflen',) if algorithm == 'algo4' else ()

        # (1) consolidation — PHASE 1. Merge a complete folder's per-batch shards into one
        #     dscore-community-<i>.parquet BEFORE any collection reads it, so the repeated per-window
        #     reads hit compacted files. Gated only on completeness (it runs first); collection of the
        #     same folder waits until this is done (see collection_ready), which is what keeps the
        #     shard-deletion from racing a reader.
        if args.consolidate and not args.allow_partial and not is_builtin:
            for seed_label, folder in seed_folders:
                if not is_complete_cached(folder, community_sizes, known_complete, logger):
                    continue
                if not any(folder.glob('dscore-community-*-batch-*.parquet')):
                    continue                                            # already compacted
                busy = busy_dir / f'consolidate-{folder.name}.busy'
                if error_marker(busy).exists():
                    continue                                            # failed before; skip until .error cleared
                if claim_busy(busy):
                    return dict(kind='consolidate', busy=busy, folder=folder)

        # (2) per-seed collection: one (variant, window, seed) on a folder that is READY (consolidated,
        #     or partial/no-consolidate). nature2019 has no replicate, so its per-seed output IS the
        #     unsuffixed di-nature2019-<window>-long.csv.
        for variant_suffix, reflen_group_col in variants:
            for window_suffix in algo_windows:
                for seed_label, folder in seed_folders:
                    out = args.stat_folder / long_csv_name(
                        algorithm, window_suffix, variant_suffix, None if is_nature else seed_label)
                    if out.exists():
                        # The atomically-written CSV is the reliable done-marker. Drop any .busy a worker
                        # left behind if it died between os.replace and releasing the flag — otherwise that
                        # orphan would block this seed's average forever (review item 2).
                        (busy_dir / (out.name + '.busy')).unlink(missing_ok=True)
                        continue
                    if not is_builtin and not collection_ready(folder, args, community_sizes, busy_dir,
                                                               known_complete, logger):
                        continue                                        # Stage E unfinished, or consolidation pending
                    busy = busy_dir / (out.name + '.busy')
                    if error_marker(busy).exists():
                        continue                                        # failed before; skip until .error cleared
                    if claim_busy(busy):
                        return dict(kind='seed', busy=busy, out=out, algorithm=algorithm, folder=folder,
                                    window=window_suffix, reflen_group_col=reflen_group_col,
                                    extra_stat_cols=extra_stat_cols, seed_label=seed_label or '(none)')

        # (3) cross-seed average (algo1/algo4 only). The total seed set is whatever Stage E has produced
        #     (resolve_seed_folders scan). The average is up to date iff it exists, was built from EXACTLY
        #     that set (its .seeds manifest matches — catches a seed added during a prior build, whose
        #     content the mtime alone would miss, review item 4), AND is newer than every contributing seed CSV.
        #     No .busy check: the atomically-written seed CSV is itself the reliable done-marker (review item 2).
        if not is_nature:
            current_labels = sorted(s for s, _ in seed_folders)
            for variant_suffix, reflen_group_col in variants:
                for window_suffix in algo_windows:
                    seed_csvs = [args.stat_folder / long_csv_name(algorithm, window_suffix, variant_suffix, s)
                                 for s, _ in seed_folders]
                    if not all(c.exists() for c in seed_csvs):
                        continue                                        # some seed still pending
                    avg = args.stat_folder / long_csv_name(algorithm, window_suffix, variant_suffix)
                    manifest = busy_dir / (avg.name + '.seeds')
                    manifest_labels = sorted(manifest.read_text().split()) if manifest.exists() else None
                    newest_seed = max(c.stat().st_mtime for c in seed_csvs)
                    if (avg.exists() and manifest_labels == current_labels
                            and avg.stat().st_mtime > newest_seed):
                        continue                                        # complete over exactly this seed set
                    busy = busy_dir / (avg.name + '.busy')
                    if error_marker(busy).exists():
                        continue                                        # failed before; skip until .error cleared
                    if claim_busy(busy):
                        return dict(kind='average', busy=busy, out=avg, algorithm=algorithm,
                                    window=window_suffix, seed_csvs=seed_csvs,
                                    seed_labels=current_labels, manifest=manifest)
    return None


def plan_report(args, windows, community_sizes, logger) -> List[str]:
    """Stage M: one line per algorithm saying what THIS run will do with it. Mirrors next_task's gating:
    the newest source per algorithm/replica is resolved, an incomplete source (Stage L still running) is
    skipped, and every long.csv already present is a done-marker. Used by --plan and logged by array task 1."""
    lines = []
    for algorithm in args.algorithms:
        is_nature = algorithm in SINGLE_RUN_ALGORITHMS
        seed_folders = [(s, f) for s, f in resolve_seed_folders(algorithm, args.dscore_base) if f.exists()]
        if not seed_folders:
            lines.append(f"{algorithm:<12} no source folder -> skipped"); continue
        complete = [(s, f) for s, f in seed_folders
                    if algorithm == BUILTIN_ALGORITHM or is_folder_complete(f, community_sizes, logger)]
        algo_windows = available_windows(algorithm, seed_folders[0][1], windows)
        variants = grouping_variants(algorithm)
        expected, present = [], []
        for variant_suffix, _ in variants:
            for w in algo_windows:
                for s, _ in complete:
                    expected.append(args.stat_folder / long_csv_name(algorithm, w, variant_suffix, None if is_nature else s))
                if not is_nature and complete:
                    expected.append(args.stat_folder / long_csv_name(algorithm, w, variant_suffix))
        present = [e for e in expected if e.exists()]
        src = seed_folders[0][1].parent.name + '/' + seed_folders[0][1].name if len(seed_folders) == 1 else \
            f"{len(seed_folders)} folders under {seed_folders[0][1].parent}"
        n_inc = len(seed_folders) - len(complete)
        if not complete:
            status = "INCOMPLETE (still running?) -> skipped this run"
        elif len(present) == len(expected):
            status = f"done ({len(present)} long.csv present)"
        else:
            status = f"to collect: {len(expected) - len(present)} of {len(expected)} long.csv missing"
        if n_inc and complete:
            status += f"; {n_inc} incomplete source(s) skipped"
        lines.append(f"{algorithm:<12} windows={','.join(algo_windows) or '-':<28} {status}   [{src}]")
    return lines


def run_task(task: dict, args, community_sizes, logger) -> bool:
    """Execute one claimed task and write its output (atomically for the CSV-producing kinds). Returns
    True if the task produced its expected effect; False for a benign no-op (a seed folder with no
    parquets, or an empty aggregate) — the caller records those as .error so they are not re-claimed."""
    kind = task['kind']
    if kind == 'seed':
        folder = task['folder']
        community_ids = find_source_community_ids(task['algorithm'], folder)      # Stage M
        if not community_ids:
            logger.warning(f"  {folder.name}: no dscore parquets — nothing to collect")
            return False
        result, total_papers = collect_folder_window(
            task['window'], folder, args.paper_meta_folder, community_ids, logger,
            data_cutoff_year=args.data_cutoff_year,
            reflen_group_col=task['reflen_group_col'], extra_stat_cols=task['extra_stat_cols'],
            algorithm=task['algorithm'])
        if result is None or result.empty:
            logger.warning(f"  {folder.name} {task['window']}: aggregate is empty — writing no CSV")
            return False
        write_csv_atomic(result, task['out'])
        logger.info(f"  [seed] {task['algorithm']} {task['window']} {task['seed_label']}: wrote "
                    f"{task['out'].name} ({len(result)} rows, {total_papers:,} papers)")
        return True
    if kind == 'average':
        averaged = average_across_seeds([read_grouped_csv(c) for c in task['seed_csvs']])
        write_csv_atomic(averaged, task['out'])
        # Record EXACTLY which seeds this average was built from, so a seed added during the build (whose
        # newer mtime would otherwise mask it) forces a rebuild next scan (review item 4). Written after the CSV;
        # if we crash in between, the manifest is missing/old -> next scan treats the average as stale.
        manifest = task['manifest']
        tmp = manifest.parent / f'{manifest.name}.{os.getpid()}.tmp'
        tmp.write_text('\n'.join(task['seed_labels']))
        os.replace(tmp, manifest)
        logger.info(f"  [average] {task['algorithm']} {task['window']}: wrote {task['out'].name} "
                    f"(averaged {len(task['seed_labels'])} seed(s): {','.join(task['seed_labels'])})")
        return True
    if kind == 'consolidate':
        consolidate_folder(task['folder'], community_sizes, logger)
        logger.info(f"  [consolidate] compacted {task['folder'].name}")
        return True
    return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage F: self-generating parallel task runner that collects "
                                                 "multi-window SciSciNet dscore into long.csv files.")
    parser.add_argument("--algorithms", type=str, default=",".join(DEFAULT_ALGORITHMS),
                        help=f"Comma-separated algorithms to generate tasks for (default: {','.join(DEFAULT_ALGORITHMS)}; "
                             f"also accepted: {','.join(a for a in ALL_ALGORITHMS if a not in DEFAULT_ALGORITHMS)}). "
                             "Every instance considers all of them and claims whatever unit of work is unclaimed; a "
                             "table already in --stat_folder is skipped, an average is rebuilt only when stale.")
    parser.add_argument("--windows", type=str, default="di2,di5,di10,di20,di30,diInf",
                        help="Comma-separated window suffixes matching the dscore columns (Stage E now "
                             "emits di2/di5/di10/di20/di30/diInf).")
    parser.add_argument("--data-cutoff-year", type=int, default=DATA_CUTOFF_YEAR,
                        help="Last pub year with complete forward citations in the snapshot (default "
                             f"{DATA_CUTOFF_YEAR}). At window W, focals with pub_year > cutoff - W are dropped "
                             "(truncated window); diInf keeps all years.")
    parser.add_argument("--dscore-base", type=Path, default=DSCORE_BASE_FOLDER)
    parser.add_argument("--paper_meta_folder", type=Path, default=PAPER_META_FOLDER)
    parser.add_argument("--stat_folder", type=Path, default=STATISTICS_FOLDER,
                        help=f"the Stage M table folder (default {STATISTICS_FOLDER}); existing <name>-long.csv.gz "
                             "files are done-markers, <stat_folder>/.stageF-busy/ holds the claims and .seeds manifests")
    parser.add_argument("--allow-partial", action='store_true',
                        help="Also collect an INCOMPLETE folder's in-flight batches (for inspection); "
                             "disables consolidation. Default: a folder is collected only once Stage E "
                             "has finished tiling it.")
    parser.add_argument("--no-consolidate", dest='consolidate', action='store_false',
                        help="Skip compacting a finished folder's per-batch parquets; collection then reads the "
                             "batch shards directly. Default: consolidate a folder (phase 1) BEFORE any per-window "
                             "read, so the repeated reads hit one parquet/community.")
    parser.add_argument("--work_folder", type=Path, default=None,
                        help="run directory for the source snapshot, logs and metadata (default "
                             f"{ROOT / 'experiment'}/{RUN_DATE}-{JOB_NAME}, or the same under project/ "
                             "when experiment/ is not writable)")
    # Data-source parameterization (2026-07-17, OpenAlex back-port). Defaults = SciSciNet
    # (unchanged). The OpenAlex submit script passes --dscore-base data-intermediate/dscore,
    # --paper_meta_folder data-intermediate/citation-network/paper-meta, --community-sizes-file
    # data-intermediate/citation-network/pub-year/community_sizes.json, --stat_folder
    # data-intermediate/evaluation/<date>, and --data-cutoff-year 2024 (OpenAlex snapshot runs
    # through 2025-02, so 2024 is the last complete year).
    parser.add_argument("--community-sizes-file", type=Path, default=COMMUNITY_SIZES_FILE,
                        help="community_sizes.json (list of per-community sizes).")
    # ---- Stage M ----
    parser.add_argument("--exact-base", type=Path, default=ROOT / 'data-intermediate/dscore-exact-1D',
                        help="Stage J output base: <base>/<date>/dscore-community-<i>.parquet (1Du, 1Dwc)")
    parser.add_argument("--shuffled-exact-base", type=Path, default=ROOT / 'data-intermediate/dscore-exact-1D-shuffled',
                        help="Stage L output base: <base>/<date>/replica-<R>/ (shuffled1Du, shuffled1Dwc)")
    parser.add_argument("--builtin-folder", type=Path, default=CITATION_NETWORK_FOLDER / 'sciscinet-builtin',
                        help="builtin-<dd>.parquet (index paper_id, column sciscinet_disruption)")
    parser.add_argument("--citation-variable", choices=['citers', 'citation_count'], default='citers',
                        help="stratifier: in-network citers in the window (default) or the SciSciNet meta count")
    parser.add_argument("--bins-yaml", type=Path, default=DEFAULT_BINS_YAML,
                        help="disrupt.yaml holding grouping.citation_count")
    parser.add_argument("--nok-exact-base", type=Path, default=ROOT / 'data-intermediate/dscore-exact-1D-nok',
                        help="Stage J-nok real-network base: <base>/<date>/<--nok-sample>/ (1Dnok, 1Dwcnok)")
    parser.add_argument("--nok-sample", default='community-0', help="sample subfolder of --nok-exact-base")
    parser.add_argument("--nok-shuffled-base", type=Path, default=ROOT / 'data-intermediate/dscore-exact-1D-nok-shuffled',
                        help="Stage J-nok shuffled base: <base>/<date>/replica-<R>/ (shuffled1Dnok, shuffled1Dwcnok)")
    parser.add_argument("--communities", default='',
                        help="collect only these communities, e.g. 0 or 0-9 (default all); the 1%% pilot is 0")
    parser.add_argument("--plan", action="store_true",
                        help="print what this run would collect/skip per algorithm (sources, completeness, "
                             "long.csv already present) and exit without claiming any task")
    args = parser.parse_args()
    global CITATION_VARIABLE, EXACT_BASE, SHUFFLED_EXACT_BASE, BUILTIN_FOLDER, NATURE_FOLDER_FOR_BUILTIN
    global PAPER_META_FOLDER_FOR_BUILTIN, NOK_EXACT_BASE, NOK_SAMPLE, NOK_SHUFFLED_BASE, COMMUNITIES
    NOK_EXACT_BASE, NOK_SAMPLE, NOK_SHUFFLED_BASE = args.nok_exact_base, args.nok_sample, args.nok_shuffled_base
    if args.communities:
        lo, _, hi = args.communities.partition('-')
        COMMUNITIES = list(range(int(lo), int(hi or lo) + 1))
    CITATION_VARIABLE = args.citation_variable
    CITATION_BINS.load(args.bins_yaml, with_zero_bin=(CITATION_VARIABLE == 'citers'))
    EXACT_BASE, SHUFFLED_EXACT_BASE, BUILTIN_FOLDER = args.exact_base, args.shuffled_exact_base, args.builtin_folder
    PAPER_META_FOLDER_FOR_BUILTIN = args.paper_meta_folder
    _nature = resolve_seed_folders('nature2019', args.dscore_base)
    NATURE_FOLDER_FOR_BUILTIN = _nature[0][1] if _nature else None
    args.algorithms = [a.strip() for a in args.algorithms.split(',') if a.strip()]
    windows = [w.strip() for w in args.windows.split(',') if w.strip()]

    # 2026-11-20: run directory, snapshot and log BEFORE anything is read or claimed (AGENTS.md). A run that cannot
    # archive itself stops here, before the workload.
    if args.work_folder is None:
        work_folder = default_work_folder()
    else:
        work_folder = Path(args.work_folder)
        work_folder.mkdir(parents=True, exist_ok=True)
    worker_tag = (f"task{os.environ['SLURM_ARRAY_TASK_ID']}" if 'SLURM_ARRAY_TASK_ID' in os.environ
                  else f"pid{os.getpid()}")
    run_id = archive_run(work_folder, args, worker_tag)
    args.stat_folder.mkdir(parents=True, exist_ok=True)
    busy_dir = args.stat_folder / '.stageF-busy'
    busy_dir.mkdir(parents=True, exist_ok=True)
    worker = f"{socket.gethostname()}#{os.environ.get('SLURM_ARRAY_TASK_ID', os.getpid())}"
    logger = prepare_logger(program_name='collect-multiwindow-result',
                            log_file=Path(work_folder) / f'{RUN_DATE}-{JOB_NAME}-{run_id}.log')
    logger.info(f"run {run_id}: snapshot {RUN_RECORD['snapshot']} (sha256 {RUN_RECORD['snapshot_sha256'][:12]}), "
                f"metadata {RUN_RECORD['_path'].name}, work_folder={work_folder}")

    community_sizes = json.loads(args.community_sizes_file.read_text())
    known_complete: Set[Path] = set()
    if args.plan or os.environ.get('SLURM_ARRAY_TASK_ID', '1') == '1':
        for line in plan_report(args, windows, community_sizes, logger):
            logger.info(f"plan: {line}")
            if args.plan:
                print(line)
        if args.plan:
            RUN_RECORD['status'] = 'plan-only'
            return
    logger.info(f"worker {worker}: algorithms={args.algorithms} windows={windows} "
                f"consolidate={args.consolidate} allow_partial={args.allow_partial}")
    logger.info(f"stat_folder={args.stat_folder}  busy_dir={busy_dir}")
    logger.info(f"Stage M: GROUP_COLS={GROUP_COLS}; citation variable={CITATION_VARIABLE}; "
                f"{len(CITATION_BINS.LABELS)} citation bins {CITATION_BINS.LABELS[0]}..{CITATION_BINS.LABELS[-1]} "
                f"from {args.bins_yaml}")
    logger.info(f"Stage M: exact-base={EXACT_BASE} shuffled-exact-base={SHUFFLED_EXACT_BASE} "
                f"builtin={BUILTIN_FOLDER} nature-for-builtin={NATURE_FOLDER_FOR_BUILTIN}")
    logger.info(f"Stage M-nok: nok-exact={NOK_EXACT_BASE}/<date>/{NOK_SAMPLE} nok-shuffled={NOK_SHUFFLED_BASE} "
                f"communities={'all' if COMMUNITIES is None else args.communities}")

    # Claim one task at a time, run it, release the .busy, then look for the next. If nothing is
    # claimable but another worker holds a fresh .busy (e.g. a folder is still consolidating, which gates
    # this folder's collection), sleep and rescan rather than exit — otherwise workers would quit during
    # the phase-1 consolidation and leave collection under-parallelised. Exit only when nothing is
    # claimable AND nothing is in flight (truly drained). Over-provisioning stays harmless.
    done = 0
    while True:
        task = next_task(args, windows, community_sizes, busy_dir, known_complete, logger)
        if task is None:
            if fresh_busy_exists(busy_dir):
                logger.info(f"worker {worker}: nothing claimable yet, {WAIT_POLL_SECONDS}s wait "
                            f"(peers still working — e.g. consolidation gating collection)")
                time.sleep(WAIT_POLL_SECONDS)
                continue
            break
        target = task.get('out', task.get('folder'))
        logger.info(f"worker {worker}: claimed {task['kind']} -> {target.name}")
        produced = False
        try:
            produced = run_task(task, args, community_sizes, logger)
        except Exception:
            logger.exception(f"worker {worker}: task {task['busy'].name} FAILED")
        if produced:
            done += 1
        else:
            # No output (crash or benign no-op). Mark .error so we (and peers) stop re-claiming it in a
            # tight loop; it also correctly leaves any dependent average un-eligible. `rm` the .error to retry.
            error_marker(task['busy']).touch()
            logger.warning(f"worker {worker}: marked {error_marker(task['busy']).name} — will not re-claim "
                           f"until it is removed")
        task['busy'].unlink(missing_ok=True)                # release; the output CSV (if written) is the 'done' marker
    logger.info(f"worker {worker}: no more claimable tasks — finished after {done} task(s).")
    RUN_RECORD['status'] = 'ok'
    RUN_RECORD['tasks_done'] = done


if __name__ == "__main__":
    main()
