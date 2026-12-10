#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Download the published data of "Large scientific teams are more, not less, disruptive" with integrity checks.

The data live at https://www.junminghuang.com/disrupt/ with the layout of the data package:

    data-raw/   main-part-{0..9}.parquet (10 x 258 MB)  SI-part-{0..9}.parquet (10 x 750 MB)
                randomized-replica-{0..9}-part-{0..9}.parquet (100 x 259 MB)  benchmarks.csv
    data-stat/  136 statistical tables (long tables, merged-c tables, Stage H2 folders, award statistics, .stageF-busy/*.seeds)
    2026-12-09-data-publisher-manifest-merged.json   bytes and sha256 of every file (written by the data publisher)

Every file is verified against the manifest's sha256 after download; a verified file is skipped on re-run, so an
interrupted download resumes where it stopped.

    python3 code/download-data.py --list                     # inventory and sizes per group
    python3 code/download-data.py stat                       # data-stat + benchmarks.csv + manifest   (~0.8 GB) -> figures (Stage C)
    python3 code/download-data.py raw --parts 0              # one tenth of data-raw (~3.6 GB)         -> Stage B smoke test
    python3 code/download-data.py raw                        # all of data-raw (~36 GB)                 -> Stage B
    python3 code/download-data.py all --dest /other/workspace/data-publish
Default destination: <DISRUPT_PROJECT_ROOT>/data-publish (the repository root unless the variable is set).
"""
import argparse
import hashlib
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archive                                                   # noqa: E402  execution record before any work
RUN = archive.start('download-data')

BASE_URL = 'https://www.junminghuang.com/disrupt/'
MANIFEST = '2026-12-09-data-publisher-manifest-merged.json'
REPO_ROOT = Path(__file__).resolve().parents[1]
DEST = Path(os.environ.get('DISRUPT_PROJECT_ROOT') or REPO_ROOT) / 'data-publish'


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 24), b''):
            h.update(block)
    return h.hexdigest()


def fetch(url: str, dest: Path, expected_bytes: int | None = None) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name('.' + dest.name + '.part')
    req = urllib.request.Request(url, headers={'User-Agent': 'disrupt-data-downloader/1.0'})
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, 'wb') as f:
        total = int(r.headers.get('Content-Length') or 0)
        if expected_bytes is not None and total and total != expected_bytes:
            raise RuntimeError(f'{url}: server reports {total} bytes, manifest says {expected_bytes}')
        got = 0; last = time.time()
        while True:
            block = r.read(1 << 22)
            if not block:
                break
            f.write(block); got += len(block)
            if time.time() - last > 5 and total:
                print(f'    {dest.name}: {got / total:6.1%}', flush=True); last = time.time()
    os.replace(tmp, dest)


def select(files: dict, group: str, parts: list[int] | None) -> list[str]:
    keys = [k for k in files if not k.startswith('_')]
    if group == 'stat':
        chosen = [k for k in keys if k.startswith('data-stat/')] + ['data-raw/benchmarks.csv']
    elif group == 'raw':
        chosen = [k for k in keys if k.startswith('data-raw/')]
    else:
        chosen = keys
    if parts is not None:
        chosen = [k for k in chosen if not k.endswith('.parquet') or int(k.rsplit('-part-', 1)[1].split('.')[0]) in parts]
    return sorted(chosen)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('group', nargs='?', choices=['stat', 'raw', 'all'], default='stat')
    ap.add_argument('--parts', default=None, help='restrict data-raw parquet files to these last digits, e.g. 0 or 0,5')
    ap.add_argument('--dest', type=Path, default=DEST)
    ap.add_argument('--list', action='store_true', help='print the inventory and sizes, download nothing')
    ap.add_argument('--verify-only', action='store_true', help='re-hash what is present, download nothing')
    args = ap.parse_args()
    parts = None if args.parts is None else sorted({int(x) for x in args.parts.split(',')})
    args.dest.mkdir(parents=True, exist_ok=True)
    mpath = args.dest / MANIFEST
    if not mpath.exists() or args.list:
        fetch(BASE_URL + MANIFEST, mpath)
    manifest = json.load(open(mpath))
    files = manifest['files']
    if not manifest.get('complete', False):
        raise SystemExit('the published manifest is not marked complete; refusing to proceed')
    for group in (['stat', 'raw', 'all'] if args.list else [args.group]):
        chosen = select(files, group, parts)
        size = sum(files[k]['bytes'] for k in chosen)
        print(f'{group:4s}: {len(chosen)} files, {size / 1e9:.2f} GB' + (f' (parts {parts})' if parts else ''))
    if args.list:
        return 0
    chosen = select(files, args.group, parts)
    ok = skipped = 0; bad = []
    for i, key in enumerate(chosen, 1):
        dest = args.dest / key
        entry = files[key]
        if dest.exists() and dest.stat().st_size == entry['bytes'] and sha256_file(dest) == entry['sha256']:
            skipped += 1; continue
        if args.verify_only:
            bad.append(key); continue
        print(f'[{i}/{len(chosen)}] {key} ({entry["bytes"] / 1e6:,.1f} MB)', flush=True)
        try:
            fetch(BASE_URL + key, dest, entry['bytes'])
        except Exception as e:                       # one failed file must not stop the rest
            print(f'    FAILED: {e}'); bad.append(key); continue
        if sha256_file(dest) != entry['sha256']:
            print('    sha256 MISMATCH after download'); bad.append(key); dest.unlink()
        else:
            ok += 1
    print(f'downloaded {ok}, already verified {skipped}, failed {len(bad)}')
    for k in bad:
        print('  ', k)
    RUN['outputs'] = {'destination': str(args.dest), 'group': args.group, 'downloaded': ok, 'verified_existing': skipped, 'failed': bad}
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(archive.run(main))
