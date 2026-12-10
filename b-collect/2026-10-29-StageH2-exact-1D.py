#!/usr/bin/env python3
# 2026-10-29-StageH2-exact-1D.py — derived copy of
#   project/2026-09-14-StageH2-common-sample-validation.py
# that scores the EXACT 1D of Stage J (data-intermediate/dscore-exact-1D/<date>/) instead of the
# 30-seed Monte-Carlo mean. Changes, and nothing else:
#   * --exact-1d-folder (required): scorer '1D' = exact uniform 1D (oneDu_<w>), new scorer '1Dwc' =
#     exact weighted 1D (oneDwc_<w>). The '1D' name is kept so StageZ (disrupt.yaml scorer: 1D) and
#     Figure 1 pick up the exact score without a code change.
#   * no seed folders and no mean-1D cache: seed resolution, materialize_mean_1d and the per-seed
#     A1 diagnostic are skipped (there are no draws).
#   * the eligibility gate `no_1D` is now "exact uniform 1D defined"; weighted 1D is defined on
#     exactly the same papers (checked by 2026-10-29-check-exact-1D.py), so both scorers
#     share one common sample, as do builtin-DI and the citation baselines.
#   * utils import works both from project/<task>/ and when promoted to code/.
# Output goes to a NEW --out-base; the 30-seed run's outputs are never touched.
# -*- coding: utf-8 -*-
# 2026-09-14-StageH2-common-sample-validation.py
"""Stage H2 — the packaged validation re-run: A6, carrying A0, A1, A2 and A4.

A NEW script. code/2026-07-28-empirical-validation.py is left untouched; promote this one
under its own date when it is accepted (per the promote-keeping-basenames rule, the .sh calls the
.py by its hardcoded dated name).

WHY A NEW SCRIPT RATHER THAN A FLAG ON THE OLD ONE. The live Stage H answers a different question
from the one R8 needs. It scores each metric over whatever papers that metric happens to have a
non-NaN value for, which is how the Nobel comparison ended up quoting 768 positives for the
SciSciNet built-in score against 592 for ours — two different populations reported as one
comparison. Fixing that is not a filter you can bolt on at the end: the eligible set has to be
built BEFORE any scoring, from the intersection of the metrics being compared, and every count in
the output has to be traceable to it. That is what this script is.

WHAT IT DOES DIFFERENTLY

A4  COMMON SAMPLE (rules settled 2026-09-20). One eligibility manifest per citation window, built
    once and shared by every scorer. A paper is eligible when it satisfies, jointly:
      * 1D present AND the SciSciNet built-in DI present.
            "DI" in this paper means the PUBLISHED SciSciNet score everywhere except the
            window-comparison figure, so that the comparison cannot be attacked as a flawed
            re-implementation. The intersection is therefore 1D ∩ builtin. Our own nature2019
            score is still reported — it agrees with builtin to within 0.03 AUC on this sample —
            but it does not gate the sample; gating on a number the paper does not rely on would
            only shrink it. Add --require-self-di to reinstate.
      * reflen >= 1            the manuscript cohort (2026-11-10 ruling; the 2026-10-30 run used 5),
      * citation_count >= 1    never-cited papers carry no information about disruption,
      * pub_year <= data_cutoff_year - W   so the W-year window is fully observed,
      * pub_year <= 2019       the corpus-wide ceiling. diInf imposes no completeness cutoff of its
                               own, so without this ceiling the pooled Health and Life Sciences
                               team-size curves invert relative to every one of their
                               (domain, decade) cells — a Simpson reversal produced purely by
                               decade composition. Disable with --max-pub-year=-1.
    Deliberately NOT required:
      * pub_year >= 1950  — the old floor kept thin pre-1950 cells out of the decade panels; it was
        never about data quality, and unlike the ceiling it fixes no artefact. Dropping it adds
        positives and narrows the "you selected your sample" opening.
      * a non-empty domain — dropped for positives by ruling, and dropped for negatives too, since
        an asymmetric rule would draw positives and negatives from different populations.
    Positives and negatives are drawn from that one set, so every AUC in a table is computed over
    identical papers and differences between metrics cannot be sample differences.

A1  PAPER-LEVEL MEAN 1D. The 1D score of a paper is the mean of its 30 Monte-Carlo draws, and the
    ROC is computed once from that mean. The average of per-seed AUCs is a different estimand — it
    measures a single draw's discriminative power, not the estimator the paper uses — and is
    emitted only under --with-seed-aucs, labelled as a diagnostic.

A2  REFERENCE-COUNT BASELINE, and two citation-count baselines that cost nothing alongside it.
    All are scored as ordinary predictors on the same eligible set. None is expected to be weak: if
    a raw covariate separates the benchmarks well, that is a finding about the benchmarks and it
    belongs in the paper. The 2026-09-15 run showed exactly that — snapshot citation count beat 1D
    on all six benchmarks — which is why there are now TWO citation baselines:
      citation-count           the OpenAlex snapshot lifetime count. Not window-matched: at di5 it
                               gets decades of accumulation against 1D's five years, and award
                               papers are old while the negatives include recent ones, so its AUC
                               carries a large publication-age component.
      windowed-citation-count  N_F + N_B at this window — the same son cone D itself is built from.
                               This is the comparison that means something; the snapshot version is
                               kept because it is what a referee would compute unprompted.

A0  REPAIRED BENCHMARKS. Six, not eight. --ground-truth-dir defaults to data-ground-truth/, which
    since 2026-09-19 holds the canonical September 2026 repair (*.csv);
    the superseded originals were moved to data-ground-truth/retired/.

EXACT AUC WITHOUT HOLDING THE CORPUS IN MEMORY. The naive approach concatenates a score array over
~50 million eligible papers per metric. Instead, positives (at most a few hundred per benchmark)
are collected first and sorted; negatives are then streamed and located against that sorted array
by binary search. For each negative v,

    wins  = #{positives > v}        ties = #{positives == v}
    AUC   = SUM_negatives (wins + ties/2) / (n_pos * n_neg)

which is the Mann-Whitney identity — EXACT, ties handled, memory O(n_pos). The ROC vertices come
from the same pass: the number of negatives at or above each positive score is accumulated into a
difference array and prefix-summed, giving exact (FPR, TPR) at every threshold where TPR changes.
No subsampling anywhere; the emitted curve is thinned for the CSV only, after the AUC is computed.

SCHEMA GUARDS. This script cannot see production data from where it was written, so it does not
trust the schema: it asserts the index name, checks that every expected column is present, reports
the overlap between the metric frames per community, and aborts a window rather than emit an AUC
if the overlap is implausibly small. Read `stageH2-sample-ledger.csv` before believing any AUC.

    python3 2026-09-14-StageH2-common-sample-validation.py --windows=di5,diInf

Outputs, one directory per window under --out-base:
  stageH2-auc.csv             one row per (benchmark, scorer): AUC + every count behind it
  stageH2-roc.csv.gz          ROC vertices for the plotted scorers
  stageH2-sample-ledger.csv   the A4/A7 attrition cascade, per window and per benchmark
  stageH2-positives-<b>.csv   per positive: every score, plus eligibility and the reason if excluded

SETTLED SPECIFICATION (2026-09-19): citation window = diInf, publications after 2019 excluded from
every analysis. diInf is settled because it is the only window at which our own DI reproduces the
published SciSciNet score — on the common sample the six benchmarks agree to within 0.029 AUC,
against wild divergence at di5. The 2019 ceiling is settled in preference to decade standardization
because a general reader can follow "we excluded recent papers" but not "curves are adjusted to a
common publication-decade composition"; it is also the more conservative of the two, understating
the team-size gradient by about a third relative to standardizing.
"""

from __future__ import annotations

import argparse
import datetime
import gzip
import logging
import os
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parent                      # this release: the repository root; <repo>/code holds utils.py

# code/ holds utils.py; import it without copying anything out of code/.
sys.path.insert(0, str(PROJECT_ROOT / 'code'))
from utils import ROOT, PAPERID_TYPE, PAPER_META_FOLDER, NUM_COMMUNITIES, prepare_logger  # noqa: E402

logger = logging.getLogger(__name__)

TODAY = f'{datetime.date.today():%Y-%m-%d}'
DSCORE_BASE = ROOT / 'data-intermediate' / 'dscore'
BUILTIN_FOLDER = ROOT / 'data-intermediate' / 'citation-network' / 'sciscinet-builtin'
# CANONICAL BENCHMARKS (2026-09-19 ruling): the September 2026 repair, promoted into data-ground-truth.
# An earlier repair produced an identical openalex_id set but left the DOI of the eleven genuine
# replacements pointing at the work the August audit rejected, so the repaired files are the ones to
# score. Switching between them changes no AUC — the id sets are identical — but only one of them
# is internally consistent, and that is the one we release.
DEFAULT_GT_DIR = ROOT / 'data-ground-truth'
DEFAULT_OUT_BASE = HERE / f'{TODAY}-stageH2'

SCISCINET_BUILTIN_COLUMN = 'sciscinet_disruption'
ONED_ALGO = 'algo1'

# 2026-09-14 rulings.
DATA_CUTOFF_YEAR = 2025          # OpenAlex 2025-02 snapshot
MIN_REFLEN = 1                   # 2026-11-10 ruling: reflen >= 1 everywhere (the WWE filter); was 5 for the 10-30 run
MIN_CITATION_COUNT = 1
# Corpus-wide publication-year ceiling (2026-09-19 ruling). Applies to every analysis, not only the
# finite windows: see effective_pub_year_ceiling for why diInf needs it most.
MAX_PUB_YEAR = 2019
# 2026-09-20 ruling: NO publication-year floor. The old [1950, 2019] range existed to keep the
# decade panels from wobbling on thin pre-1950 cells, not because pre-1950 data is suspect — unlike
# the post-2019 papers, which genuinely produce the decade-composition (Simpson) artefact the
# ceiling removes. Dropping the floor adds positives and narrows the "you selected your sample"
# opening. Stage F is to be re-run without the floor so the whole project shares one population;
# until it is, R8 includes pre-1950 papers and R9 does not — see the status note.
MIN_PUB_YEAR = None

ALL_WINDOWS = ('di2', 'di5', 'di10', 'di20', 'di30', 'diInf')
MAX_ROC_POINTS = 5000

# The SIX benchmarks. Order fixes the reporting order; names must match the repaired file stems.
BENCHMARKS = ('nobel', 'aps_milestones', 'science_breakthrough',
              'turing_award', 'lasker', 'cs_test_of_time')
OPENALEX_PREFIXES = ('https://openalex.org/W', 'http://openalex.org/W')

# Canonical sizes after the 2026-09-14 repair (both audits agreed on these exactly).
EXPECTED_BENCHMARK_SIZES = {'nobel': 778, 'aps_milestones': 300, 'science_breakthrough': 334,
                            'turing_award': 79, 'lasker': 114, 'cs_test_of_time': 334}


# ===================================================================== helpers

def window_column(window: str) -> str:
    return f'D_{window}'


def window_cutoff_year(window: str, data_cutoff_year: int) -> Optional[int]:
    """Latest focal pub_year whose W-year window is fully observed. diInf is never truncated.

    Identical to Stage F's rule, deliberately: if R8 and R9 do not share this cutoff they are not
    describing the same corpus, which is the confusion A4 exists to end.
    """
    if window == 'diInf':
        return None
    return data_cutoff_year - int(window[2:])


def openalex_to_paper_id(url: str) -> Optional[int]:
    s = str(url).strip()
    for prefix in OPENALEX_PREFIXES:
        if s.startswith(prefix):
            s = s[len(prefix):]
            break
    else:
        if s.startswith('W'):
            s = s[1:]
    if s.isdigit():
        return int(s)
    return None


def load_benchmarks(gt_dir: Path) -> Tuple[Dict[str, Set[int]], Set[int], Dict[str, Path]]:
    """{benchmark: {paper_id}}, their union, and the file each came from.

    Matching is by suffix so the A0 output's date-and-helper prefix does not leak into the
    benchmark name printed in the paper.
    """
    if not gt_dir.is_dir():
        raise SystemExit(f'--ground-truth-dir does not exist: {gt_dir}')
    files = sorted(gt_dir.glob('*.csv'))
    data: Dict[str, Set[int]] = {}
    sources: Dict[str, Path] = {}
    for name in BENCHMARKS:
        match = [f for f in files if f.stem == name or f.stem.endswith(f'-{name}')]
        if not match:
            logger.error(f'benchmark {name}: no CSV in {gt_dir}')
            continue
        if len(match) > 1:
            raise SystemExit(f'benchmark {name}: ambiguous, {[m.name for m in match]}')
        frame = pd.read_csv(match[0])
        if 'openalex_id' not in frame.columns:
            raise SystemExit(f'{match[0].name} has no openalex_id column')
        ids = {pid for pid in (openalex_to_paper_id(u) for u in frame['openalex_id'].dropna())
               if pid is not None}
        data[name] = ids
        sources[name] = match[0]
        logger.info(f'benchmark {name:22s} {len(ids):5d} ids  <- {match[0].name}')
    # Tripwire: the canonical benchmark sizes after the 2026-09-14 repair. A mismatch means the
    # files were swapped or re-repaired, which silently changes every AUC and every positive count
    # in the paper. Warn rather than abort — B1 will legitimately change these — but never let it
    # pass unremarked.
    for name, expected in EXPECTED_BENCHMARK_SIZES.items():
        actual = len(data.get(name, ()))
        if actual and actual != expected:
            logger.warning(f'benchmark {name}: {actual} ids, expected {expected} for the canonical '
                           f'2026-09-14 repair — the benchmark files have changed since that ruling')

    union: Set[int] = set()
    for ids in data.values():
        union |= ids
    logger.info(f'{len(data)} benchmarks, union = {len(union):,} ids '
                f'(overlap = {sum(len(v) for v in data.values()) - len(union):,})')
    return data, union, sources


def community_ids(n: int = NUM_COMMUNITIES) -> List[str]:
    return [str(i) for i in range(n)]


RUN_FOLDER_RE = re.compile(
    r'^di-multi-(?P<algo>[A-Za-z0-9]+)-(?P<date>\d{4}-\d{2}-\d{2})'
    r'(?:-seed-(?P<seed>\d+))?(?:-replica-(?P<replica>\d+))?$')


def parse_run_folder(folder: Path) -> Optional[Dict[str, object]]:
    """di-multi-algo1-2026-08-01-seed-26 -> {'algo': 'algo1', 'date': '2026-08-01', 'seed': 26}."""
    match = RUN_FOLDER_RE.match(folder.name)
    if not match:
        return None
    seed = match.group('seed')
    replica = match.group('replica')
    return {'algo': match.group('algo'), 'date': match.group('date'),
            'seed': int(seed) if seed is not None else None,
            'replica': int(replica) if replica is not None else None,
            'folder': folder}


def seed_number_of(folder: Path) -> str:
    info = parse_run_folder(folder)
    if info is None or info['seed'] is None:
        return folder.name
    return str(info['seed'])


def is_run_complete(folder: Path, num_communities: int = NUM_COMMUNITIES) -> Tuple[bool, str]:
    """Complete iff Stage F consolidated every community.

    The marker is exactly `num_communities` files named dscore-community-<i>.done with a purely
    numeric suffix; the per-batch markers (dscore-community-<i>-batch-<a>-<b>.done) fail the isdigit
    test and are ignored. Same rule the live Stage H uses — an unfinished run must never be averaged
    in, because it contributes a partial corpus to one seed and nothing announces it downstream.
    """
    n_done = sum(1 for p in folder.glob('dscore-community-*.done')
                 if p.stem[len('dscore-community-'):].isdigit())
    if n_done == num_communities:
        return True, f'{n_done}/{num_communities} consolidated'
    n_parquet = sum(1 for p in folder.glob('dscore-community-*.parquet')
                    if p.stem[len('dscore-community-'):].isdigit())
    if n_done == 0 and n_parquet == num_communities:
        # Older runs whose .done markers were cleaned up but whose parquets are all present.
        return True, f'{n_parquet}/{num_communities} parquets (no .done markers)'
    return False, f'{n_done}/{num_communities} consolidated, {n_parquet} parquet(s)'


def resolve_seed_folders(dscore_base: Path, algo: str, allow_partial: bool = False,
                         expect_seeds: Optional[int] = None) -> List[Path]:
    """One folder per SEED for `algo`, newest date wins, incomplete runs excluded.

    Seeds are computed over several days, so the same seed can exist under more than one date. A
    plain glob would then average that seed twice and silently give it double weight in the mean —
    an error that changes the 1D score of every paper by a little and announces itself nowhere. So
    folders are parsed, grouped by seed number, and the newest date kept (ISO dates sort correctly
    as strings). Everything resolved this way is logged, because "30 folders" and "30 seeds" are not
    the same statement.
    """
    parsed = []
    for folder in sorted(dscore_base.glob(f'di-multi-{algo}-*')):
        if not folder.is_dir():
            continue
        info = parse_run_folder(folder)
        if info is None:
            logger.warning(f'{folder.name}: name does not parse as a run folder — ignored')
            continue
        if info['algo'] != algo:            # glob prefix-matches; 'algo1' must not catch 'algo10'
            continue
        if info['replica'] is not None:
            logger.warning(f'{folder.name}: replica folder found under {algo} — ignored')
            continue
        parsed.append(info)

    by_seed: Dict[Optional[int], List[Dict[str, object]]] = defaultdict(list)
    for info in parsed:
        by_seed[info['seed']].append(info)

    chosen: List[Path] = []
    for seed in sorted(by_seed, key=lambda s: (s is None, s)):
        candidates = sorted(by_seed[seed], key=lambda i: i['date'])
        if len(candidates) > 1:
            logger.warning(
                f'{algo} seed {seed}: {len(candidates)} folders across dates '
                f'({", ".join(str(c["date"]) for c in candidates)}) — keeping the newest, '
                f'{candidates[-1]["folder"].name}')
        # Walk newest-first and take the first COMPLETE one: a newer but unfinished re-run must not
        # shadow an older complete one.
        picked = None
        for candidate in reversed(candidates):
            complete, detail = is_run_complete(candidate['folder'])
            if complete or allow_partial:
                if not complete:
                    logger.warning(f'{candidate["folder"].name}: INCOMPLETE ({detail}) but '
                                   f'--allow-partial is set — including anyway')
                picked = candidate
                break
            logger.warning(f'{candidate["folder"].name}: INCOMPLETE ({detail}) — skipped')
        if picked is None:
            logger.error(f'{algo} seed {seed}: no complete folder; this seed is MISSING from the mean')
            continue
        if seed is None:
            logger.warning(f'{picked["folder"].name}: no -seed- suffix; treated as a single '
                           f'unnumbered run of {algo}')
        chosen.append(picked['folder'])

    seeds = sorted(s for s in by_seed if s is not None)
    if seeds:
        gaps = [s for s in range(min(seeds), max(seeds) + 1) if s not in set(seeds)]
        dates = sorted({str(i['date']) for i in parsed})
        logger.info(f'{algo}: {len(chosen)} folder(s) for {len(seeds)} distinct seed(s) '
                    f'{min(seeds)}..{max(seeds)}, spanning run dates {dates[0]}..{dates[-1]}')
        if gaps:
            logger.warning(f'{algo}: seed numbers absent from the range: {gaps}')
    if expect_seeds is not None and len(chosen) != expect_seeds:
        logger.error(f'{algo}: expected {expect_seeds} seeds, resolved {len(chosen)}. The 1D mean '
                     f'would be over a different number of draws than the SI documents.')
    return chosen


def discover_run_folders(dscore_base: Path, algo: str) -> List[Path]:
    """Every parsed folder for `algo`, newest last. Used for the deterministic (unseeded) runs."""
    out = []
    for folder in sorted(dscore_base.glob(f'di-multi-{algo}-*')):
        if not folder.is_dir():
            continue
        info = parse_run_folder(folder)
        if info is not None and info['algo'] == algo:
            out.append(folder)
    return out


def community_parquet(folder: Path, cid: str) -> Optional[Path]:
    """Stage-F-consolidated parquet for one community, or None (batch shards are not accepted:
    a partially consolidated run would silently score a partial corpus)."""
    path = folder / f'dscore-community-{cid}.parquet'
    return path if path.is_file() else None


def read_columns(path: Path, columns: Sequence[str], what: str) -> Optional[pd.DataFrame]:
    try:
        frame = pd.read_parquet(path, columns=list(columns))
    except Exception as error:
        logger.warning(f'{what}: cannot read {path.name} ({error})')
        return None
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        logger.error(f'{what}: {path.name} lacks {missing}; got {list(frame.columns)}')
        return None
    if frame.index.name not in (None, 'paper_id'):
        logger.error(f'{what}: {path.name} index is {frame.index.name!r}, expected paper_id')
        return None
    return frame


# ===================================================================== scorers

class Scorer:
    """One predictor: a name, whether higher is better, and whether it carries a ROC curve."""

    def __init__(self, name: str, emit_roc: bool = True, note: str = ''):
        self.name = name
        self.emit_roc = emit_roc
        self.note = note


# ===================================================================== exact streaming AUC

class StreamingAUC:
    """Exact AUC and exact ROC vertices for one (benchmark, scorer), in O(n_pos) memory.

    Positives are supplied once, sorted. Negatives are then streamed in chunks. For a chunk of
    negative scores v:

        wins_i  = #{positives > v_i}                    -> Mann-Whitney numerator
        ties_i  = #{positives == v_i}
        ge_idx  = #{positives <= v_i}                   -> which ROC vertices this negative is at or
                                                           above; accumulated as a difference array

    Both come from two searchsorted calls, so the cost is one binary search per negative and the
    result is exact rather than an approximation from a thinned curve.
    """

    def __init__(self, positives: np.ndarray):
        self.pos = np.sort(np.asarray(positives, dtype=np.float64))
        self.n_pos = int(self.pos.size)
        self.n_neg = 0
        self.win_sum = 0.0
        # diff[i] += 1 means "this negative is >= pos[j] for every j < i"
        self.diff = np.zeros(self.n_pos + 1, dtype=np.int64)
        # Negatives tying a positive exactly, recorded at that value's FIRST index in pos. Needed to
        # separate "negatives >= u" from "negatives > u" when building the ROC; without it the
        # horizontal and vertical parts of a step collapse into one diagonal and the area inflates.
        self.eq = np.zeros(self.n_pos + 1, dtype=np.int64)

    def add_negatives(self, scores: np.ndarray) -> None:
        if self.n_pos == 0 or scores.size == 0:
            self.n_neg += int(scores.size)
            return
        v = np.asarray(scores, dtype=np.float64)
        right = np.searchsorted(self.pos, v, side='right')   # #positives <= v
        left = np.searchsorted(self.pos, v, side='left')     # #positives <  v
        wins = self.n_pos - right                            # #positives >  v
        ties = right - left                                  # #positives == v
        self.win_sum += float(wins.sum()) + 0.5 * float(ties.sum())
        self.n_neg += int(v.size)
        np.add.at(self.diff, right, 1)
        tied = ties > 0
        if tied.any():
            np.add.at(self.eq, left[tied], 1)

    def auc(self) -> float:
        if self.n_pos == 0 or self.n_neg == 0:
            return float('nan')
        return self.win_sum / (self.n_pos * self.n_neg)

    def negatives_at_or_above_each_positive(self) -> np.ndarray:
        """neg_ge[i] = #{negatives >= pos[i]}.

        A negative v was recorded at index right = #{positives <= v}, and v >= pos[i] exactly when
        i < right. So neg_ge[i] is the sum of diff over indices STRICTLY GREATER than i — the
        suffix sum starting at i+1, not at i.
        """
        suffix = np.cumsum(self.diff[::-1])[::-1]      # suffix[i] = sum(diff[i:]), length n_pos+1
        return suffix[1:]                              # length n_pos

    def roc(self) -> Tuple[np.ndarray, np.ndarray]:
        """Exact ROC vertices, walking the threshold from +inf down to -inf.

        Each DISTINCT positive value u contributes TWO vertices, and dropping either is an
        off-by-one that silently inflates the area:
          "just above u"  TPR = #{pos >  u}/P,  FPR = #{neg >  u}/N   — the end of a horizontal run,
                                                                        where negatives ranked above
                                                                        every positive pile up at TPR 0
          "at u"          TPR = #{pos >= u}/P,  FPR = #{neg >= u}/N   — the vertical step
        Joining only the "at" points cuts a diagonal across the horizontal run and credits the
        classifier with area it never earned. With a single positive and no ties, that one mistake is
        the whole difference between an AUC of 0.46 and one of 0.73.

        Verified against brute force over all (positive, negative) pairs, including tie-heavy and
        degenerate cases, by 2026-09-14-test-streaming-auc.py.
        """
        if self.n_pos == 0 or self.n_neg == 0:
            return np.array([0.0, 1.0]), np.array([0.0, 1.0])
        neg_ge = self.negatives_at_or_above_each_positive()
        unique = np.unique(self.pos)                             # ascending
        first = np.searchsorted(self.pos, unique, side='left')   # first index of each distinct value
        last = np.searchsorted(self.pos, unique, side='right')   # one past its last index
        ge = neg_ge[first].astype(np.float64)                    # #negatives >= u
        gt = ge - self.eq[first].astype(np.float64)              # #negatives >  u
        tpr_at = (self.n_pos - first).astype(np.float64) / self.n_pos
        tpr_above = (self.n_pos - last).astype(np.float64) / self.n_pos

        k = unique.size
        fpr_mid = np.empty(2 * k, dtype=np.float64)
        tpr_mid = np.empty(2 * k, dtype=np.float64)
        fpr_mid[0::2] = gt[::-1] / self.n_neg                    # thresholds descend
        tpr_mid[0::2] = tpr_above[::-1]
        fpr_mid[1::2] = ge[::-1] / self.n_neg
        tpr_mid[1::2] = tpr_at[::-1]
        return np.r_[0.0, fpr_mid, 1.0], np.r_[0.0, tpr_mid, 1.0]

    def auc_from_roc(self) -> float:
        """Trapezoidal AUC of the emitted curve — a cross-check on `auc()`, computed a different way."""
        fpr, tpr = self.roc()
        return float(np.sum((fpr[1:] - fpr[:-1]) * (tpr[1:] + tpr[:-1]) / 2.0))

    def consistency_error(self) -> float:
        """|Mann-Whitney AUC - trapezoidal AUC of the ROC|.

        These are two independent derivations from the same accumulators: if the streaming counts or
        the vertex construction were wrong, they would disagree. A non-trivial value here means the
        numbers in this run must not be used.
        """
        if self.n_pos == 0 or self.n_neg == 0:
            return 0.0
        return abs(self.auc() - self.auc_from_roc())


# ===================================================================== eligibility

# The criteria eligibility_mask reports, in LEDGER ORDER. This tuple controls presentation only —
# the accumulator below takes whatever keys the mask actually returns, so the two can no longer
# drift apart. They did once: `pub_year_before_min` was added to the mask on 2026-09-20 and this
# tuple was not updated, and because the accumulator was keyed on the tuple the job died with a
# KeyError twenty seconds in, after the expensive mean-1D step had already run.
ELIGIBILITY_REASONS = ('no_self_DI', 'no_1D', 'no_builtin', 'reflen_lt_min',
                       'citation_lt_min', 'pub_year_before_min', 'pub_year_after_cutoff',
                       'no_domain')


def effective_pub_year_ceiling(window: str, data_cutoff_year: int,
                               max_pub_year: Optional[int]) -> Optional[int]:
    """The latest publication year a focal may have, combining two independent requirements.

    1. WINDOW COMPLETENESS (per window): a W-year window is fully observed only up to
       data_cutoff_year - W. diInf imposes nothing on its own.
    2. THE CORPUS-WIDE CEILING (2026-09-19 ruling): publications after 2019 are excluded from EVERY
       analysis. This is not a window-completeness rule and it is why diInf needs it — diInf is not
       a fixed observation window at all. A 1960 paper carries sixty years of citations and a 2019
       paper six, and large teams concentrate in the recent decades, so without this ceiling the
       pooled Health and Life Sciences team-size curves invert relative to every one of their
       (domain, decade) cells: a Simpson reversal driven purely by decade composition.

    Both must hold, so the ceiling is the smaller. Applying only the window rule leaves diInf
    uncapped, which is exactly the configuration the ruling removes.
    """
    window_ceiling = window_cutoff_year(window, data_cutoff_year)
    if max_pub_year is None:
        return window_ceiling
    if window_ceiling is None:
        return max_pub_year
    return min(window_ceiling, max_pub_year)


def eligibility_mask(frame: pd.DataFrame, window: str, require_builtin: bool,
                     cutoff_year: Optional[int], min_reflen: int, min_citation: int,
                     require_domain: bool,
                     min_pub_year: Optional[int] = MIN_PUB_YEAR,
                     require_self_di: bool = False) -> Tuple[np.ndarray, Dict[str, int]]:
    """The A4 common-sample mask, plus a count of how many papers each criterion alone removes.

    The per-criterion counts are NOT a partition — a paper can fail several at once — and they are
    reported that way on purpose: a cascade that pretends to partition invites the reader to add
    the columns up, and they will not add up.
    """
    n = len(frame)
    ok = np.ones(n, dtype=bool)
    losses: Dict[str, int] = {}

    def apply(reason: str, good: np.ndarray) -> None:
        losses[reason] = int((~good).sum())
        np.logical_and(ok, good, out=ok)

    # 2026-09-20 ruling: DI means the SciSciNet published score everywhere except the
    # window-comparison (trapezoid) figure, so that neither referees nor the original authors can
    # attack our re-implementation. The common sample is therefore 1D ∩ builtin. Our own
    # nature2019 score is still REPORTED (it is informative, and it agrees with builtin to within
    # 0.03 AUC here) but it is not a gate: requiring it would shrink the sample to defend a number
    # the paper does not rely on.
    if require_self_di:
        apply('no_self_DI', frame['self_DI'].notna().to_numpy())
    else:
        losses['no_self_DI'] = 0
    apply('no_1D', frame['oneDu'].notna().to_numpy())
    if require_builtin:
        apply('no_builtin', frame['builtin_DI'].notna().to_numpy())
    else:
        losses['no_builtin'] = 0
    apply('reflen_lt_min', (frame['reflen'].fillna(0) >= min_reflen).to_numpy())
    apply('citation_lt_min', (frame['citation_count'].fillna(0) >= min_citation).to_numpy())
    if min_pub_year is not None:
        apply('pub_year_before_min',
              (frame['pub_year'].notna() & (frame['pub_year'] >= min_pub_year)).to_numpy())
    else:
        losses['pub_year_before_min'] = 0
    if cutoff_year is not None:
        apply('pub_year_after_cutoff',
              (frame['pub_year'].notna() & (frame['pub_year'] <= cutoff_year)).to_numpy())
    else:
        losses['pub_year_after_cutoff'] = 0
    if require_domain and 'domain' in frame.columns:
        domain = frame['domain']
        apply('no_domain', (domain.notna() & (domain.astype(str) != '')).to_numpy())
    else:
        losses['no_domain'] = 0
    return ok, losses


# ===================================================================== the pass

def build_community_frame(cid: str, window: str, nature_folder: Path,
                          mean_folder: Optional[Path], builtin_paths: Dict[str, Path],
                          meta_folder: Path, require_domain: bool,
                          seed_folders: Sequence[Path] = ()) -> Optional[pd.DataFrame]:
    """Assemble one community's metrics on a single paper_id index, with alignment reported.

    seed_folders, when given, attaches each individual 1D draw as its own column. Eligibility is
    still decided on the MEAN, so the per-seed AUCs are computed over exactly the same papers as the
    mean-D AUC and the two are directly comparable — which is the whole point of the comparison.
    """
    col = window_column(window)
    nature_path = community_parquet(nature_folder, cid)
    if nature_path is None:
        return None
    ita_col, tau_col = f'ita_{window}', f'tau_{window}'
    base = read_columns(nature_path,
                        [col, ita_col, tau_col, 'reflen', 'citation_count', 'pub_year', 'teamsize'],
                        what=f'nature2019 c{cid}')
    if base is None:
        return None
    frame = base.rename(columns={col: 'self_DI'})

    # The WINDOWED citation count: papers citing the focal within this window, inside the
    # article-only network D is computed on. This is N_F + N_B by definition.
    #
    # It exists because the snapshot `citation_count` is not a fair baseline against a windowed
    # score. At di5 the snapshot gives a predictor decades of accumulation while 1D sees five
    # years, and award-winning papers are systematically old while the negatives include recent
    # papers — so a snapshot-citation AUC of 0.99 is substantially a publication-age effect rather
    # than evidence that citation volume out-predicts disruption. Both are reported: the snapshot
    # version because it is what a referee would compute, and this one because it is the comparison
    # that means something.
    frame['windowed_citations'] = (frame[ita_col].astype('float64')
                                   + frame[tau_col].astype('float64'))
    frame = frame.drop(columns=[ita_col, tau_col])

    frame['oneDu'] = np.nan
    frame['oneDwc'] = np.nan
    if mean_folder is not None:                       # here: the Stage J exact folder
        exact_path = community_parquet(mean_folder, cid)
        if exact_path is not None:
            exact = read_columns(exact_path, [f'oneDu_{window}', f'oneDwc_{window}'], what=f'exact-1D c{cid}')
            if exact is not None:
                aligned = exact.reindex(frame.index)
                overlap = int(aligned[f'oneDu_{window}'].notna().sum())
                if overlap == 0 and len(exact) > 0:
                    logger.error(f'c{cid} {window}: exact 1D and nature2019 share NO paper ids '
                                 f'({len(exact):,} vs {len(frame):,}) — index mismatch, not sparsity')
                frame['oneDu'] = aligned[f'oneDu_{window}']
                frame['oneDwc'] = aligned[f'oneDwc_{window}']

    frame['builtin_DI'] = np.nan
    bpath = builtin_paths.get(cid)
    if bpath is not None:
        builtin = read_columns(bpath, [SCISCINET_BUILTIN_COLUMN], what=f'builtin c{cid}')
        if builtin is not None:
            frame['builtin_DI'] = builtin[SCISCINET_BUILTIN_COLUMN].reindex(frame.index)

    for folder in seed_folders:
        seed = seed_number_of(folder)
        seed_path = community_parquet(folder, cid)
        column = f'seed_{seed}'
        frame[column] = np.nan
        if seed_path is not None:
            part = read_columns(seed_path, [col], what=f'{folder.name} c{cid}')
            if part is not None:
                frame[column] = part[col].reindex(frame.index)

    if require_domain:
        meta_path = meta_folder / f'paper-meta-{cid.zfill(2)}.parquet'
        if meta_path.is_file():
            meta = read_columns(meta_path, ['domain'], what=f'paper-meta c{cid}')
            if meta is not None:
                frame['domain'] = meta['domain'].reindex(frame.index)
    return frame


def resolve_builtin_paths(folder: Path, cids: Sequence[str]) -> Dict[str, Path]:
    """Map community id -> builtin parquet. Names are builtin-<dd>.parquet; a layout that does not
    match is reported rather than silently producing an empty builtin column."""
    out: Dict[str, Path] = {}
    for cid in cids:
        for candidate in (folder / f'builtin-{cid.zfill(2)}.parquet',
                          folder / f'builtin-{cid}.parquet'):
            if candidate.is_file():
                out[cid] = candidate
                break
    found = len(out)
    total = len(list(folder.glob('builtin-*.parquet'))) if folder.is_dir() else 0
    if found == 0:
        logger.error(f'builtin: matched 0 of {total} parquet(s) in {folder} to a community id; '
                     f'the builtin comparison will be unavailable')
    elif found < len(cids):
        logger.warning(f'builtin: matched {found}/{len(cids)} communities ({total} files present)')
    return out


def _mean_1d_one_community(task) -> str:
    """One community's mean-1D. Module-level so it can be sent to a process pool."""
    cid, seed_folder_strs, cols, out_folder_str = task
    out_folder = Path(out_folder_str)
    target = out_folder / f'dscore-community-{cid}.parquet'
    if target.is_file():
        # A cached file is only reusable if it carries EVERY window this run asks for. The mean is
        # materialized per requested window, so a folder built for diInf has no D_di2 column. Before
        # this check, reuse across different --windows silently skipped the rebuild and then failed
        # downstream with a missing-column error per community — which reads like a corrupt cache
        # rather than an incomplete one. Now it just rebuilds.
        try:
            import pyarrow.parquet as pq
            have = set(pq.ParquetFile(target).schema_arrow.names)
        except Exception as error:
            return f'c{cid}: ERROR reading cached {target.name}: {error}'
        missing = [c for c in cols if c not in have]
        if not missing:
            return f'c{cid}: cached'
        # Rebuild in place; the atomic rename below means a reader never sees a partial file.
        pass
    total: Optional[pd.DataFrame] = None
    count: Optional[pd.DataFrame] = None
    used = 0
    for folder_str in seed_folder_strs:
        path = community_parquet(Path(folder_str), cid)
        if path is None:
            continue
        try:
            frame = pd.read_parquet(path, columns=list(cols))
        except Exception as error:                      # a single unreadable seed must not abort
            return f'c{cid}: ERROR reading {path.name}: {error}'
        frame = frame[~frame.index.duplicated(keep='first')]
        present = frame.notna().astype(np.int32)
        filled = frame.fillna(0.0)
        if total is None:
            total, count = filled, present
        else:
            total = total.add(filled, fill_value=0.0)
            count = count.add(present, fill_value=0)
        used += 1
    if total is None:
        return f'c{cid}: no seed parquets'
    mean = total / count.replace(0, np.nan)
    mean['n_seeds'] = count[cols[0]]
    mean.index.name = 'paper_id'
    tmp = target.with_suffix('.parquet.tmp')
    mean.to_parquet(tmp, index=True)
    tmp.replace(target)                                 # atomic: a crash never leaves half a file
    return f'c{cid}: {used} seeds, {len(mean):,} papers'


WINDOW_TOKENS = {'inf': 'diInf', 'diinf': 'diInf', 'all': None, 'multi': None}


def windows_declared_by_folder_name(folder: Path) -> Optional[Set[str]]:
    """Which windows a mean-1D folder's NAME claims to hold, or None if it claims nothing.

    The convention (Junming, 2026-09-20) is to bake the specification into the directory name:

        data-intermediate/dscore-mean-1d/2026-09-15-algo1-di5+inf-30seeds-mean
                                         ^date     ^algo ^window ^seeds

    so that pointing a di2 run at an inf-only cache is visible in the command line rather than
    discovered three hundred parquet reads later. `all` or `multi` in the window slot means the
    folder is not restricted.
    """
    # Split on '-', '_' AND '+': the rebuild message this module prints recommends '+'-joined
    # window lists (di2+di5+diInf), so a parser that cannot read them would fail OPEN on exactly
    # the names it told the user to create — the guard would vanish with no error at all.
    normalized = folder.name.lower().replace('_', '-').replace('+', '-')
    parts = normalized.split('-')
    declared: Set[str] = set()
    unrestricted = False
    for part in parts:
        if part in WINDOW_TOKENS:
            if WINDOW_TOKENS[part] is None:
                unrestricted = True
            else:
                declared.add(WINDOW_TOKENS[part])
        elif part.startswith('di') and part[2:].isdigit():
            declared.add(f'di{int(part[2:])}')
    if unrestricted:
        return None
    return declared or None


def materialize_mean_1d(seed_folders: Sequence[Path], windows: Sequence[str],
                        out_folder: Path, cids: Sequence[str], cpus: int = 1) -> Path:
    # NOTE ON LOCATION: this is a reusable intermediate data product (per-paper mean 1D over all
    # seeds, one parquet per community), not a scratch file — building it is the single most
    # expensive step in the pipeline. It is therefore READ FROM data-intermediate/dscore-mean-1d/
    # so later runs and other analyses can reuse it instead of rebuilding. Those files got there by
    # a person moving them out of project/ after a run; this task does not write to
    # data-intermediate, and that move conferred no permission to. The trade-off of a shared
    # location is that it invites reuse across different --windows, which is why the per-community
    # worker verifies the cached columns instead of trusting that the file exists.
    #
    # Schema, provenance and the conditions under which the cache must be rebuilt:
    #     project/2026-09-20-dscore-mean-1d-README.md
    """Per-paper mean 1D over seeds, all windows at once, written once and reused by both passes.

    This is A1's estimator, and materializing it is what makes the rest cheap: without it every pass
    would re-read all thirty seed folders. Averaging is over the seeds that actually scored the paper
    (a nanmean), and the contributing seed count is written alongside, so a paper averaged over fewer
    seeds is visible rather than silently noisier than its neighbours.

    Communities are independent, so this is the one place worth parallelizing.
    """
    # A folder whose name declares its window must not be quietly extended with another one: the
    # naming convention exists to stop cross-window reuse, and silently adding a D_di2 column to
    # ...-inf-30seeds-mean would leave the directory name lying about its contents — a worse failure
    # than the one the convention prevents, because the name is what the next person will trust.
    declared = windows_declared_by_folder_name(out_folder)
    if declared is not None:
        extra = [w for w in windows if w not in declared]
        if extra:
            raise SystemExit(
                f'mean-1D folder {out_folder.name} declares window(s) {sorted(declared)} in its '
                f'name but this run needs {extra}. Refusing to extend it. Materialize into a '
                f'differently-named folder, e.g. '
                f'{out_folder.parent / ("<date>-algo1-" + "+".join(windows) + f"-{len(seed_folders)}seeds-mean")}')
    out_folder.mkdir(parents=True, exist_ok=True)
    cols = [window_column(w) for w in windows]
    tasks = [(cid, [str(f) for f in seed_folders], cols, str(out_folder)) for cid in cids]
    if cpus > 1:
        import multiprocessing
        with multiprocessing.Pool(cpus) as pool:
            for i, message in enumerate(pool.imap_unordered(_mean_1d_one_community, tasks), 1):
                if 'ERROR' in message or 'no seed' in message:
                    logger.warning(f'mean-1D {message}')
                elif i % 20 == 0:
                    logger.info(f'mean-1D {i}/{len(tasks)} communities ({message})')
    else:
        for i, task in enumerate(tasks, 1):
            message = _mean_1d_one_community(task)
            if 'ERROR' in message or 'no seed' in message:
                logger.warning(f'mean-1D {message}')
            elif i % 20 == 0:
                logger.info(f'mean-1D {i}/{len(tasks)} communities ({message})')
    written = len(list(out_folder.glob('dscore-community-*.parquet')))
    logger.info(f'mean-1D over {len(seed_folders)} seed folder(s): '
                f'{written}/{len(cids)} communities in {out_folder.name}')
    if written < len(cids):
        logger.error(f'mean-1D is INCOMPLETE ({written}/{len(cids)}); any AUC from this run would '
                     f'be computed on a partial corpus')
    return out_folder


# ===================================================================== per-window driver

def run_window(window: str, gt_data: Dict[str, Set[int]], gt_union: Set[int],
               nature_folder: Path, mean_folder: Optional[Path], builtin_paths: Dict[str, Path],
               meta_folder: Path, out_dir: Path, args,
               seed_folders: Sequence[Path] = ()) -> bool:
    cids = community_ids()
    window_only = window_cutoff_year(window, args.data_cutoff_year)
    cutoff = effective_pub_year_ceiling(window, args.data_cutoff_year, args.max_pub_year)
    require_builtin = bool(builtin_paths) and not args.no_builtin
    logger.info(f'=== {window} === pub_year <= {cutoff} '
                f'(window completeness: {window_only}; corpus ceiling: {args.max_pub_year}), '
                f'builtin {"in" if require_builtin else "NOT in"} the common sample')

    scorers = [Scorer('self-DI'), Scorer('1D', note='exact uniform 1D (Stage J)'),
               Scorer('1Dwc', note='exact weighted 1D (Stage J), weight = in-network in-degree'),
               Scorer('reference-count', note='A2 baseline'),
               Scorer('citation-count',
                      note='snapshot lifetime citations; NOT window-matched, inflated by paper age'),
               Scorer('windowed-citation-count',
                      note='N_F + N_B at this window; the window-matched citation baseline')]
    if require_builtin:
        scorers.append(Scorer('builtin-DI'))
    column_of = {'self-DI': 'self_DI', '1D': 'oneDu', '1Dwc': 'oneDwc', 'builtin-DI': 'builtin_DI',
                 'reference-count': 'reflen', 'citation-count': 'citation_count',
                 'windowed-citation-count': 'windowed_citations'}
    # A1 diagnostic: each Monte-Carlo draw scored on its own. The AUC of the per-paper MEAN is the
    # estimand the paper uses; the MEAN OF THE PER-SEED AUCs is a different quantity (the expected
    # discrimination of a single draw) and the two are not interchangeable. Emitting both on an
    # identical sample is what turns that from an assertion into a measurement.
    seed_scorer_names = []
    for folder in seed_folders:
        name = f'1D-seed-{seed_number_of(folder)}'
        seed_scorer_names.append(name)
        scorers.append(Scorer(name, emit_roc=False, note='A1 diagnostic: single draw'))
        column_of[name] = f'seed_{seed_number_of(folder)}'

    gt_union_arr = np.fromiter(sorted(gt_union), dtype=np.int64)
    per_benchmark_arr = {b: np.fromiter(sorted(ids), dtype=np.int64) for b, ids in gt_data.items()}

    # ---------------- pass 1: positives + the attrition ledger ----------------
    pos_scores: Dict[str, Dict[str, List[float]]] = {b: defaultdict(list) for b in gt_data}
    pos_rows: Dict[str, List[Dict[str, object]]] = {b: [] for b in gt_data}
    # Keyed on what the mask returns, not on ELIGIBILITY_REASONS: a criterion added to the mask
    # must never be able to kill the run just because this list was not updated with it.
    losses_total: Dict[str, int] = defaultdict(int)
    n_seen = n_eligible = 0
    n_communities = 0

    for cid in cids:
        frame = build_community_frame(cid, window, nature_folder, mean_folder, builtin_paths,
                                      meta_folder, args.require_domain, seed_folders)
        if frame is None or frame.empty:
            continue
        n_communities += 1
        ok, losses = eligibility_mask(frame, window, require_builtin, cutoff,
                                      args.min_reflen, args.min_citation, args.require_domain,
                                      args.min_pub_year, args.require_self_di)
        n_seen += len(frame)
        n_eligible += int(ok.sum())
        for reason, value in losses.items():
            losses_total[reason] += value

        idx = frame.index.to_numpy(dtype=np.int64)
        for benchmark, ids_arr in per_benchmark_arr.items():
            hit = np.isin(idx, ids_arr)
            if not hit.any():
                continue
            sub = frame.loc[hit]
            sub_ok = ok[hit]
            for scorer in scorers:
                values = sub[column_of[scorer.name]].to_numpy(dtype=np.float64)
                keep = sub_ok & ~np.isnan(values)
                pos_scores[benchmark][scorer.name].extend(values[keep].tolist())
            for position, paper_id in enumerate(sub.index.to_numpy(dtype=np.int64)):
                row: Dict[str, object] = {'paper_id': int(paper_id),
                                          'eligible': bool(sub_ok[position])}
                for scorer in scorers:
                    row[scorer.name] = float(sub[column_of[scorer.name]].to_numpy()[position])
                for field in ('reflen', 'citation_count', 'pub_year', 'teamsize'):
                    row[field] = float(sub[field].to_numpy()[position])
                pos_rows[benchmark].append(row)
        del frame

    if n_communities == 0:
        logger.error(f'{window}: no community parquets found under {nature_folder}; window skipped')
        return False
    if n_communities < len(cids):
        logger.warning(f'{window}: only {n_communities}/{len(cids)} communities present — the AUC '
                       f'would be computed on a partial corpus; window ABORTED')
        return False

    accumulators: Dict[str, Dict[str, StreamingAUC]] = {}
    for benchmark in gt_data:
        accumulators[benchmark] = {}
        for scorer in scorers:
            accumulators[benchmark][scorer.name] = StreamingAUC(
                np.asarray(pos_scores[benchmark][scorer.name], dtype=np.float64))
        n = accumulators[benchmark][scorers[0].name].n_pos
        logger.info(f'{window} {benchmark:22s} eligible positives: {n} / {len(gt_data[benchmark])}')

    # ---------------- pass 2: stream the negatives ----------------
    for cid in cids:
        frame = build_community_frame(cid, window, nature_folder, mean_folder, builtin_paths,
                                      meta_folder, args.require_domain, seed_folders)
        if frame is None or frame.empty:
            continue
        ok, _ = eligibility_mask(frame, window, require_builtin, cutoff,
                                 args.min_reflen, args.min_citation, args.require_domain,
                                 args.min_pub_year, args.require_self_di)
        idx = frame.index.to_numpy(dtype=np.int64)
        is_gt = np.isin(idx, gt_union_arr)
        negative = ok & ~is_gt
        if not negative.any():
            del frame
            continue
        sub = frame.loc[negative]
        for scorer in scorers:
            values = sub[column_of[scorer.name]].to_numpy(dtype=np.float64)
            # Eligibility already required a value for every metric in the comparison set, so a NaN
            # here would mean the negative sets differ between scorers — which is precisely what A4
            # exists to prevent. Report it rather than quietly dropping the row and reporting an AUC
            # over a slightly different corpus for one metric than for another.
            n_nan = int(np.isnan(values).sum())
            if n_nan:
                logger.error(f'c{cid} {window} {scorer.name}: {n_nan} eligible negatives have no '
                             f'value — the common-sample guarantee is broken for this scorer')
                values = values[~np.isnan(values)]
            for benchmark in gt_data:
                accumulators[benchmark][scorer.name].add_negatives(values)
        del frame, sub

    # ---------------- emit ----------------
    out_dir.mkdir(parents=True, exist_ok=True)
    auc_rows = []
    roc_frames = []
    for benchmark in gt_data:
        for scorer in scorers:
            acc = accumulators[benchmark][scorer.name]
            auc = acc.auc()
            drift = acc.consistency_error()
            if drift > 1e-9:
                logger.error(f'{window} {benchmark} {scorer.name}: Mann-Whitney AUC and the ROC '
                             f'disagree by {drift:.3g} — do not use this number')
            auc_rows.append({
                'window': window, 'dataset': benchmark, 'scorer': scorer.name, 'auc': auc,
                'n_pos_eligible': acc.n_pos, 'n_pos_in_benchmark': len(gt_data[benchmark]),
                'n_pos_dropped': len(gt_data[benchmark]) - acc.n_pos,
                'n_neg': acc.n_neg, 'common_sample': True,
                'auc_roc_consistency_error': drift, 'note': scorer.note})
            logger.info(f'{window} {benchmark:22s} {scorer.name:16s} AUC={auc:.6f} '
                        f'pos={acc.n_pos} neg={acc.n_neg:,}')
            if scorer.emit_roc and acc.n_pos and acc.n_neg:
                fpr, tpr = acc.roc()
                if fpr.size > MAX_ROC_POINTS:
                    keep = np.round(np.linspace(0, fpr.size - 1, MAX_ROC_POINTS)).astype(int)
                    fpr, tpr = fpr[keep], tpr[keep]
                roc_frames.append(pd.DataFrame({'window': window, 'dataset': benchmark,
                                                'scorer': scorer.name, 'fpr': fpr, 'tpr': tpr,
                                                'auc': auc}))

    if seed_scorer_names:
        for benchmark in gt_data:
            per_seed = [accumulators[benchmark][name].auc() for name in seed_scorer_names]
            per_seed = [v for v in per_seed if not np.isnan(v)]
            if not per_seed:
                continue
            mean_of_aucs = float(np.mean(per_seed))
            auc_of_mean = accumulators[benchmark]['1D'].auc()
            auc_rows.append({
                'window': window, 'dataset': benchmark, 'scorer': '1D-mean-of-seed-aucs',
                'auc': mean_of_aucs, 'n_pos_eligible': accumulators[benchmark]['1D'].n_pos,
                'n_pos_in_benchmark': len(gt_data[benchmark]),
                'n_pos_dropped': len(gt_data[benchmark]) - accumulators[benchmark]['1D'].n_pos,
                'n_neg': accumulators[benchmark]['1D'].n_neg, 'common_sample': True,
                'auc_roc_consistency_error': '',
                'note': f'A1 diagnostic: mean of {len(per_seed)} per-seed AUCs, NOT the estimand'})
            logger.info(f'{window} {benchmark:22s} A1: AUC of the mean = {auc_of_mean:.6f}, '
                        f'mean of {len(per_seed)} seed AUCs = {mean_of_aucs:.6f} '
                        f'(difference {auc_of_mean - mean_of_aucs:+.6f})')

    pd.DataFrame(auc_rows).to_csv(out_dir / 'stageH2-auc.csv', index=False)
    if roc_frames:
        pd.concat(roc_frames, ignore_index=True).to_csv(
            out_dir / 'stageH2-roc.csv.gz', index=False, compression='gzip')

    ledger = [{'window': window, 'stage': 'papers with a nature2019 row', 'n': n_seen}]
    ordered = list(ELIGIBILITY_REASONS) + [r for r in sorted(losses_total)
                                           if r not in ELIGIBILITY_REASONS]
    for reason in ordered:
        ledger.append({'window': window, 'stage': f'removed by {reason} (not a partition)',
                       'n': int(losses_total.get(reason, 0))})
    ledger.append({'window': window, 'stage': 'eligible (common sample)', 'n': n_eligible})
    for benchmark in gt_data:
        acc = accumulators[benchmark][scorers[0].name]
        ledger += [
            {'window': window, 'stage': f'{benchmark}: ids in benchmark', 'n': len(gt_data[benchmark])},
            {'window': window, 'stage': f'{benchmark}: eligible positives', 'n': acc.n_pos},
            {'window': window, 'stage': f'{benchmark}: negatives', 'n': acc.n_neg},
        ]
    pd.DataFrame(ledger).to_csv(out_dir / 'stageH2-sample-ledger.csv', index=False)

    for benchmark, rows in pos_rows.items():
        if rows:
            pd.DataFrame(rows).to_csv(out_dir / f'stageH2-positives-{benchmark}.csv', index=False)
    return True


# ===================================================================== main

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--windows', default=','.join(ALL_WINDOWS))
    parser.add_argument('--out-base', type=Path, default=DEFAULT_OUT_BASE)
    parser.add_argument('--date', default=TODAY)
    parser.add_argument('--dscore-base', type=Path, default=DSCORE_BASE)
    parser.add_argument('--ground-truth-dir', type=Path, default=DEFAULT_GT_DIR,
                        help='A0-repaired benchmarks (six CSVs with an openalex_id column)')
    parser.add_argument('--builtin-folder', type=Path, default=BUILTIN_FOLDER)
    parser.add_argument('--paper-meta-folder', type=Path, default=PAPER_META_FOLDER)
    parser.add_argument('--exact-1d-folder', type=Path, required=True,
                        help='Stage J output: data-intermediate/dscore-exact-1D/<date>/')
    parser.add_argument('--mean-1d-folder', type=Path, default=None,
                        help='where the per-paper mean 1D lives. This is a reusable data product, '
                             'not scratch: point it at data-intermediate/dscore-mean-1d/ so runs '
                             'share it (the .sh does). Defaults to a folder under --out-base, '
                             'which is the throwaway behaviour.')
    parser.add_argument('--data-cutoff-year', type=int, default=DATA_CUTOFF_YEAR)
    parser.add_argument('--require-self-di', action='store_true', default=False,
                        help='also require our own nature2019 DI to be present. Off by default: '
                             'DI in the paper is the SciSciNet published score, and gating on a '
                             'score we only report would shrink the sample for nothing.')
    parser.add_argument('--min-pub-year', type=int, default=-1 if MIN_PUB_YEAR is None else MIN_PUB_YEAR,
                        help='Earliest publication year, matching Stage F so that R8 and R9 share '
                             'one corpus (default 1950). Pass -1 to disable.')
    parser.add_argument('--max-pub-year', type=int, default=MAX_PUB_YEAR,
                        help='Corpus-wide latest publication year, applied at EVERY window on top '
                             'of window completeness (2026-09-19 ruling: 2019). Pass -1 to disable, '
                             'which restores the pre-ruling behaviour of leaving diInf uncapped.')
    parser.add_argument('--min-reflen', type=int, default=MIN_REFLEN)
    parser.add_argument('--min-citation', type=int, default=MIN_CITATION_COUNT)
    # 2026-09-20 ruling: do not drop positives for a missing domain. Applied SYMMETRICALLY to
    # negatives as well — a rule that filtered negatives but not positives would draw the two from
    # different populations, which is precisely what A4 exists to prevent. Its only positive-side
    # casualty was one 1937 Nobel paper; on negatives it removed 878,379.
    parser.add_argument('--require-domain', action='store_true', default=False)
    parser.add_argument('--no-require-domain', dest='require_domain', action='store_false')
    parser.add_argument('--no-builtin', action='store_true',
                        help='exclude the SciSciNet built-in score from the comparison AND from '
                             'the eligibility intersection (widens the common sample)')
    parser.add_argument('--with-seed-aucs', action='store_true',
                        help='also score each 1D draw separately and report the mean of the '
                             'per-seed AUCs beside the AUC of the per-paper mean (A1 diagnostic). '
                             'Costs ~30 extra parquet reads per community per pass.')
    parser.add_argument('--keep-mean-1d', action='store_true', default=True,
                        help='keep the materialized mean-1D parquets (default: on — it is a shared '
                             'data product under data-intermediate/, not scratch)')
    parser.add_argument('--delete-mean-1d', dest='keep_mean_1d', action='store_false',
                        help='delete the mean-1D folder when the run finishes. Only sensible when '
                             'it was materialized into a private throwaway directory.')
    parser.add_argument('--cpus', type=int, default=1,
                        help='processes for materializing the mean-1D (communities are independent; '
                             'this is the only heavy step, ~30 seed parquets per community)')
    parser.add_argument('--expect-seeds', type=int, default=30,
                        help='how many distinct 1D seeds the mean should average (default 30, the '
                             'number the SI convergence section documents). A mismatch is logged as '
                             'an ERROR rather than silently averaging a different number of draws; '
                             'set to 0 to disable the check.')
    parser.add_argument('--allow-partial', action='store_true',
                        help='include Stage E runs that are not fully consolidated. Off by default: '
                             'a partial run contributes a partial corpus to one seed and nothing '
                             'downstream would reveal it.')
    args = parser.parse_args()

    if args.min_pub_year is not None and args.min_pub_year < 0:
        args.min_pub_year = None
        logger.info('--min-pub-year disabled (the 2026-09-20 ruling): no publication-year floor. '
                    'Stage F was re-run without one on 2026-09-20, so R8 and R9 still share a '
                    'corpus; SciSciNet builtin covers the pre-1950 era at 97.1%, better than its '
                    '86.4% overall, so requiring builtin does not quietly reinstate a floor.')
    if args.max_pub_year is not None and args.max_pub_year < 0:
        args.max_pub_year = None
        logger.warning('--max-pub-year disabled: diInf will be uncapped, which reinstates the '
                       'decade-composition problem the 2026-09-19 ruling removed')
    windows = [w.strip() for w in args.windows.split(',') if w.strip()]
    gt_data, gt_union, _ = load_benchmarks(args.ground_truth_dir)
    if len(gt_data) != len(BENCHMARKS):
        logger.error(f'expected {len(BENCHMARKS)} benchmarks, resolved {len(gt_data)}')
        raise SystemExit(2)

    # nature2019 has no seed; take the newest COMPLETE run rather than simply the newest, so an
    # unfinished re-run cannot shadow the finished one it was meant to replace.
    nature_folder = None
    for folder in reversed(discover_run_folders(args.dscore_base, 'nature2019')):
        complete, detail = is_run_complete(folder)
        if complete or args.allow_partial:
            nature_folder = folder
            logger.info(f'nature2019: {folder.name} ({detail})')
            break
        logger.warning(f'{folder.name}: INCOMPLETE ({detail}) — skipped')
    if nature_folder is None:
        raise SystemExit(f'no complete di-multi-nature2019-* under {args.dscore_base} '
                         f'(pass --allow-partial to override)')

    cids = community_ids()
    mean_folder = args.exact_1d_folder
    n_done = len(list(mean_folder.glob('dscore-community-*.done')))
    if n_done != len(cids) and not args.allow_partial:
        raise SystemExit(f'exact 1D folder {mean_folder} has {n_done}/{len(cids)} communities')
    logger.info(f'1D: EXACT uniform (oneD) and weighted (oneDw) from {mean_folder} ({n_done} communities)')
    seed_folders = ()
    builtin_paths = {} if args.no_builtin else resolve_builtin_paths(args.builtin_folder, cids)

    failed = []
    for window in windows:
        out_dir = args.out_base / f'{args.date}-{window}'
        if not run_window(window, gt_data, gt_union, nature_folder, mean_folder, builtin_paths,
                          args.paper_meta_folder, out_dir, args,
                          seed_folders=seed_folders if args.with_seed_aucs else ()):
            failed.append(window)

    if failed:
        logger.error(f'failed windows: {failed}')
    raise SystemExit(1 if failed else 0)


if __name__ == '__main__':
    # Logs are task artifacts and belong beside the other outputs, not in experiment/: that
    # directory is read-only in the analysis container, so writing there aborts the run at startup
    # before a single parquet is read. Override with DEFENDING_LOG_DIR if you want them elsewhere.
    _work = Path(os.environ.get('DEFENDING_LOG_DIR', HERE / f'{TODAY}-logs'))
    _work.mkdir(parents=True, exist_ok=True)
    logger = prepare_logger(program_name='stageH2', log_file=_work / 'stageH2.log')
    main()
