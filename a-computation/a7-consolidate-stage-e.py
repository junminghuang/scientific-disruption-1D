#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Consolidate the per-batch output of Stage E (A7 real DI, A11 null DI) into one parquet + .done per community.

Stage E (2026-08-15-StageE-compute-multiwindow-disrupt.py) writes dscore-community-<i>-batch-<a>-<b>.parquet shards
with .done markers; the export (A12) and the Stage B programs read dscore-community-<i>.parquet with a dscore-community-<i>.done
marker. In production the compaction was the first phase of Stage M (consolidate_folder of
b-collect/2026-11-20-StageM-collect-citation-strata.py, imported here unchanged): a community whose batch markers tile
[0, size) is merged (concat of its shards, atomic rename), the marker written, the shards deleted; untiled communities are
left alone and reported. Idempotent.

    python3 a7-consolidate-stage-e.py <ROOT>/data-intermediate/dscore/di-multi-nature2019-<date>
    python3 a7-consolidate-stage-e.py <ROOT>/data-intermediate/dscore/di-multi-shuffledDI-<date>-replica-{0..9}
    python3 a7-consolidate-stage-e.py --community-sizes <ROOT>/data-intermediate/citation-network/pub-year/community_sizes.json <folders>
Exit 0 only when every community of every folder is consolidated. Login node, minutes per folder, ~2 GB.
"""
import argparse
import importlib.util
import json
import logging
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / 'code'))
import archive                                                   # noqa: E402  execution record before any work
RUN = archive.start('a7-consolidate-stage-e')
from utils import ROOT, NUM_COMMUNITIES                          # noqa: E402

STAGE_M = HERE.parent / 'b-collect' / '2026-11-20-StageM-collect-citation-strata.py'


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folders', nargs='+', type=Path, help='Stage E output folders (di-multi-<algo>-<date>[-replica-<r>])')
    ap.add_argument('--community-sizes', type=Path, default=ROOT / 'data-intermediate' / 'citation-network' / 'pub-year' / 'community_sizes.json')
    args = ap.parse_args()
    sizes = json.loads(args.community_sizes.read_text())
    if len(sizes) != NUM_COMMUNITIES:
        raise SystemExit(f'{args.community_sizes}: {len(sizes)} entries, expected {NUM_COMMUNITIES}')
    spec = importlib.util.spec_from_file_location('stage_m', STAGE_M)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    logging.basicConfig(level=logging.INFO, format='%(message)s'); logger = logging.getLogger('consolidate')
    incomplete = {}
    for folder in args.folders:
        if not folder.is_dir():
            raise SystemExit(f'not a folder: {folder}')
        m.consolidate_folder(folder, sizes, logger)
        missing = [c for c in range(NUM_COMMUNITIES) if sizes[c] and not (folder / f'dscore-community-{c}.done').exists()]
        if missing:
            incomplete[str(folder)] = missing
        print(f'{folder.name}: {NUM_COMMUNITIES - len(missing)}/{NUM_COMMUNITIES} communities consolidated'
              + (f'; still untiled: {missing[:8]}{"..." if len(missing) > 8 else ""}' if missing else ''))
    RUN['inputs'] = {'folders': [str(f) for f in args.folders], 'community_sizes': str(args.community_sizes)}
    RUN['outputs'] = {'incomplete': incomplete}
    if incomplete:
        print('INCOMPLETE: Stage E has not finished every community of the folders above; re-run or wait, then consolidate again')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(archive.run(main))
