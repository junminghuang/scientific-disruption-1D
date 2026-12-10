#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Stage K: weighted 1D by direct sampling. Stage E's algo1 with ONE change: the single kept reference
of each focal paper is drawn with probability proportional to its in-network citation count
(in-degree), instead of uniformly.

    weighted 1D(F) = sum_r p_r 1D^(r),   p_r = indeg(r) / sum_{r' in R_F} indeg(r')

The mean of D over m independent seeds is an unbiased Monte-Carlo estimate of it with m equally
weighted draws (ESS = m), unlike re-weighting the uniform algo1 seeds (ESS ~ 9 of 30).

What is reused, unchanged
-------------------------
Everything except the reference choice is the production Stage E module, imported by path
(--stage-e-module): compute_multiwindow_disrupt (R_I loading, the son loop, V_l, the self-co-citer
removal, the window mask, the NaN convention for isolated focals), prepare_focal_meta,
claim_busy / busy_is_fresh. Stage K registers one more algorithm, 'algo1w', by wrapping Stage E's
apply_reference_deletion; 'algo1' / 'algo4' still go to the original function. So a Stage K draw and
an algo1 draw differ ONLY in which reference was kept. Output columns and the per-seed folder layout
(<dscore-base>/di-multi-algo1w-<date>-seed-<S>/dscore-community-<i>-batch-<a>-<b>.parquet) are
Stage E's, so the downstream collectors read them as they read algo1 (folder prefix 'algo1w').

Papers without an in-network reference
--------------------------------------
reflen > 0 but every reference outside the network: nothing is kept, so Stage E gives kappa = tau = 0
and D = ita / ita = 1 if the paper is cited (NaN if not) — the project's definition of 1D for such a
paper, identical to the uniform algo1 runs. ref_weight is 0 for them.

In-degree
---------
indeg(r) = number of in-network papers citing r = sum over citer communities l of the column counts
of the csc shard (l, k). Only each shard's `indptr` is read. `--mode=indegree` writes
<indegree-folder>/indegree-<kk>.npy (int32, indexed by local_id) with per-k .done flags; the sampling
mode refuses to start until all of them exist. Because F itself cites r, indeg(r) >= 1 for every
reference; a zero raises (it would mean the shards and the in-degree files disagree). At diInf,
tau + kappa + 1 of a Stage K draw equals indeg of the drawn reference (checked by the test).

Task layout, concurrency, restart
---------------------------------
One task = (seed, community, batch). ALL seeds share one task pool, so any number of array
instances can run concurrently on any mix of seeds; tasks are ordered seed-major (shuffled within a
seed) so seeds complete in order and a partial run still yields whole seeds.
  * .done per task, written only after the parquet is atomically renamed into place -> a killed job
    (e.g. the Tuesday maintenance) loses at most the batches in flight; just re-run the .sh.
  * .busy per task; a .busy older than --stale-busy-seconds is reclaimed (default 1 h; algo1 batches
    of 50k take ~8 min, tail < 20 min).
  * --deadline-epoch: past it, a worker claims no new task, so an instance near its wall-clock limit
    drains instead of being killed mid-batch.
  * each seed folder carries run-config.json (algorithm, windows, batch size, seed). A re-run with a
    different batch size or windows is REFUSED: it would write differently-cut batches into the same
    folder and double-count papers.
Windows: default 'inf' only; any Stage E window list (e.g. 2,5,10,20,30,inf) works unchanged.

RNG: per (seed, community, batch) default_rng(SeedSequence([seed, community, batch_start, 0x5717])),
independent of Stage E's algo1 seed formula.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import random
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix

E = None                       # the Stage E module, set by load_stage_e()
TASK_RNG = None                # this worker's generator for the batch in flight (set by compute_batch)
INDEGREE: dict = {}            # community k -> int32 in-degree vector (loaded before forking)
ALGORITHM = 'algo1w'
RNG_TAG = 0x5717


def load_stage_e(path: Path):
    """Import the production Stage E module by file path (its folder must hold utils.py)."""
    global E
    path = Path(path).resolve()
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location('stage_e', path)
    module = importlib.util.module_from_spec(spec)
    sys.modules['stage_e'] = module
    spec.loader.exec_module(module)
    original = module.apply_reference_deletion

    def apply_reference_deletion(algorithm, paper_meta, ego_local_ids, focal_year_vec, R_I,
                                 row_nnz_by_k, network_outdegree, rng, logger):
        if algorithm != ALGORITHM:
            return original(algorithm, paper_meta, ego_local_ids, focal_year_vec, R_I,
                            row_nnz_by_k, network_outdegree, rng, logger)
        # Stage E passes the generator it seeded with its algo1 formula; Stage K uses its own
        # per-(seed, community, batch) generator instead, so the two runs are independent.
        R_I, diagnostics = keep_one_reference_weighted(R_I, network_outdegree, TASK_RNG)
        return paper_meta, ego_local_ids, focal_year_vec, R_I, network_outdegree, diagnostics

    module.apply_reference_deletion = apply_reference_deletion   # compute_multiwindow_disrupt looks it up here
    E = module
    return module


# =============================================================================
# In-degree
# =============================================================================

def indegree_path(folder: Path, k: int) -> Path:
    return folder / f'indegree-{k:02d}.npy'


def compute_indegree_k(k: int, matrices_folder: Path, folder: Path, sizes) -> str:
    """indeg of every paper in community k = sum_l column counts of csc shard (l, k)."""
    done = folder / f'indegree-{k:02d}.done'
    if done.exists():
        return 'skipped (done)'
    if not E.claim_busy(folder / f'indegree-{k:02d}.busy'):
        return 'skipped (busy)'
    total = np.zeros(sizes[k], dtype=np.int64)
    for l in range(E.NUM_COMMUNITIES):
        shard = E.citation_matrix_shard_path(l, k, 'csc', matrices_folder)
        with np.load(shard) as npz:                      # lazy: reads only the arrays we touch
            shape = tuple(npz['shape'])
            assert npz['format'].item() in (b'csc', 'csc'), shard
            assert shape[1] == sizes[k], (shard, shape, sizes[k])
            total += np.diff(npz['indptr']).astype(np.int64)
    assert total.max(initial=0) < np.iinfo(np.int32).max
    tmp = folder / f'indegree-{k:02d}.tmp-{os.getpid()}.npy'
    np.save(tmp, total.astype(np.int32))
    os.replace(tmp, indegree_path(folder, k))
    done.touch()
    (folder / f'indegree-{k:02d}.busy').unlink(missing_ok=True)
    return f'ok (sum={int(total.sum()):,})'


def indegree_complete(folder: Path) -> bool:
    return all((folder / f'indegree-{k:02d}.done').exists() for k in range(E.NUM_COMMUNITIES))


def load_indegree(folder: Path, sizes) -> None:
    for k in range(E.NUM_COMMUNITIES):
        vector = np.load(indegree_path(folder, k))
        assert len(vector) == sizes[k], (k, len(vector), sizes[k])
        INDEGREE[k] = vector


# =============================================================================
# The one change: weighted choice of the kept reference
# =============================================================================

def keep_one_reference_weighted(R_I: list, network_outdegree: np.ndarray, rng: np.random.Generator):
    """Keep exactly one reference per focal (rows with no reference keep none), drawn with
    p_r proportional to INDEGREE[k][r]. Integer arithmetic: u ~ U{0..W-1}, pick the first r whose
    cumulative weight exceeds u. Returns the thinned R_I (same shapes) and diagnostics."""
    num_focal = len(network_outdegree)
    rows, ks, cols = [], [], []
    for k, R_Ik in enumerate(R_I):
        coo = R_Ik.tocoo()
        rows.append(coo.row.astype(np.int64)); cols.append(coo.col.astype(np.int64))
        ks.append(np.full(coo.nnz, k, dtype=np.int64))
    rows, ks, cols = np.concatenate(rows), np.concatenate(ks), np.concatenate(cols)
    order = np.lexsort((cols, ks, rows))              # deterministic order within each focal
    rows, ks, cols = rows[order], ks[order], cols[order]
    weights = np.empty(len(rows), dtype=np.int64)
    for k in np.unique(ks):
        sel = ks == k
        weights[sel] = INDEGREE[int(k)][cols[sel]]
    if len(weights) and weights.min() <= 0:
        raise ValueError('a reference has in-degree 0 although the focal cites it: '
                         'the in-degree files do not match the citation shards')
    counts = np.bincount(rows, minlength=num_focal)
    assert np.array_equal(counts, network_outdegree), 'R_I row counts != network_outdegree'
    totals = np.bincount(rows, weights=weights, minlength=num_focal).astype(np.int64)
    starts = np.concatenate([[0], np.cumsum(counts)[:-1]])
    cumulative = np.cumsum(weights)
    has_ref = counts > 0
    focal_idx = np.flatnonzero(has_ref)
    base = np.where(starts[focal_idx] > 0, cumulative[starts[focal_idx] - 1], 0)
    u = (rng.random(len(focal_idx)) * totals[focal_idx]).astype(np.int64)
    u = np.minimum(u, totals[focal_idx] - 1)           # guard the float edge u == W
    pick = np.searchsorted(cumulative, base + u, side='right')
    assert np.all(rows[pick] == focal_idx)
    kept_k, kept_col = ks[pick], cols[pick]
    thinned = []
    for k, R_Ik in enumerate(R_I):
        sel = kept_k == k
        thinned.append(csr_matrix((np.ones(int(sel.sum()), dtype=R_Ik.dtype),
                                   (focal_idx[sel], kept_col[sel])), shape=R_Ik.shape))
    keep_total = has_ref.astype(np.int64)
    ref_weight = np.zeros(num_focal, dtype=np.int64)
    ref_weight[focal_idx] = weights[pick]
    diagnostics = {'keep_total': keep_total,
                   'deleted_refs': (network_outdegree - keep_total).astype(np.int64),
                   'ref_weight': ref_weight,               # indeg of the kept reference
                   'ref_weight_sum': totals}               # sum of indeg over all references
    return thinned, diagnostics


# =============================================================================
# Tasks
# =============================================================================

def seed_folder(base: Path, run_date: str, seed: int) -> Path:
    return base / f'di-multi-{ALGORITHM}-{run_date}-seed-{seed}'


def batch_tag(i: int, a: int, b: int) -> str:
    return f'dscore-community-{i}-batch-{a:,}-{b:,}'


def check_run_config(folder: Path, config: dict) -> None:
    """Write run-config.json on first use; refuse a re-run whose batching/windows differ."""
    path = folder / 'run-config.json'
    if path.exists():
        old = json.loads(path.read_text())
        keys = ('algorithm', 'seed', 'batch_size', 'windows', 'rng_tag')
        if any(old.get(key) != config.get(key) for key in keys):
            raise SystemExit(f'ERROR: {path} has {old}, this run asks for {config}. Re-running with a '
                             'different batch size / windows would double-count papers; use a new RUN_DATE.')
        return
    tmp = folder / f'run-config.tmp-{os.getpid()}.json'
    tmp.write_text(json.dumps(config, indent=1))
    try:
        os.link(tmp, path)                             # atomic create-if-absent across instances
    except FileExistsError:
        pass
    tmp.unlink(missing_ok=True)
    check_run_config(folder, config)


def run_task(task) -> tuple[str, str]:
    (seed, i, a, b, windows, matrices_folder, paper_meta_folder, folder, work_folder, deadline) = task
    tag = batch_tag(i, a, b)
    label = f'seed-{seed}/{tag}'
    done, busy = folder / f'{tag}.done', folder / f'{tag}.busy'
    if done.exists():
        return label, 'skipped (done)'
    if deadline and time.time() > deadline:
        return label, 'skipped (deadline)'
    if not E.claim_busy(busy):
        return label, 'skipped (busy)'
    try:
        logger = E.prepare_logger(program_name=f'seed-{seed}-{tag}',
                                  log_file=work_folder / f'seed-{seed}-{tag}.log')
        rng = np.random.default_rng(np.random.SeedSequence([seed, i, a, RNG_TAG]))
        result = compute_batch(logger, i, np.arange(a, b, dtype=E.LOCALID_TYPE), windows,
                               matrices_folder, paper_meta_folder, rng)
        if result is not None and len(result):
            tmp = folder / f'{tag}.tmp-{os.getpid()}.parquet'
            result.to_parquet(tmp, index=True)
            os.replace(tmp, folder / f'{tag}.parquet')
        done.touch(exist_ok=True)
        busy.unlink(missing_ok=True)
        return label, f'ok ({0 if result is None else len(result)} rows)'
    except Exception as error:                          # noqa: BLE001 — logged, flag cleared, retried later
        busy.unlink(missing_ok=True)
        return label, f'error: {error!r}'


def compute_batch(logger, i, ego_local_ids, windows, matrices_folder, paper_meta_folder, rng):
    """Stage E's compute_multiwindow_disrupt with algorithm='algo1w'; the wrapper draws from `rng`."""
    global TASK_RNG
    TASK_RNG = rng
    try:
        return E.compute_multiwindow_disrupt(logger=logger, ego_community_i=i, ego_local_ids=ego_local_ids,
                                             windows=windows, citation_matrices_folder=matrices_folder,
                                             paper_meta_folder=paper_meta_folder, algorithm=ALGORITHM,
                                             replicate_seed=0)
    finally:
        TASK_RNG = None


def list_tasks(seeds, sizes, batch_size, windows, args, deadline, communities):
    tasks = []
    for seed in seeds:
        folder = seed_folder(args.dscore_base, args.run_date, seed)
        present = {entry.name for entry in os.scandir(folder)}          # one listing per seed, not 1 stat per task
        seed_tasks = []
        for i in communities:
            if f'dscore-community-{i}.done' in present:                 # consolidated by a collector
                continue
            for a in range(0, sizes[i], batch_size):
                b = min(a + batch_size, sizes[i])
                tag = batch_tag(i, a, b)
                if f'{tag}.done' in present:
                    continue
                if f'{tag}.busy' in present and E.busy_is_fresh(folder / f'{tag}.busy'):
                    continue
                seed_tasks.append((seed, i, a, b, windows, args.citation_matrices_folder,
                                   args.paper_meta_folder, folder, args.work_folder, deadline))
        random.shuffle(seed_tasks)                                       # spread instances within a seed
        tasks.extend(seed_tasks)                                         # seed-major: seeds finish in order
    return tasks


def count_missing(seeds, sizes, batch_size, args) -> int:
    missing = 0
    for seed in seeds:
        folder = seed_folder(args.dscore_base, args.run_date, seed)
        present = {entry.name for entry in os.scandir(folder)} if folder.exists() else set()
        for i in range(E.NUM_COMMUNITIES):
            if f'dscore-community-{i}.done' in present:
                continue
            missing += sum(batch_tag(i, a, min(a + batch_size, sizes[i])) + '.done' not in present
                           for a in range(0, sizes[i], batch_size))
    return missing


def consolidate_seed(folder: Path, sizes, batch_size: int, logger) -> int:
    """Stage F's consolidation for one seed folder: each community whose batches are ALL .done is
    merged into dscore-community-<i>.parquet (atomic) + dscore-community-<i>.done, then its batch
    files are deleted — the layout Stage H2 / the 1D collectors read. A per-community .busy keeps
    two instances from consolidating the same community. Returns the number consolidated now."""
    merged_now = 0
    for i in range(E.NUM_COMMUNITIES):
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
            parts = [pd.read_parquet(folder / f'{tag}.parquet') for tag in tags
                     if (folder / f'{tag}.parquet').exists()]
            merged = pd.concat(parts, axis=0)
            assert merged.index.is_unique, f'{folder.name} community {i}: duplicate paper_id'
            tmp = folder / f'dscore-community-{i}.parquet.tmp-{os.getpid()}'
            merged.to_parquet(tmp, index=True)
            os.replace(tmp, folder / f'dscore-community-{i}.parquet')
            done.touch()
            for tag in tags:
                for suffix in ('.parquet', '.done', '.busy'):
                    (folder / f'{tag}{suffix}').unlink(missing_ok=True)
            merged_now += 1
            logger.info(f'consolidated {folder.name} community {i}: {len(tags)} batches, {len(merged):,} rows')
        finally:
            busy.unlink(missing_ok=True)
    return merged_now


def smoke_check(args, seeds, sizes, logger) -> bool:
    """Server smoke test: compare what this run wrote with the production data already on disk.

    For every paper of every finished batch in the (small) smoke run:
      * ita + tau at diInf (sons of F, independent of the drawn reference) == the nature2019 run's;
      * network_outdegree == the nature2019 run's (same shards, same focal filter);
      * tau + kappa + 1 == ref_weight == in-degree of the drawn reference (papers with a reference);
      * papers with no in-network reference: D_diInf == 1 if cited, NaN if not;
      * mean D of the smoke draws vs the uniform 30-seed mean 1D cache: reported, not tested
        (different estimands — weighted must sit BELOW uniform on average, as in the earlier run)."""
    nature = sorted(f for f in args.reference_dscore_base.glob('di-multi-nature2019-*')
                    if (f / 'dscore-community-0.done').exists() or (f / 'dscore-community-0.parquet').exists())
    if not nature:
        print(f'FAIL  no consolidated di-multi-nature2019-* under {args.reference_dscore_base}')
        return False
    nature = nature[-1]
    print(f'INFO  reference run: {nature}')
    ok = True
    frames = []
    for seed in seeds:
        folder = seed_folder(args.dscore_base, args.run_date, seed)
        for path in sorted(folder.glob('dscore-community-*.parquet')):
            frames.append(pd.read_parquet(path).assign(seed=seed))
    if not frames:
        print(f'FAIL  no output parquet under {args.dscore_base}')
        return False
    K = pd.concat(frames)
    print(f'INFO  smoke draws: {len(K):,} paper-draws over {K.index.nunique():,} papers')
    for i in sorted({int(c) for c in (K.index.to_numpy() % E.NUM_COMMUNITIES)}):
        ref = pd.read_parquet(nature / f'dscore-community-{i}.parquet',
                              columns=['ita_diInf', 'tau_diInf', 'network_outdegree'])
        sub = K[K.index.to_numpy() % E.NUM_COMMUNITIES == i]
        joined = sub.join(ref, how='left', rsuffix='_nature')
        missing = int(joined['network_outdegree_nature'].isna().sum())
        cit = (joined['ita_diInf'] + joined['tau_diInf']).to_numpy(float)
        cit_ref = (joined['ita_diInf_nature'] + joined['tau_diInf_nature']).to_numpy(float)
        ok &= _report(f'community {i}: every smoke paper is in the nature2019 run', missing == 0, f'({missing} missing)')
        ok &= _report(f'community {i}: ita+tau (diInf) == nature2019', np.array_equal(cit, cit_ref, equal_nan=True))
        ok &= _report(f'community {i}: network_outdegree == nature2019',
                      np.array_equal(joined['network_outdegree'].to_numpy(), joined['network_outdegree_nature'].to_numpy()))
    has = K['network_outdegree'] > 0
    ident = (K.loc[has, 'tau_diInf'] + K.loc[has, 'kappa_diInf'] + 1 == K.loc[has, 'ref_weight']).all()
    ok &= _report('tau + kappa + 1 == in-degree of the drawn reference', bool(ident), f'({int(has.sum()):,} draws)')
    zero = K[~has]
    expect = np.where(zero['ita_diInf'] + zero['tau_diInf'] > 0, 1.0, np.nan)
    ok &= _report('no in-network reference -> D = 1 if cited, NaN if not',
                  np.array_equal(zero['D_diInf'].to_numpy(float), expect, equal_nan=True), f'({len(zero):,} draws)')
    if args.mean_1d_cache and args.mean_1d_cache.is_dir():
        means = []
        for i in sorted({int(c) for c in (K.index.to_numpy() % E.NUM_COMMUNITIES)}):
            path = args.mean_1d_cache / f'dscore-community-{i}.parquet'
            if path.exists():
                means.append(pd.read_parquet(path, columns=['D_diInf']))
        if means:
            uniform = pd.concat(means)['D_diInf']
            weighted = K.groupby(level=0)['D_diInf'].mean()
            both = weighted.index.intersection(uniform.dropna().index)
            print(f'INFO  {len(both):,} papers: mean weighted draw {weighted.loc[both].mean():.4f} vs uniform 30-seed mean '
                  f'{uniform.loc[both].mean():.4f} (weighted should be lower: popular references inflate the denominator)')
    print('SMOKE CHECK PASSED' if ok else 'SMOKE CHECK FAILED')
    return ok


def _report(name, ok, detail=''):
    print(f"{'PASS' if ok else 'FAIL'}  {name} {detail}", flush=True)
    return bool(ok)


def parse_seeds(text: str):
    seeds = []
    for part in text.split(','):
        if '-' in part:
            lo, hi = part.split('-'); seeds.extend(range(int(lo), int(hi) + 1))
        else:
            seeds.append(int(part))
    return sorted(set(seeds))


def main() -> None:
    parser = argparse.ArgumentParser(description='Stage K: weighted 1D (reference drawn proportional to in-network in-degree).')
    parser.add_argument('--mode', choices=['indegree', 'sample', 'status', 'consolidate', 'check'], default='sample')
    parser.add_argument('--stage-e-module', type=Path, required=True)
    parser.add_argument('--citation_matrices_folder', type=Path, required=True)
    parser.add_argument('--paper_meta_folder', type=Path, required=True)
    parser.add_argument('--pub-year-folder', type=Path, required=True)
    parser.add_argument('--community-sizes-file', type=Path, required=True)
    parser.add_argument('--indegree-folder', type=Path, required=True)
    parser.add_argument('--dscore-base', type=Path, required=True)
    parser.add_argument('--run-date', type=str, required=True, help='Fixes the output folder names; keep it across re-runs.')
    parser.add_argument('--seeds', type=str, default='0-29')
    parser.add_argument('--windows', type=str, default='inf')
    parser.add_argument('--batch_size', type=int, default=50_000)
    parser.add_argument('--cpus', type=int, default=1)
    parser.add_argument('--stale-busy-seconds', type=int, default=3600)
    parser.add_argument('--deadline-epoch', type=float, default=0.0)
    parser.add_argument('--work-folder', type=Path, required=True)
    parser.add_argument('--communities', type=str, default='', help='subset, e.g. 0 or 0-9 (default all; smoke tests)')
    parser.add_argument('--max-tasks', type=int, default=0, help='stop after this many batches (smoke tests; 0 = all)')
    parser.add_argument('--reference-dscore-base', type=Path, default=None,
                        help='--mode=check: folder holding the production di-multi-nature2019-* run')
    parser.add_argument('--mean-1d-cache', type=Path, default=None, help='--mode=check: uniform 30-seed mean (reported only)')
    args = parser.parse_args()

    load_stage_e(args.stage_e_module)
    E.PUB_YEAR_FOLDER = args.pub_year_folder
    E.COMMUNITY_SIZES_FILE = args.community_sizes_file
    E.STALE_BUSY_SECONDS = args.stale_busy_seconds
    sizes = E.load_community_sizes()
    assert len(sizes) == E.NUM_COMMUNITIES
    args.work_folder.mkdir(parents=True, exist_ok=True)
    args.indegree_folder.mkdir(parents=True, exist_ok=True)
    logger = E.prepare_logger(program_name='stage-k', log_file=args.work_folder / f'stage-k-{args.mode}-{os.getpid()}.log')
    seeds = parse_seeds(args.seeds)
    communities = list(range(E.NUM_COMMUNITIES))
    if args.communities:
        lo, _, hi = args.communities.partition('-')
        communities = list(range(int(lo), int(hi or lo) + 1))
    windows = [float('inf') if token.strip().lower() in ('inf', '+inf') else float(token)
               for token in args.windows.split(',')]

    import multiprocessing as mp
    from concurrent.futures import ProcessPoolExecutor, as_completed
    from concurrent.futures.process import BrokenProcessPool
    ctx = mp.get_context('fork')

    if args.mode == 'status':
        print(f'indegree complete: {indegree_complete(args.indegree_folder)}')
        print(f'missing batches over seeds {args.seeds}: {count_missing(seeds, sizes, args.batch_size, args):,}')
        return

    if args.mode == 'check':
        raise SystemExit(0 if smoke_check(args, seeds, sizes, logger) else 1)

    if args.mode == 'consolidate':
        total = sum(consolidate_seed(seed_folder(args.dscore_base, args.run_date, seed), sizes,
                                     args.batch_size, logger)
                    for seed in seeds if seed_folder(args.dscore_base, args.run_date, seed).exists())
        logger.info(f'consolidated {total} community-seed pairs')
        print(f'consolidated {total} community-seed pairs')
        return

    if args.mode == 'indegree':
        ks = list(range(E.NUM_COMMUNITIES)); random.shuffle(ks)
        with ProcessPoolExecutor(max_workers=args.cpus, mp_context=ctx) as pool:
            futures = {pool.submit(compute_indegree_k, k, args.citation_matrices_folder,
                                   args.indegree_folder, sizes): k for k in ks}
            for fut in as_completed(futures):
                logger.info(f'[indegree] k={futures[fut]}: {fut.result()}')
        logger.info(f'in-degree complete: {indegree_complete(args.indegree_folder)}')
        return

    if not indegree_complete(args.indegree_folder):
        raise SystemExit(f'ERROR: in-degree files incomplete in {args.indegree_folder}; run --mode=indegree first.')
    load_indegree(args.indegree_folder, sizes)                    # before fork: shared copy-on-write
    E.archive_script(script_file=__file__, logger=logger, archive_folder=args.work_folder)
    for seed in seeds:
        folder = seed_folder(args.dscore_base, args.run_date, seed)
        for attempt in range(12):                                  # GPFS mkdir races, as in Stage E
            try:
                folder.mkdir(parents=True, exist_ok=True); break
            except OSError:
                if folder.is_dir():
                    break
                time.sleep(min(1 + attempt, 5))
        check_run_config(folder, {'algorithm': ALGORITHM, 'seed': seed, 'batch_size': args.batch_size,
                                  'windows': args.windows, 'rng_tag': RNG_TAG,
                                  'stage_e_module': args.stage_e_module.name,
                                  'indegree_folder': str(args.indegree_folder)})
    tasks = list_tasks(seeds, sizes, args.batch_size, windows, args, args.deadline_epoch, communities)
    if args.max_tasks:
        tasks = tasks[:args.max_tasks]
    logger.info(f'algorithm={ALGORITHM} seeds={args.seeds} windows={windows} batch_size={args.batch_size:,} '
                f'cpus={args.cpus} tasks={len(tasks):,} deadline={args.deadline_epoch}')
    with ProcessPoolExecutor(max_workers=args.cpus, mp_context=ctx) as pool:
        futures = [pool.submit(run_task, task) for task in tasks]
        try:
            for fut in as_completed(futures):
                label, status = fut.result()
                if status != 'skipped (deadline)':
                    logger.info(f'[batch] {label}: {status}')
        except BrokenProcessPool:
            logger.error('worker died (likely OOM-killed); aborting this instance — its .busy goes stale '
                         'and another instance / a re-run retries the batch')
    logger.info(f'instance finished; batches still missing: {count_missing(seeds, sizes, args.batch_size, args):,}')


if __name__ == '__main__':
    main()
