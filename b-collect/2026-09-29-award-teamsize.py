#!/usr/bin/env python3
"""Mean team size of award-winning papers vs. the whole corpus, by domain x pub_decade.

Rerun of the 2026-08-15 award-teamsize script (now also at
code/one-time-task/2026-08-15-award-teamsize.py). The August run defaulted
to pub_year >= 1950, which dropped about a third of the current Nobel set.
Stage F no longer applies that floor (2026-09-20). This rerun keeps the other
August eligibility rules and drops only the year floor:

  domain non-empty, pub_year present, teamsize >= 1, reflen >= 1.
  No pub_year >= 1950. No citation_count filter (the August comparison never had one).

Ground truth is the current data_sources.validation list in code/disrupt.yaml
(*.csv), not the July files the August fallback named.

The headline comparison is composition-matched: the corpus team-size distribution
is re-weighted with the award set's own (domain, pub_decade) cell counts. Team
size is heavy-tailed, so the median is the robust comparison and the mean is the
outlier-sensitive one.

Usage (della login node):
    ./code/one-time-task/2026-09-29-award-teamsize.sh

Outputs (data-intermediate/nobel-teamsize/, under utils.ROOT). The date is the
run date in America/New_York, so a later rerun does not overwrite this one:
    YYYY-MM-DD-award-teamsize-papers.csv
    YYYY-MM-DD-award-teamsize-by-group.csv
    YYYY-MM-DD-award-teamsize-summary.csv
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

CODE_FOLDER = Path(__file__).resolve().parents[1] / 'code'   # this release: <repo>/code (utils.py, disrupt.yaml)
sys.path.insert(0, str(CODE_FOLDER))
from utils import NUM_COMMUNITIES, PAPER_META_FOLDER, ROOT  # noqa: E402

OUT_DIR = ROOT / 'data-intermediate' / 'nobel-teamsize'
DISRUPT_YAML = CODE_FOLDER / 'disrupt.yaml'

META_COLUMNS = ['teamsize', 'reflen', 'pub_year', 'domain']
CELL_COLS = ['domain', 'pub_decade']
ALL_PAPERS = 'all_papers'
ALL_AWARDS = 'all_awards'

# Used only when PyYAML is missing or the yaml has no validation block.
FALLBACK_VALIDATION = {
    'nobel':                'data-ground-truth/nobel.csv',
    'aps_milestones':       'data-ground-truth/aps_milestones.csv',
    'science_breakthrough': 'data-ground-truth/science_breakthrough.csv',
    'turing_award':         'data-ground-truth/turing_award.csv',
    'lasker':               'data-ground-truth/lasker.csv',
    'cs_test_of_time':      'data-ground-truth/cs_test_of_time.csv',
}
FALLBACK_MAIN_BENCHMARKS = ('nobel', 'aps_milestones', 'science_breakthrough',
                            'turing_award', 'lasker', 'cs_test_of_time')

OPENALEX_PREFIXES = ('https://openalex.org/W', 'http://openalex.org/W')


# ---------------------------------------------------------------- ground truth

def load_disrupt_config(path: Path) -> dict:
    if not path.exists():
        print(f'note: {path} not found; using built-in benchmark list')
        return {}
    try:
        import yaml  # noqa: PLC0415
    except ImportError:
        print('note: PyYAML unavailable; using built-in benchmark list')
        return {}
    return yaml.safe_load(path.read_text()) or {}


def flatten_mapping_list(raw) -> Dict[str, str]:
    """Accept either {name: path} or [{name: path}, ...] (current disrupt.yaml)."""
    if isinstance(raw, dict):
        return {str(key): str(value) for key, value in raw.items() if value}
    if isinstance(raw, list):
        out: Dict[str, str] = {}
        for item in raw:
            if isinstance(item, dict):
                for key, value in item.items():
                    if value:
                        out[str(key)] = str(value)
        return out
    return {}


def resolve_benchmarks(cfg: dict) -> Tuple[Dict[str, Path], Tuple[str, ...]]:
    """(benchmark -> ground-truth csv, benchmarks entering `all_awards`) from disrupt.yaml."""
    validation = flatten_mapping_list((cfg.get('data_sources') or {}).get('validation'))
    if not validation:
        validation = flatten_mapping_list((cfg.get('data') or {}).get('validation'))
    if not validation:
        validation = dict(FALLBACK_VALIDATION)
    benchmarks = {name: (ROOT / rel) for name, rel in validation.items()}
    main = ((cfg.get('visualization') or {}).get('validation-auc') or {}).get('benchmarks')
    if not main:
        main = ((cfg.get('computation') or {}).get('validation') or {}).get('benchmarks')
    if not main:
        main = FALLBACK_MAIN_BENCHMARKS
    main = tuple(name for name in main if name in benchmarks)
    return benchmarks, main


def openalex_url_to_paper_id(url: str) -> int:
    s = str(url).strip()
    for prefix in OPENALEX_PREFIXES:
        if s.startswith(prefix):
            return int(s[len(prefix):])
    if s.startswith('W') and s[1:].isdigit():
        return int(s[1:])
    if s.isdigit():
        return int(s)
    raise ValueError(f'unexpected openalex_id: {url!r}')


def load_ground_truth_ids(path: Path) -> Set[int]:
    df = pd.read_csv(path, usecols=['openalex_id'])
    out: Set[int] = set()
    for url in df['openalex_id'].dropna():
        try:
            out.add(openalex_url_to_paper_id(str(url)))
        except ValueError:
            continue
    return out


# ------------------------------------------------------------------ statistics

def weighted_stats(values: np.ndarray, counts: np.ndarray) -> Dict[str, float]:
    """Exact mean/std/quartiles of a discrete distribution given as (value, count) pairs."""
    values = np.asarray(values, dtype=np.float64)
    counts = np.asarray(counts, dtype=np.float64)
    n = counts.sum()
    if n <= 0:
        return {'n_papers': 0, 'mean_teamsize': np.nan, 'std_teamsize': np.nan,
                'p25_teamsize': np.nan, 'median_teamsize': np.nan, 'p75_teamsize': np.nan}
    order = np.argsort(values)
    values, counts = values[order], counts[order]
    mean = float((values * counts).sum() / n)
    var = float((counts * (values - mean) ** 2).sum() / (n - 1)) if n > 1 else np.nan
    cumulative = np.cumsum(counts)

    def quantile(q: float) -> float:
        # lower-value convention: smallest value whose cumulative share reaches q
        position = int(np.searchsorted(cumulative, q * n, side='left'))
        return float(values[min(position, len(values) - 1)])

    return {'n_papers': int(n), 'mean_teamsize': mean,
            'std_teamsize': float(np.sqrt(var)) if var == var else np.nan,
            'p25_teamsize': quantile(0.25), 'median_teamsize': quantile(0.50),
            'p75_teamsize': quantile(0.75)}


def stats_by_cell(counts: pd.Series, dataset: str) -> pd.DataFrame:
    """counts: Series indexed by (domain, pub_decade, teamsize). One row per cell + marginals."""
    rows: List[Dict[str, object]] = []
    for (domain, decade), block in counts.groupby(level=['domain', 'pub_decade'], observed=True):
        rows.append({'dataset': dataset, 'domain': domain, 'pub_decade': decade,
                     **weighted_stats(block.index.get_level_values('teamsize').to_numpy(),
                                      block.to_numpy())})
    for domain, block in counts.groupby(level='domain', observed=True):
        per_teamsize = block.groupby(level='teamsize', observed=True).sum()
        rows.append({'dataset': dataset, 'domain': domain, 'pub_decade': 'ALL',
                     **weighted_stats(per_teamsize.index.to_numpy(), per_teamsize.to_numpy())})
    for decade, block in counts.groupby(level='pub_decade', observed=True):
        per_teamsize = block.groupby(level='teamsize', observed=True).sum()
        rows.append({'dataset': dataset, 'domain': 'ALL', 'pub_decade': decade,
                     **weighted_stats(per_teamsize.index.to_numpy(), per_teamsize.to_numpy())})
    per_teamsize = counts.groupby(level='teamsize', observed=True).sum()
    rows.append({'dataset': dataset, 'domain': 'ALL', 'pub_decade': 'ALL',
                 **weighted_stats(per_teamsize.index.to_numpy(), per_teamsize.to_numpy())})
    return pd.DataFrame(rows)


def teamsize_counts(frame: pd.DataFrame) -> pd.Series:
    """(domain, pub_decade, teamsize) -> count, from an ELIGIBLE per-paper frame (no NaN)."""
    keys = pd.DataFrame({
        'domain': frame['domain'].astype(str),
        'pub_decade': frame['pub_decade'].astype('int64'),
        'teamsize': frame['teamsize'].astype('int64'),
    })
    counts = keys.groupby(['domain', 'pub_decade', 'teamsize'], observed=True).size().rename('count')
    return counts[counts > 0]


# ------------------------------------------------------------------- main pass

def prepare(meta: pd.DataFrame, min_pub_year: Optional[int], min_reflen: int) -> pd.DataFrame:
    """Add pub_decade and an `eligible` flag (rows are kept so award papers stay auditable)."""
    meta = meta.copy()
    meta['domain'] = meta['domain'].astype(object).fillna('')
    for col in ['teamsize', 'reflen', 'pub_year']:
        meta[col] = pd.to_numeric(meta[col], errors='coerce')
    year_ok = meta['pub_year'].notna()
    if min_pub_year is not None:
        year_ok = year_ok & (meta['pub_year'] >= min_pub_year)
    meta['eligible'] = (
        (meta['domain'] != '')
        & year_ok
        & meta['teamsize'].notna() & (meta['teamsize'] >= 1)
        & meta['reflen'].notna() & (meta['reflen'] >= min_reflen)
    )
    meta['pub_decade'] = meta['pub_year'] // 10 * 10
    return meta


def scan_corpus(paper_meta_folder: Path, communities: Sequence[int], award_ids: Set[int],
                min_pub_year: Optional[int], min_reflen: int
                ) -> Tuple[pd.Series, pd.DataFrame, int, int]:
    """One streaming pass: corpus teamsize counts + the per-paper rows of award papers."""
    award_index = pd.Index(sorted(award_ids), dtype='int64')
    corpus_counts: Optional[pd.Series] = None
    award_frames: List[pd.DataFrame] = []
    total_rows = total_eligible = 0

    for community_id in communities:
        path = paper_meta_folder / f'paper-meta-{community_id:02d}.parquet'
        if not path.exists():
            print(f'MISSING {path} -- aborting (corpus statistics would be incomplete)')
            sys.exit(1)
        meta = pd.read_parquet(path, columns=META_COLUMNS)
        if meta.index.name != 'paper_id':
            meta = meta.set_index('paper_id') if 'paper_id' in meta.columns else meta
        meta = prepare(meta, min_pub_year=min_pub_year, min_reflen=min_reflen)
        total_rows += len(meta)

        hits = meta.index.intersection(award_index)
        if len(hits):
            award_frames.append(meta.loc[hits])

        eligible = meta[meta['eligible']]
        total_eligible += len(eligible)
        block = teamsize_counts(eligible)
        corpus_counts = block if corpus_counts is None else corpus_counts.add(block, fill_value=0)
        print(f'  {path.name}: {len(meta):,} papers, {len(eligible):,} eligible, '
              f'{len(hits):,} award papers', flush=True)

    if corpus_counts is None:
        print('no paper-meta read -- nothing to do')
        sys.exit(1)
    award_meta = (pd.concat(award_frames) if award_frames
                  else pd.DataFrame(columns=list(META_COLUMNS) + ['eligible', 'pub_decade']))
    return corpus_counts.astype('int64'), award_meta, total_rows, total_eligible


def composition_matched_stats(award_cells: pd.Series,
                              corpus_counts: pd.Series) -> Tuple[Dict[str, float], int]:
    """Corpus team-size distribution re-weighted to the award set's (domain, pub_decade) mix.

    Each corpus cell keeps its own shape but is rescaled so that its total weight equals the number
    of eligible award papers in that cell; the statistics then come from the pooled result.  The
    matched MEAN equals the award-count-weighted average of the corpus cell means, but the matched
    MEDIAN cannot be obtained that way (a median is not a weighted average of medians), which is why
    the whole distribution is pooled rather than just its cell means.

    award_cells: (domain, pub_decade) -> number of eligible award papers.
    Returns (stats of the matched distribution, number of award papers with no corpus cell).
    """
    cell_totals = corpus_counts.groupby(level=CELL_COLS, observed=True).sum()
    share = award_cells / cell_totals.reindex(award_cells.index)   # NaN: corpus has no such cell
    unmatched = int(award_cells[share.isna()].sum())
    share = share.dropna()
    if share.empty:
        return weighted_stats(np.array([]), np.array([])), unmatched
    factor = share.reindex(corpus_counts.index.droplevel('teamsize')).to_numpy()
    weights = corpus_counts.to_numpy(dtype=np.float64) * factor
    keep = np.isfinite(weights) & (weights > 0)
    pooled = pd.Series(weights[keep]).groupby(
        corpus_counts.index.get_level_values('teamsize').to_numpy()[keep]).sum()
    return weighted_stats(pooled.index.to_numpy(), pooled.to_numpy()), unmatched


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--paper-meta-folder', type=Path, default=PAPER_META_FOLDER)
    parser.add_argument('--disrupt-config', type=Path, default=DISRUPT_YAML)
    parser.add_argument('--out-dir', type=Path, default=OUT_DIR)
    parser.add_argument('--min-pub-year', type=int, default=None,
                        help='if set, drop papers published before this year; '
                             'default keeps every paper with a known year')
    parser.add_argument('--min-reflen', type=int, default=1,
                        help='minimum reference-list length (0 disables)')
    parser.add_argument('--communities', type=int, default=NUM_COMMUNITIES,
                        help='read only the first N communities (smoke test; biases nothing for '
                             'the corpus but matches only ~N%% of the award papers)')
    args = parser.parse_args()

    year_label = 'none' if args.min_pub_year is None else str(args.min_pub_year)
    print(f'eligibility: domain non-empty, pub_year present, '
          f'min_pub_year={year_label}, teamsize>=1, reflen>={args.min_reflen}')

    benchmarks, main_benchmarks = resolve_benchmarks(load_disrupt_config(args.disrupt_config))
    dataset_ids: Dict[str, Set[int]] = {}
    for name, path in benchmarks.items():
        if not path.exists():
            print(f'MISSING ground-truth file for {name}: {path} -- skipped')
            continue
        if '' not in path.name:
            print(f'WARNING {name}: {path.name} is not the 2026-09-14 ground truth. '
                  f'della may be on an older disrupt.yaml; copy the current '
                  f'data-ground-truth/*.csv and code/disrupt.yaml.')
        dataset_ids[name] = load_ground_truth_ids(path)
        print(f'{name}: {len(dataset_ids[name]):,} unique papers from {path.name}')
    if not dataset_ids:
        print('no ground-truth files found -- nothing to do')
        sys.exit(1)
    dataset_ids[ALL_AWARDS] = set().union(*(dataset_ids[b] for b in main_benchmarks
                                            if b in dataset_ids))
    print(f'{ALL_AWARDS}: {len(dataset_ids[ALL_AWARDS]):,} unique papers '
          f'(union of {", ".join(main_benchmarks)})')

    all_award_ids = set().union(*dataset_ids.values())
    communities = list(range(min(args.communities, NUM_COMMUNITIES)))
    if not args.paper_meta_folder.is_dir():
        print(f'MISSING paper-meta folder: {args.paper_meta_folder}')
        print('This scan runs on della. From the laptop, copy the script across and run the .sh there.')
        sys.exit(1)
    print(f'\nScanning {len(communities)} communities of paper-meta in {args.paper_meta_folder} ...')
    corpus_counts, award_meta, total_rows, total_eligible = scan_corpus(
        paper_meta_folder=args.paper_meta_folder, communities=communities,
        award_ids=all_award_ids, min_pub_year=args.min_pub_year, min_reflen=args.min_reflen)
    print(f'corpus: {total_eligible:,}/{total_rows:,} papers eligible '
          f'({total_eligible / max(total_rows, 1):.1%})')

    # ---- per-paper table for the award sets
    per_paper_blocks: List[pd.DataFrame] = []
    for name, ids in dataset_ids.items():
        paper_ids = pd.Index(sorted(ids), dtype='int64')
        block = award_meta.reindex(paper_ids)
        per_paper_blocks.append(pd.DataFrame({
            'dataset': name,
            'paper_id': paper_ids,
            'in_corpus': paper_ids.isin(award_meta.index),
            'domain': block['domain'].fillna('').to_numpy(),
            'pub_year': block['pub_year'].to_numpy(dtype=float),
            'pub_decade': block['pub_decade'].to_numpy(dtype=float),
            'teamsize': block['teamsize'].to_numpy(dtype=float),
            'reflen': block['reflen'].to_numpy(dtype=float),
            'eligible': block['eligible'].where(block['eligible'].notna(), False)
                                         .astype(bool).to_numpy(),
        }))
    per_paper = pd.concat(per_paper_blocks, ignore_index=True)

    # ---- per-cell statistics, one block per dataset + the corpus
    by_group = [stats_by_cell(corpus_counts, ALL_PAPERS)]
    summary_rows: List[Dict[str, object]] = []
    for name in list(dataset_ids):
        subset = per_paper[per_paper['dataset'] == name]
        eligible = subset[subset['eligible']]
        counts = teamsize_counts(eligible)
        if len(counts):
            by_group.append(stats_by_cell(counts, name))
        award_cells = counts.groupby(level=CELL_COLS, observed=True).sum()
        matched, unmatched = composition_matched_stats(award_cells, corpus_counts)
        overall = weighted_stats(eligible['teamsize'].to_numpy(), np.ones(len(eligible)))
        pre1950 = int((eligible['pub_year'] < 1950).sum())
        summary_rows.append({
            'dataset': name,
            'n_ground_truth': len(dataset_ids[name]),
            'n_in_corpus': int(subset['in_corpus'].sum()),
            'n_eligible': len(eligible),
            'n_eligible_pre1950': pre1950,
            'mean_teamsize': overall['mean_teamsize'],
            'median_teamsize': overall['median_teamsize'],
            'std_teamsize': overall['std_teamsize'],
            'corpus_mean_matched': matched['mean_teamsize'],
            'corpus_median_matched': matched['median_teamsize'],
            'n_eligible_without_corpus_cell': unmatched,
        })

    corpus_overall = weighted_stats(corpus_counts.index.get_level_values('teamsize').to_numpy(),
                                    corpus_counts.to_numpy())
    summary_rows.append({
        'dataset': ALL_PAPERS,
        'n_ground_truth': np.nan, 'n_in_corpus': total_rows, 'n_eligible': total_eligible,
        'n_eligible_pre1950': np.nan,
        'mean_teamsize': corpus_overall['mean_teamsize'],
        'median_teamsize': corpus_overall['median_teamsize'],
        'std_teamsize': corpus_overall['std_teamsize'],
        'corpus_mean_matched': corpus_overall['mean_teamsize'],
        'corpus_median_matched': corpus_overall['median_teamsize'],
        'n_eligible_without_corpus_cell': 0,
    })
    summary = pd.DataFrame(summary_rows)
    summary['corpus_mean_unmatched'] = corpus_overall['mean_teamsize']
    summary['corpus_median_unmatched'] = corpus_overall['median_teamsize']
    summary['diff_mean_vs_matched'] = summary['mean_teamsize'] - summary['corpus_mean_matched']
    summary['diff_median_vs_matched'] = summary['median_teamsize'] - summary['corpus_median_matched']
    summary['ratio_mean_vs_matched'] = summary['mean_teamsize'] / summary['corpus_mean_matched']
    summary['ratio_median_vs_matched'] = summary['median_teamsize'] / summary['corpus_median_matched']

    # ---- write. Date is taken at write time so a later rerun keeps its own files.
    run_date = datetime.now(ZoneInfo('America/New_York')).strftime('%Y-%m-%d')
    out_prefix = f'{run_date}-award-teamsize'
    args.out_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        'papers': args.out_dir / f'{out_prefix}-papers.csv',
        'by_group': args.out_dir / f'{out_prefix}-by-group.csv',
        'summary': args.out_dir / f'{out_prefix}-summary.csv',
    }
    for col in ['pub_year', 'pub_decade', 'teamsize', 'reflen']:
        per_paper[col] = per_paper[col].astype('Int64')
    per_paper.to_csv(paths['papers'], index=False)
    pd.concat(by_group, ignore_index=True).to_csv(paths['by_group'], index=False)
    summary.to_csv(paths['summary'], index=False)
    for label, path in paths.items():
        print(f'wrote {path}  ({label})')

    print('\nTeam size, award papers vs. corpus '
          '(corpus_*_matched = corpus re-weighted to the award set\'s domain x decade mix)')
    with pd.option_context('display.width', 220, 'display.max_columns', 24):
        print(summary[['dataset', 'n_eligible', 'n_eligible_pre1950',
                       'mean_teamsize', 'corpus_mean_matched', 'ratio_mean_vs_matched',
                       'median_teamsize', 'corpus_median_matched', 'ratio_median_vs_matched'
                       ]].round(2).to_string(index=False))


if __name__ == '__main__':
    main()
