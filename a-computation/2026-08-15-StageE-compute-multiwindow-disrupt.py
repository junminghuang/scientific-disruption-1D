#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 2026-06-26-StageE-compute-multiwindow-disrupt.py
"""
Stage E of the SciSciNet migration. Adapted from the `nature2019` path of
2026-01-29-compute-network-based-disrupt.py, with the focal-relative son-year window
applied as a per-nonzero mask, emitting all windows (DI2/DI5/DI10/DI20/DI30/DI∞) in a single pass.

Design (full detail: project/2026-06-26-window-mask-design.md)
--------------------------------------------------------------------
A citing paper s (son) counts toward focal f for window W iff pub_year(s) - pub_year(f) <= W.
The cap applies to the whole son cone of f (both son→focal and son→father co-citation);
the focal's own reference list (focal→father, R_I) is never masked. W = +inf reproduces
the all-time DI∞ used to cross-validate against SciSciNet's `disruption`.

The compute unit is one (community i, batch I) of focal papers whose pub_year values
differ. The window cannot be a son-axis column filter; instead, for each |I| x n_l son-cone
matrix we work on its COO and threshold each nonzero by
    delta = son_year[col] - focal_year[row] <= W .
Because focal_year[row] carries each focal's own year, every row is effectively masked by
its own cutoff. delta is computed once per nonzero and reused across all windows.

Only `nature2019` is implemented (the null-model algorithms are out of scope for the
windowing migration). The expensive work — building V_l via the sparse matmul — is
unchanged and runs once per son community; the per-window cost is a few extra bincounts.
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import random
import time
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, csc_matrix, load_npz

from utils import *  # ROOT, PAPERID_TYPE, LOCALID_TYPE, NUM_COMMUNITIES, paths, prepare_logger, ...

PUB_YEAR_FOLDER      = CITATION_NETWORK_FOLDER / 'pub-year'
COMMUNITY_SIZES_FILE = CITATION_NETWORK_FOLDER / 'community_sizes.json'
# shuffledDI (shuffled null) reads its matrices from a sibling of the real network: one replica per subdir.
SHUFFLED_MATRICES_BASE = CITATION_NETWORK_FOLDER.parent / 'citation-network-shuffled'
PUB_YEAR_SENTINEL    = np.int16(-32768)

# A .busy flag older than this can only be a leftover from a dead/timed-out instance — never
# a live worker. Reclaiming such flags lets many concurrent instances (each a small 1-4 core
# job) self-heal after timeouts WITHOUT a global wipe that would stomp another instance's live
# flag. Threshold must stay a few× the max batch time: SciSciNet batches take ~30-45 min, but
# OpenAlex nature2019 batches average ~108 min (measured 2026-07-17) with a tail beyond 2 h —
# the old 7200 s (2 h) threshold would "reclaim" those still-live batches and double-compute
# them (idempotent, so correct, but wasteful), hence raised to 4 h.
STALE_BUSY_SECONDS = 14400  # 4 hours

# Per-(l, k) memory is logged only for the heavy steps. The R_Ik @ C_lk_T co-citation product is
# the OOM hotspot (it densifies for some k in the local_id 350k-450k band), so a step whose R_Ik
# or resulting V_kl has at least this many nonzeros gets a [mem] line pinning the (l, k) that spiked.
# Steps below the threshold are silent to avoid ~10k log lines per batch (100 l x 100 k).
LARGE_STEP_NNZ = 5_000_000


def busy_is_fresh(busy_flag: Path) -> bool:
    """True if a .busy flag exists and is younger than STALE_BUSY_SECONDS (a live claim)."""
    try:
        return (time.time() - busy_flag.stat().st_mtime) <= STALE_BUSY_SECONDS
    except FileNotFoundError:
        return False


def claim_busy(busy_flag: Path) -> bool:
    """Atomically claim a batch via its .busy flag. Return True iff claimed.

    Respects a live flag (another instance is computing the batch) but reclaims a stale one
    (older than STALE_BUSY_SECONDS, i.e. orphaned by a SIGKILLed job whose cleanup never ran).
    The tiny unlink→re-touch race is acceptable: writing a batch's parquet is idempotent, so a
    double-compute at worst wastes one batch of work.
    """
    try:
        busy_flag.touch(exist_ok=False)
        return True
    except FileExistsError:
        if busy_is_fresh(busy_flag):
            return False
        busy_flag.unlink(missing_ok=True)
        try:
            busy_flag.touch(exist_ok=False)
            return True
        except FileExistsError:
            return False


def load_community_sizes() -> List[int]:
    """Read COMMUNITY_SIZES written by Stage A (avoids a manual utils.py paste)."""
    with open(COMMUNITY_SIZES_FILE) as sizes_file:
        return json.load(sizes_file)


def window_label(window: float) -> str:
    """Map a window value to a column-name suffix: 2 -> 'di2', inf -> 'diInf'."""
    return 'diInf' if not np.isfinite(window) else f'di{int(window)}'


def load_pub_year(community_id: int) -> np.ndarray:
    """Load the int16 pub-year array for one community (indexed by local_id)."""
    return np.load(PUB_YEAR_FOLDER / f'pub-year-{community_id:02d}.npy')


def windowed_rowcounts(
    son_cone_matrix,                 # |I| x n_l sparse bool: rows=focal, cols=son
    focal_year_vec: np.ndarray,      # |I|, int; focal_year_vec[row] = focal's pub_year
    son_year_l: np.ndarray,          # n_l, int16; son_year_l[col] = son's pub_year
    windows: List[float],
) -> Dict[float, np.ndarray]:
    """Per-window count of eligible sons for each focal (row sum under the son-year mask).

    For each nonzero (row, col): delta = son_year_l[col] - focal_year_vec[row].
    Window W keeps a nonzero iff delta <= W (and, for finite W, the son has a known year).
    W = +inf keeps every nonzero, reproducing the unmasked all-time row sum (DI∞).

    Returns {W: int64 array of length |I|}.
    """
    num_focal = son_cone_matrix.shape[0]
    coo = son_cone_matrix.tocoo()
    son_year = son_year_l[coo.col].astype(np.int32)
    delta = son_year - focal_year_vec[coo.row].astype(np.int32)   # one delta per nonzero, reused
    son_has_year = son_year != PUB_YEAR_SENTINEL
    counts = {}
    for window in windows:
        if np.isfinite(window):
            keep = son_has_year & (delta <= window)
        else:
            keep = np.ones(coo.nnz, dtype=bool)                   # DI∞: every son, matches unmasked sum
        counts[window] = np.bincount(coo.row[keep], minlength=num_focal).astype(np.int64)
    return counts


# =============================================================================
# Reference-deletion algorithms (algo1 / algo4) — ported verbatim from
# code/2026-01-29-compute-network-based-disrupt.py. They modify ONLY R_I
# (focal->father); the son cone (C_lI_T -> ita) and the window mask are unchanged,
# so algorithm and window compose. nature2019 skips all of this.
# =============================================================================

ALGO4_TRANSITION_CSV_DEFAULT = ROOT / 'data-intermediate-sciscinet' / 'teamsize-reflen' / 'algorithm4-reflen-transition.csv'


class TransitionSampler:
    """Load the algo4 reflen-transition matrix and sample a target reflen bin.

    The transition matrix is a DETERMINISTIC CONSTANT (built once from the SciSciNet reflen
    distribution by the Component-1 script); every replicate shares it. Randomness enters only
    here, at sample time, via `rng`. Call `initialize()` once in main before forking workers.
    """
    _transition_by_team = None

    @classmethod
    def initialize(cls, transition_csv: Path = ALGO4_TRANSITION_CSV_DEFAULT) -> None:
        team_transition = pd.read_csv(transition_csv)
        assert all(c in team_transition.columns for c in
                   ["teamsize_group", "source_reflen_bin", "target_reflen_bin", "conditional_prob"])
        cls._transition_by_team = {}
        for teamsize, transition in team_transition.groupby("teamsize_group"):
            transition = transition.pivot(index="source_reflen_bin", columns="target_reflen_bin",
                                          values="conditional_prob").fillna(0.0)
            transition.index = transition.index.astype(str)
            transition.columns = transition.columns.astype(str)
            row_sums = transition.sum(axis=1)
            transition = transition.div(row_sums.replace(0, 1), axis=0)   # renormalize rows to 1
            cls._transition_by_team[str(teamsize)] = transition

    @classmethod
    def sample_target_bin(cls, team_group: str, source_bin: str, rng: np.random.Generator) -> str:
        """team_group '1' is the baseline (no deletion -> source bin unchanged)."""
        if cls._transition_by_team is None:
            cls.initialize()
        if team_group == "1":
            return source_bin
        if team_group not in cls._transition_by_team:
            raise KeyError(f"teamsize_group not in transition: {team_group}")
        transition = cls._transition_by_team[team_group]
        if source_bin not in transition.index:
            return source_bin
        conditional_prob = transition.loc[source_bin].values
        if not np.isfinite(conditional_prob).all() or conditional_prob.sum() <= 0:
            return source_bin
        return str(rng.choice(transition.columns.values, p=conditional_prob))


def sequential_hypergeom_split(row_nnz_by_k: np.ndarray, keep_total: np.ndarray,
                               rng: np.random.Generator) -> np.ndarray:
    """Split each ego's keep_total across the K reference-community shards via sequential
    hypergeometric draws, so the kept set is equivalent to uniform sampling from the ego's
    global reference set. Returns keep_by_k of shape (K, n_egos). Verbatim from 2026-01-29."""
    K, n = row_nnz_by_k.shape
    keep_by_k = np.zeros((K, n), dtype=np.int32)
    remaining_total = keep_total.astype(np.int64).copy()
    remaining_pop = row_nnz_by_k.sum(axis=0).astype(np.int64)
    for k in range(K):
        Nk = row_nnz_by_k[k].astype(np.int64)
        if k == K - 1:
            keep_by_k[k] = remaining_total.astype(np.int32)
            break
        good = (remaining_total > 0) & (remaining_pop > 0) & (Nk > 0)
        if not np.any(good):
            remaining_pop -= Nk
            continue
        out = np.zeros(n, dtype=np.int64)
        for j in np.flatnonzero(good):
            N = int(remaining_pop[j]); Ksucc = int(Nk[j]); m = int(remaining_total[j])
            if m <= 0 or N <= 0 or Ksucc <= 0:
                out[j] = 0
            else:
                out[j] = rng.hypergeometric(Ksucc, N - Ksucc, min(m, N))
        keep_by_k[k] = out.astype(np.int32)
        remaining_total -= out
        remaining_pop -= Nk
    return keep_by_k


def thin_csr_rows_uniform(A: csr_matrix, keep_per_row: np.ndarray,
                          rng: np.random.Generator) -> csr_matrix:
    """For each CSR row, keep exactly keep_per_row[i] non-zeros uniformly at random. Verbatim."""
    A = A.tocsr()
    indptr, indices, data = A.indptr, A.indices, A.data
    n_rows = A.shape[0]
    new_indptr = np.zeros(n_rows + 1, dtype=np.int64)
    kept_indices_list, kept_data_list = [], []
    for i in range(n_rows):
        start, end = indptr[i], indptr[i + 1]
        nnz = end - start
        k = int(keep_per_row[i])
        if k <= 0 or nnz <= 0:
            new_indptr[i + 1] = new_indptr[i]
            continue
        if k >= nnz:
            kept_idx, kept_dat = indices[start:end], data[start:end]
        else:
            pick = rng.choice(nnz, size=k, replace=False); pick.sort()
            kept_idx, kept_dat = indices[start:end][pick], data[start:end][pick]
        kept_indices_list.append(kept_idx); kept_data_list.append(kept_dat)
        new_indptr[i + 1] = new_indptr[i] + len(kept_idx)
    if kept_indices_list:
        new_indices = np.concatenate(kept_indices_list); new_data = np.concatenate(kept_data_list)
    else:
        new_indices = np.array([], dtype=indices.dtype); new_data = np.array([], dtype=data.dtype)
    return csr_matrix((new_data, new_indices, new_indptr), shape=A.shape)


def apply_reference_deletion(algorithm: str, paper_meta: pd.DataFrame, ego_local_ids: np.ndarray,
                             focal_year_vec: np.ndarray, R_I: list, row_nnz_by_k: np.ndarray,
                             network_outdegree: np.ndarray, rng: np.random.Generator, logger):
    """Thin R_I per algo1/algo4 and return the (possibly re-filtered) batch state + diagnostics.

    algo1: keep_total = (network_outdegree > 0)  (one ref per ego with any refs).
    algo4: target_reflen from the transition sampler; keep_total = min(outdegree, target_reflen);
           tail bin '50+' = no deletion; egos with network_outdegree==0 are dropped (faithful to
           2026-01-29; a no-op in SciSciNet where reflen == network_outdegree > 0 by construction).

    `network_outdegree` is returned UNCHANGED (the original full article-only focal->father count);
    the output `reflen`/`network_outdegree` columns are always this full count, never the thinned
    keep_total. Returns (paper_meta, ego_local_ids, focal_year_vec, R_I, network_outdegree, diagnostics).
    """
    diagnostics = {}
    if algorithm == 'algo1':
        keep_total = (network_outdegree > 0).astype(np.int64)
    elif algorithm == 'algo4':
        # Drop egos with zero recomputed out-degree FIRST, BEFORE sampling targets — faithful to
        # 2026-01-29 (the drop precedes target sampling, so the per-ego RNG draws happen only on
        # survivors). A no-op in SciSciNet where reflen == network_outdegree > 0 after prepare_focal_meta.
        keep_mask = network_outdegree > 0
        if not keep_mask.all():
            logger.warning(f"algo4: dropping {int((~keep_mask).sum()):,}/{len(keep_mask):,} egos with network_outdegree==0")
            paper_meta = paper_meta.loc[keep_mask]
            ego_local_ids = ego_local_ids[keep_mask]
            focal_year_vec = focal_year_vec[keep_mask]
            R_I = [R_Ik[keep_mask, :] for R_Ik in R_I]
            row_nnz_by_k = row_nnz_by_k[:, keep_mask]
            network_outdegree = network_outdegree[keep_mask]
        teamsize_group = paper_meta['teamsize'].map(TEAMSIZE.teamsize2bin).astype(str).to_numpy()
        source_reflen_bin = paper_meta['reflen'].map(ALGORITHMIC_REFLEN.reflen2bin).astype(str).to_numpy()
        target_reflen_bin = np.array(
            [TransitionSampler.sample_target_bin(tg, sb, rng)
             for tg, sb in zip(teamsize_group, source_reflen_bin)], dtype=object)
        target_reflen = np.array(
            [int(network_outdegree[idx]) if tb == ALGORITHMIC_REFLEN.TAIL_BIN
             else int(ALGORITHMIC_REFLEN.bin2reflen(tb))
             for idx, tb in enumerate(target_reflen_bin)], dtype=np.int64)
        keep_total = np.minimum(network_outdegree, target_reflen).astype(np.int64)
        # meta_mismatch / note kept for exact OpenAlex output parity. In SciSciNet reflen ==
        # network_outdegree by construction, so meta_mismatch is normally all-False; note is ''
        # for every surviving ego (dropped-deg==0 egos were already removed above).
        diagnostics = {'teamsize_group': teamsize_group, 'source_reflen_bin': source_reflen_bin,
                       'target_reflen_bin': target_reflen_bin.astype(str), 'target_reflen': target_reflen,
                       'meta_mismatch': paper_meta['reflen'].to_numpy() != network_outdegree,
                       'note': np.full(len(network_outdegree), '', dtype=object)}
    else:
        raise ValueError(f"unknown reference-deletion algorithm: {algorithm}")

    keep_by_k = sequential_hypergeom_split(row_nnz_by_k, keep_total, rng)
    R_I = [thin_csr_rows_uniform(R_I[k], keep_by_k[k], rng) for k in range(NUM_COMMUNITIES)]
    diagnostics['keep_total'] = keep_total
    diagnostics['deleted_refs'] = (network_outdegree - keep_total).astype(np.int64)
    return paper_meta, ego_local_ids, focal_year_vec, R_I, network_outdegree, diagnostics


def prepare_focal_meta(logger, ego_community_i: int, ego_local_ids: np.ndarray,
                       paper_meta_folder: Path) -> pd.DataFrame:
    """Load paper-meta for the batch and keep focals with teamsize>=1, reflen>=1, valid pub_year.

    Returns a frame indexed by local_id (in matrix-row order) with columns
    paper_id, teamsize, reflen, citation_count, pub_year.
    """
    paper_meta = pd.read_parquet(paper_meta_folder / f"paper-meta-{ego_community_i:02d}.parquet")
    paper_meta = paper_meta.reset_index(drop=False).set_index('local_id')
    paper_meta.index = paper_meta.index.astype(LOCALID_TYPE)
    paper_meta = paper_meta.loc[paper_meta.index.intersection(ego_local_ids)]
    # Focal must have a real reference list and a team. pub_year is NOT required here:
    # focals lacking a year still receive DI∞ (their finite windows are set to NaN in
    # finalize, since a finite son cone cannot be defined without the focal's year).
    paper_meta = paper_meta[(paper_meta['reflen'] > 0) & (paper_meta['teamsize'] >= 1)]
    paper_meta['paper_id'] = paper_meta['paper_id'].astype(PAPERID_TYPE)
    return paper_meta[['paper_id', 'teamsize', 'reflen', 'citation_count', 'pub_year']]


def compute_multiwindow_disrupt(
    logger,
    ego_community_i: int,
    ego_local_ids: np.ndarray,
    windows: List[float],
    citation_matrices_folder: Path = CITATION_NETWORK_FOLDER,
    paper_meta_folder: Path = PAPER_META_FOLDER,
    algorithm: str = 'nature2019',
    replicate_seed: int = 0,
) -> pd.DataFrame | None:
    """Compute D / ita / tau / kappa per window for one (community, batch). Returns a frame
    indexed by paper_id with per-window columns, or None if the batch is empty.

    algorithm: 'nature2019' (no modification), 'algo1' (keep 1 ref/ego), or 'algo4' (resample
    reflen via the transition matrix). algo1/algo4 thin R_I BEFORE V_l is built; the son cone
    (C_lI_T -> ita) and the window mask are unchanged. replicate_seed seeds the per-batch RNG."""
    header = f'compute_multiwindow_disrupt({ego_community_i=}, |I|<= {len(ego_local_ids):,}, {algorithm=})'
    log_mem(logger, note=f'{header} starts')

    batch_start = int(ego_local_ids[0])   # captured for the RNG seed; ego_local_ids is reassigned below

    paper_meta = prepare_focal_meta(logger, ego_community_i, ego_local_ids, paper_meta_folder)
    if len(paper_meta) == 0:
        return None
    ego_local_ids = paper_meta.index.to_numpy(dtype=LOCALID_TYPE)
    focal_year_vec = paper_meta['pub_year'].to_numpy(dtype=np.int32)   # aligned to matrix rows
    num_focal = len(ego_local_ids)

    # ---- R_I (ego→father), NEVER masked. R_I[k] = C_ik[I, :] ----
    R_I: list[csr_matrix] = [None] * NUM_COMMUNITIES
    row_nnz_by_k = np.zeros((NUM_COMMUNITIES, num_focal), dtype=np.int64)   # per-k ref count per ego (for thinning split)
    for community_k in range(NUM_COMMUNITIES):
        C_ik = load_npz(citation_matrix_shard_path(ego_community_i, community_k, 'csr', citation_matrices_folder)).tocsr(copy=False)
        R_I[community_k] = C_ik[ego_local_ids, :]
        row_nnz_by_k[community_k] = np.diff(R_I[community_k].indptr)
        del C_ik
    network_outdegree = row_nnz_by_k.sum(axis=0)   # total focal->father out-degree = the full article-only reflen

    # ---- algo1 / algo4: thin R_I (focal->father) before V_l is built; son cone stays unchanged ----
    algo_diagnostics = {}
    if algorithm not in ('nature2019', 'shuffledDI'):
        seed = int(replicate_seed + ego_community_i * 1_000_003 + batch_start * 97)   # exactly the OpenAlex formula
        rng = np.random.default_rng(seed)
        (paper_meta, ego_local_ids, focal_year_vec, R_I, network_outdegree,
         algo_diagnostics) = apply_reference_deletion(
            algorithm, paper_meta, ego_local_ids, focal_year_vec, R_I,
            row_nnz_by_k, network_outdegree, rng, logger)
        num_focal = len(ego_local_ids)
        if num_focal == 0:
            return None

    # ---- per-window accumulators (each a length-|I| int64 vector) ----
    ita_plus_tau = {window: np.zeros(num_focal, dtype=np.int64) for window in windows}
    kappa_plus_tau = {window: np.zeros(num_focal, dtype=np.int64) for window in windows}
    tau = {window: np.zeros(num_focal, dtype=np.int64) for window in windows}

    # ---- loop over son communities l ----
    for community_l in range(NUM_COMMUNITIES):
        log_mem(logger, note=f'{header} citer community l={community_l}')
        son_year_l = load_pub_year(community_l)

        # son→focal: C_lI_T = (C_li[:, I])ᵀ, shape |I| x n_l (focal × son)
        C_li: csc_matrix = load_npz(citation_matrix_shard_path(community_l, ego_community_i, 'csc', citation_matrices_folder))
        C_lI_T: csr_matrix = C_li[:, ego_local_ids].transpose().tocsr(copy=False)
        del C_li

        # son→father co-citation: V_l = ⋃_k binarize(R_Ik @ C_lk_T), shape |I| x n_l
        V_l = csr_matrix((num_focal, len(son_year_l)), dtype=bool)
        for community_k in range(NUM_COMMUNITIES):
            R_Ik = R_I[community_k]
            if R_Ik.nnz == 0:
                continue
            C_lk_T = load_npz(citation_matrix_shard_path(community_l, community_k, 'T-csc', citation_matrices_folder))
            if C_lk_T.nnz == 0:
                continue
            V_kl = R_Ik @ C_lk_T
            if V_kl.nnz == 0:
                del V_kl
                continue
            V_kl.data[:] = 1
            V_kl = V_kl.astype(bool, copy=False)
            # Log only the heavy steps so an OOM can be traced to the exact (l, k) that spiked.
            if V_kl.nnz >= LARGE_STEP_NNZ or R_Ik.nnz >= LARGE_STEP_NNZ:
                log_mem(logger, f'{header} l={community_l} k={community_k}: '
                                f'R_Ik.nnz={R_Ik.nnz:,}, V_kl.nnz={V_kl.nnz:,}', V_l, V_kl)
            V_l = V_l.maximum(V_kl).astype(bool, copy=False)
            del V_kl
        gc.collect()

        # Remove self-as-co-citer leakage when l == i (a focal co-cites with itself otherwise).
        if community_l == ego_community_i and V_l.nnz > 0:
            V_l[np.arange(num_focal), ego_local_ids] = 0
            V_l.eliminate_zeros()

        # V_l is now final for this l — log its size/density (mirrors 2026-01-29 L621).
        if V_l.nnz > 0:
            V_l_mem = (V_l.data.nbytes + V_l.indices.nbytes + V_l.indptr.nbytes) / 1024 / 1024
            log_mem(logger, f'{header} l={community_l}: V_l.shape=({V_l.shape[0]:,}, '
                            f'{V_l.shape[1]:,}), V_l.nnz={V_l.nnz:,}, V_l mem={V_l_mem:.0f} MB',
                    V_l, C_lI_T)

        # ---- the only new bit: apply the son-year mask per window via COO bincounts ----
        if C_lI_T.nnz > 0:
            son_focal_counts = windowed_rowcounts(C_lI_T, focal_year_vec, son_year_l, windows)
            for window in windows:
                ita_plus_tau[window] += son_focal_counts[window]
        if V_l.nnz > 0:
            cocite_counts = windowed_rowcounts(V_l, focal_year_vec, son_year_l, windows)
            tau_matrix = V_l.multiply(C_lI_T)          # co-cite AND cite-focal
            tau_counts = windowed_rowcounts(tau_matrix, focal_year_vec, son_year_l, windows)
            for window in windows:
                kappa_plus_tau[window] += cocite_counts[window]
                tau[window] += tau_counts[window]
            del tau_matrix

        del C_lI_T, V_l, son_year_l
        gc.collect()
    log_mem(logger, note=f'{header} wrap up')
    del R_I

    # ---- finalize per window ----
    result = paper_meta.copy()
    result['network_outdegree'] = network_outdegree
    focal_has_year = focal_year_vec > 0   # focals lacking a year get DI∞ but NaN finite windows
    for window in windows:
        suffix = window_label(window)
        ita = ita_plus_tau[window] - tau[window]
        tau_w = tau[window]
        kappa = kappa_plus_tau[window] - tau_w
        denom = ita + tau_w + kappa
        # ISOLATED FOCALS (denom == 0): no son cites the focal AND no son co-cites its references
        # within this window, so ita = tau = kappa = 0 and D = 0/0 is UNDEFINED — for nature2019
        # and for every variant alike. Emitting 0.0 here (the behaviour up to 2026-08-09) silently
        # counted these papers as "perfectly neutral", pulling every group mean toward zero and
        # inflating every group count. The effect is largest at the short windows, where most
        # focals have no son yet. NaN drops them from Stage F's per-column count()/sum() and from
        # the global D distribution behind D_percentile.
        # ita/tau/kappa are NOT touched: a count of zero sons is a well-defined measurement, it
        # is only their ratio that fails to exist. So a group's N means cover every focal while
        # its D mean covers only the non-isolated ones.
        # See README > Conventions > Isolated papers: D is undefined, never zero.
        with np.errstate(invalid='ignore', divide='ignore'):
            d_score = (ita - tau_w) / denom          # 0/0 -> NaN exactly on the isolated focals
        if np.isfinite(window):
            # A finite son cone is undefined for a focal with no year → NaN (promotes to float).
            ita = np.where(focal_has_year, ita, np.nan)
            tau_w = np.where(focal_has_year, tau_w, np.nan)
            kappa = np.where(focal_has_year, kappa, np.nan)
            d_score = np.where(focal_has_year, d_score, np.nan)
        result[f'ita_{suffix}'] = ita
        result[f'tau_{suffix}'] = tau_w
        result[f'kappa_{suffix}'] = kappa
        result[f'D_{suffix}'] = d_score

    # algo1/algo4 diagnostic columns (OpenAlex-format parity); empty dict for nature2019.
    for diag_col, diag_values in algo_diagnostics.items():
        result[diag_col] = diag_values

    result = result.reset_index(drop=False).set_index('paper_id')
    result.index = result.index.astype(PAPERID_TYPE)
    return result


# =============================================================================
# Worker + scheduler (busy/done checkpointing, mirrors 2026-01-29)
# =============================================================================

def _run_batch_task(args_tuple) -> tuple[str, str]:
    (ego_community_i, batch_start, batch_end, windows,
     citation_matrices_folder, paper_meta_folder, dscore_folder, work_folder,
     algorithm, replicate_seed) = args_tuple
    batch_tag = f"dscore-community-{ego_community_i}-batch-{batch_start:,}-{batch_end:,}"
    busy = dscore_folder / f"{batch_tag}.busy"
    done = dscore_folder / f"{batch_tag}.done"
    # If Stage F already consolidated this community (community-level .done present), the per-batch
    # shards/.done were deleted — do NOT recompute the community.
    if (dscore_folder / f"dscore-community-{ego_community_i}.done").exists():
        return batch_tag, "skipped (community consolidated)"
    if done.exists():
        return batch_tag, "skipped (done)"
    if not claim_busy(busy):
        return batch_tag, "skipped (busy)"
    try:
        batch_logger = prepare_logger(program_name=batch_tag, log_file=work_folder / f'{batch_tag}.log')
        ego_local_ids = np.arange(batch_start, batch_end, dtype=LOCALID_TYPE)
        result = compute_multiwindow_disrupt(
            logger=batch_logger,
            ego_community_i=ego_community_i,
            ego_local_ids=ego_local_ids,
            windows=windows,
            citation_matrices_folder=citation_matrices_folder,
            paper_meta_folder=paper_meta_folder,
            algorithm=algorithm,
            replicate_seed=replicate_seed,
        )
        if result is None or len(result) == 0:
            done.touch(exist_ok=True)
            busy.unlink(missing_ok=True)
            return batch_tag, "ok (0 rows)"
        result.to_parquet(dscore_folder / f'{batch_tag}.parquet', index=True)
        done.touch(exist_ok=True)
        busy.unlink(missing_ok=True)
        return batch_tag, f"ok ({len(result)} rows)"
    except Exception as error:
        busy.unlink(missing_ok=True)
        return batch_tag, f"error: {error}"


def main() -> None:
    # Declared up front: these module globals are read as argparse defaults below and REBOUND
    # after parsing (data-source parameterization); Python requires the global statement to
    # precede any use of the names within this scope.
    global PUB_YEAR_FOLDER, COMMUNITY_SIZES_FILE
    parser = argparse.ArgumentParser(description="Stage E: SciSciNet multi-window disruption (DI2/DI5/DI10/DI20/DI30/DI∞).")
    parser.add_argument("--windows", type=str, default="2,5,10,20,30,inf",
                        help="Comma-separated son-year windows; 'inf' = all-time DI∞. The 20/30-year "
                             "windows were added to probe the long-window regime (Leibel & Bornmann 2025 "
                             "note the year-trend of D flips sign around a ~10-year citation window).")
    parser.add_argument("--citation_matrices_folder", type=Path, default=CITATION_NETWORK_FOLDER)
    parser.add_argument("--paper_meta_folder", type=Path, default=PAPER_META_FOLDER)
    parser.add_argument("--algorithm", type=str, default="nature2019",
                        choices=["nature2019", "algo1", "algo4", "shuffledDI"],
                        help="Reference-deletion algorithm. nature2019 = no modification (unchanged behavior); "
                             "algo1 = keep 1 ref/ego; algo4 = resample reflen via the transition matrix.")
    parser.add_argument("--replicate-seed", type=int, default=0,
                        help="RNG replicate seed for algo1/algo4 (faithful: one run per seed). Ignored by nature2019.")
    parser.add_argument("--replica", type=int, default=None,
                        help="shuffledDI only: which citation-network-shuffled/replica-<R> to read as the shuffled "
                             "citation matrices. Selects the matrices folder, forces windows=inf (shuffled edges "
                             "carry no real time), and tags the output di-multi-shuffledDI-<date>-replica-<R>.")
    parser.add_argument("--transition-csv", type=Path, default=ALGO4_TRANSITION_CSV_DEFAULT,
                        help="algo4 reflen-transition matrix (a deterministic constant built once by "
                             "2026-06-28-build-sciscinet-algo4-transition.py; shared across all replicates).")
    parser.add_argument("--dscore_folder", type=Path, default=None,
                        help="Output folder. Default: di-multi-{algorithm}-{date}[-seed-{S}] under network-based-dscore/.")
    parser.add_argument("--batch_size", type=int, default=100_000)
    parser.add_argument("--cpus", type=int, default=1)
    parser.add_argument("--reclaim-busy", action='store_true',
                        help="Optional: immediately delete ALL leftover .busy flags at startup instead "
                             "of waiting out the automatic staleness reclaim (a .busy older than "
                             f"{STALE_BUSY_SECONDS}s is reclaimed on its own, which is concurrency-safe). "
                             "Only pass this when NO other instance is running — it would stomp a live "
                             "instance's flags and cause two instances to recompute the same batch.")
    parser.add_argument("--work-folder", type=Path,
                        default=ROOT / f'experiment/{datetime.datetime.today():%Y-%m-%d}-compute-multiwindow-disrupt')
    # Data-source parameterization (2026-07-17, OpenAlex back-port): the algorithm is data-source
    # agnostic — these three flags let ONE script serve both networks; defaults = SciSciNet
    # (behavior unchanged). The OpenAlex submit script passes --citation_matrices_folder /
    # --paper_meta_folder at data-intermediate/citation-network(/paper-meta), --pub-year-folder
    # and --community-sizes-file at .../citation-network/pub-year/ (the only writable subdir
    # there; both artifacts are produced by 2026-07-17 prepare-openalex-pubyear), and
    # --dscore-base at data-intermediate/dscore (fresh folder, so old results are never mixed).
    parser.add_argument("--pub-year-folder", type=Path, default=PUB_YEAR_FOLDER,
                        help="Folder holding pub-year-<dd>.npy son-year vectors.")
    parser.add_argument("--community-sizes-file", type=Path, default=COMMUNITY_SIZES_FILE,
                        help="community_sizes.json (list of per-community sizes).")
    parser.add_argument("--dscore-base", type=Path,
                        default=ROOT / 'data-intermediate-sciscinet' / 'network-based-dscore',
                        help="Base folder for the default per-run dscore_folder derivation "
                             "(ignored when --dscore_folder is given explicitly).")
    args = parser.parse_args()

    # Rebind the module-level path globals (declared global at the top of main) so every helper
    # (load_pub_year, load_community_sizes) and every forked worker (the pool uses fork, which
    # inherits module state) sees the chosen data source.
    PUB_YEAR_FOLDER = args.pub_year_folder
    COMMUNITY_SIZES_FILE = args.community_sizes_file

    windows = [float('inf') if token.strip() in ('inf', 'Inf', '+inf') else float(token)
               for token in args.windows.split(',')]
    algorithm = args.algorithm
    replicate_seed = int(args.replicate_seed)
    # shuffledDI = nature2019 computed on the fully-shuffled network. Read the chosen replica as the
    # citation matrices and force DI-inf (finite windows are undefined on shuffled edges; pub-year is
    # only consulted for finite windows). Paper-meta (teamsize/reflen/domain) stays the REAL folder.
    if algorithm == 'shuffledDI':
        if args.replica is None:
            parser.error("--replica is required for shuffledDI (which citation-network-shuffled/replica-<R> to use).")
        args.citation_matrices_folder = SHUFFLED_MATRICES_BASE / f'replica-{args.replica}'
        windows = [float('inf')]
    # Default the output folder to encode the algorithm (+ seed for the stochastic algos), so
    # nature2019 / algo1-seed-k / algo4-seed-k never collide. The .sh may still override it.
    if args.dscore_folder is None:
        today = f'{datetime.datetime.today():%Y-%m-%d}'
        base = args.dscore_base
        if algorithm == 'nature2019':
            args.dscore_folder = base / f'di-multi-{algorithm}-{today}'
        elif algorithm == 'shuffledDI':
            args.dscore_folder = base / f'di-multi-{algorithm}-{today}-replica-{args.replica}'
        else:
            args.dscore_folder = base / f'di-multi-{algorithm}-{today}-seed-{replicate_seed}'
    # Every array instance of the same (algorithm, seed/replica) targets ONE shared output folder, so
    # they all race to create it. exist_ok=True already tolerates a clean EEXIST, but on GPFS a loser
    # can transiently get EACCES/EEXIST on the parent (metadata-lock contention under many concurrent
    # mkdirs) instead — before the winner's dir is visible. Retry briefly and accept success the moment
    # the folder is present; only give up (real permission problem) if it never appears.
    for _folder in (args.dscore_folder, args.work_folder):
        for _attempt in range(12):
            try:
                _folder.mkdir(parents=True, exist_ok=True)
                break
            except (FileExistsError, PermissionError, OSError):
                if _folder.is_dir():
                    break
                if _attempt == 11:
                    raise
                time.sleep(min(1 + _attempt, 5))
    logger = prepare_logger(program_name='compute-multiwindow-disrupt',
                            log_file=args.work_folder / f'compute-multiwindow-disrupt-{os.getpid()}.log')
    archive_script(script_file=__file__, logger=logger, archive_folder=args.work_folder)
    logger.info(f"algorithm={algorithm}, replicate_seed={replicate_seed}, windows={windows}, "
                f"batch_size={args.batch_size:,}, cpus={args.cpus}")
    logger.info(f"dscore_folder={args.dscore_folder}")

    # algo4 needs the transition matrix loaded ONCE before forking workers (they inherit it via fork).
    if algorithm == 'algo4':
        TransitionSampler.initialize(args.transition_csv)
        logger.info(f"algo4: loaded transition matrix from {args.transition_csv}")

    if args.reclaim_busy:
        stale_busy = list(args.dscore_folder.glob('*.busy'))
        for flag in stale_busy:
            flag.unlink(missing_ok=True)
        logger.info(f"--reclaim-busy: removed {len(stale_busy)} leftover .busy flag(s)")

    community_sizes = load_community_sizes()

    tasks = []
    for ego_community_i in range(NUM_COMMUNITIES):
        # Skip communities already consolidated by Stage F (per-batch shards/.done were deleted).
        if (args.dscore_folder / f"dscore-community-{ego_community_i}.done").exists():
            continue
        batch_start = 0
        while batch_start < community_sizes[ego_community_i]:
            batch_end = min(batch_start + args.batch_size, community_sizes[ego_community_i])
            batch_tag = f"dscore-community-{ego_community_i}-batch-{batch_start:,}-{batch_end:,}"
            # Skip a batch only if done, or claimed by a LIVE instance (fresh .busy). A stale
            # .busy is left in the task list so this instance's worker can reclaim it.
            if (args.dscore_folder / f"{batch_tag}.done").exists() or busy_is_fresh(args.dscore_folder / f"{batch_tag}.busy"):
                batch_start = batch_end
                continue
            tasks.append((ego_community_i, batch_start, batch_end, windows,
                          args.citation_matrices_folder, args.paper_meta_folder,
                          args.dscore_folder, args.work_folder,
                          algorithm, replicate_seed))
            batch_start = batch_end

    # Shuffle the task order so concurrent array instances don't all stampede the same
    # low-numbered batches at startup; the .busy/.done flags dedup regardless of order, and
    # the per-batch output is independent of order, so this only reduces flag contention.
    random.shuffle(tasks)

    import multiprocessing as mp
    from concurrent.futures import ProcessPoolExecutor, as_completed
    from concurrent.futures.process import BrokenProcessPool
    ctx = mp.get_context("fork")
    logger.info(f"Launching pool with {args.cpus} workers and {len(tasks)} tasks")
    # ProcessPoolExecutor (not mp.Pool.imap_unordered): if a worker is SIGKILLed by the OOM killer,
    # mp.Pool blocks forever waiting for the dead worker's result (the 6h "hang" we observed on the
    # dense 350k-450k batches — the job just idles until the wall-clock limit). ProcessPoolExecutor
    # surfaces the crash as BrokenProcessPool, so this instance aborts cleanly; the dead batch's
    # .busy goes stale and is auto-reclaimed after STALE_BUSY_SECONDS, then retried by another array
    # instance / a resubmit under the larger --mem allocation. _run_batch_task's own except still
    # handles ordinary Python errors (writes nothing, clears .busy) — only hard crashes reach here.
    with ProcessPoolExecutor(max_workers=args.cpus, mp_context=ctx) as pool:
        futures = {pool.submit(_run_batch_task, task): task for task in tasks}
        try:
            for fut in as_completed(futures):
                tag, status = fut.result()
                logger.info(f"[batch] {tag}: {status}")
        except BrokenProcessPool:
            logger.error("worker died (likely OOM-killed); aborting instance so its stale .busy is "
                         "reclaimed after STALE_BUSY_SECONDS and the batch is retried under more mem")
    logger.info("Stage E complete.")


if __name__ == "__main__":
    main()
