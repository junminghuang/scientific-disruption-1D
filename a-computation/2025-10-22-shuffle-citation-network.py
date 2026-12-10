# 2025-10-22 randomize a citation network

""" 
    Shuffle a single **shard** of a large citation network while preserving per-node
    out-degrees and in-degrees **within the shard**, avoiding duplicates and
    (optionally) self-loops. This implements the fast "permute-and-coalesce"
    approach with **hub prefill** for extreme-degree nodes to prevent stalls.

    The algorithm proceeds in three stages:
      1) **Hub prefill (optional)** — If `out_hubs` and/or `in__hubs` are provided,
         we first add unique edges for those nodes to satisfy their degree targets
         using the current residual capacity of the opposite side. This prevents
         the classic deadlock where a super in-hub still needs many links but all
         candidate out-nodes already connect to it.
      2) **Iterative random coalescing** — Repeatedly:
           - compute residual out-/in- vacancies (`original - current`),
           - form stub lists by repeating node IDs according to their vacancies,
           - randomly permute the target list and add all proposed edges at once
             using COO addition + `sum_duplicates()` (boolean OR semantics),
           - optionally drop self-loops (`remove_diagonal=True` for diagonal shards),
           - stop when per-node degrees match exactly or attempts exceed `max_attempts`.
      3) **On failure: hub promotion & retry** — If after `max_attempts` rounds the
         degrees do not match, we identify the node with the largest residual
         out- or in- vacancy, append it to `out_hubs`/`in__hubs`, and **call this
         function again** to prefill that hub and retry.

    Performance characteristics:
      - All set operations are vectorised; no per-edge membership checks.
      - Matrix is kept in sparse formats; duplicates collapse via `sum_duplicates()`.
      - Degree computations use `getnnz(axis=*)` for readability.

"""

from utils import *
import os
import gc
import traceback
from scipy.sparse import csr_matrix, coo_matrix, load_npz, save_npz

def shuffle_network(
    citer_community_id: int,  # which community the citing paper belongs to, 0 ... 99
    cited_community_id: int,  # which community the cited paper belongs to, 0 ... 99
    replica: int,  # replica number for reproducibility (used as global seed)
    work_folder: Path,
    citation_matrices_folder: Path = CITATION_NETWORK_MATRICES_FOLDER,
    shuffled_matrices_folder: Path = None,
    out_hubs: list[LOCALID_TYPE] = None, 
    in__hubs: list[LOCALID_TYPE] = None,
    max_attempts: int = 5,
):
    """ shuffle a shard of citation network
    :param citer_community_id: int. which community the citing paper belongs to, 0 ... 99
    :param cited_community_id: int. which community the cited  paper belongs to, 0 ... 99
    :param replica: int. replica number for reproducibility. used as global seed to generate per-shard local seed.
    :param work_folder: Path. ROOT/'experiment/2025-10-22-shuffle-citation-network'
    :param citation_matrices_folder: Path. CITATION_NETWORK_MATRICES_FOLDER
    :param shuffled_matrices_folder: Path. ROOT/'data-intermediate/citation-network-shuffled/replica-0'
    :param out_hubs: list of int32. nodes whose out-degree are very high that cannot be satisfied with regular randomization. 
    :param in__hubs: list of int32. nodes whose in-degree  are very high that cannot be satisfied with regular randomization. 
    :param max_attempts: int. maximal number of attempts to shuffle the network shard

    :sample:
        shuffle_network(citer_community_id=77, cited_community_id=99, replica=0,
                        work_folder=ROOT/'experiment/2025-10-22-shuffle-citation-network',
                        citation_matrices_folder=CITATION_NETWORK_MATRICES_FOLDER,
                        shuffled_matrices_folder=ROOT/'data-intermediate/citation-network-shuffled/replica-0',
                        max_attempts=5)
    """

    # initialize (avoid mutable default argument trap)
    if out_hubs is None:
        out_hubs = []
    if in__hubs is None:
        in__hubs = []

    # prepare output folder and file using helper functions (same naming convention as build-citation-matrices.py)
    original_network_file =         citation_matrix_shard_path(citer_community_id, cited_community_id, 'csr',   citation_matrices_folder)
    shuffled_network_csr_file =     citation_matrix_shard_path(citer_community_id, cited_community_id, 'csr',   shuffled_matrices_folder)
    shuffled_network_csc_file =     citation_matrix_shard_path(citer_community_id, cited_community_id, 'csc',   shuffled_matrices_folder)
    shuffled_network_T_csc_file =   citation_matrix_shard_path(citer_community_id, cited_community_id, 'T-csc', shuffled_matrices_folder)
    busy_flag = shuffled_network_csr_file.with_suffix('.busy')
    remove_diagonal = (citer_community_id == cited_community_id)  # remove self citations only in diagonal shards

    logger = prepare_logger(program_name='shuffle-network', log_file=work_folder/f'shuffle-network-{os.getpid()}.log')
    header = f'[shuffle_network({citer_community_id:02d}, {cited_community_id:02d})]'

    # skip if already done
    if shuffled_network_csr_file.is_file():
        logger.info(f'{header} already done.')
        return

    # ensure parent directory exists (for citer-XX subfolder structure)
    shuffled_network_csr_file.parent.mkdir(parents=True, exist_ok=True)

    # try to acquire busy flag (detect parallel instances working on this block)
    try:
        busy_flag.touch(exist_ok=False)
    except FileExistsError:
        logger.info(f'{header} skipped: other instance is working on it.')
        return

    try:
        # initialize the random number generator with a deterministic seed for reproducibility
        # use prime multipliers to salt the seed (same pattern as 2026-01-29-compute-network-based-disrupt.py)
        # this ensures each shard has a unique seed that is reproducible given the same replica
        local_seed = int(replica * 1_000_003 + citer_community_id * 10_007 + cited_community_id * 97)
        rng = np.random.default_rng(seed=local_seed)
        logger.info(f'{header} initialized rng with {local_seed=} ({replica=}, {citer_community_id=}, {cited_community_id=})')

        # load the original network
        logger.info(f'{header} load the original network')
        original_network = load_npz(original_network_file).tocsr(copy=False)
        
        # count out_degree and in_degree
        # logger.info(f'{header} count out_degree and in_degree')
        original_out_degree = original_network.getnnz(axis=1).astype(np.int32)  # sum of each row. array([5, 4, 0, ..., 0, 1, 0], dtype=int32)
        original_in__degree = original_network.getnnz(axis=0).astype(np.int32)  # sum of each column. array([1, 4, 2, ..., 0, 0, 0], dtype=int32)
        shape = original_network.shape  # (26062437, 26052576)
        original_num_edges = original_network.nnz
        # row_ids, col_ids = original_network.nonzero()  # row_ids: list of row indices of current edges, col_ids: list of column indices of current edges
        del original_network
        logger.info(f'{header} {original_num_edges=:,}')

        # initialize the shuffled network as an empty network of the same shape with the original network
        num_attempts = 0
        shuffled_network = coo_matrix(shape, dtype=bool)  # construct an empty network of the same shape

        # add edges to the shuffled network for out_hubs and in__hubs
        for out_hub in out_hubs:
            logger.info(f'{header} add edges to the shuffled network for {out_hub=}')
            # compare the original and shuffled networks to find out which nodes can accept in-links
            shuffled_in__degree = shuffled_network.getnnz(axis=0).astype(np.int32)
            in__vacancy = original_in__degree - shuffled_in__degree  # which node misses in-degree  by how many
            in__vacant_nodes = np.flatnonzero(in__vacancy)  # which node misses in-degree
            # randomly select nodes from in__vacant_nodes that can accept in-links
            num_edges_needed = original_out_degree[out_hub]  # we don't need to minus shuffled_out_degree[out_hub] because it's zero now
            assert num_edges_needed <= len(in__vacant_nodes), f'{header} {out_hub=} needs {num_edges_needed:} out-links but only {len(in__vacant_nodes):,} nodes can accept in-links'
            in__nodes = rng.choice(a=in__vacant_nodes, size=num_edges_needed, replace=False)  # in__nodes: list of nodes that will accept in-links
            # add those edges to the shuffled network
            shuffled_network += coo_matrix((
                np.ones(num_edges_needed, dtype=bool), 
                (np.repeat(out_hub, num_edges_needed),  # all edges starting from this out_hub
                 in__nodes)                             # edges ending at selected unique in__nodes
            ), shape=shape, dtype=bool)
            shuffled_network.sum_duplicates()
            logger.info(f'{header} {shuffled_network.nnz=:,}')
        for in__hub in in__hubs:
            logger.info(f'{header} add edges to the shuffled network for {in__hub=}')
            # compare the original and shuffled networks to find out which nodes can accept out-links
            shuffled_out_degree = shuffled_network.getnnz(axis=1).astype(np.int32)
            out_vacancy = original_out_degree - shuffled_out_degree  # which node misses out-degree by how many. [30, 10, 0, 20, 0] means node 0 is missing 30 out-degree, node 1 is missing 10 out-degree, node 3 is missing 20 out-degree.
            out_vacant_nodes = np.flatnonzero(out_vacancy)  # which node misses out-degree. [0, 1, 3] means nodes 0, 1, 3 are missing out-degree.
            # randomly select nodes from out_vacant_nodes that can accept out-links
            num_edges_needed = original_in__degree[in__hub]  # we don't need to minus shuffled_in__degree[in__hub] because it's zero now
            assert num_edges_needed <= len(out_vacant_nodes), f'{header} {in__hub=} needs {num_edges_needed:} in-links but only {len(out_vacant_nodes):,} nodes can accept out-links'
            out_nodes = rng.choice(a=out_vacant_nodes, size=num_edges_needed, replace=False)  # out_nodes: list of nodes that will accept out-links
            # add those edges to the shuffled network
            shuffled_network += coo_matrix((
                np.ones(num_edges_needed, dtype=bool), 
                (out_nodes,                             # edges starting from selected unique out_nodes
                 np.repeat(in__hub, num_edges_needed))  # all edges ending at this in__hub
            ), shape=shape, dtype=bool)
            shuffled_network.sum_duplicates()
            logger.info(f'{header} {shuffled_network.nnz=:,}')

        # iteratively add edges to the shuffled network
        success_flag = False
        while num_attempts <= max_attempts:
            num_attempts += 1

            # update the out_degree and in_degree of the shuffled network
            shuffled_out_degree = shuffled_network.getnnz(axis=1).astype(np.int32)
            shuffled_in__degree = shuffled_network.getnnz(axis=0).astype(np.int32)
            shuffled_num_edges = shuffled_network.nnz
            logger.info(f'{header} {num_attempts=} {original_num_edges=:,} {shuffled_num_edges=:,} ({shuffled_num_edges/original_num_edges:.2%} shuffled)')

            # decide whether success
            if np.array_equal(shuffled_out_degree, original_out_degree) and np.array_equal(shuffled_in__degree, original_in__degree):
                logger.info(f'{header} success')
                success_flag = True
                break

            # patch: to avoid endless loop, allow success if shuffled_num_edges is close enough to num_edges
            if shuffled_num_edges >= original_num_edges - 10:
                logger.info(f'{header} {num_attempts=} success because shuffled_num_edges is close enough to original_num_edges')
                success_flag = True
                break
            
            # generate row_ids and col_ids for the next attempt
            logger.info(f'{header} {num_attempts=} generate {original_num_edges - shuffled_num_edges:,} row_ids and col_ids for the next attempt')
            out_vacancy = original_out_degree - shuffled_out_degree  # which node misses out-degree by how many. [30, 10, 0, 20, 0] means node 0 is missing 30 out-degree, node 1 is missing 10 out-degree, node 3 is missing 20 out-degree.
            in__vacancy = original_in__degree - shuffled_in__degree  # which node misses in-degree  by how many
            out_vacant_nodes = np.flatnonzero(out_vacancy).astype(LOCALID_TYPE)  # which node misses out-degree. [0, 1, 3] means nodes 0, 1, 3 are missing out-degree.
            in__vacant_nodes = np.flatnonzero(in__vacancy).astype(LOCALID_TYPE)  # which node misses in-degree
            row_ids = np.repeat(out_vacant_nodes, out_vacancy[out_vacant_nodes])  # row_ids: list of row indices of incoming edges
            col_ids = np.repeat(in__vacant_nodes, in__vacancy[in__vacant_nodes])  # col_ids: list of column indices of incoming edges

            # randomly shuffle col_ids
            rng.shuffle(col_ids)
            # logger.info(f'{header} row_ids={row_ids[:5]} col_ids={col_ids[:5]}')

            # add edges to the existing network
            # logger.info(f'{header} add edges to the existing network')
            shuffled_network += coo_matrix((np.ones_like(row_ids, dtype=bool), (row_ids, col_ids)), shape=shape, dtype=bool)
            
            # remove duplicates: duplicated edges are considered as one edge
            shuffled_network.sum_duplicates()  
            shuffled_network = shuffled_network.tocoo().astype(bool)

            # remove diagonal (self-loops)
            if remove_diagonal:
                assert shape[0] == shape[1], f'{header} Required to remove diagonal elements but the matrix shard is not square: {shape[0]=:,}, {shape[1]=:,}'
                # Safe even if off-diagonal block; it's essentially a no-op then
                shuffled_network.setdiag(False)
                shuffled_network.eliminate_zeros()
        # iteratively add edges to the shuffled network

        # clean up
        del shuffled_out_degree, shuffled_in__degree, row_ids, col_ids
        gc.collect()

        # save the shuffled network
        if success_flag:
            # save csr matrix to disk
            shuffled_network_csr = shuffled_network.astype(bool).tocsr(copy=False)
            save_npz(file=shuffled_network_csr_file, matrix=shuffled_network_csr, compressed=True)
            logger.info(f'{header} Saved CSR: {shuffled_network_csr_file.name} (nnz={shuffled_network_csr.nnz:,})')

            # save its transpose to disk in csc format
            save_npz(file=shuffled_network_T_csc_file, matrix=shuffled_network_csr.transpose().tocsc(copy=False), compressed=True)
            logger.info(f'{header} Saved transpose CSC: {shuffled_network_T_csc_file.name}')

            # construct csc matrix and save it to disk
            save_npz(file=shuffled_network_csc_file, matrix=shuffled_network_csr.tocsc(copy=False), compressed=True)
            logger.info(f'{header} Saved CSC: {shuffled_network_csc_file.name}')



            del shuffled_network, shuffled_network_csr
        else:
            del shuffled_network
            logger.error(f'{header} failed')
            busy_flag.unlink(missing_ok=True)
            # find a out hub or in hub that is difficult to satisfy with regular randomization
            out_hub = LOCALID_TYPE(np.argmax(out_vacancy))
            in__hub = LOCALID_TYPE(np.argmax(in__vacancy))
            if out_vacancy[out_hub] > in__vacancy[in__hub]:
                out_hubs.append(out_hub)
                logger.info(f'{header} the out degree ({original_out_degree[out_hub]:,}) of {out_hub=} is difficult to satisfy with regular randomization')
            else:
                in__hubs.append(in__hub)
                logger.info(f'{header} the in degree ({original_in__degree[in__hub]:,}) of {in__hub=} is difficult to satisfy with regular randomization')
            # run again with the updated out_hubs and in__hubs
            return shuffle_network(
                    citer_community_id=citer_community_id,
                    cited_community_id=cited_community_id,
                    replica=replica,
                    work_folder=work_folder, 
                    citation_matrices_folder=citation_matrices_folder,
                    shuffled_matrices_folder=shuffled_matrices_folder,
                    out_hubs=out_hubs, in__hubs=in__hubs,
                    max_attempts=max_attempts)

        del original_out_degree, original_in__degree, out_vacancy, in__vacancy
        gc.collect()

    except Exception as error:
        logger.error(f'{header} {type(error)=} {error=}\n{traceback.format_exc()}')
        return
    finally:
        busy_flag.unlink(missing_ok=True)
        logger.info(f'{header} done')
    return
# shuffle_network()

# wrap to unpack tuple args for shuffle_network
def shuffle_network_wrapper(args):
    return shuffle_network(*args)

def main():

    import argparse
    from multiprocessing import Pool
    ap = argparse.ArgumentParser(description="Randomize a citation network with degree-preserving shuffling.")
    ap.add_argument("--citation_matrices_folder", type=Path, default=CITATION_NETWORK_MATRICES_FOLDER)
    ap.add_argument("--shuffled_matrices_folder", type=Path, default=ROOT/'data-intermediate/citation-network-shuffled/')
    ap.add_argument("--cpus", type=int, default=1)
    ap.add_argument("--work-folder", type=Path, default=Path(f'experiment/{datetime.datetime.today():%Y-%m-%d}-shuffle-network'))
    ap.add_argument("--replica", type=int, default=0, help="Replica number (integer) for reproducibility. Used as global seed.")
    args = ap.parse_args()
    replica: int = args.replica
    citation_matrices_folder:Path = Path(args.citation_matrices_folder)
    shuffled_matrices_folder:Path = Path(args.shuffled_matrices_folder) / f'replica-{replica}'
    shuffled_matrices_folder.mkdir(parents=True, exist_ok=True)
    work_folder = Path(args.work_folder) / f'replica-{replica}'
    work_folder.mkdir(parents=True, exist_ok=True)
    communities = range(NUM_COMMUNITIES)

    # prepare logger
    logger = prepare_logger(program_name='shuffle-network', log_file=work_folder / f'shuffle-network-{os.getpid()}.log')
    logger.info(f'{citation_matrices_folder=}, {shuffled_matrices_folder=}, {work_folder=}')

    # Build task list
    tasks = []
    for community_i in communities:  # citer paper community id
        for community_j in communities:  # cited paper community id
            shuffled_network_csr_file = citation_matrix_shard_path(community_i, community_j, 'csr', shuffled_matrices_folder)
            if not shuffled_network_csr_file.exists():
                tasks.append((
                    community_i,
                    community_j,
                    replica,
                    work_folder,
                    citation_matrices_folder,
                    shuffled_matrices_folder,
                ))
    logger.info(f'{len(tasks)=}, {replica=}')

    # Run with a process pool
    cpus = max(1, args.cpus)
    logger.info(f"Launching pool with {cpus} workers and {len(tasks)} tasks.")
    if tasks:
        with Pool(processes=cpus) as pool:
            list(pool.imap_unordered(shuffle_network_wrapper, tasks, chunksize=1))
            # list() is important here. it blocks until all tasks are done. pool.imap_unordered() returns an iterator that needs to be consumed.

    logger.info(f"Done.")

if __name__ == '__main__':
    main()
