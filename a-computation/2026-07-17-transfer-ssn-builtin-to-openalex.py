#!/usr/bin/env python3
"""Bring SciSciNet's published disruption score over to the OpenAlex side (cluster, login node).

OpenAlex has no builtin nature2019 D-score; SciSciNet ships one (`sciscinet_disruption` in its
Stage C paper-meta). The two datasets share the SAME paper IDs (SciSciNet v2 is OpenAlex-derived,
a superset for our population) AND the same community partition (last 2 digits of paper_id), so
the transfer is an exact per-community index join — no global crosswalk needed.

Phase 1 (always): for each community dd, inner-join
      OpenAlex  paper-meta-dd.parquet  (index paper_id; teamsize/reflen/pub_year/domain)
      SciSciNet paper-meta-dd.parquet  (index paper_id; sciscinet_disruption)
  and write data-intermediate/citation-network/sciscinet-builtin/builtin-dd.parquet
  (index paper_id, one column sciscinet_disruption; only papers present on BOTH sides).
  Match-rate is logged per community — expect ~100% of the OpenAlex article population.

Phase 2 (when --stat-folder is given): stream the same join through the Stage F-style grouped
  aggregate — count-weighted (sum, sumsq, count) per (domain, pub_decade, teamsize_group,
  reflen_group), using the OPENALEX axes (its teamsize/reflen/domain), eligibility mirroring
  Stage F (domain non-empty, pub_year >= 1950, teamsize >= 1, reflen >= 1, score non-null),
  NO year cutoff (the builtin score is all-time, i.e. DI-inf-like) — and write
  <stat-folder>/di-nature2019-builtin-long.csv so StageZ overlays it automatically.

Memory: one community at a time (~1.2M rows) — login-node safe, no Slurm needed:

    conda activate disruptive
    cd /path/to/disruptive/code            # OpenAlex utils
    python3 .../2026-07-17-transfer-ssn-builtin-to-openalex.py \
        --stat-folder /path/to/disruptive/data-intermediate/evaluation/<STAT_DATE>
"""

import argparse
import sys
from pathlib import Path

import sys as _sys, pathlib as _pathlib                          # this release: execution record before any third-party import
_sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent.parent / 'code'))
import archive                                                   # noqa: E402
archive.start('a6-transfer-ssn-builtin')
import numpy as np
import pandas as pd

# Import the OPENALEX utils (this file lives in project/, utils in code/).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'code'))
from utils import (ROOT, CITATION_NETWORK_FOLDER, PAPER_META_FOLDER, NUM_COMMUNITIES,  # noqa: E402
                   TEAMSIZE, OBSERVATIONAL_REFLEN)

SSN_PAPER_META_FOLDER = ROOT / 'data-intermediate-sciscinet/citation-network/paper-meta'
BUILTIN_FOLDER = CITATION_NETWORK_FOLDER / 'sciscinet-builtin'
GROUP_COLS = ['domain', 'pub_decade', 'teamsize_group', 'reflen_group']
OA_COLUMNS = ['teamsize', 'reflen', 'pub_year', 'domain']


def _indexed_by_paper_id(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize a paper-meta frame to a paper_id index (handles both index conventions)."""
    if df.index.name == 'paper_id':
        return df
    if 'paper_id' in df.columns:
        return df.set_index('paper_id')
    raise ValueError(f"cannot find paper_id (index name {df.index.name!r}, cols {list(df.columns)[:8]})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--openalex-meta-folder', type=Path, default=PAPER_META_FOLDER)
    parser.add_argument('--ssn-meta-folder', type=Path, default=SSN_PAPER_META_FOLDER)
    parser.add_argument('--builtin-folder', type=Path, default=BUILTIN_FOLDER,
                        help='phase-1 output: builtin-<dd>.parquet per community')
    parser.add_argument('--stat-folder', type=Path, default=None,
                        help='when given, also write di-nature2019-builtin-long.csv there (phase 2)')
    parser.add_argument('--force', action='store_true', help='rebuild existing builtin parquets')
    args = parser.parse_args()
    args.builtin_folder.mkdir(parents=True, exist_ok=True)

    accumulator = None
    total_matched = total_openalex = 0
    for community_id in range(NUM_COMMUNITIES):
        oa_file = args.openalex_meta_folder / f'paper-meta-{community_id:02d}.parquet'
        ssn_file = args.ssn_meta_folder / f'paper-meta-{community_id:02d}.parquet'
        out = args.builtin_folder / f'builtin-{community_id:02d}.parquet'

        oa = _indexed_by_paper_id(pd.read_parquet(oa_file, columns=None))[OA_COLUMNS]
        ssn = _indexed_by_paper_id(
            pd.read_parquet(ssn_file, columns=['sciscinet_disruption']))
        ssn = ssn[~ssn.index.duplicated()]
        joined = oa.join(ssn['sciscinet_disruption'], how='inner')
        total_openalex += len(oa)
        total_matched += len(joined)

        # Phase 1: per-paper transfer parquet (paper_id -> sciscinet_disruption).
        if out.exists() and not args.force:
            print(f'exists {out.name} — kept')
        else:
            tmp = out.with_name(out.name + '.tmp')
            joined[['sciscinet_disruption']].to_parquet(tmp)
            tmp.replace(out)
        print(f'{out.name}: OpenAlex {len(oa):,} rows, matched {len(joined):,} '
              f'({len(joined) / max(len(oa), 1):.1%})')

        # Phase 2: fold into the grouped accumulator (Stage F eligibility, OpenAlex axes).
        if args.stat_folder is None:
            continue
        meta = joined[joined['domain'].notna() & (joined['domain'] != '')
                      & joined['pub_year'].notna() & (joined['pub_year'] >= 1950)
                      & (joined['teamsize'] >= 1) & (joined['reflen'] >= 1)
                      & joined['sciscinet_disruption'].notna()].copy()
        if len(meta) == 0:
            continue
        meta['pub_decade'] = (meta['pub_year'].astype(int) // 10) * 10
        meta['teamsize_group'] = meta['teamsize'].astype(int).map(TEAMSIZE.teamsize2bin)
        meta['reflen_group'] = meta['reflen'].astype(int).map(OBSERVATIONAL_REFLEN.reflen2bin)
        d = meta['sciscinet_disruption'].astype(np.float64)
        meta['_sum'], meta['_sumsq'] = d, d * d
        grouped = meta.groupby(GROUP_COLS, sort=False, observed=True)
        block = pd.DataFrame({'sum': grouped['_sum'].sum(),
                              'sumsq': grouped['_sumsq'].sum(),
                              'count': grouped.size()})
        accumulator = block if accumulator is None else accumulator.add(block, fill_value=0.0)

    print(f'\nTOTAL: matched {total_matched:,}/{total_openalex:,} OpenAlex papers '
          f'({total_matched / max(total_openalex, 1):.2%})')

    if args.stat_folder is not None and accumulator is not None:
        n = accumulator['count']
        mean = accumulator['sum'] / n
        var = (accumulator['sumsq'] - accumulator['sum'] ** 2 / n) / (n - 1)
        std = np.sqrt(var.clip(lower=0.0)).where(n > 1)
        result = pd.DataFrame({'mean_D': mean, 'std_D': std,
                               'count': n.astype(np.int64)}).reset_index().sort_values(GROUP_COLS)
        args.stat_folder.mkdir(parents=True, exist_ok=True)
        out_csv = args.stat_folder / 'di-nature2019-builtin-long.csv'
        tmp = out_csv.with_name(out_csv.name + '.tmp')
        result.to_csv(tmp, index=False)
        tmp.replace(out_csv)
        print(f'wrote {out_csv} ({len(result)} rows, {int(result["count"].sum()):,} papers)')


if __name__ == '__main__':
    sys.exit(archive.run(main))   # this release: exit code / exception recorded
