# 2026-02-11-extract-paper-meta.py
# Extract paper metadata from OpenAlex: pubyear, lv0/lv1/lv2 concept counts,
# country/institution HHI (fractional), plus mag_id, authors_count, reference_list_length,
# and primary_topic domain/field display_name.
# Input: updated_date=YYYY-MM-DD/part_XXX.gz; output: YYYY-MM-DD-XXX.csv and YYYY-MM-DD-XXX.parquet per file.

""" works file format (each line): see 2024-09-26-extract-ref-list.py lines 15-303.
    Concepts: level 0/1/2/3 -> lv0_concepts_count, lv1_concepts_count, lv2_concepts_count.
    Authorships: countries[], institutions[].id -> fractional HHI.
    HHI convention: authors with no country/institution information are discarded (not counted).
    For each remaining author, weight is split equally across their affiliations (1/m per item).
"""

import argparse
import gzip
import logging
import numpy
import json
import pandas as pd
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from utils import *

OPENALEXID_TYPE = str  # openalex_id: str or -1 if missing
MAGID_TYPE = numpy.int64  # -1 if missing
extracted_folder = OPENALEX_META_FOLDER


def _concept_counts(concepts):
    """Return (lv0_count, lv1_count, lv2_count) from OpenAlex concepts (level 0, 1 and 2)."""
    concepts = concepts or []
    lv0 = sum(1 for c in concepts if c.get('level') == 0)
    lv1 = sum(1 for c in concepts if c.get('level') == 1)
    lv2 = sum(1 for c in concepts if c.get('level') == 2)
    return lv0, lv1, lv2


def _hhi_fractional(items_per_author):
    """
    Herfindahl-Hirschman Index with fractional affiliations.
    items_per_author: list of lists; each inner list is one author's items (e.g. country codes or institution ids).
    Authors with no items (empty list) are discarded and do not enter the HHI.
    Each remaining author's weight is split equally across their items (1/m each). HHI = sum(share^2).
    Returns -1.0 if no author has any item.
    """
    total = 0.0
    counts = {}
    for items in items_per_author:
        items = [x for x in (items or []) if x]
        if not items:
            continue
        w = 1.0 / len(items)
        for x in items:
            counts[x] = counts.get(x, 0.0) + w
        total += 1.0  # sum of weights from this author = len(items)*w = 1
    if total <= 0:
        return -1.0
    total_weight = sum(counts.values())
    if total_weight <= 0:
        return -1.0
    return sum((v / total_weight) ** 2 for v in counts.values())


def _country_hhi(authorships):
    """HHI over countries. Authors with no country are discarded; each remaining author's countries get fractional weight 1/m."""
    countries_per_author = [a.get('countries') or [] for a in (authorships or [])]
    return _hhi_fractional(countries_per_author)


def _institution_hhi(authorships):
    """HHI over institutions (by id). Authors with no institution are discarded; each remaining author's institutions get fractional weight 1/m."""
    institutions_per_author = []
    for a in (authorships or []):
        insts = a.get('institutions') or []
        ids = [inst.get('id') for inst in insts if inst and inst.get('id')]
        institutions_per_author.append(ids)
    return _hhi_fractional(institutions_per_author)


def _output_basename_from_gz_path(gz_path):
    """From path updated_date=YYYY-MM-DD/part_XXX.gz return 'YYYY-MM-DD-XXX'."""
    gz_path = Path(gz_path)
    date_str = gz_path.parent.name.replace('updated_date=', '')
    part_id = gz_path.stem.replace('part_', '')
    return f'{date_str}-{part_id}'


def process_file(gz_path):
    """Process one .gz file; output YYYY-MM-DD-XXX.csv and .parquet. Skip if parquet already exists."""
    logger = logging.getLogger('extract-paper-meta')
    gz_path = Path(gz_path)
    output_basename = _output_basename_from_gz_path(gz_path)
    parquet_path = extracted_folder / f'{output_basename}.parquet'
    if parquet_path.exists():
        logger.info(f'Skip (already done): {parquet_path}')
        return
    paper_meta = []
    logger.info(f'Processing {gz_path} -> {output_basename}')
    with gzip.open(gz_path, 'rt', encoding='utf-8') as gz_file:
        for line_no, line in enumerate(gz_file):
            try:
                paper = json.loads(line)
                # if -1 == mag_id:
                #     continue
                concepts = paper.get('concepts', [])
                lv0, lv1, lv2 = _concept_counts(concepts)
                authorships = paper.get('authorships', [])
                primary_topic = paper.get('primary_topic') or {}
                domain = (primary_topic.get('domain') or {}).get('display_name', '')
                field = (primary_topic.get('field') or {}).get('display_name', '')
                paper_meta.append([
                    # openalex_id: 若存在则去掉前缀 https://openalex.org/W，否则 -1
                    (raw.replace('https://openalex.org/W', '') if (raw := paper.get('ids', {}).get('openalex')) else -1),
                    paper.get('ids', {}).get('mag', -1),            # mag_id
                    paper.get('authors_count', -1),                 # team size
                    len(paper.get('referenced_works', [])),         # ref len
                    paper.get('publication_year', -1),              # pubyear
                    paper.get('cited_by_count', -1),                # citation count
                    paper.get('countries_distinct_count', -1),      # countries count and hhi  
                    _country_hhi(authorships),
                    paper.get('institutions_distinct_count', -1),   # institutions count and hhi
                    _institution_hhi(authorships),
                    lv0, lv1, lv2,                                  # concepts count at level 0, 1 and 2
                    domain, field,                                   # primary_topic domain and field
                ])
            except Exception as error:
                logger.error(f'Error processing [{gz_path}] line {line_no:,}: {error}')
                continue
    paper_meta = pd.DataFrame(
        paper_meta,
        columns=[
            'openalex_id',
            'mag_id',
            'team_size',
            'reference_list_length',
            'pub_year',
            'citation_count',
            'countries_count', 'country_hhi',
            'institutions_count', 'institution_hhi',
            'lv0_concepts_count', 'lv1_concepts_count', 'lv2_concepts_count',
            'domain', 'field',
        ],
    )
    paper_meta['openalex_id'] = paper_meta['openalex_id'].astype(PAPERID_TYPE)
    paper_meta['mag_id'] = paper_meta['mag_id'].astype(MAGID_TYPE)
    for col in ['team_size', 'reference_list_length', 'pub_year', 'citation_count', 'countries_count', 'institutions_count', 'lv0_concepts_count', 'lv1_concepts_count', 'lv2_concepts_count']:
        paper_meta[col] = paper_meta[col].fillna(-1).astype(numpy.int32)
    for col in ['country_hhi', 'institution_hhi']:
        paper_meta[col] = paper_meta[col].fillna(-1.0).astype(numpy.float32)
    for col in ['domain', 'field']:
        paper_meta[col] = paper_meta[col].fillna('').astype('category')

    # save as parquet
    logger.info(f'Saving {parquet_path}')
    paper_meta.to_parquet(parquet_path, index=False, engine='pyarrow', compression='snappy')
    logger.info(f'Saved {parquet_path}')
# process_file()


def main(data_dir, num_cpus=1):
    gz_files = [
        Path(gz_file)
        for gz_file in sorted(data_dir.rglob('*.gz'))
        if not (extracted_folder / f'{_output_basename_from_gz_path(gz_file)}.parquet').exists()
    ]
    total = len(gz_files)
    logger.info(f"Found {total} .gz files to process")
    start_time = datetime.datetime.now()
    with ProcessPoolExecutor(max_workers=num_cpus) as executor:
        futures = {executor.submit(process_file, gz_file): gz_file for gz_file in gz_files}
        for i, future in enumerate(as_completed(futures), 1):
            gz_file = futures[future]
            try:
                future.result()
            except Exception as error:
                logger.error(f"Failed to process {gz_file}: {error}")
            if i % 10 == 0 or i == total:
                estimate_finish_time(logger, start_time, current_progress=i, target=total)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Extract paper metadata from OpenAlex .gz files (updated_date=YYYY-MM-DD/part_XXX.gz -> YYYY-MM-DD-XXX.csv/.parquet).")
    parser.add_argument("--cpus", type=int, default=1, help="Number of CPUs to use.")
    parser.add_argument("--data-dir", type=str, default=str(ROOT / 'data-openalex' / 'works'),   # this release: OpenAlex works dump under the data workspace
                        help="Root directory containing updated_date=YYYY-MM-DD/part_XXX.gz files.")
    parser.add_argument("--work-folder", type=str, default=None,
                        help="Folder for log and run artifacts; log written to work_folder/extract-paper-meta.log.")
    args = parser.parse_args()

    work_folder = Path(args.work_folder) if args.work_folder else None
    if work_folder is not None:
        work_folder.mkdir(parents=True, exist_ok=True)
        logger = prepare_logger(program_name='extract-paper-meta', log_file=work_folder / "extract-paper-meta.log")
    else:
        logger = prepare_logger(program_name='extract-paper-meta')

    extracted_folder.mkdir(parents=True, exist_ok=True)
    main(Path(args.data_dir), args.cpus)
