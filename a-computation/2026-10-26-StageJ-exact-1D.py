#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Stage J: exact 1D by enumerating every reference — no Monte Carlo. For every focal F and every
reference r of F it computes Stage E's single-reference score at every citation window,

    1D^(r) = (ita_r - tau_r) / (ita_r + tau_r + kappa_r),     with the reference set reduced to {r},

and aggregates per focal paper (a focal with reflen > 0 but no IN-NETWORK reference gets NaN, cited or
not — code/disrupt.yaml computation.dscore.exception, decided 2026-10-27; Stage E algo1 would give 1
to such a paper when cited, but SciSciNet has none: reflen == network_outdegree there):
    oneDu   = mean over references of 1D^(r)                          (uniform 1D, exact)
    oneDw<k> = sum_r w_r 1D^(r) / sum_r w_r, w_r from weighting <k>      (weighted 1D, exact)
               k = 'c': w_r = in-network citation count (in-degree) -> oneDwc   (see WEIGHTINGS)
both over the references whose 1D^(r) is defined (denominator > 0), per window. Both are always
computed; defaults = all six windows, batch 20k, all communities (production needs no flags).

Semantics are Stage E's algo1 with the kept reference fixed to r, term for term:
  * ita_r + tau_r = sons of F in the window                       (Stage E: C_lI_T row count)
  * kappa_r + tau_r = sons of r in the window, F itself excluded   (Stage E: V_l with the l == i
                                                                     self-co-citer removal)
  * tau_r = sons citing both F and r
  * the window is relative to F's year; sons with unknown year never count in a finite window;
    focals with unknown year get NaN at finite windows; isolated pairs give NaN, never 0.
So a Stage E algo1 draw that kept reference r reproduces this script's 1D^(r) exactly (tested).
The weight w_r is the all-time in-network in-degree at every window (the reference's prominence,
the same weight Stage K samples with); it is read from Stage K's in-degree files.

Algorithm (one task = one (community i, batch I)): split the batch's reference edges by the
reference's community k; E_k has one row per edge (one nonzero). For each son community l and each
k: V = E_k @ C_lk^T are the sons of each edge's reference — no union across references, which is
exactly what keeps the per-reference counts separate. tau comes from V ∘ C_lI^T[focal(edge)].
I/O is Stage E's (100 + 100 + 10,000 shard loads per batch); arithmetic is about one nature2019
batch without the union. Memory is bounded per (l, k) product.

Output per (community, batch): <out>/exactJ-community-<i>-batch-<a>-<b>.parquet; --mode=consolidate merges a
finished community into <out>/dscore-community-<i>.parquet + .done (Stage F layout). Index paper_id,
the paper-meta columns, network_outdegree, ref_weight_sum_w<k>, and per window suffix s (diInf, di5, ...):
    oneDu_s, oneDu_sd_s (SD of 1D^(r) over references: the per-paper MC sigma_F), oneDw<k>_s,
    nref_defined_s, citers_s (sons of F), dominant_share_w<k>_s, dominant_D_w<k>_s
(dominant = the reference with the largest weight among the defined ones; ties -> lowest 1D^(r),
the conservative rule of 2026-10-21-exact-positives.py). --save-edges also writes the
per-edge table (paper_id, ref_community, ref_local_id, weight_w<k>, D_s) for the scenario analysis.

Checkpointing is Stage K's: .busy/.done per task, atomic parquet rename, stale-busy reclaim (the
.busy is kept fresh by a heartbeat thread, so a live batch is never reclaimed and a killed one is after
--stale-busy-seconds; a batch whose community is already consolidated is never recomputed),
--deadline-epoch, run-config.json guard against re-running with another batch size or windows.
"""

from __future__ import annotations

import argparse
import gc
import importlib.util
import json
import os
import random
import resource
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, load_npz

E = None
INDEGREE: dict = {}
# A running batch refreshes its .busy mtime every HEARTBEAT_SECONDS, so --stale-busy-seconds only has
# to outlast one heartbeat gap (plus the longest GIL-holding scipy call), not the whole batch. Without
# it Stage K (2026-10-26) reclaimed live 2-4 h batches after the 1 h stale limit and computed them twice.
HEARTBEAT_SECONDS = 120
LOAD_SECONDS = 0.0
# Weighting schemes for the weighted 1D, keyed by the column suffix: column oneDw<key>_<window>.
# Uniform 1D is always oneDu_<window>. Add a scheme here (and to edge_weights) to get a new column set.
WEIGHTINGS = {'c': 'all-time in-network citation count (in-degree) of the reference'}   # time this worker spent in load_npz (shard I/O + decompression), reported per batch


class Heartbeat:
    """Touch a .busy flag every HEARTBEAT_SECONDS until stopped (a daemon thread in the worker)."""

    def __init__(self, flag: Path):
        self.flag, self.stop_event = flag, threading.Event()
        self.thread = threading.Thread(target=self._beat, daemon=True)

    def _beat(self):
        while not self.stop_event.wait(HEARTBEAT_SECONDS):
            try:
                os.utime(self.flag)
            except FileNotFoundError:
                return

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop_event.set()
        self.thread.join()


def load_stage_e(path: Path):
    global E
    path = Path(path).resolve()
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location('stage_e', path)
    module = importlib.util.module_from_spec(spec)
    sys.modules['stage_e'] = module
    spec.loader.exec_module(module)
    E = module
    return module


def load_indegree(folder: Path, sizes) -> None:
    for k in range(E.NUM_COMMUNITIES):
        if not (folder / f'indegree-{k:02d}.done').exists():
            raise SystemExit(f'ERROR: {folder} lacks indegree-{k:02d}; run Stage K --mode=indegree first.')
        vector = np.load(folder / f'indegree-{k:02d}.npy')
        assert len(vector) == sizes[k]
        INDEGREE[k] = vector


def timed_load(path):
    global LOAD_SECONDS
    t0 = time.time()
    matrix = load_npz(path)
    LOAD_SECONDS += time.time() - t0
    return matrix


def edge_weights(key: str, E_by_k: dict, edge_col: np.ndarray, n_edges: int) -> np.ndarray:
    """Per-edge weight of the reference under weighting scheme `key` (see WEIGHTINGS)."""
    if key == 'c':
        weight = np.empty(n_edges, dtype=np.int64)
        for k, (start, _, Ek) in E_by_k.items():
            weight[start:start + Ek.shape[0]] = INDEGREE[k][edge_col[start:start + Ek.shape[0]]]
        if n_edges and weight.min() <= 0:
            raise ValueError('a reference has in-degree 0: in-degree files do not match the shards')
        return weight
    raise ValueError(f'unknown weighting {key!r}')


def windowed_counts_rows(matrix: csr_matrix, row_year: np.ndarray, son_year_l: np.ndarray, windows):
    """Stage E's windowed_rowcounts, with the focal year given per ROW (each row = one edge)."""
    return E.windowed_rowcounts(matrix, row_year, son_year_l, windows)


def compute_exact_batch(logger, i, ego_local_ids, windows, matrices_folder, paper_meta_folder,
                        save_edges: bool = False):
    """Exact per-reference 1D for one (community, batch). Returns (per-paper frame, edge frame|None)."""
    header = f'exact({i=}, |I|<={len(ego_local_ids):,})'
    paper_meta = E.prepare_focal_meta(logger, i, ego_local_ids, paper_meta_folder)
    if len(paper_meta) == 0:
        return None, None
    ego_local_ids = paper_meta.index.to_numpy(dtype=E.LOCALID_TYPE)
    focal_year = paper_meta['pub_year'].to_numpy(dtype=np.int32)
    num_focal = len(ego_local_ids)

    # ---- edges, grouped by the reference's community k ----
    edge_focal, edge_k, edge_col = [], [], []
    E_by_k = {}
    offset = 0
    for k in range(E.NUM_COMMUNITIES):
        C_ik = timed_load(E.citation_matrix_shard_path(i, k, 'csr', matrices_folder)).tocsr(copy=False)
        coo = C_ik[ego_local_ids, :].tocoo()
        del C_ik
        if coo.nnz == 0:
            continue
        order = np.lexsort((coo.col, coo.row))
        rows, cols = coo.row[order].astype(np.int64), coo.col[order].astype(np.int64)
        m = len(rows)
        E_by_k[k] = (offset, rows,
                     csr_matrix((np.ones(m, dtype=bool), (np.arange(m), cols)), shape=(m, coo.shape[1])))
        edge_focal.append(rows); edge_k.append(np.full(m, k, dtype=np.int64)); edge_col.append(cols)
        offset += m
    n_edges = offset
    if n_edges:
        edge_focal = np.concatenate(edge_focal); edge_k = np.concatenate(edge_k); edge_col = np.concatenate(edge_col)
    else:                                     # a batch whose focals have no in-network reference at all
        edge_focal = edge_k = edge_col = np.zeros(0, dtype=np.int64)
    network_outdegree = np.bincount(edge_focal, minlength=num_focal)
    weights = {key: edge_weights(key, E_by_k, edge_col, n_edges) for key in WEIGHTINGS}
    edge_year = focal_year[edge_focal]

    citers = {w: np.zeros(num_focal, dtype=np.int64) for w in windows}       # ita + tau of F
    kt = {w: np.zeros(n_edges, dtype=np.int64) for w in windows}             # kappa + tau of edge
    tau = {w: np.zeros(n_edges, dtype=np.int64) for w in windows}

    for l in range(E.NUM_COMMUNITIES):
        son_year_l = E.load_pub_year(l)
        C_li = timed_load(E.citation_matrix_shard_path(l, i, 'csc', matrices_folder))
        C_lI_T = C_li[:, ego_local_ids].transpose().tocsr(copy=False)        # focal x son
        del C_li
        if C_lI_T.nnz:
            for w, counts in E.windowed_rowcounts(C_lI_T, focal_year, son_year_l, windows).items():
                citers[w] += counts
        for k, (start, rows_k, Ek) in E_by_k.items():
            C_lk_T = timed_load(E.citation_matrix_shard_path(l, k, 'T-csc', matrices_folder))
            if C_lk_T.nnz == 0:
                continue
            V = (Ek @ C_lk_T).tocsr()                                         # edge x son: sons of r
            if V.nnz == 0:
                continue
            V.data[:] = True
            V = V.astype(bool, copy=False)
            if l == i:                                                        # F is a son of r: drop it
                coo = V.tocoo()
                keep = coo.col != ego_local_ids[rows_k[coo.row]]
                V = csr_matrix((coo.data[keep], (coo.row[keep], coo.col[keep])), shape=V.shape)
                if V.nnz == 0:
                    continue
            stop = start + Ek.shape[0]
            years_k = edge_year[start:stop]
            for w, counts in windowed_counts_rows(V, years_k, son_year_l, windows).items():
                kt[w][start:stop] += counts
            if C_lI_T.nnz:
                both = V.multiply(C_lI_T[rows_k, :]).tocsr()                  # sons citing F and r
                if both.nnz:
                    for w, counts in windowed_counts_rows(both, years_k, son_year_l, windows).items():
                        tau[w][start:stop] += counts
                del both
            del V
        del C_lI_T
        gc.collect()
    E.log_mem(logger, note=f'{header} wrap up ({n_edges:,} edges)')

    result = paper_meta.copy()
    result['network_outdegree'] = network_outdegree
    for key, weight in weights.items():
        result[f'ref_weight_sum_w{key}'] = np.bincount(edge_focal, weights=weight, minlength=num_focal).astype(np.int64)
    focal_has_year = focal_year > 0
    edge_frame = None
    if save_edges:
        edge_frame = pd.DataFrame({'paper_id': paper_meta['paper_id'].to_numpy()[edge_focal],
                                   'ref_community': edge_k.astype(np.int16),
                                   'ref_local_id': edge_col.astype(np.int32),
                                   **{f'weight_w{key}': weight for key, weight in weights.items()}})
    for w in windows:
        s = E.window_label(w)
        c_focal = citers[w][edge_focal]
        t = tau[w]
        denom = c_focal + kt[w] - t                                           # ita + tau + kappa
        with np.errstate(invalid='ignore', divide='ignore'):
            D = (c_focal - 2 * t) / denom                                     # (ita - tau) / denom
        if np.isfinite(w):
            D = np.where(focal_has_year[edge_focal], D, np.nan)
        defined = np.isfinite(D)
        Dz = np.where(defined, D, 0.0)
        n_def = np.bincount(edge_focal, weights=defined, minlength=num_focal)
        s1 = np.bincount(edge_focal, weights=Dz, minlength=num_focal)
        s2 = np.bincount(edge_focal, weights=Dz * Dz, minlength=num_focal)
        with np.errstate(invalid='ignore', divide='ignore'):
            mean = s1 / n_def
            result[f'oneDu_{s}'] = mean                                       # uniform 1D
            result[f'oneDu_sd_{s}'] = np.sqrt(np.maximum(s2 / n_def - mean * mean, 0.0))
        result[f'nref_defined_{s}'] = n_def.astype(np.int64)
        result[f'citers_{s}'] = np.where(focal_has_year, citers[w], np.nan) if np.isfinite(w) else citers[w]
        weighted_cols = []
        idx = np.flatnonzero(defined)
        for key, weight in weights.items():
            sw = np.bincount(edge_focal, weights=np.where(defined, weight, 0), minlength=num_focal)
            swd = np.bincount(edge_focal, weights=np.where(defined, weight * Dz, 0.0), minlength=num_focal)
            with np.errstate(invalid='ignore', divide='ignore'):
                result[f'oneDw{key}_{s}'] = swd / sw                          # weighted 1D, scheme <key>
            weighted_cols.append(f'oneDw{key}_{s}')
            # dominant reference among the defined ones: max weight, ties -> lowest D
            dom_share = np.full(num_focal, np.nan); dom_D = np.full(num_focal, np.nan)
            if len(idx):
                order = np.lexsort((D[idx], -weight[idx], edge_focal[idx]))
                first = idx[order[np.r_[True, np.diff(edge_focal[idx][order]) != 0]]]
                f = edge_focal[first]
                dom_share[f] = weight[first] / sw[f]
                dom_D[f] = D[first]
            result[f'dominant_share_w{key}_{s}'] = dom_share
            result[f'dominant_D_w{key}_{s}'] = dom_D
        # No in-network reference (reflen > 0 but every reference outside the network): NaN whether
        # cited or not (code/disrupt.yaml: zero_reference_zero_citation / zero_reference_some_citation
        # = null). The averages above are already 0/0 there; set it explicitly so it never depends on that.
        no_ref = network_outdegree == 0
        if no_ref.any():
            for col in [f'oneDu_{s}'] + weighted_cols:
                column = result[col].to_numpy(dtype=float, copy=True)
                column[no_ref] = np.nan
                result[col] = column
        if edge_frame is not None:
            edge_frame[f'D_{s}'] = D.astype(np.float32)
    result = result.reset_index(drop=False).set_index('paper_id')
    result.index = result.index.astype(E.PAPERID_TYPE)
    return result, edge_frame


def batch_tag(i, a, b) -> str:
    return f'exactJ-community-{i}-batch-{a:,}-{b:,}'


def check_run_config(folder: Path, config: dict) -> None:
    path = folder / 'run-config.json'
    if path.exists():
        old = json.loads(path.read_text())
        if any(old.get(key) != config.get(key) for key in ('batch_size', 'windows', 'save_edges')):
            raise SystemExit(f'ERROR: {path} has {old}, this run asks for {config}; use a new output folder.')
        return
    tmp = folder / f'run-config.tmp-{os.getpid()}.json'
    tmp.write_text(json.dumps(config, indent=1))
    try:
        os.link(tmp, path)
    except FileExistsError:
        pass
    tmp.unlink(missing_ok=True)
    check_run_config(folder, config)


def run_task(task):
    (i, a, b, windows, matrices_folder, paper_meta_folder, out, work_folder, deadline, save_edges) = task
    tag = batch_tag(i, a, b)
    done, busy = out / f'{tag}.done', out / f'{tag}.busy'
    community_done = out / f'dscore-community-{i}.done'
    # Consolidation deletes the batch .done files, so a task listed before its community was merged
    # must also look at the community marker (2026-10-27: ~300 batches were recomputed this way).
    if done.exists() or community_done.exists():
        return tag, 'skipped (done)'
    if deadline and time.time() > deadline:
        return tag, 'skipped (deadline)'
    if not E.claim_busy(busy):
        return tag, 'skipped (busy)'
    try:
        logger = E.prepare_logger(program_name=tag, log_file=work_folder / f'{tag}.log')
        global LOAD_SECONDS
        t0, LOAD_SECONDS = time.time(), 0.0
        with Heartbeat(busy):
            result, edges = compute_exact_batch(logger, i, np.arange(a, b, dtype=E.LOCALID_TYPE), windows,
                                                matrices_folder, paper_meta_folder, save_edges)
        if result is not None and len(result):
            if edges is not None:
                tmp = out / f'{tag}.edges.tmp-{os.getpid()}.parquet'
                edges.to_parquet(tmp, index=False)
                os.replace(tmp, out / f'{tag}.edges.parquet')
            tmp = out / f'{tag}.tmp-{os.getpid()}.parquet'
            result.to_parquet(tmp, index=True)
            os.replace(tmp, out / f'{tag}.parquet')
        done.touch(exist_ok=True)
        busy.unlink(missing_ok=True)
        peak_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024     # this worker's peak so far
        n_edges = 0 if result is None else int(result['network_outdegree'].sum())
        n_sons = 0 if result is None else int(result['ref_weight_sum_wc'].sum())
        return tag, (f'ok ({0 if result is None else len(result)} rows, {time.time() - t0:.0f}s, load {LOAD_SECONDS:.0f}s, '
                     f'edges {n_edges:,}, sum indeg {n_sons:,}, worker peak RSS {peak_mb:,.0f} MB)')
    except Exception as error:                          # noqa: BLE001
        busy.unlink(missing_ok=True)
        return tag, f'error: {error!r}'


def consolidate(folder: Path, sizes, batch_size: int, communities, logger) -> int:
    """Stage F's layout: each community whose batches are ALL .done is merged into
    dscore-community-<i>.parquet (atomic) + dscore-community-<i>.done, then its batch files
    (.parquet/.done/.busy; not --save-edges tables) are deleted. A per-community .busy keeps two
    instances from merging the same community. Returns the number merged now."""
    merged_now = 0
    for i in communities:
        done = folder / f'dscore-community-{i}.done'
        if done.exists():
            continue
        tags = [batch_tag(i, a, min(a + batch_size, sizes[i])) for a in range(0, sizes[i], batch_size)]
        if not all((folder / f'{tag}.done').exists() for tag in tags):
            continue
        busy = folder / f'dscore-community-{i}.consolidate.busy'
        if not E.claim_busy(busy):
            continue
        try:
            parts = [pd.read_parquet(folder / f'{tag}.parquet') for tag in tags if (folder / f'{tag}.parquet').exists()]
            merged = pd.concat(parts, axis=0)
            assert merged.index.is_unique, f'community {i}: duplicate paper_id'
            tmp = folder / f'dscore-community-{i}.parquet.tmp-{os.getpid()}'
            merged.to_parquet(tmp, index=True)
            os.replace(tmp, folder / f'dscore-community-{i}.parquet')
            done.touch()
            for tag in tags:
                for suffix in ('.parquet', '.done', '.busy'):
                    (folder / f'{tag}{suffix}').unlink(missing_ok=True)
            merged_now += 1
            logger.info(f'consolidated community {i}: {len(tags)} batches, {len(merged):,} rows')
        finally:
            busy.unlink(missing_ok=True)
    return merged_now


def smoke_check(args) -> bool:
    """Server smoke test of a small Stage J run against production data already on disk:
      * citers_diInf == nature2019 ita + tau; network_outdegree == nature2019's;
      * exact uniform oneDu_diInf vs the 30-seed Monte-Carlo mean of the uniform algo1 runs: the
        standardized difference (MC mean - exact) / (oneDu_sd / sqrt(n_seeds)) must look like noise
        (|mean| small, sd about 1) — this checks that J and Stage E algo1 compute the same thing;
      * no in-network reference -> oneDu = oneDwc = NaN (code/disrupt.yaml)."""
    parts = [pd.read_parquet(p) for p in sorted(args.out_folder.glob('exactJ-*[0-9].parquet'))
             + sorted(args.out_folder.glob('dscore-community-*.parquet'))]
    if not parts:
        print(f'FAIL  no exactJ parquet in {args.out_folder}')
        return False
    J = pd.concat(parts)
    print(f'INFO  {len(J):,} papers checked')
    nature = sorted(f for f in args.reference_dscore_base.glob('di-multi-nature2019-*')
                    if (f / 'dscore-community-0.parquet').exists())
    if not nature:
        print(f'FAIL  no consolidated di-multi-nature2019-* under {args.reference_dscore_base}')
        return False
    print(f'INFO  reference run: {nature[-1]}')
    ok = True

    def report(name, good, detail=''):
        print(f"{'PASS' if good else 'FAIL'}  {name} {detail}", flush=True)
        return bool(good)

    for i in sorted({int(c) for c in J.index.to_numpy() % E.NUM_COMMUNITIES}):
        sub = J[J.index.to_numpy() % E.NUM_COMMUNITIES == i]
        ref = pd.read_parquet(nature[-1] / f'dscore-community-{i}.parquet',
                              columns=['ita_diInf', 'tau_diInf', 'network_outdegree']).reindex(sub.index)
        ok &= report(f'community {i}: papers present in nature2019', ref['network_outdegree'].notna().all())
        ok &= report(f'community {i}: citers_diInf == nature2019 ita+tau',
                     np.array_equal(sub['citers_diInf'].to_numpy(float),
                                    (ref['ita_diInf'] + ref['tau_diInf']).to_numpy(float), equal_nan=True))
        ok &= report(f'community {i}: network_outdegree == nature2019',
                     np.array_equal(sub['network_outdegree'].to_numpy(), ref['network_outdegree'].to_numpy()))
        if args.mean_1d_cache and (args.mean_1d_cache / f'dscore-community-{i}.parquet').exists():
            mc = pd.read_parquet(args.mean_1d_cache / f'dscore-community-{i}.parquet')
            n_col = 'n_seeds' if 'n_seeds' in mc.columns else None
            both = sub.join(mc[['D_diInf'] + ([n_col] if n_col else [])], how='inner')
            both = both[np.isfinite(both['D_diInf']) & np.isfinite(both['oneDu_diInf']) & (both['oneDu_sd_diInf'] > 0)
                        & (both['network_outdegree'] > 1)]
            n = both[n_col].astype(float) if n_col else 30.0
            z = (both['D_diInf'] - both['oneDu_diInf']) / (both['oneDu_sd_diInf'] / np.sqrt(n))
            ok &= report(f'community {i}: 30-seed uniform MC mean vs exact oneDu (z-scores)',
                         len(z) > 30 and abs(z.mean()) < 0.1 and 0.8 < z.std() < 1.3,
                         f'(n={len(z):,}, mean z {z.mean():+.3f}, sd z {z.std():.3f}; expect ~0, ~1 '
                         f'[slightly < 1: draws are with replacement from a finite list])')
    zero = J[J['network_outdegree'] == 0]
    expect = np.full(len(zero), np.nan)
    ok &= report('no in-network reference -> oneDu = oneDwc = NaN, cited or not',
                 np.array_equal(zero['oneDu_diInf'].to_numpy(float), expect, equal_nan=True)
                 and np.array_equal(zero['oneDwc_diInf'].to_numpy(float), expect, equal_nan=True),
                 f'({len(zero):,} papers)')
    print('SMOKE CHECK PASSED' if ok else 'SMOKE CHECK FAILED')
    return ok


def main() -> None:
    parser = argparse.ArgumentParser(description='Stage J: exact uniform and weighted 1D by full reference enumeration.')
    parser.add_argument('--mode', choices=['compute', 'status', 'consolidate', 'check'], default='compute')
    parser.add_argument('--stage-e-module', type=Path, required=True)
    parser.add_argument('--citation_matrices_folder', type=Path, required=True)
    parser.add_argument('--paper_meta_folder', type=Path, required=True)
    parser.add_argument('--pub-year-folder', type=Path, required=True)
    parser.add_argument('--community-sizes-file', type=Path, required=True)
    parser.add_argument('--indegree-folder', type=Path, required=True)
    parser.add_argument('--out-folder', type=Path, required=True)
    # Production values ARE the defaults: a normal run passes neither flag, so nothing can be lost in
    # shell/sbatch parsing (2026-10-27: WINDOWS passed through sbatch --export arrived as '2').
    # Pass them only for special runs (smoke tests, reruns of one window).
    parser.add_argument('--windows', type=str, default='2,5,10,20,30,inf', help='default: all six windows')
    parser.add_argument('--batch_size', type=int, default=20_000, help='default: the production 20k')
    parser.add_argument('--communities', type=str, default='', help='optional subset, e.g. 0-9 (default all)')
    parser.add_argument('--save-edges', action='store_true')
    parser.add_argument('--cpus', type=int, default=1)
    # 9,000 s = 2.5 h > 2x the longest batch: 2,515 s at di2 on 2026-10-27, ~1.5x that (~3,800 s) with
    # all six windows. The heartbeat already keeps a live batch fresh; this only delays reclaiming a dead one.
    parser.add_argument('--stale-busy-seconds', type=int, default=9000,
                        help=f'reclaim a .busy older than this; must exceed HEARTBEAT_SECONDS={HEARTBEAT_SECONDS}')
    parser.add_argument('--deadline-epoch', type=float, default=0.0)
    parser.add_argument('--work-folder', type=Path, required=True)
    parser.add_argument('--max-tasks', type=int, default=0, help='stop after this many batches (smoke tests; 0 = all)')
    parser.add_argument('--reference-dscore-base', type=Path, default=None, help='--mode=check: production nature2019 runs')
    parser.add_argument('--mean-1d-cache', type=Path, default=None, help='--mode=check: uniform 30-seed mean 1D')
    args = parser.parse_args()

    load_stage_e(args.stage_e_module)
    E.PUB_YEAR_FOLDER = args.pub_year_folder
    E.COMMUNITY_SIZES_FILE = args.community_sizes_file
    if args.stale_busy_seconds < 5 * HEARTBEAT_SECONDS:
        raise SystemExit(f'--stale-busy-seconds must be >= {5 * HEARTBEAT_SECONDS} (5 heartbeats)')
    E.STALE_BUSY_SECONDS = args.stale_busy_seconds
    sizes = E.load_community_sizes()
    windows = [float('inf') if t.strip().lower() in ('inf', '+inf') else float(t) for t in args.windows.split(',')]
    communities = list(range(E.NUM_COMMUNITIES))
    if args.communities:
        lo, _, hi = args.communities.partition('-')
        communities = list(range(int(lo), int(hi or lo) + 1))
    for folder in (args.out_folder, args.work_folder):
        folder.mkdir(parents=True, exist_ok=True)
    if args.mode == 'check':
        raise SystemExit(0 if smoke_check(args) else 1)
    present = {entry.name for entry in os.scandir(args.out_folder)}
    tasks, missing = [], 0
    for i in communities:
        if f'dscore-community-{i}.done' in present:                     # already consolidated
            continue
        for a in range(0, sizes[i], args.batch_size):
            b = min(a + args.batch_size, sizes[i]); tag = batch_tag(i, a, b)
            if f'{tag}.done' in present:
                continue
            missing += 1
            if f'{tag}.busy' in present and E.busy_is_fresh(args.out_folder / f'{tag}.busy'):
                continue
            tasks.append((i, a, b, windows, args.citation_matrices_folder, args.paper_meta_folder,
                          args.out_folder, args.work_folder, args.deadline_epoch, args.save_edges))
    if args.mode == 'status':
        n_cons = sum(f'dscore-community-{i}.done' in present for i in communities)
        print(f'missing batches: {missing:,} (claimable now: {len(tasks):,}); '
              f'consolidated communities: {n_cons}/{len(communities)}')
        return
    if args.mode == 'consolidate':
        logger = E.prepare_logger(program_name='stage-j', log_file=args.work_folder / f'stage-j-consolidate-{os.getpid()}.log')
        n = consolidate(args.out_folder, sizes, args.batch_size, communities, logger)
        print(f'consolidated {n} communities now')
        return
    check_run_config(args.out_folder, {'batch_size': args.batch_size, 'windows': args.windows,
                                       'save_edges': args.save_edges, 'indegree_folder': str(args.indegree_folder)})
    load_indegree(args.indegree_folder, sizes)
    logger = E.prepare_logger(program_name='stage-j', log_file=args.work_folder / f'stage-j-{os.getpid()}.log')
    E.archive_script(script_file=__file__, logger=logger, archive_folder=args.work_folder)
    random.shuffle(tasks)
    if args.max_tasks:
        tasks = tasks[:args.max_tasks]
    logger.info(f'windows={windows} batch_size={args.batch_size:,} cpus={args.cpus} tasks={len(tasks):,}')

    import multiprocessing as mp
    from concurrent.futures import ProcessPoolExecutor, as_completed
    from concurrent.futures.process import BrokenProcessPool
    with ProcessPoolExecutor(max_workers=args.cpus, mp_context=mp.get_context('fork')) as pool:
        futures = [pool.submit(run_task, task) for task in tasks]
        try:
            for fut in as_completed(futures):
                tag, status = fut.result()
                if status != 'skipped (deadline)':
                    logger.info(f'[batch] {tag}: {status}')
        except BrokenProcessPool:
            logger.error('worker died (likely OOM-killed); aborting this instance — the batch is retried later')
    logger.info('instance finished')


if __name__ == '__main__':
    main()
