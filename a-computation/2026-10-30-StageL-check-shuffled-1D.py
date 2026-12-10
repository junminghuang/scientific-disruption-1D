#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 2026-10-30-StageL-check-shuffled-1D.py
"""Alignment and sanity check of a Stage L run (exact 1D on a SHUFFLED replica) against the Stage E
shuffledDI run of the SAME replica (di-multi-{shuffledDI,algo5}-<date>-replica-<R>, consolidated).

Reads one community at a time. Works on a finished run (dscore-community-<i>.parquet) and on a smoke
run (exactJ-*.parquet batch files; pass --communities and omit --require-complete).

FAIL = hard error, INFO = reported only:
  1  (--require-complete) 100 consolidated communities, no exactJ-* batch file left; every requested window
     present in the schema (oneDu_<w>, oneDwc_<w>, citers_<w>).
  2  same paper set as the shuffledDI run of this replica (same Stage E focal filter, same meta).
  3  citers_diInf == shuffledDI ita_diInf + tau_diInf; network_outdegree identical. The two runs read the
     same shuffled shards, so this is exact, not approximate.
  4  the null signature: sum(tau) / sum(ita+tau+kappa) of the shuffledDI run < 1e-4 (A10 measured <= 7e-6).
     Documents that N_B ~ 0 in the null, which the 1D_null = E_r[c/(c+K_r)] reading relies on.
  5  internal consistency at every window: oneDu and oneDwc defined for the same papers; both in [-1, 1];
     nref_defined <= network_outdegree; no in-network reference -> NaN; finite-window citers <= citers_diInf.
  INFO  in-degree preservation: max |indeg_shuffled - indeg_real| over the checked communities (needs both
        --shuffled-indegree-folder and --real-indegree-folder).
  INFO  the pre-registered prediction at diInf, pooled over the checked communities and restricted to
        focals with 10 <= c < 20 (one citation stratum): mean oneDu for reflen 5-9 vs 20-49 (expected equal)
        and mean shuffledDI D for the same two groups (expected to fall). A readout, not a test.

    python3 2026-10-30-StageL-check-shuffled-1D.py --shuffled-1d-folder <Stage L out> --dscore-base <dscore>
        --replica 0 [--communities 0] [--require-complete] [--report check.json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ALL_WINDOWS = ['di2', 'di5', 'di10', 'di20', 'di30', 'diInf']
NUM_COMMUNITIES = 100
_DATE = r'\d{4}-\d{2}-\d{2}'


def shuffled_di_folder(base: Path, replica: int) -> Path:
    cands = []
    for name in ('shuffledDI', 'algo5'):                      # 'algo5' = the pre-2026-08-15 folder spelling
        for d in base.glob(f'di-multi-{name}-*-replica-{replica}'):
            m = re.fullmatch(rf'di-multi-{name}-({_DATE})-replica-{replica}', d.name)
            if d.is_dir() and m and (any(d.glob('dscore-community-*.parquet'))):
                cands.append((m.group(1), d))
    if not cands:
        raise SystemExit(f'FAIL  no di-multi-{{shuffledDI,algo5}}-<date>-replica-{replica} with dscore parquets under {base}')
    return sorted(cands)[-1][1]


def load_reference(folder: Path, i: int, columns) -> pd.DataFrame:
    """shuffledDI community i: the consolidated parquet, or its batch shards if Stage F never compacted it."""
    consolidated = folder / f'dscore-community-{i}.parquet'
    if consolidated.exists():
        N = pd.read_parquet(consolidated, columns=columns)
    else:
        shards = sorted(folder.glob(f'dscore-community-{i}-batch-*.parquet'))
        if not shards:
            raise SystemExit(f'FAIL  shuffledDI community {i}: neither consolidated parquet nor batch shards in {folder}')
        N = pd.concat([pd.read_parquet(s, columns=columns) for s in shards])
    N.index = N.index.astype('int64')
    return N


def load_stage_l(folder: Path, communities) -> pd.DataFrame:
    parts = []
    for i in communities:
        consolidated = folder / f'dscore-community-{i}.parquet'
        if consolidated.exists():
            parts.append(pd.read_parquet(consolidated))
        else:
            parts += [pd.read_parquet(p) for p in sorted(folder.glob(f'exactJ-community-{i}-batch-*.parquet'))]
    if not parts:
        return pd.DataFrame()
    J = pd.concat(parts)
    J.index = J.index.astype('int64')
    return J


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--shuffled-1d-folder', type=Path, required=True, help='Stage L output (replica folder)')
    ap.add_argument('--dscore-base', type=Path, required=True, help='holds di-multi-{shuffledDI,algo5}-*-replica-<R>')
    ap.add_argument('--replica', type=int, default=0)
    ap.add_argument('--windows', type=str, default='diInf', help='Stage L is inf-only; the null has no time axis')
    ap.add_argument('--communities', type=str, default='', help='e.g. 0 or 0-9 (default all 100)')
    ap.add_argument('--require-complete', action='store_true', help='finished run: 100 .done, no batch files')
    ap.add_argument('--shuffled-indegree-folder', type=Path, default=None)
    ap.add_argument('--real-indegree-folder', type=Path, default=None)
    ap.add_argument('--report', type=Path, default=None, help='write a JSON summary here')
    ap.add_argument('--num-communities', type=int, default=100, help='tests only')
    args = ap.parse_args()
    global NUM_COMMUNITIES
    NUM_COMMUNITIES = args.num_communities
    windows = [w.strip() for w in args.windows.split(',') if w.strip()]
    communities = list(range(NUM_COMMUNITIES))
    if args.communities:
        lo, _, hi = args.communities.partition('-')
        communities = list(range(int(lo), int(hi or lo) + 1))

    failures, report = [], {'folder': str(args.shuffled_1d_folder), 'replica': args.replica, 'communities': communities}

    def check(name, good, detail=''):
        print(f"{'PASS' if good else 'FAIL'}  {name} {detail}", flush=True)
        if not good:
            failures.append(name)
        report[name] = bool(good)

    def info(text):
        print(f'INFO  {text}', flush=True)

    # ---- 1 completeness / schema ----
    done = sorted(args.shuffled_1d_folder.glob('dscore-community-*.done'))
    left = sorted(args.shuffled_1d_folder.glob('exactJ-*'))
    if args.require_complete:
        check('1  100 consolidated communities, no batch files left', len(done) == NUM_COMMUNITIES and not left,
              f'({len(done)} .done, {len(left)} batch files)')
    probe = sorted(args.shuffled_1d_folder.glob('dscore-community-*.parquet')) or sorted(args.shuffled_1d_folder.glob('exactJ-*.parquet'))
    if not probe:
        print(f'FAIL  no parquet under {args.shuffled_1d_folder}'); return 1
    names = set(pq.read_schema(probe[0]).names)
    missing = [w for w in windows for c in ('oneDu', 'oneDwc', 'citers') if f'{c}_{w}' not in names]
    check('1b requested windows present (oneDu, oneDwc, citers)', not missing, f'(missing: {missing})')
    if missing:
        return 1
    ref_folder = shuffled_di_folder(args.dscore_base, args.replica)
    info(f'Stage L run : {args.shuffled_1d_folder}')
    info(f'shuffledDI  : {ref_folder}')
    report['shuffledDI_folder'] = str(ref_folder)

    bad_by_community, tau_num, tau_den = {}, 0.0, 0.0
    pred = {'oneDu_short': [], 'oneDu_long': [], 'D_short': [], 'D_long': []}
    corr_parts = []
    indeg_max, indeg_n = 0, 0
    for i in communities:
        J = load_stage_l(args.shuffled_1d_folder, [i])
        if J.empty:
            bad_by_community[i] = ['no Stage L parquet']; continue
        N = load_reference(ref_folder, i, ['D_diInf', 'ita_diInf', 'tau_diInf', 'kappa_diInf', 'network_outdegree', 'reflen'])
        bad = []
        # ---- 2 paper set ----
        smoke_subset = not args.require_complete
        if not J.index.is_unique:
            bad.append('duplicate paper ids')
        missing_in_ref = J.index.difference(N.index)
        if len(missing_in_ref):
            bad.append(f'{len(missing_in_ref):,} papers absent from shuffledDI')
        if not smoke_subset and len(N.index.difference(J.index)):
            bad.append(f'{len(N.index.difference(J.index)):,} shuffledDI papers absent from Stage L')
        R = N.reindex(J.index)
        # ---- 3 citers / outdegree ----
        if not np.array_equal(J['citers_diInf'].to_numpy(float), (R['ita_diInf'] + R['tau_diInf']).to_numpy(float), equal_nan=True):
            bad.append('citers_diInf != ita+tau')
        if not np.array_equal(J['network_outdegree'].to_numpy(float), R['network_outdegree'].to_numpy(float), equal_nan=True):
            bad.append('network_outdegree differs')
        # ---- 4 null signature (whole community of the reference run) ----
        tau_num += float(N['tau_diInf'].sum()); tau_den += float((N['ita_diInf'] + N['tau_diInf'] + N['kappa_diInf']).sum())
        # ---- 5 internal ----
        for w in windows:
            u, v = J[f'oneDu_{w}'].to_numpy(float), J[f'oneDwc_{w}'].to_numpy(float)
            if not np.array_equal(np.isnan(u), np.isnan(v)):
                bad.append(f'defined sets differ {w}')
            if np.nanmax(np.abs(np.r_[u, v, 0.0])) > 1 + 1e-12:
                bad.append(f'range {w}')
            if (J[f'nref_defined_{w}'] > J['network_outdegree']).any():
                bad.append(f'nref_defined > outdegree {w}')
            if w != 'diInf':
                cw, ci = J[f'citers_{w}'].to_numpy(float), J['citers_diInf'].to_numpy(float)
                ok = np.isfinite(cw)
                if (cw[ok] > ci[ok] + 1e-9).any():
                    bad.append(f'citers_{w} > citers_diInf')
        zero = J['network_outdegree'] == 0
        if zero.any() and J.loc[zero, [f'oneDu_{w}' for w in windows] + [f'oneDwc_{w}' for w in windows]].notna().any().any():
            bad.append('no-reference papers not NaN')
        # ---- INFO prediction readout (diInf; one citation stratum) ----
        c = J['citers_diInf'].to_numpy(float); L = J['reflen'].to_numpy(float)
        u = J['oneDu_diInf'].to_numpy(float); d = R['D_diInf'].to_numpy(float)
        strat = (c >= 10) & (c < 20) & np.isfinite(u) & np.isfinite(d)
        short, long_ = strat & (L >= 5) & (L <= 9), strat & (L >= 20) & (L <= 49)
        pred['oneDu_short'].append(u[short]); pred['oneDu_long'].append(u[long_])
        pred['D_short'].append(d[short]); pred['D_long'].append(d[long_])
        fin = np.isfinite(u) & (c > 0)
        if fin.sum() > 100:
            corr_parts.append((np.corrcoef(u[fin], np.log(c[fin]))[0, 1], int(fin.sum())))
        # ---- INFO in-degree ----
        if args.shuffled_indegree_folder and args.real_indegree_folder:
            a, b = (args.shuffled_indegree_folder / f'indegree-{i:02d}.npy'), (args.real_indegree_folder / f'indegree-{i:02d}.npy')
            if a.exists() and b.exists():
                diff = np.abs(np.load(a).astype(np.int64) - np.load(b).astype(np.int64))
                indeg_max = max(indeg_max, int(diff.max(initial=0))); indeg_n += int((diff > 0).sum())
        bad_by_community[i] = bad
        print(f"{'PASS' if not bad else 'FAIL'}  community {i}: {len(J):,} papers" + (f'  BAD: {"; ".join(bad)}' if bad else ''), flush=True)

    n_bad = sum(1 for b in bad_by_community.values() if b)
    check('2-3-5 every checked community: paper set, citers == ita+tau, outdegree, internal consistency',
          n_bad == 0, f'({n_bad} of {len(communities)} communities failed)')
    share = tau_num / tau_den if tau_den else float('nan')
    check('4  null signature: sum(tau)/sum(ita+tau+kappa) < 1e-4 in the shuffledDI run', share < 1e-4, f'({share:.2e})')
    report['tau_share'] = share
    if indeg_n or indeg_max:
        info(f'in-degree shuffled vs real over checked communities: max |diff| = {indeg_max}, papers differing = {indeg_n:,}')
    elif args.shuffled_indegree_folder and args.real_indegree_folder:
        info('in-degree shuffled vs real: identical on the checked communities')
    if corr_parts:
        w = np.array([n for _, n in corr_parts], float); r = np.array([r for r, _ in corr_parts])
        info(f'corr(oneDu_diInf, log c) paper-weighted over communities: {np.average(r, weights=w):+.3f} (the c channel; expected > 0)')
    us, ul = np.concatenate(pred['oneDu_short']), np.concatenate(pred['oneDu_long'])
    ds, dl = np.concatenate(pred['D_short']), np.concatenate(pred['D_long'])
    if len(us) and len(ul):
        info(f'prediction readout, 10 <= c < 20, diInf: oneDu reflen 5-9 {us.mean():.4f} (n={len(us):,}) vs 20-49 {ul.mean():.4f} '
             f'(n={len(ul):,}) [expected equal]; shuffledDI D {ds.mean():.5f} vs {dl.mean():.5f} [expected to fall]')
        report['prediction'] = {'oneDu_reflen_5_9': float(us.mean()), 'oneDu_reflen_20_49': float(ul.mean()),
                                'D_reflen_5_9': float(ds.mean()), 'D_reflen_20_49': float(dl.mean()),
                                'n_short': int(len(us)), 'n_long': int(len(ul))}
    report['failures'] = failures
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2, default=str))
    print('CHECK PASSED' if not failures else f'CHECK FAILED: {failures}')
    return 0 if not failures else 1


if __name__ == '__main__':
    sys.exit(main())
