#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rebuild the production intermediate tree (B) from the published paper-level files (data-raw/), so that the
unchanged Stage B programs (Stage M, Stage H2, award-teamsize) run on the public data exactly as they ran on the cluster.

The production programs discover their inputs by folder layout and file name:

    <ROOT>/data-intermediate/citation-network/paper-meta/paper-meta-<dd>.parquet       index paper_id
    <ROOT>/data-intermediate/citation-network/pub-year/community_sizes.json
    <ROOT>/data-intermediate/citation-network/sciscinet-builtin/builtin-<dd>.parquet   index paper_id, sciscinet_disruption
    <ROOT>/data-intermediate/dscore/di-multi-nature2019-2026-07-17/dscore-community-<i>.parquet (+ .done)
            D_<W> ita_<W> tau_<W> kappa_<W> for W in di2 di5 di10 di20 di30 diInf; teamsize reflen citation_count pub_year network_outdegree
    <ROOT>/data-intermediate/dscore/di-multi-shuffledDI-2026-11-24-replica-<r>/dscore-community-<i>.parquet (+ .done)
            D_diInf ita_diInf tau_diInf kappa_diInf; the shared focal columns
    <ROOT>/data-intermediate/dscore-exact-1D/2026-10-29/dscore-community-<i>.parquet (+ .done)
            oneDu_<W> citers_<W> for the six windows; oneDwc_diInf; oneDwc_<finite W> = NaN (not published, see below)
    <ROOT>/data-intermediate/dscore-exact-1D-shuffled/2026-10-30/replica-<r>/dscore-community-<i>.parquet (+ .done)
            oneDu_diInf oneDwc_diInf citers_diInf
    <ROOT>/data-ground-truth/<benchmark>.csv                                            (split-benchmarks.py)

where <dd> = <i> zero-padded = paper_id % 100 (the production community partition), and the published part k holds
communities k, k+10, ..., k+90 (paper_id % 10 == k). Column mapping (the inverse of the data publisher's):

    reference_count -> reflen        citation_count -> citation_count (OpenAlex)      network_outdegree, network_indegree
    DI_HX           -> D_diInf       DI_HX_<W>y -> D_di<W>            N_F/N_B/N_R[_<W>y] -> ita/tau/kappa[_di<W>]
    oneD            -> oneDu_diInf   oneD_<W>y  -> oneDu_di<W>        oneD_weighted (SI, randomized) -> oneDwc_diInf
    citers_<W>      =  N_F_<W>y + N_B_<W>y  (in-network citers inside the window; Stage J's citers_W is this same count)
    DI              -> sciscinet_disruption (rows where it is not null)

Known, intended differences from the production tree:
  * paper-meta and builtin hold only the analysed population (teamsize > 0 and reflen > 0). Every Stage B program filters on
    these conditions (or stricter), so no statistic USED IN THE PAPER changes. Two diagnostic outputs do change and are
    excluded by compare-with-published.py: the builtin table's mean_D_percentile / std_D_percentile (the production
    percentile reference set included SciSciNet-matched papers outside this population) and the award statistics'
    n_in_corpus / in_corpus (corpus membership of benchmark papers that fail the population rule).
  * the citation-weighted exact 1D at finite windows (oneDwc_di2 ... oneDwc_di30) was computed on the cluster but is not
    part of the paper and is not published; the columns are written as NaN so Stage H2's column reads succeed. The
    weighted-1D AUC rows of the finite-window Stage H2 outputs therefore cannot be regenerated (they are not used).
  * run-folder dates are the production ones (pinned in the data publisher), so every discovery rule picks them.

Usage (after downloading data-raw/ into <ROOT>/data-publish/, see code/download-data.py):
    python3 rebuild-intermediate-from-data-raw.py                      # all ten parts, ~2 GB RAM, writes ~40 GB
    python3 rebuild-intermediate-from-data-raw.py --parts 0            # one part (communities 0,10,...,90) for a smoke test
    python3 rebuild-intermediate-from-data-raw.py --what main          # paper-meta + builtin + nature2019 + exact 1D only
Every execution archives its own source, log and metadata under <ROOT>/experiment/<run-date>-rebuild-intermediate/.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sys
import traceback
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'code'))
from utils import ROOT, NUM_COMMUNITIES  # noqa: E402

NY = ZoneInfo('America/New_York')
JOB = 'rebuild-intermediate'
WINDOWS = {'2y': 'di2', '5y': 'di5', '10y': 'di10', '20y': 'di20', '30y': 'di30'}
# Production folder names (pinned by the data publisher of 2026-12-09); the Stage B programs discover them by pattern.
NATURE_FOLDER = 'dscore/di-multi-nature2019-2026-07-17'
NULL_DI_FOLDER = 'dscore/di-multi-shuffledDI-2026-11-24-replica-{r}'
EXACT_FOLDER = 'dscore-exact-1D/2026-10-29'
NULL_EXACT_FOLDER = 'dscore-exact-1D-shuffled/2026-10-30/replica-{r}'
SHARED = ['teamsize', 'reflen', 'citation_count', 'pub_year', 'network_outdegree']


class Run:
    """AGENTS.md archive: snapshot, log and metadata exist before any work; metadata is rewritten at the end."""

    def __init__(self, root: Path):
        now = datetime.now(NY)
        self.run_date = now.strftime('%Y-%m-%d')
        self.run_id = now.strftime('%Y-%m-%d-%H-%M-%S-%f') + f'-pid{os.getpid()}'
        last = None
        for base in (root / 'experiment', HERE.parent / 'experiment'):
            d = base / f'{self.run_date}-{JOB}'
            try:
                d.mkdir(parents=True, exist_ok=True); (d / f'.probe-{os.getpid()}').touch(); (d / f'.probe-{os.getpid()}').unlink()
                self.dir = d; break
            except OSError as e:
                if e.errno in (1, 13, 30): last = e; continue
                raise
        else:
            raise SystemExit(f'no writable run directory under {root}/experiment: {last}')
        src = Path(__file__).resolve()
        self.snapshot = self.dir / f'{src.stem}-{self.run_id}{src.suffix}'
        with open(self.snapshot, 'xb') as f:
            f.write(src.read_bytes())
        self.log = open(self.dir / f'{self.run_date}-{JOB}-{self.run_id}.log', 'x', buffering=1)
        self.meta_path = self.dir / f'{self.run_date}-{JOB}-{self.run_id}-meta.json'
        self.meta = {'job': JOB, 'run_id': self.run_id, 'start': now.isoformat(), 'timezone': 'America/New_York', 'status': 'running',
                     'command': sys.argv, 'cwd': os.getcwd(), 'source': str(src), 'snapshot': str(self.snapshot),
                     'snapshot_sha256': hashlib.sha256(self.snapshot.read_bytes()).hexdigest(), 'host': platform.node(),
                     'python': sys.version, 'outputs': {}}
        self.write()

    def write(self):
        tmp = self.meta_path.with_suffix('.tmp'); tmp.write_text(json.dumps(self.meta, indent=1, default=str)); os.replace(tmp, self.meta_path)

    def say(self, text):
        line = f'[{datetime.now(NY):%H:%M:%S}] {text}'
        print(line, flush=True); self.log.write(line + '\n')

    def finish(self, status):
        self.meta.update(end=datetime.now(NY).isoformat(), status=status); self.write(); self.say(f'status {status}; metadata {self.meta_path}')


class CommunityWriters:
    """One streaming parquet writer per community file. Frames arrive as chunks (one per input row group); the
    pandas index paper_id is stored the production way (a `paper_id` column + pandas index metadata), so
    pd.read_parquet(path, columns=[...]) returns a frame indexed by paper_id exactly as for the cluster files."""

    def __init__(self, run: Run, overwrite: bool):
        self.run, self.overwrite, self.w, self.rows, self.schema = run, overwrite, {}, {}, {}

    def write(self, path: Path, df):
        import pyarrow as pa
        import pyarrow.parquet as pq
        if path not in self.w:
            if path.exists() and not self.overwrite:
                raise FileExistsError(f'{path} exists (use --overwrite)')
            path.parent.mkdir(parents=True, exist_ok=True)
            t = pa.Table.from_pandas(df, preserve_index=True)
            self.schema[path] = t.schema
            self.w[path] = pq.ParquetWriter(path.with_name('.' + path.name + '.tmp'), t.schema, compression='snappy')
            self.rows[path] = 0
        else:
            t = pa.Table.from_pandas(df, preserve_index=True).cast(self.schema[path])
        self.w[path].write_table(t)
        self.rows[path] += len(df)

    def close(self):
        for path, w in self.w.items():
            w.close()
            os.replace(path.with_name('.' + path.name + '.tmp'), path)
            done_marker(path) if 'dscore-community-' in path.name else None
            self.run.meta['outputs'][str(path.relative_to(ROOT)) if ROOT in path.parents else str(path)] = {
                'rows': int(self.rows[path]), 'bytes': path.stat().st_size}
        self.w.clear()

    def abort(self):
        for path, w in self.w.items():
            w.close()
            tmp = path.with_name('.' + path.name + '.tmp')
            if tmp.exists():
                tmp.unlink()
        self.w.clear()


def done_marker(path: Path):
    path.with_suffix('.done').touch()


def numpy_dtypes(path: Path) -> dict:
    """Target numpy dtype per column, decided once per file from the parquet statistics so every chunk agrees:
    integer columns without nulls -> int64, with nulls -> float64 (NaN), floats -> float64, strings -> object.
    These are the dtypes the production Stage E / J / paper-meta files carry (pandas default parquet round trip)."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    f = pq.ParquetFile(path); md = f.metadata; schema = f.schema_arrow
    nulls = {name: 0 for name in schema.names}
    for g in range(md.num_row_groups):
        rg = md.row_group(g)
        for c in range(rg.num_columns):
            col = rg.column(c)
            if col.statistics is not None and col.statistics.null_count is not None:
                nulls[col.path_in_schema] += col.statistics.null_count
    out = {}
    for field in schema:
        if pa.types.is_integer(field.type):
            out[field.name] = 'int64' if nulls[field.name] == 0 else 'float64'
        elif pa.types.is_floating(field.type):
            out[field.name] = 'float64'
        else:
            out[field.name] = 'object'
    return out


def batches(path: Path, columns=None):
    """Row groups of a published file as pandas frames with numpy dtypes (stable across chunks); index = paper_id."""
    import pandas as pd
    import pyarrow.parquet as pq
    dtypes = numpy_dtypes(path)
    f = pq.ParquetFile(path)
    for g in range(f.metadata.num_row_groups):
        t = f.read_row_group(g, columns=columns)
        df = t.to_pandas()
        ids = df['openalex_id'].str.slice(1).astype('int64').to_numpy()
        df = df.drop(columns=['openalex_id'])
        for c in df.columns:
            if dtypes[c] == 'object':
                df[c] = df[c].astype(object).where(df[c].notna(), None)
            else:
                df[c] = df[c].astype(dtypes[c])
        df.index = pd.Index(ids, name='paper_id')
        yield df


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--data-raw', type=Path, default=ROOT / 'data-publish' / 'data-raw', help='published paper-level files')
    ap.add_argument('--out-root', type=Path, default=ROOT, help='workspace receiving data-intermediate/ (default: DISRUPT_PROJECT_ROOT)')
    ap.add_argument('--parts', default='all', help='last digits to rebuild, e.g. 0 or 0,3 (default all ten)')
    ap.add_argument('--what', nargs='+', default=['main', 'SI', 'randomized'], choices=['main', 'SI', 'randomized'],
                    help='main: paper-meta, builtin, nature2019 (diInf) and exact 1D (diInf); SI: the finite windows '
                         '(requires main in the same run); randomized: the ten null replicas')
    ap.add_argument('--replicas', default='all', help='randomized replicas, default 0-9')
    ap.add_argument('--overwrite', action='store_true', help='replace existing community files')
    args = ap.parse_args()
    run = Run(args.out_root)
    try:
        import numpy as np
        import pandas as pd
        run.meta.update(numpy=np.__version__, pandas=pd.__version__)
        parts = list(range(10)) if args.parts == 'all' else sorted({int(x) for x in args.parts.split(',')})
        replicas = list(range(10)) if args.replicas == 'all' else sorted({int(x) for x in args.replicas.split(',')})
        if 'SI' in args.what and 'main' not in args.what:
            raise SystemExit('--what SI needs main in the same run (the finite windows share the Stage E / J files)')
        inter = args.out_root / 'data-intermediate'
        run.say(f'data-raw {args.data_raw}; out {inter}; parts {parts}; what {args.what}; replicas {replicas}')
        for name in ['main', 'SI'] + [f'randomized-replica-{r}' for r in replicas]:
            for k in parts:
                need = (name == 'main' and 'main' in args.what) or (name == 'SI' and 'SI' in args.what) or (name.startswith('randomized') and 'randomized' in args.what)
                if need and not (args.data_raw / f'{name}-part-{k}.parquet').is_file():
                    raise FileNotFoundError(args.data_raw / f'{name}-part-{k}.parquet')
        sizes: dict = {}
        F64 = 'float64'

        def shared_of(df):
            return pd.DataFrame({'teamsize': df['teamsize'], 'reflen': df['reference_count'], 'citation_count': df['citation_count'],
                                 'pub_year': df['pub_year'], 'network_outdegree': df['network_outdegree'] if 'network_outdegree' in df
                                 else np.full(len(df), np.nan)}, index=df.index)

        for k in parts:
            comms = [k + 10 * j for j in range(10)]
            if 'main' in args.what:
                W = CommunityWriters(run, args.overwrite)
                try:
                    si_iter = batches(args.data_raw / f'SI-part-{k}.parquet') if 'SI' in args.what else None
                    for m in batches(args.data_raw / f'main-part-{k}.parquet'):
                        s = next(si_iter) if si_iter is not None else None
                        if s is not None and not s.index.equals(m.index):
                            raise ValueError(f'part {k}: SI and main row order differ (lockstep read)')
                        comm = m.index.to_numpy() % NUM_COMMUNITIES
                        for c in comms:
                            sel = comm == c
                            if not sel.any():
                                continue
                            mm = m[sel]; sizes[c] = sizes.get(c, 0) + int(len(mm))
                            shared = shared_of(mm)
                            meta = pd.DataFrame({'teamsize': mm['teamsize'], 'reflen': mm['reference_count'], 'pub_year': mm['pub_year'],
                                                 'citation_count': mm['citation_count'], 'domain': mm['domain'],
                                                 'network_outdegree': mm['network_outdegree'], 'network_indegree': mm['network_indegree']}, index=mm.index)
                            W.write(inter / 'citation-network' / 'paper-meta' / f'paper-meta-{c:02d}.parquet', meta)
                            b = mm.loc[mm['DI'].notna(), ['DI']].rename(columns={'DI': 'sciscinet_disruption'})
                            W.write(inter / 'citation-network' / 'sciscinet-builtin' / f'builtin-{c:02d}.parquet', b)
                            e = shared.copy()
                            e['D_diInf'] = mm['DI_HX']; e['ita_diInf'] = mm['N_F']; e['tau_diInf'] = mm['N_B']; e['kappa_diInf'] = mm['N_R']
                            j = shared.copy()
                            j['oneDu_diInf'] = mm['oneD']; j['citers_diInf'] = (mm['N_F'] + mm['N_B']).astype(F64)
                            j['oneDwc_diInf'] = s[sel]['oneD_weighted'] if s is not None else np.full(len(mm), np.nan)   # weighted 1D is published in SI-part-k
                            if s is not None:
                                ss = s[sel]
                                for wy, w in WINDOWS.items():
                                    e[f'D_{w}'] = ss[f'DI_HX_{wy}']; e[f'ita_{w}'] = ss[f'N_F_{wy}']; e[f'tau_{w}'] = ss[f'N_B_{wy}']; e[f'kappa_{w}'] = ss[f'N_R_{wy}']
                                    j[f'oneDu_{w}'] = ss[f'oneD_{wy}']; j[f'citers_{w}'] = (ss[f'N_F_{wy}'] + ss[f'N_B_{wy}']).astype(F64)
                                    j[f'oneDwc_{w}'] = np.full(len(ss), np.nan)     # not published (unused in the paper)
                            W.write(inter / NATURE_FOLDER / f'dscore-community-{c}.parquet', e)
                            W.write(inter / EXACT_FOLDER / f'dscore-community-{c}.parquet', j)
                    W.close()
                except BaseException:
                    W.abort(); raise
                run.say(f'part {k}: communities {comms[0]}..{comms[-1]} -> paper-meta, builtin, nature2019, exact 1D'
                        + (' (six windows)' if 'SI' in args.what else ' (diInf only)'))
            if 'randomized' in args.what:
                for r in replicas:
                    W = CommunityWriters(run, args.overwrite)
                    try:
                        n = 0
                        for x in batches(args.data_raw / f'randomized-replica-{r}-part-{k}.parquet'):
                            comm = x.index.to_numpy() % NUM_COMMUNITIES; n += len(x)
                            for c in comms:
                                sel = comm == c
                                if not sel.any():
                                    continue
                                xx = x[sel]
                                if 'main' not in args.what:
                                    sizes[c] = sizes.get(c, 0) + int(len(xx))
                                shared = shared_of(xx)
                                e = shared.copy()
                                e['D_diInf'] = xx['DI_HX']; e['ita_diInf'] = xx['N_F']; e['tau_diInf'] = xx['N_B']; e['kappa_diInf'] = xx['N_R']
                                W.write(inter / NULL_DI_FOLDER.format(r=r) / f'dscore-community-{c}.parquet', e)
                                l = shared.copy()
                                l['oneDu_diInf'] = xx['oneD']; l['oneDwc_diInf'] = xx['oneD_weighted']; l['citers_diInf'] = (xx['N_F'] + xx['N_B']).astype(F64)
                                W.write(inter / NULL_EXACT_FOLDER.format(r=r) / f'dscore-community-{c}.parquet', l)
                        W.close()
                    except BaseException:
                        W.abort(); raise
                    run.say(f'part {k}: replica {r} -> {n:,} rows into 10 communities (null DI + null 1D)')
        # community_sizes.json: Stage M / Stage E completeness checks compare against these counts
        sizes_file = inter / 'citation-network' / 'pub-year' / 'community_sizes.json'
        sizes_file.parent.mkdir(parents=True, exist_ok=True)
        old = json.loads(sizes_file.read_text()) if sizes_file.exists() else [0] * NUM_COMMUNITIES
        for c, n in sizes.items():
            old[c] = n
        sizes_file.write_text(json.dumps(old))
        run.say(f'community_sizes.json: {sum(1 for n in old if n)} communities filled, {sum(old):,} papers')
        run.meta['outputs']['community_sizes'] = old
        run.finish('ok')
        return 0
    except BaseException:
        traceback.print_exc(); run.log.write(traceback.format_exc()); run.finish('exception'); raise


if __name__ == '__main__':
    sys.exit(main())
