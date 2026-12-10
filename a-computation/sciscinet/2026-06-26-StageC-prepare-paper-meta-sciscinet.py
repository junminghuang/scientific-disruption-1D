#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 2026-06-26-StageC-prepare-paper-meta-sciscinet.py
"""
Stage C of the SciSciNet migration. Replaces 2026-01-27-prepare-community-paper-meta.py
+ 2026-02-11-extract-paper-meta.py for SciSciNet. Runs concurrently with Stage B.

Two phases:

  Phase 1 (DuckDB, one heavy pass)  →  paper-meta-raw/comm=dd/*.parquet
      Per-article metadata that needs the big SciSciNet tables, partitioned by community
      so Phase 2 reads only its own shard. Columns per article:
        paper_id, pub_year, sciscinet_disruption, is_retracted,
        teamsize           = COUNT(DISTINCT authorid)            (article-restricted)
        domain             = display_name of the top-score LEVEL-0 concept
        field              = display_name of the top-score LEVEL-1 concept
        countries_count, country_hhi, institutions_count, institution_hhi
      HHI uses the existing fractional convention (see 2026-02-11-extract-paper-meta.py):
      authors with no affiliation are dropped; each remaining author's weight (1) is split
      equally across its distinct institutions/countries; HHI = sum(share^2) over the
      paper. Missing values are filled with sentinels (-1 / '') so a paper is never
      dropped merely for lacking HHI or a concept.

  Phase 2 (per-community, parallel)  →  paper-meta/paper-meta-dd.parquet + pub-year/pub-year-dd.npy
      For each community dd:
        - load paper2local-dd (the node set + local ids),
        - join the Phase-1 raw shard,
        - compute network_outdegree (CSR row sums over citer-dd/*) and network_indegree
          (CSC col sums over */*-dd-csc) from the Stage B matrices,
        - reflen          = network_outdegree   (article-only out-degree; locked decision),
          citation_count  = network_indegree    (article-only in-degree),
        - write paper-meta-dd.parquet (index = paper_id; carries local_id),
        - write pub-year-dd.npy: int16, length = community size, arr[local_id] = pub_year,
          sentinel -32768 for any node lacking a year. This is the hot array Stage E loads.

Logged validation hooks (warn, never crash): pub-year length == community size, and a
pub_year[local_id] vs paper-meta cross-check on a sample.
"""

from utils import *  # ROOT, PAPERID_TYPE, LOCALID_TYPE, NUM_COMMUNITIES, paths, prepare_logger, ...
import argparse
import sys
import pickle
import shutil
import duckdb
import numpy as np
import pandas as pd
from pathlib import Path
from multiprocessing import Pool
from scipy.sparse import load_npz

SCISCINET_DATA_FOLDER = Path(SCISCINET_DATA_FOLDER)  # from utils.py
PAPER_META_RAW_FOLDER = ROOT / 'data-intermediate-sciscinet' / 'paper-meta-raw'   # Phase 1 output
PHASE1_DONE_MARKER    = ROOT / 'data-intermediate-sciscinet' / 'paper-meta-raw.done'  # Phase 1 completion marker (resume)
PHASE1_DB_FILE        = ROOT / 'data-intermediate-sciscinet' / 'prepare-paper-meta.duckdb'  # Phase 1 disk-backed scratch db (transient)
PUB_YEAR_FOLDER       = CITATION_NETWORK_FOLDER / 'pub-year'                       # Phase 2 output
PUB_YEAR_SENTINEL     = np.int16(-32768)

PAPERS_PARQUET     = SCISCINET_DATA_FOLDER / 'sciscinet_papers.parquet'
AUTHORS_PAPERID    = SCISCINET_DATA_FOLDER / 'sciscinet_authors_paperid.parquet'
AFFILIATION        = SCISCINET_DATA_FOLDER / 'sciscinet_paper_author_affiliation.parquet'
AFFILIATIONS       = SCISCINET_DATA_FOLDER / 'sciscinet_affiliations.parquet'
PAPERFIELDS        = SCISCINET_DATA_FOLDER / 'sciscinet_paperfields.parquet'
FIELDS             = SCISCINET_DATA_FOLDER / 'sciscinet_fields.parquet'

# Columns written to paper-meta-dd.parquet (index = paper_id).
META_COLUMNS = [
    'local_id', 'teamsize', 'reflen', 'citation_count',
    'network_outdegree', 'network_indegree',
    'pub_year', 'sciscinet_disruption', 'is_retracted',
    'domain', 'field',
    'countries_count', 'country_hhi', 'institutions_count', 'institution_hhi',
]


# ============================================================================
# Phase 1 — DuckDB per-article metadata, partitioned by community
# ============================================================================

def run_phase1(threads: int, memory_limit: str, temp_folder: Path, logger,
               db_path: Path | None = None, max_temp_size: str | None = None) -> None:
    """Compute per-article metadata with DuckDB and write paper-meta-raw/comm=dd/*.parquet.

    db_path: on-disk DuckDB file. When given, the six ~1.98e8-row intermediate tables
        (articles, teamsize, domain, field, institution_hhi, country_hhi) are buffer-pool
        managed (backed by this file) instead of pinned in RAM, so peak memory is bounded
        by `memory_limit` and the heavy aggregations spill to `temp_directory` rather than
        forcing a 110GB allocation. The db is transient and removed when Phase 1 finishes.
    max_temp_size: overrides DuckDB's `max_temp_directory_size`. The default auto-detects the
        free space on the temp drive, which on a networked/symlinked scratch fs can be badly
        underestimated (a 47GiB cap aborted the institution-HHI spill once). Set this to the
        real free space so the heavy DISTINCT/aggregation spills can use the whole disk.
    """
    temp_folder.mkdir(parents=True, exist_ok=True)
    PHASE1_DONE_MARKER.unlink(missing_ok=True)   # clear stale marker before a (re)build
    if PAPER_META_RAW_FOLDER.exists():
        shutil.rmtree(PAPER_META_RAW_FOLDER)

    if db_path is not None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        for stale in (db_path, Path(f"{db_path}.wal")):
            if stale.exists():
                stale.unlink()
        connection = duckdb.connect(db_path.as_posix())
    else:
        connection = duckdb.connect()
    connection.execute(f"PRAGMA threads={threads};")
    connection.execute(f"PRAGMA memory_limit='{memory_limit}';")
    connection.execute(f"PRAGMA temp_directory='{temp_folder.as_posix()}';")
    if max_temp_size:
        connection.execute(f"PRAGMA max_temp_directory_size='{max_temp_size}';")
    connection.execute("PRAGMA preserve_insertion_order=false;")
    logger.info(f"DuckDB: threads={threads}, memory_limit={memory_limit}, "
                f"temp_directory={temp_folder}, max_temp_directory_size={max_temp_size or 'auto'}")

    logger.info("Phase 1: building articles table")
    connection.execute(f"""
        CREATE TABLE articles AS
        SELECT paperid,
               year       AS pub_year,
               disruption AS sciscinet_disruption,
               is_retracted
        FROM read_parquet('{PAPERS_PARQUET.as_posix()}')
        WHERE doctype = 'article';
    """)

    logger.info("Phase 1: team size (COUNT DISTINCT authorid)")
    connection.execute(f"""
        CREATE TABLE teamsize AS
        SELECT ap.paperid, COUNT(DISTINCT ap.authorid) AS teamsize
        FROM read_parquet('{AUTHORS_PAPERID.as_posix()}') ap
        SEMI JOIN articles a ON a.paperid = ap.paperid
        GROUP BY ap.paperid;
    """)

    logger.info("Phase 1: domain (top-score level-0 concept) and field (top-score level-1 concept)")
    # paperfields.fieldid ⋈ fields.fieldid; pick the highest-scoring concept per level per paper.
    for level, table_name, out_col in [(0, 'domain', 'domain'), (1, 'field', 'field')]:
        connection.execute(f"""
            CREATE TABLE {table_name} AS
            SELECT paperid, display_name AS {out_col}
            FROM (
                SELECT pf.paperid, f.display_name,
                       ROW_NUMBER() OVER (
                           PARTITION BY pf.paperid
                           ORDER BY pf.score_openalex DESC, f.display_name
                       ) AS rank_in_paper
                FROM read_parquet('{PAPERFIELDS.as_posix()}') pf
                JOIN read_parquet('{FIELDS.as_posix()}') f
                     ON f.fieldid = pf.fieldid AND f.level = {level}
                SEMI JOIN articles a ON a.paperid = pf.paperid
            )
            WHERE rank_in_paper = 1;
        """)

    logger.info("Phase 1: institution HHI (fractional, article-restricted)")
    # Distinct (paper, author, institution) with a non-empty institution; each author's
    # weight (total 1) is split equally across its m institutions; share = weight / A where
    # A = number of authors with >=1 institution; HHI = sum(share^2).
    connection.execute(f"""
        CREATE TABLE institution_hhi AS
        WITH author_inst AS (
            SELECT DISTINCT paa.paperid, paa.authorid, paa.institutionid
            FROM read_parquet('{AFFILIATION.as_posix()}') paa
            SEMI JOIN articles a ON a.paperid = paa.paperid
            WHERE paa.institutionid IS NOT NULL AND paa.institutionid <> ''
        ),
        author_m AS (
            SELECT paperid, authorid, COUNT(*) AS m FROM author_inst GROUP BY paperid, authorid
        ),
        inst_weight AS (
            SELECT ai.paperid, ai.institutionid, SUM(1.0 / am.m) AS weight
            FROM author_inst ai
            JOIN author_m am ON am.paperid = ai.paperid AND am.authorid = ai.authorid
            GROUP BY ai.paperid, ai.institutionid
        ),
        paper_authors AS (
            SELECT paperid, COUNT(*) AS num_authors FROM author_m GROUP BY paperid
        )
        SELECT iw.paperid,
               COUNT(*) AS institutions_count,
               SUM( (iw.weight / pa.num_authors) * (iw.weight / pa.num_authors) ) AS institution_hhi
        FROM inst_weight iw
        JOIN paper_authors pa ON pa.paperid = iw.paperid
        GROUP BY iw.paperid;
    """)

    logger.info("Phase 1: country HHI (fractional, article-restricted)")
    connection.execute(f"""
        CREATE TABLE country_hhi AS
        WITH author_country AS (
            SELECT DISTINCT paa.paperid, paa.authorid, aff.country_code
            FROM read_parquet('{AFFILIATION.as_posix()}') paa
            JOIN read_parquet('{AFFILIATIONS.as_posix()}') aff ON aff.institution_id = paa.institutionid
            SEMI JOIN articles a ON a.paperid = paa.paperid
            WHERE paa.institutionid IS NOT NULL AND paa.institutionid <> ''
              AND aff.country_code IS NOT NULL AND aff.country_code <> ''
        ),
        author_m AS (
            SELECT paperid, authorid, COUNT(*) AS m FROM author_country GROUP BY paperid, authorid
        ),
        country_weight AS (
            SELECT ac.paperid, ac.country_code, SUM(1.0 / am.m) AS weight
            FROM author_country ac
            JOIN author_m am ON am.paperid = ac.paperid AND am.authorid = ac.authorid
            GROUP BY ac.paperid, ac.country_code
        ),
        paper_authors AS (
            SELECT paperid, COUNT(*) AS num_authors FROM author_m GROUP BY paperid
        )
        SELECT cw.paperid,
               COUNT(*) AS countries_count,
               SUM( (cw.weight / pa.num_authors) * (cw.weight / pa.num_authors) ) AS country_hhi
        FROM country_weight cw
        JOIN paper_authors pa ON pa.paperid = cw.paperid
        GROUP BY cw.paperid;
    """)

    # Flush the six intermediate tables to the on-disk db so their blocks leave the buffer
    # pool before the six-way LEFT JOIN below builds its hash tables (frees memory_limit).
    connection.execute("CHECKPOINT;")

    logger.info(f"Phase 1: assembling and writing partitioned raw meta → {PAPER_META_RAW_FOLDER}")
    # LEFT JOINs keep every article; sentinels fill the gaps so no paper is lost downstream.
    connection.execute(f"""
        COPY (
            SELECT
                CAST(regexp_replace(a.paperid, '^W', '') AS BIGINT)        AS paper_id,
                CAST(a.pub_year AS INTEGER)                                AS pub_year,
                a.sciscinet_disruption                                     AS sciscinet_disruption,
                a.is_retracted                                             AS is_retracted,
                COALESCE(t.teamsize, -1)                                   AS teamsize,
                COALESCE(d.domain, '')                                     AS domain,
                COALESCE(fl.field, '')                                     AS field,
                COALESCE(ch.countries_count, 0)                            AS countries_count,
                COALESCE(ch.country_hhi, -1.0)                             AS country_hhi,
                COALESCE(ih.institutions_count, 0)                         AS institutions_count,
                COALESCE(ih.institution_hhi, -1.0)                         AS institution_hhi,
                CAST(regexp_replace(a.paperid, '^W', '') AS BIGINT) % {NUM_COMMUNITIES} AS comm
            FROM articles a
            LEFT JOIN teamsize        t  ON t.paperid  = a.paperid
            LEFT JOIN domain          d  ON d.paperid  = a.paperid
            LEFT JOIN field           fl ON fl.paperid = a.paperid
            LEFT JOIN country_hhi     ch ON ch.paperid = a.paperid
            LEFT JOIN institution_hhi ih ON ih.paperid = a.paperid
        ) TO '{PAPER_META_RAW_FOLDER.as_posix()}'
        (FORMAT parquet, PARTITION_BY (comm), OVERWRITE_OR_IGNORE 1);
    """)
    connection.close()
    # The on-disk db is a transient scratch backing store; the durable output is the
    # partitioned paper-meta-raw parquet. Remove it to reclaim space.
    if db_path is not None:
        for stale in (db_path, Path(f"{db_path}.wal")):
            if stale.exists():
                stale.unlink()
        logger.info(f"removed transient db {db_path}")
    # Mark Phase 1 complete LAST (after the partitioned COPY committed), so a resume can skip
    # the whole DuckDB pass. A crash mid-Phase-1 leaves no marker → next run rebuilds it.
    PHASE1_DONE_MARKER.touch()
    logger.info("Phase 1 complete.")


# ============================================================================
# Phase 2 — per-community assembly (paper-meta parquet + pub-year npy)
# ============================================================================

def assert_stage_b_complete(logger) -> None:
    """Abort Phase 2 unless ALL Stage B matrix blocks exist.

    network_degrees() tolerates a missing shard (`if shard.exists()`), so running Stage C
    before Stage B finishes silently UNDERCOUNTS network_outdegree/indegree — i.e. wrong
    reflen/citation_count, the locked binning variables. We check the csc format because
    Stage B writes csr→T-csc→csc, so a present csc implies that block's csr and T-csc too.
    """
    missing = 0
    examples = []
    for citer_community_id in range(NUM_COMMUNITIES):
        for cited_community_id in range(NUM_COMMUNITIES):
            if not citation_matrix_shard_path(citer_community_id, cited_community_id, 'csc').exists():
                missing += 1
                if len(examples) < 5:
                    examples.append((citer_community_id, cited_community_id))
    if missing:
        logger.error(f"Stage B INCOMPLETE: {missing}/{NUM_COMMUNITIES ** 2} matrix blocks missing "
                     f"(e.g. {examples}). network degrees (reflen/citation_count) would be undercounted. "
                     f"Wait for Stage B to finish, then DELETE paper-meta-*.parquet / pub-year-*.npy and rerun Stage C.")
        sys.exit(1)
    logger.info(f"Stage B complete: all {NUM_COMMUNITIES ** 2} matrix blocks present.")


def network_degrees(community_id: int, num_nodes: int) -> tuple[np.ndarray, np.ndarray]:
    """Return (network_outdegree, network_indegree) arrays of length num_nodes, indexed by local_id.

    Out-degree: CSR row sums over citer-{dd}/citation-{dd}-{j}-csr.npz for j=0..99.
    In-degree:  CSC col sums over citer-{k}/citation-{k}-{dd}-csc.npz for k=0..99.
    """
    network_outdegree = np.zeros(num_nodes, dtype=np.int32)
    for cited_community_id in range(NUM_COMMUNITIES):
        shard = citation_matrix_shard_path(community_id, cited_community_id, 'csr')
        if shard.exists():
            matrix = load_npz(shard)
            network_outdegree += np.asarray(matrix.sum(axis=1)).ravel().astype(np.int32)
            del matrix
    network_indegree = np.zeros(num_nodes, dtype=np.int32)
    for citer_community_id in range(NUM_COMMUNITIES):
        shard = citation_matrix_shard_path(citer_community_id, community_id, 'csc')
        if shard.exists():
            matrix = load_npz(shard)
            network_indegree += np.asarray(matrix.sum(axis=0)).ravel().astype(np.int32)
            del matrix
    return network_outdegree, network_indegree


def process_community(community_id: int) -> dict:
    """Assemble paper-meta-dd.parquet and pub-year-dd.npy for one community."""
    logger = logging.getLogger('prepare-paper-meta-sciscinet')
    result = {'community_id': community_id, 'success': False, 'num_papers': 0, 'error': None, 'skipped': False}
    meta_out = PAPER_META_FOLDER / f'paper-meta-{community_id:02d}.parquet'
    pub_year_out = PUB_YEAR_FOLDER / f'pub-year-{community_id:02d}.npy'
    try:
        # Resume: both outputs present ⟹ this community finished on a prior run. Both are
        # written atomically (tmp + rename) below, so existence implies a complete file and
        # the skip is safe even if a previous job was killed mid-community.
        if meta_out.exists() and pub_year_out.exists():
            result['num_papers'] = int(np.load(pub_year_out, mmap_mode='r').shape[0])
            result['success'] = True
            result['skipped'] = True
            return result

        with open(paper2local_path(community_id), 'rb') as pickle_file:
            paper2local = pickle.load(pickle_file)        # {paper_id: local_id}
        num_nodes = len(paper2local)
        result['num_papers'] = num_nodes

        # Base frame: index = paper_id, column local_id (every node, in local-id order).
        meta = pd.Series(paper2local, dtype=LOCALID_TYPE).to_frame(name='local_id')
        meta.index = meta.index.astype(PAPERID_TYPE)
        meta.index.name = 'paper_id'

        # Join Phase-1 raw metadata for this community.
        raw_folder = PAPER_META_RAW_FOLDER / f'comm={community_id}'
        raw = pd.read_parquet(raw_folder).set_index('paper_id')
        raw.index = raw.index.astype(PAPERID_TYPE)
        for column in ['teamsize', 'pub_year', 'sciscinet_disruption', 'is_retracted',
                       'domain', 'field', 'countries_count', 'country_hhi',
                       'institutions_count', 'institution_hhi']:
            meta[column] = raw[column].reindex(meta.index)
        del raw

        # Network degrees from the Stage B matrices, mapped to each paper via local_id.
        network_outdegree, network_indegree = network_degrees(community_id, num_nodes)
        local_ids = meta['local_id'].to_numpy()
        meta['network_outdegree'] = network_outdegree[local_ids]
        meta['network_indegree'] = network_indegree[local_ids]
        # Locked decision: reflen / citation_count ARE the article-only network degrees.
        meta['reflen'] = meta['network_outdegree']
        meta['citation_count'] = meta['network_indegree']

        # pub-year npy: int16, length = community size, indexed by local_id, sentinel where missing.
        pub_year_array = np.full(num_nodes, PUB_YEAR_SENTINEL, dtype=np.int16)
        has_year = meta['pub_year'].notna().to_numpy()
        pub_year_array[local_ids[has_year]] = meta['pub_year'].to_numpy()[has_year].astype(np.int16)

        # Fill remaining sentinels and cast for storage.
        meta['teamsize'] = meta['teamsize'].fillna(-1).astype(np.int32)
        meta['pub_year'] = meta['pub_year'].fillna(-1).astype(np.int32)
        meta['countries_count'] = meta['countries_count'].fillna(0).astype(np.int32)
        meta['institutions_count'] = meta['institutions_count'].fillna(0).astype(np.int32)
        meta['country_hhi'] = meta['country_hhi'].fillna(-1.0).astype(np.float32)
        meta['institution_hhi'] = meta['institution_hhi'].fillna(-1.0).astype(np.float32)
        meta['domain'] = meta['domain'].fillna('').astype('category')
        meta['field'] = meta['field'].fillna('').astype('category')

        PAPER_META_FOLDER.mkdir(parents=True, exist_ok=True)
        PUB_YEAR_FOLDER.mkdir(parents=True, exist_ok=True)
        # Atomic writes: a tmp file + rename, so a half-written output from a killed job is
        # never mistaken for complete by the resume check above.
        meta_tmp = meta_out.with_suffix('.parquet.tmp')
        meta[META_COLUMNS].to_parquet(meta_tmp)
        meta_tmp.replace(meta_out)
        pub_year_tmp = pub_year_out.with_suffix('.tmp.npy')   # keep .npy so np.save adds no suffix
        with open(pub_year_tmp, 'wb') as pub_year_file:
            np.save(pub_year_file, pub_year_array)
        pub_year_tmp.replace(pub_year_out)

        # Validation hooks (warn only).
        if len(pub_year_array) != num_nodes:
            logger.warning(f"community {community_id:02d}: pub-year length {len(pub_year_array)} != {num_nodes}")
        result['success'] = True
    except Exception as error:
        result['error'] = str(error)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage C: SciSciNet per-community paper-meta + pub-year arrays.")
    parser.add_argument('--cpus', type=int, default=1, help='Phase 2 parallel workers (and Phase 1 DuckDB threads).')
    parser.add_argument('--memory-limit', type=str, default='64GB', help="Phase 1 DuckDB memory_limit.")
    parser.add_argument('--temp-folder', type=Path, default=ROOT / 'data-intermediate-sciscinet' / 'duckdb-tmp',
                        help='DuckDB spill directory. Put it on a filesystem with plenty of free space; '
                             'the institution/country-HHI aggregations spill tens of GB.')
    parser.add_argument('--max-temp-size', type=str, default=None,
                        help="DuckDB max_temp_directory_size, e.g. '400GB'. Default (None) lets DuckDB "
                             "auto-detect free space, which under-reports on networked/symlinked scratch "
                             "(a 47GiB cap aborted the HHI spill once). Set to the real free space.")
    parser.add_argument('--skip-phase1', action='store_true', help='Reuse existing paper-meta-raw and run only Phase 2.')
    parser.add_argument('--work-folder', type=Path,
                        default=ROOT / f'experiment/{datetime.datetime.today():%Y-%m-%d}-prepare-paper-meta-sciscinet')
    args = parser.parse_args()

    args.work_folder.mkdir(parents=True, exist_ok=True)
    logger = prepare_logger(program_name='prepare-paper-meta-sciscinet',
                            log_file=args.work_folder / 'prepare-paper-meta-sciscinet.log')
    archive_script(script_file=__file__, logger=logger, archive_folder=args.work_folder)

    if (args.skip_phase1 or PHASE1_DONE_MARKER.exists()) and PAPER_META_RAW_FOLDER.exists():
        logger.info("Skipping Phase 1 (paper-meta-raw already complete; resume).")
    else:
        run_phase1(args.cpus, args.memory_limit, args.temp_folder, logger,
                   db_path=PHASE1_DB_FILE, max_temp_size=args.max_temp_size)

    # Gate: Phase 2 reads the Stage B matrices for network degrees. Fail loudly if B is
    # incomplete rather than silently undercounting reflen/citation_count.
    assert_stage_b_complete(logger)

    logger.info(f"Phase 2: assembling {NUM_COMMUNITIES} communities with {args.cpus} workers")
    with Pool(processes=args.cpus) as pool:
        results = pool.map(process_community, range(NUM_COMMUNITIES))

    total = 0
    skipped = 0
    failed = []
    for result in sorted(results, key=lambda r: r['community_id']):
        if result['success']:
            total += result['num_papers']
            tag = " (skipped, already done)" if result.get('skipped') else ""
            if result.get('skipped'):
                skipped += 1
            logger.info(f"community {result['community_id']:02d}: {result['num_papers']:,} papers{tag}")
        else:
            failed.append(result['community_id'])
            logger.error(f"community {result['community_id']:02d}: FAILED - {result['error']}")
    if skipped:
        logger.info(f"Phase 2: {skipped}/{NUM_COMMUNITIES} communities skipped (resumed from prior run)")

    # Fail loudly and nonzero if ANY community is missing — otherwise downstream stages would
    # silently run on incomplete paper-meta / pub-year (e.g. if Stage B matrices were incomplete).
    if failed:
        logger.error(f"Stage C INCOMPLETE: {len(failed)}/{NUM_COMMUNITIES} communities failed: {failed}")
        sys.exit(1)
    logger.info(f"Stage C complete. All {NUM_COMMUNITIES} communities done. Total papers: {total:,}")


if __name__ == '__main__':
    main()
