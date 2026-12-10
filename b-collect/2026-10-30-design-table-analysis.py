#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 2026-10-30-design-table-analysis.py
"""Execute the 2026-10-30 statistical-analysis design table (rows a-k and their contrasts) on the Stage M output.

Input : data-intermediate/evaluation/2026-10-30/di-<source>-diInf-long.csv  (5-level Stage M aggregates:
        domain x pub_decade x teamsize_group x reflen_group x citation_group; citation_group = in-network
        citers c = ita+tau at diInf, the 20 disrupt.yaml bins plus a '0' bin)
Output: <this folder>/2026-10-30-design-table-analysis/2026-10-30-*.csv|pdf|json

Sources and design-table rows
    a  real DI            nature2019                 g = a | c          3D: a | (L, c) vs T
    b  null DI            shuffledDI (10 replicas; replica-0 is the paired one)   h = b | c
    c  balancing DI       algo4 (team-size axis only)                              i = c | c
    d  real 1D            1Du exact uniform (1Dwc exact weighted as secondary)     j = d | c
    e  null 1D            shuffled1Du replica-0 (shuffled1Dwc secondary)           k = e | c
    f  balancing + 1D     not run: algo4 o algo1 == algo1 in distribution (theorem)

Cohort (the standing rulings): diInf window, pub_year <= 2019 (pub_decade <= 2010, exact at the decade
boundary), reflen 5..50 (single-value bins; the 51+ coarse bins are dropped), c >= 1 (the c = 0 bin has
DI = 1D = 0 identically and is reported separately), count-weighted over domain x decade.

Estimators
    unconditional curve      count-weighted mean of mean_D per axis bin
    c-stratified ("| c")     weighted least squares of cell means on x with a fixed effect per c stratum
                             (within transformation; exact WLS). Reported as a slope per doubling of reflen or
                             per author, with a SE propagated from the cells' std_D/sqrt(n), and as a
                             "fixed-effect curve": the weighted average over strata of (y_{s,x} - ybar_s).
    decomposition            unconditional slope = within-stratum slope (what survives at fixed c)
                             + composition (how much of the slope the c channel carries)
    3D ("| (L, c)")          the same with a fixed effect per (reflen bin x c bin) cell, team-size axis
    eta^2                    among (L, c) cells: weighted share of between-cell variance explained by c
                             alone / by L alone (is the null 1D a function of c only?)

Reading rule from the design table: channels are switches, not addends; only within-stratum contrasts are
subtractive. Unstratified contrasts (a vs d, a vs c, b vs e, d vs e) are compared by sign and shape only.

    PYTHONPATH=<pylib> python3 2026-10-30-design-table-analysis.py [--stat-date 2026-10-30]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
TODAY = '2026-10-30'
PREFIX = f'{TODAY}-'

MAX_PUB_DECADE = 2010          # keep pub_year <= 2019
REFLEN_MIN, REFLEN_MAX = 5, 50
WINDOW = 'diInf'
C_LABELS = ['1', '2', '3', '4', '5', '6', '7-8', '9-10', '11-12', '13-15', '16-18', '19-22', '23-26',
            '27-31', '32-38', '39-48', '49-62', '63-86', '87-140', '141+']
TEAM_X = {str(i): i for i in range(1, 10)}          # 10, 11-12, ... -> 10 ('10+')

SOURCES = {                                        # key -> (file stem, design row, role)
    'a_DI':       ('di-nature2019-diInf-long.csv',            'a', 'real DI (nature2019)'),
    'b_nullDI':   ('di-shuffledDI-diInf-long.csv',            'b', 'null DI, mean of 10 replicas'),
    'b0_nullDI':  ('di-shuffledDI-diInf-replica-0-long.csv',  'b', 'null DI, replica-0 (paired with e)'),
    'c_balDI':    ('di-algo4-diInf-long.csv',                 'c', 'balancing DI (algo4)'),
    'd_1Du':      ('di-1Du-diInf-long.csv',                   'd', 'real 1D, exact uniform'),
    'd_1Dwc':     ('di-1Dwc-diInf-long.csv',                  'd', 'real 1D, exact weighted'),
    'e_null1Du':  ('di-shuffled1Du-diInf-replica-0-long.csv', 'e', 'null 1D uniform, replica-0'),
    'e_null1Dwc': ('di-shuffled1Dwc-diInf-replica-0-long.csv', 'e', 'null 1D weighted, replica-0'),
}
REPLICA_FILES = [f'di-shuffledDI-diInf-replica-{r}-long.csv' for r in range(10)]

USECOLS = ['domain', 'pub_decade', 'teamsize_group', 'reflen_group', 'citation_group',
           'mean_D', 'std_D', 'mean_citers', 'count']
DTYPES = {'domain': str, 'teamsize_group': str, 'reflen_group': str, 'citation_group': str}


# ---------------------------------------------------------------- loading

def bin_low(label: str) -> int:
    return int(str(label).split('-')[0].rstrip('+'))


def load(path: Path, keep_zero_c: bool = False) -> pd.DataFrame:
    df = pd.read_csv(path, usecols=USECOLS, dtype=DTYPES)
    df = df[(df['count'] > 0) & df['mean_D'].notna()]
    df = df[df['pub_decade'] <= MAX_PUB_DECADE]
    rl = df['reflen_group'].map(bin_low)
    single = ~df['reflen_group'].str.contains('-|\\+', regex=True)
    df = df[(rl >= REFLEN_MIN) & (rl <= REFLEN_MAX) & single]
    if not keep_zero_c:
        df = df[df['citation_group'] != '0']
    df = df.copy()
    df['L'] = df['reflen_group'].astype(int)
    df['T'] = df['teamsize_group'].map(lambda s: TEAM_X.get(s, 10))
    df['c_idx'] = df['citation_group'].map({lab: i for i, lab in enumerate(C_LABELS)})
    df['std_D'] = df['std_D'].fillna(0.0)
    df.loc[~np.isfinite(df['std_D']) | (df['count'] <= 1), 'std_D'] = 0.0    # Stage F writes inf/NaN std for n=1 cells
    df['n'] = df['count'].astype(float)
    # pooled second moment so that groups can be merged exactly: sum n*(s^2 + m^2)
    df['m2'] = df['n'] * (df['std_D'] ** 2 + df['mean_D'] ** 2)
    df['nm'] = df['n'] * df['mean_D']
    df['nc'] = df['n'] * df['mean_citers'].fillna(0.0)
    return df


def agg(df: pd.DataFrame, keys) -> pd.DataFrame:
    g = df.groupby(keys, observed=True)[['n', 'nm', 'm2', 'nc']].sum()
    out = pd.DataFrame(index=g.index)
    out['n'] = g['n']
    out['y'] = g['nm'] / g['n']
    var = (g['m2'] / g['n'] - out['y'] ** 2).clip(lower=0)
    out['se'] = np.sqrt(var / g['n'])
    out['c_mean'] = g['nc'] / g['n']
    return out.reset_index()


# ---------------------------------------------------------------- estimators

def wls_slope(x, y, w, se=None):
    """Weighted least squares slope of y on x; SE propagated from independent cell SEs (if given)."""
    x, y, w = map(np.asarray, (x, y, w))
    xm = np.average(x, weights=w)
    xt = x - xm
    denom = np.sum(w * xt ** 2)
    if denom <= 0:
        return np.nan, np.nan
    coef = w * xt / denom
    beta = float(np.sum(coef * y))
    sb = float(np.sqrt(np.sum(coef ** 2 * np.asarray(se) ** 2))) if se is not None else np.nan
    return beta, sb


def fe_slope(cells: pd.DataFrame, x: str, strata) -> tuple:
    """WLS slope of y on x with one fixed effect per stratum (within transformation; exact). Returns
    (beta, se, n_strata). `cells` has columns y, n, se and the stratum columns."""
    d = cells.copy()
    g = d.groupby(strata, observed=True)
    d['xt'] = d[x] - g[x].transform(lambda v: np.average(v, weights=d.loc[v.index, 'n']))
    denom = float(np.sum(d['n'] * d['xt'] ** 2))
    if denom <= 0:
        return np.nan, np.nan, 0
    coef = d['n'] * d['xt'] / denom
    beta = float(np.sum(coef * d['y']))               # sum_{i in s} coef_i = 0, so the FE cancels exactly
    sb = float(np.sqrt(np.sum(coef ** 2 * d['se'] ** 2)))
    return beta, sb, g.ngroups


def fe_curve(cells: pd.DataFrame, x: str, strata) -> pd.DataFrame:
    """Fixed-effect curve: weighted mean over strata of (y_{s,x} - ybar_s), per x. Level is arbitrary
    (deviations), so the curve is reported relative to its first x value as well."""
    d = cells.copy()
    g = d.groupby(strata, observed=True)
    d['dev'] = d['y'] - g['y'].transform(lambda v: np.average(v, weights=d.loc[v.index, 'n']))
    d['ndev'] = d['n'] * d['dev']
    d['nse2'] = (d['n'] * d['se']) ** 2
    out = d.groupby(x)[['n', 'ndev', 'nse2']].sum()
    out['fe'] = out['ndev'] / out['n']
    out['fe_se'] = np.sqrt(out['nse2']) / out['n']
    out['fe_rel'] = out['fe'] - out['fe'].iloc[0]
    return out[['n', 'fe', 'fe_se', 'fe_rel']].reset_index()


def endpoints(curve: pd.DataFrame, x: str, lo, hi) -> tuple:
    """Count-weighted level over x in [lo[0], lo[1]] and in [hi[0], hi[1]]."""
    def level(rng):
        s = curve[(curve[x] >= rng[0]) & (curve[x] <= rng[1])]
        return float(np.average(s['y'], weights=s['n'])) if len(s) else np.nan
    return level(lo), level(hi)


def eta2(cells: pd.DataFrame, factors: dict) -> dict:
    """Weighted share of between-cell variance of y explained by each factor set (one-way means)."""
    w = cells['n']; y = cells['y']
    ybar = np.average(y, weights=w)
    sst = float(np.sum(w * (y - ybar) ** 2))
    out = {}
    for name, cols in factors.items():
        means = cells.groupby(cols, observed=True).apply(lambda d: np.average(d['y'], weights=d['n']), include_groups=False)
        fitted = cells.set_index(cols).index.map(means.to_dict()) if isinstance(cols, str) else \
            pd.MultiIndex.from_frame(cells[cols]).map(means.to_dict())
        fitted = np.asarray(fitted, dtype=float)
        out[name] = 1.0 - float(np.sum(w * (y - fitted) ** 2)) / sst if sst > 0 else np.nan
    return out


# ---------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--stat-date', default='2026-10-30')
    ap.add_argument('--out', type=Path, default=HERE / f'{PREFIX}design-table-analysis')
    args = ap.parse_args()
    stat = ROOT / 'data-intermediate' / 'evaluation' / args.stat_date
    out = args.out; out.mkdir(parents=True, exist_ok=True)

    def save(df: pd.DataFrame, name: str):
        p = out / f'{PREFIX}{name}.csv'; df.to_csv(p, index=False, float_format='%.6g'); print(f'wrote {p.name}')

    data = {k: load(stat / f) for k, (f, _, _) in SOURCES.items()}
    zero_c = {k: load(stat / f, keep_zero_c=True) for k, (f, _, _) in SOURCES.items() if k in ('a_DI', 'd_1Du', 'b0_nullDI', 'e_null1Du')}
    numbers = {'cohort': {}, 'rows': {}, 'contrasts': {}, 'eta2': {}, 'decomposition': {}, 'zero_c': {}}
    n_a = data['a_DI']['n'].sum()
    numbers['cohort'] = {'papers_a': float(n_a), **{k: float(v['n'].sum()) for k, v in data.items()}}
    for k, v in zero_c.items():
        z = v[v['citation_group'] == '0']
        numbers['zero_c'][k] = {'n': float(z['n'].sum()), 'mean_D': float(np.average(z['mean_D'], weights=z['n'])) if len(z) else None}
    print('cohort papers:', {k: f'{v:,.0f}' for k, v in numbers['cohort'].items()})

    # ---- 1. the c channel itself (from a; identical in every source by construction) ----
    ch_L = agg(data['a_DI'], 'L')[['L', 'n', 'c_mean']]
    ch_T = agg(data['a_DI'], 'T')[['T', 'n', 'c_mean']]
    save(ch_L.rename(columns={'c_mean': 'mean_citers'}), 'citers-channel-vs-reflen')
    save(ch_T.rename(columns={'c_mean': 'mean_citers'}), 'citers-channel-vs-teamsize')
    numbers['c_channel'] = {'reflen_5': float(ch_L.loc[ch_L.L == 5, 'c_mean'].iloc[0]), 'reflen_50': float(ch_L.loc[ch_L.L == 50, 'c_mean'].iloc[0]),
                            'team_1': float(ch_T.loc[ch_T['T'] == 1, 'c_mean'].iloc[0]), 'team_10': float(ch_T.loc[ch_T['T'] == 10, 'c_mean'].iloc[0])}

    # ---- 2. unconditional curves and slopes (rows a, b, c, d, e) ----
    rows_slopes = []
    curves = {'L': [], 'T': []}
    for key, df in data.items():
        for axis, xcol in (('L', 'log2L'), ('T', 'T')):
            if key == 'c_balDI' and axis == 'L':
                continue                                                 # balancing DI has no reflen axis
            cur = agg(df, axis)
            cur['log2L'] = np.log2(cur['L']) if axis == 'L' else np.nan
            beta, sb = wls_slope(cur[xcol], cur['y'], cur['n'], cur['se'])
            lo, hi = endpoints(cur, axis, (5, 9) if axis == 'L' else (1, 1), (40, 50) if axis == 'L' else (10, 10))
            lvl = float(np.average(cur['y'], weights=cur['n']))
            rows_slopes.append(dict(source=key, row=SOURCES[key][1], axis=axis, estimator='unconditional',
                                    slope=beta, slope_se=sb, level_mean=lvl, rel_slope=beta / lvl if lvl else np.nan,
                                    level_lo=lo, level_hi=hi, diff=hi - lo,
                                    ratio=(hi / lo if lo else np.nan), n=cur['n'].sum()))
            c2 = cur[[axis, 'n', 'y', 'se', 'c_mean']].copy(); c2.insert(0, 'source', key)
            curves[axis].append(c2)
    save(pd.concat(curves['L']), 'curves-unconditional-vs-reflen')
    save(pd.concat(curves['T']), 'curves-unconditional-vs-teamsize')

    # replica spread of the null DI slopes (noise floor for "flat" verdicts on the single-replica e/k)
    rep_slopes = {('L', 'unconditional'): [], ('T', 'unconditional'): [], ('L', 'c-strat'): [], ('T', 'c-strat'): [],
                  ('T', 'Lc-strat'): []}
    for f in REPLICA_FILES:
        p = stat / f
        if not p.exists():
            continue
        r = load(p)
        for axis, xcol in (('L', 'log2L'), ('T', 'T')):
            cur = agg(r, axis); cur['log2L'] = np.log2(cur['L']) if axis == 'L' else np.nan
            rep_slopes[(axis, 'unconditional')].append(wls_slope(cur[xcol], cur['y'], cur['n'])[0])
            cells = agg(r, [axis, 'c_idx']); cells['log2L'] = np.log2(cells['L']) if axis == 'L' else np.nan
            rep_slopes[(axis, 'c-strat')].append(fe_slope(cells, xcol, ['c_idx'])[0])
        cells3 = agg(r, ['T', 'L', 'c_idx'])
        rep_slopes[('T', 'Lc-strat')].append(fe_slope(cells3, 'T', ['L', 'c_idx'])[0])
    numbers['null_DI_replica_sd'] = {f'{a}|{e}': (float(np.std(v, ddof=1)) if len(v) > 1 else None) for (a, e), v in rep_slopes.items()}
    numbers['null_DI_replica_n'] = len(rep_slopes[('L', 'unconditional')])

    # ---- 3. c-stratified: FE slopes, FE curves, per-stratum slopes (rows g, h, i, j, k) ----
    fe_curves = {'L': [], 'T': []}
    strat_tables = {'L': [], 'T': []}
    for key, df in data.items():
        for axis, xcol in (('L', 'log2L'), ('T', 'T')):
            if key == 'c_balDI' and axis == 'L':
                continue
            cells = agg(df, [axis, 'c_idx'])
            cells['log2L'] = np.log2(cells['L']) if axis == 'L' else np.nan
            beta, sb, ns = fe_slope(cells, xcol, ['c_idx'])
            fc = fe_curve(cells, axis, ['c_idx'])
            lo = fc[(fc[axis] >= (5 if axis == 'L' else 1)) & (fc[axis] <= (9 if axis == 'L' else 1))]
            hi = fc[(fc[axis] >= (40 if axis == 'L' else 10)) & (fc[axis] <= (50 if axis == 'L' else 10))]
            lo_v, hi_v = np.average(lo['fe'], weights=lo['n']), np.average(hi['fe'], weights=hi['n'])
            lvl = float(np.average(cells['y'], weights=cells['n']))
            rows_slopes.append(dict(source=key, row=SOURCES[key][1] + '|c', axis=axis, estimator='c-stratified',
                                    slope=beta, slope_se=sb, level_mean=lvl, rel_slope=beta / lvl if lvl else np.nan,
                                    level_lo=lo_v, level_hi=hi_v, diff=hi_v - lo_v,
                                    ratio=np.nan, n=cells['n'].sum(), n_strata=ns))
            fc.insert(0, 'source', key); fe_curves[axis].append(fc)
            # per-stratum slopes
            for ci, sub in cells.groupby('c_idx'):
                b_s, se_s = wls_slope(sub[xcol], sub['y'], sub['n'], sub['se'])
                strat_tables[axis].append(dict(source=key, axis=axis, citation_group=C_LABELS[int(ci)], c_idx=int(ci),
                                               n=sub['n'].sum(), c_mean=np.average(sub['c_mean'], weights=sub['n']),
                                               level=np.average(sub['y'], weights=sub['n']), slope=b_s, slope_se=se_s))
    save(pd.concat(fe_curves['L']), 'fe-curves-given-c-vs-reflen')
    save(pd.concat(fe_curves['T']), 'fe-curves-given-c-vs-teamsize')
    st_L = pd.DataFrame(strat_tables['L']); st_T = pd.DataFrame(strat_tables['T'])
    save(st_L, 'per-stratum-slopes-vs-reflen'); save(st_T, 'per-stratum-slopes-vs-teamsize')

    # ---- 4. 3D: team-size slope at fixed (L, c) (rows a, b0, d, e; algo4 excluded: its L axis is NA) ----
    for key, df in data.items():
        if key == 'c_balDI':
            continue
        cells = agg(df, ['T', 'L', 'c_idx'])
        beta, sb, ns = fe_slope(cells, 'T', ['L', 'c_idx'])
        fc = fe_curve(cells, 'T', ['L', 'c_idx'])
        lo_v, hi_v = fc.loc[fc['T'] == 1, 'fe'].iloc[0], fc.loc[fc['T'] == 10, 'fe'].iloc[0]
        lvl = float(np.average(cells['y'], weights=cells['n']))
        rows_slopes.append(dict(source=key, row=SOURCES[key][1] + '|(L,c)', axis='T', estimator='(L,c)-stratified',
                                slope=beta, slope_se=sb, level_mean=lvl, rel_slope=beta / lvl if lvl else np.nan,
                                level_lo=lo_v, level_hi=hi_v, diff=hi_v - lo_v,
                                ratio=np.nan, n=cells['n'].sum(), n_strata=ns))
        fc.insert(0, 'source', key); fe_curves.setdefault('T3', []).append(fc)
    save(pd.concat(fe_curves['T3']), 'fe-curves-given-L-and-c-vs-teamsize')

    # ---- 4b. robustness of the stratified slopes: (i) solo authors dropped (T >= 2), (ii) a decade fixed effect
    #      added to the strata (c x decade; (L, c) x decade), both axes where they apply ----
    for key, df in data.items():
        for axis, xcol in (('L', 'log2L'), ('T', 'T')):
            if key == 'c_balDI' and axis == 'L':
                continue
            variants = [('c+decade-stratified', [axis, 'c_idx', 'pub_decade'], ['c_idx', 'pub_decade'], 1)]
            if axis == 'T':
                variants += [('c-stratified,T>=2', [axis, 'c_idx'], ['c_idx'], 2),
                             ('c+decade-stratified,T>=2', [axis, 'c_idx', 'pub_decade'], ['c_idx', 'pub_decade'], 2)]
                if key != 'c_balDI':
                    variants += [('(L,c)+decade-stratified', ['T', 'L', 'c_idx', 'pub_decade'], ['L', 'c_idx', 'pub_decade'], 1),
                                 ('(L,c)-stratified,T>=2', ['T', 'L', 'c_idx'], ['L', 'c_idx'], 2),
                                 ('(L,c)+decade-stratified,T>=2', ['T', 'L', 'c_idx', 'pub_decade'], ['L', 'c_idx', 'pub_decade'], 2)]
            for est, keys, strata, tmin in variants:
                sub = df[df['T'] >= tmin] if tmin > 1 else df
                cells = agg(sub, keys)
                cells['log2L'] = np.log2(cells['L']) if 'L' in keys and axis == 'L' else np.nan
                beta, sb, ns = fe_slope(cells, xcol, strata)
                lvl = float(np.average(cells['y'], weights=cells['n']))
                rows_slopes.append(dict(source=key, row=SOURCES[key][1] + '|' + est, axis=axis, estimator=est,
                                        slope=beta, slope_se=sb, level_mean=lvl, rel_slope=beta / lvl if lvl else np.nan,
                                        level_lo=np.nan, level_hi=np.nan, diff=np.nan, ratio=np.nan, n=cells['n'].sum(), n_strata=ns))
        if key != 'c_balDI':
            for axis, xcol in (('L', 'log2L'), ('T', 'T')):
                sub = df[df['T'] >= 2] if axis == 'T' else df
                cur = agg(sub, axis); cur['log2L'] = np.log2(cur['L']) if axis == 'L' else np.nan
                if axis == 'T':
                    beta, sb = wls_slope(cur[xcol], cur['y'], cur['n'], cur['se']); lvl = float(np.average(cur['y'], weights=cur['n']))
                    rows_slopes.append(dict(source=key, row=SOURCES[key][1] + '|unconditional,T>=2', axis='T', estimator='unconditional,T>=2',
                                            slope=beta, slope_se=sb, level_mean=lvl, rel_slope=beta / lvl if lvl else np.nan,
                                            level_lo=np.nan, level_hi=np.nan, diff=np.nan, ratio=np.nan, n=cur['n'].sum()))

    slopes = pd.DataFrame(rows_slopes)
    save(slopes, 'slopes-all-rows')
    for _, r in slopes.iterrows():
        numbers['rows'][f"{r.source}|{r.axis}|{r.estimator}"] = {k: (None if (isinstance(v, float) and math.isnan(v)) else (float(v) if isinstance(v, (float, np.floating, int, np.integer)) else v))
                                                             for k, v in r.items() if k not in ('source', 'axis', 'estimator')}

    # ---- 5. decomposition: unconditional = within(c) + composition ----
    dec = []
    for key in data:
        for axis in ('L', 'T'):
            u = slopes[(slopes.source == key) & (slopes.axis == axis) & (slopes.estimator == 'unconditional')]
            w = slopes[(slopes.source == key) & (slopes.axis == axis) & (slopes.estimator == 'c-stratified')]
            if u.empty or w.empty:
                continue
            su, sw = float(u.slope.iloc[0]), float(w.slope.iloc[0])
            dec.append(dict(source=key, axis=axis, unconditional=su, within_c=sw, composition=su - sw,
                            share_within=(sw / su if su else np.nan), diff_unconditional=float(u['diff'].iloc[0]), diff_within_c=float(w['diff'].iloc[0])))
    dec = pd.DataFrame(dec); save(dec, 'decomposition-within-vs-composition')
    numbers['decomposition'] = dec.to_dict(orient='records')

    # ---- 6. eta^2 among (L, c) cells: is the null 1D a function of c only? ----
    e2 = []
    for key in ('a_DI', 'b0_nullDI', 'd_1Du', 'e_null1Du', 'd_1Dwc', 'e_null1Dwc'):
        cells = agg(data[key], ['L', 'c_idx'])
        r = eta2(cells, {'c_only': 'c_idx', 'L_only': 'L'})
        r['additive_L_plus_c'] = 1.0 - (1 - r['c_only']) * (1 - r['L_only']) if False else np.nan  # placeholder, not used
        # two-way: residual variance after removing both one-way means (FE in both) via alternating projections
        d = cells.copy(); w = d['n']; y = d['y'].to_numpy(dtype=float).copy()
        for _ in range(50):
            mc = pd.Series(y * w.to_numpy()).groupby(d['c_idx'].to_numpy()).sum() / w.groupby(d['c_idx']).sum()
            y = y - d['c_idx'].map(mc).to_numpy()
            ml = pd.Series(y * w.to_numpy()).groupby(d['L'].to_numpy()).sum() / w.groupby(d['L']).sum()
            y = y - d['L'].map(ml).to_numpy()
        ybar = np.average(d['y'], weights=w); sst = float(np.sum(w * (d['y'] - ybar) ** 2))
        r['additive_L_plus_c'] = 1.0 - float(np.sum(w * y ** 2)) / sst
        e2.append(dict(source=key, **r, n_cells=len(cells)))
    e2 = pd.DataFrame(e2); save(e2, 'eta2-Lc-cells'); numbers['eta2'] = e2.to_dict(orient='records')

    # ---- 7. contrasts of the design table (slope differences; SE assumes independence) ----
    def S(key, axis, est):
        r = slopes[(slopes.source == key) & (slopes.axis == axis) & (slopes.estimator == est)]
        return (float(r.slope.iloc[0]), float(r.slope_se.iloc[0])) if len(r) else (np.nan, np.nan)
    C = []
    def contrast(name, meaning, axis, k1, e1, k2, e2_):
        (b1, s1), (b2, s2) = S(k1, axis, e1), S(k2, axis, e2_)
        C.append(dict(contrast=name, meaning=meaning, axis=axis, first=f'{k1}:{e1}', second=f'{k2}:{e2_}',
                      slope_first=b1, slope_second=b2, difference=b1 - b2, diff_se=math.hypot(s1, s2)))
    U, W, W3 = 'unconditional', 'c-stratified', '(L,c)-stratified'
    for axis in ('L', 'T'):
        contrast('a vs d', 'MRE (real path, coarse)' if axis == 'L' else 'MRTE (real path, coarse)', axis, 'a_DI', U, 'd_1Du', U)
        contrast('b vs e', 'MRE (null path, coarse)' if axis == 'L' else 'MRTE (null path, coarse)', axis, 'b0_nullDI', U, 'e_null1Du', U)
        contrast('h vs k', 'MRE, net' if axis == 'L' else 'MRTE, net', axis, 'b0_nullDI', W, 'e_null1Du', W)
        contrast('d vs e', 'GRE (coarse)' if axis == 'L' else 'GTE (coarse)', axis, 'd_1Du', U, 'e_null1Du', U)
        contrast('j vs k', 'GRE, net (1D path)' if axis == 'L' else 'GTE, net (1D path)', axis, 'd_1Du', W, 'e_null1Du', W)
        contrast('g vs h', 'GRE, net (DI path)' if axis == 'L' else 'GTE, net (DI path)', axis, 'a_DI', W, 'b0_nullDI', W)
        contrast('h vs k (weighted 1D)', 'MRE/MRTE net, weighted 1D', axis, 'b0_nullDI', W, 'e_null1Dwc', W)
        contrast('j vs k (weighted 1D)', 'GRE/GTE net, weighted 1D path', axis, 'd_1Dwc', W, 'e_null1Dwc', W)
    contrast('a vs c', 'MRTE (balancing path, coarse)', 'T', 'a_DI', U, 'c_balDI', U)
    contrast('c vs d', 'consistency: GTE+MCTE two ways', 'T', 'c_balDI', U, 'd_1Du', U)
    contrast('i vs j', 'consistency: GTE two ways (balancing|c vs 1D|c)', 'T', 'c_balDI', W, 'd_1Du', W)
    contrast('a|(L,c) vs b0|(L,c)', 'GTE, net (DI 3D path); null predicted flat', 'T', 'a_DI', W3, 'b0_nullDI', W3)
    contrast('d|(L,c) vs e|(L,c)', 'GTE, net (1D 3D path)', 'T', 'd_1Du', W3, 'e_null1Du', W3)
    contrast('(g-h) vs (j-k)', 'GRE/GTE: DI path minus 1D path', 'L', 'a_DI', W, 'b0_nullDI', W)  # placeholder row, fixed below
    C = pd.DataFrame(C)
    # the double contrast needs four terms
    for axis in ('L', 'T'):
        gh = C[(C.contrast == 'g vs h') & (C.axis == axis)].iloc[0]; jk = C[(C.contrast == 'j vs k') & (C.axis == axis)].iloc[0]
        C = pd.concat([C[~((C.contrast == '(g-h) vs (j-k)') & (C.axis == axis))],
                       pd.DataFrame([dict(contrast='(g-h) vs (j-k)', meaning='GRE: DI path minus 1D path' if axis == 'L' else 'GTE: DI path minus 1D path',
                                          axis=axis, first='g-h', second='j-k', slope_first=gh.difference, slope_second=jk.difference,
                                          difference=gh.difference - jk.difference, diff_se=math.hypot(gh.diff_se, jk.diff_se))])], ignore_index=True)
    C = C[~((C.contrast == '(g-h) vs (j-k)') & (C['first'] == 'a_DI:c-stratified'))]
    save(C, 'contrasts')
    numbers['contrasts'] = C.to_dict(orient='records')

    # ---- 8. the null-formula check: h ~ c/(c + L*Kbar)? Report mean DI_null per (c, L) corner cells ----
    corner = agg(data['b0_nullDI'], ['c_idx', 'L'])
    corner = corner[corner.L.isin([5, 10, 20, 50])].pivot(index='c_idx', columns='L', values='y')
    corner.index = [C_LABELS[i] for i in corner.index]; corner.index.name = 'citation_group'
    save(corner.reset_index(), 'null-DI-given-c-corner-table')
    corner1 = agg(data['e_null1Du'], ['c_idx', 'L'])
    corner1 = corner1[corner1.L.isin([5, 10, 20, 50])].pivot(index='c_idx', columns='L', values='y')
    corner1.index = [C_LABELS[i] for i in corner1.index]; corner1.index.name = 'citation_group'
    save(corner1.reset_index(), 'null-1D-given-c-corner-table')

    with (out / f'{PREFIX}numbers.json').open('w') as h:
        json.dump(numbers, h, indent=1, default=float)
    print(f'wrote {PREFIX}numbers.json')

    # ---- 9. figures ----
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except Exception as exc:  # pragma: no cover
        print('matplotlib unavailable, no figures:', exc); return 0
    lab = {'a_DI': 'a  real DI', 'b_nullDI': 'b  null DI (10 rep.)', 'b0_nullDI': 'b  null DI (rep. 0)', 'c_balDI': 'c  balancing DI',
           'd_1Du': 'd  real 1D', 'd_1Dwc': 'd  real 1D (weighted)', 'e_null1Du': 'e  null 1D', 'e_null1Dwc': 'e  null 1D (weighted)'}
    col = {'a_DI': 'C0', 'b_nullDI': 'C0', 'b0_nullDI': 'C0', 'c_balDI': 'C2', 'd_1Du': 'C3', 'd_1Dwc': 'C1', 'e_null1Du': 'C3', 'e_null1Dwc': 'C1'}
    sty = {'a_DI': '-', 'b_nullDI': '--', 'b0_nullDI': ':', 'c_balDI': '-.', 'd_1Du': '-', 'd_1Dwc': '-', 'e_null1Du': '--', 'e_null1Dwc': '--'}
    def panel(ax, table, axis, keys, ycol, title, rel=False):
        for k in keys:
            t = table[table.source == k]
            if t.empty: continue
            y = t[ycol] - (t[ycol].iloc[0] if rel else 0)
            ax.plot(t[axis], y, sty[k], color=col[k], marker='o', ms=2.5, lw=1.2, label=lab[k])
        ax.axhline(0, color='k', lw=0.5)
        ax.set_title(title, fontsize=9); ax.set_xlabel('reference count' if axis == 'L' else 'team size (10 = 10+)', fontsize=8)
        ax.tick_params(labelsize=7); ax.legend(fontsize=6.5, frameon=False)
    uL, uT = pd.concat(curves['L']), pd.concat(curves['T'])
    fL, fT, f3 = pd.concat(fe_curves['L']), pd.concat(fe_curves['T']), pd.concat(fe_curves['T3'])
    fig, axs = plt.subplots(2, 3, figsize=(12, 7))
    panel(axs[0, 0], uL, 'L', ['a_DI', 'b0_nullDI'], 'y', 'rows a, b: DI vs reflen (unconditional)')
    panel(axs[0, 1], uL, 'L', ['d_1Du', 'e_null1Du', 'd_1Dwc', 'e_null1Dwc'], 'y', 'rows d, e: 1D vs reflen (unconditional)')
    axs[0, 2].plot(ch_L['L'], ch_L['c_mean'], 'k-o', ms=2.5); axs[0, 2].set_title('the c channel: mean in-network citers vs reflen', fontsize=9); axs[0, 2].tick_params(labelsize=7)
    panel(axs[1, 0], uT, 'T', ['a_DI', 'b0_nullDI', 'c_balDI'], 'y', 'rows a, b, c: DI vs team size (unconditional)')
    panel(axs[1, 1], uT, 'T', ['d_1Du', 'e_null1Du', 'd_1Dwc', 'e_null1Dwc'], 'y', 'rows d, e: 1D vs team size (unconditional)')
    axs[1, 2].plot(ch_T['T'], ch_T['c_mean'], 'k-o', ms=2.5); axs[1, 2].set_title('the c channel: mean in-network citers vs team size', fontsize=9); axs[1, 2].tick_params(labelsize=7)
    fig.suptitle(f'Unconditional curves, diInf, pub_year<=2019, reflen 5-50, c>=1 (Stage M {args.stat_date})', fontsize=10)
    fig.tight_layout(); fig.savefig(out / f'{PREFIX}fig1-unconditional-curves.pdf'); plt.close(fig)

    fig, axs = plt.subplots(2, 2, figsize=(9, 7))
    panel(axs[0, 0], fL, 'L', ['a_DI', 'b0_nullDI'], 'fe_rel', 'rows g, h: DI | c vs reflen (FE curve, rel. to reflen 5)', rel=False)
    panel(axs[0, 1], fL, 'L', ['d_1Du', 'e_null1Du', 'd_1Dwc', 'e_null1Dwc'], 'fe_rel', 'rows j, k: 1D | c vs reflen (FE curve)')
    panel(axs[1, 0], fT, 'T', ['a_DI', 'b0_nullDI', 'c_balDI'], 'fe_rel', 'rows g, h, i: DI | c vs team size (FE curve)')
    panel(axs[1, 1], fT, 'T', ['d_1Du', 'e_null1Du', 'd_1Dwc', 'e_null1Dwc'], 'fe_rel', 'rows j, k: 1D | c vs team size (FE curve)')
    fig.suptitle('Citation-stratified curves: weighted mean over the 20 c strata of (y_{s,x} - ybar_s), set to 0 at the first bin', fontsize=9)
    fig.tight_layout(); fig.savefig(out / f'{PREFIX}fig2-c-stratified-curves.pdf'); plt.close(fig)

    fig, axs = plt.subplots(4, 5, figsize=(14, 9), sharex=True)
    for ci, ax in zip(range(20), axs.ravel()):
        for k in ('b0_nullDI', 'e_null1Du'):
            cells = agg(data[k], ['L', 'c_idx']); t = cells[cells.c_idx == ci]
            ax.plot(t['L'], t['y'], sty[k], color=col[k], lw=1.1, label=lab[k])
        ax.set_title(f'c = {C_LABELS[ci]}', fontsize=8); ax.tick_params(labelsize=6); ax.set_ylim(bottom=0)
        if ci == 0: ax.legend(fontsize=6, frameon=False)
    fig.suptitle('rows h and k per c stratum: null DI falls with reflen inside every stratum, null 1D does not (replica 0)', fontsize=9)
    fig.tight_layout(); fig.savefig(out / f'{PREFIX}fig3-null-per-stratum-vs-reflen.pdf'); plt.close(fig)

    fig, axs = plt.subplots(1, 2, figsize=(9, 3.6))
    panel(axs[0], f3, 'T', ['a_DI', 'b0_nullDI'], 'fe_rel', 'DI | (L, c) vs team size: real vs null (null predicted flat)')
    panel(axs[1], f3, 'T', ['d_1Du', 'e_null1Du', 'd_1Dwc', 'e_null1Dwc'], 'fe_rel', '1D | (L, c) vs team size: real vs null')
    fig.suptitle('3D rows: team-size slope at fixed (reflen bin x c bin), FE curves rel. to solo authors', fontsize=9)
    fig.tight_layout(); fig.savefig(out / f'{PREFIX}fig4-teamsize-given-L-and-c.pdf'); plt.close(fig)
    print('figures written')
    return 0


if __name__ == '__main__':
    sys.exit(main())
