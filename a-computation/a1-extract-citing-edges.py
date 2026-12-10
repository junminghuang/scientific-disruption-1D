#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A1 (this release): extract the citing edges from the OpenAlex works dump into the 1,000 grouped CSV files that
2025-10-15-build-citation-matrices.py reads (<out>/<ddd>-citing.csv, one row per citing work: focal id, then its
referenced works; <ddd> = the last three digits of the citing id).

The production extraction is `process_directory` of 2024-10-17-build-citing-database.py (unchanged, shipped beside this
file). Its `__main__` has the call commented out, because the CSVs already existed when that file was last edited and
only the (unused) HDF5 conversion was re-run; this wrapper restores the entry point with explicit paths.

    python3 a1-extract-citing-edges.py --openalex-works <dump>/works --out-folder <ROOT>/data-intermediate/citation-csv
Resumable: a <group>-<part>.done marker is written per processed .gz file. Single-process; the production run took
about a day on one core for the 2025-02-27 snapshot (~250 M works).
"""
import argparse
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / 'code'))
import archive                                                   # noqa: E402  execution record before any work
RUN = archive.start('a1-extract-citing-edges')
from utils import ROOT, prepare_logger            # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--openalex-works', type=Path, default=ROOT / 'data-openalex' / 'works',
                    help='folder of updated_date=YYYY-MM-DD/part_XXX.gz JSONL files (OpenAlex works)')
    ap.add_argument('--out-folder', type=Path, default=ROOT / 'data-intermediate' / 'citation-csv')
    ap.add_argument('--work-folder', type=Path, default=None, help='log folder (default <ROOT>/experiment/<date>-a1-extract-citing-edges)')
    args = ap.parse_args()
    import datetime
    work = args.work_folder or ROOT / 'experiment' / f'{datetime.date.today():%Y-%m-%d}-a1-extract-citing-edges'
    work.mkdir(parents=True, exist_ok=True)
    args.out_folder.mkdir(parents=True, exist_ok=True)
    logger = prepare_logger(program_name='a1-extract-citing-edges', log_file=work / 'a1-extract-citing-edges.log')
    spec = importlib.util.spec_from_file_location('build_citing', HERE / '2024-10-17-build-citing-database.py')
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    if not args.openalex_works.is_dir():
        raise SystemExit(f'OpenAlex works folder not found: {args.openalex_works}')
    logger.info(f'works: {args.openalex_works}; out: {args.out_folder}')
    mod.process_directory(args.openalex_works, logger=logger, tmp_folder=args.out_folder)
    n = sum(1 for _ in args.out_folder.glob('*-citing.csv'))
    logger.info(f'done: {n} grouped CSV files in {args.out_folder} (expected 1000)')
    return 0 if n == 1000 else 1


if __name__ == '__main__':
    sys.exit(archive.run(main))
