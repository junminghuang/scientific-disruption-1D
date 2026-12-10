#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Data publisher: build the public data package of "Large scientific teams are more, not less, disruptive"
(Nature manuscript 2026-11-34953) from the production outputs on the cluster. v5 (2026-12-09; v2/v3 after peer review, v4 Slurm array support, v5 after the
second peer review: per-output locks, SIGTERM cleanup, frozen-code identity and full inventory/size/footer checks in --merge-manifests).

    output : <PROJECT_ROOT>/data-publish/
                 data-raw/   main-part-<k>.parquet (k = 0..9)                   paper-level, real network, main text
                             SI-part-<k>.parquet                                paper-level, finite windows + weighted 1D
                             randomized-replica-<r>-part-<k>.parquet (r = 0..9) paper-level, degree-preserving null
                             benchmarks.csv                                     six ground-truth lists, (openalex_id, dataset) key
                 data-stat/  statistical tables: Stage M long tables (+ .stageF-busy/*.seeds, no algo4), merged-c tables, Stage H2
                             folders (window-2y ... window-unrestricted, window-unrestricted-ref10), award-teamsize-*.csv
                 <run-date>-data-publisher-manifest.json   every written file: bytes, sha256, rows, sources;
                                                                   the six benchmark lists verbatim (provenance of benchmarks.csv)
    run dir: <PROJECT_ROOT>/experiment/<run-date>-data-publisher/ (fallback project/experiment/...):
             exclusive source snapshot, log and run metadata written BEFORE imports, argument parsing and work.

Ruling (Junming, 2026-12-09, final). Column semantics:
    openalex_id        'W' + OpenAlex numeric work id (the production paper_id)
    teamsize           number of authors                                             paper-meta `teamsize`
    domain             OpenAlex top-level domain                                      paper-meta `domain`
    pub_year           publication year                                              paper-meta `pub_year`
    reference_count    len(referenced_works) in OpenAlex                               paper-meta `reflen`
    citation_count     OpenAlex cited_by_count (snapshot, all sources)               paper-meta `citation_count`
    network_outdegree  references inside the article-only citation network            paper-meta `network_outdegree`
    network_indegree   citers inside the article-only citation network (all time)     paper-meta `network_indegree`
    oneD               exact uniform one-reference disruption, unrestricted window    Stage J `oneDu_diInf`
    oneD_<W>y          same, citation window W years                                  Stage J `oneDu_di<W>`
    oneD_weighted      exact citation-weighted 1D, unrestricted window                Stage J `oneDwc_diInf`
    DI                 SciSciNet V2 published disruption (window-free; NaN if unmatched) builtin `sciscinet_disruption`
    DI_HX              our implementation of the disruption index, unrestricted window Stage E `D_diInf`
    DI_HX_<W>y         same, window W                                                 Stage E `D_di<W>`
    N_F, N_B, N_R      the three counts of DI_HX (i, j, k of Wu-Wang-Evans 2019)     Stage E `ita_*`, `tau_*`, `kappa_*`
    (randomized files) the same quantities computed on shuffled replica r            Stage E shuffledDI/algo5, Stage L

Row rule for main / SI / randomized: paper-meta rows with teamsize > 0 and reflen > 0, no other filter. This is the
population Stage E / J / L score (prepare_focal_meta), so every row must have a score row in every source; a missing
score ROW is an error (--allow-missing-scores downgrades it to NaN + a manifest count). Undefined scores inside a row
(NaN D, NaN finite windows for focals without a year, SciSciNet unmatched) stay NaN. The manuscript cohort
(pub_year <= 2019, citation_count >= 1, domain known) is a downstream rule; its count is printed for the log.

Sharding: part k = papers whose numeric id ends in k = production communities k, k+10, ..., k+90 (community = id % 100),
written community by community (streamed; each community block sorted by id; ids unique within a part).

Sources are PINNED to the production folders of 2026-12-09-tree.txt.gz (never "newest"); each can be overridden and
every resolved path is logged and written to the manifest. Consolidated dscore-community-<i>.parquet + .done required.

USAGE (login node; sequential; ~1 GB RAM; hours for the 100 randomized files):
    python3 2026-12-09-data-publisher.py                        # everything, pinned production sources
    python3 2026-12-09-data-publisher.py --what main SI stat    # a subset
    python3 2026-12-09-data-publisher.py --check-only           # resolve + validate every input, write nothing
    python3 2026-12-09-data-publisher.py --parts 0 --communities 0,10 --replicas 0 --out-dir /tmp/x   # smoke (PARTIAL)
SLURM (2026-12-09-data-publisher.sh): an array of 21 tasks writes disjoint files into the same data-publish/
    (task 0 benchmarks+stat, 1-10 main+SI --parts k, 11-20 randomized --parts k); each task leaves its own manifest
    (exclusively created, never overwritten), and a dependent job runs --merge-manifests to fold them into one:
    python3 2026-12-09-data-publisher.py --merge-manifests      # <run-date>-data-publisher-manifest-merged.json
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import sys
import traceback
from datetime import datetime
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

NY = ZoneInfo('America/New_York')
HELPER = 'run'
JOB = 'data-publisher'
NUM_COMMUNITIES = 100
WINDOWS_FINITE = [2, 5, 10, 20, 30]
DATE_RE = r'\d{4}-\d{2}-\d{2}'
MANUSCRIPT_COHORT_N = 53_162_256          # \OAsize: pub_year <= 2019, citation_count >= 1, domain known

# ----------------------------------------------------------------------------- pinned production sources (tree of 2026-12-09)
PINNED = {
    'paper_meta': 'data-intermediate/citation-network/paper-meta',
    'builtin': 'data-intermediate/citation-network/sciscinet-builtin',
    'nature2019': 'data-intermediate/dscore/di-multi-nature2019-2026-07-17',
    'exact_1D': 'data-intermediate/dscore-exact-1D/2026-10-29',
    'null_1D_base': 'data-intermediate/dscore-exact-1D-shuffled/2026-10-30',           # + /replica-<r>
    'null_DI': {0: 'data-intermediate/dscore/di-multi-algo5-2026-07-28-replica-0',   # algo5 = pre-2026-08-15 name of shuffledDI
                1: 'data-intermediate/dscore/di-multi-algo5-2026-07-28-replica-1',
                2: 'data-intermediate/dscore/di-multi-shuffledDI-2026-11-24-replica-2',
                **{r: f'data-intermediate/dscore/di-multi-algo5-2026-07-29-replica-{r}' for r in range(3, 10)}},
    'stat': 'data-intermediate/evaluation/2026-10-30',
    'merged_c': 'data-intermediate/evaluation/2026-12-09-merged-c-groups-reflen1-v5',
    'validation': 'data-intermediate/validation/2026-11-11-exact1D',           # + /2026-11-11-<window>
    'validation_ref10': 'data-intermediate/validation/2026-11-17-exact1D-reflen10/2026-11-17-diInf',
    'award': 'data-intermediate/nobel-teamsize',
    'ground_truth': 'data-ground-truth',
}
MERGED_C_PREFIX = ''            # dated prefix of the merged-c files in the production folder, stripped on publication
AWARD_PREFIX = ''               # same for the award-teamsize tables (production copies carried dated prefixes)
GROUND_TRUTH_PREFIX = ''
WINDOW_FOLDER = {'di2': 'window-2y', 'di5': 'window-5y', 'di10': 'window-10y', 'di20': 'window-20y',
                 'di30': 'window-30y', 'diInf': 'window-unrestricted'}
NULL_METRICS_WITH_MANIFEST = ('shuffledDI', 'shuffled1Du', 'shuffled1Dwc')

# ----------------------------------------------------------------------------- FORMAT (the ruling)
MAIN_COLUMNS = ['openalex_id', 'teamsize', 'domain', 'pub_year', 'reference_count', 'citation_count',
                'network_outdegree', 'network_indegree', 'oneD', 'DI', 'DI_HX', 'N_B', 'N_F', 'N_R']
RANDOMIZED_COLUMNS = ['openalex_id', 'teamsize', 'reference_count', 'citation_count', 'domain', 'pub_year',
                      'oneD', 'DI_HX', 'N_F', 'N_B', 'N_R', 'oneD_weighted']
SI_COLUMNS = (['openalex_id'] + [f'oneD_{w}y' for w in WINDOWS_FINITE] + ['oneD_weighted']
              + [f'DI_HX_{w}y' for w in WINDOWS_FINITE]
              + [f'N_F_{w}y' for w in WINDOWS_FINITE] + [f'N_B_{w}y' for w in WINDOWS_FINITE]
              + [f'N_R_{w}y' for w in WINDOWS_FINITE])
BENCHMARK_COLUMNS = ['openalex_id', 'dataset', 'title', 'doi', 'year', 'match_method', 'status']
BENCHMARKS = ['nobel', 'lasker', 'turing_award', 'aps_milestones', 'science_breakthrough', 'cs_test_of_time']
SHARED_META = ['teamsize', 'reflen', 'citation_count', 'pub_year']   # carried by every score source; must equal paper-meta
STRING_COLUMNS = {'openalex_id', 'domain'}


def column_type(name: str) -> str:
    if name in STRING_COLUMNS:
        return 'string'
    if name.startswith(('oneD', 'DI')):
        return 'float'
    return 'int'                      # teamsize, pub_year, counts, degrees, N_*


# ----------------------------------------------------------------------------- run directory (AGENTS.md), before anything else
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


class Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, text):
        for s in self.streams:
            s.write(text); s.flush()

    def flush(self):
        for s in self.streams:
            s.flush()


def make_run_dir(root: Path, run_date: str) -> Path:
    last = None
    for base in (root / 'experiment', root / 'project' / 'experiment'):
        run_dir = base / f'{run_date}-{JOB}'
        try:
            run_dir.mkdir(parents=True, exist_ok=True)
            probe = run_dir / f'.probe-{os.getpid()}'
            probe.touch(); probe.unlink()
            return run_dir
        except OSError as e:
            if e.errno in (13, 1, 30):              # EACCES, EPERM, EROFS
                last = e; continue
            raise
    raise SystemExit(f'no writable run directory under {root}/experiment or project/experiment: {last}')


class Run:
    """Snapshot + log + metadata; the metadata file exists from the start and is rewritten at the end."""

    def __init__(self, root: Path):
        now = datetime.now(NY)
        self.run_date = now.strftime('%Y-%m-%d')
        self.run_id = now.strftime('%Y-%m-%d-%H-%M-%S-%f') + f'-pid{os.getpid()}'
        self.run_dir = make_run_dir(root, self.run_date)
        src = Path(__file__).resolve()
        self.snapshot = self.run_dir / f'{src.stem}-{self.run_id}{src.suffix}'
        with open(self.snapshot, 'xb') as f:                         # exclusive: never overwrite another run's snapshot
            f.write(src.read_bytes())
        self.log_path = self.run_dir / f'{self.run_date}-{JOB}-{self.run_id}.log'
        self.log_file = open(self.log_path, 'x', buffering=1)
        sys.stdout = Tee(sys.__stdout__, self.log_file)
        sys.stderr = Tee(sys.__stderr__, self.log_file)
        self.meta = {'job': JOB, 'helper': HELPER, 'run_id': self.run_id, 'run_date': self.run_date,
                     'timezone': 'America/New_York', 'start': now.isoformat(), 'status': 'running', 'command': sys.argv,
                     'cwd': os.getcwd(), 'source': str(src), 'snapshot': str(self.snapshot),
                     'snapshot_sha256': sha256_file(self.snapshot), 'log': str(self.log_path), 'hostname': platform.node(),
                     'python': sys.version, 'slurm_job_id': os.environ.get('SLURM_JOB_ID'), 'inputs': {}, 'outputs': {}}
        self.meta_path = self.run_dir / f'{self.run_date}-{JOB}-{self.run_id}-meta.json'
        self.write_meta()
        print(f'[run] {self.run_dir}  id {self.run_id}')

    def write_meta(self):
        tmp = self.meta_path.with_name(self.meta_path.name + '.tmp')
        tmp.write_text(json.dumps(self.meta, indent=1, default=str))
        os.replace(tmp, self.meta_path)

    def finish(self, status):
        self.meta['end'] = datetime.now(NY).isoformat()
        self.meta['status'] = status
        self.write_meta()
        print(f'[run] status {status}; metadata -> {self.meta_path}')


def ts() -> str:
    return datetime.now(NY).strftime('%H:%M:%S')


# ----------------------------------------------------------------------------- readers (after the imports in main)
def read_indexed(path: Path, columns: list[str]) -> 'pd.DataFrame':
    """Production parquet -> frame indexed by int64 paper_id (stored either as the pandas index or as a column)."""
    schema = pq.read_schema(path)
    names = schema.names
    missing = [c for c in columns if c not in names]
    if missing:
        raise KeyError(f'{path}: missing columns {missing}; has {names}')
    idcol = 'paper_id' if 'paper_id' in names else None
    if idcol is None:
        pandas_meta = json.loads((schema.metadata or {}).get(b'pandas', b'{}'))
        idx = [c for c in pandas_meta.get('index_columns', []) if isinstance(c, str)]
        if len(idx) == 1:
            idcol = idx[0]
    if idcol is None:
        raise KeyError(f'{path}: no paper_id column or single named index')
    table = pq.read_table(path, columns=[idcol] + columns)
    ids = table[idcol].to_numpy()
    if not np.issubdtype(ids.dtype, np.integer):
        raise TypeError(f'{path}: paper ids are {ids.dtype}, expected integers')
    df = table.drop([idcol]).to_pandas(ignore_metadata=True)
    df.index = pd.Index(ids.astype('int64'), name='paper_id')
    if not df.index.is_unique:
        raise ValueError(f'{path}: duplicate paper_id')
    return df


def read_scores(folder: Path, community: int, columns: list[str], require_done: bool) -> 'pd.DataFrame':
    path = folder / f'dscore-community-{community}.parquet'
    if not path.is_file():
        raise FileNotFoundError(f'{path} (consolidated Stage E/J/L file required; no batch-shard fallback)')
    if require_done and not path.with_suffix('.done').is_file():
        raise FileNotFoundError(f'{path}: no .done marker (community not consolidated)')
    return read_indexed(path, columns + SHARED_META)


def read_paper_meta(paper_meta_folder: Path, community: int) -> 'pd.DataFrame':
    cols = ['teamsize', 'reflen', 'pub_year', 'citation_count', 'domain', 'network_outdegree', 'network_indegree']
    meta = read_indexed(paper_meta_folder / f'paper-meta-{community:02d}.parquet', cols)
    keep = (meta['teamsize'].astype('float64') > 0) & (meta['reflen'].astype('float64') > 0)   # NaN -> False
    meta = meta[keep.to_numpy()].sort_index()
    if len(meta) and not ((meta.index.to_numpy() % NUM_COMMUNITIES) == community).all():
        raise ValueError(f'paper-meta-{community:02d}: ids outside community {community}')
    return meta


class Coverage:
    """Fail-closed alignment of a score source to the population; counts go to the manifest."""

    def __init__(self, allow_missing: bool, allow_meta_mismatch: bool):
        self.allow_missing, self.allow_meta_mismatch = allow_missing, allow_meta_mismatch
        self.missing_rows: dict[str, int] = {}
        self.meta_mismatch: dict[str, int] = {}
        self.builtin_outside_population: dict[str, int] = {}

    def align(self, scores: 'pd.DataFrame', meta: 'pd.DataFrame', label: str) -> 'pd.DataFrame':
        extra = scores.index.difference(meta.index)
        if len(extra):
            raise ValueError(f'{label}: {len(extra)} scored papers are not in the teamsize>0 & reflen>0 population '
                             f'(e.g. {extra[:3].tolist()}); the population rule does not match the production run')
        missing = meta.index.difference(scores.index)
        if len(missing):
            msg = f'{label}: {len(missing)} population papers have no score row (e.g. {missing[:3].tolist()})'
            if not self.allow_missing:
                raise ValueError(msg + '; rerun with --allow-missing-scores to publish them as NaN')
            print('    WARNING ' + msg); self.missing_rows[label] = int(len(missing))
        aligned = scores.reindex(meta.index)
        present = aligned.index.isin(scores.index)
        for col in SHARED_META:
            if col not in aligned.columns:
                continue
            a = aligned[col].to_numpy(dtype='float64')[present]; b = meta[col].to_numpy(dtype='float64')[present]
            bad = int((~((a == b) | (np.isnan(a) & np.isnan(b)))).sum())
            if bad:
                msg = f'{label}: {col} differs from paper-meta in {bad} rows'
                if not self.allow_meta_mismatch:
                    raise ValueError(msg + ' (the score source was built from another paper-meta); --allow-meta-mismatch to continue')
                print('    WARNING ' + msg); self.meta_mismatch[f'{label}/{col}'] = bad
        return aligned.drop(columns=[c for c in SHARED_META if c in aligned.columns])


# ----------------------------------------------------------------------------- arrow output
def arrow_schema(columns: list[str]) -> 'pa.Schema':
    t = {'string': pa.string(), 'float': pa.float64(), 'int': pa.int64()}
    return pa.schema([pa.field(c, t[column_type(c)], nullable=(c != 'openalex_id')) for c in columns])


def to_arrow(frame: 'pd.DataFrame', columns: list[str], label: str) -> 'pa.Table':
    """paper_id index -> openalex_id 'W<id>'; typed, validated columns in the ruling order."""
    ids = frame.index.to_numpy(dtype='int64')
    if len(ids) and (ids[0] <= 0 or not (np.diff(ids) > 0).all()):
        raise ValueError(f'{label}: ids not positive / strictly increasing')
    arrays = []
    for c in columns:
        kind = column_type(c)
        if c == 'openalex_id':
            arrays.append(pa.array(np.char.add('W', ids.astype(str)), type=pa.string()))
        elif kind == 'string':
            arrays.append(pa.array(frame[c].astype(object).where(frame[c].notna(), None).tolist(), type=pa.string()))
        elif kind == 'float':
            v = frame[c].to_numpy(dtype='float64')
            if np.isinf(v).any():
                raise ValueError(f'{label}: {c} has infinite values')
            finite = v[~np.isnan(v)]
            if len(finite) and (np.abs(finite) > 1 + 1e-9).any():
                raise ValueError(f'{label}: {c} outside [-1, 1]')
            arrays.append(pa.array(v, type=pa.float64(), mask=np.isnan(v)))
        else:
            v = frame[c].to_numpy(dtype='float64')
            mask = np.isnan(v)
            if (~np.isfinite(v[~mask])).any() or ((v[~mask] % 1) != 0).any():
                raise ValueError(f'{label}: {c} has non-integral values')
            if c.startswith('N_') and (v[~mask] < 0).any():
                raise ValueError(f'{label}: {c} negative')
            arrays.append(pa.array(np.where(mask, 0, v).astype('int64'), type=pa.int64(), mask=mask))
    return pa.Table.from_arrays(arrays, schema=arrow_schema(columns))


def temp_name(path: Path) -> Path:
    return path.with_name('.' + path.name + f'.tmp-{platform.node()}-{os.getpid()}-{uuid4().hex[:8]}')


def clean_owned_temps(path: Path) -> None:
    """Remove temp files of EARLIER attempts at this very output (our naming convention only). Called while holding the
    output's lock, so they can only be orphans of a task that died with SIGKILL and whose lock was removed by hand."""
    pattern = re.compile(re.escape('.' + path.name + '.tmp-') + r'[^/]+-\d+-[0-9a-f]{8}$')
    for old in path.parent.glob('.' + path.name + '.tmp-*'):
        if pattern.fullmatch(old.name) and old.is_file():
            old.unlink(); print(f'    removed orphan temp of an earlier attempt: {old.name}')


class OutputLock:
    """Exclusive lock directory beside the outputs it protects (<out>/.lock-<name>). Two array tasks (or a re-submission
    overlapping a still-running task) cannot write the same file; the loser fails without touching anything. Released on
    close/exception/SIGTERM; a SIGKILL (OOM) leaves it, and it must then be removed by hand after checking the job is dead."""

    def __init__(self, out: Path, name: str):
        self.path = out / f'.lock-{name}'
        try:
            self.path.mkdir()
        except FileExistsError:
            raise RuntimeError(f'{self.path} exists: another publisher task is writing {name} (or died with SIGKILL); '
                               f'check squeue, then remove the lock by hand') from None

    def release(self):
        try:
            self.path.rmdir()
        except FileNotFoundError:
            pass


class PartWriter:
    """Streams one output parquet: per-output lock, temp file, zstd, atomic rename, manifest entry; refuses to overwrite silently."""

    def __init__(self, path: Path, columns: list[str], part: int, overwrite: bool, out: Path, sources: list, manifest: dict):
        self.lock = OutputLock(out, path.name)
        try:
            if path.exists() and not overwrite:
                raise FileExistsError(f'{path} exists; pass --overwrite to replace it')
            self.path, self.part, self.out, self.sources, self.manifest, self.columns = path, part, out, sources, manifest, columns
            path.parent.mkdir(parents=True, exist_ok=True)
            clean_owned_temps(path)
            self.tmp = temp_name(path)
            self.writer = pq.ParquetWriter(self.tmp, arrow_schema(columns), compression='zstd')
            self.rows = 0; self.seen: list[np.ndarray] = []
        except BaseException:
            self.lock.release(); raise

    def write(self, frame: 'pd.DataFrame', label: str):
        ids = frame.index.to_numpy(dtype='int64')
        if len(ids) and not ((ids % 10) == self.part).all():
            raise ValueError(f'{self.path.name}: {label} has ids whose last digit is not {self.part}')
        table = to_arrow(frame, self.columns, label)
        self.writer.write_table(table, row_group_size=500_000)
        self.rows += len(frame); self.seen.append(ids)

    def close(self, partial: bool):
        try:
            self.writer.close()
            allids = np.concatenate(self.seen) if self.seen else np.zeros(0, dtype='int64')
            if len(np.unique(allids)) != len(allids):
                raise ValueError(f'{self.path.name}: duplicate ids across communities')
            os.replace(self.tmp, self.path)
            self.manifest[str(self.path.relative_to(self.out))] = {
                'rows': int(self.rows), 'bytes': self.path.stat().st_size, 'sha256': sha256_file(self.path),
                'columns': self.columns, 'partial': partial, 'sources': [str(s) for s in self.sources]}
        except BaseException:
            if self.tmp.exists():
                self.tmp.unlink()
            raise
        finally:
            self.lock.release()                   # also after a SIGTERM/OSError during close/rename/hash
        print(f'[{ts()}] wrote {self.path.name}: {self.rows:,} rows, {self.path.stat().st_size / 1e6:,.1f} MB')

    def abort(self):
        try:
            self.writer.close()
        finally:
            try:
                self.tmp.unlink()
            except FileNotFoundError:
                pass
            self.lock.release()


# ----------------------------------------------------------------------------- builders (one community)
def main_frame(meta, e, j, b) -> 'pd.DataFrame':
    df = meta.rename(columns={'reflen': 'reference_count'})
    df = df.join(e.rename(columns={'D_diInf': 'DI_HX', 'ita_diInf': 'N_F', 'tau_diInf': 'N_B', 'kappa_diInf': 'N_R'}))
    df = df.join(j.rename(columns={'oneDu_diInf': 'oneD'}))
    df = df.join(b.rename(columns={'sciscinet_disruption': 'DI'}))
    return df[MAIN_COLUMNS[1:]]


def si_frame(meta, e, j) -> 'pd.DataFrame':
    ren = {'oneDwc_diInf': 'oneD_weighted'}
    for w in WINDOWS_FINITE:
        ren.update({f'oneDu_di{w}': f'oneD_{w}y', f'D_di{w}': f'DI_HX_{w}y', f'ita_di{w}': f'N_F_{w}y',
                    f'tau_di{w}': f'N_B_{w}y', f'kappa_di{w}': f'N_R_{w}y'})
    df = meta[[]].join(e.rename(columns=ren)).join(j.rename(columns=ren))
    return df[SI_COLUMNS[1:]]


def randomized_frame(meta, e, l) -> 'pd.DataFrame':
    df = meta.rename(columns={'reflen': 'reference_count'})
    df = df.join(e.rename(columns={'D_diInf': 'DI_HX', 'ita_diInf': 'N_F', 'tau_diInf': 'N_B', 'kappa_diInf': 'N_R'}))
    df = df.join(l.rename(columns={'oneDu_diInf': 'oneD', 'oneDwc_diInf': 'oneD_weighted'}))
    return df[RANDOMIZED_COLUMNS[1:]]


E_INF = ['D_diInf', 'ita_diInf', 'tau_diInf', 'kappa_diInf']
E_FINITE = [f'{p}_di{w}' for w in WINDOWS_FINITE for p in ('D', 'ita', 'tau', 'kappa')]
J_INF = ['oneDu_diInf']
J_SI = [f'oneDu_di{w}' for w in WINDOWS_FINITE] + ['oneDwc_diInf']
L_INF = ['oneDu_diInf', 'oneDwc_diInf']


# ----------------------------------------------------------------------------- data-stat (statistical tables, copied byte for byte)
def plan_stat(src: dict) -> list[tuple[Path, Path]]:
    """(source file, destination relative to the package) for every data-stat file; fails on anything missing."""
    pairs: list[tuple[Path, Path]] = []
    stat = src['stat']
    if not stat.is_dir():
        raise FileNotFoundError(stat)
    for f in sorted(p for p in stat.iterdir() if p.is_file() and not p.name.startswith('.')):
        pairs.append((f, Path('data-stat') / f.name))
    busy = stat / '.stageF-busy'
    if not busy.is_dir():
        raise FileNotFoundError(f'{busy}: the .seeds manifests are required (ruling)')
    seeds = [f for f in sorted(busy.glob('*.seeds')) if f.is_file() and 'algo4' not in f.name]
    for f in seeds:
        pairs.append((f, Path('data-stat') / '.stageF-busy' / f.name))
    for metric in NULL_METRICS_WITH_MANIFEST:
        cur = busy / f'di-{metric}-diInf-long.csv.gz.seeds'          # the manifest of the current (gz) ten-replica table
        if not cur.is_file():
            raise FileNotFoundError(f'{cur}: manifest of the pooled {metric} table missing')
        listed = set(cur.read_text().split())
        if listed != {f'replica-{r}' for r in range(10)}:
            raise ValueError(f'{cur}: lists {sorted(listed)}, expected replica-0..9')
        if not (stat / f'di-{metric}-diInf-long.csv.gz').is_file():
            raise FileNotFoundError(stat / f'di-{metric}-diInf-long.csv.gz')
    merged = src['merged_c']
    if not merged.is_dir():
        raise FileNotFoundError(merged)
    for f in sorted(merged.glob('*.csv')):                            # data files only; the two PDFs stay out
        name = f.name[len(MERGED_C_PREFIX):] if f.name.startswith(MERGED_C_PREFIX) else f.name
        pairs.append((f, Path('data-stat') / name))
    if not any(d.name == 'merged-groups-curves-vs-reflen.csv' for _, d in pairs):
        raise FileNotFoundError(f'{merged}: no *merged-groups-curves-vs-reflen.csv')
    for window, label in WINDOW_FOLDER.items():
        d = src['validation'] / f'{src["validation"].name[:10]}-{window}'       # 2026-11-11-<window>
        if not (d / 'stageH2-auc.csv').is_file():
            raise FileNotFoundError(d / 'stageH2-auc.csv')
        for f in sorted(p for p in d.iterdir() if p.is_file()):
            pairs.append((f, Path('data-stat') / label / f.name))
    d = src['validation_ref10']
    if not (d / 'stageH2-auc.csv').is_file():
        raise FileNotFoundError(d / 'stageH2-auc.csv')
    for f in sorted(p for p in d.iterdir() if p.is_file()):
        pairs.append((f, Path('data-stat') / 'window-unrestricted-ref10' / f.name))
    files = sorted(src['award'].glob(f'{AWARD_PREFIX}award-teamsize-*.csv'))
    if len(files) != 3:
        raise FileNotFoundError(f'{src["award"]}: expected 3 files {AWARD_PREFIX}award-teamsize-*.csv, found {[f.name for f in files]}')
    for f in files:
        pairs.append((f, Path('data-stat') / f.name[len(AWARD_PREFIX):]))
    dests = [str(d) for _, d in pairs]
    dup = sorted({d for d in dests if dests.count(d) > 1})
    if dup:
        raise ValueError(f'data-stat destination collisions: {dup}')
    return pairs


def copy_stat(pairs, out: Path, overwrite: bool, manifest: dict) -> None:
    lock = OutputLock(out, 'data-stat')
    tmp = None
    try:
        for srcf, rel in pairs:
            dst = out / rel
            if dst.exists() and not overwrite:
                raise FileExistsError(f'{dst} exists; pass --overwrite to replace it')
            dst.parent.mkdir(parents=True, exist_ok=True)
            clean_owned_temps(dst)
            tmp = temp_name(dst)
            shutil.copyfile(srcf, tmp)
            digest = sha256_file(tmp)
            if digest != sha256_file(srcf):
                raise RuntimeError(f'copy mismatch {srcf}')
            os.replace(tmp, dst); tmp = None
            entry = {'bytes': dst.stat().st_size, 'sha256': digest, 'sources': [str(srcf)]}
            if dst.name.endswith('.csv') or dst.name.endswith('.csv.gz'):
                with (gzip.open if dst.name.endswith('.gz') else open)(dst, 'rt') as f:
                    entry['rows'] = sum(1 for _ in f) - 1
            manifest[str(rel)] = entry
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink()
        lock.release()
    print(f'[{ts()}] data-stat: {len(pairs)} files')


# ----------------------------------------------------------------------------- benchmarks
def normalize_openalex(value) -> str | None:
    if value is None or str(value).strip() == '':
        return None
    m = re.fullmatch(r'(?:https?://openalex\.org/)?(W[1-9]\d*)', str(value).strip())
    if not m:
        raise ValueError(f'unrecognised openalex_id {value!r}')
    return m.group(1)


def normalize_doi(value) -> str | None:
    if value is None or str(value).strip() == '':
        return None
    return re.sub(r'^https?://(dx\.)?doi\.org/', '', str(value).strip(), flags=re.I)


def benchmark_paths(src: dict) -> list:
    return [src['ground_truth'] / f'{GROUND_TRUTH_PREFIX}{name}.csv' for name in BENCHMARKS]


def build_benchmarks(src: dict, manifest: dict, verbose: bool = True) -> 'pd.DataFrame':
    frames = []
    for name in BENCHMARKS:
        path = src['ground_truth'] / f'{GROUND_TRUTH_PREFIX}{name}.csv'
        if not path.is_file():
            raise FileNotFoundError(path)
        raw = pd.read_csv(path, dtype=str, keep_default_na=False, encoding='utf-8-sig')
        raw = raw.replace({'': None})
        if 'openalex_id' not in raw.columns:
            raise KeyError(f'{path.name}: no openalex_id column')
        year_col = next((c for c in ('year', 'publication_year') if c in raw.columns), None)
        title_col = next((c for c in ('title', 'matched_title') if c in raw.columns), None)
        f = pd.DataFrame({
            'openalex_id': raw['openalex_id'].map(normalize_openalex),
            'dataset': name,
            'title': raw[title_col] if title_col else None,
            'doi': raw['doi'].map(normalize_doi) if 'doi' in raw.columns else None,
            'year': raw[year_col] if year_col else None,
            'match_method': raw['match_method'] if 'match_method' in raw.columns else None,   # blank when the list has none
            'status': raw['status'] if 'status' in raw.columns else None,                     # blank when the list has none (ruling)
        })
        if 'dataset' in raw.columns and (raw['dataset'].dropna() != name).any():
            raise ValueError(f'{path.name}: dataset column disagrees with the file name')
        dup = int(f['openalex_id'].dropna().duplicated().sum())
        if dup:
            raise ValueError(f'{path.name}: {dup} duplicate openalex_id inside one benchmark; (openalex_id, dataset) must be unique')
        if verbose:
            print(f'    {name:<22} {len(f):>4} rows, {int(f["openalex_id"].isna().sum())} without openalex_id; source columns {list(raw.columns)}')
        manifest.setdefault('_benchmark_sources', []).append({
            'file': str(path), 'sha256': sha256_file(path), 'rows': int(len(raw)), 'columns': list(raw.columns),
            'records': [{'source_csv_row': i + 2, **{k: v for k, v in rec.items() if v is not None}}      # the original list, verbatim
                        for i, rec in enumerate(raw.to_dict('records'))]})
        frames.append(f[BENCHMARK_COLUMNS])
    allf = pd.concat(frames, ignore_index=True)
    years = pd.to_numeric(allf['year'], errors='coerce')
    if ((years.dropna() % 1) != 0).any():
        raise ValueError('benchmarks: non-integer year')
    allf['year'] = years.astype('Int64')
    return allf


def write_benchmarks(allf: 'pd.DataFrame', out: Path, overwrite: bool, manifest: dict) -> None:
    dst = out / 'data-raw' / 'benchmarks.csv'
    lock = OutputLock(out, dst.name)
    try:
        if dst.exists() and not overwrite:
            raise FileExistsError(f'{dst} exists; pass --overwrite to replace it')
        clean_owned_temps(dst)
        tmp = temp_name(dst)
        try:
            allf.to_csv(tmp, index=False)
            os.replace(tmp, dst)
        except BaseException:
            if tmp.exists():
                tmp.unlink()
            raise
    finally:
        lock.release()
    multi = int(allf['openalex_id'].dropna().duplicated().sum())
    manifest['data-raw/benchmarks.csv'] = {'rows': int(len(allf)), 'bytes': dst.stat().st_size, 'sha256': sha256_file(dst),
                                           'columns': BENCHMARK_COLUMNS, 'rows_without_openalex_id': int(allf['openalex_id'].isna().sum()),
                                           'papers_in_several_benchmarks': multi}
    print(f'[{ts()}] wrote benchmarks.csv: {len(allf):,} rows ({multi} ids appear in more than one benchmark)')


# ----------------------------------------------------------------------------- main
def parse_int_list(spec: str, upper: int) -> list[int]:
    if spec in ('all', ''):
        return list(range(upper))
    out = []
    for tok in spec.split(','):
        if '-' in tok:
            a, b = tok.split('-'); out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(tok))
    bad = [x for x in out if not 0 <= x < upper]
    if bad:
        raise SystemExit(f'values out of range: {bad}')
    return sorted(set(out))


def build_parser(default_root: Path) -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--root', type=Path, default=default_root, help='project root (default: the first ancestor of this script holding data-intermediate/ and code/)')
    ap.add_argument('--out-dir', type=Path, default=None, help='default <root>/data-publish')
    ap.add_argument('--what', nargs='+', default=['main', 'SI', 'randomized', 'benchmarks', 'stat'],
                    choices=['main', 'SI', 'randomized', 'benchmarks', 'stat'])
    ap.add_argument('--parts', default='all', help='last digits to build, e.g. 0,3-5 (default all ten)')
    ap.add_argument('--communities', default='all',
                    help='restrict the communities inside each part: PARTIAL files, refused at the default --out-dir')
    ap.add_argument('--replicas', default='all', help='randomized replicas, default 0-9')
    ap.add_argument('--overwrite', action='store_true', help='replace existing output files')
    ap.add_argument('--check-only', action='store_true', help='resolve and validate every input (schemas, .done, seeds); write nothing')
    ap.add_argument('--allow-missing-scores', action='store_true', help='population rows without a score row -> NaN instead of an error')
    ap.add_argument('--allow-meta-mismatch', action='store_true', help='continue when a score source carries other teamsize/reflen/citation_count/pub_year than paper-meta')
    ap.add_argument('--no-require-done', action='store_true', help='do not insist on dscore-community-<i>.done markers')
    ap.add_argument('--merge-manifests', action='store_true',
                    help='fold every per-run manifest in --out-dir into <run-date>-data-publisher-manifest-merged.json '
                         '(after a Slurm array); builds nothing')
    ap.add_argument('--verify-sha', action='store_true', help='with --merge-manifests: re-hash every file (slow) instead of size + parquet footer checks')
    for key, default in PINNED.items():
        if key == 'null_DI':
            continue
        ap.add_argument(f'--{key.replace("_", "-")}', type=Path, default=None, help=f'override pinned {default}')
    for r in range(10):
        ap.add_argument(f'--null-di-{r}', type=Path, default=None, help=f'override pinned {PINNED["null_DI"][r]}')
    return ap


def resolve_sources(args, root: Path) -> dict:
    src = {}
    for key, default in PINNED.items():
        if key == 'null_DI':
            src['null_DI'] = {}
            for r in range(10):
                ov = getattr(args, f'null_di_{r}')
                src['null_DI'][r] = ov.resolve() if ov else root / default[r]
            continue
        ov = getattr(args, key)
        src[key] = ov.resolve() if ov else root / default
    return src


def validate_scores_folder(folder: Path, communities: list[int], columns: list[str], require_done: bool, label: str) -> None:
    if not folder.is_dir():
        raise FileNotFoundError(f'{label}: {folder}')
    for c in communities:
        p = folder / f'dscore-community-{c}.parquet'
        if not p.is_file():
            raise FileNotFoundError(f'{label}: {p}')
        if require_done and not p.with_suffix('.done').is_file():
            raise FileNotFoundError(f'{label}: {p} has no .done marker')
        names = pq.read_schema(p).names
        missing = [col for col in columns + SHARED_META if col not in names]
        if missing:
            raise KeyError(f'{label}: {p} lacks {missing}')


def default_root(here: Path) -> Path:
    """The first ancestor that holds data-intermediate/: works from project/ and from code/."""
    for cand in here.parents:
        if (cand / 'data-intermediate').is_dir() and (cand / 'code').is_dir():
            return cand
    return here.parents[2]


def _terminated(signum, frame):
    raise SystemExit(128 + signum)                       # unwinds through the finally blocks: temp files and locks are removed


def main() -> int:
    signal.signal(signal.SIGTERM, _terminated)
    here = Path(__file__).resolve()
    boot = argparse.ArgumentParser(add_help=False)
    boot.add_argument('--root', type=Path, default=default_root(here))
    root = boot.parse_known_args()[0].root.resolve()
    run = Run(root)                                       # archive first: --help, bad arguments and import errors are logged too
    try:
        global np, pd, pa, pq
        import numpy as np
        import pandas as pd
        import pyarrow as pa
        import pyarrow.parquet as pq
        run.meta.update(numpy=np.__version__, pandas=pd.__version__, pyarrow=pa.__version__)
        args = build_parser(default_root(here)).parse_args()
        rc = execute(args, root, run)
    except SystemExit as e:                               # argparse --help / usage errors
        run.finish(f'exit {e.code}'); raise
    except BaseException:
        traceback.print_exc(); run.finish('exception'); raise
    run.finish('ok' if rc == 0 else f'exit {rc}')
    return rc


def execute(args, root: Path, run: Run) -> int:
    src = resolve_sources(args, root)
    src['_root'] = root
    out = (args.out_dir or root / 'data-publish').resolve()
    if args.merge_manifests:
        return merge_manifests(out, run, src, args.verify_sha)
    parts = parse_int_list(args.parts, 10)
    communities = parse_int_list(args.communities, NUM_COMMUNITIES)
    replicas = parse_int_list(args.replicas, 10)
    partial = communities != list(range(NUM_COMMUNITIES))
    require_done = not args.no_require_done
    run.meta['inputs'] = {k: (str(v) if not isinstance(v, dict) else {r: str(p) for r, p in v.items()}) for k, v in src.items() if k != '_root'}
    run.meta['inputs'].update(parts=parts, communities='all' if not partial else communities, replicas=replicas, what=args.what,
                              out=str(out), partial=partial)
    print('[sources]')
    for k, v in src.items():
        if k == '_root':
            continue
        print(f'    {k:<17} {v}' if not isinstance(v, dict) else '\n'.join(f'    null_DI[{r}]        {p}' for r, p in v.items()))
    if partial and args.out_dir is None:
        raise SystemExit('--communities produces PARTIAL part files: pass an explicit --out-dir (not the production data-publish)')
    if out == root / 'data-publish' and any(out == p or out in p.parents for p in [v for v in src.values() if isinstance(v, Path)]):
        raise SystemExit('output folder would contain an input folder')

    # ---- validation of every input used by this run (also the whole of --check-only)
    print(f'[{ts()}] validating inputs')
    if 'main' in args.what or 'SI' in args.what or 'randomized' in args.what:
        comms = [c for c in communities if c % 10 in parts]
        for c in comms:
            if not (src['paper_meta'] / f'paper-meta-{c:02d}.parquet').is_file():
                raise FileNotFoundError(src['paper_meta'] / f'paper-meta-{c:02d}.parquet')
    if 'main' in args.what or 'SI' in args.what:
        validate_scores_folder(src['nature2019'], comms, E_INF + E_FINITE, require_done, 'nature2019')
        validate_scores_folder(src['exact_1D'], comms, J_INF + J_SI, require_done, 'exact 1D')
        for c in comms:
            if not (src['builtin'] / f'builtin-{c:02d}.parquet').is_file():
                raise FileNotFoundError(f'builtin: {src["builtin"] / f"builtin-{c:02d}.parquet"} (an absent FILE is an error; unmatched ids are NaN)')
    if 'randomized' in args.what:
        for r in replicas:
            validate_scores_folder(src['null_DI'][r], comms, E_INF, require_done, f'null DI replica {r}')
            validate_scores_folder(src['null_1D_base'] / f'replica-{r}', comms, L_INF, require_done, f'null 1D replica {r}')
    stat_pairs = plan_stat(src) if 'stat' in args.what else []
    bench = build_benchmarks(src, {}, verbose=False) if 'benchmarks' in args.what else None
    print(f'[{ts()}] inputs OK' + (f'; data-stat {len(stat_pairs)} files' if stat_pairs else '')
          + (f'; benchmarks {len(bench)} rows' if bench is not None else ''))
    if args.check_only:
        return 0
    versions = input_versions(src, args.what, comms if ('main' in args.what or 'SI' in args.what or 'randomized' in args.what) else [],
                              replicas if 'randomized' in args.what else [], stat_pairs, root)
    print(f'[{ts()}] {len(versions)} input files recorded (bytes, mtime_ns); re-checked after the work')

    (out / 'data-raw').mkdir(parents=True, exist_ok=True)
    manifest: dict = {}
    cov = Coverage(args.allow_missing_scores, args.allow_meta_mismatch)
    cohort_total = 0

    if 'main' in args.what or 'SI' in args.what:
        for part in parts:
            comms = [c for c in communities if c % 10 == part]
            writers = []
            if 'main' in args.what:
                writers.append(('main', PartWriter(out / 'data-raw' / f'main-part-{part}.parquet', MAIN_COLUMNS, part, args.overwrite, out,
                                                   [src['paper_meta'], src['nature2019'], src['exact_1D'], src['builtin']], manifest)))
            if 'SI' in args.what:
                writers.append(('SI', PartWriter(out / 'data-raw' / f'SI-part-{part}.parquet', SI_COLUMNS, part, args.overwrite, out,
                                                 [src['paper_meta'], src['nature2019'], src['exact_1D']], manifest)))
            try:
                for c in comms:
                    meta = read_paper_meta(src['paper_meta'], c)
                    e = cov.align(read_scores(src['nature2019'], c, E_INF + E_FINITE, require_done), meta, f'nature2019 community {c}')
                    j = cov.align(read_scores(src['exact_1D'], c, J_INF + J_SI, require_done), meta, f'exact 1D community {c}')
                    for kind, w in writers:
                        if kind == 'main':
                            b = read_indexed(src['builtin'] / f'builtin-{c:02d}.parquet', ['sciscinet_disruption'])
                            # builtin-<dd> holds every paper-meta row matched to SciSciNet, with no teamsize/reflen rule, so ids
                            # outside the population are expected: left join drops them (counted for the manifest).
                            n_extra = int(len(b.index.difference(meta.index)))
                            cov.builtin_outside_population[f'community {c}'] = n_extra
                            f = main_frame(meta, e[E_INF], j[J_INF], b.reindex(meta.index))
                            cohort = ((f['pub_year'].fillna(0).to_numpy(dtype='int64') <= 2019)
                                      & (f['citation_count'].fillna(0).to_numpy(dtype='int64') >= 1)
                                      & (f['domain'].fillna('').to_numpy(dtype=object) != ''))
                            cohort_total += int(cohort.sum())
                            print(f'    community {c:02d}: population {len(f):,}; DI (SciSciNet) present {int(f["DI"].notna().sum()):,}; cohort {int(cohort.sum()):,}')
                            w.write(f, f'main community {c}')
                        else:
                            w.write(si_frame(meta, e[E_FINITE], j[J_SI]), f'SI community {c}')
                    del meta, e, j
            except BaseException:
                for _, w in writers:
                    w.abort()
                raise
            for _, w in writers:
                w.close(partial)
        if 'main' in args.what:
            flag = 'OK' if (cohort_total == MANUSCRIPT_COHORT_N and not partial and parts == list(range(10))) else 'not comparable (subset)' if (partial or parts != list(range(10))) else 'MISMATCH (explain in README)'
            print(f'[cohort] pub_year<=2019 & citation_count>=1 & domain known: {cohort_total:,} vs manuscript {MANUSCRIPT_COHORT_N:,} -> {flag}')
            run.meta['outputs']['cohort_count'] = cohort_total

    if 'randomized' in args.what:
        for part in parts:
            comms = [c for c in communities if c % 10 == part]
            metas = {c: read_paper_meta(src['paper_meta'], c) for c in comms}          # read once per part
            for r in replicas:
                e_folder, l_folder = src['null_DI'][r], src['null_1D_base'] / f'replica-{r}'
                w = PartWriter(out / 'data-raw' / f'randomized-replica-{r}-part-{part}.parquet', RANDOMIZED_COLUMNS, part,
                               args.overwrite, out, [src['paper_meta'], e_folder, l_folder], manifest)
                try:
                    for c in comms:
                        e = cov.align(read_scores(e_folder, c, E_INF, require_done), metas[c], f'null DI replica {r} community {c}')
                        l = cov.align(read_scores(l_folder, c, L_INF, require_done), metas[c], f'null 1D replica {r} community {c}')
                        w.write(randomized_frame(metas[c], e, l), f'replica {r} community {c}')
                except BaseException:
                    w.abort(); raise
                w.close(partial)
            del metas

    if bench is not None:
        bench = build_benchmarks(src, manifest)           # again, now recording the source hashes in the manifest
        write_benchmarks(bench, out, args.overwrite, manifest)
    if stat_pairs:
        copy_stat(stat_pairs, out, args.overwrite, manifest)

    manifest['_coverage'] = {'population_rows_without_score_row': cov.missing_rows, 'meta_mismatch_rows': cov.meta_mismatch,
                             'builtin_matched_ids_outside_population': cov.builtin_outside_population}
    changed = [k for k, v in versions.items() if stat_version(root / k if not Path(k).is_absolute() else Path(k)) != v]
    if changed:
        raise RuntimeError(f'{len(changed)} input files changed while this run was working (e.g. {changed[0]}); outputs are suspect')
    manifest['_input_versions'] = versions
    mpath = write_manifest(out, run, {'run_id': run.run_id, 'partial': partial, 'script_sha256': run.meta['snapshot_sha256'],
                                      'script': run.meta['source'], 'inputs': run.meta['inputs'], 'files': manifest})
    run.meta['outputs']['manifest'] = str(mpath)
    print(f'[{ts()}] manifest -> {mpath} ({len([x for x in manifest if not x.startswith("_")])} files)')
    return 0


def input_versions(src: dict, what, comms, replicas, stat_pairs, root: Path) -> dict:
    """(bytes, mtime_ns) of every input file this run reads, keyed by path relative to the project root. Recorded before the
    work, re-checked after it, written to the manifest; the merge rejects receipts that saw different versions of a shared input."""
    files = []
    if 'main' in what or 'SI' in what or 'randomized' in what:
        files += [src['paper_meta'] / f'paper-meta-{c:02d}.parquet' for c in comms]
    if 'main' in what or 'SI' in what:
        files += [src['nature2019'] / f'dscore-community-{c}.parquet' for c in comms] + [src['exact_1D'] / f'dscore-community-{c}.parquet' for c in comms]
    if 'main' in what:
        files += [src['builtin'] / f'builtin-{c:02d}.parquet' for c in comms]
    if 'randomized' in what:
        for r in replicas:
            files += [src['null_DI'][r] / f'dscore-community-{c}.parquet' for c in comms]
            files += [src['null_1D_base'] / f'replica-{r}' / f'dscore-community-{c}.parquet' for c in comms]
    files += [srcf for srcf, _ in stat_pairs]
    if 'benchmarks' in what:
        files += [p for p in benchmark_paths(src)]
    return {(str(f.relative_to(root)) if root in f.parents else str(f)): stat_version(f) for f in files}


def stat_version(f: Path) -> dict | None:
    try:
        st = f.stat()
    except FileNotFoundError:
        return None
    return {'bytes': st.st_size, 'mtime_ns': st.st_mtime_ns}


def write_manifest(out: Path, run: Run, payload: dict, tag: str = '') -> Path:
    """Create <run-date>-data-publisher-manifest<tag>[-k].json exclusively: concurrent Slurm array tasks that finish
    in the same instant get distinct files instead of overwriting each other."""
    text = json.dumps(payload, indent=1, default=str)
    k = 1
    while True:
        suffix = '' if k == 1 else f'-{k}'
        mpath = out / f'{run.run_date}-{HELPER}-{JOB}-manifest{tag}{suffix}.json'
        try:
            with open(mpath, 'x') as f:
                f.write(text)
            return mpath
        except FileExistsError:
            k += 1


def root_of(src: dict) -> Path:
    return src['_root']


def merge_manifests(out: Path, run: Run, src: dict, verify_sha: bool = False) -> int:
    """Fold the per-run manifests of a Slurm array (one per task) into one, after checking the package against the disk:
      * one code identity: every manifest must come from the same script sha256 and the same resolved sources/overrides;
      * the complete expected inventory = 121 data-raw files + every data-stat destination of plan_stat(src) (pinned sources);
      * every listed file exists with the recorded byte count; parquet files also have the recorded footer row count and the
        exact published schema; main/SI/randomized row counts agree digit by digit; --verify-sha re-hashes everything;
      * no file on disk under data-raw/ or data-stat/ that is in no manifest; no partial run; a file reported by several
        runs (a task re-run with --overwrite) keeps the entry whose sha256 matches the file on disk.
    Any failure -> exit 2 ('package INCOMPLETE'); the merged manifest is still written with complete=false and the reasons."""
    paths = sorted(p for p in out.glob(f'*-{HELPER}-{JOB}-manifest*.json') if '-manifest-merged' not in p.name)
    if not paths:
        raise FileNotFoundError(f'no per-run manifest in {out}')
    files: dict = {}; origin: dict = {}; runs = []; coverage: dict = {}; partial = False; problems = []
    identities = {}
    for p in paths:
        m = json.loads(p.read_text())
        inputs = m.get('inputs') or {}
        sources = {k: v for k, v in inputs.items() if k not in ('parts', 'communities', 'replicas', 'what', 'out', 'partial')}
        identities[p.name] = (m.get('script_sha256'), json.dumps(sources, sort_keys=True))
        runs.append({'manifest': p.name, 'run_id': m.get('run_id'), 'partial': m.get('partial'), 'script_sha256': m.get('script_sha256'),
                     'script': m.get('script'), 'inputs': inputs})
        if m.get('partial'):
            partial = True; problems.append(f'{p.name}: PARTIAL run (restricted --communities) inside the package')
        for key, entry in m.get('files', {}).items():
            if key.startswith('_'):
                if key == '_coverage':                            # per source x community; main and SI tasks both report the same
                    for cname, counter in entry.items():          # community, so take the max, not the sum
                        agg = coverage.setdefault(cname, {})
                        for label, n in (counter.items() if isinstance(counter, dict) else [('total', counter)]):
                            agg[label] = max(agg.get(label, 0), n)
                else:
                    files.setdefault(key, entry)                  # _benchmark_sources: identical in every run
                continue
            if key in files and files[key].get('sha256') == entry.get('sha256'):
                continue
            if key in files:                                      # re-run with --overwrite: keep the entry matching the disk
                on_disk = sha256_file(out / key) if (out / key).is_file() else None
                keep, drop = (entry, p.name) if entry.get('sha256') == on_disk else (files[key], origin[key])
                if keep.get('sha256') != on_disk:
                    problems.append(f'{key}: neither {origin[key]} nor {p.name} matches the file on disk')
                print(f'    {key}: reported by {origin[key]} and {p.name} with different sha256; keeping the one on disk ({drop})')
                files[key], origin[key] = keep, drop
                continue
            files[key] = entry; origin[key] = p.name
    if len(set(identities.values())) > 1:
        for name, (sha, _) in identities.items():
            print(f'    identity {name}: script {sha}')
        problems.append('manifests come from different script versions or different resolved sources: '
                        + ', '.join(sorted({f"{n}" for n, v in identities.items() if v != identities[paths[0].name]})))
    for name, (sha, _) in identities.items():
        if not (isinstance(sha, str) and re.fullmatch(r'[0-9a-f]{64}', sha)):
            problems.append(f'{name}: no valid script_sha256 (pre-v5 manifest or hand-edited)')
    seen_versions: dict = {}                                        # shared inputs must have been read in one version everywhere
    for p in paths:
        m = json.loads(p.read_text())
        iv = m.get('files', {}).get('_input_versions')
        if not isinstance(iv, dict):
            problems.append(f'{p.name}: no _input_versions record'); continue
        for key, v in iv.items():
            prev = seen_versions.setdefault(key, (v, p.name))
            if prev[0] != v:
                problems.append(f'input {key}: {prev[1]} saw {prev[0]}, {p.name} saw {v} (source changed between tasks)')
    files.pop('_input_versions', None)
    for key in list(seen_versions):
        f = Path(key) if Path(key).is_absolute() else root_of(src) / key
        now = stat_version(f)
        if now is None:
            problems.append(f'input {key}: no longer present')
        elif now != seen_versions[key][0]:
            problems.append(f'input {key}: changed since the tasks read it')
    expected_schema = {'main': arrow_schema(MAIN_COLUMNS), 'SI': arrow_schema(SI_COLUMNS), 'randomized': arrow_schema(RANDOMIZED_COLUMNS)}
    public = [k for k in files if not k.startswith('_')]
    for key in public:
        f = out / key; entry = files[key]
        if not f.is_file():
            problems.append(f'{key}: listed in {origin[key]} but not on disk'); continue
        if f.stat().st_size != entry.get('bytes'):
            problems.append(f'{key}: {f.stat().st_size} bytes on disk, {entry.get("bytes")} recorded in {origin[key]}'); continue
        if verify_sha and sha256_file(f) != entry.get('sha256'):
            problems.append(f'{key}: sha256 on disk differs from {origin[key]}'); continue
        if key.startswith('data-raw/') and key.endswith('.parquet'):
            kind = f.name.split('-')[0]
            try:
                pf = pq.ParquetFile(f)
                if pf.metadata.num_rows != entry.get('rows'):
                    problems.append(f'{key}: footer has {pf.metadata.num_rows} rows, manifest {entry.get("rows")}')
                if not pf.schema_arrow.equals(expected_schema[kind]):
                    problems.append(f'{key}: parquet schema differs from the published {kind} schema')
            except Exception as e:                                # truncated / corrupt file
                problems.append(f'{key}: unreadable parquet ({e.__class__.__name__}: {e})')
    for digit in range(10):
        main_key = f'data-raw/main-part-{digit}.parquet'
        if main_key in files:
            n = files[main_key].get('rows')
            for other in [f'data-raw/SI-part-{digit}.parquet'] + [f'data-raw/randomized-replica-{r}-part-{digit}.parquet' for r in range(10)]:
                if other in files and files[other].get('rows') != n:
                    problems.append(f'{other}: {files[other].get("rows")} rows but {main_key} has {n} (same population expected)')
    for sub in ('data-raw', 'data-stat'):
        for f in sorted((out / sub).rglob('*')) if (out / sub).is_dir() else []:
            if f.is_file() and str(f.relative_to(out)) not in files:
                problems.append(f'{f.relative_to(out)}: on disk but in no manifest (a run that did not finish? a stale temp file?)')
    expected = {f'data-raw/main-part-{k}.parquet' for k in range(10)} | {f'data-raw/SI-part-{k}.parquet' for k in range(10)} \
        | {f'data-raw/randomized-replica-{r}-part-{k}.parquet' for r in range(10) for k in range(10)} | {'data-raw/benchmarks.csv'} \
        | {str(rel) for _, rel in plan_stat(src)}
    missing = sorted(x for x in expected if x not in files)
    unexpected = sorted(x for x in public if x not in expected)
    for x in unexpected:
        problems.append(f'{x}: listed in a manifest but not part of the published package plan')
    complete = not missing and not problems
    merged = {'run_id': run.run_id, 'complete': complete, 'partial': partial, 'merged_from': [p.name for p in paths], 'runs': runs,
              'verification': ('full sha256 re-hash' if verify_sha else 'worker sha256; merge: byte counts, parquet footer rows + schema')
                              + ', digit-wise row agreement, inventory of data-raw + data-stat vs the pinned plan, one code identity',
              'coverage': coverage, 'missing_expected_files': missing, 'problems': problems, 'files': files}
    mpath = write_manifest(out, run, merged, tag='-merged')
    run.meta['outputs']['manifest'] = str(mpath)
    run.meta['inputs']['merged_from'] = [str(p) for p in paths]
    print(f'[{ts()}] merged {len(paths)} manifests -> {mpath} ({len(public)} files listed; {len(expected)} expected)')
    for line in problems:
        print(f'[merge] PROBLEM: {line}')
    if missing:
        print(f'[merge] MISSING: {len(missing)} expected files are in no manifest: {", ".join(missing[:5])}' + (' ...' if len(missing) > 5 else ''))
    if not complete:
        print('[merge] package INCOMPLETE: fix or re-run the failed array tasks (ARRAY=<ids> [OVERWRITE=1] ./…sh), then MERGE=1 ./…sh')
        return 2
    print(f'[merge] package complete: {len(public)} files')
    return 0

if __name__ == '__main__':
    sys.exit(main())
