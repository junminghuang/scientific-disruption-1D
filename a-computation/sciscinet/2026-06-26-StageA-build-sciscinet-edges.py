#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 2026-06-26-StageA-build-sciscinet-edges.py
"""
Stage 0 + Stage A of the SciSciNet migration (replaces the OpenAlex CSV → paper2local
path of 2025-10-15-build-citation-matrices.py Phase 1).

What this script does, all with DuckDB (no 1000-CSV intermediate):

  Stage 0  doctype audit
      Log the full doctype distribution of sciscinet_papers.parquet so we can confirm
      that reviews/preprints are *distinct* doctypes and that `doctype = 'article'` is
      the right research-article filter.

  Stage A1  article universe
      articles = every paper with doctype = 'article', id stripped of leading 'W' and
      cast to BIGINT (PAPERID_TYPE).

  Stage A2  article-only edge list
      edges = (citer, cited) from sciscinet_paperrefs.parquet where BOTH endpoints are
      articles. Deduplicated with SELECT DISTINCT. `year_diff` is intentionally dropped:
      the disruption window is computed at compute time from pub_year vectors (Stage C/E),
      not baked into the edges. (See project/2026-06-26-window-mask-design.md.)

  Stage A3  paper2local-{dd}.pickle
      Node set = every article that is an endpoint of at least one article→article edge
      (isolated papers are excluded, matching the existing design). For each community
      dd = paper_id % 100, enumerate a zero-based continuous local_id and pickle
      {paper_id: local_id}.

  Stage A4  edges-sharded/citer_comm=ii/cited_comm=jj/*.parquet
      Hierarchical partition (partition by citer_comm, then by cited_comm) to avoid the
      100×100 = 10_000-open-file blow-up. Each shard holds the small (citer, cited) list
      that Stage B turns into a sparse block.

  Finally  community_sizes.json
      Written next to the matrices so Stage B/C/E can read community sizes without a
      manual paste into utils.py. A paste-ready COMMUNITY_SIZES line is also logged.

Run order: this is the first script. Stage B (matrices) and Stage C (paper-meta) both
depend only on its outputs and can then run concurrently.
"""

from utils import *  # ROOT, PAPERID_TYPE, LOCALID_TYPE, NUM_COMMUNITIES, paths, prepare_logger, ...
import argparse
import json
import pickle
import shutil
import duckdb
import pyarrow.parquet as pq
from pathlib import Path


# ------------------------------------------------------------
# SciSciNet output layout (kept under data-intermediate-sciscinet/, consistent with
# utils.CITATION_NETWORK_FOLDER). Defined here rather than utils.py so this script is
# self-contained; hoist to utils.py later if desired.
# ------------------------------------------------------------
SCISCINET_DATA_FOLDER = Path(SCISCINET_DATA_FOLDER)  # from utils.py
EDGES_BY_CITER_FOLDER = ROOT / 'data-intermediate-sciscinet' / 'edges-by-citer'   # transient (Stage A4 pass 1)
EDGES_SHARDED_FOLDER  = ROOT / 'data-intermediate-sciscinet' / 'edges-sharded'    # final (citer_comm=ii/cited_comm=jj)
EDGES_SHARDED_DONE    = ROOT / 'data-intermediate-sciscinet' / 'edges-sharded.done'  # Stage A4 completion marker
NODES_BY_COMM_FOLDER  = ROOT / 'data-intermediate-sciscinet' / 'nodes-by-comm'    # transient (Stage A3)
COMMUNITY_SIZES_FILE  = CITATION_NETWORK_FOLDER / 'community_sizes.json'           # also the Stage A3 completion marker
BUILD_DB_FILE         = ROOT / 'data-intermediate-sciscinet' / 'build-sciscinet-edges.duckdb'  # A1/A2 checkpoint (date-independent, so resume works across days); deleted on success

PAPERS_PARQUET   = SCISCINET_DATA_FOLDER / 'sciscinet_papers.parquet'
PAPERREFS_PARQUET = SCISCINET_DATA_FOLDER / 'sciscinet_paperrefs.parquet'


def connect_duckdb(threads: int, memory_limit: str, temp_folder: Path,
                   db_path: Path | None = None, fresh: bool = False,
                   logger=None) -> duckdb.DuckDBPyConnection:
    """Open a DuckDB connection configured for a heavy out-of-core pass on a compute node.

    Args:
        threads: number of worker threads (usually --cpus).
        memory_limit: e.g. '12GB'. DuckDB spills to temp_folder beyond this.
        temp_folder: spill directory for out-of-core hash joins / sorts.
        db_path: on-disk database file. When given, `CREATE TABLE articles/edges` are
            buffer-pool managed (backed by this file) instead of pinned in RAM, so peak
            memory stays bounded by `memory_limit` and the job fits on a commodity node.
            The db is ALSO the Stage A1/A2 checkpoint: kept across runs so a resumed job
            can skip rebuilding `articles`/`edges` if they are already committed.
        fresh: when True, delete any existing db so the build restarts from A1.
        logger: optional logger for the corrupt-db fallback warning.

    Returns:
        A configured DuckDB connection.
    """
    temp_folder.mkdir(parents=True, exist_ok=True)
    if db_path is not None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        wal = Path(f"{db_path}.wal")
        if fresh:
            for stale in (db_path, wal):
                if stale.exists():
                    stale.unlink()
        try:
            # Reopen an existing db to resume: committed `articles`/`edges` survive a crash
            # (CREATE TABLE AS is atomic; WAL recovery replays the last committed state).
            connection = duckdb.connect(db_path.as_posix())
        except (duckdb.Error, IOError, OSError) as exc:
            # A db left corrupt by a hard crash cannot be reopened; wipe it and rebuild from
            # the parquet source so the job still makes progress (A3/A4 outputs are unaffected).
            if logger is not None:
                logger.warning(f"could not open {db_path} ({exc}); wiping and rebuilding A1/A2 from scratch")
            for stale in (db_path, wal):
                if stale.exists():
                    stale.unlink()
            connection = duckdb.connect(db_path.as_posix())
    else:
        connection = duckdb.connect()
    connection.execute(f"PRAGMA threads={threads};")
    connection.execute(f"PRAGMA memory_limit='{memory_limit}';")
    connection.execute(f"PRAGMA temp_directory='{temp_folder.as_posix()}';")
    connection.execute("PRAGMA preserve_insertion_order=false;")  # cheaper for big writes
    return connection


def table_exists(connection: duckdb.DuckDBPyConnection, table_name: str) -> bool:
    """True if a committed base table with this name exists in the (on-disk) db.

    Used for Stage A1/A2 resume: because `CREATE TABLE AS` is transactional, a table's
    presence means it was fully built (a crash mid-build rolls back, leaving no table).
    """
    return connection.execute(
        "SELECT COUNT(*) FROM information_schema.tables WHERE table_name = ?;",
        [table_name],
    ).fetchone()[0] > 0


def audit_doctypes(connection: duckdb.DuckDBPyConnection, logger) -> None:
    """Stage 0: log the doctype distribution so the 'article' filter can be confirmed."""
    logger.info("Stage 0: doctype audit")
    distribution = connection.execute(f"""
        SELECT doctype, COUNT(*) AS n_works
        FROM read_parquet('{PAPERS_PARQUET.as_posix()}')
        GROUP BY doctype
        ORDER BY n_works DESC;
    """).fetchall()
    for doctype, n_works in distribution:
        logger.info(f"  doctype={doctype!r:20s} n_works={n_works:,}")


def build_articles_and_edges(connection: duckdb.DuckDBPyConnection, logger) -> None:
    """Stage A1+A2: build the `articles` table and the deduplicated article-only `edges` table.

    Both endpoints of every edge must be articles. IDs are stripped of the leading 'W'
    and cast to BIGINT. Isolated papers never appear (they are not edge endpoints).
    """
    if table_exists(connection, 'articles'):
        n_articles = connection.execute("SELECT COUNT(*) FROM articles;").fetchone()[0]
        logger.info(f"Stage A1: resume — `articles` already committed ({n_articles:,}), skipping")
    else:
        logger.info("Stage A1: building article universe (doctype = 'article')")
        connection.execute(f"""
            CREATE TABLE articles AS
            SELECT CAST(regexp_replace(paperid, '^W', '') AS BIGINT) AS paper_id
            FROM read_parquet('{PAPERS_PARQUET.as_posix()}')
            WHERE doctype = 'article';
        """)
        n_articles = connection.execute("SELECT COUNT(*) FROM articles;").fetchone()[0]
        logger.info(f"  articles: {n_articles:,}")

    if table_exists(connection, 'edges'):
        n_edges = connection.execute("SELECT COUNT(*) FROM edges;").fetchone()[0]
        logger.info(f"Stage A2: resume — `edges` already committed ({n_edges:,}), skipping")
        return

    logger.info("Stage A2: building article-only edge list (both endpoints articles)")
    # No global SELECT DISTINCT here: paperrefs is a reference table, so (citer, cited)
    # pairs are already near-unique, and any surviving duplicate lands in exactly one
    # block (citer % NUM_COMMUNITIES, cited % NUM_COMMUNITIES) where Stage B dedups
    # (row, col) before building the sparse matrix. Dropping the ~1e9-row hash-distinct
    # removes the single most memory-expensive operator and turns A2 into a streaming
    # semi-join. The article membership tests are semi-joins (no payload duplication).
    connection.execute(f"""
        CREATE TABLE edges AS
        SELECT e.citer, e.cited
        FROM (
            SELECT CAST(regexp_replace(citing_paperid, '^W', '') AS BIGINT) AS citer,
                   CAST(regexp_replace(cited_paperid , '^W', '') AS BIGINT) AS cited
            FROM read_parquet('{PAPERREFS_PARQUET.as_posix()}')
        ) e
        WHERE e.citer IN (SELECT paper_id FROM articles)
          AND e.cited IN (SELECT paper_id FROM articles);
    """)
    n_edges = connection.execute("SELECT COUNT(*) FROM edges;").fetchone()[0]
    logger.info(f"  article-only edges (pre-dedup; Stage B dedups per block): {n_edges:,}")

    # Flush `edges` (the ~1e9-row table just built in this transaction) to the on-disk db
    # so its blocks leave the buffer pool before Stage A3's node-set distinct runs. On a
    # disk-backed db, base tables live in the file; CHECKPOINT releases the write buffers
    # holding the uncommitted blocks, freeing memory_limit headroom for the next operator.
    connection.execute("CHECKPOINT;")


def build_paper2local(connection: duckdb.DuckDBPyConnection, logger) -> list[int]:
    """Stage A3: write paper2local-{dd}.pickle for every community, return COMMUNITY_SIZES.

    The node set is every article that is an endpoint of some article→article edge.
    Community = paper_id % NUM_COMMUNITIES. local_id is a zero-based continuous index,
    so COMMUNITY_SIZES[dd] == len(paper2local-{dd}) == max(local_id)+1.

    MUST run AFTER shard_edges (Stage A4): nodes are read per-community from the shards,
    not from the global `edges` table. A community dd's nodes are the citers in
    citer_comm=dd shards plus the citeds in cited_comm=dd shards, so each iteration touches
    only ~1/NUM_COMMUNITIES of the edges and the DISTINCT is over ~one community's nodes.
    This replaces the previous single global `citer UNION cited` over all 1.6e9 edges, whose
    1.98e8-key hash (co-resident with the in-memory edges table) caused an OutOfMemory in A3.
    """
    if COMMUNITY_SIZES_FILE.exists():
        with open(COMMUNITY_SIZES_FILE) as sizes_file:
            community_sizes = json.load(sizes_file)
        if len(community_sizes) == NUM_COMMUNITIES:
            logger.info(f"Stage A3: resume — {COMMUNITY_SIZES_FILE.name} present, skipping node enumeration")
            return community_sizes
        logger.warning(f"Stage A3: {COMMUNITY_SIZES_FILE.name} malformed (len={len(community_sizes)}), rebuilding")

    logger.info("Stage A3: enumerating per-community node sets from edges-sharded")
    PAPER2LOCAL_FOLDER.mkdir(parents=True, exist_ok=True)
    community_sizes = [0] * NUM_COMMUNITIES
    for community_id in range(NUM_COMMUNITIES):
        # citers of this community live in citer_comm=dd/cited_comm=*; citeds live in
        # citer_comm=*/cited_comm=dd (scattered across all citer_comm folders). Guard each
        # glob with any(): read_parquet errors on a no-match glob, and a community could in
        # principle have nodes on only one side.
        citer_glob = (EDGES_SHARDED_FOLDER / f'citer_comm={community_id}' / 'cited_comm=*' / '*.parquet').as_posix()
        cited_glob = (EDGES_SHARDED_FOLDER / 'citer_comm=*' / f'cited_comm={community_id}' / '*.parquet').as_posix()
        select_parts = []
        if any(EDGES_SHARDED_FOLDER.glob(f'citer_comm={community_id}/cited_comm=*/*.parquet')):
            select_parts.append(f"SELECT citer AS pid FROM read_parquet('{citer_glob}')")
        if any(EDGES_SHARDED_FOLDER.glob(f'citer_comm=*/cited_comm={community_id}/*.parquet')):
            select_parts.append(f"SELECT cited AS pid FROM read_parquet('{cited_glob}')")
        if select_parts:
            # UNION (not UNION ALL) dedups across both endpoint sources and within each.
            # ORDER BY pid makes local_id assignment deterministic (ascending paper_id),
            # replacing the previous np.sort so reruns reproduce identical paper2local maps.
            node_query = " UNION ".join(select_parts)
            paper_ids = connection.execute(
                f"SELECT pid FROM ({node_query}) ORDER BY pid;").fetchnumpy()['pid']
        else:
            paper_ids = np.empty(0, dtype=PAPERID_TYPE)  # community with no edges (defensive)
        paper2local = {PAPERID_TYPE(paper_id): LOCALID_TYPE(local_id)
                       for local_id, paper_id in enumerate(paper_ids)}
        with open(paper2local_path(community_id), 'wb') as pickle_file:
            pickle.dump(paper2local, pickle_file, protocol=pickle.HIGHEST_PROTOCOL)
        community_sizes[community_id] = len(paper2local)
        logger.info(f"  community {community_id:02d}: {len(paper2local):,} nodes")

    # community_sizes is fully determined by A3 (A4 never changes it). Write it LAST, via a
    # temp file + atomic replace, so its presence is a reliable "A3 done" marker for resume.
    sizes_tmp = COMMUNITY_SIZES_FILE.parent / (COMMUNITY_SIZES_FILE.name + '.tmp')
    with open(sizes_tmp, 'w') as sizes_file:
        json.dump(community_sizes, sizes_file)
    sizes_tmp.replace(COMMUNITY_SIZES_FILE)
    logger.info(f"Stage A3: wrote {COMMUNITY_SIZES_FILE} (A3 completion marker)")
    return community_sizes


def shard_edges(connection: duckdb.DuckDBPyConnection, logger) -> None:
    """Stage A4: write edges-sharded/citer_comm=ii/cited_comm=jj/*.parquet hierarchically.

    Pass 1 partitions edges by citer_comm (100 open files). Pass 2 reads each
    citer_comm=ii subset and partitions it by cited_comm (100 open files). This keeps the
    number of simultaneously-open output files ≤ 100 and avoids a global sort.
    """
    if EDGES_SHARDED_DONE.exists():
        logger.info(f"Stage A4: resume — {EDGES_SHARDED_DONE.name} present, skipping edge sharding")
        return

    logger.info("Stage A4 pass 1: partition edges by citer_comm")
    for transient in (EDGES_BY_CITER_FOLDER, EDGES_SHARDED_FOLDER):
        if transient.exists():
            shutil.rmtree(transient)
    # Pre-create the pass-2 output root. DuckDB's partitioned COPY creates its base output
    # dir non-recursively (only the leaf component), so a COPY into edges-sharded/citer_comm=ii
    # fails with ENOENT ("Failed to create directory ... No such file or directory") unless
    # edges-sharded/ already exists. Pass 1's target (edges-by-citer) sat directly under an
    # existing dir, which is why only pass 2 hit this.
    EDGES_SHARDED_FOLDER.mkdir(parents=True, exist_ok=True)
    connection.execute(f"""
        COPY (
            SELECT citer, cited, citer % {NUM_COMMUNITIES} AS citer_comm
            FROM edges
        ) TO '{EDGES_BY_CITER_FOLDER.as_posix()}'
        (FORMAT parquet, PARTITION_BY (citer_comm), OVERWRITE_OR_IGNORE 1);
    """)

    logger.info("Stage A4 pass 2: partition each citer_comm by cited_comm")
    for citer_comm in range(NUM_COMMUNITIES):
        citer_folder = EDGES_BY_CITER_FOLDER / f'citer_comm={citer_comm}'
        if not citer_folder.exists():
            logger.warning(f"  citer_comm={citer_comm:02d}: no edges, skipping")
            continue
        connection.execute(f"""
            COPY (
                SELECT citer, cited, cited % {NUM_COMMUNITIES} AS cited_comm
                FROM read_parquet('{(citer_folder / "*.parquet").as_posix()}')
            ) TO '{(EDGES_SHARDED_FOLDER / f"citer_comm={citer_comm}").as_posix()}'
            (FORMAT parquet, PARTITION_BY (cited_comm), OVERWRITE_OR_IGNORE 1);
        """)
        logger.info(f"  citer_comm={citer_comm:02d}: sharded")
    # The pass-1 intermediate is no longer needed.
    shutil.rmtree(EDGES_BY_CITER_FOLDER)
    # Mark A4 complete LAST, so a crash mid-sharding leaves no marker and the next run
    # re-shards from scratch (the rmtree above clears any partial output).
    EDGES_SHARDED_DONE.touch()
    logger.info(f"Stage A4: wrote {EDGES_SHARDED_DONE.name} (A4 completion marker)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage 0+A: build SciSciNet article-only edges, paper2local, edges-sharded.")
    parser.add_argument('--cpus', type=int, default=1, help='DuckDB threads.')
    parser.add_argument('--memory-limit', type=str, default='64GB', help="DuckDB memory_limit, e.g. '64GB'.")
    parser.add_argument('--temp-folder', type=Path, default=ROOT / 'data-intermediate-sciscinet' / 'duckdb-tmp',
                        help='DuckDB spill directory for out-of-core joins/sorts.')
    parser.add_argument('--db-path', type=Path, default=None,
                        help="On-disk DuckDB file backing the articles/edges tables (keeps them out of RAM, and "
                             "doubles as the A1/A2 resume checkpoint). Defaults to "
                             "data-intermediate-sciscinet/build-sciscinet-edges.duckdb. Pass '' for an in-memory db.")
    parser.add_argument('--work-folder', type=Path,
                        default=ROOT / f'experiment/{datetime.datetime.today():%Y-%m-%d}-build-sciscinet-edges')
    parser.add_argument('--fresh', action='store_true',
                        help='Discard all existing Stage A outputs and the db, rebuilding from A1. '
                             'Default (no flag) resumes: A1/A2 skip if the db has articles/edges, '
                             'A3 skips if community_sizes.json exists, A4 skips if edges-sharded.done exists.')
    args = parser.parse_args()

    args.work_folder.mkdir(parents=True, exist_ok=True)
    CITATION_NETWORK_FOLDER.mkdir(parents=True, exist_ok=True)
    logger = prepare_logger(program_name='build-sciscinet-edges', log_file=args.work_folder / 'build-sciscinet-edges.log')
    archive_script(script_file=__file__, logger=logger, archive_folder=args.work_folder)

    # Default the on-disk db into data-intermediate-sciscinet/ (date-independent, alongside
    # the A3/A4 markers) so articles/edges spill to disk, not RAM, and an A1/A2 checkpoint
    # survives across resubmits on different days. An explicit '' selects the in-memory db.
    if args.db_path is None:
        db_path = BUILD_DB_FILE
    elif str(args.db_path) == '':
        db_path = None
    else:
        db_path = args.db_path

    # --fresh: wipe the parquet/json outputs so the run restarts from A1 (the db is wiped
    # inside connect_duckdb via fresh=True). Without it, the run RESUMES per sub-stage.
    if args.fresh:
        logger.info("--fresh: removing existing Stage A outputs to force a clean rebuild")
        for stale_file in (COMMUNITY_SIZES_FILE, EDGES_SHARDED_DONE):
            if stale_file.exists():
                stale_file.unlink()
        for stale_folder in (PAPER2LOCAL_FOLDER, EDGES_SHARDED_FOLDER, EDGES_BY_CITER_FOLDER, NODES_BY_COMM_FOLDER):
            if stale_folder.exists():
                shutil.rmtree(stale_folder)

    # Fast path: both completion markers present -> Stage A is fully done. Skip everything
    # (don't even open the db) so an accidental resubmit is a cheap no-op.
    if not args.fresh and COMMUNITY_SIZES_FILE.exists() and EDGES_SHARDED_DONE.exists():
        logger.info("Stage 0+A already complete (community_sizes.json + edges-sharded.done present); "
                    "nothing to do. Use --fresh to rebuild.")
        return

    logger.info(f"SciSciNet data folder: {SCISCINET_DATA_FOLDER}")
    logger.info(f"DuckDB: threads={args.cpus}, memory_limit={args.memory_limit}, "
                f"temp_folder={args.temp_folder}, db_path={db_path or 'in-memory'}")
    connection = connect_duckdb(args.cpus, args.memory_limit, args.temp_folder,
                                db_path=db_path, fresh=args.fresh, logger=logger)

    audit_doctypes(connection, logger)
    build_articles_and_edges(connection, logger)
    # A4 BEFORE A3: build_paper2local now derives each community's node set from the shards
    # (bounded, ~1/NUM of the edges per community) instead of a global UNION over the whole
    # `edges` table, so the shards must exist first.
    shard_edges(connection, logger)
    community_sizes = build_paper2local(connection, logger)  # also writes community_sizes.json (A3 marker)

    logger.info(f"total nodes (excluding isolated): {sum(community_sizes):,}")
    logger.info("Copy the following into utils.py as COMMUNITY_SIZES (optional):")
    logger.info(f"COMMUNITY_SIZES = {community_sizes}")

    connection.close()
    # The on-disk db is a transient scratch backing store; all durable outputs are the
    # parquet shards, pickles, and community_sizes.json. Remove it to reclaim space.
    if db_path is not None:
        for stale in (db_path, Path(f"{db_path}.wal")):
            if stale.exists():
                stale.unlink()
        logger.info(f"removed transient db {db_path}")
    logger.info("Stage 0+A complete.")


if __name__ == '__main__':
    main()
