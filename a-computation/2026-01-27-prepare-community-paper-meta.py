"""
To prepare for algorithm 4 (randomly remove references), we merge paper2local 
mappings with paper metadata (teamsize, reflen, and extended vars), so we could
readily know the probability and delta to remove references for each paper in each community.

For each paper2local-{dd}.pickle file (100 communities), create a DataFrame with:
- index: paper_id (OpenAlex numeric id; merge uses openalex_id from parquet)
- columns: local_id, teamsize, reflen, pub_year, citation_count, countries_count,
  country_hhi, institutions_count, institution_hhi, lv0_concepts_count,
  lv1_concepts_count, lv2_concepts_count, network_outdegree, network_indegree

network_outdegree/network_indegree: from citation shards (CSR row sums over
  citer-{i}/citation-{i}-*-csr.npz, CSC column sums over citer-*/citation-*-{i}-csc.npz).

Input files:
- ROOT / data-intermediate / citation-network / paper2local / paper2local-{dd}.pickle
- ROOT / data-extracted / YYYY-MM-DD-XXX.parquet (from 2026-02-11-extract-paper-meta.py)

Output files:
- ROOT / data-intermediate / citation-network / paper-meta / paper-meta-{dd}.parquet

Memory optimization strategy (v2):
- For each community, load the paper2local mapping; then stream through all metadata parquet files (YYYY-MM-DD-XXX.parquet) one by one, filling in matching paper_ids. Discard each parquet from memory after merge.
- Parallelization: multiple processes handling 100 communities concurrently.


Result:
[2026-Jan-27 20:53:50][prepare-community-paper-meta][INFO][utils.py:867] Program prepare-community-paper-meta starts.
[2026-Jan-27 20:53:50][prepare-community-paper-meta][INFO][2026-01-27-prepare-community-paper-meta.py:173] Merging paper2local mappings with metadata (streaming mode)
[2026-Jan-27 21:03:24][prepare-community-paper-meta][INFO][2026-01-27-prepare-community-paper-meta.py:228] ================================================================================
[2026-Jan-27 21:03:24][prepare-community-paper-meta][INFO][2026-01-27-prepare-community-paper-meta.py:229] Processing complete!
[2026-Jan-27 21:03:24][prepare-community-paper-meta][INFO][2026-01-27-prepare-community-paper-meta.py:230] Successfully processed: 100/100 communities
[2026-Jan-27 21:03:24][prepare-community-paper-meta][INFO][2026-01-27-prepare-community-paper-meta.py:231] Total papers: 123,430,139
[2026-Jan-27 21:03:24][prepare-community-paper-meta][INFO][2026-01-27-prepare-community-paper-meta.py:232] Total with metadata: 99,502,449 (80.6%)
[2026-Jan-27 21:03:24][prepare-community-paper-meta][INFO][2026-01-27-prepare-community-paper-meta.py:233] Elapsed time: 0:09:34.395811
[2026-Jan-27 21:03:24][prepare-community-paper-meta][INFO][2026-01-27-prepare-community-paper-meta.py:234] Output files saved to: <ROOT>/data-intermediate/citation-network/paper-meta
[2026-Jan-27 21:03:24][prepare-community-paper-meta][INFO][2026-01-27-prepare-community-paper-meta.py:235] ================================================================================
"""

from utils import *
import argparse
import pickle
import pandas as pd
import numpy as np
from pathlib import Path
from tqdm import tqdm
import gc
from multiprocessing import Pool
import os
from scipy.sparse import load_npz
from utils import estimate_finish_time, prepare_logger

PAPER_META_FOLDER = CITATION_NETWORK_FOLDER / 'paper-meta'
# Columns filled from metadata parquet; output also has network_outdegree, network_indegree (from citation shards).
columns = ['teamsize', 'reflen', 'pub_year', 'citation_count', 'countries_count',
            'country_hhi', 'institutions_count', 'institution_hhi',
            'lv0_concepts_count', 'lv1_concepts_count', 'lv2_concepts_count',
            'domain', 'field']


def process_community(community_id: int) -> dict:
    """
    Process one community with streaming metadata extraction.
    
    For a given community:
    1. Load paper2local mapping (paper_id -> local_id)
    2. Stream through all metadata pickle files one by one
    3. For each paper in paper2local, try to find its metadata
    4. Return statistics for logging
    
    Args:
        community_id: int, 0-99
    
    Returns:
        dict with processing statistics
    """
    logger = logging.getLogger('prepare-community-paper-meta')
    logger.info(f"{os.getpid()=} {community_id=} Start processing")
    result = {
        'community_id': community_id,
        'success': False,
        'total_papers': 0,
        'papers_with_metadata': 0,
        'error': None
    }
    
    try:
        # Step 1: Load paper2local mapping
        paper2local_file = PAPER2LOCAL_FOLDER / f'paper2local-{community_id:02d}.pickle'
        
        if not paper2local_file.exists():
            result['error'] = f"{paper2local_file} not found"
            return result
        
        with open(paper2local_file, 'rb') as f:
            paper2local = pickle.load(f)  # dict: paper_id (int64) -> local_id (int32)
        
        result['total_papers'] = len(paper2local)
        
        # Step 1b: Create DataFrame from paper2local, with NaN placeholders for metadata
        paper_local_meta = pd.Series(paper2local, dtype=np.int32).to_frame(name='local_id')
        paper_local_meta.index = paper_local_meta.index.astype(PAPERID_TYPE)
        paper_local_meta.index.name = 'paper_id'
        for column in columns:
            paper_local_meta[column] = np.nan
        
        # Free original dict memory
        del paper2local
        gc.collect()
        
        # Step 1c: Compute network_outdegree and network_indegree from citation shards
        # Matrix row/col index r corresponds to the paper with local_id r (same paper2local used in build).
        n_i = len(paper_local_meta)
        local_ids = paper_local_meta['local_id'].astype(np.intp).to_numpy()
        if np.any(local_ids < 0) or np.any(local_ids >= n_i):
            result['error'] = f"local_id out of [0, n_i): community {community_id}, n_i={n_i}"
            return result
        network_outdegree = np.zeros(n_i, dtype=np.int32)
        # Outdegree: for community i, sum row sums over all citer-{i}/citation-{i}-{j}-csr.npz (j=0..99)
        citer_folder = CITATION_NETWORK_FOLDER / f'citer-{community_id:02d}'
        if citer_folder.exists():
            for cited_community_id in range(NUM_COMMUNITIES):
                network_shard_file = citation_matrix_shard_path(community_id, cited_community_id, 'csr')
                if network_shard_file.exists():
                    M = load_npz(network_shard_file)
                    if M.shape[0] == n_i:
                        network_outdegree += np.asarray(M.sum(axis=1)).ravel().astype(np.int32)
                    else:
                        logger.warning(f"{community_id=} CSR cited={cited_community_id} shape[0]={M.shape[0]} != n_i={n_i}; skip (paper2local vs matrices mismatch?)")
                    del M
                    gc.collect()
        network_indegree = np.zeros(n_i, dtype=np.int32)
        # Indegree: for community i, sum column sums over all citer-{k}/citation-{k}-{i}-csc.npz (k=0..99)
        for k in range(NUM_COMMUNITIES):
            network_shard_file = citation_matrix_shard_path(k, community_id, 'csc')
            if network_shard_file.exists():
                M = load_npz(network_shard_file)
                if M.shape[1] == n_i:
                    network_indegree += np.asarray(M.sum(axis=0)).ravel().astype(np.int32)
                else:
                    logger.warning(f"{community_id=} CSC citer={k} shape[1]={M.shape[1]} != n_i={n_i}; skip (paper2local vs matrices mismatch?)")
                del M
                gc.collect()
        paper_local_meta['network_outdegree'] = network_outdegree[local_ids]
        paper_local_meta['network_indegree'] = network_indegree[local_ids]
        del network_outdegree, network_indegree
        gc.collect()
        
        # Step 2: Stream through parquet files (YYYY-MM-DD-XXX.parquet from extract-paper-meta)
        meta_files = sorted(OPENALEX_META_FOLDER.glob('*.parquet'))
        
        start_time = datetime.datetime.now()
        for i, meta_file in enumerate(meta_files):
            if i % 100 == 0:
                estimate_finish_time(logger, start_time, current_progress=i, target=len(meta_files), header=f"{os.getpid()=} {community_id=}")
            try:
                chunk = pd.read_parquet(meta_file)
                if 'openalex_id' not in chunk.columns:
                    continue
                chunk = chunk.set_index('openalex_id')
                chunk.index = chunk.index.astype(PAPERID_TYPE)
                chunk.index.name = 'paper_id'
                # Map extract-paper-meta columns to our names: team_size->teamsize, reference_list_length->reflen
                chunk = chunk.rename(columns={'team_size': 'teamsize', 'reference_list_length': 'reflen'})
                """ chunk =
                                openalex_id  teamsize  reflen  pub_year  citation_count  countries_count  country_hhi  institutions_count  institution_hhi  lv0_concepts_count  lv1_concepts_count  lv2_concepts_count
                    paper_id
                    2955438697   2955438697         7       3      2019              10                1          1.0                   2         0.867347                   3                   2                   3
                    2955443879   2955443879         2      15      2019              10                1          1.0                   1         1.000000                   3                   5                   5
                    2955444476   2955444476         4      60      2020              10                1          1.0                   2         0.625000                   4                   7                   6
                    2955459635   2955459635         1      58      2019              10                1          1.0                   1         1.000000                   6                   6                   5
                    2955463737   2955463737         5       0      1987              10                0         -1.0                   0        -1.000000                   1                   1                   1
                    ...                 ...       ...     ...       ...             ...              ...          ...                 ...              ...                 ...                 ...                 ...
                    2527211341   2527211341         5       4      1984               8                1          1.0                   1         1.000000                   2                   2                   1
                    2527211736   2527211736         2       7      2008               8                1          1.0                   1         1.000000                   3                   4                   3
                    2527213002   2527213002         3       0      2016               8                1          1.0                   1         1.000000                   1                   1                   1
                    2527213012   2527213012         1      19      2016               8                1          1.0                   1         1.000000                   5                   6                   5
                    2527221303   2527221303         6      17      2016               8                1          1.0                   3         0.333333                   2                   5                   5

                    [399687 rows x 12 columns]
                """

            except Exception as e:
                # Skip corrupted files
                continue
            
            common_ids = paper_local_meta.index.intersection(chunk.index)
            if len(common_ids) > 0:
                # Update only the matching rows
                for column in columns:
                    paper_local_meta.loc[common_ids, column] = chunk.loc[common_ids, column].values
            
            # Immediately free this pickle file from memory
            del chunk
            gc.collect()
        
        # Count papers with metadata (both teamsize and reflen are not NaN)
        papers_with_metadata = paper_local_meta[['teamsize', 'reflen']].notna().all(axis=1).sum()
        result['papers_with_metadata'] = int(papers_with_metadata)
        
        # Save output as parquet
        output_file = PAPER_META_FOLDER / f'paper-meta-{community_id:02d}.parquet'
        paper_local_meta.to_parquet(output_file)
        
        result['success'] = True
        
        # Clean up
        del paper_local_meta
        gc.collect()
        
    except Exception as e:
        result['error'] = str(e)
    
    return result


def main():
    """Main processing function with parallel execution."""
    # Parse command line arguments
    parser = argparse.ArgumentParser(description='Prepare community paper metadata')
    parser.add_argument('--cpus', type=int, default=1, help='Number of parallel workers')
    args = parser.parse_args()
    num_workers = args.cpus
    
    # Setup logger
    work_folder = ROOT / 'experiment' / f'{datetime.datetime.today():%Y-%m-%d}-prepare-community-paper-meta'
    work_folder.mkdir(exist_ok=True)
    logger = prepare_logger(
        program_name='prepare-community-paper-meta',
        log_file=work_folder / 'prepare-community-paper-meta.log'
    )
    PAPER_META_FOLDER.mkdir(exist_ok=True)

    logger.info("Merging paper2local mappings with metadata (streaming mode)")
    logger.info(f"ROOT: {ROOT}")
    logger.info(f"PAPER2LOCAL_FOLDER: {PAPER2LOCAL_FOLDER}")
    logger.info(f"OPENALEX_META_FOLDER: {OPENALEX_META_FOLDER}")
    logger.info(f"NUM_COMMUNITIES: {NUM_COMMUNITIES}")
    
    # Count metadata files (YYYY-MM-DD-XXX.parquet from 2026-02-11-extract-paper-meta.py)
    meta_files = sorted(OPENALEX_META_FOLDER.glob('*.parquet'))
    logger.info(f"Found {len(meta_files)} metadata parquet files to scan per community")
    
    # Parallel processing configuration
    logger.info(f"Using {num_workers} parallel workers")
    logger.info("")
    logger.info(f"[Processing] Starting parallel processing of {NUM_COMMUNITIES} communities...")
    
    # Process communities in parallel
    community_ids = list(range(NUM_COMMUNITIES))
    
    start_time = datetime.datetime.now()
    
    with Pool(processes=num_workers) as pool:
        # Use imap_unordered for better progress tracking
        results = list(tqdm(
            pool.imap_unordered(process_community, community_ids),
            total=NUM_COMMUNITIES,
            desc="Communities"
        ))
    
    # Log results
    logger.info("")
    logger.info("=" * 80)
    logger.info("Processing results:")
    
    success_count = 0
    total_papers = 0
    total_with_metadata = 0
    
    # Sort results by community_id for consistent logging
    results.sort(key=lambda x: x['community_id'])
    
    for result in results:
        cid = result['community_id']
        if result['success']:
            success_count += 1
            total_papers += result['total_papers']
            total_with_metadata += result['papers_with_metadata']
            pct = result['papers_with_metadata'] / result['total_papers'] * 100 if result['total_papers'] > 0 else 0
            logger.info(f"Community {cid:02d}: {result['total_papers']:,} papers, "
                       f"{result['papers_with_metadata']:,} with metadata ({pct:.1f}%)")
        else:
            logger.warning(f"Community {cid:02d}: FAILED - {result['error']}")
    
    elapsed = datetime.datetime.now() - start_time
    
    logger.info("")
    logger.info("=" * 80)
    logger.info(f"Processing complete!")
    logger.info(f"Successfully processed: {success_count}/{NUM_COMMUNITIES} communities")
    logger.info(f"Total papers: {total_papers:,}")
    logger.info(f"Total with metadata: {total_with_metadata:,} ({total_with_metadata/total_papers*100:.1f}%)" if total_papers > 0 else "")
    logger.info(f"Elapsed time: {elapsed}")
    logger.info(f"Output files saved to: {PAPER_META_FOLDER}")
    logger.info("=" * 80)


if __name__ == '__main__':
    main()
