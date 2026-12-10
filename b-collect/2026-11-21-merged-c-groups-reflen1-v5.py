#!/usr/bin/env python3
"""v5 (2026-11-21; null DI on all ten replicas since 2026-12-09): the merged-c curves on the TEN-REPLICA MEAN null
tables, gz-aware, with the null weighted 1D.

Why. Stage M re-pooled di-shuffled1Du / di-shuffled1Dwc on 2026-11-21 (2026-11-20-StageM-collect-citation-strata.py;
n_seeds = 10 in 427,943 of 427,945 cells); before that every merged-c folder used replica 0 only. shuffledDI replica-2
was a stale 58.5M-paper run until 2026-12-09, when it was re-run and Stage M re-pooled di-shuffledDI-diInf-long.csv
(project/defending-analysis/2026-12-09-replica2-return-review.md). The nine-replica null DI used in between
(--null-di mean9, key b9_nullDI, replica-2 excluded) was removed on 2026-12-09.

Sources (output key -> Stage M table in data-intermediate/evaluation/<--stat-date>/, <name> or <name>.gz):
  --null-di mean  (default)  b_nullDI   di-shuffledDI-diInf-long.csv            Stage M mean of the ten shuffledDI replicas
  --null-di 0                b0_nullDI  di-shuffledDI-diInf-replica-0-long.csv  the pre-2026-11-21 choice (v3, v4)
  --null-1d mean  (default)  e_null1Du  di-shuffled1Du-diInf-long.csv            Stage M mean of the ten Stage L replicas
                              e_null1Dwc di-shuffled1Dwc-diInf-long.csv           (idem, weighted 1D; SI robustness-check-b)
  --null-1d 0                e_null1Du / e_null1Dwc from the replica-0 tables (reproduces the 2026-11-19 folder).
The keys are the ones code/2026-11-10-visualize.py reads from *merged-groups-curves-vs-reflen.csv
(diagnose-debias: b_nullDI or b0_nullDI, e_null1Du; robustness-check-b: e_null1Dwc). Every curve/slope row carries a
`replicas` column ('replica-0' or 'mean10'); cohort-check.csv records min/max n_seeds of each input table.

Extra output: comparison-vs-previous.csv = per source, axis and c group the max relative change of the plotted curve
(fine_fe_log) and the slope change against the newest curves/slopes files in --compare (default:
evaluation/2026-12-09-merged-c-groups-reflen1-v5, the ten-replica folder read by 2026-11-10-visualize.py).
The null DI is compared with whichever null DI key that folder holds (b_nullDI, b0_nullDI or the old b9_nullDI).

Analysis code (load, merged_curves, slopes, extra slopes, figures) is the 2026-11-19 v4 unchanged, which is v3 unchanged.
Run (project root, conda env disruptive):
  python3 code/2026-11-21-merged-c-groups-reflen1-v5.py [--stat-date 2026-10-30] [--null-di 0|mean]
                                                               [--null-1d mean|0] [--compare DIR] [--out DIR]
Two output places, not one. --out is the data directory (csv and the two fig pdfs), default
data-intermediate/evaluation/<date>-merged-c-groups-reflen1-v5/. Logs, the source snapshot and
run metadata go to experiment/<run-date>-merged-c-v5/ and are not controlled by --out.

--- v4 (2026-11-19) / v3 (2026-11-10) docstring follows ---
v4 adds the merged-c curve of the NULL WEIGHTED 1D, source key `e_null1Dwc`, read by robustness-check-b (Fig 3d).
Redraw figA / figB of project/2026-11-01-merged-c-groups/ under the
WWE filter reflen >= 1 (ruling of 2026-11-10: every analysis uses the same filter as Wu, Wang & Evans 2019).
  - Stage M five-level long.csv, window diInf, pub_year <= 2019 (pub_decade <= 2010), c >= 1.
  - c = in-network citers, 20 fine strata (disrupt.yaml bins) merged into five display groups
    c = 1-3 | 4-8 | 9-18 | 19-38 | 39+; curves are "fine-FE" (composition inside each group removed with the 20 strata).
  - reflen axis: single bins 1..50 on the line, Stage M bin 51-63 as a hollow marker at its mean reflen, 64+ pooled at
    x = 64; x is log2-scaled. Team-size axis: 1..9, 10+.
  - v3: only rows h (null DI | c) and k (null 1D | c); semi-log y with multiplicative fine-FE (`fine_fe_log`);
    `slope_log_fineFE_1_50` = fractional change per doubling of reflen.
Outputs (prefix <date>-): merged-groups-definition.csv, merged-groups-curves-vs-{reflen,teamsize}.csv,
  merged-groups-slopes.csv, cohort-check.csv, extra-slopes.csv, comparison-vs-previous.csv,
  figA-merged-c-groups-vs-reflen.pdf, figB-merged-c-groups-vs-teamsize.pdf
"""
import argparse
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'code'))   # this release: <repo>/code/utils.py
from utils import ROOT

import datetime as _dt, zoneinfo as _zi
TODAY = _dt.datetime.now(_zi.ZoneInfo('America/New_York')).strftime('%Y-%m-%d')
PREFIX = f'{TODAY}-'
DTA_PATH = Path(__file__).resolve().parent / '2026-10-30-design-table-analysis.py'   # this release: shipped beside this script
spec = importlib.util.spec_from_file_location('dta', DTA_PATH)
dta = importlib.util.module_from_spec(spec); spec.loader.exec_module(dta)

REFLEN_MIN = 1                                  # the WWE filter: at least one reference
GROUPS = [('1-3', 0, 2), ('4-8', 3, 6), ('9-18', 7, 10), ('19-38', 11, 14), ('39+', 15, 19)]
G_OF = {ci: g for g, lo, hi in GROUPS for ci in range(lo, hi + 1)}
# output key -> (Stage M table, replicas label), per CLI choice
NULL_DI = {'mean': ('b_nullDI',  'di-shuffledDI-diInf-long.csv',           'mean10'),
           '0':    ('b0_nullDI', 'di-shuffledDI-diInf-replica-0-long.csv', 'replica-0')}
NULL_1D = {'mean': {'e_null1Du': ('di-shuffled1Du-diInf-long.csv', 'mean10'),
                    'e_null1Dwc': ('di-shuffled1Dwc-diInf-long.csv', 'mean10')},
           '0':    {'e_null1Du': ('di-shuffled1Du-diInf-replica-0-long.csv', 'replica-0'),
                    'e_null1Dwc': ('di-shuffled1Dwc-diInf-replica-0-long.csv', 'replica-0')}}
LAB = {'b_nullDI': 'null DI', 'b0_nullDI': 'null DI', 'e_null1Du': 'null 1D', 'e_null1Dwc': 'null weighted 1D'}
USECOLS = dta.USECOLS + ['mean_reflen']
X64 = 64                                       # drawing position of the pooled 64+ bin (its low edge, like '10+')


def resolve(folder: Path, name: str) -> Path:
    """<folder>/<name> or <folder>/<name>.gz (pandas reads either by extension)."""
    for cand in (folder / name, folder / (name + '.gz')):
        if cand.is_file():
            return cand
    raise FileNotFoundError(f'{name}[.gz] not found in {folder}')


def n_seeds_range(path: Path):
    """(min, max) of the n_seeds column, or (None, None) for a per-replica table that has none."""
    head = pd.read_csv(path, nrows=0)
    if 'n_seeds' not in head.columns:
        return None, None
    s = pd.read_csv(path, usecols=['n_seeds'])['n_seeds']
    return int(s.min()), int(s.max())


def load(path: Path) -> pd.DataFrame:
    """dta.load with reflen >= REFLEN_MIN and the coarse reflen bins kept (flag `single`)."""
    df = pd.read_csv(path, usecols=USECOLS, dtype=dta.DTYPES)
    df = df[(df['count'] > 0) & df['mean_D'].notna()]
    df = df[df['pub_decade'] <= dta.MAX_PUB_DECADE]
    df = df[df['citation_group'] != '0']
    rl = df['reflen_group'].map(dta.bin_low)
    df = df[rl >= REFLEN_MIN].copy()
    df['single'] = ~df['reflen_group'].str.contains('-|\\+', regex=True)
    df['Llow'] = rl
    df['T'] = df['teamsize_group'].map(lambda s: dta.TEAM_X.get(s, 10))
    df['c_idx'] = df['citation_group'].map({lab: i for i, lab in enumerate(dta.C_LABELS)})
    df['std_D'] = df['std_D'].fillna(0.0)
    df.loc[~np.isfinite(df['std_D']) | (df['count'] <= 1), 'std_D'] = 0.0
    df['n'] = df['count'].astype(float)
    df['m2'] = df['n'] * (df['std_D'] ** 2 + df['mean_D'] ** 2)
    df['nm'] = df['n'] * df['mean_D']
    df['nc'] = df['n'] * df['mean_citers'].fillna(0.0)
    df['nr'] = df['n'] * df['mean_reflen'].fillna(df['Llow'])
    return df


def agg(df: pd.DataFrame, keys) -> pd.DataFrame:
    out = dta.agg(df, keys)
    g = df.groupby(keys, observed=True)[['n', 'nr']].sum()
    out = out.merge((g['nr'] / g['n']).rename('r_mean').reset_index(), on=keys if isinstance(keys, list) else [keys])
    return out


def merged_curves(df: pd.DataFrame, x: str) -> pd.DataFrame:
    """Per (G, x): n, pooled, pooled_se, fine_fe, c_mean, r_mean (count-weighted mean reflen, used to place coarse bins)."""
    cells = agg(df, [x, 'c_idx'])
    cells['G'] = cells['c_idx'].map(G_OF)
    dG = df.assign(G=df['c_idx'].map(G_OF))
    pooled = agg(dG, ['G', x]).rename(columns={'y': 'pooled', 'se': 'pooled_se'})
    g = cells.groupby('c_idx')
    cells['dev'] = cells['y'] - g['y'].transform(lambda v: np.average(v, weights=cells.loc[v.index, 'n']))
    cells['ndev'] = cells['n'] * cells['dev']
    fe = cells.groupby(['G', x])[['n', 'ndev']].sum()
    fe['fe_dev'] = fe['ndev'] / fe['n']
    lvl = dta.agg(dG, ['G']).set_index('G')['y']
    fe = fe.reset_index()
    fe['fine_fe'] = fe['fe_dev'] + fe['G'].map(lvl)
    # multiplicative version (for the semi-log panels): same construction on log y
    if (cells['y'] > 0).all():
        cells['ly'] = np.log(cells['y'])
        cells['ldev'] = cells['ly'] - g['ly'].transform(lambda v: np.average(v, weights=cells.loc[v.index, 'n']))
        cells['nldev'] = cells['n'] * cells['ldev']
        cells['nly'] = cells['n'] * cells['ly']
        lfe = cells.groupby(['G', x])[['n', 'nldev']].sum()
        llvl = cells.groupby('G')[['n', 'nly']].sum(); llvl = llvl['nly'] / llvl['n']
        lfe = lfe.reset_index()
        lfe['fine_fe_log'] = np.exp(lfe['nldev'] / lfe['n'] + lfe['G'].map(llvl))
        fe = fe.merge(lfe[['G', x, 'fine_fe_log']], on=['G', x])
    else:
        fe['fine_fe_log'] = np.nan
    out = pooled.merge(fe[['G', x, 'fine_fe', 'fine_fe_log']], on=['G', x])
    return out[['G', x, 'n', 'c_mean', 'r_mean', 'pooled', 'pooled_se', 'fine_fe', 'fine_fe_log']]


def slope(t: pd.DataFrame, x: str, ycol: str) -> float:
    xv = np.log2(t['r_mean'].values) if x == 'Lx' else t[x].values.astype(float)
    b, _ = dta.wls_slope(xv, t[ycol].values, t['n'].values, t['pooled_se'].values)
    return float(b)


def log_slope(t: pd.DataFrame) -> float:
    """Fractional change per doubling of reflen: WLS of log(fine_fe_log) on log2(reflen)."""
    y = np.log(t['fine_fe_log'].values)
    b, _ = dta.wls_slope(np.log2(t['r_mean'].values), y, t['n'].values, None)
    return float(b)


def start_run(job: str = 'merged-c-v5'):
    """AGENTS.md run record: experiment/<run-date>-<job>/ (fallback project/experiment/ on EROFS/EACCES)."""
    import hashlib, json, os, platform, shutil, errno
    now = _dt.datetime.now(_zi.ZoneInfo('America/New_York')); rd, ts = now.strftime('%Y-%m-%d'), now.strftime('%Y-%m-%d-%H-%M-%S-%f')
    run_dir = None
    for base in (ROOT / 'experiment', Path(__file__).resolve().parents[1] / 'experiment'):
        try:
            d = base / f'{rd}-{job}'; d.mkdir(parents=True, exist_ok=True); (d / f'.probe-{ts}').touch(); (d / f'.probe-{ts}').unlink()
            run_dir = d; break
        except OSError as e:
            if e.errno not in (errno.EROFS, errno.EACCES, errno.EPERM):
                raise
    if run_dir is None:
        raise SystemExit('no writable run directory; workload not started')
    me = Path(__file__).resolve()
    snaps = []
    for p in (me, DTA_PATH):
        s = run_dir / f'{p.stem}-{ts}{p.suffix}'; shutil.copy2(p, s); snaps.append(s)
    log = run_dir / f'{rd}-{job}-{ts}.log'
    fh = open(log, 'x', buffering=1)
    class Tee:
        def __init__(self, a): self.a = a
        def write(self, s): self.a.write(s); fh.write(s)
        def flush(self): self.a.flush(); fh.flush()
    sys.stdout, sys.stderr = Tee(sys.__stdout__), Tee(sys.__stderr__)
    meta = dict(start=now.isoformat(), timezone='America/New_York', argv=sys.argv, source=str(me), cwd=os.getcwd(),
                hostname=platform.node(),
                snapshots={str(s): hashlib.sha256(s.read_bytes()).hexdigest() for s in snaps},
                python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__, log=str(log))
    mpath = run_dir / f'{rd}-{job}-{ts}-meta.json'
    def finish(status):
        meta.update(end=_dt.datetime.now(_zi.ZoneInfo('America/New_York')).isoformat(), exit_status=status)
        mpath.write_text(json.dumps(meta, indent=1))
    return meta, finish


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--stat-date', default='2026-10-30')
    ap.add_argument('--stat-folder', type=Path, default=None,
                    help='this release: folder holding the Stage M tables (e.g. <ROOT>/data-publish/data-stat); '
                         'overrides --stat-date (which names data-intermediate/evaluation/<date>)')
    ap.add_argument('--null-di', choices=list(NULL_DI), default='mean',
                    help='null DI: Stage M mean of the ten shuffledDI replicas (default) or replica 0')
    ap.add_argument('--null-1d', choices=list(NULL_1D), default='mean',
                    help='null 1D / weighted 1D tables: Stage M mean of the ten replicas (default) or replica 0')
    ap.add_argument('--compare', type=Path, default=None,
                    help='folder whose newest curves/slopes files are compared against (e.g. <ROOT>/data-publish/data-stat, '
                         'the published merged-c tables); this release: optional, no comparison when absent')
    ap.add_argument('--out', type=Path,
                    default=ROOT / 'data-intermediate' / 'evaluation' / f'{PREFIX}merged-c-groups-reflen1-v5',
                    help='data directory for the csv tables and fig pdfs '
                         '(default: data-intermediate/evaluation/<date>-merged-c-groups-reflen1-v5). '
                         'Logs go to experiment/ and are not written here. Kept separate from --compare, '
                         'which is read for the newest previous curves.')
    args = ap.parse_args()
    meta, finish = start_run()
    meta.update(inputs=str(args.stat_folder or ROOT / 'data-intermediate' / 'evaluation' / args.stat_date), output=str(args.out),
                null_di=args.null_di, null_1d=args.null_1d, compare=str(args.compare))
    try:
        rc = _main(args)
    except BaseException:
        import traceback; traceback.print_exc(); finish('exception'); raise
    finish(rc); return rc


def _main(args) -> int:
    stat = args.stat_folder or ROOT / 'data-intermediate' / 'evaluation' / args.stat_date
    out = args.out; out.mkdir(parents=True, exist_ok=True)

    def save(df, name):
        p = out / f'{PREFIX}{name}.csv'; df.to_csv(p, index=False, float_format='%.6g'); print('wrote', p.name)

    di_key, di_file, di_rep = NULL_DI[args.null_di]
    sources = {di_key: (di_file, di_rep)}
    sources.update(NULL_1D[args.null_1d])
    KEYS = list(sources)                                       # null DI, null 1D, null weighted 1D
    LOG_KEYS = KEYS                                            # all three are positive everywhere: semi-log panels
    REP = {k: v[1] for k, v in sources.items()}
    paths = {k: resolve(stat, name) for k, (name, _) in sources.items()}
    seeds = {k: n_seeds_range(paths[k]) for k in KEYS}
    table_name = {k: paths[k].name for k in KEYS}
    for k in KEYS:
        print(f'{k:<11} <- {table_name[k]}  ({REP[k]})')

    data = {k: load(paths[k]) for k in KEYS}
    # the reflen axis uses one x per reflen bin: single bins at their value, coarse bins at the pooled mean reflen
    for k in KEYS:
        d = data[k]
        d['Lx'] = np.where(d['single'] & (d['Llow'] <= 50), d['reflen_group'],
                           np.where(d['Llow'] <= 63, '51-63', '64+'))                       # reflen axis: 1..50 exact, 51-63, then 64+

    # cohort check: the sources should have (nearly) the same papers; 1D is NaN for a few papers. Plus the n_seeds range
    # of every input (None for a per-replica table), so a stale pooled table (n_seeds = 1) can never pass unnoticed.
    rows = {}
    for k in KEYS:
        lo, hi = seeds[k]
        rows[k] = {'table': table_name[k], 'replicas': REP[k], 'n_seeds_min': lo, 'n_seeds_max': hi,
                   'papers': data[k]['n'].sum(), 'papers_reflen_1_4': data[k].loc[data[k]['Llow'] <= 4, 'n'].sum(),
                   'papers_reflen_51_63': data[k].loc[data[k]['Lx'] == '51-63', 'n'].sum(),
                   'papers_reflen_64plus': data[k].loc[data[k]['Lx'] == '64+', 'n'].sum()}
        if REP[k] == 'mean10' and (lo is None or hi < 10):
            print(f'WARNING: {k} is labelled mean10 but its n_seeds range is {lo}..{hi}')
    chk = pd.DataFrame(rows).T; chk.index.name = 'source'; save(chk.reset_index(), 'cohort-check'); print(chk.to_string())

    a = data[di_key].assign(G=data[di_key]['c_idx'].map(G_OF))
    defn = dta.agg(a, 'G')[['G', 'n', 'c_mean']]
    defn['share_%'] = defn['n'] / defn['n'].sum() * 100
    defn = defn.set_index('G').loc[[g for g, _, _ in GROUPS]].reset_index()
    defn['fine_strata'] = [', '.join(dta.C_LABELS[lo:hi + 1]) for _, lo, hi in GROUPS]
    save(defn, 'merged-groups-definition'); print(defn.to_string())

    curves, rows = {}, []
    for x, name in (('Lx', 'reflen'), ('T', 'teamsize')):
        parts = []
        for k in KEYS:
            cv = merged_curves(data[k], x)
            if x == 'Lx':
                cv['Llow'] = cv['Lx'].map(dta.bin_low); cv['single'] = ~cv['Lx'].str.contains('-|\\+', regex=True)
                cv = cv.sort_values(['G', 'Llow'])
            cv.insert(0, 'source', k); cv['replicas'] = REP[k]; parts.append(cv)
            for gl, _, _ in GROUPS:
                t = cv[cv.G == gl]
                if x == 'Lx':
                    t50 = t[t['single'] & (t['Llow'] <= 50)]       # slope on single bins 1..50 (per doubling)
                    t_lo = t[t['single'] & (t['Llow'] <= 4)]       # the WWE-only region
                    t_hi = t[t['single'] & (t['Llow'] >= 5) & (t['Llow'] <= 50)]
                    rows.append(dict(source=k, replicas=REP[k], axis='L', G=gl, n=t['n'].sum(),
                                     level=float(np.average(t['pooled'], weights=t['n'])),
                                     slope_pooled_1_50=slope(t50, x, 'pooled'), slope_fineFE_1_50=slope(t50, x, 'fine_fe'),
                                     slope_fineFE_1_4=slope(t_lo, x, 'fine_fe') if len(t_lo) > 1 else np.nan,
                                     slope_fineFE_5_50=slope(t_hi, x, 'fine_fe'),
                                     fe_at_1=float(t50['fine_fe'].iloc[0]), fe_at_5=float(t50.loc[t50.Llow == 5, 'fine_fe'].iloc[0]),
                                     fe_at_50=float(t50['fine_fe'].iloc[-1]), fe_at_51_63=float(t.loc[t.Lx == '51-63', 'fine_fe'].iloc[0]),
                                     fe_at_64plus=float(t.loc[t.Lx == '64+', 'fine_fe'].iloc[0]),
                                     slope_log_fineFE_1_50=log_slope(t50) if k in LOG_KEYS else np.nan))
                else:
                    t = t.sort_values(x)
                    rows.append(dict(source=k, replicas=REP[k], axis='T', G=gl, n=t['n'].sum(),
                                     level=float(np.average(t['pooled'], weights=t['n'])),
                                     slope_pooled=slope(t, x, 'pooled'), slope_fineFE=slope(t, x, 'fine_fe'),
                                     fe_first=float(t['fine_fe'].iloc[0]), fe_last=float(t['fine_fe'].iloc[-1])))
        curves[x] = pd.concat(parts, ignore_index=True)
        save(curves[x], f'merged-groups-curves-vs-{name}')
    slopes = pd.DataFrame(rows); save(slopes, 'merged-groups-slopes')
    print(slopes.to_string())

    # extra: unconditional / c-stratified / (L,c)-stratified slopes of every source under reflen >= 1
    extra = []
    for k in KEYS:
        d = data[k]
        single = d[d['single'] & (d['Llow'] <= 50)].assign(L=lambda s: s['Llow'])
        cells = agg(single, ['L', 'c_idx']); cells['log2L'] = np.log2(cells['L'])
        u = agg(single, ['L']); u['log2L'] = np.log2(u['L'])
        extra.append(dict(source=k, replicas=REP[k], axis='L (single bins 1-50, per doubling)', estimator='unconditional',
                          slope=dta.wls_slope(u['log2L'], u['y'], u['n'], u['se'])[0], first=float(u['y'].iloc[0]), last=float(u['y'].iloc[-1])))
        extra.append(dict(source=k, replicas=REP[k], axis='L (single bins 1-50, per doubling)', estimator='c-stratified',
                          slope=dta.fe_slope(cells, 'log2L', ['c_idx'])[0]))
        cellsT = agg(d, ['T', 'c_idx']); uT = agg(d, ['T'])
        extra.append(dict(source=k, replicas=REP[k], axis='T (all reflen>=1, per author)', estimator='unconditional',
                          slope=dta.wls_slope(uT['T'], uT['y'], uT['n'], uT['se'])[0], first=float(uT['y'].iloc[0]), last=float(uT['y'].iloc[-1])))
        extra.append(dict(source=k, replicas=REP[k], axis='T (all reflen>=1, per author)', estimator='c-stratified',
                          slope=dta.fe_slope(cellsT, 'T', ['c_idx'])[0]))
        cells3 = agg(d, ['T', 'reflen_group', 'c_idx'])
        extra.append(dict(source=k, replicas=REP[k], axis='T (all reflen>=1, per author)', estimator='(L,c)-stratified',
                          slope=dta.fe_slope(cells3, 'T', ['reflen_group', 'c_idx'])[0]))
        cellsR = agg(d, ['T', 'reflen_group'])
        extra.append(dict(source=k, replicas=REP[k], axis='T (all reflen>=1, per author)', estimator='L-stratified',
                          slope=dta.fe_slope(cellsR, 'T', ['reflen_group'])[0]))
    extra = pd.DataFrame(extra); save(extra, 'extra-slopes'); print(extra.to_string())

    # comparison against the previous merged-c folder (newest curves/slopes files there)
    comp_rows = []
    try:
        if args.compare is None:
            raise FileNotFoundError('no --compare folder given')
        prev_curves = {x: pd.read_csv(sorted(args.compare.glob(f'*merged-groups-curves-vs-{nm}.csv'))[-1], dtype={'Lx': str})
                       for x, nm in (('Lx', 'reflen'), ('T', 'teamsize'))}
        prev_slopes = pd.read_csv(sorted(args.compare.glob('*merged-groups-slopes.csv'))[-1])
        prev_src = set(prev_curves['Lx']['source'])
        prev_key = {di_key: next((s for s in (di_key, 'b_nullDI', 'b0_nullDI', 'b9_nullDI') if s in prev_src), di_key)}
        for x, nm in (('Lx', 'reflen'), ('T', 'teamsize')):
            cur, prev = curves[x], prev_curves[x]
            if x == 'Lx':
                prev['Lx'] = prev['Lx'].astype(str); cur = cur.assign(Lx=cur['Lx'].astype(str))
            for k in KEYS:
                pk = prev_key.get(k, k)
                for gl, _, _ in GROUPS:
                    c = cur[(cur.source == k) & (cur.G == gl)]
                    p = prev[(prev.source == pk) & (prev.G == gl)]
                    m = c.merge(p, on=[x], suffixes=('', '_prev'))
                    if m.empty:
                        comp_rows.append(dict(source=k, axis=nm, G=gl, note='no previous rows')); continue
                    rel = ((m['fine_fe_log'] - m['fine_fe_log_prev']).abs() / m['fine_fe_log_prev'].abs()).max()
                    n_rel = ((m['n'] - m['n_prev']).abs() / m['n_prev']).max()
                    sc = slopes[(slopes.source == k) & (slopes.G == gl) & (slopes.axis == ('L' if x == 'Lx' else 'T'))].iloc[0]
                    sp = prev_slopes[(prev_slopes.source == pk) & (prev_slopes.G == gl) & (prev_slopes.axis == ('L' if x == 'Lx' else 'T'))]
                    scol = 'slope_log_fineFE_1_50' if x == 'Lx' else 'slope_fineFE'
                    comp_rows.append(dict(source=k, replicas=REP[k], source_prev=pk, axis=nm, G=gl, points=len(m),
                                          max_rel_change_fine_fe_log=rel, max_rel_change_n=n_rel,
                                          slope_now=sc[scol], slope_prev=float(sp[scol].iloc[0]) if len(sp) else np.nan,
                                          slope_col=scol))
        comp = pd.DataFrame(comp_rows); save(comp, 'comparison-vs-previous'); print(comp.to_string())
    except (IndexError, FileNotFoundError) as e:
        print(f'comparison skipped: {e}')

    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    cmap = plt.get_cmap('viridis'); col = {g: cmap(i / (len(GROUPS) - 1) * 0.9) for i, (g, _, _) in enumerate(GROUPS)}

    def panel(ax, x, k, title):
        t = curves[x][curves[x].source == k]
        logy = k in LOG_KEYS
        ycol = 'fine_fe_log' if logy else 'fine_fe'
        for gl, _, _ in GROUPS:
            s = t[t.G == gl]
            if x == 'Lx':
                s = s.sort_values('Llow')
                sg = s[s['single']]
                ax.plot(sg['r_mean'], sg[ycol], '-o', color=col[gl], ms=2.5, lw=1.3, label=f'c = {gl}')
                c1 = s[s.Lx == '51-63']; c2 = s[s.Lx == '64+']
                ax.plot(c1['r_mean'], c1[ycol], 'o', color=col[gl], ms=4, mfc='none')
                ax.plot([X64] * len(c2), c2[ycol], 'o', color=col[gl], ms=4, mfc='none')
                ax.set_xscale('log', base=2); ax.set_xticks([1, 2, 4, 8, 16, 32, X64]); ax.set_xticklabels(['1', '2', '4', '8', '16', '32', '64+'])
                ax.set_xlim(0.8, X64 * 1.3); ax.axvspan(0.8, 4.5, color='0.9', zorder=0)
            else:
                s = s.sort_values(x)
                ax.plot(s[x], s[ycol], '-o', color=col[gl], ms=2.5, lw=1.3, label=f'c = {gl}')
        if logy:
            ax.set_yscale('log')
        else:
            ax.axhline(0, color='k', lw=0.5)
        ax.set_title(f'{title} [{REP[k]}; log y]', fontsize=9); ax.tick_params(labelsize=7)
        ax.set_xlabel('reference count (64+ = all papers with 64 or more references)' if x == 'Lx' else 'team size (10 = 10+)', fontsize=8)

    for x, fname, xname in (('Lx', 'figA-merged-c-groups-vs-reflen', 'reference count'), ('T', 'figB-merged-c-groups-vs-teamsize', 'team size')):
        fig, axs = plt.subplots(1, 3, figsize=(13, 3.8))
        panel(axs[0], x, di_key, f'row h: null DI | c vs {xname}')
        panel(axs[1], x, 'e_null1Du', f'row k: null 1D | c vs {xname}')
        panel(axs[2], x, 'e_null1Dwc', f'null weighted 1D | c vs {xname}')
        axs[0].legend(fontsize=7, frameon=False, title='in-network citers', title_fontsize=7)
        extra_note = ' (grey band: reflen 1-4; hollow markers: bin 51-63 at its mean reflen, and 64+)' if x == 'Lx' else ''
        fig.suptitle('Five citation groups, composition inside each group removed with the 20 fine strata (on log y)\n'
                     f'diInf, pub_year<=2019, reflen>=1 (WWE filter), c>=1; null DI {di_rep}, null 1D {REP["e_null1Du"]}{extra_note}', fontsize=9)
        fig.tight_layout(); fig.savefig(out / f'{PREFIX}{fname}.pdf'); plt.close(fig)
    print('figures written'); return 0


if __name__ == '__main__':
    sys.exit(main())
