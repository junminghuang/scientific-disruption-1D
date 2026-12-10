"""Visualize algorithm evaluation results — OPENALEX edition (long-CSV, multi-window).

Canonical OpenAlex visualization script (2026-07-28). Successor to the retired
code/2026-07-20-visualize-openalex.py.

2026-07-20 merge (user request): code/2026-03-05-visualize.py (the OpenAlex baseline; its main()
and every figure body are a strict subset of StageZ's) + the figures recently added in
code-sciscinet/2026-07-16-StageZ-visualize.py:
  - multi-window loader (Stage F's di-<algo>-<window>[-var]-long.csv naming)
  - trapezoid window family: teamsize-D-by-window{30,20,10,5}.pdf
  - teamsize-D-combined, 4×6 mosaic for the unrestricted window (diInf) only
  - teamsize-D-combined-windows, one 5×12 SI figure for the finite windows
  - teamsize-1D: square standalone algo1 panel (sample from yaml teamsize-D-default)
  - algo4-targetreflen (post-resampling reflen axis) for the unlinked-distribution figure
  - team-size DISPLAY merge onto 1..9,10+ (fine bins pooled count-weighted at load)
  - merged StageH ground-truth validation (ROC/AUC compute + combined figure)
  - <date>-<SOURCE_TAG>- output prefix so OpenAlex and SciSciNet figures never collide
Adapted to the OpenAlex data model: stat folders under data-intermediate/evaluation/ (Stage F
back-port output, DATA_CUTOFF_YEAR from disrupt.yaml), dscore parquets under data-intermediate/dscore/,
the builtin baseline from the transferred citation-network/sciscinet-builtin/ parquets, no
disciplines.yaml (OpenAlex domains are already coarse; a code/disciplines.yaml is honored if
ever added), and imports satisfied by code/utils.py (old-style TEAMSIZE class — the display
scheme is defined inline below instead of utils' VISUALIZE_TEAMSIZE).

Reads a single long-CSV per (algorithm, window) from the stat folder
(4-level MultiIndex: domain, pub_decade, teamsize_group, reflen_group)
and derives all required views via weighted_marginal(). Team-size and
reference-length figures always use the Inf (full-sample) CSV. D and
N-component figures use the window disrupt.yaml gives them; those without
one use --window (default DEFAULT_WINDOW).

Plots generated:
  - Average D by team size (comparing algorithms, dual y-axes)
  - Average D by team size: SciSciNet builtin vs shuffledDI (shuffled network)
  - Average D by reference count: SciSciNet builtin vs shuffledDI (shuffled network)
  - Average D by team size, builtin only (standalone 1:1 square, ~1/5 of an A4 page)
  - Average D by team size, builtin + algo4 DI-inf on two y-axes of one panel (same size)
  - Average D_percentile by team size
  - Reflen distribution by team size (original, nature2019); CDF is a separate two-panel figure
  - Reflen distribution by team size (unlinked, algo4)
  - D and 1/kappa vs team size (nature2019 only, dual y-axes)
  - Team size vs reflen (nature2019)
  - Decade teamsize: team size vs pub_decade
  - Decade reflen: reflen vs pub_decade
  - Decade N: ita/tau/kappa vs pub_decade
  - Component ratio: ita/kappa and tau/kappa vs pub_decade, per domain
  - Reflen D: D vs reflen
  - Reflen D (1D vs SciSciNet builtin): dual y-axis, builtin left / algo1 right
  - Reflen N: ita/tau/kappa vs reflen
  - Team size probability distribution
  - Reflen probability density
  - D vs reflen by team size (+ reflen density twin axis)
  - Mean reflen vs team size by decade
  - D vs team size by decade
  - D vs reflen by decade
"""

from __future__ import annotations

import argparse
import datetime
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import logging
import matplotlib
matplotlib.use('Agg')

logger = logging.getLogger(__name__)
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.gridspec import GridSpec
from matplotlib.patches import Rectangle
from matplotlib.ticker import FormatStrFormatter
from scipy import stats
import pandas as pd
import string
from utils import *
from utils import (            # code/utils.py (OpenAlex): old-style class bin schemes — same
    ROOT,                      # LABELS/BIN_DEFS/NUMERIC/…2bin interface as the SciSciNet
    TEAMSIZE,                  # BinScheme refactor, verified 25/25 compat 2026-07-16.
    ALGORITHMIC_REFLEN,        # (no VISUALIZE_TEAMSIZE here: display labels defined inline below)
    OBSERVATIONAL_REFLEN,
    savefig,
)


# =============================================================================
# Configuration
# =============================================================================

HERE = Path(__file__).resolve().parent          # for locating sibling helper scripts (D5 delegate)
# Output filenames are <date>-<SOURCE_TAG>-<figure>.pdf so figures from the two data sources
# never collide; this is the OpenAlex edition. Rebound in main() from the CLI arg.
SOURCE_TAG = 'openalex'

# ---------------------------------------------------------------------------
# Experiment config (code/disrupt.yaml). Sample filters, windows, algorithms, colors,
# and per-figure choices are read from here; nothing below repeats a value it holds.
# ---------------------------------------------------------------------------
DISRUPT_YAML = Path(__file__).resolve().parents[1] / 'code' / 'disrupt.yaml'   # this release: <repo>/code/disrupt.yaml


def load_disrupt_config(path: Path = DISRUPT_YAML) -> dict:
    import yaml                                               # noqa: PLC0415
    if not path.exists():
        raise FileNotFoundError(f'disrupt config not found: {path}')
    return yaml.safe_load(path.read_text()) or {}


def _merge_items(items) -> dict:
    """[{k1: v1}, {k2: v2}, ...] (the list-of-single-key-dicts shape in disrupt.yaml) -> dict."""
    out = {}
    for item in items or []:
        if not isinstance(item, dict):
            raise ValueError(f'expected a mapping in disrupt.yaml list, got {item!r}')
        out.update(item)
    return out


def _parse_bound(expr, name: str) -> Tuple[str, int]:
    match = re.fullmatch(r'\s*(>=|<=|>|<)\s*(-?\d+)\s*', str(expr))
    if match is None:
        raise ValueError(f'disrupt.yaml filter {name}: cannot parse {expr!r}')
    return match.group(1), int(match.group(2))


def _inclusive_min(expr, name: str) -> int:
    op, value = _parse_bound(expr, name)
    if op not in ('>=', '>'):
        raise ValueError(f'disrupt.yaml filter {name}: expected a lower bound, got {expr!r}')
    return value if op == '>=' else value + 1


def _inclusive_max(expr, name: str) -> int:
    op, value = _parse_bound(expr, name)
    if op not in ('<=', '<'):
        raise ValueError(f'disrupt.yaml filter {name}: expected an upper bound, got {expr!r}')
    return value if op == '<=' else value - 1


DISRUPT_CFG = load_disrupt_config()
_ANALYSIS_FILTERS = _merge_items(DISRUPT_CFG['data_filters']['dscore_analysis'])
# Snapshot year. Stage F keeps focals with pub_year <= DATA_CUTOFF_YEAR - W at each finite
# window W, so this must match the --data-cutoff-year Stage F was collected with.
DATA_CUTOFF_YEAR = int(_merge_items(DISRUPT_CFG['data_sources']['main'])['year'])
CITATION_WINDOWS = list(DISRUPT_CFG['computation']['dscore']['citation_windows'])
DSCORE_METRICS = list(DISRUPT_CFG['computation']['dscore']['metrics'])
_COLOR_CFG = DISRUPT_CFG['visualization']['colors']
COLORS = {**_merge_items(_COLOR_CFG['metrics']), **_merge_items(_COLOR_CFG['components'])}


def _newest_di_evaluation_folder() -> Path:
    """Newest data-intermediate/evaluation/<date>/ that holds Stage-F di-*-long.csv files
    (the back-ported Stage F names its output folder by STAT_DATE, unknown at code-writing
    time). Falls back to the evaluation root so a missing run fails loudly per-file."""
    base = ROOT / 'data-intermediate/evaluation'
    if base.is_dir():
        for folder in sorted((p for p in base.iterdir() if p.is_dir()), reverse=True):
            if any(folder.glob('di-*-long.csv')):
                return folder
    return base


# OpenAlex evaluation outputs: di-<algo>-<window>-long.csv from the back-ported Stage F
# (seeds already averaged). Auto-discovers the newest run; pin with --stat_folder.
DEFAULT_STAT_FOLDER = _newest_di_evaluation_folder()
# Window for D / N-component figures that have no window of their own in disrupt.yaml
# (--window overrides it).
DEFAULT_WINDOW = 'diInf'
# Team-size / reference-length figures are not D scores: they must not inherit the citation-window
# completeness cutoff that Stage F applies to finite windows. Always read the full-sample Inf CSV.
COVARIATE_WINDOW = 'diInf'
# visualization.teamsize-D-combined lists diInf (the main-text 4×6 mosaic) and the
# finite windows (one SI figure, teamsize-D-combined-windows). Each entry is
# citation_window + pub_decades, at most 7 decades, all 1950 or later.
# pub_decades picks decade panels only; the sample is
# data_filters.citation_window_based_analysis (WINDOW_SAMPLE_CAP), pre-1950 included.
# 'algo4-targetreflen' = plain algo4 D data but cross-tabbed on the RESAMPLED reference length
# (di-algo4-<window>-targetreflen-long.csv) — what fig:algo4_dist must show (the post-resampling
# distribution); plain 'algo4' groups on the source reflen.
ALGORITHM_TABLES = DSCORE_METRICS + (['algo4-targetreflen'] if 'algo4' in DSCORE_METRICS else [])
KNOWN_ALGORITHMS = set(ALGORITHM_TABLES)
# The shuffled null now comes from Stage F as di-shuffledDI-diInf-long.csv (replica-averaged),
# so the old single-window evaluation (2026-03-05, {algo}-*-long.csv naming, algo2*/algo5*) is
# no longer read by any figure.
# di-nature2019-builtin-long.csv (the SciSciNet score TRANSFERRED onto the OpenAlex population)
# was produced once and never re-emitted by later Stage F runs, so it does NOT live next to the
# di-<algo>-<window>-long.csv files and must not follow --stat_folder. _load_window_long()
# routes window='builtin' here.
BUILTIN_STAT_FOLDER = ROOT / 'data-intermediate/evaluation/2026-07-20'
LW = 5
# Global analysis sample for every long-CSV figure (disrupt.yaml data_filters.dscore_analysis):
# reflen >= REFLEN_MIN and pub_year <= SAMPLE_YEAR_MAX. No publication-year floor, so pooled
# ("all papers") figures include pre-1950 papers.
# The evaluation tables are decade-resolution, so the year ceiling becomes a decade
# ceiling; SAMPLE_YEAR_MAX must be the last year of a decade.
# Decade-resolved figures, including teamsize-D-combined, start at DECADE_MIN and
# do not show pre-1950 as its own decade.
REFLEN_MIN = _inclusive_min(_ANALYSIS_FILTERS['reflen'], 'reflen')
SAMPLE_YEAR_MAX = _inclusive_max(_ANALYSIS_FILTERS['pub_year'], 'pub_year')
if SAMPLE_YEAR_MAX % 10 != 9:
    raise ValueError(f'pub_year <= {SAMPLE_YEAR_MAX} splits a decade; the long CSVs are by decade')
SAMPLE_DECADE_MAX = (SAMPLE_YEAR_MAX // 10) * 10
DECADE_MAX = SAMPLE_DECADE_MAX
DECADE_MIN = 1950


def _decade_cap(expr, name: str) -> int | None:
    """'<=1980s' -> 1980, '<1990s' -> 1980; None -> None (no cap)."""
    if expr is None:
        return None
    op, value = _parse_bound(re.sub(r'(\d{4})s\b', r'\1', str(expr)), name)
    if op not in ('<=', '<') or value % 10:
        raise ValueError(f'disrupt.yaml filter {name}: expected an upper decade bound, got {expr!r}')
    return value if op == '<=' else value - 10


def _window_sample_caps(cfg: dict) -> dict:
    """citation_window -> last pub_decade of its sample (None: dscore_analysis unrestricted),
    from data_filters.citation_window_based_analysis. The caps come on top of Stage F's
    per-paper cutoff pub_year <= DATA_CUTOFF_YEAR - W."""
    caps = {}
    for item in cfg['data_filters']['citation_window_based_analysis']:
        if 'inherit' in item:
            if item['inherit'] != 'dscore_analysis':
                raise ValueError('citation_window_based_analysis must inherit dscore_analysis, '
                                 f'got {item["inherit"]!r}')
            continue
        window = str(item['citation_window'])
        caps[window] = _decade_cap(item.get('pub_decade'),
                                   f'citation_window_based_analysis.{window}')
    missing = [w for w in CITATION_WINDOWS if w not in caps]
    if missing:
        raise ValueError(f'citation_window_based_analysis has no entry for {missing}')
    return caps


WINDOW_SAMPLE_CAP = _window_sample_caps(DISRUPT_CFG)


def _nratio_debias_decade_max(cfg: dict) -> int:
    """Last pub_decade of the one sample behind every line of Nratio-debias b–c
    (data_filters.Nratio-debias)."""
    spec = _merge_items(cfg['data_filters']['Nratio-debias'])
    if spec.get('inherit') != 'dscore_analysis':
        raise ValueError(f'Nratio-debias must inherit dscore_analysis, got {spec.get("inherit")!r}')
    cap = _decade_cap(spec.get('pub_decade'), 'Nratio-debias.pub_decade')
    return SAMPLE_DECADE_MAX if cap is None else cap


NRATIO_DEBIAS_DECADE_MAX = _nratio_debias_decade_max(DISRUPT_CFG)
SUBPLOT_LABEL_CASE = 'lower'   # 'lower' or 'upper' — controls a/b/c vs A/B/C panel labels
                               # (lowercase per Nature submission requirements, user 2026-08-17)
CMAP_TEAMSIZE = plt.cm.autumn
CMAP_DECADE = plt.cm.winter

# ---------------------------------------------------------------------------
# Discipline groups (optional for OpenAlex): the yaml machinery is kept from StageZ, but
# OpenAlex's domain level is already coarse (a handful of top-level domains vs SciSciNet's
# 19 MAG L0 fields), so no yaml ships with this edition — domains pass through ungrouped
# (a load-time warning) and every per-domain panel enumerates the domains present in the
# data. Drop a code/disciplines.yaml (same 2-level shape) to regroup without code changes.
# YAML shape:  discipline_groups:\n  <Group name>:\n    - <field>\n    - <field> ...
# ---------------------------------------------------------------------------
DISCIPLINES_YAML_CANDIDATES = [
    Path(__file__).resolve().parents[1] / 'code' / 'disciplines.yaml',   # optional; not shipped
]


def _parse_discipline_yaml(text: str) -> dict:
    """{group -> [fields]} from the simple 2-level list YAML above. Uses PyYAML when
    available; otherwise a minimal indentation parser sufficient for this file shape."""
    try:
        import yaml                                   # noqa: PLC0415
        return yaml.safe_load(text)['discipline_groups']
    except ImportError:
        groups, current = {}, None
        for raw in text.splitlines():
            line = raw.split('#', 1)[0].rstrip()
            if not line.strip():
                continue
            if line.strip() == 'discipline_groups:':
                continue
            if line.lstrip().startswith('- '):
                if current is None:
                    raise ValueError(f"list item before any group: {raw!r}")
                groups[current].append(line.lstrip()[2:].strip())
            elif line.endswith(':'):
                current = line.strip()[:-1]
                groups[current] = []
            else:
                raise ValueError(f"unparseable disciplines.yaml line: {raw!r}")
        return groups


def load_discipline_groups() -> tuple:
    """(ordered group names, {field -> group}) from the first existing YAML candidate."""
    for path in DISCIPLINES_YAML_CANDIDATES:
        if path.exists():
            groups = _parse_discipline_yaml(path.read_text())
            field2group = {f: g for g, fields in groups.items() for f in fields}
            logger.info(f"discipline groups: {len(groups)} groups / {len(field2group)} fields "
                        f"from {path.name}")
            return list(groups.keys()), field2group
    logger.warning(f"no disciplines YAML found ({[p.name for p in DISCIPLINES_YAML_CANDIDATES]}); "
                   f"domains pass through ungrouped")
    return [], {}


DISCIPLINE_GROUP_ORDER, DISCIPLINE2GROUP = load_discipline_groups()


# ---------------------------------------------------------------------------
# Validation benchmark display titles.
# ---------------------------------------------------------------------------
BENCHMARK_TITLES = {
    'turing_award':         'AM Turing Award',
    'nobel':                'Nobel Prize',
    'lasker':               'Lasker Award',
    'cs_test_of_time':      'Test of Time\n(Computer Science)',
    'aps_milestones':       r'$\it{Physical\ Review}$' + '\nMilestones',
    'science_breakthrough': r'$\it{Science}$ Breakthrough' + '\nof the Year',
    # r'$\it{Science}$ Breakthrough\nof the Year',
}
# Narrower two-/three-line labels for panel (a) x ticks; ROC titles keep BENCHMARK_TITLES.
BENCHMARK_XTICK_TITLES = {
    'turing_award':         'AM Turing\nAward',
    'nobel':                'Nobel\nPrize',
    'lasker':               'Lasker\nAward',
    'cs_test_of_time':      'Test of\nTime',
    'aps_milestones':       r'$\it{Physical}$' + '\n' + r'$\it{Review}$' + '\nMilestones',
    'science_breakthrough': r'$\it{Science}$' + '\nBreakthrough',
}
DEFAULT_VALIDATION_BENCHMARKS = tuple(BENCHMARK_TITLES.keys())


def _benchmark_alpha_key(title: str) -> str:
    """Alphabetical sort key for the label readers see (strip LaTeX / newlines)."""
    plain = title.replace('\n', ' ')
    plain = re.sub(r'\$\\it\{([^}]+)\}', r'\1', plain)
    plain = plain.replace(r'\ ', ' ')
    plain = re.sub(r'[{}$\\]', '', plain)
    return ' '.join(plain.lower().split())


# Layout ported from project/2026-07-11-plot-validation-combined.py (2026-07-11-validation-combined.pdf).
VALIDATION_COMBINED_FIGSIZE = (15, 9)
VALIDATION_COMBINED_GS = dict(width_ratios=[2, 1, 1], hspace=0.5, wspace=0.3)


def _disrupt_visualization_entry(cfg: dict, name: str) -> Any:
    """Resolve a visualization block (e.g. validation-auc) from disrupt.yaml.
    Accepts either a top-level key or an entry under visualization: [{validation-auc: ...}, ...].
    Handles the yaml quirk where the section marker is null but siblings hold the payload:
      {validation-auc: null, benchmarks: [...], metrics: [...]}."""
    raw = cfg.get(name)
    if isinstance(raw, dict):
        return raw
    vis = cfg.get('visualization')
    if isinstance(vis, dict):
        payload = vis.get(name)
        if isinstance(payload, dict):
            return payload
        if isinstance(payload, list):
            return payload
    if isinstance(vis, list):
        for item in vis:
            if not isinstance(item, dict) or name not in item:
                continue
            payload = item[name]
            if isinstance(payload, dict):
                return payload
            if payload is None and ('metrics' in item or 'benchmarks' in item):
                return {k: v for k, v in item.items() if k != name}
            if payload is not None:
                return payload
    return {}


def _figure_date() -> str:
    """Basename date for a newly written figure: America/New_York calendar day."""
    import subprocess
    return subprocess.check_output(
        ['bash', '-lc', 'TZ=America/New_York date +%F'], text=True,
    ).strip()


def _parse_pub_decade(raw) -> int:
    """'1950s' / 1950 / '1950' -> 1950."""
    text = str(raw).strip()
    if text.endswith(('s', 'S')) and text[:-1].isdigit():
        return int(text[:-1])
    return int(text)


def _decade_label(decade) -> str:
    """'1950' -> '1950s'. Decade figures never pass a pre-1950 bin."""
    return f'{int(decade)}s'


def _format_decade_axis(ax, decades=None):
    """Tick a publication-decade axis from DECADE_MIN (1950) through DECADE_MAX."""
    if decades is None:
        decades = list(range(DECADE_MIN, DECADE_MAX + 1, 10))
    ax.set_xticks(list(decades))
    ax.set_xticklabels([_decade_label(d) for d in decades])


def _teamsize_d_combined_specs(cfg: dict) -> list[dict]:
    """[{window, pub_decades}] from visualization.teamsize-D-combined; at most 7 decades each."""
    raw = _disrupt_visualization_entry(cfg, 'teamsize-D-combined')
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list) or not raw:
        return []
    specs = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        window = _metric_field(item, 'citation_window', 'citation window')
        if not window:
            continue
        decades = item.get('pub_decades') or item.get('pub decades') or []
        decades = [_parse_pub_decade(d) for d in decades][:7]
        specs.append({'window': str(window), 'pub_decades': decades})
    return specs


def _panel_decades(pub_decades) -> list[int]:
    """Decades that get their own panel in teamsize-D-combined: the yaml list from DECADE_MIN
    on, at most 7. This picks panels only; it does not filter the sample."""
    return [int(d) for d in pub_decades if int(d) >= DECADE_MIN][:7]


def _teamsize_d_default_spec(cfg: dict) -> dict:
    """{window, pub_decades} from visualization.teamsize-D-default (the standalone 1D panel and
    the key numbers). pub_decades 'all' is None: every decade of the analysis sample."""
    raw = _disrupt_visualization_entry(cfg, 'teamsize-D-default')
    if isinstance(raw, list):
        if len(raw) != 1:
            raise ValueError(f'teamsize-D-default must hold exactly one entry, got {len(raw)}')
        raw = raw[0]
    window = _metric_field(raw or {}, 'citation_window')
    if not window:
        raise ValueError('disrupt.yaml visualization.teamsize-D-default needs citation_window')
    decades = raw.get('pub_decades')
    if decades is None or decades == 'all':
        decades = None
    else:
        decades = [_parse_pub_decade(d) for d in decades]
    return {'window': str(window), 'pub_decades': decades}


def _reflen_d_window(cfg: dict, source: str) -> str:
    """citation_window of *source* in visualization.reflen-D."""
    for item in _disrupt_visualization_entry(cfg, 'reflen-D') or []:
        if _metric_field(item, 'source') == source:
            window = _metric_field(item, 'citation_window')
            if not window:
                raise ValueError(f'reflen-D: {source} has no citation_window')
            return str(window)
    raise ValueError(f'disrupt.yaml visualization.reflen-D has no {source} entry')


def _validation_section(cfg: dict, key: str) -> dict:
    """Normalize validation-auc / validation-roc to {benchmarks, metrics}."""
    raw = _disrupt_visualization_entry(cfg, key) or cfg.get(key) or {}
    if isinstance(raw, list):
        return {'benchmarks': list(DEFAULT_VALIDATION_BENCHMARKS), 'metrics': raw}
    metrics = raw.get('metrics') or []
    if not metrics:
        metrics = [v for v in raw.values() if isinstance(v, dict) and 'source' in v]
    benchmarks = raw.get('benchmarks') or list(DEFAULT_VALIDATION_BENCHMARKS)
    return {'benchmarks': list(benchmarks), 'metrics': metrics}


def _metric_field(metric: dict, *keys: str, default=None):
    for key in keys:
        if key in metric and metric[key] is not None:
            return metric[key]
        spaced = key.replace('_', ' ')
        if spaced in metric and metric[spaced] is not None:
            return metric[spaced]
    return default


def _validation_window_from_config(cfg: dict, fallback: str = DEFAULT_WINDOW) -> str:
    for key in ('validation-auc', 'validation-roc'):
        for metric in _validation_section(cfg, key)['metrics']:
            window = _metric_field(metric, 'citation_window', 'citation window')
            if window and str(window).upper() != 'NA':
                return str(window)
    return fallback


# =============================================================================
# Shared helpers
# =============================================================================

# Team size is DISPLAYED on 1..9,10+ (matches Wu et al. 2019's main-figure range). The data's
# teamsize_group is the fine 15-bin TEAMSIZE scheme; _get_long_df() relabels it onto the display
# scheme at load time, so every weighted_marginal(['teamsize_group', ...]) below pools the >=10
# tail count-weighted with no per-function change. Defined inline (code/utils.py predates the
# SciSciNet utils' VISUALIZE_TEAMSIZE/collapse_map — this is the same mapping).
TEAMSIZE_LABELS = [str(i) for i in range(1, 10)] + ['10+']
TEAMSIZE_NUMERIC = list(range(1, 10)) + [10]     # '10+' tail -> lower bound (BinScheme convention)
_TEAMSIZE_MERGE = {lbl: '10+' for lbl in TEAMSIZE.LABELS if lbl not in TEAMSIZE_LABELS}
REFLEN_LABELS = OBSERVATIONAL_REFLEN.LABELS
_n_ts = len(TEAMSIZE_LABELS)
TEAMSIZE_COLORS = {lbl: CMAP_TEAMSIZE(i / max(_n_ts - 1, 1))
                   for i, lbl in enumerate(TEAMSIZE_LABELS)}

REFLEN_EXCLUDE = [str(i) for i in range(1, REFLEN_MIN)]
REFLEN_LABELS_FILTERED = [l for l in REFLEN_LABELS if l not in REFLEN_EXCLUDE]
REFLEN_NUMERIC_FILTERED = [n for l, n in zip(REFLEN_LABELS, OBSERVATIONAL_REFLEN.NUMERIC)
                           if l not in REFLEN_EXCLUDE]
REFLEN_BIN_WIDTHS_FILTERED = pd.Series(
    [high - low + 1 for low, high, lbl in OBSERVATIONAL_REFLEN.BIN_DEFS
     if lbl not in REFLEN_EXCLUDE],
    index=REFLEN_LABELS_FILTERED)

ALGORITHM2LABEL = {
    'nature2019': 'Original Disruption Index',
    'algo1': 'Single reference',
    'algo4': 'Unlinking team size and reference size',
    'shuffledDI': 'Shuffled citation network',
}
COMPONENT2LABEL = {
    'ita': r'$N_F$: Cites focal but not predecessor',
    'tau': r'$N_B$: Cites both focal and predecessor',
    'kappa': r'$N_R$: Cites predecessor but not focal',
}
COMPONENT2ABBR = {
    'ita': r'N_F',
    'tau': r'N_B',
    'kappa': r'N_R',
}
# Metric and component colors: visualization.colors in disrupt.yaml.
ALGORITHM2COLOR = dict(COLORS)
MARKERS = {
    'nature2019': 'o', 'algo1': 's', 'algo4': 'D', 'shuffledDI': 'p',
}


def _source_color(source: str) -> str:
    """Color of a validation source; sciscinet-builtin uses the yaml 'builtin' color."""
    key = 'builtin' if source == 'sciscinet-builtin' else source
    if key not in ALGORITHM2COLOR:
        raise KeyError(f'disrupt.yaml visualization.colors has no color for {key!r}')
    return ALGORITHM2COLOR[key]


# =============================================================================
# Data loading & aggregation
# =============================================================================

def weighted_marginal(long_df: pd.DataFrame, group_cols: list) -> pd.DataFrame:
    """Aggregate *-long.csv by group_cols using count-weighted mean and pooled std.

    Parameters
    ----------
    long_df : DataFrame with 4-level MultiIndex
        (domain, pub_decade, teamsize_group, reflen_group).
        Columns: mean_*, std_*, count.
    group_cols : list[str]
        Index level names to keep (e.g. ['teamsize_group']).

    Returns
    -------
    DataFrame indexed by group_cols with columns mean_*, std_*, count.
    """
    df = long_df.reset_index()
    n = df['count']

    stat_names = [c[5:] for c in long_df.columns if c.startswith('mean_')]

    # Build weighted columns
    for s in stat_names:
        mc = f'mean_{s}'
        sc = f'std_{s}'
        df[f'_wsum_{s}'] = n * df[mc]
        if sc in df.columns:
            df[f'_wsqsum_{s}'] = n * (df[sc] ** 2 + df[mc] ** 2)

    # Aggregate
    agg_spec = {'count': ('count', 'sum')}
    for s in stat_names:
        agg_spec[f'_wsum_{s}'] = (f'_wsum_{s}', 'sum')
        if f'std_{s}' in long_df.columns:
            agg_spec[f'_wsqsum_{s}'] = (f'_wsqsum_{s}', 'sum')
    g = df.groupby(group_cols).agg(**agg_spec)

    # Derive mean and pooled std
    N = g['count']
    for s in stat_names:
        g[f'mean_{s}'] = g[f'_wsum_{s}'] / N
        if f'_wsqsum_{s}' in g.columns:
            g[f'std_{s}'] = np.sqrt(np.maximum(
                g[f'_wsqsum_{s}'] / N - g[f'mean_{s}'] ** 2, 0))

    keep = ['count'] + [c for c in g.columns if c.startswith('mean_') or c.startswith('std_')]
    return g[keep]


def load_all_algorithm_stats(stat_folder: Path, algorithms: List[str], window: str = DEFAULT_WINDOW):
    """Load one long-CSV per algorithm for the chosen window. Returns {algo: {seed: {'long': df}}}
    (the seed level is kept for compatibility — every figure calls _get_long_df, which takes the
    first/only entry — so no figure body needs to change).

    Every algorithm reads the seed/replica-AVERAGED di-<algo>-<window>-long.csv from stat_folder
    under a single synthetic 'averaged' key.
    """

    def _load_native(algorithm: str):
        # Variant suffixes sit AFTER the window in Stage F filenames:
        # di-algo4-<window>-targetreflen-long.csv (algorithm key 'algo4-targetreflen').
        # shuffledDI (shuffled null) only exists at DI-inf (shuffled edges carry no real time), so it
        # always loads di-shuffledDI-diInf-long.csv regardless of the requested window.
        win = 'diInf' if algorithm == 'shuffledDI' else window
        if algorithm.endswith('-targetreflen'):
            base = algorithm[:-len('-targetreflen')]
            lf = stat_folder / f"di-{base}-{win}-targetreflen-long.csv"
        else:
            lf = stat_folder / f"di-{algorithm}-{win}-long.csv"
        if not lf.exists():
            logger.warning(f"[{algorithm}] missing {lf.name} in {stat_folder}")
            return {}
        return {'averaged': {'long': pd.read_csv(lf, index_col=[0, 1, 2, 3])}}

    all_stats = {}
    for algo in algorithms:
        if algo not in KNOWN_ALGORITHMS:
            logger.warning(f"[{algo}] not in KNOWN_ALGORITHMS; trying the Stage F naming anyway")
        all_stats[algo] = _load_native(algo)
    logger.info(f"Loaded data (window={window}):")
    for algo, seeds in all_stats.items():
        logger.info(f"  {algo}: {list(seeds.keys())}")
    return all_stats


def _get_long_df(all_stats, algo):
    """Get the long DataFrame for the first seed/replica of an algorithm.

    Rows with reflen_group < REFLEN_MIN are excluded. Publication decades after
    SAMPLE_DECADE_MAX are dropped. Earlier decades stay in the frame so pooled
    figures include them; decade-resolved figures apply DECADE_MIN themselves.
    """
    seeds = all_stats.get(algo, {})
    if not seeds:
        return None
    first_seed = list(seeds.keys())[0]
    long_df = seeds[first_seed].get('long')
    if long_df is not None:
        n_before = int(long_df['count'].sum())
        long_df = long_df[~long_df.index.get_level_values('reflen_group').isin(REFLEN_EXCLUDE)]
        n_after = int(long_df['count'].sum())
        logger.info(
            f"[{algo}] reflen filter (>= {REFLEN_MIN}): "
            f"{n_before:,} -> {n_after:,} papers "
            f"({n_before - n_after:,} excluded)")
        # Relabel index levels onto the DISPLAY schemes. Duplicate index rows are fine: every
        # downstream aggregation goes through weighted_marginal()'s count-weighted groupby, which
        # pools them correctly. (a) team size: fine 15-bin -> display 1..9,10+. (b) domain:
        # regrouped only if a code/disciplines.yaml exists; OpenAlex's coarse domains normally
        # pass through unchanged (DISCIPLINE2GROUP is empty).
        long_df = long_df.rename(index=_TEAMSIZE_MERGE, level='teamsize_group')
        long_df = long_df.rename(
            index=lambda d: DISCIPLINE2GROUP.get(d, d), level='domain')
        long_df = _apply_sample_year_filter(long_df, algo)
    return long_df


def _apply_sample_year_filter(long_df: pd.DataFrame, algo: str) -> pd.DataFrame:
    """Keep pub_decade <= SAMPLE_DECADE_MAX. Pre-1950 rows stay for pooled figures."""
    if long_df is None or 'pub_decade' not in list(long_df.index.names):
        return long_df
    decade = long_df.index.get_level_values('pub_decade').astype(int)
    keep = decade <= SAMPLE_DECADE_MAX
    n_before = int(long_df['count'].sum())
    out = long_df[keep]
    n_after = int(out['count'].sum())
    decade_kept = out.index.get_level_values('pub_decade').astype(int)
    n_pre = int(out['count'].to_numpy()[np.asarray(decade_kept < DECADE_MIN)].sum()) if len(out) else 0
    logger.info(
        f"[{algo}] sample years (<= {SAMPLE_YEAR_MAX}, "
        f"pub_decade <= {SAMPLE_DECADE_MAX}s): "
        f"{n_before:,} -> {n_after:,} papers "
        f"({n_before - n_after:,} excluded); "
        f"pre-1950 kept in pooled sample: {n_pre:,}")
    return out


# How many Stage E replicates each replicated algorithm's averaged long-CSV must be built from.
# Stage F aggregates every replicate folder independently and averages the grouped tables
# (average_across_seeds), recording the contributing count per group as n_seeds. The shuffled
# null is the one the manuscript makes a claim about, so a mismatch is worth a loud warning
# rather than a silently thinner average.
EXPECTED_REPLICAS = {'shuffledDI': 10}


def _log_replica_provenance(long_df, algorithm: str):
    """Log how many Stage E replicates back a replica-averaged long-CSV, warning on mismatch."""
    expected = EXPECTED_REPLICAS.get(algorithm)
    if expected is None or long_df is None or 'n_seeds' not in long_df.columns:
        return
    counts = long_df['n_seeds'].value_counts().sort_index()
    logger.info(f"[{algorithm}] replica provenance: n_seeds distribution over "
                f"{len(long_df):,} groups -> {counts.to_dict()}")
    if not (long_df['n_seeds'] == expected).all():
        logger.warning(f"[{algorithm}] expected every group to average {expected} replicas, "
                       f"but n_seeds takes values {sorted(counts.index.tolist())}")


def _rotate_rightmost_xticklabels(ax, threshold=2):
    for label in ax.get_xticklabels():
        if len(label.get_text()) > threshold:
            label.set_rotation(45)
            label.set_ha('right')


def _align_rightmost_xticklabels(ax, threshold=2, ha='left'):
    """Keep the rightmost tick label (e.g. 10+) upright; *ha* is the horizontal alignment."""
    for label in ax.get_xticklabels():
        if len(label.get_text()) > threshold:
            label.set_rotation(0)
            label.set_ha(ha)


def _add_yaxis_break_marks(ax_top, ax_bot, d=0.015):
    """Diagonal break marks on the left spine of a vertical broken y-axis.

    Only the left spine is marked: savefig() hides the right spine, so marks there would float.
    *d* is in axes coords, so it is rescaled per panel to keep both marks the same visual size."""
    for ax, y in ((ax_top, 0.0), (ax_bot, 1.0)):
        height = ax.get_position().height
        dy = d * ax_top.get_position().height / height
        ax.plot((-d, +d), (y - dy, y + dy), transform=ax.transAxes,
                color='k', clip_on=False, linewidth=1)


def _plot_teamsize_reflen_broken_y(fig, ts_df, *, color='black', marker='o', label=None):
    """Team size (x) vs mean reference count (y).

    Broken y-axis hides the empty [0,28] span: a thin bottom panel carries the 0 baseline
    tick, the top panel spans [28,42] with ticks at 30/35/40."""
    from matplotlib.gridspec import GridSpec

    gs = GridSpec(2, 1, figure=fig, height_ratios=[14, 1], hspace=0.05)
    ax_hi = fig.add_subplot(gs[0, 0])
    ax_lo = fig.add_subplot(gs[1, 0], sharex=ax_hi)

    x = np.arange(len(ts_df))
    y = ts_df['mean_reflen'].values.astype(float)
    yerr = ts_df['std_reflen'].values / np.sqrt(ts_df['count'].values)

    ax_hi.errorbar(x, y, yerr=yerr, fmt=marker + '-', color=color, linewidth=LW,
                   alpha=0.5, capsize=3, markersize=6, label=label)

    ax_lo.set_ylim(0, 1)
    ax_hi.set_ylim(28, 42)
    ax_lo.set_yticks([0])
    ax_hi.set_yticks([30, 35, 40])

    ax_lo.set_xticks(x)
    ax_lo.set_xticklabels(TEAMSIZE_LABELS)
    ax_hi.tick_params(axis='x', which='both', bottom=False, labelbottom=False)

    ax_hi.spines['bottom'].set_visible(False)
    ax_lo.spines['top'].set_visible(False)
    ax_hi.tick_params(axis='y', top=False)
    _add_yaxis_break_marks(ax_hi, ax_lo)

    ax_lo.set_xlabel('Team Size')
    fig.supylabel('Reference Count')
    _align_rightmost_xticklabels(ax_lo, ha='center')
    ax_hi.grid(alpha=0.25, linewidth=0.4)
    ax_lo.grid(alpha=0.25, linewidth=0.4)
    return ax_hi, ax_lo


def _plot_teamsize_reflen_broken_y_at(fig, subplotspec, ts_df, *,
                                      color='black', marker='o', label=None,
                                      hi_ylim=(28, 42),
                                      hi_yticks=(30, 35, 40)):
    """Same broken-y team size vs mean reference count panel as _plot_teamsize_reflen_broken_y,
    but drawn into one *subplotspec* of a larger figure instead of owning the whole figure.

    Kept separate from _plot_teamsize_reflen_broken_y (which uses a figure-wide GridSpec and
    fig.supylabel, both unusable inside a combined figure) so the standalone
    <date>-<tag>-teamsize-reflen.pdf output is unaffected."""
    gs = subplotspec.subgridspec(2, 1, height_ratios=[14, 1], hspace=0.05)
    ax_hi = fig.add_subplot(gs[0, 0])
    ax_lo = fig.add_subplot(gs[1, 0], sharex=ax_hi)

    x = np.arange(len(ts_df))
    y = ts_df['mean_reflen'].values.astype(float)
    yerr = ts_df['std_reflen'].values / np.sqrt(ts_df['count'].values)

    ax_hi.errorbar(x, y, yerr=yerr, fmt=marker + '-', color=color, linewidth=LW,
                   alpha=0.5, capsize=3, markersize=6, label=label)

    ax_lo.set_ylim(0, 1)
    ax_hi.set_ylim(*hi_ylim)
    ax_lo.set_yticks([0])
    ax_hi.set_yticks(list(hi_yticks))

    ax_lo.set_xticks(x)
    ax_lo.set_xticklabels(TEAMSIZE_LABELS)
    ax_hi.tick_params(axis='x', which='both', bottom=False, labelbottom=False)

    ax_hi.spines['bottom'].set_visible(False)
    ax_lo.spines['top'].set_visible(False)
    ax_hi.tick_params(axis='y', top=False)
    _add_yaxis_break_marks(ax_hi, ax_lo)

    ax_lo.set_xlabel('Team Size')
    # One ylabel for the pair, placed at the visual centre of the 14:1 split (y is in ax_hi
    # coords, where 0 is the break).
    ax_hi.set_ylabel('Reference Count', y=(14 - 1) / (2 * 14))
    _align_rightmost_xticklabels(ax_lo, ha='center')
    ax_hi.grid(alpha=0.25, linewidth=0.4)
    ax_lo.grid(alpha=0.25, linewidth=0.4)

    hidden = y[(y < hi_ylim[0]) | (y > hi_ylim[1])]
    if hidden.size:
        logger.warning(f"teamsize-reflen: {hidden.size} point(s) fall outside the panel "
                       f"(e.g. {hidden[0]:.3g}) — widen hi_ylim")
    return ax_hi, ax_lo


def _plot_reflen_N_broken_y(fig, subplotspec, x, rl_df, *,
                            lo_ylim=(1E0, 1E2), hi_ylim=(1E4, 5E6),
                            components=('kappa', 'ita', 'tau')):
    """Reference count (x, log) vs mean N_R / N_F / N_B (y, log), on a broken y-axis.

    N_R sits at 1E4-1E6 while N_F/N_B sit at 1E0-1E2, so a single axis is empty in between.
    *subplotspec* is split into two panels; every series is drawn on both and clipped by that
    panel's ylim, so the break is set once through *lo_ylim* / *hi_ylim*. Panel heights follow
    the decade spans, keeping one decade the same length in both. The top panel's extra
    headroom above N_R is where the legend goes."""
    hi_decades = float(np.log10(hi_ylim[1] / hi_ylim[0]))
    lo_decades = float(np.log10(lo_ylim[1] / lo_ylim[0]))
    gs = subplotspec.subgridspec(2, 1, height_ratios=[hi_decades, lo_decades], hspace=0.06)
    ax_hi = fig.add_subplot(gs[0, 0])
    ax_lo = fig.add_subplot(gs[1, 0], sharex=ax_hi)

    for comp in components:
        for ax in (ax_hi, ax_lo):
            ax.plot(x, rl_df[f'mean_{comp}'], color=ALGORITHM2COLOR[comp], linewidth=LW,
                    alpha=0.5, label=COMPONENT2LABEL[comp])

    values = rl_df[[f'mean_{c}' for c in components]].to_numpy(dtype=float).ravel()
    hidden = values[~(((values >= lo_ylim[0]) & (values <= lo_ylim[1]))
                      | ((values >= hi_ylim[0]) & (values <= hi_ylim[1])))]
    if hidden.size:
        logger.warning(f"reflen-N: {hidden.size} point(s) fall outside the two panels "
                       f"(e.g. {hidden[0]:.3g}) — widen lo_ylim/hi_ylim")

    ax_hi.set(xscale='log', yscale='log', ylim=hi_ylim)
    ax_lo.set(xscale='log', yscale='log', ylim=lo_ylim)
    ax_hi.tick_params(axis='x', which='both', bottom=False, labelbottom=False)
    ax_hi.spines['bottom'].set_visible(False)
    ax_lo.spines['top'].set_visible(False)
    ax_hi.spines[['top', 'right']].set_visible(False)
    ax_lo.spines['right'].set_visible(False)
    _add_yaxis_break_marks(ax_hi, ax_lo)

    ax_lo.set_xlabel('Reference Count')
    # One ylabel for the pair. y is in ax_hi coords, where 0 is the break, so this offset puts
    # the label at the visual centre of the two panels.
    ax_hi.set_ylabel('Number of citing papers',
                     y=(hi_decades - lo_decades) / (2 * hi_decades))
    handles, labels = ax_lo.get_legend_handles_labels()
    ax_hi.legend(handles[:len(components)], labels[:len(components)],
                 frameon=False, loc='upper left')
    return ax_hi, ax_lo


def _scale_ax_elements(ax, factor):
    """Post-hoc scale of line widths, marker sizes, and font sizes on *ax* and its twin axes."""
    bbox = ax.get_position().bounds
    target_axes = [a for a in ax.figure.axes
                   if np.allclose(a.get_position().bounds, bbox)]

    base = float(plt.rcParams['font.size'])

    for a in target_axes:
        for line in a.get_lines():
            line.set_linewidth(line.get_linewidth() * factor)
            line.set_markersize(line.get_markersize() * factor)
        for coll in a.collections:
            if hasattr(coll, 'get_linewidths'):
                coll.set_linewidths([w * factor for w in coll.get_linewidths()])

        a.xaxis.label.set_fontsize(base * factor)
        a.yaxis.label.set_fontsize(base * factor)
        if a.title.get_text():
            a.title.set_fontsize(base * 1.2 * factor)
        a.tick_params(axis='both', labelsize=base * factor)

        legend = a.get_legend()
        if legend:
            for text in legend.get_texts():
                text.set_fontsize(base * factor)
            handles = getattr(legend, 'legend_handles',
                              getattr(legend, 'legendHandles', []))
            for handle in handles:
                if hasattr(handle, 'set_linewidth'):
                    handle.set_linewidth(handle.get_linewidth() * factor)
                if hasattr(handle, 'set_markersize'):
                    handle.set_markersize(handle.get_markersize() * factor)


def _add_panel_label(ax, key, fontsize=float(plt.rcParams['font.size']), x_offset=-0.05, y_offset=.02):
    """Add a bold letter label (e.g. 'A') outside the top-left corner of *ax*."""
    label = key.upper() if SUBPLOT_LABEL_CASE == 'upper' else key.lower()
    ax.text(x_offset, 1 + y_offset, label, transform=ax.transAxes,
            fontsize=fontsize,
            fontweight='bold', va='bottom', ha='right')


def _add_panel_labels(axes, fontsize=float(plt.rcParams['font.size']),
                      x_offset=-0.05, y_offset=.02):
    """Add bold panel letters (A, B, C, …) in order to each axis in *axes*."""
    letters = (string.ascii_uppercase if SUBPLOT_LABEL_CASE == 'upper'
               else string.ascii_lowercase)
    if isinstance(axes, np.ndarray):
        ax_list = list(axes.flat)
    else:
        ax_list = list(axes)
    for i, ax in enumerate(ax_list):
        _add_panel_label(ax, letters[i], fontsize=fontsize,
                         x_offset=x_offset, y_offset=y_offset)


def _add_panel_labels_aligned(axes, fontsize=float(plt.rcParams['font.size']),
                              x_offset=-0.05, y_offset=.02, case='lower'):
    """Lowercase (by default) panel letters at a *shared* figure-y, clamped to [0, 1].

    After constrained_layout has run, freeze the engine and write the letters in
    figure coordinates along the highest axes top. y is clipped to 1 so the letters
    stay on the canvas; at y==1 they hang down (`va='top'`).
    """
    ax_list = list(axes.flat) if isinstance(axes, np.ndarray) else list(axes)
    fig = ax_list[0].figure
    fig.canvas.draw()
    if hasattr(fig, 'set_layout_engine'):
        fig.set_layout_engine(None)
    positions = [ax.get_position() for ax in ax_list]
    y1 = max(p.y1 for p in positions)
    ref_h = max(p.height for p in positions)
    y = min(y1 + y_offset * ref_h, 1.0)
    va = 'top'# if y >= 1.0 - 1e-9 else 'bottom'
    letters = string.ascii_lowercase if case == 'lower' else string.ascii_uppercase
    logger.info(f"panel letters (figure coords): y={y:.4f} va={va} "
                f"(axes y1={y1:.4f}, pad={y_offset * ref_h:.4f})")
    for i, pos in enumerate(positions):
        x = min(max(pos.x0 + x_offset * pos.width, 0.0), 1.0)
        fig.text(x, y, letters[i], fontsize=fontsize, fontweight='bold',
                 va=va, ha='right', transform=fig.transFigure)


# =============================================================================
# Visualize: Reflen distribution, D_percentile by team size
# =============================================================================

def visualize_teamsize_D_percentile(stat_folder: Path = DEFAULT_STAT_FOLDER,
                                    algorithms: List[str] = ['nature2019', 'algo1', 'algo4',
                                                             'shuffledDI'],
                                    all_stats=None,
                                    decade: int | None = None,
                                    domain: str | None = None,
                                    ax=None):
    if all_stats is None:
        all_stats = load_all_algorithm_stats(stat_folder, algorithms)

    decade_suffix = f'-{_decade_label(decade)}' if decade is not None else ''
    domain_suffix = f'-{domain.replace(" ", "_")}' if domain is not None else ''
    title_parts = [f'{domain}' if domain else '', _decade_label(decade) if decade else '']
    title = ' / '.join(p for p in title_parts if p) or None

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(8, 4))
    for algo in algorithms:
        long_df = _get_long_df(all_stats, algo)
        if long_df is None:
            continue
        if domain is not None:
            long_df = long_df[long_df.index.get_level_values('domain') == domain]
        if decade is not None:
            long_df = long_df[long_df.index.get_level_values('pub_decade') == decade]
        ts_df = weighted_marginal(long_df, ['teamsize_group']).reindex(TEAMSIZE_LABELS)
        x = range(len(ts_df))
        ax.errorbar(x, 100 - ts_df['mean_D_percentile'],
                    yerr=ts_df['std_D_percentile'] / np.sqrt(ts_df['count']),
                    label=ALGORITHM2LABEL[algo], linewidth=LW, alpha=0.5,
                    color=ALGORITHM2COLOR.get(algo, 'gray'),
                    marker=MARKERS.get(algo, 'o'), capsize=3, markersize=6)
    ax.set(xlabel='Team Size',
           ylabel='Mean disruption percentile \n(higher = more disruptive)',
           xticks=range(len(TEAMSIZE_LABELS)), xticklabels=TEAMSIZE_LABELS)
    ax.legend(loc='lower left', frameon=False)
    if title:
        ax.set_title(title)
    if _save:
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-teamsize-D-percentile{decade_suffix}{domain_suffix}.pdf')

def _plot_teamsize_D_1d_panel(ax, long_df, corner_text: str = '', linewidth: float = LW,
                              rightmost_xtick: str = 'rotate'):
    """One 1D (algo1) D-vs-teamsize panel on a single axis (no dual-axis: the combined figure
    no longer reports nature2019, user 2026-07-16). Returns the aggregated frame (or None).

    *rightmost_xtick* styles the long last label (10+): ``rotate``,
    ``left-aligned``, or ``center-aligned``.
    """
    ts_df = weighted_marginal(long_df, ['teamsize_group']).reindex(TEAMSIZE_LABELS)
    if ts_df['count'].fillna(0).sum() == 0:
        ax.axis('off')
        return None
    x = np.arange(len(TEAMSIZE_LABELS))
    ax.errorbar(x, ts_df['mean_D'].values,
                yerr=ts_df['std_D'].values / np.sqrt(ts_df['count'].values),
                color=ALGORITHM2COLOR['algo1'], linewidth=linewidth, alpha=0.7,
                marker=MARKERS['algo1'], capsize=3, markersize=6)
    ax.set(xticks=x, xticklabels=TEAMSIZE_LABELS, xlabel='Team Size',
           ylabel='Average disruption (1D)')
    if rightmost_xtick == 'rotate':
        _rotate_rightmost_xticklabels(ax)
    elif rightmost_xtick == 'left-aligned':
        _align_rightmost_xticklabels(ax, ha='left')
    elif rightmost_xtick == 'center-aligned':
        _align_rightmost_xticklabels(ax, ha='center')
    else:
        raise ValueError(
            f"rightmost_xtick must be 'rotate', 'left-aligned', or 'center-aligned'; "
            f"got {rightmost_xtick!r}")
    if corner_text:
        import textwrap
        wrapped = textwrap.fill(corner_text, width=18)   # long discipline-group names -> 2-3 lines
        ax.text(0.03, 0.95, wrapped, transform=ax.transAxes,
                fontsize=12, fontweight='bold', va='top', ha='left')
    return ts_df


def visualize_teamsize_D_merged(stat_folder: Path = DEFAULT_STAT_FOLDER,
                                algorithm: str = 'algo1',
                                all_stats=None,
                                window: str = DEFAULT_WINDOW,
                                pub_decades: list | None = None,
                                filename_suffix: str = ''):
    """fig:debiased_result (teamsize-D-combined-diInf) — 1D-only 4×6 mosaic.

    The unrestricted window only. Finite windows are
    visualize_teamsize_D_combined_windows.

    4 rows × 6 columns. Main (a) spans rows 1–4, cols 1–3. The eleven small
    panels fill columns 4–6 in row-major order: four domains, then up to seven
    decades (b c d / e f g / h i j / k l, last cell empty). Y-axes are
    independent (sharey=False). Shorter windows turn off trailing decade cells.

    Column widths [4, 4, 4, 3, 3, 3] and equal row heights make both the main
    panel (3 cols × 4 rows) and every small cell 3:4 (width:height). Reports
    ONLY algo1 (1D). Panel a and the domain panels use the whole sample of *window*
    (citation_window_based_analysis in disrupt.yaml, pre-1950 included). *pub_decades*
    (at most 7, all >= 1950) only picks the decade panels; without it, the first seven
    decades from 1950 in the sample."""
    if window != DEFAULT_WINDOW:
        raise ValueError(
            f'visualize_teamsize_D_merged draws the main-text figure at {DEFAULT_WINDOW} only; '
            f'finite citation windows are visualize_teamsize_D_combined_windows (got {window})')
    if all_stats is None:
        all_stats = load_all_algorithm_stats(stat_folder, [algorithm], window=window)
    long_df = _get_long_df(all_stats, algorithm)
    if long_df is None:
        return
    cap = WINDOW_SAMPLE_CAP[window]
    if cap is not None:
        long_df = long_df[long_df.index.get_level_values('pub_decade').astype(int) <= cap]
    present = sorted({int(d) for d in long_df.index.get_level_values('pub_decade')})
    decades = (_panel_decades(pub_decades) if pub_decades
               else [d for d in present if d >= DECADE_MIN][:7])
    beyond = [d for d in decades if d not in present]
    if beyond:
        raise ValueError(f'teamsize-D-combined {window}: decade panels {beyond} are outside '
                         f'its citation_window_based_analysis sample')
    logger.info(f'teamsize-D-combined{filename_suffix}: panel a sample {window} '
                f'pub_decade<={cap or SAMPLE_DECADE_MAX} (pre-1950 included), '
                f'n={int(long_df["count"].sum()):,}; decade panels {decades}')

    present = set(long_df.index.get_level_values('domain').unique())
    disciplines = ([g for g in DISCIPLINE_GROUP_ORDER if g in present] or sorted(present))[:4]
    domain_keys = list('bcde')
    decade_keys = list('fghijkl')

    SCALE = 2
    title_fontsize = 12
    label_fontsize = 16
    # Small panels are row-major: disciplines b–e, then decades f–l.
    mosaic = [
        ['a', 'a', 'a', 'b', 'c', 'd'],
        ['a', 'a', 'a', 'e', 'f', 'g'],
        ['a', 'a', 'a', 'h', 'i', 'j'],
        ['a', 'a', 'a', 'k', 'l', '.'],
    ]
    # 5.25 : 4 = (3+3*0.75) : 4, so the figure itself stays landscape.
    fig, axes = plt.subplot_mosaic(
        mosaic, figsize=(15.75, 12), sharey=False,
        gridspec_kw=dict(width_ratios=[4, 4, 4, 3, 3, 3],
                         height_ratios=[1, 1, 1, 1],
                         wspace=0.42, hspace=0.38),
    )
    slopes = {}

    # Main panel (a)
    ts = _plot_teamsize_D_1d_panel(axes['a'], long_df, linewidth=LW,
                                   rightmost_xtick='center-aligned')
    if ts is not None:
        slopes['overall'] = stats.linregress(np.arange(len(ts)), ts['mean_D'].values).slope
    _scale_ax_elements(axes['a'], SCALE)
    _add_panel_label(axes['a'], 'a', fontsize=label_fontsize, x_offset=-0.10, y_offset=0.00)

    # Domain panels (b–e)
    for key, domain in zip(domain_keys, disciplines):
        sub = long_df[long_df.index.get_level_values('domain') == domain]
        ts = _plot_teamsize_D_1d_panel(axes[key], sub, rightmost_xtick='left-aligned')
        if ts is not None:
            slopes[domain] = stats.linregress(np.arange(len(ts)), ts['mean_D'].values).slope
        axes[key].text(0.05, 0.95, domain.replace(' ', '\n'), transform=axes[key].transAxes,
                       fontsize=title_fontsize, fontweight='bold', va='top', ha='left')
        _add_panel_label(axes[key], key, fontsize=label_fontsize, x_offset=-0.3)

    for key in domain_keys[len(disciplines):]:
        axes[key].axis('off')

    # Decade panels (f–l). The empty cell stays off; shorter windows turn more cells off.
    for key, decade in zip(decade_keys, decades):
        sub = long_df[long_df.index.get_level_values('pub_decade').astype(int) == decade]
        ts = _plot_teamsize_D_1d_panel(axes[key], sub, rightmost_xtick='left-aligned')
        if ts is not None:
            slopes[_decade_label(decade)] = stats.linregress(np.arange(len(ts)), ts['mean_D'].values).slope
        axes[key].text(0.05, 0.95, _decade_label(decade), transform=axes[key].transAxes,
                       fontsize=title_fontsize, fontweight='bold', va='top', ha='left')
        _add_panel_label(axes[key], key, fontsize=label_fontsize, x_offset=-0.3)

    for key in decade_keys[len(decades):]:
        axes[key].axis('off')

    for name, slope in slopes.items():
        logger.info(f"teamsize-D-combined{filename_suffix} [{name}] 1D slope={slope:.4e}")

    # Main-panel fonts are scaled ×2, so the xlabel needs more canvas than the
    # small panels. Keep the grid ratios; only pad the figure margin.
    fig.subplots_adjust(left=0.07, right=0.99, top=0.96, bottom=0.07)
    savefig(fig, filename=ROOT / f'visualization/{_figure_date()}-{SOURCE_TAG}-teamsize-D-combined{filename_suffix}.pdf',
            hide_right_spine=True, tight_layout=False)


_COMBINED_WINDOWS = ('di2', 'di5', 'di10', 'di20', 'di30')
# Panel size is 68% of the cell that fit SI text width at the main-text small-panel
# aspect (measured 1.533 in by 2.078 in). Fixed point sizes then read heavier.
_COMBINED_WINDOWS_PANEL_W = 0.68 * (6.5 - 0.70 - 0.12) / (5 + 0.58 * 4)
_COMBINED_WINDOWS_PANEL_WH = 1.533 / 2.078
_COMBINED_WINDOWS_LW = 1.0
_COMBINED_WINDOWS_ALL_LW = 2.0
_COMBINED_WINDOWS_MARKER = 2.5
_COMBINED_WINDOWS_TICK = 6
_COMBINED_WINDOWS_LABEL = 7
_COMBINED_WINDOWS_XSHOWN = {'1', '5', '10+'}
_COMBINED_WINDOWS_YLABEL = 'Mean One-Reference Disruption Index'


def _combined_windows_extent(fig, artist, renderer):
    bb = artist.get_window_extent(renderer)
    inv = fig.transFigure.inverted()
    x0, y0 = inv.transform((bb.x0, bb.y0))
    x1, y1 = inv.transform((bb.x1, bb.y1))
    return x0, y0, x1, y1


def _combined_windows_ytick_overhang(label: str) -> float:
    """Inches from the y-tick text's left edge to the axes spine."""
    fig = plt.figure(figsize=(3, 2))
    ax = fig.add_axes([0.45, 0.2, 0.5, 0.7])
    ax.plot([0, 1], [0, 1])
    ax.set_yticks([0.1, 0.2, 0.3])
    ax.set_yticklabels([label, label, label])
    ax.tick_params(axis='y', labelsize=_COMBINED_WINDOWS_TICK, length=2.0, width=0.5, pad=1)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    left = min(_combined_windows_extent(fig, tick, renderer)[0] for tick in ax.get_yticklabels())
    overhang = (ax.get_position().x0 - left) * fig.get_figwidth()
    plt.close(fig)
    return overhang


def _combined_windows_ytick_format(step: float) -> str:
    if step >= 0.0095:
        return '%.2f'
    if step >= 0.00095:
        return '%.3f'
    return '%.4f'


def _combined_windows_tight_ylim(lo: float, hi: float) -> tuple[float, float]:
    """Limits just outside the data, so the curve fills the panel."""
    if not np.isfinite(lo) or not np.isfinite(hi):
        raise ValueError(f'non-finite y range {(lo, hi)}')
    if hi < lo:
        lo, hi = hi, lo
    span = hi - lo
    if span <= 0:
        span = max(abs(hi), 1e-3) * 0.2
        lo, hi = hi - span / 2, hi + span / 2
    pad = 0.04 * span
    return lo - pad, hi + pad


def _combined_windows_even_three(ticks: list[float]):
    values = np.asarray(ticks, dtype=float)
    best = None
    mid = float(values.mean()) if len(values) else 0.0
    for stride in range(1, len(values)):
        for start in range(len(values)):
            idx = [start, start + stride, start + 2 * stride]
            if idx[-1] >= len(values):
                continue
            cand = values[idx]
            if abs((cand[1] - cand[0]) - (cand[2] - cand[1])) > 1e-8:
                continue
            score = (-(cand[-1] - cand[0]), abs(float(cand.mean()) - mid))
            if best is None or score < best[0]:
                best = (score, cand.copy())
    return None if best is None else best[1]


def _combined_windows_three_ticks(ylo: float, yhi: float) -> np.ndarray:
    """Exactly three nice ticks inside [ylo, yhi], without stretching the limits."""
    span = yhi - ylo
    if span <= 0:
        raise ValueError(f'empty view {(ylo, yhi)}')
    mag = 10 ** np.floor(np.log10(span / 2))
    best = None
    for scale in (0.01, 0.1, 1, 10):
        for mult in (1, 2, 2.5, 5, 10):
            step = mult * mag * scale
            if not (span / 12 <= step <= span / 2.05):
                continue
            start = np.ceil(ylo / step - 1e-9) * step
            ticks = []
            t = start
            while t <= yhi + step * 1e-9:
                if ylo + 0.02 * span <= t <= yhi - 0.02 * span:
                    ticks.append(float(t))
                t += step
            chosen = _combined_windows_even_three(ticks)
            if chosen is None:
                continue
            cover = (chosen[-1] - chosen[0]) / span
            score = abs(cover - 0.72)
            if best is None or score < best[0] - 1e-9:
                best = (score, chosen)
    if best is not None:
        return best[1]
    return np.linspace(ylo, yhi, 5)[1:4]


def _combined_windows_style(ax, ts, *, labelbottom: bool, linewidth: float) -> None:
    x = np.arange(len(TEAMSIZE_LABELS))
    y = ts['mean_D'].to_numpy(dtype=float)
    count = ts['count'].to_numpy(dtype=float)
    std = ts['std_D'].to_numpy(dtype=float)
    with np.errstate(divide='ignore', invalid='ignore'):
        yerr = std / np.sqrt(count)
    yerr_plot = np.where(np.isfinite(yerr), yerr, 0.0)
    ax.errorbar(
        x, y, yerr=yerr_plot,
        color=ALGORITHM2COLOR['algo1'], linewidth=linewidth, alpha=0.85,
        marker=MARKERS['algo1'], markersize=_COMBINED_WINDOWS_MARKER,
        capsize=1.0, elinewidth=0.5,
    )
    ax.set_xlim(-0.6, len(x) - 0.4)
    labels = [lbl if lbl in _COMBINED_WINDOWS_XSHOWN else '' for lbl in TEAMSIZE_LABELS]
    ax.set_xticks(x)
    ax.set_xticklabels(labels if labelbottom else [''] * len(x))
    ax.tick_params(axis='both', labelsize=_COMBINED_WINDOWS_TICK, length=2.0, width=0.5, pad=1)
    finite = np.isfinite(y)
    if not finite.any():
        raise RuntimeError('panel has no finite mean')
    base = y[finite]
    err = yerr[finite]
    ok = np.isfinite(err)
    low = np.where(ok, base - err, base)
    high = np.where(ok, base + err, base)
    y0, y1 = _combined_windows_tight_ylim(float(np.min(low)), float(np.max(high)))
    ticks = _combined_windows_three_ticks(y0, y1)
    ax.set_yticks(ticks)
    ax.set_ylim(y0, y1)
    ax.yaxis.set_major_formatter(FormatStrFormatter(_combined_windows_ytick_format(float(ticks[1] - ticks[0]))))
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    for spine in ax.spines.values():
        spine.set_linewidth(0.5)


def _combined_windows_corner(key) -> str:
    if key == 'all':
        return 'All'
    if isinstance(key, int):
        return f'{key}s'
    return str(key).replace(' ', '\n')


def _combined_windows_subset(long_df, key):
    if key == 'all':
        return long_df
    if isinstance(key, int):
        decade = long_df.index.get_level_values('pub_decade').astype(int)
        return long_df[decade == key]
    return long_df[long_df.index.get_level_values('domain') == key]


def _combined_windows_curve(long_df):
    ts = weighted_marginal(long_df, ['teamsize_group']).reindex(TEAMSIZE_LABELS)
    if ts['count'].fillna(0).sum() == 0:
        return None
    return ts


def visualize_teamsize_D_combined_windows(stat_folder: Path = DEFAULT_STAT_FOLDER,
                                          algorithm: str = 'algo1'):
    """Finite-window SI figure: 5 citation-window rows by 12 subset columns.

    Rows are di2, di5, di10, di20, di30. Columns are the pooled sample, four
    domains, and seven decades (1950s–2010s); a decade the window cannot observe
    is left empty. Decade lists and the sample cap come from
    visualization.teamsize-D-combined and citation_window_based_analysis.
    The unrestricted window stays in visualize_teamsize_D_merged.
    """
    specs = {item['window']: item['pub_decades']
             for item in _teamsize_d_combined_specs(DISRUPT_CFG)}
    missing = [w for w in _COMBINED_WINDOWS if w not in specs]
    if missing:
        raise ValueError(f'visualization.teamsize-D-combined has no entry for {missing}')
    frames = {}
    decades_by_window = {}
    for window in _COMBINED_WINDOWS:
        all_stats = load_all_algorithm_stats(stat_folder, [algorithm], window=window)
        long_df = _get_long_df(all_stats, algorithm)
        if long_df is None:
            raise FileNotFoundError(f'missing {algorithm} {window} in {stat_folder}')
        cap = WINDOW_SAMPLE_CAP[window]
        if cap is not None:
            decade = long_df.index.get_level_values('pub_decade').astype(int)
            long_df = long_df[decade <= cap]
        decades = _panel_decades(specs[window])
        present = {int(d) for d in long_df.index.get_level_values('pub_decade')}
        beyond = [d for d in decades if d not in present]
        if beyond:
            raise ValueError(f'teamsize-D-combined-windows {window}: decade panels {beyond} '
                             f'are outside its citation_window_based_analysis sample')
        frames[window] = long_df
        decades_by_window[window] = decades
        logger.info(f'teamsize-D-combined-windows {window}: n={int(long_df["count"].sum()):,}; '
                    f'decade panels {decades}')

    present_domains = set(frames['di2'].index.get_level_values('domain').unique())
    disciplines = ([g for g in DISCIPLINE_GROUP_ORDER if g in present_domains]
                   or sorted(present_domains))[:4]
    if len(disciplines) != 4:
        raise RuntimeError(f'expected 4 disciplines, got {disciplines}')
    all_decades = sorted({d for decades in decades_by_window.values() for d in decades})
    groups = [['all'], list(disciplines), list(all_decades)]
    keys = [key for group in groups for key in group]
    if len(keys) != 12:
        raise RuntimeError(f'expected 12 subset columns, got {keys}')

    inner_wspace = 0.58
    inner_units = [len(group) + (len(group) - 1) * inner_wspace for group in groups]
    hspace = 0.36
    panel_w = _COMBINED_WINDOWS_PANEL_W
    panel_h = panel_w / _COMBINED_WINDOWS_PANEL_WH
    label_overhang = _combined_windows_ytick_overhang('0.15')
    rect_pad = 0.012
    axes_gap_in = 0.094 + label_overhang + 2 * rect_pad + 0.02
    outer_wspace = axes_gap_in / ((sum(inner_units) / len(groups)) * panel_w)
    left_in, right_in, top_in, bottom_in = 0.55, 0.78, 0.14, 0.36
    col_div = len(groups) + outer_wspace * (len(groups) - 1)
    fig_w = panel_w * sum(inner_units) * col_div / len(groups) + left_in + right_in
    fig_h = panel_h * (len(_COMBINED_WINDOWS) + hspace * (len(_COMBINED_WINDOWS) - 1)) + top_in + bottom_in
    fig = plt.figure(figsize=(fig_w, fig_h), facecolor='white')
    outer = GridSpec(
        len(_COMBINED_WINDOWS), len(groups), figure=fig, width_ratios=inner_units,
        hspace=hspace, wspace=outer_wspace,
        left=left_in / fig_w, right=1 - right_in / fig_w,
        top=1 - top_in / fig_h, bottom=bottom_in / fig_h,
    )

    grid = {}
    n_panels = 0
    flat_col = 0
    for g, group in enumerate(groups):
        for r, window in enumerate(_COMBINED_WINDOWS):
            inner = outer[r, g].subgridspec(1, len(group), wspace=inner_wspace)
            for i, key in enumerate(group):
                ax = fig.add_subplot(inner[0, i])
                grid[(r, flat_col + i)] = ax
                ax.set_facecolor('none')
                if isinstance(key, int) and key not in decades_by_window[window]:
                    ax.axis('off')
                    continue
                if _combined_windows_curve(_combined_windows_subset(frames[window], key)) is None:
                    ax.axis('off')
        flat_col += len(group)
    if flat_col != 12:
        raise RuntimeError(f'built {flat_col} columns')

    fills = []
    for c, key in enumerate(keys):
        live = [r for r in range(len(_COMBINED_WINDOWS)) if grid[(r, c)].axison]
        if not live:
            raise RuntimeError(f'column {key} has no panels')
        bottom = max(live)
        for r in live:
            window = _COMBINED_WINDOWS[r]
            ts = _combined_windows_curve(_combined_windows_subset(frames[window], key))
            ax = grid[(r, c)]
            _combined_windows_style(
                ax, ts, labelbottom=(r == bottom),
                linewidth=_COMBINED_WINDOWS_ALL_LW if key == 'all' else _COMBINED_WINDOWS_LW,
            )
            if len(ax.get_yticks()) != 3:
                raise RuntimeError(f'{window} {key} has y ticks {ax.get_yticks()}')
            y0, y1 = ax.get_ylim()
            line_y = ax.get_lines()[0].get_ydata()
            line_y = line_y[np.isfinite(line_y)]
            fill = (float(line_y.max()) - float(line_y.min())) / (y1 - y0)
            fills.append(fill)
            if not 0.84 <= fill <= 0.96:
                raise RuntimeError(f'{window} {key} curve fills {fill:.2f} of the y range {ax.get_ylim()}')
            ax.set_facecolor('none')
            if r == 0:
                ax.text(0.04, 0.96, _combined_windows_corner(key), transform=ax.transAxes,
                        fontsize=_COMBINED_WINDOWS_TICK, fontweight='bold', va='top', ha='left', zorder=5)
            name = 'overall' if key == 'all' else (f'{key}s' if isinstance(key, int) else key)
            slope = stats.linregress(np.arange(len(ts)), ts['mean_D'].to_numpy(dtype=float)).slope
            logger.info(f'teamsize-D-combined-windows [{window} {name}] 1D slope={slope:.4e}')
            n_panels += 1

    sample = next(ax for ax in grid.values() if ax.axison)
    got_w = sample.get_position().width * fig_w
    got_h = sample.get_position().height * fig_h
    if abs(got_w / got_h - _COMBINED_WINDOWS_PANEL_WH) > 0.02:
        raise RuntimeError(
            f'panel is {got_w:.3f} x {got_h:.3f} in (w/h={got_w / got_h:.3f}); '
            f'main-text small panel is {_COMBINED_WINDOWS_PANEL_WH:.3f}')
    logger.info(f'teamsize-D-combined-windows: {fig_w:.2f} x {fig_h:.2f} in; '
                f'panel {got_w:.3f} x {got_h:.3f} in; y fill {min(fills):.2f}-{max(fills):.2f}; '
                f'{n_panels} panels')

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    data_cols = list(range(12))
    row_right = []
    for r in range(len(_COMBINED_WINDOWS)):
        edge = max(grid[(r, c)].get_position().x1 for c in data_cols)
        for c in data_cols:
            ax = grid[(r, c)]
            if not ax.axison:
                continue
            for tick in ax.get_xticklabels():
                if not tick.get_text().strip():
                    continue
                edge = max(edge, _combined_windows_extent(fig, tick, renderer)[2])
        row_right.append(edge)
    heading_x = max(row_right) + 0.06 / fig_w
    headings = []
    for r, window in enumerate(_COMBINED_WINDOWS):
        live = [grid[(r, c)] for c in data_cols if grid[(r, c)].axison]
        boxes = [ax.get_position() for ax in live]
        center = (min(b.y0 for b in boxes) + max(b.y1 for b in boxes)) / 2
        headings.append(fig.text(
            heading_x, center, f'citation\nwindow\n{int(window[2:])} years',
            ha='left', va='center', fontsize=_COMBINED_WINDOWS_LABEL, zorder=5, linespacing=0.95,
        ))
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    tick_drop = head_above = head_below = heading_right = 0.0
    for r, (window, heading) in enumerate(zip(_COMBINED_WINDOWS, headings)):
        hx0, hy0, hx1, hy1 = _combined_windows_extent(fig, heading, renderer)
        if hx0 < heading_x - 0.01:
            raise RuntimeError(f'{window} heading is not to the right of the panels')
        heading_right = max(heading_right, hx1)
        ax_y0 = grid[(r, 0)].get_position().y0
        ax_y1 = grid[(r, 0)].get_position().y1
        head_above = max(head_above, hy1 - ax_y1)
        head_below = max(head_below, ax_y0 - hy0)
        for c in data_cols:
            ax = grid[(r, c)]
            if not ax.axison:
                continue
            for tick in ax.get_xticklabels():
                if not tick.get_text().strip():
                    continue
                ty0 = _combined_windows_extent(fig, tick, renderer)[1]
                tick_drop = max(tick_drop, ax.get_position().y0 - ty0)
    if heading_right > 0.995:
        raise RuntimeError(f'citation-window label extends past the figure ({heading_right:.3f})')
    pad_above = max(0.012 / fig_h, head_above) + 0.008 / fig_h
    pad_below = max(tick_drop, head_below) + 0.012 / fig_h
    group_colors = ('#CEDCED', '#E3DACE')
    pale_colors = ('#D6E1F0', '#E6DFD6')
    white = np.array([255.0, 255.0, 255.0])
    for deep, pale in zip(group_colors, pale_colors):
        deep_rgb = np.array([int(deep[i:i + 2], 16) for i in (1, 3, 5)], dtype=float)
        pale_rgb = np.array([int(pale[i:i + 2], 16) for i in (1, 3, 5)], dtype=float)
        if np.linalg.norm(pale_rgb - white) <= np.linalg.norm(pale_rgb - deep_rgb):
            raise RuntimeError(f'gutter {pale} is closer to white than to {deep}')
    group_spans = []
    start = 0
    for group in groups:
        group_spans.append((start, start + len(group)))
        start += len(group)
    white_in = (
        (grid[(0, 0)].get_position().y0 - pad_below)
        - (grid[(1, 0)].get_position().y1 + pad_above)
    ) * fig_h
    band_spans = []
    gutter_widths = []
    for r, window in enumerate(_COMBINED_WINDOWS):
        ax_y0 = grid[(r, 0)].get_position().y0
        ax_y1 = grid[(r, 0)].get_position().y1
        band_y0 = ax_y0 - pad_below
        band_y1 = ax_y1 + pad_above
        live = [grid[(r, c)] for c in data_cols if grid[(r, c)].axison]
        tick_left = min(
            _combined_windows_extent(fig, tick, renderer)[0]
            for ax in live for tick in ax.get_yticklabels() if tick.get_text().strip()
        )
        band_x0 = tick_left - 0.03 / fig_w
        band_x1 = heading_right + 0.04 / fig_w
        fig.add_artist(Rectangle(
            (band_x0, band_y0), band_x1 - band_x0, band_y1 - band_y0,
            transform=fig.transFigure, facecolor=pale_colors[r % 2],
            edgecolor='none', zorder=-3, clip_on=False,
        ))
        prev_right = None
        for c0, c1 in group_spans:
            members = [grid[(r, c)] for c in range(c0, c1)]
            gx0 = min(ax.get_position().x0 for ax in members)
            for ax in members:
                if not ax.axison:
                    continue
                for tick in ax.get_yticklabels():
                    if tick.get_text().strip():
                        gx0 = min(gx0, _combined_windows_extent(fig, tick, renderer)[0])
            right = max(ax.get_position().x1 for ax in members) + rect_pad / fig_w
            if prev_right is None:
                left = band_x0
            else:
                left = prev_right + white_in / fig_w
                natural_left = gx0 - rect_pad / fig_w
                if left > natural_left + 0.002:
                    raise RuntimeError(
                        f'{window} column {c0} y ticks need {(natural_left - prev_right) * fig_w:.3f} in '
                        f'but the window gap is {white_in:.3f} in')
                if r == 0:
                    gutter_widths.append((left - prev_right) * fig_w)
            fig.add_artist(Rectangle(
                (left, band_y0), right - left, band_y1 - band_y0,
                transform=fig.transFigure, facecolor=group_colors[r % 2],
                edgecolor='none', zorder=-2, clip_on=False,
            ))
            prev_right = right
        band_spans.append((band_x0, band_y0, band_y1))
    whites = [(band_spans[r][1] - band_spans[r + 1][2]) * fig_h for r in range(len(_COMBINED_WINDOWS) - 1)]
    if max(whites) - min(whites) > 0.01 or min(whites) <= 0:
        raise RuntimeError(f'citation-window gaps are uneven or overlapping: {whites}')
    if any(abs(gutter - whites[0]) > 0.01 for gutter in gutter_widths):
        raise RuntimeError(f'group gutters {gutter_widths} differ from the window gap {whites[0]:.3f} in')
    y0 = min(item[1] for item in band_spans)
    y1 = max(item[2] for item in band_spans)
    x0 = min(item[0] for item in band_spans)
    fig.text(x0 - 0.08 / fig_w, (y0 + y1) / 2, _COMBINED_WINDOWS_YLABEL,
             rotation=90, ha='center', va='center', fontsize=_COMBINED_WINDOWS_LABEL, zorder=5)
    panel_x0 = min(grid[(0, c)].get_position().x0 for c in data_cols)
    panel_x1 = max(grid[(0, c)].get_position().x1 for c in data_cols)
    fig.text((panel_x0 + panel_x1) / 2, y0 - 0.02 / fig_h, 'Team size',
             ha='center', va='top', fontsize=_COMBINED_WINDOWS_LABEL, zorder=5)

    out = ROOT / f'visualization/{_figure_date()}-{SOURCE_TAG}-teamsize-D-combined-windows.pdf'
    savefig(fig, filename=out, hide_top_spine=False, hide_right_spine=False, tight_layout=False)
    logger.info(f'wrote {out}')
    return out


def _teamsize_d_default_long(stat_folder: Path, algorithm: str = 'algo1', all_stats=None):
    """Long frame for visualization.teamsize-D-default: its window and pub_decades."""
    spec = _teamsize_d_default_spec(DISRUPT_CFG)
    if all_stats is None:
        all_stats = load_all_algorithm_stats(stat_folder, [algorithm], window=spec['window'])
    long_df = _get_long_df(all_stats, algorithm)
    if long_df is None or spec['pub_decades'] is None:
        return long_df
    decade = long_df.index.get_level_values('pub_decade').astype(int)
    return long_df[decade.isin(spec['pub_decades'])]


def visualize_teamsize_1D(stat_folder: Path = DEFAULT_STAT_FOLDER,
                          algorithm: str = 'algo1',
                          all_stats=None,
                          ax=None):
    """Standalone 1:1 square figure: algo1 D vs team size on the sample that
    visualization.teamsize-D-default in disrupt.yaml defines (window and decades)."""
    long_df = _teamsize_d_default_long(stat_folder, algorithm, all_stats)
    if long_df is None:
        return

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(4, 4))
    _plot_teamsize_D_1d_panel(ax, long_df, rightmost_xtick='center-aligned')
    if _save:
        plt.tight_layout()
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-teamsize-1D.pdf')


# =============================================================================
# Visualize: reflen distribution by team size (original, nature2019)
# =============================================================================

def visualize_reflen_distri_by_teamsize_original(stat_folder: Path = DEFAULT_STAT_FOLDER, all_stats=None,
                                                  ax=None):
    if all_stats is None:
        all_stats = load_all_algorithm_stats(stat_folder, ['nature2019'], window=COVARIATE_WINDOW)

    long_df = _get_long_df(all_stats, 'nature2019')
    if long_df is None:
        logger.warning("No nature2019 data for reflen-distri-by-teamsize-original")
        return

    tr_df = weighted_marginal(long_df, ['teamsize_group', 'reflen_group'])
    reflen_counts = tr_df['count'].unstack(level='reflen_group', fill_value=0)
    reflen_counts = reflen_counts.reindex(index=TEAMSIZE_LABELS, columns=REFLEN_LABELS_FILTERED, fill_value=0)

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(4, 4))
    for teamsize_group in TEAMSIZE_LABELS:
        row = reflen_counts.loc[teamsize_group]
        prob = row / row.sum() if row.sum() > 0 else row
        density = prob / REFLEN_BIN_WIDTHS_FILTERED
        ax.plot(REFLEN_NUMERIC_FILTERED, density.values,
                label=teamsize_group, color=TEAMSIZE_COLORS[teamsize_group],
                linewidth=LW, alpha=0.5)

    ax.set(xlabel='Reference Count', ylabel='Probability Density',
           yscale='log', ylim=(1E-3, None), xlim=(0, 110))
    ax.legend(title='Team Size', loc='upper center', ncols=3, frameon=False)
    if _save:
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-reflen-distri-by-teamsize-original.pdf')


def _reflen_cdf_exemption(cfg: dict) -> Tuple[int, Path]:
    """visualization.reflen-cdf-by-teamsize: reflen floor and count folder.

    This figure does not inherit data_filters.dscore_analysis (no reflen>=5,
    no pub_year ceiling, no citation filter).
    """
    raw = (cfg.get('visualization') or {}).get('reflen-cdf-by-teamsize')
    if not isinstance(raw, dict):
        raise ValueError('disrupt.yaml visualization.reflen-cdf-by-teamsize exemption is missing')
    reflen_min = _inclusive_min(raw.get('reflen'), 'visualization.reflen-cdf-by-teamsize.reflen')
    teamsize = str(raw.get('teamsize', '')).replace(' ', '')
    if teamsize != '1-9,10+':
        raise ValueError(
            'visualization.reflen-cdf-by-teamsize.teamsize must stay the display bins '
            f'"1-9,10+", got {raw.get("teamsize")!r}')
    source = raw.get('source')
    if not source:
        raise ValueError('visualization.reflen-cdf-by-teamsize.source is missing')
    return reflen_min, ROOT / source


def _algo_bin_label(raw) -> str:
    text = str(raw).strip()
    if text.endswith('+'):
        return text
    return str(int(float(text)))


def _fine_algorithmic_reflen_counts(folder: Path, reflen_min: int) -> pd.DataFrame:
    """Exact-length counts from the coupling inputs, binned as step 3 bins them.

    Columns are the 15 fine team-size groups. Index is ALGORITHMIC_REFLEN
    (1..49, 50+). Lengths below *reflen_min* are dropped before binning, so
    those bins stay zero.
    """
    labels = list(ALGORITHMIC_REFLEN.LABELS)
    columns = {}
    for _, _, team in TEAMSIZE.BIN_DEFS:
        path = folder / f'reflen-distri-teamsize-{team}.csv'.replace('+', 'plus')
        if not path.exists():
            raise FileNotFoundError(f'coupling reflen distribution missing: {path}')
        exact = pd.read_csv(path, usecols=['reflen', 'count'], index_col=0)['count']
        exact.index = exact.index.astype(int)
        exact = exact.loc[exact.index >= reflen_min]
        binned = pd.Series(0.0, index=labels)
        if len(exact):
            fine = exact.loc[exact.index < ALGORITHMIC_REFLEN.CUTOFF]
            binned.update(pd.Series(fine.to_numpy(dtype=float), index=[str(int(i)) for i in fine.index]))
            binned[ALGORITHMIC_REFLEN.TAIL_BIN] = float(exact.loc[exact.index >= ALGORITHMIC_REFLEN.CUTOFF].sum())
        columns[team] = binned
    return pd.DataFrame(columns)


def _apply_reflen_transition(counts: pd.DataFrame, transition_csv: Path) -> pd.DataFrame:
    """Push each fine group's counts through the saved deletion coupling.

    Group 1 is the target and is unchanged. Other groups use
    algorithm4-reflen-transition.csv. Rows with conditional_prob 0 are absent
    from that file.
    """
    if not transition_csv.exists():
        raise FileNotFoundError(f'coupling transition missing: {transition_csv}')
    labels = list(counts.index)
    raw = pd.read_csv(transition_csv)
    raw['teamsize_group'] = raw['teamsize_group'].map(lambda v: str(v).strip())
    raw['source_reflen_bin'] = raw['source_reflen_bin'].map(_algo_bin_label)
    raw['target_reflen_bin'] = raw['target_reflen_bin'].map(_algo_bin_label)
    pushed = {'1': counts['1'].copy()}
    for _, _, team in TEAMSIZE.BIN_DEFS:
        if team in ('0', '1'):
            continue
        rows = raw.loc[raw['teamsize_group'] == team]
        if rows.empty:
            raise ValueError(f'no transition rows for team-size group {team}')
        wide = (rows.pivot(index='source_reflen_bin', columns='target_reflen_bin',
                           values='conditional_prob')
                .reindex(index=labels, columns=labels)
                .fillna(0.0))
        source = counts[team].to_numpy(dtype=float)
        row_sums = wide.to_numpy(dtype=float).sum(axis=1)
        missing = (source > 0) & (np.abs(row_sums - 1.0) > 1e-6)
        if missing.any():
            bad = [labels[i] for i in np.flatnonzero(missing)]
            raise ValueError(
                f'team-size group {team}: transition rows do not sum to 1 '
                f'for source bins {bad[:12]}')
        pushed[team] = pd.Series(source @ wide.to_numpy(dtype=float), index=labels)
    return pd.DataFrame(pushed)[counts.columns]


def _pool_display_teamsize(fine_counts: pd.DataFrame, bin_labels: List[str]) -> pd.DataFrame:
    """Sum fine groups onto display bins 1..9, 10+ after the transition, not before."""
    pooled = pd.DataFrame(0.0, index=bin_labels, columns=TEAMSIZE_LABELS)
    for team in fine_counts.columns:
        dest = _TEAMSIZE_MERGE.get(team, team)
        pooled[dest] = pooled[dest] + fine_counts.loc[bin_labels, team].to_numpy(dtype=float)
    return pooled


def _counts_to_cdf(counts: pd.DataFrame) -> pd.DataFrame:
    totals = counts.sum(axis=0)
    if (totals <= 0).any():
        empty = [c for c in counts.columns if totals[c] <= 0]
        raise ValueError(f'reflen CDF has an empty team-size group: {empty}')
    return counts.div(totals, axis=1).cumsum(axis=0)


def _log_original_ordering(cdf: pd.DataFrame, check_labels: List[str]) -> None:
    """F_g <= F_1 on nonterminal bins. The terminal bin is 1 for every group."""
    cdf_1 = cdf.loc[check_labels, '1']
    violations = []
    max_by_group = {}
    for group in TEAMSIZE_LABELS:
        if group == '1':
            continue
        diff = cdf.loc[check_labels, group] - cdf_1
        max_by_group[group] = float(diff.max())
        for label, gap in diff.items():
            if gap > 1e-12:
                violations.append((label, group, float(cdf.loc[label, group]),
                                   float(cdf.loc[label, '1']), float(gap)))
    logger.info(
        "reflen CDF original, max(F_g - F_1) on nonterminal bins: %s",
        {g: f'{v:.8f}' for g, v in max_by_group.items()},
    )
    if violations:
        logger.info(
            "Points where F_g(x) > F_1(x) (expected none if F_1 dominates): %d rows",
            len(violations),
        )
        for row in violations[:200]:
            logger.info(
                "  x_repr=%s teamsize=%s F_g=%.8f F_1=%.8f (F_g-F_1)=%.8f",
                row[0], row[1], row[2], row[3], row[4],
            )
        if len(violations) > 200:
            logger.info("  ... (%d more)", len(violations) - 200)
    else:
        logger.info("No nonterminal x with F_g(x) > F_1(x) for g!=1 (up to float tolerance).")


def _log_unlinked_match(cdf: pd.DataFrame) -> None:
    """After the coupling, every display group should match the single-author CDF."""
    gaps = {}
    for group in TEAMSIZE_LABELS:
        if group == '1':
            continue
        gaps[group] = float((cdf[group] - cdf['1']).abs().max())
    worst = max(gaps.values()) if gaps else 0.0
    logger.info(
        "reflen CDF unlinked, max |F_g - F_1| (expected numerical noise): worst=%.3e by group %s",
        worst, {g: f'{v:.3e}' for g, v in gaps.items()},
    )


def _plot_reflen_cdf_panel(ax, cdf: pd.DataFrame, x: List[int], title: str,
                           overlap: bool = False) -> None:
    # The unlinked curves lie on top of each other. A partly transparent stroke,
    # including the single-author line, lets that stack stay visible.
    groups = TEAMSIZE_LABELS
    if overlap:
        groups = [g for g in TEAMSIZE_LABELS if g != '1'] + ['1']
    for teamsize_group in groups:
        curve = cdf[teamsize_group].to_numpy(dtype=float)
        if overlap:
            color = 'black' if teamsize_group == '1' else TEAMSIZE_COLORS[teamsize_group]
            ax.plot(x, curve, label=teamsize_group, color=color,
                    linewidth=LW, alpha=0.62, zorder=2)
        elif teamsize_group == '1':
            ax.plot(x, curve, label=teamsize_group, color='black',
                    linewidth=LW, alpha=1.0, zorder=10)
        else:
            ax.plot(x, curve, label=teamsize_group, color=TEAMSIZE_COLORS[teamsize_group],
                    linewidth=LW, alpha=0.5, zorder=1)
    ax.set(xlabel='Reference Count', ylabel='Cumulative probability',
           ylim=(0, 1), xlim=(0, ALGORITHMIC_REFLEN.CUTOFF + 2), title=title)
    handles, labels = ax.get_legend_handles_labels()
    if overlap:
        order = [labels.index(g) for g in TEAMSIZE_LABELS]
        handles = [handles[i] for i in order]
        labels = [labels[i] for i in order]
    legend = ax.legend(handles, labels, title='Team Size', loc='lower right', ncols=3, frameon=False)
    if overlap:
        for handle in getattr(legend, 'legend_handles', getattr(legend, 'legendHandles', [])):
            handle.set_alpha(1.0)


def visualize_reflen_cdf_by_teamsize(disrupt_cfg: dict | None = None):
    """Two-panel CDF of the distributions the reference-balancing coupling uses.

    Left: empirical reference-count CDF from data-intermediate/teamsize-reflen,
    the counts the transition matrix was built on. Right: those counts after
    the saved deletion coupling. Team size is then pooled to the display bins
    1..9, 10+. This is not the Stage F analysis sample.
    """
    if disrupt_cfg is None:
        disrupt_cfg = DISRUPT_CFG
    reflen_min, folder = _reflen_cdf_exemption(disrupt_cfg)
    bin_labels = [lbl for lbl in ALGORITHMIC_REFLEN.LABELS
                  if ALGORITHMIC_REFLEN.bin2reflen(lbl) >= reflen_min]
    if not bin_labels or bin_labels[-1] != ALGORITHMIC_REFLEN.TAIL_BIN:
        raise ValueError(f'reflen CDF bins must keep the {ALGORITHMIC_REFLEN.TAIL_BIN} tail, got {bin_labels[-3:]}')
    logger.info(
        "reflen CDF exemption: reflen >= %s, display team size 1-9/10+, source %s "
        "(not dscore_analysis)",
        reflen_min, folder,
    )

    original_fine = _fine_algorithmic_reflen_counts(folder, reflen_min)
    unlinked_fine = _apply_reflen_transition(
        original_fine, folder / 'algorithm4-reflen-transition.csv')
    dropped = [lbl for lbl in original_fine.index if lbl not in bin_labels]
    if dropped:
        dropped_mass = float(unlinked_fine.loc[dropped].to_numpy().sum())
        if dropped_mass > 0:
            logger.info(
                "Unlinked coupling places %.3f count mass in bins below reflen >= %s; "
                "those bins are dropped before the CDF is normalised.",
                dropped_mass, reflen_min,
            )
    original = _counts_to_cdf(_pool_display_teamsize(original_fine, bin_labels))
    unlinked = _counts_to_cdf(_pool_display_teamsize(unlinked_fine, bin_labels))
    n_by_group = _pool_display_teamsize(original_fine, bin_labels).sum(axis=0)
    logger.info(
        "Per-group total count in plotted reflen bins (original denominator): %s",
        {g: f'{n_by_group[g]:,.0f}' for g in TEAMSIZE_LABELS},
    )
    logger.info(
        "reflen CDF original (display team size, coupling bins):\n%s",
        original.to_string(float_format=lambda v: f'{v:.8f}'),
    )
    _log_original_ordering(original, bin_labels[:-1])
    _log_unlinked_match(unlinked)

    x = [ALGORITHMIC_REFLEN.bin2reflen(lbl) for lbl in bin_labels]
    fig, axes = plt.subplots(ncols=2, figsize=(16, 6), sharey=True)
    _plot_reflen_cdf_panel(axes[0], original, x, 'Original')
    _plot_reflen_cdf_panel(axes[1], unlinked, x, 'Unlinked', overlap=True)
    _add_panel_labels(axes, x_offset=-0.08, fontsize=16)
    fig_date = _figure_date()
    savefig(fig, filename=ROOT / f'visualization/{fig_date}-{SOURCE_TAG}-reflen-cdf-by-teamsize.pdf')


# =============================================================================
# Visualize: reflen distribution by team size (unlinked, algo4)
# =============================================================================

def visualize_reflen_distri_by_teamsize_unlinked(stat_folder: Path = DEFAULT_STAT_FOLDER, all_stats=None,
                                                  ax=None):
    # fig:algo4_dist shows the POST-RESAMPLING reference-length distribution, so it must read the
    # targetreflen cross-tab (reflen_group = resampled target length), not plain algo4 whose
    # reflen_group is the source length (review item, resolved 2026-07-16).
    algo_key = 'algo4-targetreflen'
    if all_stats is None or algo_key not in all_stats:
        all_stats = load_all_algorithm_stats(stat_folder, [algo_key], window=COVARIATE_WINDOW)

    long_df = _get_long_df(all_stats, algo_key)
    if long_df is None:
        logger.warning("No algo4-targetreflen data for reflen-distri-by-teamsize-unlinked")
        return

    algo_cutoff = ALGORITHMIC_REFLEN.CUTOFF
    algo_fine_labels = [str(i) for i in range(REFLEN_MIN, algo_cutoff)]
    algo_tail_labels = [lbl for lbl in REFLEN_LABELS_FILTERED if lbl not in algo_fine_labels]
    algo_tail_width = float(sum(REFLEN_BIN_WIDTHS_FILTERED[lbl] for lbl in algo_tail_labels))
    algo_x = [i for i in ALGORITHMIC_REFLEN.NUMERIC if i >= REFLEN_MIN]
    algo_widths = [1.0] * (algo_cutoff - REFLEN_MIN) + [algo_tail_width]

    tr_df = weighted_marginal(long_df, ['teamsize_group', 'reflen_group'])
    reflen_counts = tr_df['count'].unstack(level='reflen_group', fill_value=0)
    reflen_counts = reflen_counts.reindex(index=TEAMSIZE_LABELS, columns=REFLEN_LABELS_FILTERED, fill_value=0)

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(8, 6))
    for ts_group in TEAMSIZE_LABELS:
        row = reflen_counts.loc[ts_group]
        fine_counts = row.reindex(algo_fine_labels, fill_value=0).values.tolist()
        tail_count = row.reindex(algo_tail_labels, fill_value=0).sum()
        merged = fine_counts + [tail_count]
        total = sum(merged)
        density = [(c / total / w) if total > 0 else 0
                   for c, w in zip(merged, algo_widths)]
        ax.plot(algo_x, density, label=ts_group,
                color=TEAMSIZE_COLORS[ts_group], linewidth=LW, alpha=0.5)

    ax.set(xlabel='Reference Count', ylabel='Probability Density',
           yscale='log', ylim=(1E-3, None), xlim=(0, algo_cutoff + 2))
    ax.legend(title='Team Size', loc='upper center', ncols=3, frameon=False)
    if _save:
        plt.tight_layout()
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-reflen-distri-by-teamsize-unlinked.pdf')


# =============================================================================
# Visualize: D and 1/kappa vs team size (nature2019 only)
# =============================================================================

def visualize_teamsize_D_inv_kappa(stat_folder: Path = DEFAULT_STAT_FOLDER, all_stats=None,
                                   ax=None):
    if all_stats is None:
        all_stats = load_all_algorithm_stats(stat_folder, ['nature2019'])

    long_df = _get_long_df(all_stats, 'nature2019')
    if long_df is None:
        logger.warning("No nature2019 data")
        return
    data = weighted_marginal(long_df, ['teamsize_group']).reindex(TEAMSIZE_LABELS)
    data['inv_kappa'] = 1.0 / data['mean_kappa']

    _save = ax is None
    if ax is None:
        fig, ax1 = plt.subplots(figsize=(10, 6))
    else:
        ax1 = ax
    ax2_k = ax1.twinx()
    x = np.arange(len(data))

    color_D = '#1f78b4'
    ax1.plot(x, data['mean_D'], 'o-', color=color_D, linewidth=LW, markersize=6, label='D')
    ax1.set_ylabel('D', color=color_D)
    ax1.tick_params(axis='y', labelcolor=color_D, colors=color_D)
    ax1.spines['left'].set_color(color_D)

    color_inv_k = '#e31a1c'
    ax2_k.plot(x, data['inv_kappa'], 's-', color=color_inv_k, linewidth=LW, markersize=6, label='1/κ')
    ax2_k.set_ylabel('1 / κ', color=color_inv_k)
    ax2_k.tick_params(axis='y', labelcolor=color_inv_k, colors=color_inv_k)
    ax2_k.spines['right'].set_color(color_inv_k)

    ax1.set_xticks(x)
    ax1.set_xticklabels(TEAMSIZE_LABELS)
    _rotate_rightmost_xticklabels(ax1)
    ax1.set_xlabel('Team size')
    ax1.set_title('D and 1/κ vs team size (nature2019)')

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2_k.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, frameon=False, loc='upper right')
    if _save:
        plt.tight_layout()
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-teamsize-D-and-inv-kappa.pdf',
                hide_right_spine=False)


# =============================================================================
# Visualize: team size vs reflen
# =============================================================================

def _mark_reflen_ybreak(ax, y0=26.0, y1=27.0):
    """Diagonal break on the left spine of a single-axis reference-count panel.

    The tick at 25 is labelled 0, so the stroke sits in the empty band just above
    that tick and stands in for the omitted (0, 25) span. One axes, not a pair."""
    from matplotlib.transforms import blended_transform_factory
    trans = blended_transform_factory(ax.transAxes, ax.transData)
    ax.plot([0, 0], [y0, y1], transform=trans, color='white', lw=4,
            clip_on=False, zorder=5, solid_capstyle='butt')
    dx, half = 0.018, 0.22
    for yc in (y0 + 0.32, y1 - 0.32):
        ax.plot([-dx, dx], [yc - half, yc + half], transform=trans,
                color='black', lw=0.9, clip_on=False, zorder=6, solid_capstyle='butt')


def visualize_teamsize_reflen(stat_folder: Path = DEFAULT_STAT_FOLDER, all_stats=None,
                              algorithms: List[str] = ['nature2019'],
                              ax=None,
                              # broken axis: (25, 42) with yticks [25, 30, 35, 40] labelled [0, 30, 35, 40]
                              ylim=(25, 42), yticks=[25, 30, 35, 40], 
                              yticklabels=['0', '30', '35', '40'],
                              ybreak=(26,27)
                              ):
    """Mean reference count vs team size, on one axis.

    ylim is (25, 42) with yticks [25, 30, 35, 40] labelled [0, 30, 35, 40].
    A diagonal break near y=26-27 marks the jump from the labelled 0. Callers
    that pass *ax* get that same axis back; nothing here opens a second axes.
    """
    if all_stats is None:
        all_stats = load_all_algorithm_stats(stat_folder, algorithms, window=COVARIATE_WINDOW)

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(4, 4))
    else:
        fig = ax.figure

    x = np.arange(len(TEAMSIZE_LABELS))
    drew = False
    for algo in algorithms:
        long_df = _get_long_df(all_stats, algo)
        if long_df is None:
            continue
        ts_df = weighted_marginal(long_df, ['teamsize_group']).reindex(TEAMSIZE_LABELS)
        ax.errorbar(x, ts_df['mean_reflen'],
                    yerr=ts_df['std_reflen'] / np.sqrt(ts_df['count']),
                    label=ALGORITHM2LABEL.get(algo, algo),
                    color='black',
                    marker=MARKERS.get(algo, 'o'),
                    linewidth=LW, alpha=0.5, capsize=3, markersize=6)
        drew = True
    if not drew:
        logger.warning('teamsize-reflen: no series to draw')
        return ax

    ax.set_ylim(ylim)
    ax.set_yticks(yticks)
    ax.set_yticklabels(yticklabels)
    ax.set_xticks(x)
    ax.set_xticklabels(TEAMSIZE_LABELS)
    ax.set(xlabel='Team Size', ylabel='Reference Count')
    _align_rightmost_xticklabels(ax, ha='center')
    ax.grid(alpha=0.25, linewidth=0.4)
    ax.spines[['top', 'right']].set_visible(False)
    _mark_reflen_ybreak(ax, y0=ybreak[0], y1=ybreak[1])

    if _save:
        fig.subplots_adjust(left=0.16, right=0.96, bottom=0.15, top=0.96)
        savefig(fig, filename=ROOT / f'visualization/{_figure_date()}-{SOURCE_TAG}-teamsize-reflen.pdf',
                tight_layout=False)
    return ax


# =============================================================================
# Visualize: decade-teamsize (team size vs pub_decade)
# =============================================================================

def visualize_decade_teamsize(stat_folder: Path = DEFAULT_STAT_FOLDER, all_stats=None,
                              algorithms: List[str] = ['nature2019'],
                              ax=None):
    if all_stats is None:
        all_stats = load_all_algorithm_stats(stat_folder, algorithms, window=COVARIATE_WINDOW)

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(8, 5))

    for algo in algorithms:
        long_df = _get_long_df(all_stats, algo)
        if long_df is None:
            continue
        dec_df = weighted_marginal(long_df, ['pub_decade']).sort_index()
        dec_df = dec_df[(dec_df.index >= DECADE_MIN) & (dec_df.index <= DECADE_MAX)]
        ax.plot(dec_df.index, dec_df['mean_teamsize'], color='black', linewidth=LW, alpha=0.5,
                marker='o', markersize=4, label=ALGORITHM2LABEL.get(algo, algo))

    ax.set(xlabel='Publication Decade', ylabel='Team Size')
    ax.set_ylim(bottom=1)
    _format_decade_axis(ax)
    if _save:
        plt.tight_layout()
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-decade-teamsize.pdf')


# =============================================================================
# Visualize: decade-reflen (reflen vs pub_decade)
# =============================================================================

def visualize_decade_reflen(stat_folder: Path = DEFAULT_STAT_FOLDER, all_stats=None,
                            algorithms: List[str] = ['nature2019'],
                            ax=None):
    if all_stats is None:
        all_stats = load_all_algorithm_stats(stat_folder, algorithms, window=COVARIATE_WINDOW)

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(8, 5))

    for algo in algorithms:
        long_df = _get_long_df(all_stats, algo)
        if long_df is None:
            continue
        dec_df = weighted_marginal(long_df, ['pub_decade']).sort_index()
        dec_df = dec_df[(dec_df.index >= DECADE_MIN) & (dec_df.index <= DECADE_MAX)]
        ax.plot(dec_df.index, dec_df['mean_reflen'], color='black', linewidth=LW, alpha=0.5,
                marker='o', markersize=4, label=ALGORITHM2LABEL.get(algo, algo))

    ax.set(xlabel='Publication Decade', ylabel='Reference Count')
    ax.set_ylim(bottom=0)
    _format_decade_axis(ax)
    if _save:
        plt.tight_layout()
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-decade-reflen.pdf')


# =============================================================================
# Visualize: decade-D (average D vs pub_decade for algo1)
# =============================================================================

def visualize_decade_D(stat_folder: Path = DEFAULT_STAT_FOLDER, all_stats=None,
                       algorithms: List[str] = ['algo1'],
                       ax=None):
    if all_stats is None:
        all_stats = load_all_algorithm_stats(stat_folder, algorithms)

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(8, 5))

    for algo in algorithms:
        long_df = _get_long_df(all_stats, algo)
        if long_df is None:
            continue
        dec_df = weighted_marginal(long_df, ['pub_decade']).sort_index()
        dec_df = dec_df[(dec_df.index >= DECADE_MIN) & (dec_df.index <= DECADE_MAX)]
        ax.errorbar(dec_df.index, dec_df['mean_D'],
                    yerr=dec_df['std_D'] / np.sqrt(dec_df['count']),
                    color=ALGORITHM2COLOR.get(algo, 'black'), linewidth=LW, alpha=0.5,
                    marker=MARKERS.get(algo, 'o'), capsize=3, markersize=6,
                    label=ALGORITHM2LABEL.get(algo, algo))

    ax.set(xlabel='Publication Decade', ylabel='Average Disruption')
    _format_decade_axis(ax)
    ax.legend(frameon=False)
    if _save:
        plt.tight_layout()
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-decade-D.pdf')


# =============================================================================
# Visualize: decade-N (ita/tau/kappa vs pub_decade)
# =============================================================================

def visualize_decade_N(stat_folder: Path = DEFAULT_STAT_FOLDER, all_stats=None,
                       algorithms: List[str] = ['nature2019'],
                       ax=None):
    if all_stats is None:
        all_stats = load_all_algorithm_stats(stat_folder, algorithms)

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(8, 5))

    for algo in algorithms:
        long_df = _get_long_df(all_stats, algo)
        if long_df is None:
            continue
        dec_df = weighted_marginal(long_df, ['pub_decade']).sort_index()
        dec_df = dec_df[(dec_df.index >= DECADE_MIN) & (dec_df.index <= DECADE_MAX)]
        ax.plot(dec_df.index, dec_df['mean_ita'], color=ALGORITHM2COLOR['ita'], linewidth=LW, alpha=0.5,
                marker='o', markersize=4, label=COMPONENT2LABEL['ita'])
        ax.plot(dec_df.index, dec_df['mean_tau'], color=ALGORITHM2COLOR['tau'], linewidth=LW, alpha=0.5,
                marker='o', markersize=4, label=COMPONENT2LABEL['tau'])

    ax.set(xlabel='Publication Decade', ylabel=r'$N_i$ / $N_j$')
    ax.set_ylim(bottom=0)

    ax2_k = ax.twinx()
    for algo in algorithms:
        long_df = _get_long_df(all_stats, algo)
        if long_df is None:
            continue
        dec_df = weighted_marginal(long_df, ['pub_decade']).sort_index()
        dec_df = dec_df[(dec_df.index >= DECADE_MIN) & (dec_df.index <= DECADE_MAX)]
        ax2_k.plot(dec_df.index, dec_df['mean_kappa'], color=ALGORITHM2COLOR['kappa'], linewidth=LW, alpha=0.5,
                   marker='o', markersize=4, label=COMPONENT2LABEL['kappa'])
    ax2_k.set_ylabel(r'$N_k$', color=ALGORITHM2COLOR['kappa'])
    ax2_k.tick_params(axis='y', labelcolor=ALGORITHM2COLOR['kappa'], colors=ALGORITHM2COLOR['kappa'])
    ax2_k.spines['right'].set_color(ALGORITHM2COLOR['kappa'])
    ax2_k.set_ylim(bottom=0)

    lines_left, labels_left = ax.get_legend_handles_labels()
    lines_right, labels_right = ax2_k.get_legend_handles_labels()
    ax.legend(lines_left + lines_right, labels_left + labels_right, frameon=False)

    _format_decade_axis(ax)
    if _save:
        plt.tight_layout()
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-decade-N.pdf',
                hide_right_spine=False)


# =============================================================================
# Visualize: component ratio (ita/kappa and tau/kappa vs pub_decade, per domain)
# =============================================================================

def visualize_component_ratio(stat_folder: Path = DEFAULT_STAT_FOLDER, all_stats=None,
                              algorithms: List[str] = ['nature2019'],
                              ax=None):
    """Plot ita/kappa (dashed) and tau/kappa (solid) vs pub_decade, one curve per domain."""

    if all_stats is None:
        all_stats = load_all_algorithm_stats(stat_folder, algorithms)

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(10, 6))
    cmap = plt.cm.tab10

    for algo in algorithms:
        long_df = _get_long_df(all_stats, algo)
        if long_df is None:
            continue
        dd_df = weighted_marginal(long_df, ['domain', 'pub_decade'])

        domains = dd_df.index.get_level_values(0).unique().tolist()
        n_domains = max(len(domains), 1)

        for di, domain in enumerate(sorted(domains)):
            color = cmap(di / max(n_domains - 1, 1))
            sub = dd_df.loc[domain].sort_index()
            sub = sub[(sub.index >= DECADE_MIN) & (sub.index <= DECADE_MAX)]
            x = sub.index

            tau_k = sub['mean_tau'] / sub['mean_kappa']
            ita_k = sub['mean_ita'] / sub['mean_kappa']

            ax.plot(x, tau_k, linestyle='-', color=color,
                    linewidth=LW, alpha=0.7, marker='o', markersize=3,
                    label=rf'{domain} $N_j/N_k$')
            ax.plot(x, ita_k, linestyle='--', color=color,
                    linewidth=LW, alpha=0.7, marker='o', markersize=3,
                    label=rf'{domain} $N_i/N_k$')

    ax.set(xlabel='Publication Decade',
           ylabel=r'$N_i/N_k$ (dashed) and $N_j/N_k$ (solid)',
           ylim=(0, None))
    _format_decade_axis(ax)
    ax.legend(fontsize=7, ncols=2, frameon=False, loc='upper right')
    ax.spines[['top', 'right']].set_visible(False)
    if _save:
        plt.tight_layout()
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-decade-Nratio-by-domain.pdf')
    # ax.set(yscale='log', ylim=(1E-5, 1E-3))
    # savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-domain-decade-ratio-semilog.pdf')

# =============================================================================
# Visualize: reflen-D (D vs reflen)
# =============================================================================

BUILTIN_REFLEN_D_LABEL = 'SciSciNet native'
BUILTIN_REFLEN_D_COLOR = ALGORITHM2COLOR['builtin']


def visualize_reflen_D(stat_folder: Path = DEFAULT_STAT_FOLDER, all_stats=None,
                       algorithms: List[str] = ['nature2019'],
                       window: str | None = None,
                       ax=None):
    if all_stats is None and window is None:
        all_stats = load_all_algorithm_stats(stat_folder, algorithms)

    reflen_labels_no_tail = REFLEN_LABELS_FILTERED[:-1]
    reflen_x = REFLEN_NUMERIC_FILTERED[:-1]

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(4, 4))

    for algo in algorithms:
        long_df = (_load_window_long(stat_folder, algo, window) if window is not None
                   else _get_long_df(all_stats, algo))
        if long_df is None:
            continue
        rl_df = weighted_marginal(long_df, ['reflen_group']).reindex(REFLEN_LABELS_FILTERED)
        rl_df = rl_df.loc[reflen_labels_no_tail]
        color = BUILTIN_REFLEN_D_COLOR if window == 'builtin' else 'black'
        label = BUILTIN_REFLEN_D_LABEL if window == 'builtin' else ALGORITHM2LABEL.get(algo, algo)
        ax.plot(reflen_x, rl_df['mean_D'], color=color, linewidth=LW, alpha=0.5, label=label)

    ax.set(xlabel='Reference Count', ylabel='Disruption', xscale='log')
    if _save:
        plt.tight_layout()
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-reflen-D.pdf')


def _reflen_D_yseries(long_df):
    """Return (reflen_x, mean_D) marginal by reflen_group, tail bin excluded."""
    if long_df is None:
        return None, None
    reflen_labels_no_tail = REFLEN_LABELS_FILTERED[:-1]
    reflen_x = REFLEN_NUMERIC_FILTERED[:-1]
    rl_df = weighted_marginal(long_df, ['reflen_group']).reindex(REFLEN_LABELS_FILTERED)
    return reflen_x, rl_df.loc[reflen_labels_no_tail, 'mean_D'].values.astype(float)


def visualize_reflen_D_1d_vs_builtin(stat_folder: Path = DEFAULT_STAT_FOLDER,
                                      window: str | None = None,
                                      ax=None):
    """D vs reflen with dual y-axes: SciSciNet builtin (left) vs 1D/algo1 (right).

    Builtin reads di-nature2019-builtin-long.csv (transferred SciSciNet score, all-time).
    algo1 uses *window*, default the algo1 citation_window in visualization.reflen-D.
    Independent y-scales so both slopes are visible."""
    window = window or _reflen_d_window(DISRUPT_CFG, 'algo1')
    long_builtin = _load_window_long(stat_folder, 'nature2019', 'builtin')
    long_1d = _load_window_long(stat_folder, 'algo1', window)
    reflen_x, y_builtin = _reflen_D_yseries(long_builtin)
    _, y_1d = _reflen_D_yseries(long_1d)
    if reflen_x is None and long_1d is not None:
        reflen_x, y_1d = _reflen_D_yseries(long_1d)
    if reflen_x is None:
        logger.warning("reflen-D-1d-vs-builtin: no data (missing di-nature2019-builtin-long.csv "
                       f"and di-algo1-{window}-long.csv)")
        return

    _save = ax is None
    if ax is None:
        fig, ax1 = plt.subplots(figsize=(8, 5))
    else:
        ax1, fig = ax, ax.figure
    ax2 = ax1.twinx()

    MARGIN_FRAC = 0.05
    if y_builtin is not None:
        margin = MARGIN_FRAC * max(float(np.nanmax(y_builtin) - np.nanmin(y_builtin)), 1e-9)
        ax1.set_ylim(float(np.nanmin(y_builtin)) - margin, float(np.nanmax(y_builtin)) + margin)
        ax1.plot(reflen_x, y_builtin, color=BUILTIN_REFLEN_D_COLOR, linewidth=LW, alpha=0.7,
                 marker='s', label=BUILTIN_REFLEN_D_LABEL)
    if y_1d is not None:
        margin = MARGIN_FRAC * max(float(np.nanmax(y_1d) - np.nanmin(y_1d)), 1e-9)
        ax2.set_ylim(float(np.nanmin(y_1d)) - margin, float(np.nanmax(y_1d)) + margin)
        ax2.plot(reflen_x, y_1d, color=ALGORITHM2COLOR['algo1'], linewidth=LW, alpha=0.7,
                 marker=MARKERS['algo1'], label=ALGORITHM2LABEL['algo1'])

    ax1.set(xlabel='Reference Count', xscale='log')
    if y_builtin is not None:
        ax1.set_ylabel('Disruption (SciSciNet native)')
        ax1.yaxis.label.set_color(BUILTIN_REFLEN_D_COLOR)
        ax1.tick_params(axis='y', labelcolor=BUILTIN_REFLEN_D_COLOR, colors=BUILTIN_REFLEN_D_COLOR)
    if y_1d is not None:
        ax2.set_ylabel('Disruption (1D)', color=ALGORITHM2COLOR['algo1'])
        ax2.tick_params(axis='y', labelcolor=ALGORITHM2COLOR['algo1'],
                        colors=ALGORITHM2COLOR['algo1'])
        ax2.spines['right'].set_color(ALGORITHM2COLOR['algo1'])
    ax1.spines['right'].set_visible(False)
    ax1.spines['top'].set_visible(False)

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper center', frameon=False)

    if _save:
        plt.tight_layout()
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-'
                                     f'{SOURCE_TAG}-reflen-D-1d-vs-builtin.pdf',
                hide_right_spine=False)


# =============================================================================
# Visualize: reflen-N (ita/tau/kappa vs reflen)
# =============================================================================

def visualize_reflen_N(algorithm: str = 'nature2019',
                       stat_folder: Path = DEFAULT_STAT_FOLDER, all_stats=None,
                       ax=None,
                       lo_ylim=(1E0, 1E2), hi_ylim=(1E4, 5E6)):
    """Mean N_F / N_B / N_R vs reference count. Defaults to diInf so it matches
    reflen-N-ratio panels (and reflen-N-combined b/c)."""
    if all_stats is None:
        all_stats = load_all_algorithm_stats(stat_folder, [algorithm],
                                            window=COVARIATE_WINDOW)

    reflen_labels_no_tail = REFLEN_LABELS_FILTERED[:-1]
    reflen_x = REFLEN_NUMERIC_FILTERED[:-1]

    long_df = _get_long_df(all_stats, algorithm)
    if long_df is None:
        return
    rl_df = weighted_marginal(long_df, ['reflen_group']).reindex(REFLEN_LABELS_FILTERED)
    rl_df = rl_df.loc[reflen_labels_no_tail]

    nk_over_nj = rl_df['mean_kappa'] / rl_df['mean_tau']
    nk_over_ni = rl_df['mean_kappa'] / rl_df['mean_ita']
    header = f"{'reflen':>8}  {'Nk/Nj':>12}  {'Nk/Ni':>12}"
    logger.info(f"Reflen-N ratios for {algorithm}")
    logger.info(header)
    logger.info('-' * len(header))
    for lbl, x_val in zip(reflen_labels_no_tail, reflen_x):
        logger.info(f"{lbl:>8}  {nk_over_nj[lbl]:12.4f}  {nk_over_ni[lbl]:12.4f}")
    logger.info(f"{'std':>8}  {nk_over_nj.std():12.4f}  {nk_over_ni.std():12.4f}")
    logger.info(f"{'cv':>8}  {nk_over_nj.std()/nk_over_nj.mean():12.4f}  {nk_over_ni.std()/nk_over_ni.mean():12.4f}")

    def _loglog_slope(xs, ys):
        xs = np.asarray(xs, dtype=float)
        ys = np.asarray(ys, dtype=float)
        mask = (xs > 0) & (ys > 0) & np.isfinite(xs) & np.isfinite(ys)
        if mask.sum() < 2:
            return float('nan')
        return stats.linregress(np.log10(xs[mask]), np.log10(ys[mask])).slope

    def _linear_slope(xs, ys):
        xs = np.asarray(xs, dtype=float)
        ys = np.asarray(ys, dtype=float)
        mask = np.isfinite(xs) & np.isfinite(ys)
        if mask.sum() < 2:
            return float('nan')
        return stats.linregress(xs[mask], ys[mask]).slope

    slope_kappa = _loglog_slope(reflen_x, rl_df['mean_kappa'].values)
    slope_ita = _loglog_slope(reflen_x, rl_df['mean_ita'].values)
    slope_tau = _loglog_slope(reflen_x, rl_df['mean_tau'].values)
    logger.info(
        "Reflen-N log-log slopes (d log10 N / d log10 reflen) for %s: %s=%.4f, %s=%.4f, %s=%.4f",
        algorithm,
        COMPONENT2LABEL['kappa'], slope_kappa,
        COMPONENT2LABEL['ita'], slope_ita,
        COMPONENT2LABEL['tau'], slope_tau,
    )

    lin_kappa = _linear_slope(reflen_x, rl_df['mean_kappa'].values)
    lin_ita = _linear_slope(reflen_x, rl_df['mean_ita'].values)
    lin_tau = _linear_slope(reflen_x, rl_df['mean_tau'].values)
    logger.info(
        "Reflen-N linear slopes (d N / d reflen) for %s: %s=%.6g, %s=%.6g, %s=%.6g",
        algorithm,
        COMPONENT2LABEL['kappa'], lin_kappa,
        COMPONENT2LABEL['ita'], lin_ita,
        COMPONENT2LABEL['tau'], lin_tau,
    )

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(5, 5))
    # The broken y-axis needs two panels, so the caller's single ax is replaced by a 2-row
    # subgridspec in the same slot. Callers that need the panel (e.g. for a panel label) must
    # use the returned top axes instead of the one they passed in.
    fig = ax.figure
    subplotspec = ax.get_subplotspec()
    ax.remove()
    ax_hi, ax_lo = _plot_reflen_N_broken_y(fig, subplotspec, reflen_x, rl_df,
                                           lo_ylim=lo_ylim, hi_ylim=hi_ylim)
    ax_hi.set_title('Real-world citation network')

    if _save:
        fig.subplots_adjust(left=0.17, right=0.97, bottom=0.11, top=0.93)
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-reflen-N-{algorithm}.pdf',
                tight_layout=False)
    return ax_hi, ax_lo


def visualize_reflen_N_ratio(algorithm: str = 'nature2019',
                             stat_folder: Path = DEFAULT_STAT_FOLDER, all_stats=None,
                             ax=None,
                             dual_axis: bool | None = None,
                             ylim_ita: tuple | None = None,
                             ylim_tau: tuple | None = None):
    """N_F/(N_F+N_B+N_R) and N_B/(N_F+N_B+N_R) vs reference count.

    Prefers Stage F 2026-09-04 paper-level mean_frac_* (mean of per-paper N_F/Σ) when those
    columns exist, so the two curves' difference equals mean_D. Falls back to the older
    ratio-of-means mean_ita / (mean_ita+mean_tau+mean_kappa) and warns.

    *dual_axis* None (default) keeps the historical behaviour for nature2019: split the two
    ratios onto independent y-axes only when their magnitudes differ by more than 10x.
    shuffledDI always stays on one axis unless True is passed. Pass True/False to force it,
    and *ylim_ita* / *ylim_tau* to pin each axis (dual-axis mode only); both default
    to the previous `bottom=0`, autoscaled top."""
    if all_stats is None:
        all_stats = load_all_algorithm_stats(stat_folder, [algorithm])

    reflen_labels_no_tail = REFLEN_LABELS_FILTERED[:-1]
    reflen_x = REFLEN_NUMERIC_FILTERED[:-1]

    long_df = _get_long_df(all_stats, algorithm)
    if long_df is None:
        return
    _log_replica_provenance(long_df, algorithm)
    rl_df = weighted_marginal(long_df, ['reflen_group']).reindex(REFLEN_LABELS_FILTERED)
    rl_df = rl_df.loc[reflen_labels_no_tail]

    if {'mean_frac_ita', 'mean_frac_tau'} <= set(rl_df.columns):
        frac_ita = rl_df['mean_frac_ita'].to_numpy(dtype=float)
        frac_tau = rl_df['mean_frac_tau'].to_numpy(dtype=float)
        residual = np.abs((frac_ita - frac_tau) - rl_df['mean_D'].to_numpy(dtype=float))
        logger.info(f"[{algorithm}] Nratio uses paper-level mean_frac_*; "
                    f"|mean_frac_ita - mean_frac_tau - mean_D| "
                    f"max={np.nanmax(residual):.4g} median={np.nanmedian(residual):.4g}")
    else:
        logger.warning(f"[{algorithm}] mean_frac_* missing in long-CSV; "
                       f"falling back to ratio-of-means mean_N / mean_Σ")
        denom = rl_df['mean_ita'] + rl_df['mean_tau'] + rl_df['mean_kappa']
        denom_vals = denom.values
        frac_ita = np.where(denom_vals > 0, rl_df['mean_ita'].values / denom_vals, np.nan)
        frac_tau = np.where(denom_vals > 0, rl_df['mean_tau'].values / denom_vals, np.nan)
    # Logged so a hand-set ylim can be checked against the data it has to contain.
    logger.info(f"[{algorithm}] component ratio ranges: "
                f"N_F/(sum) in [{np.nanmin(frac_ita):.4g}, {np.nanmax(frac_ita):.4g}], "
                f"N_B/(sum) in [{np.nanmin(frac_tau):.4g}, {np.nanmax(frac_tau):.4g}]")

    if dual_axis is None:
        if algorithm == 'shuffledDI':
            dual_axis = False
        else:
            dual_axis = not (0.1 < (np.nanmean(frac_ita) / np.nanmean(frac_tau)) < 10)

    _sum = (f'{COMPONENT2ABBR["ita"]}+{COMPONENT2ABBR["tau"]}'
            f'+{COMPONENT2ABBR["kappa"]}')
    ylabel_ita = rf'$\frac{{{COMPONENT2ABBR["ita"]}}}{{{_sum}}}$'
    ylabel_tau = rf'$\frac{{{COMPONENT2ABBR["tau"]}}}{{{_sum}}}$'
    ylabel_both = ylabel_ita + ' and ' + ylabel_tau

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(4, 5))
    if dual_axis:
        ax.plot(reflen_x, frac_ita, color=ALGORITHM2COLOR['ita'], linewidth=LW, alpha=0.5, label=ylabel_ita)
        # ax.set_ylabel(ylabel_ita, color=COLORS['ita'])
        ax.set_ylabel('Component ratio', color=ALGORITHM2COLOR['ita'])
        ax.tick_params(axis='y', labelcolor=ALGORITHM2COLOR['ita'], colors=ALGORITHM2COLOR['ita'])
        ax.spines['left'].set_color(ALGORITHM2COLOR['ita'])
        if ylim_ita is not None:
            ax.set_ylim(*ylim_ita)
        else:
            ax.set_ylim(bottom=0)

        ax2 = ax.twinx()
        ax2.plot(reflen_x, frac_tau, color=ALGORITHM2COLOR['tau'], linewidth=LW, alpha=0.5,
                 label=ylabel_tau)
        # ax2.set_ylabel(ylabel_tau, color=COLORS['tau'])
        ax2.set_ylabel('Component ratio', color=ALGORITHM2COLOR['tau'])
        ax2.tick_params(axis='y', labelcolor=ALGORITHM2COLOR['tau'], colors=ALGORITHM2COLOR['tau'])
        ax2.spines['right'].set_color(ALGORITHM2COLOR['tau'])
        if ylim_tau is not None:
            ax2.set_ylim(*ylim_tau)
        else:
            ax2.set_ylim(bottom=0)
        ax2.ticklabel_format(axis='y', style='scientific', scilimits=(0, 0))

        lines1, labels1 = ax.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax.legend(lines1 + lines2, labels1 + labels2, frameon=False, loc='lower right')
    else:
        ax.plot(reflen_x, frac_ita, color=ALGORITHM2COLOR['ita'], linewidth=LW, alpha=0.5,
                label=ylabel_ita)
        ax.plot(reflen_x, frac_tau, color=ALGORITHM2COLOR['tau'], linewidth=LW, alpha=0.5,
                label=ylabel_tau)
        # ax.set_ylabel(ylabel_both)
        ax.set_ylabel('Component ratios')
        # shuffledDI's N_B/Σ sits on ~0; bottom=0 hides the green line against the x-axis.
        ax.set_ylim(bottom=-0.0005 if algorithm == 'shuffledDI' else 0)
        ax.legend(frameon=False, loc=0)
        ax.spines['right'].set_visible(False)

    ax.ticklabel_format(axis='y', style='scientific', scilimits=(0, 0))
    ax.set(xlabel='Reference Count', xscale='log')
    ax.set_title({'nature2019': 'Real-world citation network',
                  'shuffledDI': 'Shuffled citation network'}.get(algorithm, algorithm))
    if _save:
        plt.tight_layout()
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-reflen-Nratio-{algorithm}.pdf',
                hide_right_spine=False)


# =============================================================================
# Visualize: team size probability distribution
# =============================================================================

def visualize_teamsize_distribution(stat_folder: Path = DEFAULT_STAT_FOLDER, all_stats=None,
                                    ax=None, algorithm='nature2019'):
    if all_stats is None:
        all_stats = load_all_algorithm_stats(stat_folder, [algorithm], window=COVARIATE_WINDOW)

    long_df = _get_long_df(all_stats, algorithm)
    if long_df is None:
        return
    ts_df = weighted_marginal(long_df, ['teamsize_group']).reindex(TEAMSIZE_LABELS)
    counts = ts_df['count']
    prob = counts / counts.sum()
    x = range(len(prob))
    bar_colors = [TEAMSIZE_COLORS[ts] for ts in TEAMSIZE_LABELS]

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar(x, prob, color=bar_colors, alpha=0.7)
    ax.set(xlabel='Team Size', ylabel='Probability',
           xticks=range(len(TEAMSIZE_LABELS)), xticklabels=TEAMSIZE_LABELS)
    _rotate_rightmost_xticklabels(ax)
    ax.spines[['top', 'right']].set_visible(False)
    if _save:
        plt.tight_layout()
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-teamsize-distribution.pdf')


# =============================================================================
# Visualize: ref len probability density
# =============================================================================

def visualize_reflen_distribution(stat_folder: Path = DEFAULT_STAT_FOLDER, all_stats=None,
                                  algorithms: List[str] = ['nature2019'],
                                  ax=None):
    if all_stats is None:
        all_stats = load_all_algorithm_stats(stat_folder, algorithms, window=COVARIATE_WINDOW)

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(8, 4))

    for algo in algorithms:
        long_df = _get_long_df(all_stats, algo)
        if long_df is None:
            continue
        rl_df = weighted_marginal(long_df, ['reflen_group']).reindex(REFLEN_LABELS_FILTERED)
        counts = rl_df['count']
        prob = counts / counts.sum()
        density = prob / REFLEN_BIN_WIDTHS_FILTERED
        ax.fill_between(REFLEN_NUMERIC_FILTERED, density.values,
                        color='grey', alpha=0.3, edgecolor=None,
                        label=ALGORITHM2LABEL.get(algo, algo))

    ax.set(xlabel='Reference Count', ylabel='Probability Density', xscale='log')
    ax.spines[['top', 'right']].set_visible(False)
    if _save:
        plt.tight_layout()
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-reflen-distribution.pdf')


# =============================================================================
# Visualize: D vs reflen (main axis) + reflen density (twin axis)
# =============================================================================

def visualize_reflen_D_by_teamsize(algorithm: str = 'nature2019',
                                      stat_folder: Path = DEFAULT_STAT_FOLDER, all_stats=None,
                                      window: str | None = None,
                                      ax=None):
    if all_stats is None and window is None:
        all_stats = load_all_algorithm_stats(stat_folder, [algorithm])

    long_df = (_load_window_long(stat_folder, algorithm, window) if window is not None
               else _get_long_df(all_stats, algorithm))
    if long_df is None:
        return
    tr_df = weighted_marginal(long_df, ['teamsize_group', 'reflen_group'])
    rl_df = weighted_marginal(long_df, ['reflen_group']).reindex(REFLEN_LABELS_FILTERED)

    counts_rl = rl_df['count']
    prob_rl = counts_rl / counts_rl.sum()
    density_rl = prob_rl / REFLEN_BIN_WIDTHS_FILTERED

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(10, 6))

    ax_twin = ax.twinx()
    ax_twin.fill_between(REFLEN_NUMERIC_FILTERED, density_rl.values, alpha=0.10,
                         color='grey', edgecolor=None)
    ax_twin.set_ylabel('Probability Density', color='grey', alpha=0.6)
    ax_twin.tick_params(axis='y', colors='grey', labelcolor='grey')
    ax_twin.spines['right'].set_color('grey')
    ax_twin.spines['right'].set_alpha(0.6)
    for sp in ['top', 'left', 'bottom']:
        ax_twin.spines[sp].set_visible(False)

    for ts_group in TEAMSIZE_LABELS:
        try:
            sub = tr_df.loc[ts_group].reindex(REFLEN_LABELS_FILTERED)
            ax.plot(REFLEN_NUMERIC_FILTERED, sub['mean_D'], label=ts_group,
                    color=TEAMSIZE_COLORS[ts_group], linewidth=LW, alpha=0.5)
        except KeyError:
            continue

    ax.set(xlabel='Reference Count', ylabel='Average Disruption', xscale='log')
    ax.legend(title='Team Size', loc='upper center', ncols=3, frameon=False, fontsize=8)
    ax.spines[['top', 'right']].set_visible(False)
    ax.set_zorder(ax_twin.get_zorder() + 1)
    ax.patch.set_visible(False)
    if _save:
        plt.tight_layout()
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-reflen-D-by-teamsize-{algorithm}.pdf',
                hide_right_spine=False)


# =============================================================================
# Visualize: mean reflen vs team size, one curve per decade
# =============================================================================

def visualize_teamsize_reflen_by_decade(algorithm: str = 'nature2019',
                                        stat_folder: Path = DEFAULT_STAT_FOLDER, all_stats=None,
                                        ax=None):
    if all_stats is None:
        all_stats = load_all_algorithm_stats(stat_folder, [algorithm], window=COVARIATE_WINDOW)

    long_df = _get_long_df(all_stats, algorithm)
    if long_df is None:
        return
    dt_df = weighted_marginal(long_df, ['pub_decade', 'teamsize_group'])

    decades = sorted(d for d in dt_df.index.get_level_values(0).unique()
                      if DECADE_MIN <= d <= DECADE_MAX)
    cmap = CMAP_DECADE
    n_dec = max(len(decades) - 1, 1)

    ts_numeric = np.array(TEAMSIZE_NUMERIC, dtype=float)
    decade_slopes = {}
    for decade in decades:
        sub = dt_df.loc[decade].reindex(TEAMSIZE_LABELS)
        y = sub['mean_reflen'].values.astype(float)
        cnt = sub['count'].values.astype(float)
        mask = np.isfinite(y) & np.isfinite(cnt) & (cnt > 0)
        n = mask.sum()
        if n < 3:
            continue
        xm, ym, cm = ts_numeric[mask], y[mask], cnt[mask]
        df = n - 2

        coeffs_w, cov_w = np.polyfit(xm, ym, 1, w=np.sqrt(cm), cov=True)
        slope_w, se_w = coeffs_w[0], np.sqrt(cov_w[0, 0])
        p_w = stats.t.sf(slope_w / se_w, df)

        coeffs_u, cov_u = np.polyfit(xm, ym, 1, cov=True)
        slope_u, se_u = coeffs_u[0], np.sqrt(cov_u[0, 0])
        p_u = stats.t.sf(slope_u / se_u, df)

        decade_slopes[decade] = dict(slope_w=slope_w, p_w=p_w,
                                     slope_u=slope_u, p_u=p_u)

    def _sig_stars(p):
        return '***' if p < 0.001 else '**' if p < 0.01 else '*' if p < 0.05 else ''

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=SMALL_SQUARE_FIGSIZE)
    for di, decade in enumerate(decades):
        sub = dt_df.loc[decade].reindex(TEAMSIZE_LABELS)
        x = range(len(TEAMSIZE_LABELS))
        info = decade_slopes.get(decade)
        if info:
            lbl = (f"{_decade_label(decade)} "
                   f"(bin-level slope = {info['slope_u']:.2g} {_sig_stars(info['p_u'])})")
        else:
            lbl = _decade_label(decade)
        ax.plot(x, sub['mean_reflen'],
                color=cmap(di / n_dec), linewidth=5, alpha=0.5,
                marker='o', markersize=3, label=lbl)

    ax.set(xlabel='Team Size', ylabel='Reference Count', ylim=(0, None),
           xticks=range(len(TEAMSIZE_LABELS)), xticklabels=TEAMSIZE_LABELS)
    _rotate_rightmost_xticklabels(ax)
    handles, labels = ax.get_legend_handles_labels()
    # In the standalone square the only free corner is below the lowest (1950s) curve.
    legend_kw = (dict(loc='lower left', fontsize=7, handlelength=1.5, labelspacing=0.3,
                      borderaxespad=0.3) if _save else {})
    ax.legend(handles[::-1], labels[::-1], frameon=False, **legend_kw)
    # ax.spines[['top', 'right']].set_visible(False)
    if _save:
        plt.tight_layout()
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-teamsize-reflen-by-decade-{algorithm}.pdf')

    header = (f"{'Decade':<10} "
              f"{'paper-level':>12} {'p':>10} {'sig':>4}   "
              f"{'bin-level':>12} {'p':>10} {'sig':>4}")
    logger.info("Reflen vs teamsize slope by decade")
    logger.info(header)
    logger.info('-' * len(header))
    for decade in decades:
        info = decade_slopes.get(decade)
        if info is None:
            continue
        sw, pw = info['slope_w'], info['p_w']
        su, pu = info['slope_u'], info['p_u']
        logger.info(f"{_decade_label(decade):<10}"
                   f"{sw:12.4f} {pw:10.4f} {_sig_stars(pw):>4}   "
                   f"{su:12.4f} {pu:10.4f} {_sig_stars(pu):>4}")


# =============================================================================
# Visualize: D by decade (vs teamsize and vs reflen)
# =============================================================================

def visualize_teamsize_D_by_decade(algorithm: str = 'nature2019',
                                   stat_folder: Path = DEFAULT_STAT_FOLDER, all_stats=None,
                                   ax=None):
    if all_stats is None:
        all_stats = load_all_algorithm_stats(stat_folder, [algorithm])

    long_df = _get_long_df(all_stats, algorithm)
    if long_df is None:
        return

    cmap = CMAP_DECADE
    dt_df = weighted_marginal(long_df, ['pub_decade', 'teamsize_group'])
    decades = sorted(dt_df.index.get_level_values(0).unique())
    decades = [d for d in decades if DECADE_MIN <= d <= DECADE_MAX]
    n_dec = max(len(decades) - 1, 1)

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(10, 5))
    for di, decade in enumerate(decades):
        sub = dt_df.loc[decade].reindex(TEAMSIZE_LABELS)
        x = range(len(TEAMSIZE_LABELS))
        ax.plot(x, sub['mean_D'],
                color=cmap(di / n_dec), linewidth=LW, alpha=0.8,
                marker='o', markersize=3, label=_decade_label(decade))

    ax.set(xlabel='Team Size', ylabel='Average Disruption',
           xticks=range(len(TEAMSIZE_LABELS)), xticklabels=TEAMSIZE_LABELS)
    _rotate_rightmost_xticklabels(ax)
    ax.legend(frameon=False)
    ax.spines[['top', 'right']].set_visible(False)
    if _save:
        plt.tight_layout()
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-teamsize-D-by-decade-{algorithm}.pdf')


def visualize_reflen_D_by_decade(algorithm: str = 'nature2019',
                                 stat_folder: Path = DEFAULT_STAT_FOLDER, all_stats=None,
                                 window: str | None = None,
                                 ax=None):
    if all_stats is None and window is None:
        all_stats = load_all_algorithm_stats(stat_folder, [algorithm])

    long_df = (_load_window_long(stat_folder, algorithm, window) if window is not None
               else _get_long_df(all_stats, algorithm))
    if long_df is None:
        return

    cmap = CMAP_DECADE
    dr_df = weighted_marginal(long_df, ['pub_decade', 'reflen_group'])
    decades = sorted(dr_df.index.get_level_values(0).unique())
    decades = [d for d in decades if DECADE_MIN <= d <= DECADE_MAX]
    n_dec = max(len(decades) - 1, 1)

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(10, 5))
    for di, decade in enumerate(decades):
        sub = dr_df.loc[decade].reindex(REFLEN_LABELS_FILTERED)
        ax.plot(REFLEN_NUMERIC_FILTERED, sub['mean_D'],
                color=cmap(di / n_dec), linewidth=LW, alpha=0.8,
                marker='o', markersize=3, label=_decade_label(decade))

    ax.set(xlabel='Reference Count', ylabel='Average Disruption',
           xscale='log',
        #    xlim=(10, None), ylim=(-0.002, 0.002)
           )
    ax.legend(frameon=False)
    ax.spines[['top', 'right']].set_visible(False)
    if _save:
        plt.tight_layout()
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-reflen-D-by-decade-{algorithm}.pdf')


# =============================================================================
# NEW (StageZ merge): window-sensitivity figure
# =============================================================================

def _window_years(window: str) -> float:
    """'di10' -> 10; 'diInf' -> inf."""
    return float('inf') if window == 'diInf' else int(window[2:])


WINDOW_LABELS = {
    w: ('Citation window = Infinity' if w == 'diInf'
        else f'Citation window = {int(_window_years(w))} years')
    for w in CITATION_WINDOWS
}

# "Trapezoid" window-figure family: one figure per longest window W in TRAPEZOID_LONGEST.
# Each overlays every citation window no longer than W (plus diInf and the builtin score),
# all on W's citation_window_based_analysis sample (pre-1950 included), so its lines share
# one cohort. Nratio-debias b–c reuse the window30 window set on NRATIO_DEBIAS_DECADE_MAX.
# name -> (windows, max_pub_decade).
TRAPEZOID_LONGEST = ('di30', 'di20', 'di10', 'di5')


def _window_trapezoid() -> dict:
    out = {}
    for longest in TRAPEZOID_LONGEST:
        windows = tuple(w for w in CITATION_WINDOWS
                        if w == 'diInf' or _window_years(w) <= _window_years(longest))
        cap = WINDOW_SAMPLE_CAP[longest]
        out[f'window{int(_window_years(longest))}'] = (
            windows, SAMPLE_DECADE_MAX if cap is None else cap)
    return out


WINDOW_TRAPEZOID = _window_trapezoid()

# Standalone small panels (user 2026-08-16): A4 is 8.27x11.69 in = 96.7 in^2, so 1/5 of a page
# is ~19.3 in^2 -> a 1:1 square of ~4.4 in per side.
SMALL_SQUARE_FIGSIZE = (4.4, 4.4)
# Standalone builtin squares inherit the global sample from _get_long_df
# (pub_year <= SAMPLE_YEAR_MAX, including pre-1950 papers in the pooled curve).
# Trapezoid figures cap it at the WINDOW_TRAPEZOID decade.

_window_long_cache: dict = {}


def _load_window_long(stat_folder: Path, algo: str, window: str):
    """Cached _get_long_df for one (algo, window) — the trapezoid family re-reads the same
    CSVs up to 4x otherwise.

    window='builtin' uses this run's di-nature2019-builtin-long.csv when the file is
    next to the other Stage F tables. Older runs emitted that file once under
    BUILTIN_STAT_FOLDER and did not repeat it, so a missing file falls back there."""
    if window == 'builtin':
        builtin_csv = stat_folder / 'di-nature2019-builtin-long.csv'
        if not builtin_csv.exists():
            stat_folder = BUILTIN_STAT_FOLDER
    key = (str(stat_folder), algo, window)
    if key not in _window_long_cache:
        stats_w = load_all_algorithm_stats(stat_folder, [algo], window=window)
        _window_long_cache[key] = _get_long_df(stats_w, algo)
    return _window_long_cache[key]


def _teamsize_D_marginal(stat_folder: Path, algo: str, window: str,
                         max_pub_decade: int | None = None):
    """Mean D per DISPLAY team-size bin for one (algo, window), optionally restricted to
    pub_decade <= max_pub_decade. None when the underlying long-CSV is missing."""
    long_df = _load_window_long(stat_folder, algo, window)
    if long_df is None:
        return None
    if max_pub_decade is not None:
        long_df = long_df[long_df.index.get_level_values('pub_decade').astype(int) <= max_pub_decade]
    return weighted_marginal(long_df, ['teamsize_group']).reindex(TEAMSIZE_LABELS)


def _fill_teamsize_D_by_window_axes(axes, stat_folder, algorithms, windows, max_pub_decade: int):
    """Draw one D-vs-teamsize overlay panel per algorithm onto *axes* (1d, len == algorithms).
    Every line, the builtin score and the x-tick counts use pub_decade <= max_pub_decade."""
    over = [w for w in windows
            if WINDOW_SAMPLE_CAP[w] is not None and max_pub_decade > WINDOW_SAMPLE_CAP[w]]
    if over:
        raise ValueError(f'pub_decade <= {max_pub_decade} lies past the '
                         f'citation_window_based_analysis cap of {over}')
    panel_colors = {'nature2019': ALGORITHM2COLOR['nature2019'],
                    'algo4': ALGORITHM2COLOR['algo4']}
    line_alphas = np.linspace(0.3, 0.9, len(windows))
    x = np.arange(len(TEAMSIZE_LABELS))
    axes = list(axes)
    for col, algo in enumerate(algorithms):
        _ax = axes[col]
        color = panel_colors.get(algo, ALGORITHM2COLOR.get(algo, 'gray'))
        for window, alpha in zip(windows, line_alphas):
            ts_df = _teamsize_D_marginal(stat_folder, algo, window, max_pub_decade)
            if ts_df is None:
                continue
            _ax.plot(x, ts_df['mean_D'].values, marker='o', markersize=3.5,
                     color=color, alpha=alpha, label=WINDOW_LABELS.get(window, window))
        # SciSciNet native disruption overlay (nature2019 panel only): the builtin score
        # TRANSFERRED onto the OpenAlex population by paper-id join (77.4% matched — SciSciNet's
        # full-doctype meta vs OpenAlex's article-only network; see project/README.md),
        # aggregated on OpenAlex axes as di-nature2019-builtin-long.csv.
        if algo == 'nature2019':
            native = _teamsize_D_marginal(stat_folder, 'nature2019', 'builtin', max_pub_decade)
            if native is not None:
                _ax.plot(x, native['mean_D'].values, marker='s', markersize=3.5, linestyle='--',
                         color=color, alpha=1, label='SciSciNet built-in')
        counts_df = _teamsize_D_marginal(stat_folder, algo, 'diInf', max_pub_decade)
        counts = counts_df['count'] if counts_df is not None else pd.Series(dtype=float)
        tick_labels = [f'{b}\n{_compact_count(counts.get(b, float("nan")))}' for b in TEAMSIZE_LABELS]
        _ax.set_xticks(list(x))
        _ax.set_xticklabels(tick_labels, fontsize=7)
        _ax.set_xlabel('Team size ')#(bin / n papers)')
        _ax.axhline(0, color='grey', linewidth=0.6, linestyle=':')
        _ax.grid(alpha=0.25, linewidth=0.4)
        _ax.legend(fontsize=8, frameon=False)
    axes[0].set_ylabel('Mean D-score')


def visualize_teamsize_D_by_window(name: str,
                                   stat_folder: Path = DEFAULT_STAT_FOLDER,
                                   algorithms=('nature2019', 'algo4'),
                                   windows=WINDOW_TRAPEZOID['window30'][0],
                                   max_pub_decade: int = WINDOW_TRAPEZOID['window30'][1]):
    """Mean D vs team size, one line per citation window + the SciSciNet builtin score
    (dashed black, nature2019 panel); one panel per algorithm. Team size on the display
    scheme (1..9,10+). Cohort: pub_decade <= max_pub_decade (pre-1950 included) for every
    line; x-tick counts from the diInf file on the same cohort."""
    fig, axes = plt.subplots(1, len(algorithms), figsize=(5.5 * len(algorithms), 4.5),
                             sharey=False, squeeze=False)
    _fill_teamsize_D_by_window_axes(axes[0], stat_folder, algorithms, windows, max_pub_decade)
    _add_panel_labels(axes[0], x_offset=-0.10)
    fig.tight_layout()
    savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-teamsize-D-by-{name}-pub_decade<={max_pub_decade}.pdf')


def visualize_nratio_debias(stat_folder: Path = DEFAULT_STAT_FOLDER):
    """Three 1:1 panels: (a) reflen-Nratio on the real-world network (no title);
    (b)–(c) teamsize-D overlays of the window30 window set (nature2019, algo4), every line
    on the data_filters.Nratio-debias sample (pub_decade <= NRATIO_DEBIAS_DECADE_MAX,
    pre-1950 included).

    Panel a reads nature2019 / diInf (closest OpenAlex window to the transferred builtin D
    on fig2-c) so its two curves are paper-level mean(N_F/Σ) and mean(N_B/Σ) when the
    2026-09-04 Stage F columns are present. Their difference equals that file's mean_D,
    not the builtin curve."""
    windows, _ = WINDOW_TRAPEZOID['window30']
    algorithms = ('nature2019', 'algo4')
    panel_size = 4.8
    fig, axes = plt.subplots(1, 3, figsize=(panel_size * 3, panel_size),
                             sharey=False, squeeze=False, layout='constrained')
    stats_inf = load_all_algorithm_stats(stat_folder, ['nature2019'], window='diInf')
    visualize_reflen_N_ratio(algorithm='nature2019', stat_folder=stat_folder,
                             all_stats=stats_inf, ax=axes[0, 0])
    axes[0, 0].set_title('')
    _fill_teamsize_D_by_window_axes(axes[0, 1:], stat_folder, algorithms, windows,
                                    NRATIO_DEBIAS_DECADE_MAX)
    for _ax in axes[0, 1:]:
        _ax.spines['right'].set_visible(False)
    for _ax in axes.flat:
        _ax.set_box_aspect(1)
    _add_panel_labels_aligned(axes[0], x_offset=-0.10)
    savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-'
                                 f'{SOURCE_TAG}-Nratio-debias.pdf',
            hide_right_spine=False, tight_layout=False)


BUILTIN_TEAMSIZE_D_LABEL = 'SciSciNet built-in'    # same wording as the by-window overlay


def visualize_teamsize_D_builtin(stat_folder: Path = DEFAULT_STAT_FOLDER,
                                 max_pub_decade: int | None = None,
                                 ax=None):
    """SciSciNet builtin D vs team size on its own (1:1 square, ~1/5 of an A4).

    The global pub_year <= SAMPLE_YEAR_MAX sample from _get_long_df applies (pre-1950 papers
    included); *max_pub_decade* can tighten
    the upper end further. Single line, so it is drawn solid and carries no legend —
    the y-label names the score."""
    ts = _teamsize_D_marginal(stat_folder, 'nature2019', 'builtin', max_pub_decade)
    if ts is None:
        logger.warning("teamsize-D-builtin: missing di-nature2019-builtin-long.csv in "
                       f"{stat_folder} (fallback {BUILTIN_STAT_FOLDER})")
        return

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=SMALL_SQUARE_FIGSIZE)
    x = np.arange(len(TEAMSIZE_LABELS))
    ax.plot(x, ts['mean_D'].values, marker='s', markersize=3.5, linewidth=5,
            color=BUILTIN_REFLEN_D_COLOR)
    ax.set(xlabel='Team size', ylabel=f'Mean D-score ({BUILTIN_TEAMSIZE_D_LABEL})',
           xticks=list(x), xticklabels=TEAMSIZE_LABELS)
    ax.axhline(0, color='grey', linewidth=0.6, linestyle=':')
    ax.grid(alpha=0.25, linewidth=0.4)
    if _save:
        cohort = f'-pub_decade<={max_pub_decade}' if max_pub_decade is not None else ''
        plt.tight_layout()
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-'
                                     f'{SOURCE_TAG}-teamsize-D-builtin{cohort}.pdf')


def visualize_teamsize_D_builtin_vs_diInf(stat_folder: Path = DEFAULT_STAT_FOLDER,
                                          max_pub_decade: int | None = None,
                                          ax=None):
    """The two lines the manuscript contrasts, on ONE panel with two y-axes: SciSciNet builtin
    (left) and algo4 / unlinked DI-inf (right) — panels (a) and (b) of the by-window figures.

    Both inherit the global pub_year <= SAMPLE_YEAR_MAX sample (pre-1950 papers included);
    *max_pub_decade* can tighten the upper end.
    The scales are set independently: the two differ by ~an order of magnitude, so a shared
    axis flattens the builtin curve."""
    ts_builtin = _teamsize_D_marginal(stat_folder, 'nature2019', 'builtin', max_pub_decade)
    ts_inf = _teamsize_D_marginal(stat_folder, 'algo4', 'diInf', max_pub_decade)
    if ts_builtin is None and ts_inf is None:
        logger.warning("teamsize-D-builtin-vs-diInf: neither builtin nor algo4 diInf available")
        return

    _save = ax is None
    if ax is None:
        fig, ax1 = plt.subplots(figsize=SMALL_SQUARE_FIGSIZE)
    else:
        ax1 = ax
    ax2 = ax1.twinx()
    x = np.arange(len(TEAMSIZE_LABELS))
    inf_color = ALGORITHM2COLOR['algo4']        # same red as panel (b) of the window figures
    MARGIN_FRAC = 0.05

    # No legend: the two lines cross in an X, leaving no free corner at this size, and the
    # colour-matched y-labels already name them.
    for _ax, ts, color, linestyle, marker, ylabel in (
            (ax1, ts_builtin, BUILTIN_REFLEN_D_COLOR, '-', 's',
             f'Standard Disruption Index ({BUILTIN_TEAMSIZE_D_LABEL})'),
            (ax2, ts_inf, inf_color, '-', MARKERS['algo4'],
             r'Standard Disruption Index (reference balanced)')):  # , citation window = $\infty$
        if ts is None:
            continue
        y = ts['mean_D'].values.astype(float)
        margin = MARGIN_FRAC * max(float(np.nanmax(y) - np.nanmin(y)), 1e-9)
        _ax.set_ylim(float(np.nanmin(y)) - margin, float(np.nanmax(y)) + margin)
        _ax.plot(x, y, marker=marker, markersize=3.5, linewidth=5, linestyle=linestyle, color=color)
        _ax.set_ylabel(ylabel, color=color, fontsize=8)
        _ax.tick_params(axis='y', labelcolor=color, colors=color)

    ax1.set(xlabel='Team size', xticks=list(x), xticklabels=TEAMSIZE_LABELS)
    ax1.spines['left'].set_color(BUILTIN_REFLEN_D_COLOR)
    ax1.spines['right'].set_visible(False)
    ax2.spines['right'].set_color(inf_color)
    ax1.grid(alpha=0.25, linewidth=0.4)

    if _save:
        cohort = f'-pub_decade<={max_pub_decade}' if max_pub_decade is not None else ''
        plt.tight_layout()
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-'
                                     f'{SOURCE_TAG}-teamsize-D-builtin-vs-diInf{cohort}.pdf',
                hide_right_spine=False)


def visualize_teamsize_D_builtin_shuffled(stat_folder: Path = DEFAULT_STAT_FOLDER,
                                          ax=None):
    """Mean D vs team size: SciSciNet builtin (di-nature2019-builtin-long.csv) vs D_shuffled."""
    long_builtin = _load_window_long(stat_folder, 'nature2019', 'builtin')
    long_shuffled = _load_window_long(stat_folder, 'shuffledDI', 'diInf')
    series = [
        (BUILTIN_REFLEN_D_LABEL, long_builtin, BUILTIN_REFLEN_D_COLOR, 's'),
        (ALGORITHM2LABEL['shuffledDI'], long_shuffled,
         ALGORITHM2COLOR['shuffledDI'], MARKERS['shuffledDI']),
    ]

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(4, 4))
    x = np.arange(len(TEAMSIZE_LABELS))
    for label, long_df, color, marker in series:
        if long_df is None:
            logger.warning(f"teamsize-D-builtin-shuffled: missing data for {label}")
            continue
        ts_df = weighted_marginal(long_df, ['teamsize_group']).reindex(TEAMSIZE_LABELS)
        ax.errorbar(x, ts_df['mean_D'].values,
                    yerr=ts_df['std_D'].values / np.sqrt(ts_df['count'].values),
                    label=label, color=color, linewidth=LW, alpha=0.7,
                    marker=marker, capsize=3, markersize=6)
    # ax.axhline(0, color='grey', linewidth=0.6, linestyle=':')
    ax.set(xlabel='Team size', ylabel='Standard Disruption Index',
           xticks=x, xticklabels=TEAMSIZE_LABELS)
    ax.legend(frameon=False)
    ax.grid(alpha=0.25, linewidth=0.4)
    if _save:
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-'
                                     f'{SOURCE_TAG}-teamsize-D-builtin-shuffled.pdf')


def visualize_reflen_D_builtin_shuffled(stat_folder: Path = DEFAULT_STAT_FOLDER,
                                         ax=None):
    """Mean D vs reference count: SciSciNet builtin vs D_shuffled (shuffledDI, DI-inf)."""
    long_builtin = _load_window_long(stat_folder, 'nature2019', 'builtin')
    long_shuffled = _load_window_long(stat_folder, 'shuffledDI', 'diInf')
    series = [
        (BUILTIN_REFLEN_D_LABEL, long_builtin, BUILTIN_REFLEN_D_COLOR, 's'),
        (ALGORITHM2LABEL['shuffledDI'], long_shuffled,
         ALGORITHM2COLOR['shuffledDI'], MARKERS['shuffledDI']),
    ]
    reflen_labels = REFLEN_LABELS_FILTERED[:-1]
    reflen_x = np.array(REFLEN_NUMERIC_FILTERED[:-1], dtype=float)

    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(4, 4))
    for label, long_df, color, marker in series:
        if long_df is None:
            logger.warning(f"reflen-D-builtin-shuffled: missing data for {label}")
            continue
        rl_df = weighted_marginal(long_df, ['reflen_group']).reindex(REFLEN_LABELS_FILTERED)
        rl_df = rl_df.loc[reflen_labels]
        ax.errorbar(reflen_x, rl_df['mean_D'].values,
                    yerr=rl_df['std_D'].values / np.sqrt(rl_df['count'].values),
                    label=label, color=color, linewidth=LW, alpha=0.7,
                    marker=marker, capsize=3, markersize=6)
    ax.set(xlabel='Reference Count', ylabel='Standard Disruption Index', xscale='log')
    ax.legend(frameon=False)
    ax.grid(alpha=0.25, linewidth=0.4)
    if _save:
        savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-'
                                     f'{SOURCE_TAG}-reflen-D-builtin-shuffled.pdf')


def visualize_window_trapezoid_family(stat_folder: Path = DEFAULT_STAT_FOLDER):
    """Emit all four trapezoid window figures (teamsize-D-by-window{30,20,10,5}.pdf)."""
    for name, (windows, max_dec) in WINDOW_TRAPEZOID.items():
        visualize_teamsize_D_by_window(name, stat_folder=stat_folder,
                                       windows=windows, max_pub_decade=max_dec)


def _compact_count(n) -> str:
    if pd.isna(n):
        return '0'
    n = int(n)
    return f'{n / 1e6:.1f}M' if n >= 1e6 else (f'{n / 1e3:.0f}k' if n >= 1e3 else str(n))


# =============================================================================
# Validation CSVs (plot-only). Numbers come from the Stage H2 common-sample run in
# VALIDATION_FOLDER (stageH2-auc.csv, stageH2-roc.csv.gz). Each metric in
# visualization.validation-auc / validation-roc names a `source`; the row plotted is the
# `scorer` that computation.validation lists for that source, matched exactly against the
# CSV `scorer` column. A missing row is an error, never a nearby substitute.
# =============================================================================

VALIDATION_BASE_FOLDER = ROOT / 'data-intermediate' / 'validation'
# Common-sample Stage H2 run (A4). Replaces the 2026-07-29 empirical-validation CSVs.
VALIDATION_FOLDER = VALIDATION_BASE_FOLDER / '2026-09-24'
VALIDATION_AUC_NAME = 'stageH2-auc.csv'
VALIDATION_ROC_NAME = 'stageH2-roc.csv.gz'
# Seed-level scorers (1D-seed-<k>, 1D-mean-of-seed-aucs) are not the AUC of mean D.
_SEED_LEVEL_SCORER = re.compile(r'-seed-\d+$|mean-of-seed')


def _read_validation_table(path: Path, window: Optional[str] = None) -> pd.DataFrame:
    """Stage H2 AUC or ROC table, limited to *window*."""
    df = pd.read_csv(path)
    missing = {'dataset', 'scorer'} - set(df.columns)
    if missing:
        raise ValueError(f'{path.name}: not a Stage H2 table (missing {sorted(missing)})')
    if window and 'window' in df.columns:
        df = df[df['window'].astype(str) == str(window)]
        if df.empty:
            raise ValueError(f'{path.name}: no rows for window {window}')
    return df


def resolve_validation_csvs(validation_folder: Optional[Path] = None) -> Tuple[Path, Path]:
    """(roc_csv, auc_csv) in *validation_folder*, default VALIDATION_FOLDER."""
    folder = Path(validation_folder) if validation_folder is not None else VALIDATION_FOLDER
    roc, auc = folder / VALIDATION_ROC_NAME, folder / VALIDATION_AUC_NAME
    for path in (roc, auc):
        if not path.exists() or path.stat().st_size == 0:
            raise FileNotFoundError(f'validation CSV missing or empty: {path}')
    logger.info(f'validation CSVs: {folder.name}')
    return roc, auc


def _validation_scorer(metric: dict, cfg: dict) -> str:
    """Stage H2 scorer for a visualization metric, from computation.validation (by source)."""
    source = _metric_field(metric, 'source')
    entries = [m for m in cfg['computation']['validation']['metrics']
               if _metric_field(m, 'source') == source]
    if len(entries) != 1:
        raise ValueError(f'computation.validation must list {source!r} once, found {len(entries)}')
    scorer = entries[0].get('scorer')
    if not scorer:
        raise ValueError(f'computation.validation: {source!r} has no scorer')
    value = _metric_field(metric, 'value')
    if value in ('auc_of_mean_d', 'mean_d_roc') and _SEED_LEVEL_SCORER.search(str(scorer)):
        raise ValueError(f'{source}: value {value} needs the mean-D scorer, got {scorer!r}')
    return str(scorer)


# =============================================================================
# Visualize: combined ROC/AUC validation figure (R8)
# =============================================================================

def _validation_metric_auc(auc_df: pd.DataFrame, dataset: str, scorer: str) -> float:
    hit = auc_df.loc[(auc_df['dataset'] == dataset) & (auc_df['scorer'] == scorer), 'auc']
    if len(hit) != 1:
        raise ValueError(f'expected one AUC row for ({dataset}, {scorer}), found {len(hit)}')
    return float(hit.iloc[0])


def _validation_auc_metric_style(auc_cfg: dict) -> Optional[Tuple[dict, dict, str, str, str, str]]:
    """(std_metric, oned_metric, std_label, oned_label, std_color, oned_color), or None."""
    if len(auc_cfg.get('metrics') or []) < 2:
        return None
    std_metric, oned_metric = auc_cfg['metrics'][0], auc_cfg['metrics'][1]
    std_label = _metric_field(std_metric, 'name', default='Standard disruption metric')
    oned_label = _metric_field(oned_metric, 'name', default='1D')
    std_color = _source_color(_metric_field(std_metric, 'source'))
    oned_color = _source_color(_metric_field(oned_metric, 'source'))
    return std_metric, oned_metric, std_label, oned_label, std_color, oned_color


def _validation_auc_panel_rows(auc: pd.DataFrame, auc_cfg: dict, cfg: dict,
                               std_metric: dict, oned_metric: dict) -> list:
    """[(dataset, title, auc_std, auc_1d), ...] in alphabetical display-title order."""
    present = set(auc['dataset'].unique())
    benchmarks = [b for b in auc_cfg['benchmarks'] if b in present]
    missing = set(auc_cfg['benchmarks']) - set(benchmarks)
    if missing:
        logger.warning(f'validation-combined: benchmarks absent from AUC CSV: {sorted(missing)}')
    std_scorer = _validation_scorer(std_metric, cfg)
    oned_scorer = _validation_scorer(oned_metric, cfg)
    rows = []
    for ds in benchmarks:
        rows.append((ds, BENCHMARK_TITLES.get(ds, ds),
                     _validation_metric_auc(auc, ds, std_scorer),
                     _validation_metric_auc(auc, ds, oned_scorer)))
    # Unordered categories: alphabetical order, not a ranking by either metric.
    rows.sort(key=lambda row: _benchmark_alpha_key(row[1]))
    return rows


def visualize_validation_auc(ax=None, panel_rows: Optional[list] = None,
                             auc_csv: Path = None,
                             disrupt_config: Optional[dict] = None,
                             std_label: Optional[str] = None,
                             oned_label: Optional[str] = None,
                             std_color: Optional[str] = None,
                             oned_color: Optional[str] = None,
                             panel_letter: str = '',
                             x_offset: float = -0.20,
                             y_offset: float = 0.02,
                             panel_fontsize: float = 14):
    """Vertical AUC dumbbell for validation-combined panel a / Figure 1.

    Draws on *ax*. When *ax* is None, writes a standalone 4×4 square (same
    canvas as teamsize-reflen.pdf) with no panel letter. Pass *panel_rows*
    (dataset, title, auc_std, auc_1d) when the caller already loaded the CSVs;
    otherwise this function resolves the AUC CSV via disrupt.yaml. If
    *panel_letter* is nonempty, label this axis. Returns *ax*.
    """
    _save = ax is None
    if ax is None:
        fig, ax = plt.subplots(figsize=(8, 8))
    if panel_rows is None:
        cfg = disrupt_config if disrupt_config is not None else DISRUPT_CFG
        auc_cfg = _validation_section(cfg, 'validation-auc')
        style = _validation_auc_metric_style(auc_cfg)
        if style is None:
            raise ValueError('validation-auc: disrupt.yaml must list two metrics')
        std_metric, oned_metric, yaml_std, yaml_1d, yaml_std_c, yaml_1d_c = style
        std_label = std_label or yaml_std
        oned_label = oned_label or yaml_1d
        std_color = std_color or yaml_std_c
        oned_color = oned_color or yaml_1d_c
        auc_csv = auc_csv or resolve_validation_csvs()[1]
        auc = _read_validation_table(auc_csv, _validation_window_from_config(cfg))
        panel_rows = _validation_auc_panel_rows(auc, auc_cfg, cfg, std_metric, oned_metric)
    if std_label is None or oned_label is None or std_color is None or oned_color is None:
        logger.warning('validation-auc: missing metric labels/colors; skipping')
        if _save:
            plt.close(fig)
        return None

    n = len(panel_rows)
    for i, (dataset, title, a_std, a_1d) in enumerate(panel_rows):
        if a_std is None or a_1d is None:
            logger.warning(f'validation-auc: missing AUC for {dataset} '
                           f'(std={a_std}, 1D={a_1d}); panel may be incomplete')
        ax.plot([i, i], [a_std, a_1d], color='0.7', lw=3, zorder=1, solid_capstyle='round')
        ax.scatter([i], [a_std], color=std_color, s=110, zorder=3)
        ax.scatter([i], [a_1d], color=oned_color, s=110, zorder=3)
        if a_std is not None:
            ax.annotate(f"{a_std:.2f}", (i, a_std), textcoords='offset points', xytext=(0, -11),
                        ha='center', va='top', color=std_color, fontsize=9, fontweight='bold')
        if a_1d is not None:
            ax.annotate(f"{a_1d:.2f}", (i, a_1d), textcoords='offset points', xytext=(0, 8),
                        ha='center', va='bottom', color=oned_color, fontsize=9, fontweight='bold')
    ax.axhline(0.5, ls='--', color='0.5', lw=1.2, zorder=0)
    yaxis = ax.get_yaxis_transform()
    ax.text(0.01, 0.01, 'worse than\nchance', transform=yaxis, color='0.5',
            fontsize=8, ha='left', va='bottom', clip_on=False)
    ax.text(0.01, 0.50, 'random\nguess', transform=yaxis, color='0.5',
            fontsize=8, ha='left', va='center', clip_on=False)
    ax.text(0.01, 1.01, 'perfect\ndiscrimination', transform=yaxis, color='0.5',
            fontsize=8, ha='left', va='bottom', clip_on=False)
    ax.set_xticks(range(n))
    ax.set_xticklabels([])
    ax.set_xlim(-0.5, n - 0.5)
    ax.set_ylim(-0.04, 1.08)
    # Tick labels with mathtext + newline fail to wrap; annotate as Text like ROC titles.
    for i, (dataset, title, _, _) in enumerate(panel_rows):
        ax.annotate(BENCHMARK_XTICK_TITLES.get(dataset, title),
                    xy=(i, 0), xycoords=('data', 'axes fraction'),
                    xytext=(0, -6), textcoords='offset points',
                    ha='center', va='top', fontsize=7.5, linespacing=1.05)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.set_ylabel('Area under the ROC curve (AUC)', fontsize=10)
    ax.scatter([], [], color=std_color, s=90, label=std_label)
    ax.scatter([], [], color=oned_color, s=90, label=oned_label)
    ax.legend(loc='lower right', frameon=False, fontsize=9.5)
    ax.grid(axis='y', ls=':', color='0.85', zorder=0)
    ax.spines[['top', 'right']].set_visible(False)
    if panel_letter:
        _add_panel_label(ax, panel_letter, fontsize=panel_fontsize,
                         x_offset=x_offset, y_offset=y_offset)
    if _save:
        fig.subplots_adjust(left=0.18, right=0.96, bottom=0.22, top=0.92)
        savefig(fig, filename=ROOT / f'visualization/{_figure_date()}-'
                                     f'{SOURCE_TAG}-validation-auc.pdf',
                tight_layout=False)
    return ax


def visualize_validation_combined(roc_csv: Path = None, auc_csv: Path = None,
                                  disrupt_config: Optional[dict] = None):
    """Combined 3x3 ground-truth validation figure (R8): panel (a) vertical AUC
    dumbbell (benchmarks alphabetical by display title) + (b)-(g) per-benchmark
    ROC curves in the same order. Metric sources, labels, and aggregation rules
    come from code/disrupt.yaml (validation-auc / validation-roc)."""
    from matplotlib.gridspec import GridSpec

    cfg = disrupt_config if disrupt_config is not None else DISRUPT_CFG
    auc_cfg = _validation_section(cfg, 'validation-auc')
    roc_cfg = _validation_section(cfg, 'validation-roc')
    if len(auc_cfg['metrics']) < 2 or len(roc_cfg['metrics']) < 2:
        raise ValueError('validation-combined: disrupt.yaml must list two metrics per section')

    std_roc_spec, oned_roc_spec = roc_cfg['metrics'][0], roc_cfg['metrics'][1]
    std_metric, oned_metric, std_label, oned_label, std_color, oned_color = (
        _validation_auc_metric_style(auc_cfg))

    window = _validation_window_from_config(cfg)
    default_roc, default_auc = resolve_validation_csvs()
    roc = _read_validation_table(roc_csv or default_roc, window)
    auc = _read_validation_table(auc_csv or default_auc, window)
    std_roc_scorer = _validation_scorer(std_roc_spec, cfg)
    oned_roc_scorer = _validation_scorer(oned_roc_spec, cfg)

    panel_rows = _validation_auc_panel_rows(auc, auc_cfg, cfg, std_metric, oned_metric)

    # 3x3 grid: panel (a) spans rows 0–2 col 0 (half width); (b)–(g) fill cols 1–2 row-major.
    fig = plt.figure(figsize=VALIDATION_COMBINED_FIGSIZE)
    gs = GridSpec(3, 3, figure=fig, **VALIDATION_COMBINED_GS)
    panel_axes = []

    axa = fig.add_subplot(gs[:, 0])
    visualize_validation_auc(axa, panel_rows=panel_rows, std_label=std_label,
                             oned_label=oned_label, std_color=std_color, oned_color=oned_color)
    panel_axes.append(axa)

    positions = [(r, c) for r in range(3) for c in (1, 2)]
    for k, (dataset, title, _, _) in enumerate(panel_rows):
        r, c = positions[k]
        ax = fig.add_subplot(gs[r, c])
        for scorer, label, color in ((std_roc_scorer, std_label, std_color),
                                     (oned_roc_scorer, oned_label, oned_color)):
            sub = roc[(roc['dataset'] == dataset) & (roc['scorer'] == scorer)]
            if sub.empty:
                raise ValueError(f'validation-combined: no ROC points for ({dataset}, {scorer})')
            sub = sub.sort_values(['fpr', 'tpr'])
            ax.plot(sub['fpr'], sub['tpr'], color=color, lw=2.5, label=label)
        ax.plot([0, 1], [0, 1], '--', color='grey', lw=1, label='Random guess')
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.set_xticks([0, 0.5, 1])
        ax.set_yticks([0, 0.5, 1])
        ax.set_title(title, fontsize=10, loc='center')
        if 0 == r and 1 == c:
            ax.legend(loc='lower right', frameon=False, fontsize=6.5)
        ax.spines[['top', 'right']].set_visible(False)
        if r == 2:
            ax.set_xlabel('False Positive Rate', fontsize=8)
        if c == 1:
            ax.set_ylabel('True Positive Rate', fontsize=8)
        panel_axes.append(ax)

    _add_panel_labels(panel_axes, fontsize=14, x_offset=-0.20)
    out = ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-validation-combined.pdf'
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, bbox_inches='tight', transparent=True, dpi=300)
    logger.info(f'validation-combined: saved {out}')


# =============================================================================
# Paper figures: the final manuscript layout (user 2026-08-17)
#
# These compose the panels the manuscript keeps into their submission layout. Every function
# they call already existed and is left untouched, so all the pre-existing standalone and
# combined outputs are still produced next to these.
# =============================================================================

def _plot_reflen_D_merged(ax, stat_folder: Path, window: str = 'builtin',
                          algorithm: str = 'nature2019'):
    """D vs reference count: one curve per team-size bin PLUS the all-paper curve, over a grey
    reference-count density on a twin axis.

    Merges what used to be panels a (all papers) and c (by team size) of
    reflen-builtin-D-combined into a single panel. The tail reflen bin is dropped from every
    series: its representative x is the bin's lower bound, so plotting it would stretch the log
    axis and place a wide pooled bin next to single-value bins. (visualize_reflen_D_by_teamsize
    keeps that bin; it is left as is for the standalone figure.)"""
    long_df = _load_window_long(stat_folder, algorithm, window)
    if long_df is None:
        logger.warning(f"reflen-D merged panel: no data for {algorithm}/{window}")
        return None

    labels = REFLEN_LABELS_FILTERED[:-1]
    reflen_x = REFLEN_NUMERIC_FILTERED[:-1]

    tr_df = weighted_marginal(long_df, ['teamsize_group', 'reflen_group'])
    rl_df = weighted_marginal(long_df, ['reflen_group']).reindex(REFLEN_LABELS_FILTERED)

    # Reference-count density: normalized over every bin, drawn over the plotted range only.
    prob = rl_df['count'] / rl_df['count'].sum()
    density = (prob / REFLEN_BIN_WIDTHS_FILTERED).loc[labels]

    ax_twin = ax.twinx()
    ax_twin.fill_between(reflen_x, density.values, alpha=0.10, color='grey', edgecolor=None)
    ax_twin.set_ylabel('Probability Density', color='grey', alpha=0.6)
    ax_twin.tick_params(axis='y', colors='grey', labelcolor='grey')
    ax_twin.spines['right'].set_color('grey')
    ax_twin.spines['right'].set_alpha(0.6)
    for sp in ['top', 'left', 'bottom']:
        ax_twin.spines[sp].set_visible(False)

    ts_handles, ts_labels = [], []
    for ts_group in TEAMSIZE_LABELS:
        try:
            sub = tr_df.loc[ts_group].reindex(labels)
        except KeyError:
            continue
        line, = ax.plot(reflen_x, sub['mean_D'].values, label=ts_group,
                        color=TEAMSIZE_COLORS[ts_group], linewidth=LW, alpha=0.5)
        ts_handles.append(line)
        ts_labels.append(ts_group)

    overall = rl_df.loc[labels, 'mean_D'].values.astype(float)
    line_all, = ax.plot(reflen_x, overall, color='black', linewidth=LW * 1.2, alpha=0.9,
                        zorder=10, label='All papers')

    ax.set(xlabel='Reference Count', ylabel='Average Disruption', xscale='log')
    ax.spines[['top', 'right']].set_visible(False)
    # The curves must sit above the density fill, which lives on the twin axis.
    ax.set_zorder(ax_twin.get_zorder() + 1)
    ax.patch.set_visible(False)

    # One legend for all eleven curves: the pooled one reads as another team-size entry ('all')
    # rather than needing a second legend box of its own.
    ax.legend([line_all] + ts_handles, ['all'] + ts_labels, title='Team Size',
              loc='upper center', ncols=3, frameon=False, fontsize=8)
    return ax


def visualize_paper_fig2_teamsize_reflen_D(stat_folder: Path = DEFAULT_STAT_FOLDER,
                                           all_stats=None, window: str = 'builtin'):
    """Paper Figure 2: the merged R2+R3 figure (user 2026-08-17).

    (a) reference-count distribution by team size   [was teamsize-reflen-combined panel c]
    (b) mean reference count vs team size, broken y [was the standalone teamsize-reflen figure]
    (c) D vs reference count, by team size + all papers  [was reflen-builtin-D-combined a + c]

    Panel b is a broken-y pair, so the figure is laid out with an explicit GridSpec rather than
    plt.subplots. Panels a/b read the full-sample Inf CSV (no citation-window completeness
    cutoff — they plot team size / reflen, not D); panel c reads the transferred SciSciNet
    built-in score, matching the figure it replaces."""
    from matplotlib.gridspec import GridSpec

    if all_stats is None:
        all_stats = load_all_algorithm_stats(stat_folder, ['nature2019'], window=COVARIATE_WINDOW)
    long_df = _get_long_df(all_stats, 'nature2019')
    if long_df is None:
        logger.warning("paper-fig2: no nature2019 data")
        return

    fig = plt.figure(figsize=(18, 5))
    gs = GridSpec(1, 3, figure=fig, wspace=0.30, left=0.06, right=0.95, bottom=0.13, top=0.93)

    ax_a = fig.add_subplot(gs[0, 0])
    visualize_reflen_distri_by_teamsize_original(ax=ax_a, stat_folder=stat_folder,
                                                 all_stats=all_stats)

    ts_df = weighted_marginal(long_df, ['teamsize_group']).reindex(TEAMSIZE_LABELS)
    ax_b_hi, ax_b_lo = _plot_teamsize_reflen_broken_y_at(fig, gs[0, 1], ts_df)

    ax_c = fig.add_subplot(gs[0, 2])
    _plot_reflen_D_merged(ax_c, stat_folder, window=window)

    # Spines are set here rather than by savefig, which can only apply one rule to every axes in
    # the figure: panel c's twin must keep its right spine (it carries the grey density axis)
    # while the other panels must lose theirs, and panel b's broken pair has already dropped the
    # two spines that face the break.
    for _ax in (ax_a, ax_b_hi, ax_c):
        _ax.spines['top'].set_visible(False)
    for _ax in (ax_a, ax_b_hi, ax_b_lo, ax_c):
        _ax.spines['right'].set_visible(False)

    _add_panel_labels([ax_a, ax_b_hi, ax_c], x_offset=-0.12, fontsize=20)
    savefig(fig, filename=ROOT / f'visualization/{_figure_date()}-'
                                 f'{SOURCE_TAG}-paper-fig2-teamsize-reflen-D.pdf',
            hide_top_spine=False, hide_right_spine=False, tight_layout=False)


def visualize_si_teamsize_reflen_marginals(stat_folder: Path = DEFAULT_STAT_FOLDER,
                                           all_stats=None):
    """SI figure: the two marginal distributions dropped from the main text (panels a and b of
    the old teamsize-reflen-combined)."""
    if all_stats is None:
        all_stats = load_all_algorithm_stats(stat_folder, ['nature2019'], window=COVARIATE_WINDOW)
    fig, axes = plt.subplots(ncols=2, nrows=1, figsize=(12, 4.5))
    visualize_teamsize_distribution(ax=axes[0], stat_folder=stat_folder, all_stats=all_stats)
    visualize_reflen_distribution(ax=axes[1], stat_folder=stat_folder, all_stats=all_stats,
                                  algorithms=['nature2019'])
    _add_panel_labels(axes, x_offset=-0.12, fontsize=20)
    plt.tight_layout()
    savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-'
                                 f'{SOURCE_TAG}-si-marginal-distributions.pdf')


# =============================================================================
# Main
# =============================================================================

# Six validation benchmarks, in the order written to visualization/<date>.tex.
# APS is Physical Review Milestones (aps_milestones); sboy is Science Breakthrough
# of the Year; tot is the computer-science Test of Time award.
_KEY_NUMBER_BENCHMARKS = (
    ('turing_award', 'turing'),
    ('nobel', 'nobel'),
    ('lasker', 'lasker'),
    ('aps_milestones', 'aps'),
    ('science_breakthrough', 'sboy'),
    ('cs_test_of_time', 'tot'),
)


def _newcommand(name: str, value: str) -> str:
    if not name.isalpha():
        raise ValueError(f'LaTeX macro names may contain letters only: {name!r}')
    return '\\newcommand{\\' + name + '}{' + value + '}'


def _rounded_benchmark_aucs(auc_df: pd.DataFrame, scorer: str) -> dict:
    """AUC of one Stage H2 scorer on the six benchmarks, already rounded to 2 decimals."""
    shown = {}
    for dataset, suffix in _KEY_NUMBER_BENCHMARKS:
        raw = _validation_metric_auc(auc_df, dataset, scorer)
        if np.isnan(raw):
            raise RuntimeError(f'AUC is NaN for ({dataset}, {scorer})')
        shown[suffix] = float(f'{raw:.2f}')
        logger.info('AUC %s %s raw=%.6f shown=%.2f', scorer, dataset, raw, shown[suffix])
    return shown


def write_key_numbers(stat_folder: Path = DEFAULT_STAT_FOLDER,
                      disrupt_cfg: Optional[dict] = None,
                      validation_folder: Optional[Path] = None) -> Path:
    """Write visualization/<date>.tex: one \\newcommand per manuscript number.

    OAsize is the focal-paper count after the analysis filters in disrupt.yaml
    (data_filters.dscore_analysis), including pre-1950, on the unrestricted window.
    AUC macros match the validation-auc figure: the Stage H2 scorers that
    computation.validation names for its two metrics. OneDSingleAuthor and
    OneDMaxAuthors are mean 1D on the visualization.teamsize-D-default sample.
    """
    if disrupt_cfg is None:
        disrupt_cfg = DISRUPT_CFG
    lines = []

    long_df = _load_window_long(stat_folder, 'nature2019', COVARIATE_WINDOW)
    if long_df is None:
        raise RuntimeError('nature2019 diInf long-CSV missing; cannot count focal papers')
    n_focal = int(long_df['count'].sum())
    lines.append(_newcommand('OAsize', f'{n_focal:,}'))
    logger.info('OAsize (reflen>=%s, pub_year<=%s, including pre-1950) = %s',
                REFLEN_MIN, SAMPLE_YEAR_MAX, f'{n_focal:,}')

    # Reference-length filter loss: share of focal papers (pub_year <= SAMPLE_YEAR_MAX, before
    # any reflen filter) with reflen below the threshold. Bins 1..50 are single values.
    stats_inf = load_all_algorithm_stats(stat_folder, ['nature2019'], window=COVARIATE_WINDOW)
    seeds = stats_inf.get('nature2019') or {}
    raw_long = seeds[next(iter(seeds))].get('long') if seeds else None
    if raw_long is None:
        raise RuntimeError('nature2019 diInf long-CSV missing; cannot compute reflen loss')
    raw_long = _apply_sample_year_filter(raw_long, 'nature2019')
    reflen_level = raw_long.index.get_level_values('reflen_group').astype(str)
    n_before_reflen = float(raw_long['count'].sum())
    for threshold, name in ((REFLEN_MIN, 'ReflenFiveLoss'), (10, 'ReflenTenLoss')):
        dropped = reflen_level.isin([str(i) for i in range(1, threshold)])
        share = 100 * float(raw_long['count'].to_numpy()[np.asarray(dropped)].sum()) / n_before_reflen
        lines.append(_newcommand(name, f'{share:.2f}\\%'))
        logger.info('reflen >= %d drops %.4f%% of %s focal papers',
                    threshold, share, f'{int(n_before_reflen):,}')

    auc_cfg = _validation_section(disrupt_cfg, 'validation-auc')
    style = _validation_auc_metric_style(auc_cfg)
    if style is None:
        raise RuntimeError('validation-auc needs two metrics (DI and 1D)')
    std_metric, oned_metric = style[0], style[1]
    configured = set(auc_cfg['benchmarks'])
    missing = [ds for ds, _suffix in _KEY_NUMBER_BENCHMARKS if ds not in configured]
    if missing:
        raise RuntimeError(f'validation-auc benchmarks missing from config: {missing}')
    _roc_csv, auc_csv = resolve_validation_csvs(validation_folder)
    auc_df = _read_validation_table(auc_csv, _validation_window_from_config(disrupt_cfg))
    for prefix, metric in (('DI', std_metric), ('OneD', oned_metric)):
        shown = _rounded_benchmark_aucs(auc_df, _validation_scorer(metric, disrupt_cfg))
        lines.append(_newcommand(f'{prefix}AucLow', f'{min(shown.values()):.2f}'))
        lines.append(_newcommand(f'{prefix}AucHigh', f'{max(shown.values()):.2f}'))
        for _dataset, suffix in _KEY_NUMBER_BENCHMARKS:
            lines.append(_newcommand(f'{prefix}Auc{suffix.capitalize()}', f'{shown[suffix]:.2f}'))

    spec = _teamsize_d_default_spec(disrupt_cfg)
    ts_long = _teamsize_d_default_long(stat_folder, 'algo1')
    if ts_long is None:
        raise RuntimeError(f'algo1 {spec["window"]} long-CSV missing')
    ts = weighted_marginal(ts_long, ['teamsize_group']).reindex(TEAMSIZE_LABELS)
    single = float(ts.loc['1', 'mean_D'])
    largest = float(ts.loc['10+', 'mean_D'])
    lines.append(_newcommand('OneDSingleAuthor', f'{single:.2f}'))
    lines.append(_newcommand('OneDMaxAuthors', f'{largest:.2f}'))
    logger.info('1D teamsize-D-default (window %s, pub_decades %s, %s papers): '
                'teamsize 1 = %.6f, 10+ = %.6f', spec['window'], spec['pub_decades'] or 'all',
                f'{int(ts_long["count"].sum()):,}', single, largest)

    out = ROOT / 'visualization' / f'{_figure_date()}-numbers.tex'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    logger.info('wrote %s (%d macros)', out, len(lines))
    return out


def main():
    global SOURCE_TAG
    parser = argparse.ArgumentParser(description="Visualize algorithm evaluation results (long-CSV edition)")
    parser.add_argument("--stat_folder", type=Path, default=DEFAULT_STAT_FOLDER,
                        help="Folder containing *-long.csv evaluation files")
    parser.add_argument("--source-tag", type=str, default=SOURCE_TAG,
                        help="Data-source tag inserted into every output filename "
                             "(<date>-<tag>-<figure>.pdf); default 'openalex' for this edition.")
    parser.add_argument("--window", type=str, default=DEFAULT_WINDOW,
                        help="Observation window for the D / N-component figures that have "
                             f"no window in {DISRUPT_YAML.name} "
                             f"({', '.join(CITATION_WINDOWS)}). Team-size and reference-length "
                             f"figures always use {COVARIATE_WINDOW} (no citation-window "
                             "completeness cutoff; still the global "
                             f"pub_year<={SAMPLE_YEAR_MAX} sample; decade figures "
                             f"start at {DECADE_MIN}).")
    parser.add_argument("--validation-folder", type=Path, default=None,
                        help=f"Folder holding {VALIDATION_AUC_NAME} and {VALIDATION_ROC_NAME} "
                             f"(default: {VALIDATION_FOLDER.relative_to(ROOT)}).")
    args = parser.parse_args()
    SOURCE_TAG = args.source_tag
    disrupt_cfg = DISRUPT_CFG

    logger.info(f"Visualizing from: {args.stat_folder} (window={args.window}, "
                f"covariate-window={COVARIATE_WINDOW}, source-tag={SOURCE_TAG}, "
                f"config={DISRUPT_YAML.name})")

    all_stats = load_all_algorithm_stats(args.stat_folder, ALGORITHM_TABLES, window=args.window)
    all_stats_inf = load_all_algorithm_stats(args.stat_folder, ALGORITHM_TABLES,
                                             window=COVARIATE_WINDOW)

    visualize_teamsize_D_builtin_shuffled(stat_folder=args.stat_folder)
    visualize_reflen_D_builtin_shuffled(stat_folder=args.stat_folder)

    # Trapezoid window family: teamsize-D-by-window{30,20,10,5}.pdf; decade caps from
    # citation_window_based_analysis in disrupt.yaml (see WINDOW_TRAPEZOID).
    visualize_window_trapezoid_family(stat_folder=args.stat_folder)
    visualize_nratio_debias(stat_folder=args.stat_folder)

    # Standalone 1/5-of-A4 squares carved out of teamsize-D-by-window30 (user 2026-08-16).
    visualize_teamsize_D_builtin(stat_folder=args.stat_folder)
    visualize_teamsize_D_builtin_vs_diInf(stat_folder=args.stat_folder)

    visualize_teamsize_1D(stat_folder=args.stat_folder)

    # fig:debiased_result is the unrestricted window only. Finite windows in the
    # same yaml list are one SI figure, teamsize-D-combined-windows.
    combined_specs = _teamsize_d_combined_specs(disrupt_cfg)
    inf_specs = [spec for spec in combined_specs if spec['window'] == DEFAULT_WINDOW]
    if len(inf_specs) != 1:
        raise ValueError('disrupt.yaml visualization.teamsize-D-combined needs exactly one diInf entry')
    visualize_teamsize_D_merged(stat_folder=args.stat_folder, window=inf_specs[0]['window'],
                                pub_decades=inf_specs[0]['pub_decades'],
                                filename_suffix=f'-{inf_specs[0]["window"]}')
    visualize_teamsize_D_combined_windows(stat_folder=args.stat_folder)
    visualize_reflen_distri_by_teamsize_original(stat_folder=args.stat_folder, all_stats=all_stats_inf)
    visualize_reflen_distri_by_teamsize_unlinked(stat_folder=args.stat_folder, all_stats=all_stats_inf)
    visualize_reflen_cdf_by_teamsize(disrupt_cfg)
    # visualize_teamsize_D_inv_kappa(stat_folder=args.stat_folder, all_stats=all_stats)
    visualize_teamsize_reflen(stat_folder=args.stat_folder, all_stats=all_stats_inf, algorithms=['nature2019'])
    visualize_decade_teamsize(stat_folder=args.stat_folder, all_stats=all_stats_inf, algorithms=['nature2019'])
    visualize_decade_reflen(stat_folder=args.stat_folder, all_stats=all_stats_inf, algorithms=['nature2019'])
    visualize_decade_D(stat_folder=args.stat_folder, all_stats=all_stats, algorithms=['algo1'])
    visualize_decade_N(stat_folder=args.stat_folder, all_stats=all_stats, algorithms=['nature2019'])
    visualize_component_ratio(stat_folder=args.stat_folder, all_stats=all_stats, algorithms=['nature2019'])
    visualize_reflen_D(stat_folder=args.stat_folder, window='builtin', algorithms=['nature2019'])
    visualize_reflen_D_1d_vs_builtin(stat_folder=args.stat_folder)
    # Same diInf sample as Nratio / reflen-N-combined b–c.
    visualize_reflen_N(algorithm='nature2019', stat_folder=args.stat_folder,
                       all_stats=all_stats_inf)
    # Nratio: same paper-level mean(N_F/Σ), mean(N_B/Σ) on diInf as Nratio-debias panel a.
    # shuffledDI is already diInf-only; keep both curves on one y-axis (no twin).
    visualize_reflen_N_ratio(algorithm='nature2019', stat_folder=args.stat_folder,
                             all_stats=all_stats_inf)
    visualize_reflen_N_ratio(algorithm='shuffledDI', stat_folder=args.stat_folder,
                             all_stats=all_stats_inf, dual_axis=False)
    visualize_teamsize_distribution(stat_folder=args.stat_folder, all_stats=all_stats_inf)
    visualize_reflen_distribution(stat_folder=args.stat_folder, all_stats=all_stats_inf, algorithms=['nature2019'])
    visualize_teamsize_reflen_by_decade(algorithm='nature2019', stat_folder=args.stat_folder, all_stats=all_stats_inf)
    visualize_teamsize_D_by_decade(algorithm='nature2019', stat_folder=args.stat_folder, all_stats=all_stats)

    # Combined ROC/AUC validation figure (R8). PLOT-ONLY: Stage H2 CSVs; metric sources
    # and scorers from code/disrupt.yaml.
    roc_csv, auc_csv = resolve_validation_csvs(args.validation_folder)
    visualize_validation_auc(auc_csv=auc_csv, disrupt_config=disrupt_cfg)
    visualize_validation_combined(roc_csv=roc_csv, auc_csv=auc_csv, disrupt_config=disrupt_cfg)


    # =============================================================================
    # Combined: reflen-D, reflen-D-by-decade, reflen-D-by-teamsize
    # (SciSciNet builtin transferred score — di-nature2019-builtin-long.csv — NOT OpenAlex nature2019)
    # =============================================================================
    fig, axes = plt.subplots(ncols=3, nrows=1, figsize=(18, 5))
    visualize_reflen_D(ax=axes[0], stat_folder=args.stat_folder, window='builtin', algorithms=['nature2019'])
    visualize_reflen_D_by_decade(ax=axes[1], algorithm='nature2019', stat_folder=args.stat_folder, window='builtin')
    visualize_reflen_D_by_teamsize(ax=axes[2], algorithm='nature2019', stat_folder=args.stat_folder, window='builtin')
    _add_panel_labels(axes, x_offset=-0.10, fontsize=20)
    savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-reflen-builtin-D-combined.pdf',
            hide_right_spine=False)

    # =============================================================================
    # Combined: reflen-N (ita/tau/kappa vs reflen) — all three panels on diInf
    # =============================================================================
    fig, axes = plt.subplots(ncols=3, nrows=1, figsize=(15, 5))
    # Panel A is broken-y: it replaces axes[0] with a two-panel pair, so label its top panel.
    # diInf (all_stats_inf), same citation window as panels b/c.
    panel_a = visualize_reflen_N(ax=axes[0], algorithm='nature2019', stat_folder=args.stat_folder,
                                 all_stats=all_stats_inf,
                                 lo_ylim=(1E0, 2E2), hi_ylim=(3E4, 3E6))
    # Panel b: same calculation as Nratio-debias panel a (nature2019 / diInf, paper-level
    # mean_frac_* when present). Shared y-axis — do not pin the old 1e-4 dual-axis limits.
    visualize_reflen_N_ratio(ax=axes[1], algorithm='nature2019', stat_folder=args.stat_folder,
                             all_stats=all_stats_inf)
    # Panel c: shuffled null (di-shuffledDI-diInf-long.csv). Both component ratios on one axis.
    visualize_reflen_N_ratio(ax=axes[2], algorithm='shuffledDI', stat_folder=args.stat_folder,
                             all_stats=all_stats_inf, dual_axis=False)
    _add_panel_labels([panel_a[0] if panel_a else axes[0], axes[1], axes[2]],
                      x_offset=-0.10, fontsize=20)
    savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-reflen-N-combined.pdf', hide_right_spine=False)

    # =============================================================================
    # Combined: teamsize-reflen (distribution + relationship)
    # =============================================================================
    fig, axes = plt.subplots(nrows=2, ncols=3, figsize=(18, 12))
    visualize_teamsize_distribution(ax=axes[0, 0], stat_folder=args.stat_folder, all_stats=all_stats_inf)
    visualize_reflen_distribution(ax=axes[0, 1], stat_folder=args.stat_folder, all_stats=all_stats_inf, algorithms=['nature2019'])
    visualize_reflen_distri_by_teamsize_original(ax=axes[0, 2], stat_folder=args.stat_folder, all_stats=all_stats_inf)
    visualize_teamsize_reflen(ax=axes[1, 0], stat_folder=args.stat_folder, all_stats=all_stats_inf, algorithms=['nature2019'])
    visualize_teamsize_reflen_by_decade(ax=axes[1, 1], algorithm='nature2019', stat_folder=args.stat_folder, all_stats=all_stats_inf)
    axes[1, 2].axis('off')
    _add_panel_labels([axes[r, c] for r, c in [(0, 0), (0, 1), (0, 2), (1, 0), (1, 1)]],
                      x_offset=-0.10, y_offset=-0.05, fontsize=20)
    plt.tight_layout()
    savefig(fig, filename=ROOT / f'visualization/{datetime.datetime.today():%Y-%m-%d}-{SOURCE_TAG}-teamsize-reflen-combined.pdf')

    # =============================================================================
    # Paper figures: submission layout (user 2026-08-17). Everything above is kept so the
    # earlier figures stay reproducible; these are what the manuscript now includes.
    # =============================================================================
    # Main text: the merged R2+R3 figure. Panels a/b are covariates (Inf sample);
    # panel c is the transferred builtin D score.
    visualize_paper_fig2_teamsize_reflen_D(stat_folder=args.stat_folder, all_stats=all_stats_inf)
    # SI: the panels this merge displaced. The by-decade reference-count panel already has a
    # standalone output (teamsize-reflen-by-decade-nature2019.pdf, emitted above); the by-decade
    # D panel did not, and is emitted here on the same built-in score the main text uses.
    visualize_si_teamsize_reflen_marginals(stat_folder=args.stat_folder, all_stats=all_stats_inf)
    visualize_reflen_D_by_decade(algorithm='nature2019', stat_folder=args.stat_folder,
                                 window='builtin')
    write_key_numbers(stat_folder=args.stat_folder, disrupt_cfg=disrupt_cfg,
                      validation_folder=args.validation_folder)

if __name__ == "__main__":
    work_folder = ROOT / f'experiment/{datetime.datetime.today():%Y-%m-%d}-visualize'
    work_folder.mkdir(parents=True, exist_ok=True)
    logger = prepare_logger(program_name='visualize', log_file=work_folder / 'visualize.log')
    archive_script(script_file=__file__, logger=logger, archive_folder=work_folder)
    for extra in (Path(__file__).resolve().parents[1] / 'code' / 'utils.py', DISRUPT_YAML):
        extra = extra.resolve()
        if extra.exists():
            dest = work_folder / extra.name.replace(
                extra.suffix,
                datetime.datetime.now().strftime(f'-%Y-%m-%d-%H-%M-%S{extra.suffix}'),
            )
            copyfile(extra, dest)
            logger.info(f'save a backup of {extra.name} at {dest}')
    main()
