#!/usr/bin/env python3
"""Prepare the two OpenAlex-side artifacts that StageE needs but only SciSciNet's StageC built:

  1. citation-network/pub-year/pub-year-<dd>.npy   — son-axis publication-year vector per
     community: int16, length = community size, arr[local_id] = pub_year, sentinel -32768
     where missing/invalid. Mirrors StageC Phase 2 exactly (code-sciscinet StageC lines
     ~359-362); StageE explicitly masks the sentinel (son_has_year = year != SENTINEL), so
     unknown-year sons count toward DI-inf but never leak into a finite window.
  2. citation-network/community_sizes.json         — exported from code/utils.py's
     COMMUNITY_SIZES constant (OpenAlex hardcodes it; StageE/F load the SciSciNet-style json).

Source: the OpenAlex community paper-meta (paper-meta-<dd>.parquet, columns already
teamsize/reflen/pub_year/local_id — renamed at build time by 2026-01-27-prepare-community-
paper-meta.py, so NO column adaptation is needed anywhere in the port).

Run on the cluster login node (streaming, one community in memory at a time, ~minutes):

    conda activate disruptive
    cd /path/to/disruptive/code            # OpenAlex utils
    python3 /path/to/project/2026-07-17-prepare-openalex-pubyear.py

Idempotent: existing .npy files are skipped (use --force to rebuild).
"""

import argparse
import json
import sys
from pathlib import Path

import sys as _sys, pathlib as _pathlib                          # this release: execution record before any third-party import
_sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent.parent / 'code'))
import archive                                                   # noqa: E402
archive.start('a5-prepare-openalex-pubyear')
import numpy as np
import pandas as pd

# Import the OPENALEX utils (this file lives in project/, utils in code/).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'code'))
from utils import (CITATION_NETWORK_FOLDER, PAPER_META_FOLDER, NUM_COMMUNITIES,  # noqa: E402
                   COMMUNITY_SIZES)

PUB_YEAR_SENTINEL = np.int16(-32768)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--paper-meta-folder', type=Path, default=PAPER_META_FOLDER)
    parser.add_argument('--citation-network-folder', type=Path, default=CITATION_NETWORK_FOLDER)
    parser.add_argument('--force', action='store_true', help='rebuild existing .npy files')
    args = parser.parse_args()

    # NOTE: citation-network/ itself is LOCKED READ-ONLY on the cluster (chmod 500, 2026-07-17,
    # to protect the unbacked-up matrices). The user pre-creates pub-year/ as the only writable
    # subdir; community_sizes.json therefore lives INSIDE pub-year/ (StageE/F take an explicit
    # --community-sizes-file, so the non-canonical location is fine).
    pub_year_folder = args.citation_network_folder / 'pub-year'
    pub_year_folder.mkdir(parents=True, exist_ok=True)

    # community_sizes.json — from the utils constant (matches the matrix dimensions by
    # construction: 2025-10-15-build-citation-matrices printed it for utils.py).
    sizes_file = pub_year_folder / 'community_sizes.json'
    if not sizes_file.exists() or args.force:
        tmp = sizes_file.with_name(sizes_file.name + '.tmp')
        tmp.write_text(json.dumps(list(COMMUNITY_SIZES)))
        tmp.replace(sizes_file)
        print(f'wrote {sizes_file} ({NUM_COMMUNITIES} communities, '
              f'{sum(COMMUNITY_SIZES):,} papers)')
    else:
        print(f'exists {sizes_file} — kept')

    for community_id in range(NUM_COMMUNITIES):
        out = pub_year_folder / f'pub-year-{community_id:02d}.npy'
        if out.exists() and not args.force:
            print(f'exists {out.name} — skipped')
            continue
        meta = pd.read_parquet(
            args.paper_meta_folder / f'paper-meta-{community_id:02d}.parquet',
            columns=['local_id', 'pub_year'])
        size = COMMUNITY_SIZES[community_id]
        local_ids = meta['local_id'].to_numpy(np.int64)
        years = pd.to_numeric(meta['pub_year'], errors='coerce').to_numpy(np.float64)

        in_range = (local_ids >= 0) & (local_ids < size)
        if not in_range.all():
            print(f'WARNING {out.name}: {int((~in_range).sum()):,} local_ids outside [0,{size}) — dropped')
        # Valid year: finite and plausible (drops the -1 missing fill and junk years).
        valid = in_range & np.isfinite(years) & (years >= 1000) & (years <= 2100)

        arr = np.full(size, PUB_YEAR_SENTINEL, dtype=np.int16)
        arr[local_ids[valid]] = years[valid].astype(np.int16)

        tmp = out.with_name(out.name + '.tmp.npy')
        np.save(tmp, arr)
        tmp.replace(out)
        n_known = int((arr != PUB_YEAR_SENTINEL).sum())
        print(f'wrote {out.name}: size={size:,}, known-year={n_known:,} '
              f'({n_known / size:.1%}), sentinel={size - n_known:,}')


if __name__ == '__main__':
    sys.exit(archive.run(main))   # this release: exit code / exception recorded
