import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[2] / 'code'))   # common.py lives in <repo>/code/ in this release
from common import *   # project-free library

import datetime
import functools
import glob
import logging
import numpy
import numpy as np
import pandas
import pandas as pd
import pickle
import platform
import warnings
from pathlib import Path


try:
    from warnings import deprecated  # Python 3.13+
except ImportError:
    # back compatibility for Python 3.12 or earlier. 16 Feb 2026.
    def deprecated(reason: str):
        """Decorator to mark a function as deprecated. Emits a DeprecationWarning on each call."""
        def decorator(func):
            @functools.wraps(func)
            def wrapper(*args, **kwargs):
                warnings.warn(f"{func.__name__} is deprecated: {reason}", DeprecationWarning, stacklevel=2)
                return func(*args, **kwargs)
            return wrapper
        return decorator



PAPERID_TYPE = numpy.int64  # SciSciNet paper id. int64
LOCALID_TYPE = numpy.int32  # local zero-based continuous paper id in each community. int32


# PROJECT ROOT (public release): the data workspace (see <repo>/code/utils.py). SciSciNet V2 parquet files
# (sciscinet_papers.parquet, sciscinet_authors_paperid.parquet, ...) are read from SCISCINET_DATA_DIR, default
# <ROOT>/data-sciscinet. The production file list is kept below for reference.
import os as _os
ROOT = Path(_os.environ.get('DISRUPT_PROJECT_ROOT') or Path(__file__).resolve().parents[2]).expanduser().resolve()
SCISCINET_DATA_FOLDER = Path(_os.environ.get('SCISCINET_DATA_DIR') or ROOT / 'data-sciscinet')
""" Production file list (della, SciSciNet V2 drop of 2026-02-10):
    hit_papers_level0.parquet 2.6G | hit_papers_level1.parquet 2.6G | normalized_citations_level0.parquet 4.0G |
    normalized_citations_level1.parquet 5.5G | sciscinet_affiliations.parquet 5.1M | sciscinet_affl_assoc_affl.parquet 306K |
    sciscinet_author_details.parquet 3.8G | sciscinet_authors_bq.parquet 2.3G | sciscinet_authors_paperid.parquet 12G |
    sciscinet_authors.parquet 2.3G | sciscinet_fields.parquet 41K | sciscinet_paper_author_affiliation.parquet 6.4G |
    sciscinet_paperfields.parquet 10G | sciscinet_paperrefs.parquet 19G | sciscinet_papersources.parquet 4.1G |
    sciscinet_papers.parquet 5.0G | sciscinet_sources.parquet 8.5M | (link_*/metadata tables not used)
"""
# CITATION_TEXT_FOLDER = ROOT / 'data-intermediate-sciscinet/citation-csv'  # was ROOT/'tmp' in the first version
CITATION_NETWORK_FOLDER = ROOT / 'data-intermediate-sciscinet/citation-network/'
# Legacy aliases for backward compatibility
CITATION_NETWORK_MATRICES_FOLDER = CITATION_NETWORK_FOLDER
PAPER2LOCAL_FOLDER = CITATION_NETWORK_FOLDER / 'paper2local'
PAPER_META_FOLDER = CITATION_NETWORK_FOLDER / 'paper-meta'
# OPENALEX_META_FOLDER = ROOT / 'data-extracted'

# ------------------------------------------------------------
# Citation network shard configuration (100 communities)
# ------------------------------------------------------------

# current version used in 2026 Jan. Total = 123m excluding isolated papers
NUM_COMMUNITIES = 100  # partition papers by last 2 digits (0..99). Was 10 (last digit) before.
COMMUNITY_SIZES = [987078, 987660, 986400, 988822, 987381, 988111, 987511, 989216, 988307, 989200, 986251, 989789, 986876, 986453, 987785, 987916, 988230, 989291, 989643, 988528, 988704, 988050, 989808, 986165, 987737, 988134, 987986, 988330, 985659, 987371, 987890, 987407, 988139, 986692, 986840, 987009, 987345, 987183, 987301, 989807, 987464, 988111, 988464, 989047, 984313, 988214, 986463, 987837, 988779, 987101, 987764, 988538, 989103, 987060, 988561, 987162, 987751, 988396, 987259, 987970, 987349, 986783, 988733, 987726, 987313, 988603, 987839, 988587, 987210, 987442, 987670, 989373, 988061, 986052, 986764, 986570, 987738, 987667, 988186, 987799, 989106, 986859, 987708, 988715, 986610, 987447, 988459, 986021, 986592, 988325, 989158, 988004, 988052, 986642, 987024, 988991, 985157, 988209, 986617, 988902]

def paper2community(paper_id: int) -> int:
    """Map paper ID to community ID by its last digits.
    
    With NUM_COMMUNITIES=100, uses last 2 digits (paper_id % 100).
    With NUM_COMMUNITIES=10, uses last 1 digit (paper_id % 10).
    
    Args:
        paper_id: OpenAlex paper ID (numpy.int64)
    
    Returns:
        Community ID in range [0, NUM_COMMUNITIES)
    """
    return PAPERID_TYPE(paper_id) % NUM_COMMUNITIES


def citation_matrix_shard_path(
    citer_community: int,
    cited_community: int,
    matrix_format: str = 'csr',
    shard_folder: Path = CITATION_NETWORK_FOLDER,
) -> Path:
    """Get the path to a citation matrix shard file.
    
    File structure (to avoid too many files per folder):
        base_folder/citer-{citer:02d}/citation-{citer:02d}-{cited:02d}-{format}.npz
    
    Args:
        citer_community: Community ID of citing papers (0..99)
        cited_community: Community ID of cited papers (0..99)
        matrix_format: One of 'csr', 'csc', 'T-csc' (transposed CSC)
        base_folder: Root folder for citation network. Defaults to CITATION_NETWORK_FOLDER.
    
    Returns:
        Path to the .npz file
    
    Examples:
        >>> citation_matrix_shard_path(3, 15, 'csr')
        Path('.../citation-network/citer-03/citation-03-15-csr.npz')
        >>> citation_matrix_shard_path(42, 7, 'T-csc')
        Path('.../citation-network/citer-42/citation-42-07-T-csc.npz')
    """
    # Use subfolder by citer community to limit files per directory (~300 files per folder)
    return shard_folder / f'citer-{citer_community:02d}' / f'citation-{citer_community:02d}-{cited_community:02d}-{matrix_format}.npz'


def paper2local_path(community_id: int, paper2local_folder: Path = PAPER2LOCAL_FOLDER) -> Path:
    """Get the path to a paper2local mapping pickle file.
    
    File structure:
        base_folder/paper2local/paper2local-{community:02d}.pickle
    
    Args:
        community_id: Community ID (0..99)
        base_folder: Root folder for citation network. Defaults to CITATION_NETWORK_FOLDER.
    
    Returns:
        Path to the .pickle file
    
    Examples:
        >>> paper2local_path(5)
        Path('.../citation-network/paper2local/paper2local-05.pickle')
    """
    return paper2local_folder / f'paper2local-{community_id:02d}.pickle'


def ensure_citation_network_folders(shard_folder: Path = CITATION_NETWORK_FOLDER, paper2local_folder: Path = PAPER2LOCAL_FOLDER):
    """Create all necessary subfolders for citation network storage.
    
    Creates:
        base_folder/paper2local/
        base_folder/citer-00/ through base_folder/citer-99/
    """
    # Create paper2local folder
    paper2local_folder.mkdir(parents=True, exist_ok=True)
    # Create citer-XX subfolders
    for citer_id in range(NUM_COMMUNITIES):
        (shard_folder / f'citer-{citer_id:02d}').mkdir(parents=True, exist_ok=True)

# ------------------------------------------------------------
# Citation network shard configuration (100 communities)
# ------------------------------------------------------------

# ------------------------------------------------------------
# Team size and reference length binning configuration. Drop reflen = 0 entirely
# ------------------------------------------------------------

class TEAMSIZE:
    """Team size binning scheme.
    1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11-12, 13-15, 16-20, 21-30, 31+
    Individual bins 1-10, then merged bins up to CUTOFF-1, then a single tail bin at CUTOFF+.
    Determined after step 1 of 2026-01-25-analyze-teamsize-reflen-distribution.py.
    Excluded: team_size = 0 (anomalous data).
    """

    CUTOFF = 31

    # Build bin definitions: list of (low, high, label)
    BIN_DEFS = [
        (1, 1, '1'),
        (2, 2, '2'),
        (3, 3, '3'),
        (4, 4, '4'),
        (5, 5, '5'),
        (6, 6, '6'),
        (7, 7, '7'),
        (8, 8, '8'),
        (9, 9, '9'),
        (10, 10, '10'),
        (11, 12, '11-12'),
        (13, 15, '13-15'),
        (16, 20, '16-20'),
        (21, 30, '21-30'),
        (31, 9999, '31+'),  # 9999 as upper bound for "31+"
    ]

    LABELS = [t[2] for t in BIN_DEFS]  # ['1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11-12', '13-15', '16-20', '21-30', '31+']
    TAIL_GROUP = f'{CUTOFF}+'   # '31+'

    # Pre-computed lookup: label → representative numeric value (int)
    # Fine bins (low == high): exact value; coarse bins: arithmetic midpoint (rounded);
    # tail bin: lower bound (upper bound is artificial 9999).
    _bin2val = {}
    for _low, _high, _label in BIN_DEFS:
        if _label.endswith('+'):                       # tail bin
            _bin2val[_label] = _low
        elif _low == _high:                            # fine bin
            _bin2val[_label] = _low
        else:                                          # coarse bin (linear, not log-spaced)
            _bin2val[_label] = round((_low + _high) / 2)

    # Representative numeric x-values for all bins (same order
    NUMERIC = []
    for _label in LABELS:
        NUMERIC.append(_bin2val[_label])

    # Viridis color mapping: label → RGBA tuple
    COLORS = {}
    for _i, _label in enumerate(LABELS):
        COLORS[_label] = plt.cm.viridis(_i / max(len(LABELS) - 1, 1))

    @staticmethod
    def teamsize2bin(teamsize: int) -> str:
        """Map team size to bin label."""
        for low, high, label in TEAMSIZE.BIN_DEFS:
            if low <= teamsize <= high:
                return label
        raise ValueError(f"Invalid team size: {teamsize}")

    @staticmethod
    def bin2teamsize(teamsize_bin: str) -> int:
        """Convert a team size bin label to a representative integer value.

        Fine bins (low == high): exact value.
        Coarse bins: arithmetic midpoint of [low, high], rounded.
        Tail bin: lower bound of the tail range.
        """
        try:
            return TEAMSIZE._bin2val[teamsize_bin]
        except KeyError:
            raise ValueError(f"Unknown team size bin: {teamsize_bin}")

class ALGORITHMIC_REFLEN:
    """Algorithmic ref-len binning scheme.
    1, 2, 3, ..., 47, 48, 49, 50+
    Individual bins 1 to CUTOFF-1, then a single tail bin at CUTOFF+.
    Designed for algo4.  DROP bin "0".
    Determined after step 2 of 2026-01-25-analyze-teamsize-reflen-distribution.py.
    """

    CUTOFF = 50

    # Build bin definitions: list of (low, high, label)
    # ref len bins: 1, 2, 3, ..., 49, 50+. The last bin is merged from 50 (inclusive) to infinity.
    BIN_DEFS = []
    for _i in range(1, CUTOFF):
        BIN_DEFS.append((_i, _i, str(_i)))
    BIN_DEFS.append((CUTOFF, 10**6, f'{CUTOFF}+'))

    LABELS = [t[2] for t in BIN_DEFS]  # ['1', '2', '3', ... '47' , '48', '49', '50+']
    TAIL_BIN = f'{CUTOFF}+'  # '50+'

    # Bin edges for pd.cut(right=False): [1, 2, ..., CUTOFF, 10^6]
    BINS = list(range(1, CUTOFF + 1)) + [10**6]

    # Pre-computed lookup: label → representative numeric value (int)
    # All bins are either fine (low == high) or tail; both use lower bound.
    _bin2val = {_label: _low for _low, _high, _label in BIN_DEFS}

    # Representative numeric x-values for all bins (same order as LABELS).
    NUMERIC = [_low for _low, _high, _label in BIN_DEFS]

    @staticmethod
    def reflen2bin(reflen: int) -> str:
        """Map reflen to algorithmic bin label.

        ref len bins: 1, 2, ..., 49, 50+.  The last bin is merged from 50 (inclusive) to infinity.
        """
        reflen = int(reflen)
        if reflen < 1:
            raise ValueError(f"Invalid reflen: {reflen}")
        return str(reflen) if reflen < ALGORITHMIC_REFLEN.CUTOFF else ALGORITHMIC_REFLEN.TAIL_BIN

    @staticmethod
    def bin2reflen(reflen_bin: str) -> int:
        """Convert an algorithmic reflen bin label to a representative integer value.

        Fine bins: exact value.
        Tail bin: lower bound of the tail range.
        """
        try:
            return ALGORITHMIC_REFLEN._bin2val[reflen_bin]
        except KeyError:
            raise ValueError(f"Unknown algorithmic reflen bin: {reflen_bin}")


class OBSERVATIONAL_REFLEN:
    """Observational ref-len binning scheme.
    1, 2, ..., 47, 48, 49, 50, 51-63, 64-80, 81-100, 101-126, 127-159, 160-200, 201-251, 252-316, 317-397, 398-499, 500+
    Fine individual bins up to FINE_LIMIT, then log-spaced coarse bins up to
    CUTOFF, then a single tail bin.
    """

    FINE_LIMIT = 50    # individual bins: 1, 2, ..., 50
    CUTOFF = 500       # tail merged at this value
    N_LOG_BINS = 10    # number of log-spaced bins in coarse region

    # Generate log-spaced bin edges for the coarse region
    _edges = np.unique(np.round(np.geomspace(
        FINE_LIMIT + 1, CUTOFF, N_LOG_BINS + 1
    )).astype(int))
    _edges[0] = FINE_LIMIT + 1   # ensure exact start
    _edges[-1] = CUTOFF           # ensure exact end

    # Build bin definitions: list of (low, high, label)
    BIN_DEFS = []
    for _i in range(1, FINE_LIMIT + 1):                                      # fine bins
        BIN_DEFS.append((_i, _i, str(_i)))
    for _j in range(len(_edges) - 1):                                        # coarse log bins
        _low, _high = int(_edges[_j]), int(_edges[_j + 1]) - 1
        BIN_DEFS.append((_low, _high, f'{_low}-{_high}' if _low != _high else str(_low)))
    BIN_DEFS.append((int(_edges[-1]), 10**7, f'{int(_edges[-1])}+'))         # tail

    LABELS = [t[2] for t in BIN_DEFS]

    # Pre-computed lookup: label → representative numeric value (int)
    # Fine bins (low == high): exact value; coarse bins: geometric midpoint (rounded);
    # tail bin: lower bound (upper bound is artificial 10^7).
    _bin2val = {}
    for _low, _high, _label in BIN_DEFS:
        if _label.endswith('+'):                       # tail bin
            _bin2val[_label] = _low
        elif _low == _high:                            # fine bin
            _bin2val[_label] = _low
        else:                                          # coarse log bin
            _bin2val[_label] = round(float(np.sqrt(_low * _high)))

    # Representative numeric x-values for all bins (same order as LABELS).
    NUMERIC = []
    for _label in LABELS:
        NUMERIC.append(_bin2val[_label])

    @staticmethod
    def reflen2bin(reflen: int) -> str:
        """Map reflen to observational bin label. Fine bins for 1..FINE_LIMIT, log bins above."""
        reflen = int(reflen)
        if reflen < 1:
            raise ValueError(f"Invalid reflen: {reflen}")
        if reflen <= OBSERVATIONAL_REFLEN.FINE_LIMIT:
            return str(reflen)
        if reflen >= int(OBSERVATIONAL_REFLEN._edges[-1]):
            return OBSERVATIONAL_REFLEN.BIN_DEFS[-1][2]  # tail label
        idx = np.searchsorted(OBSERVATIONAL_REFLEN._edges, reflen, side='right') - 1
        return OBSERVATIONAL_REFLEN.BIN_DEFS[OBSERVATIONAL_REFLEN.FINE_LIMIT + idx][2]

    @staticmethod
    def bin2reflen(reflen_bin: str) -> int:
        """Convert an observational reflen bin label to a representative integer value.

        Fine bins (1..FINE_LIMIT): exact value.
        Coarse log bins: geometric midpoint of [low, high], rounded.
        Tail bin: lower bound of the tail range.
        """
        try:
            return OBSERVATIONAL_REFLEN._bin2val[reflen_bin]
        except KeyError:
            raise ValueError(f"Unknown observational reflen bin: {reflen_bin}")

# ------------------------------------------------------------
# Team size and reference length binning configuration
# ------------------------------------------------------------


# 2025-10-21 memory consumption estimation
# --- by ChatGPT ---
import os, sys
try:
    import psutil
except Exception:
    psutil = None

def get_mem_mb(mode: str = "uss") -> float:
    """
    mode: 'uss' (best), 'pss', 'rss'
    - uss: unique set size (private resident) – requires psutil or smaps
    - pss: proportional set size – from /proc/self/smaps_rollup
    - rss: resident set size – always available, but includes shared pages
    """
    # Prefer psutil
    if psutil is not None:
        p = psutil.Process(os.getpid())
        if mode == "uss":
            return p.memory_full_info().uss / (1024**2)
        elif mode == "pss":
            # Not always available via psutil; use smaps fallback below
            pass
        else:  # rss
            return p.memory_info().rss / (1024**2)

    # Fallback to /proc/self/smaps_rollup (Linux) for PSS/USS
    if sys.platform.startswith("linux"):
        try:
            with open("/proc/self/smaps_rollup") as f:
                vals = {}
                for line in f:
                    if ":" in line:
                        k, v = line.split(":", 1)
                        k = k.strip()
                        if k in ("Pss", "Private_Clean", "Private_Dirty"):
                            vals[k] = int(v.strip().split()[0])  # kB
                if mode == "uss":
                    # Approximate USS = Private_Clean + Private_Dirty
                    priv_kb = vals.get("Private_Clean", 0) + vals.get("Private_Dirty", 0)
                    return priv_kb / 1024.0
                elif mode == "pss":
                    return vals.get("Pss", 0) / 1024.0
        except Exception:
            pass

    # Last-resort: /proc/self/status VmRSS (RSS; includes shared)
    try:
        if sys.platform.startswith("linux"):
            with open("/proc/self/status") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        kb = int(line.split()[1])
                        return kb / 1024.0
    except Exception:
        pass

    # Give up
    return float("nan")

def sparse_nbytes(M) -> int:
    """Bytes held by a SciPy sparse matrix (data + indices + indptr)."""
    if M is None:
        return 0
    return (getattr(M, "data", 0).nbytes +
            getattr(M, "indices", 0).nbytes +
            getattr(M, "indptr", 0).nbytes)

def log_mem(logger, note: str, *objs):
    """Log USS (preferred) and object sizes."""
    uss = get_mem_mb("uss")
    rss = get_mem_mb("rss")
    extra = sum(sparse_nbytes(o) for o in objs if o is not None) / (1024**2)
    if logger is None:
        print(f"[mem] {note} | USS={uss:,.1f} MB, RSS={rss:,.1f} MB, objs~={extra:,.1f} MB")
    else:
        logger.info(f"[mem] {note} | USS={uss:,.1f} MB, RSS={rss:,.1f} MB, objs~={extra:,.1f} MB")

# 2025-10-21 memory consumption estimation
# --- by ChatGPT ---


