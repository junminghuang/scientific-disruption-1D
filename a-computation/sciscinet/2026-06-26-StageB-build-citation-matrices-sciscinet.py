#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 2026-06-26-StageB-build-citation-matrices-sciscinet.py
"""
Stage B of the SciSciNet migration. Adapted from 2025-10-15-build-citation-matrices.py,
but Phase 1 (paper2local) is gone — it now comes from Stage A
(2026-06-26-StageA-build-sciscinet-edges.py). Only the per-block builder remains, and its input
is a parquet edge shard instead of a CSV glob.

For every block (citer_comm=ii, cited_comm=jj), ii,jj in 0..99:
  1. Load paper2local-{ii}.pickle (rows) and paper2local-{jj}.pickle (cols).
  2. Read edges-sharded/citer_comm=ii/cited_comm=jj/*.parquet → (citer, cited) int64.
     (A missing partition means no ii→jj edges; we still write empty matrices of the
      correct shape so block-gluing in Stage E works.)
  3. Map citer → row local id, cited → col local id.
  4. Build a boolean CSR of shape (len(paper2local[ii]), len(paper2local[jj])).
     Shape comes from len(paper2local), NOT from observed max ids — empty rows/cols must
     remain addressable for gluing.
  5. Save three formats: csr, csc, T-csc (transpose in CSC).
     All three are emitted: the multi-window kernel uses csr + T-csc, while the plain csc
     lets the unmodified 2026-01-29 kernel run a full-network DI∞ cross-validation, and
     Stage C reads csc column-sums for citation_count.

Checkpointing: a block is skipped if its csr already exists; a `.busy` flag guards
against duplicate work across parallel Slurm instances. Edges were already deduplicated
(SELECT DISTINCT) in Stage A; building the bool CSR coalesces any residual duplicates.
"""

from utils import *  # ROOT, PAPERID_TYPE, LOCALID_TYPE, NUM_COMMUNITIES, citation_matrix_shard_path, ...
import argparse
import os
import pickle
import time
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from pathlib import Path
from scipy.sparse import csr_matrix, save_npz
from concurrent.futures import ProcessPoolExecutor, as_completed
try:
    from tqdm import tqdm
except ImportError:
    def tqdm(x, **kwargs):
        return x

EDGES_SHARDED_FOLDER = ROOT / 'data-intermediate-sciscinet' / 'edges-sharded'

# A single block builds in seconds, so a .busy flag older than this is necessarily orphaned
# by a killed/timed-out job (not a live concurrent worker). Reclaiming such flags makes a
# resubmit-after-timeout rebuild the in-flight blocks instead of skipping them forever.
STALE_BUSY_SECONDS = 600


def claim_busy(busy_flag: Path) -> bool:
    """Atomically claim a task via its .busy flag. Return True iff claimed.

    Honors a live flag (a concurrent instance is working the block), but reclaims one older
    than STALE_BUSY_SECONDS — a flag that age can only be a leftover from a SIGKILLed job
    whose `finally` cleanup never ran. The tiny unlink→re-touch race is acceptable: the block
    build is idempotent, so a double build at worst wastes CPU.
    """
    try:
        busy_flag.touch(exist_ok=False)
        return True
    except FileExistsError:
        try:
            age = time.time() - busy_flag.stat().st_mtime
        except FileNotFoundError:
            age = 0.0  # vanished underneath us; let the retry below decide
        if age <= STALE_BUSY_SECONDS:
            return False
        busy_flag.unlink(missing_ok=True)
        try:
            busy_flag.touch(exist_ok=False)
            return True
        except FileExistsError:
            return False  # another instance reclaimed it first


def block_complete(citer_community_id: int, cited_community_id: int) -> bool:
    """A block counts as done only when ALL THREE formats exist.

    Stage B writes csr → T-csc → csc. Keying completion on csr alone (the first file) would
    treat a block killed mid-write as done and leave csc/T-csc missing — exactly the formats
    Stage C (csc, in-degree) and Stage E (T-csc) later require. Requiring all three makes a
    resubmit rebuild any partially-written block. (Backward compatible: blocks fully built by
    the previous run already have all three, so they are still skipped.)
    """
    return all(citation_matrix_shard_path(citer_community_id, cited_community_id, fmt).exists()
               for fmt in ('csr', 'csc', 'T-csc'))


def load_paper2local(community_id: int) -> dict:
    """Load the {paper_id: local_id} mapping pickle for one community."""
    with open(paper2local_path(community_id), 'rb') as pickle_file:
        return pickle.load(pickle_file)


def read_edge_shard(citer_community_id: int, cited_community_id: int) -> tuple[np.ndarray, np.ndarray]:
    """Read the (citer, cited) int64 arrays for one block, or empty arrays if the partition is absent."""
    shard_folder = EDGES_SHARDED_FOLDER / f'citer_comm={citer_community_id}' / f'cited_comm={cited_community_id}'
    if not shard_folder.exists():
        empty = np.empty(0, dtype=PAPERID_TYPE)
        return empty, empty
    table = pq.read_table(shard_folder, columns=['citer', 'cited'])
    return table.column('citer').to_numpy(), table.column('cited').to_numpy()


def block_worker(citer_community_id: int, cited_community_id: int, work_folder: Path) -> None:
    """Build and save the (citer_community_id, cited_community_id) sparse block in three formats.

    Args:
        citer_community_id: row community ii (citing papers), 0..99.
        cited_community_id: col community jj (cited papers), 0..99.
        work_folder: folder for the per-worker log.
    """
    csr_file   = citation_matrix_shard_path(citer_community_id, cited_community_id, 'csr')
    csc_file   = citation_matrix_shard_path(citer_community_id, cited_community_id, 'csc')
    T_csc_file = citation_matrix_shard_path(citer_community_id, cited_community_id, 'T-csc')
    busy_flag  = csr_file.with_suffix('.busy')

    if block_complete(citer_community_id, cited_community_id):
        return
    if not claim_busy(busy_flag):
        return

    try:
        local_logger = prepare_logger(
            program_name=f'build-matrices-{citer_community_id:02d}-{cited_community_id:02d}',
            log_file=work_folder / f'build-matrices-citer-{citer_community_id:02d}-cited-{cited_community_id:02d}.log',
        )
        header = f"Worker #{os.getpid()} block ({citer_community_id:02d}, {cited_community_id:02d})"

        citer_paper2row = load_paper2local(citer_community_id)
        cited_paper2col = load_paper2local(cited_community_id)
        num_rows = len(citer_paper2row)  # local ids are 0..len-1, so len == max+1
        num_cols = len(cited_paper2col)

        citer, cited = read_edge_shard(citer_community_id, cited_community_id)
        local_logger.info(f"{header}: {len(citer):,} edges, shape ({num_rows:,}, {num_cols:,})")

        # Vectorised paper_id → local_id lookup. Every endpoint is in the node set by
        # construction (Stage A built paper2local from these very edges), so no NaNs.
        row_ind = pd.Series(citer).map(citer_paper2row).to_numpy(dtype=LOCALID_TYPE)
        col_ind = pd.Series(cited).map(cited_paper2col).to_numpy(dtype=LOCALID_TYPE)

        citation_block = csr_matrix(
            (np.ones(len(row_ind), dtype=bool), (row_ind, col_ind)),
            shape=(num_rows, num_cols),
            dtype=bool,
        )
        local_logger.info(f"{header}: built CSR nnz={citation_block.nnz:,}")

        save_npz(file=csr_file, matrix=citation_block, compressed=True)
        save_npz(file=T_csc_file, matrix=citation_block.transpose().tocsc(copy=False), compressed=True)
        save_npz(file=csc_file, matrix=citation_block.tocsc(copy=False), compressed=True)
        local_logger.info(f"{header}: saved csr / csc / T-csc")

    except Exception as error:
        print(f"{csr_file.name} error: {error}")
        raise
    finally:
        busy_flag.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=f"Stage B: build {NUM_COMMUNITIES}x{NUM_COMMUNITIES} SciSciNet citation matrix shards.")
    parser.add_argument('--cpus', type=int, default=1)
    parser.add_argument('--work-folder', type=Path,
                        default=ROOT / f'experiment/{datetime.datetime.today():%Y-%m-%d}-build-citation-matrices-sciscinet')
    args = parser.parse_args()

    args.work_folder.mkdir(parents=True, exist_ok=True)
    ensure_citation_network_folders()
    logger = prepare_logger(program_name='build-citation-matrices-sciscinet',
                            log_file=args.work_folder / 'build-citation-matrices-sciscinet.log')
    archive_script(script_file=__file__, logger=logger, archive_folder=args.work_folder)
    logger.info(f"Building {NUM_COMMUNITIES}x{NUM_COMMUNITIES} blocks from {EDGES_SHARDED_FOLDER}")

    tasks = []
    with ProcessPoolExecutor(max_workers=min(args.cpus, 100)) as executor:
        for citer_community_id in range(NUM_COMMUNITIES):
            for cited_community_id in range(NUM_COMMUNITIES):
                if block_complete(citer_community_id, cited_community_id):
                    continue
                tasks.append(executor.submit(block_worker, citer_community_id, cited_community_id, args.work_folder))
        for future in tqdm(as_completed(tasks), total=len(tasks), desc="Blocks"):
            try:
                future.result()
            except Exception as error:
                logger.error(f"Block failed: {error}")

    logger.info("Stage B complete.")


if __name__ == '__main__':
    main()
