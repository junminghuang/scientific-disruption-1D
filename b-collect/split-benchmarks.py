#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Split the published benchmarks.csv (data-raw/) into the six per-benchmark CSV files that Stage H2 and the award
team-size statistics read from <ROOT>/data-ground-truth/<benchmark>.csv.

benchmarks.csv has one row per (openalex_id, dataset) membership with the columns openalex_id, dataset, title, doi,
year, match_method, status (blank when the curated source did not record it); rows without an OpenAlex match are kept
with an empty openalex_id. The production programs only use the openalex_id column (Stage H2: load_benchmarks;
award-teamsize: load_ground_truth_ids), both of which skip blank ids, so the split files reproduce the production
positives exactly. The six names are those of code/disrupt.yaml data_sources.validation.

    python3 split-benchmarks.py                 # <ROOT>/data-publish/data-raw/benchmarks.csv -> <ROOT>/data-ground-truth/*.csv
    python3 split-benchmarks.py --benchmarks path/to/benchmarks.csv --out-dir path/to/data-ground-truth
"""
import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'code'))
import archive                                                   # noqa: E402
RUN = archive.start('split-benchmarks')
from utils import ROOT  # noqa: E402

BENCHMARKS = ['nobel', 'lasker', 'turing_award', 'aps_milestones', 'science_breakthrough', 'cs_test_of_time']
# Sizes of the curated lists (rows incl. unmatched), as published 2026-12-09; a mismatch means another benchmarks.csv.
EXPECTED_ROWS = {'nobel': 778, 'aps_milestones': 300, 'science_breakthrough': 334, 'turing_award': 79, 'lasker': 114, 'cs_test_of_time': 334}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--benchmarks', type=Path, default=ROOT / 'data-publish' / 'data-raw' / 'benchmarks.csv')
    ap.add_argument('--out-dir', type=Path, default=ROOT / 'data-ground-truth')
    ap.add_argument('--overwrite', action='store_true')
    args = ap.parse_args()
    with open(args.benchmarks, newline='', encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    need = {'openalex_id', 'dataset', 'title', 'doi', 'year', 'match_method', 'status'}
    if rows and need - set(rows[0]):
        raise SystemExit(f'{args.benchmarks}: missing columns {sorted(need - set(rows[0]))}')
    by = {name: [r for r in rows if r['dataset'] == name] for name in BENCHMARKS}
    unknown = Counter(r['dataset'] for r in rows if r['dataset'] not in BENCHMARKS)
    if unknown:
        raise SystemExit(f'unexpected dataset labels: {dict(unknown)}')
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for name in BENCHMARKS:
        out = args.out_dir / f'{name}.csv'
        if out.exists() and not args.overwrite:
            raise SystemExit(f'{out} exists (use --overwrite)')
        with open(out, 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=['openalex_id', 'title', 'doi', 'year', 'match_method', 'status'])
            w.writeheader()
            for r in by[name]:
                w.writerow({k: r[k] for k in w.fieldnames})
        matched = sum(1 for r in by[name] if r['openalex_id'])
        flag = '' if len(by[name]) == EXPECTED_ROWS[name] else f'  (expected {EXPECTED_ROWS[name]} rows)'
        print(f'{out.name:28s} {len(by[name]):4d} rows, {matched:4d} with an OpenAlex id{flag}')
    print(f'{len(rows)} rows -> {len(BENCHMARKS)} files in {args.out_dir}')
    RUN['inputs'] = {'benchmarks': str(args.benchmarks)}; RUN['outputs'] = {'folder': str(args.out_dir), 'rows': len(rows)}
    return 0


if __name__ == '__main__':
    sys.exit(archive.run(main))
