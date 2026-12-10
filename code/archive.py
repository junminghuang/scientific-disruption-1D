# -*- coding: utf-8 -*-
"""Execution record for the small release programs (download, split, compare, A1 wrapper, demo): BEFORE any work,
snapshot the executing script, open a log that mirrors stdout/stderr, and write metadata that is completed at exit.

    import archive; run = archive.start('download-data')          # first statement after the standard-library imports
    ...                                                           # work; print() goes to the terminal and the log
Folder: <DISRUPT_PROJECT_ROOT>/experiment/<run-date>-<job>/ (fallback <repo>/experiment/...), one snapshot/log/metadata
per invocation (timestamp + pid + random suffix, exclusive creation). Failures and --help are recorded too (atexit).
"""
from __future__ import annotations

import atexit
import hashlib
import json
import os
import platform
import sys
import traceback
from datetime import datetime
from pathlib import Path
from random import randrange
from zoneinfo import ZoneInfo

NY = ZoneInfo('America/New_York')
REPO_ROOT = Path(__file__).resolve().parents[1]


class _Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, text):
        for s in self.streams:
            s.write(text); s.flush()

    def flush(self):
        for s in self.streams:
            s.flush()


def _run_dir(root: Path, job: str, run_date: str) -> Path:
    last = None
    for base in (root / 'experiment', REPO_ROOT / 'experiment'):
        d = base / f'{run_date}-{job}'
        try:
            d.mkdir(parents=True, exist_ok=True)
            probe = d / f'.probe-{os.getpid()}'; probe.touch(); probe.unlink()
            return d
        except OSError as e:
            if e.errno in (1, 13, 30):          # EPERM, EACCES, EROFS -> try the fallback
                last = e; continue
            raise
    raise SystemExit(f'cannot create a run directory under {root}/experiment or {REPO_ROOT}/experiment: {last}')


def start(job: str, source: str | Path | None = None, closure: list | None = None) -> dict:
    """Archive the executing program; returns the metadata dict (callers may add 'inputs'/'outputs' entries)."""
    now = datetime.now(NY)
    run_date = now.strftime('%Y-%m-%d')
    run_id = f'{now:%Y-%m-%d-%H-%M-%S-%f}-{os.getpid()}-{randrange(1 << 20):05x}'
    root = Path(os.environ.get('DISRUPT_PROJECT_ROOT') or REPO_ROOT).expanduser().resolve()
    folder = _run_dir(root, job, run_date)
    src = Path(source or sys.argv[0]).resolve()
    snapshot = folder / f'{src.stem}-{run_id}{src.suffix}'
    with open(snapshot, 'xb') as f:                 # exclusive: never overwrite another invocation's snapshot
        f.write(src.read_bytes())
    closure_dir = None
    if closure:                                      # the whole dependency closure (folders), verified by a sha256 list
        import shutil
        closure_dir = folder / f'closure-{run_id}'; closure_dir.mkdir()
        for d in closure:
            d = Path(d).resolve()
            shutil.copytree(d, closure_dir / d.name, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        listing = []
        for f in sorted(p for p in closure_dir.rglob('*') if p.is_file()):
            listing.append(f'{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.relative_to(closure_dir)}')
        (folder / f'closure-{run_id}.sha256').write_text('\n'.join(listing) + '\n')
    log = open(folder / f'{run_date}-{job}-{run_id}.log', 'x', buffering=1)
    sys.stdout = _Tee(sys.__stdout__, log)
    sys.stderr = _Tee(sys.__stderr__, log)
    meta = {'job': job, 'run_id': run_id, 'run_date': run_date, 'timezone': 'America/New_York', 'start': now.isoformat(),
            'status': 'running', 'command': sys.argv, 'cwd': os.getcwd(), 'source': str(src), 'snapshot': str(snapshot),
            'snapshot_sha256': hashlib.sha256(snapshot.read_bytes()).hexdigest(), 'host': platform.node(),
            'python': sys.version, 'workspace': str(root), 'log': log.name, 'inputs': {}, 'outputs': {},
            'closure': str(closure_dir) if closure_dir else None}
    meta_path = folder / f'{run_date}-{job}-{run_id}-meta.json'

    def write(status=None):
        if status is not None:
            meta['status'] = status; meta['end'] = datetime.now(NY).isoformat()
        tmp = meta_path.with_suffix('.tmp'); tmp.write_text(json.dumps(meta, indent=1, default=str)); os.replace(tmp, meta_path)
    write()

    def finish():                                    # last resort: a program that never reported its outcome
        if meta['status'] == 'running':
            write('ended without a recorded status (use archive.run)')
    atexit.register(finish)
    meta['_write'] = write
    _CURRENT.append(meta)
    print(f'[run] {job} {run_id}: snapshot {snapshot.name}, log {Path(log.name).name}')
    return meta


def finish(meta: dict, status: str) -> None:
    """Explicit status (e.g. 'exit 1') for callers that know their outcome; atexit then leaves it alone."""
    meta['_write'](status)


_CURRENT: list = []


def run(main, meta: dict | None = None) -> int:
    """Run main() and record its real outcome: return code, SystemExit code (argparse errors, --help) or exception type.
    Usage: sys.exit(archive.run(main)). The exit status of the process is preserved."""
    meta = meta or (_CURRENT[-1] if _CURRENT else None)
    try:
        rc = main()
        rc = 0 if rc is None else int(rc)
    except SystemExit as e:
        rc = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        if meta: finish(meta, 'ok' if rc == 0 else f'exit {rc}')
        raise
    except BaseException as e:
        if meta: finish(meta, f'exception: {e.__class__.__name__}: {e}'[:300])
        traceback.print_exc()
        return 1
    if meta: finish(meta, 'ok' if rc == 0 else f'exit {rc}')
    return rc
