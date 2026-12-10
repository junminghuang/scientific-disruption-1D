# 2025-10-15 build citation network as 100x100 shards scipy sparse matrices

#!/usr/bin/env python3
"""
Build a 100x100 grid of SciPy CSR and CSC shards for a large citation graph stored in CSV files.
Each shard corresponds to citing/cited paper IDs grouped by their last two decimal digits.

paper2local: mapping from paper ID to local continuous id. For example, paper id = 1000089015, its
last two digits 15 is its community id. paper2local[15][1000089015] = 5 gives its local id (5) within this community.

File structure (to limit files per folder):
    citation-network/
    ├── paper2local/
    │   ├── paper2local-00.pickle
    │   ├── paper2local-01.pickle
    │   └── ... (100 files)
    ├── citer-00/
    │   ├── citation-00-00-csr.npz
    │   ├── citation-00-00-csc.npz
    │   ├── citation-00-00-T-csc.npz
    │   ├── citation-00-01-csr.npz
    │   └── ... (300 files per citer folder)
    ├── citer-01/
    │   └── ...
    └── citer-99/
        └── ...

Phase 1: Partition papers by last-two-digit communities
    Scan *CSV* files once and partition papers into 100 communities by last two digits (00..99).

    Input CSV format (per file): each line is a comma-separated list of int64 paper IDs.
      - The first integer is the ego paper ID.
      - Remaining integers (if any) are the reference paper IDs.

    This single-pass function builds **100** sets (one per community) and writes
    100 pickles: `paper2local/paper2local-00.pickle` ... `paper2local/paper2local-99.pickle`.

Phase 2: Build each CSR/CSC block in parallel
    - Loads paper2local-{row_digit}.pickle (rows) and paper2local-{col_digit}.pickle (cols).
    - Scans only CSV files whose *basename* "*{row_digit}-citing.csv" ends with papers belonging to row community.
    - For each line: ego_id, ref_id1, ...
        * if ego_id belongs to row community and exists in row map -> row_idx
        * for refs belonging to col community and present in col map -> append (row_idx, col_idx)
    - Deduplicates and writes CSR (bool) and optional CSC to disk.
        make sure we use sufficient rows and columns even some rows and columns are empty. 
        this is critical when gluing blocks together.
        num_rows = max(citer_paper2row.values()) + 1
        num_cols = max(cited_paper2col.values()) + 1

    Note: we know in prior that local_id is within the range of uint32 (2 billion). therefore we allocate row_ind
          and col_ind as uint32. if local_id exceeds 2 billion, we need to use uint64.
"""

# ------------------------------------------------------------
# Imports and setup
# ------------------------------------------------------------

from utils import *  # import helper utilities, including prepare_logger
import argparse
import os
import sys
import json
import numpy as np
import pickle
import psutil
import threading
import time
from glob import glob
from itertools import repeat
from pathlib import Path
from typing import List, Tuple
from scipy.sparse import csr_matrix, csc_matrix, save_npz
from concurrent.futures import ProcessPoolExecutor, as_completed
try:
    from tqdm import tqdm
except ImportError:
    def tqdm(x, **kwargs):
        return x



# ------------------------------------------------------------
# Helper functions
# ------------------------------------------------------------

# paper2community() is now imported from utils.py

def csv_reader(csv_file: Path):
    # load the csv file into a numpy array. the first column is the ego paper id, the remaining columns are the reference paper ids if any.
    # yield the ego paper id and the reference paper ids (could be empty)
    with open(csv_file, 'r', encoding='utf-8') as file:
        for line in file:
            line = line.strip()
            if not line:
                continue
            line = np.fromstring(line, sep=',', dtype=PAPERID_TYPE)
            # line = [4400644999, 1975130358, 2118251688, 2126160338, ...]
            if 1 < len(line):
                yield line[0], line[1:]
# csv_reader()

# ------------------------------------------------------------
# Phase 1: Enumerate unique IDs, partitioned by last two digits (0..99)
# ------------------------------------------------------------

def partition_papers(logger, csv_files: List[Path] = Path(ROOT/'data-intermediate/citation-csv').glob('*-citing.csv'),  # tmp_folder was ROOT/'tmp' in the first version
                    paper2local_folder: Path = PAPER2LOCAL_FOLDER,
                    shard_folder: Path = CITATION_NETWORK_FOLDER,):
    """Scan *CSV* files once and partition papers into NUM_COMMUNITIES (100) communities by last two digits (00..99).

    Input CSV format (per file): each line is a comma-separated list of int64 paper IDs.
      - The first integer is the ego paper ID.
      - Remaining integers (if any) are the reference paper IDs.

    This single-pass function builds **NUM_COMMUNITIES** sets (one per community) and writes
    NUM_COMMUNITIES pickles: `paper2local/paper2local-00.pickle` ... `paper2local/paper2local-99.pickle`.
    """
    # Ensure paper2local and citation shard subfolders exist
    ensure_citation_network_folders(shard_folder=shard_folder, paper2local_folder=paper2local_folder)

    # NUM_COMMUNITIES sets, one per community_id 0..99
    paper_ids_in_community: list[set] = [set() for _ in range(NUM_COMMUNITIES)]
    
    # Iterate all CSV files
    csv_files = list(csv_files)  # convert to list to avoid generator
    start_time = datetime.datetime.now()
    for i, csv_file in enumerate(csv_files):
        logger.info(f"Scanning CSV: {csv_file}")
        if not Path(csv_file).exists():
            logger.warning(f"CSV not found: {csv_file}")
            continue

        # scan the csv file
        for ego_paper_id, reference_paper_ids in csv_reader(csv_file):
            ego_paper_id = PAPERID_TYPE(ego_paper_id)
            # find the community of the ego paper and add it
            ego_community_id = paper2community(ego_paper_id)
            paper_ids_in_community[ego_community_id].add(ego_paper_id)
            # find the community of all its references and add them
            for reference_paper_id in reference_paper_ids:
                reference_paper_id = PAPERID_TYPE(reference_paper_id)
                reference_community_id = paper2community(reference_paper_id)
                paper_ids_in_community[reference_community_id].add(reference_paper_id)

        # report progress
        logger.info(f'csv file {csv_file.name} done. Num of unique papers scanned: {sum(len(paper_ids) for paper_ids in paper_ids_in_community):,}')
        estimate_finish_time(logger, start_time, current_progress=i, target=len(csv_files))
        # report memory usage
        logger.info(f"Estimated in-memory size: {sys.getsizeof(paper_ids_in_community) / 1024 / 1024 / 1024:.1f} Gb")

    # Write NUM_COMMUNITIES mappings (unordered enumeration by design)
    # Map each paper id to a continuous zero-based integer local id
    for community_id in range(NUM_COMMUNITIES):
        output_file = paper2local_path(community_id, paper2local_folder)
        logger.info(f"Writing local mapping for community {community_id:02d} -> {output_file}")
        with open(output_file, "wb") as paper2local_file:
            paper2local_map = {PAPERID_TYPE(paper_id): LOCALID_TYPE(local_id) for local_id, paper_id in enumerate(paper_ids_in_community[community_id])}
            pickle.dump(paper2local_map, paper2local_file, protocol=pickle.HIGHEST_PROTOCOL)
        logger.info(f"Community {community_id:02d}: {len(paper_ids_in_community[community_id]):,} unique papers saved.")
# partition_papers()

# ------------------------------------------------------------
# Phase 2: build each CSR/CSC block in parallel
# ------------------------------------------------------------

def block_worker(
    citer_community_id: int,  # which community the citing paper belongs to, 0 ... 99
    cited_community_id: int,  # which community the cited paper belongs to, 0 ... 99
    work_folder: Path = ROOT / 'experiment',
    paper2local_folder: Path = PAPER2LOCAL_FOLDER,
    citation_text_folder: Path = CITATION_TEXT_FOLDER,
    shard_folder: Path = CITATION_NETWORK_FOLDER,
):
    """Worker (citer_community_id, cited_community_id):
    - Loads paper2local-{row_digit}.pickle (rows) and paper2local-{col_digit}.pickle (cols).
    - Scans only CSV files whose papers belong to row community (citer_community_id), i.e., *basename* "*{citer_community_id}-citing.csv" (papers ending with citer_community_id).
    - For each line: ego_id, ref_id1, ...
        * if ego_id belongs to row community and exists in row map -> row_idx
        * for refs belonging to col community and present in col map -> append (row_idx, col_idx)
    - Deduplicates and writes CSR (bool) and optional CSC to disk.
        make sure we use sufficient rows and columns even some rows and columns are empty. 
        this is critical when gluing blocks together.
        num_rows = max(citer_paper2row.values()) + 1
        num_cols = max(cited_paper2col.values()) + 1

    Note: we know in prior that local_id is within the range of uint32 (2 billion). therefore we allocate row_ind
          and col_ind as uint32. if local_id exceeds 2 billion, we need to use uint64.
    """
    # prepare output folder and file using helper functions
    csr_file = citation_matrix_shard_path(citer_community_id, cited_community_id, 'csr', shard_folder)
    csc_file = citation_matrix_shard_path(citer_community_id, cited_community_id, 'csc', shard_folder)
    T_csc_file = citation_matrix_shard_path(citer_community_id, cited_community_id, 'T-csc', shard_folder)
    busy_flag = csr_file.with_suffix('.busy')

    # skip if both CSR and CSC files already exist
    if csr_file.exists():
        print(f"Skip {csr_file.name} as is already done.")
        return

    # try to acquire busy flag (detect parallel instances working on this block)
    try:
        busy_flag.touch(exist_ok=False)
    except FileExistsError:
        print(f"Skip {csr_file.name} as other instances are working on it.")
        return

    try:
        # Per-worker logger
        local_logger = prepare_logger(
            program_name=f'build-citation-matrices-citer-{citer_community_id:02d}-cited-{cited_community_id:02d}',
            log_file = work_folder / f'build-citation-matrices-citer-{citer_community_id:02d}-cited-{cited_community_id:02d}.log'
        )
        header = f"Worker #{os.getpid()} ({citer_community_id:02d}, {cited_community_id:02d})"
        local_logger.info(f"{header} starting")

        # Load mappings (paper_id -> local_id) using helper function
        citer_p2l_file = paper2local_path(citer_community_id, paper2local_folder)
        cited_p2l_file = paper2local_path(cited_community_id, paper2local_folder)
        with open(citer_p2l_file, 'rb') as fr:
            citer_paper2row: dict[PAPERID_TYPE, int] = pickle.load(fr)
        with open(cited_p2l_file, 'rb') as fc:
            cited_paper2col: dict[PAPERID_TYPE, int] = pickle.load(fc)
        local_logger.info(f"{header} Loaded {len(citer_paper2row):,} citer paper2local mappings from {citer_p2l_file.name}")
        local_logger.info(f"{header} Loaded {len(cited_paper2col):,} cited paper2local mappings from {cited_p2l_file.name}")

        # prepare container for citation pairs
        # citation_pairs = []
        row_ind = growing_list(capacity=30_000_000, type_code="I")  # row_ind is a list of row indices
        col_ind = growing_list(capacity=30_000_000, type_code="I")  # col_ind is a list of column indices

        # Find CSV files that correspond to the row community.
        # CSV files are named XXX-citing.csv where XXX is 000-999 (last 3 digits of paper IDs).
        # With NUM_COMMUNITIES=100, we need files where (XXX % 100) == citer_community_id.
        # E.g., citer_community_id = 15 -> files 015, 115, 215, ..., 915-citing.csv
        csv_files = list(citation_text_folder.glob(f"?{citer_community_id:02d}-citing.csv"))  # matches X15-citing.csv for community 15
        start_time = datetime.datetime.now()
        for i, csv_file in enumerate(csv_files):
            local_logger.info(f"{header} Scanning {csv_file.name}")
            # scan every ego paper
            for ego_paper_id, reference_paper_ids in csv_reader(csv_file):
                ego_paper_id = PAPERID_TYPE(ego_paper_id)
                assert paper2community(ego_paper_id) == citer_community_id, f"Ego paper {ego_paper_id} is not in community {citer_community_id}"
                row_id = LOCALID_TYPE(citer_paper2row[ego_paper_id])
                # scan its references
                for reference_paper_id in reference_paper_ids:
                    reference_paper_id = PAPERID_TYPE(reference_paper_id)
                    if paper2community(reference_paper_id) == cited_community_id:
                        col_id = LOCALID_TYPE(cited_paper2col[reference_paper_id])
                        # record a citation (row_id, col_id) in local id
                        row_ind.append(row_id)
                        col_ind.append(col_id)
                        # citation_pairs.append((row_id, col_id))  # this is slow
            # report progress
            local_logger.info(f'{header} csv file {csv_file.name} done. Num of citation pairs: {len(row_ind):,}')
            estimate_finish_time(local_logger, start_time, current_progress=i, target=len(csv_files), header='csv files scanned')
            # report memory usage
            local_logger.info(f"{header} Estimated in-memory size: {(row_ind.nbytes() + col_ind.nbytes()) / 1024 / 1024 / 1024:.1f} Gb")

        local_logger.info(f"{header} Collected {len(row_ind):,} pairs total; now building CSR/CSC")

        # Build CSR with boolean data
        max_row_id = max(citer_paper2row.values())  # make sure we use sufficient rows even some rows are empty. this is critical when gluing blocks together.
        max_col_id = max(cited_paper2col.values())
        local_logger.info(f"{header} building CSR/CSC with size ({max_row_id + 1:,} , {max_col_id + 1:,}) from {len(row_ind):,} citation pairs")

        citation_network_block = csr_matrix(
            (
                np.ones(len(row_ind), dtype=bool),  # data,
                (
                    row_ind.tonumpy(),  # row_ind is a list of row indices
                    col_ind.tonumpy(),  # col_ind is a list of column indices
                )
            ),
            shape=(max_row_id + 1, max_col_id + 1),
            dtype=bool
        )
        # citation_network_block is a csv matrix. citation_network_block[i, j] = True means the i-th paper cites the j-th paper. Note that i and j are local ids of their own communities respectively.
        local_logger.info(f"{header} built CSR/CSC with size ({max_row_id + 1:,} , {max_col_id + 1:,}) and nnz = {citation_network_block.nnz:,} from {len(row_ind):,} citation pairs")
        # assert citation_network_block.nnz == len(citation_pairs), f"CSR/CSC block built with wrong number of non-zero elements: {citation_network_block.nnz=:,} != {len(citation_pairs)=:,}"

        # save csr matrix to disk
        save_npz(file=csr_file, matrix=citation_network_block, compressed=True)
        local_logger.info(f"{header} Saved CSR: {csr_file.name} (nnz={citation_network_block.nnz:,})")

        # save its transpose to disk in csc format
        save_npz(file=T_csc_file, matrix=citation_network_block.transpose().tocsc(copy=False), compressed=True)
        local_logger.info(f"{header} Saved transpose CSC: {T_csc_file.name} (nnz={citation_network_block.nnz:,})")

        # construct csc matrix and save it to disk
        save_npz(file=csc_file, matrix=citation_network_block.tocsc(copy=False), compressed=True)  # copy=False because we do not use them later within the scope of this worker.
        local_logger.info(f"{header} Saved CSC: {csc_file.name}")

    except Exception as error:
        print(f"{csr_file.name=} Error: {error}")
        raise error

    finally:
        busy_flag.unlink(missing_ok=True)
# block_worker()


# ------------------------------------------------------------
# Main orchestrator
# ------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description=f"Build {NUM_COMMUNITIES}x{NUM_COMMUNITIES} CSR/CSC shards from citation CSV files (digit-partitioned)")
    parser.add_argument('--csv-glob', type=str, default=str(ROOT/'data-intermediate/citation-csv/*-citing.csv'), help='glob for input CSV files')  # csv_glob was ROOT/'tmp' in the first version
    parser.add_argument('--work-folder', type=Path, default=ROOT/f'experiment/{datetime.datetime.today():%Y-%m-%d}-build-citation-matrices')
    parser.add_argument('--cpus', type=int, default=1)

    # output folders
    args = parser.parse_args()
    work_folder = Path(args.work_folder)
    shard_folder = CITATION_NETWORK_FOLDER
    paper2local_folder = PAPER2LOCAL_FOLDER
    work_folder.mkdir(exist_ok=True, parents=True)
    ensure_citation_network_folders(shard_folder=shard_folder, paper2local_folder=paper2local_folder)

    # Coordinator logger
    logger = prepare_logger(program_name='build-citation-matrices', log_file=work_folder / 'build-citation-matrices.log')
    logger.info(f"Building citation network with {NUM_COMMUNITIES} communities ({NUM_COMMUNITIES}x{NUM_COMMUNITIES} shards)")

    # archive the script
    archive_script(script_file=__file__, logger=logger, archive_folder=work_folder)

    # ------------------------------------------------------------
    # Phase 1: Enumerate unique IDs, partitioned by last two digits (0..99)
    # ------------------------------------------------------------
    # Check whether all Phase 1 outputs already exist
    if all(paper2local_path(community_id, paper2local_folder).exists() for community_id in range(NUM_COMMUNITIES)):
        logger.info(f"All {NUM_COMMUNITIES} paper2local-XX.pickle files found — skipping Phase 1.")
    else:
        logger.info(f"Phase 1: Partitioning papers by last-two-digit communities ({NUM_COMMUNITIES} communities)...")
        csv_files = [Path(csv_file) for csv_file in glob(args.csv_glob)]
        if not csv_files:
            logger.error(f"No CSVs matched: {args.csv_glob}")
            sys.exit(1)
        logger.info(f"Found {len(csv_files):,} CSV files for Phase 1")
        partition_papers(logger=logger, csv_files=csv_files, shard_folder=shard_folder, paper2local_folder=paper2local_folder)

    # ------------------------------------------------------------
    # Phase 2: build each CSR/CSC block in parallel
    # ------------------------------------------------------------
    logger.info(f"Phase 2: Building {NUM_COMMUNITIES}x{NUM_COMMUNITIES} CSR/CSC blocks in parallel from CSV files...")
    tasks = []
    with ProcessPoolExecutor(max_workers=min(args.cpus, 100)) as executor:
        for citer_community_id in range(NUM_COMMUNITIES):
            for cited_community_id in range(NUM_COMMUNITIES):
                csr_file = citation_matrix_shard_path(citer_community_id, cited_community_id, 'csr', shard_folder)
                if csr_file.exists():
                    logger.info(f"CSR file {csr_file.name} already exists — skipping block ({citer_community_id:02d}, {cited_community_id:02d}).")
                    continue
                tasks.append(executor.submit(
                    block_worker,
                    citer_community_id, 
                    cited_community_id,
                    work_folder,
                    paper2local_folder,
                    CITATION_TEXT_FOLDER,
                    shard_folder
                ))
        for fut in tqdm(as_completed(tasks), total=len(tasks), desc="Blocks"):
            try:
                fut.result()
            except Exception as error:
                logger.error(f"Block failed: {error}")

    # ------------------------------------------------------------
    # Summary: print community sizes for hardcoding in utils.py
    # ------------------------------------------------------------
    logger.info("Summary: Community sizes (for hardcoding in utils.py):")
    community_sizes = []
    for community_id in range(NUM_COMMUNITIES):
        p2l_file = paper2local_path(community_id, paper2local_folder)
        with open(p2l_file, "rb") as f:
            paper2local_map = pickle.load(f)
        size = max(paper2local_map.values()) + 1 if paper2local_map else 0
        community_sizes.append(size)
        logger.info(f"  Community {community_id:02d}: {size:,} papers")
        del paper2local_map
    
    # Print as Python list for copy-paste into utils.py
    logger.info("Copy the following into utils.py as COMMUNITY_SIZES:")
    logger.info(f"COMMUNITY_SIZES = {community_sizes}")
    print(f"\n# Copy this into utils.py:\nCOMMUNITY_SIZES = {community_sizes}\n")

if __name__ == '__main__':
    main()
