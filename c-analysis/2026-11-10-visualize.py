#!/usr/bin/env python3
"""Main-text, SI and robustness figures of the 10 Nov 2026 outline (section "重新做图") and
the 2026-11-15 SI plan. One script draws every figure of the paper.

Spec: discussion/2026-11-10-writing/2026-11-10-writing.md and
discussion/2026-07-16-visualize/2026-07-16-visualize.md, section "2026-11-15 Visualize".

Reuses code/2026-08-15-visualize-openalex.py and code/2026-09-24-figure1.py
as modules (neither file is edited). Three things change for every figure:

  1. Sample filter reflen > 0 and c > 0 (data_filters.dscore_analysis). Both quantities are
     integer bins, so the floors are reflen >= 1 and citation_group >= 1. pub_year <= 2019
     stays as in the base script. The reflen floor is patched into the base module after
     import; the citer floor is applied while pooling the Stage M tables (see 2).
  2. Data = data-intermediate/evaluation/2026-10-30/ (Stage M five-level long tables,
     di-<metric>-<window>-long.csv.gz; a plain .csv is accepted too). The base script reads
     four-level tables named di-<algo>-<window>-long.csv with algo1 = uniform 1D, so this
     script first pools the five-level tables over citation_group (count-weighted means,
     pooled stds) into a four-level folder with the base script's names (1Du -> algo1,
     1Dwc -> algo1wc). The citer floor --c-min is the sample rule "cited at least once",
     a LIFETIME count, so it is applied only where citation_group counts lifetime citers
     (diInf and the SciSciNet builtin table). In a finite-window table citation_group
     counts the citers INSIDE the window; there the floor comes from
     data_filters.citation_window_based_analysis.<window>.citation_within_window, which is
     null for every window (no in-window floor). Applying c >= 1 per window dropped 20% of
     the 2-year sample, all papers with 1D = 0 and mostly single-author ones, and
     manufactured a U-shape in 1D vs team size (2026-11-19 incident). pooling.json in the
     pooled folder records the floor of every table; a table is re-pooled when its source
     or floor changed. shuffledDI's pooled table already averages its replicas; the pooled
     null-1D tables (shuffled1Du, shuffled1Dwc) are checked against the replica tables
     beside them and a stale pooled table (n_seeds below the replica count) is reported.
  3. Nature-style capitalisation (sentence case) is applied right before each figure is saved.

Figures (<out-dir>/<date>-<name>.pdf; the name is also the --only key):
  figure1                   Figure 1 without the old panels d and f
  main-puzzle               Figure 2, 1 x 4:
                            (a) paper-fig2 panel c, real network
                            (b, c) degree-preserving rewiring of a six-node citation network
                            (d) the same axes on the shuffled network
                            (di-shuffledDI-diInf-long.csv). Legend on panel a only.
  main-diagnose-debias      Figure 3, 1 x 4:
                            (a) null DI vs reference count by citation group (merged-c row h)
                            (b) Nratio-debias panel a
                            (c) paper-fig2 panel b (mean reference count vs team size)
                            (d) null 1D vs reference count by citation group (merged-c row k)
  main-validation           Figure 5, unchanged layout
  main-teamsize-D           Figure 6, unchanged layout
  <date>-numbers.tex        manuscript macros, same as the base write_key_numbers,
                            plus OAsizeM = OAsize // 1_000_000 and the robustness macros
                            ReflenTen{DI,OneD}Auc{Low,High}, WeightedOneDAuc{Low,High},
                            ReflenTenOAsize[M]

SI figures (2026-11-15 plan, discussion/2026-07-16-visualize/2026-07-16-visualize.md), the
base modules on the reflen >= 1 sample:
  SI-distribution           2 x 2: (a) visualize_teamsize_distribution, (b) visualize_reflen_distribution,
                            (c) reference-count density by team size (paper-fig2 panel a),
                            (d) visualize_reflen_D_by_decade, nature2019 at --fig2-window
  SI-reflen-N               the base main() block: reflen-N (broken y), N ratios real / randomized
  SI-teamsize-oneD          uniform 1D vs team size under reflen >= 5 and reflen >= 10 (1 x 2,
                            no window); the SI threshold figure, curves also in <date>-SI-teamsize-oneD.csv
  <date>-si-reflen-teamsize-regression.tex   decade-FE WLS of mean reference count on team size
  <date>-si-validation-robustness.tex        AUC rows: reflen >= 1 (DI, 1D, reference count)
                                             and reflen >= 10 (DI, 1D)

Robustness checks, one variable at a time (main-text panel names in parentheses):
  SI-robustness-check-a     reflen >= 10 (Petersen 2025 floor), uniform 1D, no window:
                            rows 1-2 = Fig 1c, 2a, 2d / 3b, 3c, 5a; rows 3-5 = Fig 4 from the
                            --validation-reflen10-folder Stage H2 run (its ledger must show a
                            reflen_lt_min removal)
  SI-robustness-check-a5    Fig 5 (teamsize-D-combined) under reflen >= 10
  SI-robustness-check-b     weighted 1D, 3 x 3: row 1 = Fig 3d (null weighted 1D at fixed citation
                            count, merged-c source e_null1Dwc; empty with a note until that
                            curve is computed) and Fig 4a over two cells; rows 2-3 = the six
                            Fig 4 ROC panels; Fig 4 with DI, 1D, weighted 1D
                            (no Fig 5 for the weighted 1D: discussion/2026-07-16-visualize/
                            2026-07-16-visualize.md, table row "Fig 5 ... (b) 不做"; the former
                            robustness-check-b5 module was removed on 2026-11-21)
  SI-robustness-check-c123  3 x 5: Fig 1c, 2a, 3b per finite window, each on its own cohort
                            (data_filters.citation_window_based_analysis, as c5)
  SI-robustness-check-c4    Fig 4a per window: our DI (self-DI) vs 1D at every window, the
                            SciSciNet DI as a hollow ring around the unrestricted-window DI,
                            n_pos under the axis; a window with no positives prints n/a
  SI-robustness-check-c5    Fig 5 per window: visualize_teamsize_D_combined_windows (uniform
                            1D, five windows x pooled / domains / decades, each window on its
                            cohort; the sample is fixed across windows, see 2 above)

Every execution snapshots this script and tees its log into
experiment/<run-date>-visualize/ (fallback project/experiment/...).

Run (conda env disruptive, from code/):
  python3 2026-11-10-visualize.py
  python3 2026-11-10-visualize.py --only main-puzzle,main-diagnose-debias,SI-distribution
  python3 2026-11-10-visualize.py --only SI-robustness-check-a,SI-robustness-check-b,SI-robustness-check-c123
"""
from __future__ import annotations
import sys as _sys, pathlib as _pathlib
_sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parents[1] / 'code'))
_RUN_META = None
if __name__ == '__main__':
    import archive as _archive                               # this release: snapshot of this script AND its closure (c-analysis/, code/),
    _RUN_META = _archive.start('visualize', closure=[_pathlib.Path(__file__).resolve().parent, _pathlib.Path(__file__).resolve().parents[1] / 'code'])   # log + metadata before any import
from utils import *
import argparse
import importlib.util
import json
import logging
import os
import re
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt          # noqa: E402
import numpy as np                       # noqa: E402
import pandas as pd                      # noqa: E402
from matplotlib.colors import to_rgb     # noqa: E402
from matplotlib.font_manager import FontProperties  # noqa: E402
from matplotlib.gridspec import GridSpec  # noqa: E402
from matplotlib.patches import Circle, Polygon  # noqa: E402
from matplotlib.ticker import FormatStrFormatter, MultipleLocator  # noqa: E402

HERE = Path(__file__).resolve().parent
# This release: CODE_ROOT is the repository (its code/ holds utils.py and disrupt.yaml); ROOT, imported from utils above,
# is the DATA WORKSPACE (DISRUPT_PROJECT_ROOT, default = the repository root), where data-publish/data-stat/ was downloaded.
CODE_ROOT = next(p for p in HERE.parents if (p / 'code' / 'utils.py').exists())
CODE = CODE_ROOT / 'code'
sys.path.insert(0, str(CODE))

BASE_SCRIPT = HERE / '2026-08-15-visualize-openalex.py'
FIGURE1_SCRIPT = HERE / '2026-09-24-figure1.py'
# Published data-stat/ (one flat folder; the production run read data-intermediate/evaluation/2026-10-30, the merged-c folder
# evaluation/2026-12-09-merged-c-groups-reflen1-v5 and validation/2026-11-{11,17}-exact1D*/<date>-<window>).
DATA_STAT = ROOT / 'data-publish' / 'data-stat'
DEFAULT_STAT_FOLDER = DATA_STAT
DEFAULT_MERGED_C_FOLDER = DATA_STAT                                   # merged-groups-*.csv live in the same flat folder
# Exact uniform 1D, reflen >= 1 (Stage H2, unrestricted window).
DEFAULT_VALIDATION_FOLDER = DATA_STAT / 'window-unrestricted'
# Robustness (c) reads one folder per window under <base> (window-2y ... window-unrestricted); (a) reads the reflen >= 10 run.
DEFAULT_VALIDATION_BASE = DATA_STAT
DEFAULT_VALIDATION_REFLEN10_FOLDER = DATA_STAT / 'window-unrestricted-ref10'
WINDOW_FOLDER = {'di2': 'window-2y', 'di5': 'window-5y', 'di10': 'window-10y', 'di20': 'window-20y',
                 'di30': 'window-30y', 'diInf': 'window-unrestricted'}
DEFAULT_OUT_DIR = ROOT / 'visualization' / (_RUN_META['run_id'] if _RUN_META else 'direct')   # this release: one folder per invocation
MAIN_FIGURES = ['figure1', 'main-puzzle', 'main-diagnose-debias', 'main-validation', 'main-teamsize-D']
# ALL_FIGURES = MAIN_FIGURES + SI_FIGURES + ROBUSTNESS_FIGURES, set below the SI block.
# Nature figure widths: double column 183 mm, 1.5 column 120 mm.
NATURE_DOUBLE_IN = 7.2
NATURE_ONE_HALF_IN = 4.8

# Stage M metric names -> base-script algorithm names (disrupt.yaml computation.dscore.metrics).
METRIC_RENAME = {'1Du': 'algo1', '1Dwc': 'algo1wc'}
# Tables pooled into the four-level folder: (stage-M algorithm, windows). Replica / seed files
# are not pooled; shuffledDI's pooled table already averages the 10 replicas (Stage F n_seeds).
POOL_TABLES = [('nature2019', ['diInf', 'di2', 'di5', 'di10', 'di20', 'di30', 'builtin']),
               ('1Du', ['diInf', 'di2', 'di5', 'di10', 'di20', 'di30']),
               ('1Dwc', ['diInf', 'di2', 'di5', 'di10', 'di20', 'di30']),
               ('shuffledDI', ['diInf'])]
# Tables whose citation_group counts LIFETIME citers: the only place the sample rule c > 0 applies.
LIFETIME_WINDOWS = ('diInf', 'builtin')
POOL_MANIFEST = 'pooling.json'
# Null scores Stage M keeps per replica (di-<metric>-diInf-replica-<k>-long.csv[.gz]); their pooled
# table must average every replica present.
NULL_REPLICA_METRICS = ('shuffled1Du', 'shuffled1Dwc', 'shuffledDI')
DISRUPT_YAML = CODE / 'disrupt.yaml'

# Five citation groups of the merged-c analysis (fine strata = disrupt.yaml citation bins).
C_GROUPS = [('1-3', 1, 3), ('4-8', 4, 8), ('9-18', 9, 18), ('19-38', 19, 38), ('39+', 39, 10**9)]
X64 = 64                                  # drawing position of the pooled 64+ reflen bin (Figure 3)

# Figure 2b/c: the six-node example in visualization/2026-11-11-citation_network_shuffle_layered_v4.svg.
# Coordinates match that drawing (y up). Edges point from the citer to the cited paper.
_REWIRE_NODES = {
    'A': (0.0, 200.0),
    'B': (-86.6, 150.0),
    'C': (86.6, 150.0),
    'D': (-86.6, 50.0),
    'E': (86.6, 50.0),
    'F': (0.0, 0.0),
}
_REWIRE_ORIGINAL = (('B', 'A'), ('C', 'A'), ('D', 'B'), ('D', 'A'),
                    ('E', 'C'), ('E', 'A'), ('F', 'D'), ('F', 'E'))
_REWIRE_SHUFFLED = (('B', 'D'), ('C', 'A'), ('D', 'A'), ('D', 'E'),
                    ('E', 'A'), ('E', 'C'), ('F', 'A'), ('F', 'B'))
# Figure 1b arrow weight. Schema letters are larger than that panel's C₁ glyph so they
# stay readable inside the disk.
_FIG1B_ARROW_LW = 1.5
_FIG1B_ARROW_HEAD = 7.5
_FIG1B_ARROW_GAP = 0.8
_REWIRE_FONT = 13.0
# Panel b uses panel a's line width. The dash lengths are in points; dividing by the
# width cancels lines.scale_dashes, which would otherwise stretch them by the width.
_REWIRE_DASH_LW = _FIG1B_ARROW_LW
_REWIRE_DASH = (0, (2.2, 3.8))
# Solid head, drawn apart from the dashed shaft. A dashed arrowstyle breaks the head into dashes.
_REWIRE_DASH_HEAD = 11.0
# Disks stop this many points short of the panel edge. The old radius+6 pad left the six
# nodes in a tight cluster, and the short edges then had no shaft left past the arrowhead.
_REWIRE_PAD = 1.0
# Figure 1 panel letters are 11 pt. Every other figure uses the same size.
PANEL_LETTER = 11.0
# Figure 1 columns, in inches at the page below: schema | gap | data | gap | data.
# The base figure drove the gaps with one wspace, which couples them to the column
# widths; the gaps are columns of their own here. Each gap has to clear a data panel's
# letter, y label and tick labels, because those hang left of its spine and the schema
# column's formulas run to its own right edge.
# The schema diagrams scale with their own column, and they overrun it by about a fifth of
# its width, so a wider schema column pushes the formulas further right than it pushes the
# data panels. That makes the data width, not the gap, what buys clearance at the boundary.
_F1_COL_RATIOS = (2.47, 0.72, 1.34, 0.72, 1.34)
# Pulls the y labels back toward the tick labels and out of the schema's way.
_F1_YLABEL_PAD = 2.0
# Bottom holds panel f's upright benchmark names; right holds panel g's "10+", which is
# anchored on its left so it grows into the margin.
_F1_MARGINS = (0.05, 0.965, 0.115, 0.94)   # left, right, bottom, top
# Row height of the base page, kept so the two schema rows stay the shape they were.
_F1_ROW_H_IN = 2.46
_F1_PANEL_F_FONT = 1.15
# The benchmark names under panel f stand upright, so a multi-line one is as wide as its
# line stack: "Physical Review Milestones" takes three lines and ran into its neighbour
# at 1/6 of this column. Tighter leading does most of the work, the size the rest.
_F1_XNAME_FONT = 5.3
_F1_XNAME_LEADING = 0.9
# One size for every axis label of diagnose-debias.
_DEB_LABEL = 7.0

logging.basicConfig(level=logging.INFO, format='%(levelname)s %(name)s: %(message)s')
log = logging.getLogger('visualize-2026-11-10')


def _scale_texts(ax, factor: float) -> None:
    """Multiply text sizes already on *ax*. Panel letters are reset afterwards."""
    ax.xaxis.label.set_fontsize(ax.xaxis.label.get_fontsize() * factor)
    ax.yaxis.label.set_fontsize(ax.yaxis.label.get_fontsize() * factor)
    if ax.title.get_text():
        ax.title.set_fontsize(ax.title.get_fontsize() * factor)
    for label in (*ax.get_xticklabels(), *ax.get_yticklabels()):
        label.set_fontsize(label.get_fontsize() * factor)
    for text in list(ax.texts):
        text.set_fontsize(text.get_fontsize() * factor)
    legend = ax.get_legend()
    if legend is None:
        return
    for text in legend.get_texts():
        text.set_fontsize(text.get_fontsize() * factor)
    title = legend.get_title()
    if title is not None and title.get_text():
        title.set_fontsize(title.get_fontsize() * factor)


def _letter_left_of_ylabel(fig, text, pad: float = 3.0) -> None:
    """Move a Figure 1 panel letter so it sits just left of that panel's y label.

    ``text`` is a ``_panel_letter`` annotation: its x is a point offset from the axes'
    top-left corner, so it is independent of the axes box and of the column gap.
    """
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    ax = text.axes
    label = ax.yaxis.label
    if not label.get_text():
        return
    label_px = label.get_window_extent(renderer).x0
    letter_w = text.get_window_extent(renderer).width
    axes_px = ax.get_position().x0 * fig.get_figwidth() * fig.dpi
    text.xyann = ((label_px - letter_w - axes_px) * 72.0 / fig.dpi - pad, text.xyann[1])


def _set_panel_letters(fig, size: float = PANEL_LETTER) -> None:
    """Panel letters are the single-letter texts anchored left of the spine."""
    for ax in fig.axes:
        for text in ax.texts:
            raw = text.get_text().strip()
            if len(raw) == 1 and raw.isalpha() and text.get_position()[0] < 0:
                text.set_fontsize(size)


# =============================================================================
# Module loading and patching
# =============================================================================

def _load_module(name: str, path: Path):
    """Import *path* as module *name*.

    code/utils.py sets ROOT from the hostname (della / the user's macs) and raises NameError
    elsewhere. On any other machine the import runs under a fake 'della' hostname and every
    ROOT-derived path the figures use is rebased onto this project folder afterwards."""
    import platform
    node = platform.node()
    known = 'della' in node or any(c in node for c in ['vpn', 'imac', 'mba', 'mac', 'macmini'])
    orig_node = platform.node
    if not known:
        platform.node = lambda: 'della-fallback'
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        platform.node = orig_node
    old_root = getattr(module, 'ROOT', None)
    if old_root is not None and Path(old_root) != ROOT:
        for attr in ('VISUALIZATIONS_FOLDER', 'BUILTIN_STAT_FOLDER', 'VALIDATION_BASE_FOLDER', 'VALIDATION_FOLDER'):
            value = getattr(module, attr, None)
            if isinstance(value, Path) and value.is_relative_to(old_root):
                setattr(module, attr, ROOT / value.relative_to(old_root))
        module.ROOT = ROOT
    return module


def _today_now() -> str:
    return subprocess.check_output(['bash', '-lc', 'TZ=America/New_York date +%F'], text=True).strip()


_TODAY = _today_now()                     # this release: fixed at start-up; a run crossing midnight keeps one date for all its files


def _today() -> str:
    return _TODAY


def patch_base(viz, *, reflen_min: int, stat_folder: Path, out_dir: Path,
               teamsize_cmap, validation_folder: Path | None):
    """Rebind the base module's sample filter, data folder, output folder and team-size colours.

    Every base function reads these names from its module globals at call time, so patching the
    attributes is enough; nothing in the base file is edited."""
    _set_reflen_floor(viz, reflen_min)

    viz.DEFAULT_STAT_FOLDER = stat_folder
    viz.BUILTIN_STAT_FOLDER = stat_folder          # pooled builtin table lives next to the others
    viz._window_long_cache.clear()
    if validation_folder is not None:
        viz.VALIDATION_FOLDER = validation_folder

    # Team-size colours: viridis, darker = larger team (same mapping as the 2026-11-10 null figure).
    viz.CMAP_TEAMSIZE = teamsize_cmap
    n_ts = len(viz.TEAMSIZE_LABELS)
    viz.TEAMSIZE_COLORS = {lbl: teamsize_cmap(i / max(n_ts - 1, 1) * 0.9)
                           for i, lbl in enumerate(viz.TEAMSIZE_LABELS)}
    # Weighted 1D (algo1wc) has no entry in disrupt.yaml visualization.colors.
    viz.ALGORITHM2COLOR.setdefault('algo1wc', WEIGHTED_1D_COLOR)
    viz.ALGORITHM2LABEL.setdefault('algo1wc', 'Weighted single reference')
    viz.MARKERS.setdefault('algo1wc', 's')

    # Output: every base savefig() lands in out_dir under its own basename, after the
    # Nature-case pass. Each figure here passes its own <date>-<name>.pdf to the base.
    base_savefig = viz.savefig

    def savefig_redirect(fig, filename, *args, **kwargs):
        target = Path(out_dir) / Path(filename).name
        nature_case(fig)
        base_savefig(fig, target, *args, **kwargs)
        log.info('wrote %s', target)
    viz.savefig = savefig_redirect


# =============================================================================
# Nature-style capitalisation
# =============================================================================

# Exact replacements first (strings the base scripts emit), then a generic Title Case -> Sentence
# case rule for plain multi-word labels. Strings with math, newlines or acronyms are left alone
# unless listed here.
_CASE_EXACT = {
    'Standard Disruption Index': 'Standard disruption index',
    'Standard Disruption Index (DI)': 'Standard disruption index (DI)',
    'Standard Disruption (DI)': 'Standard disruption (DI)',
    'Standard disruption index': 'Standard disruption index',
    'One-Reference Disruption Index (1D)': 'One-reference disruption index (1D)',
    'One-reference Disruption (1D)': 'One-reference disruption (1D)',
    'One-reference Disruption Index (1D)': 'One-reference disruption index (1D)',
    'Average disruption (1D)': 'Average disruption (1D)',
    'Average Disruption': 'Average disruption',
    'Mean D-score': 'Mean D-score',
    'Team Size': 'Team size',
    'Reference Count': 'Reference count',
    'Probability Density': 'Probability density',
    'Component ratios': 'Component ratios',
    'All papers': 'All papers',
    'Validation accuracy\n(area under the ROC curve)': 'Validation accuracy\n(area under the ROC curve)',
}
_TITLE_CASE = re.compile(r'^[A-Z][a-z]+(?: [A-Z][a-z]+)+$')
_KEEP_CAPITAL = {'Nobel', 'Lasker', 'Turing', 'Physical', 'Review', 'Science', 'SciSciNet', 'OpenAlex',
                 'Health', 'Life', 'Social', 'Sciences', 'Prize', 'Award', 'Milestones', 'Breakthrough'}


def nature_text(s: str) -> str:
    if s in _CASE_EXACT:
        return _CASE_EXACT[s]
    if _TITLE_CASE.match(s):
        words = s.split(' ')
        return ' '.join([words[0]] + [w if w in _KEEP_CAPITAL else w.lower() for w in words[1:]])
    return s


def _all_axes(fig):
    """fig.axes plus inset axes (Figure 1 draws its schemas inside insets)."""
    out, stack = [], list(fig.axes)
    while stack:
        ax = stack.pop()
        out.append(ax)
        stack.extend(getattr(ax, 'child_axes', []))
    return out


def nature_case(fig):
    """Sentence-case every axis label, title, legend entry/title and free text on *fig*."""
    for ax in _all_axes(fig):
        # set_xlabel/set_ylabel would move the label back to the axis centre, which undoes the
        # position of the one label a broken-axis pair shares.
        ax.xaxis.label.set_text(nature_text(ax.get_xlabel()))
        ax.yaxis.label.set_text(nature_text(ax.get_ylabel()))
        # set_title() reapplies axes.titlesize, which would discard a size set by the caller.
        ax.title.set_text(nature_text(ax.get_title()))
        for t in ax.texts:
            t.set_text(nature_text(t.get_text()))
        leg = ax.get_legend()
        if leg is not None:
            for t in leg.get_texts():
                t.set_text(nature_text(t.get_text()))
            title = leg.get_title()
            if title is not None and title.get_text():
                title.set_text(nature_text(title.get_text()))
    for t in fig.texts:
        t.set_text(nature_text(t.get_text()))


# =============================================================================
# Pooling the Stage M five-level tables into the base script's four-level tables
# =============================================================================

def bin_low(label) -> int:
    return int(str(label).split('-')[0].rstrip('+'))


def pool_citation_groups(df: pd.DataFrame, c_min: int) -> pd.DataFrame:
    """Count-weighted pooling over citation_group with pooled stds (same formula as the base
    script's weighted_marginal). Rows with citation_group below *c_min* are dropped first."""
    keys = ['domain', 'pub_decade', 'teamsize_group', 'reflen_group']
    df = df[df['citation_group'].map(bin_low) >= c_min].copy()
    df = df[df['count'] > 0]
    n = df['count'].astype(float)
    stat_names = [c[5:] for c in df.columns if c.startswith('mean_')]
    cols = {'count': n}
    for s in stat_names:
        m = df[f'mean_{s}'].astype(float)
        valid = m.notna()
        cols[f'_n_{s}'] = n.where(valid, 0.0)
        cols[f'_wsum_{s}'] = (n * m).where(valid, 0.0)
        if f'std_{s}' in df.columns:
            sd = df[f'std_{s}'].astype(float)
            n_inf = int(np.isinf(sd).sum())
            if n_inf:
                # Stage M writes std = inf for a few one-paper cells (25 in di-1Du-diInf); an
                # infinite std would make every marginal error bar that touches the cell infinite.
                log.warning('pool: %d cell(s) of std_%s are inf (count %s); treated as 0', n_inf, s,
                            sorted(df.loc[np.isinf(sd), 'count'].astype(int).unique().tolist()))
            sd = sd.replace([np.inf, -np.inf], 0.0).fillna(0.0)
            cols[f'_wsq_{s}'] = (n * (sd ** 2 + m ** 2)).where(valid, 0.0)
    if 'n_seeds' in df.columns:
        cols['_wseeds'] = n * df['n_seeds'].astype(float)
    work = pd.concat([df[keys].reset_index(drop=True), pd.DataFrame(cols).reset_index(drop=True)], axis=1)
    g = work.groupby(keys, observed=True).sum(numeric_only=True)
    out = pd.DataFrame(index=g.index)
    out['count'] = g['count']
    for s in stat_names:
        ns = g[f'_n_{s}'].replace(0.0, np.nan)
        out[f'mean_{s}'] = g[f'_wsum_{s}'] / ns
        if f'_wsq_{s}' in g.columns:
            out[f'std_{s}'] = np.sqrt(np.maximum(g[f'_wsq_{s}'] / ns - out[f'mean_{s}'] ** 2, 0.0))
    if '_wseeds' in g.columns:
        out['n_seeds'] = (g['_wseeds'] / g['count']).round().astype(int)
    out['count'] = out['count'].round().astype(np.int64)
    return out.reset_index()


def _stage_m_table(folder: Path, metric: str, window: str) -> Path | None:
    """di-<metric>-<window>-long.csv.gz (Stage M, gzip since 2026-11-20) or the plain .csv."""
    for suffix in ('.csv.gz', '.csv'):
        cand = folder / f'di-{metric}-{window}-long{suffix}'
        if cand.exists():
            return cand
    return None


def _load_disrupt_cfg() -> dict:
    import yaml                                               # noqa: PLC0415
    return yaml.safe_load(DISRUPT_YAML.read_text()) or {}


def window_citation_floors(cfg: dict, c_min: int) -> dict:
    """citation window -> citation_group floor applied while pooling.

    The sample rule c > 0 (data_filters.dscore_analysis) counts lifetime citers, so --c-min
    applies to the tables whose citation_group is a lifetime count (LIFETIME_WINDOWS). In a
    finite-window table citation_group counts citers inside the window; the floor there is
    data_filters.citation_window_based_analysis.<window>.citation_within_window (null -> 0,
    '>=k' -> k, '>k' -> k + 1). A finite-window entry that declares no such key is an error:
    the 2026-11-19 incident came from an implicit per-window floor.
    """
    floors = {}
    for item in cfg['data_filters']['citation_window_based_analysis']:
        if 'inherit' in item:
            continue
        window = str(item['citation_window'])
        within = item.get('citation_within_window', 'MISSING')
        if window in LIFETIME_WINDOWS:
            floors[window] = c_min
            continue
        if within == 'MISSING':
            raise ValueError(f'disrupt.yaml citation_window_based_analysis.{window}: declare '
                             f'citation_within_window (null = no in-window floor)')
        if within is None:
            floors[window] = 0
            continue
        m = re.fullmatch(r'\s*(>=|>)\s*(\d+)\s*', str(within))
        if not m:
            raise ValueError(f'citation_within_window {within!r} for {window}: expected ">=k" or ">k"')
        floors[window] = int(m.group(2)) + (1 if m.group(1) == '>' else 0)
    for window in LIFETIME_WINDOWS:
        floors.setdefault(window, c_min)
    return floors


def check_null_replicas(src: Path) -> list:
    """One line per null metric: replica tables present vs n_seeds of the pooled table.
    A pooled table that averages fewer replicas than are present is logged as a WARNING
    (Stage M has to re-pool it; this script never pools replicas itself)."""
    notes = []
    for metric in NULL_REPLICA_METRICS:
        replicas = sorted(src.glob(f'di-{metric}-diInf-replica-*-long.csv*'))
        pooled_csv = _stage_m_table(src, metric, 'diInf')
        if pooled_csv is None:
            note = f'{metric}: no pooled table; {len(replicas)} replica table(s)'
            log.warning('null replicas: %s', note)
            notes.append(note)
            continue
        header = pd.read_csv(pooled_csv, nrows=0).columns
        if 'n_seeds' not in header:
            note = f'{metric}: pooled table has no n_seeds column; {len(replicas)} replica table(s)'
            log.warning('null replicas: %s', note)
            notes.append(note)
            continue
        n_seeds = pd.read_csv(pooled_csv, usecols=['n_seeds'])['n_seeds']
        note = (f'{metric}: pooled table averages n_seeds = {int(n_seeds.max())} '
                f'(min {int(n_seeds.min())}); {len(replicas)} replica table(s) present')
        if int(n_seeds.max()) < len(replicas):
            log.warning('STALE pooled null table, rerun Stage M: %s', note)
            note += '  <-- STALE'
        else:
            log.info('null replicas: %s', note)
        notes.append(note)
    return notes


def build_pooled_folder(src: Path, dst: Path, c_min: int, rebuild: bool = False,
                        cfg: dict | None = None) -> Path:
    """Write di-<algo>-<window>-long.csv (four-level) for every table in POOL_TABLES.

    The citation floor of each table comes from window_citation_floors (lifetime windows:
    --c-min; finite windows: disrupt.yaml citation_within_window, null = none). pooling.json
    records source name, mtime, size and floor per output; an output is rebuilt when any of
    those changed (or with *rebuild*)."""
    cfg = cfg if cfg is not None else _load_disrupt_cfg()
    floors = window_citation_floors(cfg, c_min)
    dst.mkdir(parents=True, exist_ok=True)
    manifest_path = dst / POOL_MANIFEST
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    for metric, windows in POOL_TABLES:
        algo = METRIC_RENAME.get(metric, metric)
        for window in windows:
            src_csv = _stage_m_table(src, metric, window)
            dst_csv = dst / f'di-{algo}-{window}-long.csv'
            if src_csv is None:
                log.warning('pool: missing di-%s-%s-long.csv[.gz] in %s (figures needing it will be skipped)',
                            metric, window, src)
                continue
            floor = floors[window]
            st = src_csv.stat()
            entry = {'source': src_csv.name, 'source_mtime': int(st.st_mtime), 'source_size': st.st_size,
                     'c_min': floor}
            if dst_csv.exists() and not rebuild and manifest.get(dst_csv.name) == entry:
                log.info('pool: keep %s (c >= %d)', dst_csv.name, floor)
                continue
            df = pd.read_csv(src_csv, dtype={'domain': str, 'teamsize_group': str,
                                             'reflen_group': str, 'citation_group': str})
            if 'citation_group' not in df.columns:
                raise ValueError(f'{src_csv.name} has no citation_group column: not a Stage M table')
            n_before = int(df['count'].sum())
            pooled = pool_citation_groups(df, floor)
            n_after = int(pooled['count'].sum())
            pooled.to_csv(dst_csv, index=False)
            manifest[dst_csv.name] = entry
            manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True))
            log.info('pool: %s -> %s (c>=%d: %s -> %s papers, %.3f%% dropped)', src_csv.name, dst_csv.name,
                     floor, f'{n_before:,}', f'{n_after:,}', 100 * (n_before - n_after) / max(n_before, 1))
    replica_notes = check_null_replicas(src)
    note = dst / 'README.txt'
    note.write_text(
        f'Four-level tables pooled from {src} over citation_group by {Path(__file__).name}.\n'
        f'Citation floor per window (lifetime windows: --c-min = {c_min}; finite windows: '
        f'disrupt.yaml citation_within_window): '
        + ', '.join(f'{w}: c >= {f}' for w, f in sorted(floors.items())) + '\n'
        'Names follow the base script: ' + ', '.join(f'{k} -> {v}' for k, v in METRIC_RENAME.items()) + '\n'
        'Null replicas: ' + '; '.join(replica_notes) + '\n')
    return dst


# =============================================================================
# Colour helpers
# =============================================================================

def shades(base_hex: str, n: int, lightest: float = 0.35) -> list:
    """n tints of *base_hex* from light (mixed with white, weight `lightest`) to the full colour.
    lightest=0.35 keeps the palest tint clearly off-white."""
    base = np.array(to_rgb(base_hex))
    white = np.ones(3)
    return [tuple(white * (1 - t) + base * t) for t in np.linspace(lightest, 1.0, n)]


def _natural_pitch_pt(f1, ax) -> tuple[float, float]:
    """Horizontal and vertical pitch of one citation diagram, in points per layout unit.

    This is the scale `_place_network` would pick for *ax*: it fills the inset up to the
    formula, so a short inset (panel e) comes out narrower than the wide panel b.
    """
    x0, x1, y0, y1, dpt = f1._prepare_diagram(ax)
    radius_pt, box_half_w_pt, box_half_h_pt = f1._node_overhang_pt(ax.figure, f1._NET_STYLE['label'])
    radius = radius_pt * dpt
    box_half_w = box_half_w_pt * dpt
    box_half_h = box_half_h_pt * dpt
    pad = 1.0 * dpt
    gap = 8.0 * dpt
    formula_x = x0 + f1._FORMULA_LEFT * (x1 - x0)
    span = formula_x - gap - (x0 + pad)
    x_scale = (span - 2.0 * radius) / f1._ROT_W
    left = x0 + pad + radius
    if left + 1.05 * x_scale - box_half_w < x0 + pad:
        x_scale = (span - 2.0 * box_half_w) / 2.10
    y_scale = ((y1 - pad) - (y0 + pad) - box_half_h - radius) / f1._ROT_H
    return x_scale / dpt, y_scale / dpt


# =============================================================================
# Figure 1: the 2026-09-24 figure without panels d and f
# =============================================================================

def figure1(viz, f1, *, stat_folder: Path, auc_csv: Path | None, out: Path):
    """Six panels on a 2 x 3 grid: a+b (schema) | c | d ; e (1D schema) | f (AUC) | g (1D)."""
    col_ratios = _F1_COL_RATIOS
    hspace = f1._HSPACE
    left, right, bottom, top = _F1_MARGINS

    # The base page sized itself from the column rule (a data column is half the row
    # height). The data columns are wider here, so that rule would make the page 8 in
    # tall; hold the row height instead.
    fig_w = NATURE_DOUBLE_IN
    fig_h = _F1_ROW_H_IN * (2 + hspace) / (top - bottom)

    stats_inf = viz.load_all_algorithm_stats(stat_folder, ['nature2019'], window=viz.COVARIATE_WINDOW)
    fig = plt.figure(figsize=(fig_w, fig_h))
    # Columns 1 and 3 are the gaps, so wspace is 0.
    gs = fig.add_gridspec(2, 5, width_ratios=list(col_ratios), wspace=0, hspace=hspace,
                          left=left, right=right, bottom=bottom, top=top)
    ax_a = fig.add_subplot(gs[0, 0])
    ax_c = fig.add_subplot(gs[0, 2])
    ax_d = fig.add_subplot(gs[0, 4])      # old e: builtin D vs reference count
    ax_e = fig.add_subplot(gs[1, 0])      # old g: 1D schema
    ax_f = fig.add_subplot(gs[1, 2])      # old h: AUC
    ax_g = fig.add_subplot(gs[1, 4])      # old i: 1D vs team size

    ax_a.set_axis_off()
    stick = ax_a.inset_axes(list(f1._POS_A))
    f1._draw_a(stick)
    ax_b = ax_a.inset_axes(list(f1._POS_B))
    # b stretches to its wide inset; each network in e is the narrower one and starts
    # further right. Lock all three to e's pitch, and give e the same left edge as b.
    probe = ax_e.inset_axes(list(f1._POS_G_UPPER))
    pitch_x_pt, pitch_y_pt = _natural_pitch_pt(f1, probe)
    probe.remove()
    saved_place = f1._place_network
    saved_upper, saved_lower = f1._POS_G_UPPER, f1._POS_G_LOWER
    f1._POS_G_UPPER = (-0.1, saved_upper[1], 1.1, saved_upper[3])
    f1._POS_G_LOWER = (-0.1, saved_lower[1], 1.1, saved_lower[3])

    def _place_locked(ax, cite_colors, gray_refs):
        x0, x1, y0, y1, dpt = f1._prepare_diagram(ax)
        radius_pt, _box_w, _box_h = f1._node_overhang_pt(ax.figure, f1._NET_STYLE['label'])
        radius = radius_pt * dpt
        pad = 1.0 * dpt
        gap = 8.0 * dpt
        x_scale = pitch_x_pt * dpt
        y_scale = pitch_y_pt * dpt
        left = x0 + pad + radius
        bottom = y0 + pad + radius
        _right, cy = f1._paint_network(
            ax, left, bottom, x_scale, cite_colors, gray_refs, y_scale=y_scale,
        )
        formula_x = left + f1._ROT_W * x_scale + radius + gap
        return formula_x, cy, y0, y1, dpt

    f1._place_network = _place_locked
    try:
        f1._draw_di_wide(ax_b)
        ax_b.set_zorder(5)
        f1._draw_f(ax_e)
    finally:
        f1._place_network = saved_place
        f1._POS_G_UPPER, f1._POS_G_LOWER = saved_upper, saved_lower
    viz.visualize_teamsize_D_builtin(ax=ax_c, stat_folder=stat_folder)
    viz.visualize_reflen_D(ax=ax_d, stat_folder=stat_folder, window='builtin', algorithms=['nature2019'])
    if viz.visualize_validation_auc(ax=ax_f, auc_csv=auc_csv) is None:
        raise RuntimeError('validation-auc panel produced no axes')
    f1._tame_validation(ax_f)
    viz.visualize_teamsize_1D(ax=ax_g, stat_folder=stat_folder)

    for ax in (ax_c, ax_d, ax_g):
        ax.spines[['top', 'right']].set_visible(False)
        f1._quiet_labels(ax)
    f1._quiet_labels(ax_f)
    for ax in (ax_c, ax_d, ax_g):
        f1._scale_panel_fonts(ax, f1._PLOT_FONT_SCALE)
    f1._scale_panel_fonts(ax_f, _F1_PANEL_F_FONT)
    for text in ax_f.texts:
        if '\n' in text.get_text() and text.get_rotation() == 90:
            text.set_fontsize(_F1_XNAME_FONT)
            text.set_linespacing(_F1_XNAME_LEADING)
    for line in list(ax_c.lines):            # drop the zero hairline of the builtin panel
        yd = line.get_ydata()
        if (len(yd) == 2 and abs(float(yd[0])) < 1e-12 and abs(float(yd[1])) < 1e-12
                and line.get_marker() in (None, 'None', 'none', '')):
            line.remove()
    # Hairlines at every other major y tick inside the limits (the old fixed heights were set
    # for the reflen>=5 ranges).
    for ax in (ax_d, ax_g):
        y0, y1 = ax.get_ylim()
        ticks = [t for t in ax.get_yticks() if y0 <= t <= y1]
        f1._hairlines(ax, horizontal=tuple(ticks[::2]),
                      vertical=(10, 100) if ax is ax_d else range(10))
    for ax in (ax_c, ax_g):
        f1._rightmost_xticklabel(ax, 'margin')
    ax_c.yaxis.label.set_text('Standard disruption index')
    ax_d.yaxis.label.set_text('Standard disruption index')
    ax_g.yaxis.label.set_text('One-reference disruption index (1D)')
    # One line: a second line of rotated label is 0.14 in wider, which puts it on top of
    # panel e's formula results in the cell to the left.
    ax_f.yaxis.label.set_text('Validation accuracy (AUC)')
    for ax in (ax_c, ax_d, ax_f, ax_g):
        ax.yaxis.labelpad = _F1_YLABEL_PAD
    for ax in (ax_c, ax_d):
        f1._sci_yaxis(ax, -3)
    f1._sci_yaxis(ax_g, -1)

    offsets = dict(f1._PANEL_LETTER_XOFFSETS)
    placed = {}
    for ax, letter, old in ((ax_a, 'a', 'a'), (ax_b, 'b', 'b'), (ax_c, 'c', 'c'), (ax_d, 'd', 'e'),
                            (ax_e, 'e', 'g'), (ax_f, 'f', 'h'), (ax_g, 'g', 'i')):
        f1._panel_letter(ax, letter, offsets[old])
        placed[letter] = next(t for t in ax.texts if t.get_text() == letter and t.get_zorder() >= 20)

    def _letter_x(text) -> float:
        """Left edge of a panel letter, as a fraction of the figure width."""
        return text.axes.get_position().x0 + (text.xyann[0] / 72.0) / fig.get_figwidth()

    # a, b and e sit on the schema column. Their old point offsets were tuned for a wider
    # page, so on this grid a falls off the canvas and e sits far to the right of b.
    # Share b's left edge: that letter is already just outside the schema insets.
    target = _letter_x(placed['b'])
    for letter in ('a', 'e'):
        text = placed[letter]
        dx = (target - text.axes.get_position().x0) * fig.get_figwidth() * 72.0
        text.xyann = (dx, text.xyann[1])
    # The data panels' old offsets (up to -60 pt) were set for a page whose columns were
    # 1.6 in apart. Park each letter just left of its own y label instead.
    for letter in ('c', 'd', 'f', 'g'):
        _letter_left_of_ylabel(fig, placed[letter])
    nature_case(fig)
    fig.savefig(out)
    plt.close(fig)
    log.info('wrote %s', out)


# =============================================================================
# Figure 2 (puzzle): real DI, the rewiring, then the same axes on the shuffled network
# =============================================================================

def _share_ylim(*axes) -> None:
    y0 = min(ax.get_ylim()[0] for ax in axes)
    y1 = max(ax.get_ylim()[1] for ax in axes)
    for ax in axes:
        ax.set_ylim(y0, y1)


def _share_xlim(*axes) -> None:
    x0 = min(ax.get_xlim()[0] for ax in axes)
    x1 = max(ax.get_xlim()[1] for ax in axes)
    for ax in axes:
        ax.set_xlim(x0, x1)


def _density_twin(ax):
    """The grey reference-count density axis created by twinx() on *ax*."""
    slot = ax.get_position().bounds
    twins = [other for other in ax.figure.axes
             if other is not ax and np.allclose(other.get_position().bounds, slot)]
    if len(twins) != 1:
        raise RuntimeError(f'expected one density axis, found {len(twins)}')
    return twins[0]


def _center_pair_ylabel(ax_hi, ax_lo) -> None:
    """Centre the y label of a broken-axis pair (drawn on *ax_hi*) on the whole pair. The base
    offset counts the two panel heights but not the gap between them."""
    hi, lo = ax_hi.get_position(), ax_lo.get_position()
    ax_hi.yaxis.label.set_y(((hi.y1 + lo.y0) / 2 - hi.y0) / hi.height)


def _thin_puzzle_lines(ax) -> None:
    """The base curves are LW=5, and the black 'all' curve is thicker and nearly opaque,
    so on this page it covers every team-size line. Thinner, more transparent strokes."""
    for line in ax.get_lines():
        black = line.get_color() in ('black', 'k', '#000000')
        line.set_linewidth(1.7 if black else 1.25)
        line.set_alpha(0.35 if black else 0.40)


def puzzle(viz, *, stat_folder: Path, real_window: str, yscale: str, out: Path):
    # Four cells, with spacer columns so a panel's tick labels never land on its neighbour.
    # The spacer after a holds its density labels; the one before d holds d's y label;
    # the one between the schemas holds panel c's letter. Schema width/height follows the
    # six-node drawing (taller than wide), so the disks are not stretched to fill the row.
    fig = plt.figure(figsize=(NATURE_DOUBLE_IN, 2.20))
    gs = GridSpec(
        1, 7, figure=fig, wspace=0.0,
        width_ratios=[1.12, 0.38, 1.00, 0.24, 1.00, 0.46, 1.12],
        left=0.090, right=0.942, bottom=0.19, top=0.82,
    )
    ax_a = fig.add_subplot(gs[0, 0])
    ax_b = fig.add_subplot(gs[0, 2])
    ax_c = fig.add_subplot(gs[0, 4])
    ax_d = fig.add_subplot(gs[0, 6])
    if viz._plot_reflen_D_merged(ax_a, stat_folder, window=real_window, algorithm='nature2019') is None:
        raise RuntimeError(f'puzzle a: no nature2019/{real_window} table in {stat_folder}')
    if viz._plot_reflen_D_merged(ax_d, stat_folder, window='diInf', algorithm='shuffledDI') is None:
        raise RuntimeError(f'puzzle d: no shuffledDI/diInf table in {stat_folder}')
    leg = ax_d.get_legend()
    if leg is not None:
        leg.remove()
    for ax in (ax_a, ax_d):
        _thin_puzzle_lines(ax)
        ax.set_ylabel('Standard disruption index')
        ax.xaxis.label.set_fontsize(6)
        ax.yaxis.label.set_fontsize(6)
        ax.tick_params(labelsize=6)
        if yscale == 'symlog':
            ax.set_yscale('symlog', linthresh=1e-3, linscale=0.8)
    ax_a.set_title('Real citation network', fontsize=6)
    ax_d.set_title('Randomized citation networks', fontsize=6)
    # Main axes share one y range; the grey density twins share another. The two panels
    # read different tables (nature2019/builtin covers 46.2M papers, shuffledDI/diInf
    # 53.0M), so their reference-count densities are not identical; a shared x range at
    # least puts the two distributions on the same footing.
    _share_ylim(ax_a, ax_d)
    _share_xlim(ax_a, ax_d)
    twin_a, twin_d = _density_twin(ax_a), _density_twin(ax_d)
    _share_ylim(twin_a, twin_d)
    _share_xlim(twin_a, twin_d)
    for twin in (twin_a, twin_d):
        twin.yaxis.label.set_fontsize(6)
        twin.tick_params(labelsize=5.5)
        # Two decimals, so the step has to be 0.01: at the old 0.005 step two decimals
        # would print the same label twice.
        twin.yaxis.set_major_locator(MultipleLocator(0.01))
        twin.yaxis.set_major_formatter(FormatStrFormatter('%.2f'))
    for ax in (ax_a, ax_d):
        ax.yaxis.set_major_locator(MultipleLocator(0.05))
        ax.yaxis.set_major_formatter(FormatStrFormatter('%.2f'))
    leg_a = ax_a.get_legend()
    if leg_a is not None:
        handles = list(leg_a.legend_handles)
        labels = [t.get_text() for t in leg_a.get_texts()]
        title = leg_a.get_title().get_text()
        leg_a.remove()
        # The handles were cloned from the LW=5 curves, so they read as colour blocks.
        for handle in handles:
            if hasattr(handle, 'set_linewidth'):
                handle.set_linewidth(1.1)
        ax_a.legend(handles, labels, title=title, loc='upper right', ncols=1,
                    frameon=False, fontsize=4, title_fontsize=4,
                    borderaxespad=0.2, labelspacing=0.3, handlelength=1.6)
    # twin axes carry the grey density: keep their right spine, drop the rest as paper-fig2 does
    for ax in (ax_a, ax_d):
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
    # Schemas last, so their point-sized disks are measured on the final axes boxes.
    _draw_rewire(ax_b, _REWIRE_ORIGINAL, dashed=False)
    _draw_rewire(ax_c, _REWIRE_SHUFFLED, dashed=True)
    viz._add_panel_labels([ax_a, ax_b, ax_c, ax_d], x_offset=-0.12, fontsize=PANEL_LETTER)
    viz.savefig(fig, filename=out, hide_top_spine=False, hide_right_spine=False, tight_layout=False)
    plt.close(fig)


# =============================================================================
# Figure 3 (diagnose-debias)
# =============================================================================

def _find_one(folder: Path, pattern: str) -> Path:
    """The one file matching *pattern* (or *pattern*.gz; pandas reads either). This release: an ambiguous match is an
    error (the production code took the newest; the published folder has exactly one file per name)."""
    hits = sorted(folder.glob(pattern)) + sorted(folder.glob(pattern + '.gz'))
    if not hits:
        raise FileNotFoundError(f'{folder}: no file matches {pattern}')
    if len(hits) > 1:
        raise FileNotFoundError(f'{folder}: {len(hits)} files match {pattern} ({[h.name for h in hits]}); expected exactly one')
    return hits[0]


def _draw_merged_reflen(ax, t: pd.DataFrame, colors: dict, ycol: str):
    """Merged-c row vs reference count. Every bin, including 51-63 and 64+, is a solid
    dot on one connected line."""
    for gl, _, _ in C_GROUPS:
        s = t[t['G'] == gl].sort_values('Llow')
        xs, ys = [], []
        for _, row in s.iterrows():
            xs.append(float(X64 if str(row['Lx']) == '64+' else row['r_mean']))
            ys.append(float(row[ycol]))
        ax.plot(xs, ys, '-o', color=colors[gl], ms=2.5, lw=1.3,
                mfc=colors[gl], mec=colors[gl], label=gl)
    ax.set_xscale('log', base=2)
    ax.set_xticks([1, 2, 4, 8, 16, 32, X64])
    ax.set_xticklabels(['1', '2', '4', '8', '16', '32', '64+'])
    ax.set_xlim(0.8, X64 * 1.3)
    ax.set_xlabel('Reference count')


def _loglog_axis(ax) -> None:
    """Turn a semilog N-ratio panel into log-log and drop the top spine."""
    from matplotlib.ticker import LogFormatterSciNotation
    positive = []
    for line in ax.lines:
        y = np.asarray(line.get_ydata(), dtype=float)
        y = y[np.isfinite(y) & (y > 0)]
        if y.size:
            positive.append(y)
    if positive:
        y = np.concatenate(positive)
        ax.set_ylim(float(y.min()) / 1.6, float(y.max()) * 1.6)
    ax.set_yscale('log')
    ax.yaxis.set_major_formatter(LogFormatterSciNotation())
    ax.spines['top'].set_visible(False)


def _rewire_radius_pt(fig) -> float:
    """Disk radius large enough that a bold letter at `_REWIRE_FONT` sits inside it."""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    prop = FontProperties(size=_REWIRE_FONT, weight='bold')
    width, height, descent = renderer.get_text_width_height_descent('M', prop, ismath=False)
    glyph = max(width, height + descent) * 72.0 / fig.dpi
    return 0.62 * glyph + 3.5


def _draw_rewire(ax, edges, *, dashed: bool) -> None:
    """One panel of the degree-preserving shuffle. Nodes and edges are black; the letter
    sits inside the disk. Disk radius and arrow weight match Figure 1b."""
    ax.set_axis_off()
    fig = ax.figure
    fig.canvas.draw()
    pos = ax.get_position()
    width_pt = pos.width * fig.get_figwidth() * 72.0
    height_pt = pos.height * fig.get_figheight() * 72.0
    ax.set_xlim(0, width_pt)
    ax.set_ylim(0, height_pt)
    radius = _rewire_radius_pt(fig)
    xs = [p[0] for p in _REWIRE_NODES.values()]
    ys = [p[1] for p in _REWIRE_NODES.values()]
    span_x = max(xs) - min(xs)
    span_y = max(ys) - min(ys)
    pad = radius + _REWIRE_PAD
    # x and y are scaled independently so the six nodes fill the cell. One shared scale
    # left the hexagon floating in the middle of a wide panel.
    scale_x = (width_pt - 2 * pad) / span_x
    scale_y = (height_pt - 2 * pad) / span_y
    ox = width_pt / 2.0 - 0.5 * (min(xs) + max(xs)) * scale_x
    oy = height_pt / 2.0 - 0.5 * (min(ys) + max(ys)) * scale_y
    placed = {name: (ox + x * scale_x, oy + y * scale_y) for name, (x, y) in _REWIRE_NODES.items()}
    shrink = radius + _FIG1B_ARROW_GAP
    for src, dst in edges:
        if not dashed:
            ax.annotate(
                '', xy=placed[dst], xytext=placed[src],
                arrowprops=dict(
                    arrowstyle='-|>', color='black', lw=_FIG1B_ARROW_LW,
                    mutation_scale=_FIG1B_ARROW_HEAD, shrinkA=shrink, shrinkB=shrink,
                ),
                zorder=1,
            )
            continue
        # The shaft stays dashed. A dashed arrowstyle slices the head into the same gaps,
        # so the head is a solid triangle whose tip stops short of the disk.
        x1, y1 = placed[src]
        x2, y2 = placed[dst]
        dist = float(np.hypot(x2 - x1, y2 - y1)) or 1.0
        ux, uy = (x2 - x1) / dist, (y2 - y1) / dist
        # The head stays the long one wherever the edge allows it. B-D is a single node
        # spacing, and lines.scale_dashes multiplies the pattern by the line width, so a
        # 2.2 pt dash is drawn 5.7 pt long and the short edge holds only one of them.
        # The pattern below is pre-divided by the width, which cancels that scaling.
        on, off = _REWIRE_DASH[1]
        # Two dashes plus the gap after the second one, so it does not merge with the head.
        min_shaft = 2 * (on + off)
        room = dist - 2 * shrink
        standoff = 6.0 if room - 6.0 - _REWIRE_DASH_HEAD >= min_shaft else 1.5
        length = min(_REWIRE_DASH_HEAD, room - standoff - min_shaft)
        if length < 5.0:
            length = 5.0
        half_w = 3.6 * length / _REWIRE_DASH_HEAD
        tip = (x2 - ux * (shrink + standoff), y2 - uy * (shrink + standoff))
        base = (tip[0] - ux * length, tip[1] - uy * length)
        src_edge = (x1 + ux * shrink, y1 + uy * shrink)
        ax.plot([src_edge[0], base[0]], [src_edge[1], base[1]],
                color='black', lw=_REWIRE_DASH_LW,
                linestyle=(0, (on / _REWIRE_DASH_LW, off / _REWIRE_DASH_LW)),
                solid_capstyle='butt', zorder=1)
        px, py = -uy, ux
        ax.add_patch(Polygon(
            [tip,
             (base[0] + px * half_w, base[1] + py * half_w),
             (base[0] - px * half_w, base[1] - py * half_w)],
            closed=True, facecolor='black', edgecolor='none', zorder=2,
        ))
    # 1 data unit was set to 1 point, so the disk radius in data units is the point radius.
    for name, center in placed.items():
        ax.add_patch(Circle(center, radius, facecolor='black', edgecolor='none', lw=0, zorder=3))
        ax.text(*center, name, ha='center', va='center', color='white',
                fontsize=_REWIRE_FONT, fontweight='bold', zorder=4)


def diagnose_debias(viz, *, merged_c_folder: Path, stat_folder: Path, linear_y: bool, out: Path):
    cv_l = pd.read_csv(_find_one(merged_c_folder, '*merged-groups-curves-vs-reflen.csv'),
                       dtype={'G': str, 'Lx': str})
    ycol = 'fine_fe' if linear_y else 'fine_fe_log'
    if ycol not in cv_l.columns:
        raise ValueError(f'merged-c curves have no column {ycol!r}')
    purple = shades(viz.ALGORITHM2COLOR['nature2019'], len(C_GROUPS))
    orange = shades(viz.ALGORITHM2COLOR['algo1'], len(C_GROUPS))
    col_di = {g: purple[i] for i, (g, _, _) in enumerate(C_GROUPS)}
    col_1d = {g: orange[i] for i, (g, _, _) in enumerate(C_GROUPS)}

    stats_inf = viz.load_all_algorithm_stats(stat_folder, ['nature2019'], window='diInf')
    long_df = viz._get_long_df(stats_inf, 'nature2019')
    if long_df is None:
        raise RuntimeError(f'diagnose-debias: no nature2019/diInf table in {stat_folder}')
    covariate = viz.load_all_algorithm_stats(stat_folder, ['nature2019'], window=viz.COVARIATE_WINDOW)
    cov_df = viz._get_long_df(covariate, 'nature2019')
    if cov_df is None:
        raise RuntimeError(f'diagnose-debias: no nature2019 covariate table in {stat_folder}')

    fig = plt.figure(figsize=(NATURE_DOUBLE_IN, 2.55))
    # Four equal data columns. The spacer columns keep each y label in the gap,
    # off the panel to its left, and are not part of the panel width.
    gs = GridSpec(
        1, 7, figure=fig, wspace=0.0,
        width_ratios=[1.0, 0.42, 1.0, 0.42, 1.0, 0.42, 1.0],
        left=0.062, right=0.985, bottom=0.16, top=0.90,
    )
    ax_a = fig.add_subplot(gs[0, 0])
    ax_b = fig.add_subplot(gs[0, 2])
    ax_d = fig.add_subplot(gs[0, 6])

    # null DI key: b_nullDI (mean of 10 shuffledDI replicas, merged-c v5, ruling 2026-11-21). Exactly one of them is in a folder.
    null_di_key = next(k for k in ('b_nullDI', 'b0_nullDI') if (cv_l['source'] == k).any())
    log.info('diagnose-debias: null DI curve from merged-c source %s', null_di_key)
    _draw_merged_reflen(ax_a, cv_l[cv_l['source'] == null_di_key], col_di, ycol)
    _draw_merged_reflen(ax_d, cv_l[cv_l['source'] == 'e_null1Du'], col_1d, ycol)
    # Panel d keeps two lines: on a quarter of this page the 1D name on one line runs past the panel.
    ax_a.set_ylabel('Standard disruption index')
    ax_d.set_ylabel('One-reference\ndisruption index (1D)')
    for ax in (ax_a, ax_d):
        ax.set_title('')
        if linear_y:
            ax.axhline(0, color='k', lw=0.5)
        else:
            ax.set_yscale('log')
        ax.spines[['top', 'right']].set_visible(False)
    y0 = min(ax_a.get_ylim()[0], ax_d.get_ylim()[0])
    y1 = max(ax_a.get_ylim()[1], ax_d.get_ylim()[1])
    ax_a.set_ylim(y0, y1)
    ax_d.set_ylim(y0, y1)
    legend_kw = dict(frameon=True, framealpha=1.0, edgecolor='0.6',
                     title='Citation count', fontsize=4.5, title_fontsize=5, alignment='left',
                     labelspacing=0.3, handlelength=1.4, handletextpad=0.4, borderpad=0.35)
    ax_a.legend(loc='lower left', **legend_kw)
    ax_d.legend(**legend_kw)

    viz.visualize_reflen_N_ratio(algorithm='nature2019', stat_folder=stat_folder,
                                 all_stats=stats_inf, ax=ax_b)
    ax_b.set_title('')
    # The base legend is the default size, so the two fractions cover the curves.
    # Rebuild it at panel a's legend size; loc stays 'best'.
    leg_b = ax_b.get_legend()
    if leg_b is not None:
        handles = list(leg_b.legend_handles)
        labels = [t.get_text() for t in leg_b.get_texts()]
        leg_b.remove()
        ax_b.legend(handles, labels, frameon=False, loc='best', fontsize=legend_kw['fontsize'])
    _loglog_axis(ax_b)
    for twin in ax_b.figure.axes:
        if twin is ax_b or not np.allclose(twin.get_position().bounds, ax_b.get_position().bounds):
            continue
        _loglog_axis(twin)

    ts_df = viz.weighted_marginal(cov_df, ['teamsize_group']).reindex(viz.TEAMSIZE_LABELS)
    # The base panel pins the upper axis to 28-42 (the reflen>=5 means). Under reflen>0 the
    # small-team means sit lower, so the range follows the data.
    y = ts_df['mean_reflen'].astype(float)
    lo, hi = int(np.floor(y.min() - 1)), int(np.ceil(y.max() + 1))
    ticks = tuple(range(int(np.ceil(lo / 5)) * 5, hi + 1, 5))
    ax_c_hi, ax_c_lo = viz._plot_teamsize_reflen_broken_y_at(
        fig, gs[0, 4], ts_df, hi_ylim=(lo, hi), hi_yticks=ticks)
    for ax in (ax_c_hi, ax_c_lo):
        ax.set_title('')
    _center_pair_ylabel(ax_c_hi, ax_c_lo)
    ax_c_hi.spines['top'].set_visible(False)
    ax_c_hi.spines['right'].set_visible(False)
    ax_c_lo.spines['right'].set_visible(False)
    # Every tick label takes panel d's x-tick size. That label is 5 pt so "32" and "64+" fit.
    ax_d.tick_params(axis='x', labelsize=5)
    tick_size = ax_d.get_xticklabels()[0].get_fontsize()
    for ax in fig.axes:
        if not ax.axison:
            continue
        ax.tick_params(axis='both', which='both', labelsize=tick_size)
    # Every axis label of the figure at one size, whoever drew it.
    for ax in fig.axes:
        if not ax.axison:
            continue
        ax.xaxis.label.set_fontsize(_DEB_LABEL)
        ax.yaxis.label.set_fontsize(_DEB_LABEL)

    viz._add_panel_labels([ax_a, ax_b, ax_c_hi, ax_d], x_offset=-0.14, fontsize=PANEL_LETTER)
    viz.savefig(fig, filename=out, hide_top_spine=False, hide_right_spine=False, tight_layout=False)
    plt.close(fig)


# =============================================================================
# Figures 5 and 6: unchanged layouts on the new sample
# =============================================================================

def validation_combined(viz, *, validation_folder: Path, out: Path):
    roc = validation_folder / viz.VALIDATION_ROC_NAME
    auc = validation_folder / viz.VALIDATION_AUC_NAME
    if not (roc.exists() and auc.exists()):
        log.warning('main-validation SKIPPED: %s needs both %s and %s. Run Stage H2 with '
                    '--min-reflen 1 first (see the module docstring).', validation_folder, roc.name, auc.name)
        return
    old_w, old_h = viz.VALIDATION_COMBINED_FIGSIZE
    viz.VALIDATION_COMBINED_FIGSIZE = (NATURE_DOUBLE_IN, old_h * NATURE_DOUBLE_IN / old_w)
    # Default GridSpec margins are about left 0.125, right 0.9, top 0.88. Shrink the
    # left, right, and top margins so the panels take more of the page. The extra row
    # spacing is for the benchmarks whose titles take two lines.
    viz.VALIDATION_COMBINED_GS = dict(
        viz.VALIDATION_COMBINED_GS,
        left=0.07, right=0.975, top=0.925, bottom=0.10, hspace=0.62,
    )
    # This base function saves with fig.savefig() straight under ROOT/visualization, bypassing
    # the savefig() redirect; wrap Figure.savefig for the duration of the call so the file lands
    # at *out* after the Nature-case pass.
    from matplotlib.figure import Figure
    orig = Figure.savefig

    def redirected(fig, fname, *args, **kwargs):
        for ax in fig.axes:
            for text in ax.texts:
                if text.get_text().replace('\n', ' ') == 'worse than chance':
                    text.set_text('completely wrong\ndiscrimination')
        # Panel a's letter sits at axes x=-0.20 (ha='right'), which leaves a wide gap
        # on this half-width column. Move it a short step toward the spine.
        for ax in fig.axes:
            for text in ax.texts:
                if text.get_text() != 'a':
                    continue
                x, y = text.get_position()
                if x < -0.05:
                    text.set_position((x + 0.14, y))
        for ax in fig.axes:
            _scale_texts(ax, 0.68)
        _set_panel_letters(fig, PANEL_LETTER)
        wrap = {'standard disruption index': 'Standard\ndisruption index',
                'one-reference disruption index': 'One-reference\ndisruption index'}
        for ax in fig.axes:
            wide = ax.get_position().width > 0.3
            for text in ax.texts:
                if 'completely wrong' in text.get_text():
                    text.set_fontsize(4.2)
            if ax.title.get_text():
                ax.title.set_fontsize(5.5)
            legend = ax.get_legend()
            if legend is None:
                continue
            # Both legends keep the empty lower-right corner, clear of the notes.
            handles = list(legend.legend_handles)
            labels = [wrap.get(t.get_text().lower(), t.get_text()) for t in legend.get_texts()]
            legend.remove()
            if wide:
                # Panel a: the dumbbell markers are s=110, so the two rows touched.
                # The box sits above the AUC=0 line; its bottom anchor is computed below.
                for handle in handles:
                    if hasattr(handle, 'set_sizes'):
                        handle.set_sizes([14])
                y0, y1 = ax.get_ylim()
                auc0 = (0.0 - y0) / (y1 - y0)
                ax.legend(handles, labels, loc='lower right',
                          bbox_to_anchor=(1.0, auc0 + 0.02), borderaxespad=0,
                          frameon=False, edgecolor='0.45', framealpha=1, fancybox=False,
                          fontsize=4.5, labelspacing=1.0, handletextpad=0.5)
            else:
                ax.legend(handles, labels, loc='lower right', frameon=False, fontsize=4,
                          borderaxespad=0.2, labelspacing=0.35, handlelength=1.2,
                          handletextpad=0.35)
        # The chance line is a dashed axhline; the lines behind 'perfect discrimination'
        # and 'completely wrong discrimination' are the dotted y grid. Use the grid's style.
        wide_ax = next(ax for ax in fig.axes if ax.get_position().width > 0.3)
        grid = next((g for g in wide_ax.yaxis.get_gridlines() if g.get_linestyle() not in ('None', 'none')), None)
        chance = next((ln for ln in wide_ax.lines
                       if abs(float(ln.get_ydata()[0]) - 0.5) < 1e-6
                       and abs(float(ln.get_ydata()[0]) - float(ln.get_ydata()[-1])) < 1e-9), None)
        if chance is not None and grid is not None:
            chance.set_linestyle(grid.get_linestyle())
            chance.set_color(grid.get_color())
            chance.set_linewidth(grid.get_linewidth())
        ylabel_size = next((ax.yaxis.label.get_fontsize() for ax in fig.axes
                            if ax.get_position().width < 0.3 and ax.yaxis.label.get_text()), None)
        # set_title() reapplies axes.titlesize, so the Nature-case pass undoes the size above.
        nature_case(fig)
        for ax in fig.axes:
            if ax.get_position().width < 0.3 and ax.title.get_text() and ylabel_size:
                ax.title.set_fontsize(ylabel_size)
        # A curve that rides on y=1 loses the top half of its stroke to the axes clip,
        # so the orange line looked thin along the top. Leave room for the whole stroke.
        for ax in fig.axes:
            if ax.get_position().width > 0.3 or not ax.lines:
                continue
            hi = max(float(np.nanmax(ln.get_ydata())) for ln in ax.lines)
            if hi >= 0.98:
                ax.set_ylim(ax.get_ylim()[0], 1.045)
        log.info('wrote %s', out)
        # Keep the page at the Nature width. bbox_inches='tight' would crop or grow it.
        kwargs.pop('bbox_inches', None)
        return orig(fig, out, *args, **kwargs)
    Figure.savefig = redirected
    try:
        viz.visualize_validation_combined(roc_csv=roc, auc_csv=auc)
    finally:
        Figure.savefig = orig


def _restyle_teamsize(fig) -> None:
    """Fonts were sized for a 15.75 in page (panel a is then doubled). Shrink them,
    open the horizontal gaps, and pad the bottom so the x labels stay on the page.
    Every y tick prints two decimal places."""
    from matplotlib.ticker import FormatStrFormatter
    live = [ax for ax in fig.axes if ax.axison]
    if not live:
        return
    widest = max(ax.get_position().width for ax in live)
    for ax in live:
        small = ax.get_position().width < widest - 1e-3
        factor = 0.56 if small else 0.48
        tick_size = None
        labels = ax.get_yticklabels()
        if labels:
            tick_size = labels[0].get_fontsize() * factor
        _scale_texts(ax, factor)
        # Two decimals, or more when the tick step needs them (weighted 1D spans 0.058-0.069).
        ticks = ax.get_yticks()
        step = float(np.min(np.diff(ticks))) if len(ticks) > 1 else 1.0
        decimals = max(2, int(np.ceil(-np.log10(step) - 1e-9))) if step > 0 else 2
        ax.yaxis.set_major_formatter(FormatStrFormatter(f'%.{decimals}f'))
        if tick_size:
            ax.tick_params(axis='y', labelsize=tick_size)
        for text in ax.texts:
            raw = text.get_text().strip()
            if len(raw) > 2 and text.get_position()[0] >= 0:
                text.set_fontsize(4.5)
        if not small:
            continue
        # These panels keep the line weight of the 15.75 in page. Thin the stroke and
        # the marker; the error-bar caps stay the length they are.
        for line in ax.get_lines():
            line.set_linewidth(line.get_linewidth() * 0.45)
            if line.get_marker() not in (None, 'None', 'none', '', '_'):
                line.set_markersize(line.get_markersize() * 0.55)
        for coll in ax.collections:
            if hasattr(coll, 'set_linewidths'):
                coll.set_linewidths([w * 0.45 for w in coll.get_linewidths()])
    _set_panel_letters(fig, PANEL_LETTER)
    fig.subplots_adjust(left=0.068, wspace=0.95, bottom=0.063)


def teamsize_D_combined(viz, *, stat_folder: Path, algorithm: str = 'algo1', out: Path | None = None,
                        color: str | None = None, ylabel: str | None = None, ylabel_short: str | None = None):
    """Figure 5 (teamsize-D-combined). *algorithm* selects the pooled table (robustness-check-a5 uses the
    default 'algo1' under a reflen floor; the weighted-1D Fig 5 was dropped on 2026-11-21 per the 2026-07-16
    visualize note); *out* renames the file; *color* / *ylabel* restyle the 1D panels (they hard-code algo1's)."""
    specs = [s for s in viz._teamsize_d_combined_specs(viz.DISRUPT_CFG) if s['window'] == viz.DEFAULT_WINDOW]
    if len(specs) != 1:
        raise ValueError('disrupt.yaml visualization.teamsize-D-combined needs exactly one diInf entry')
    # The base function hard-codes figsize=(15.75, 12). Shrink that page to the double column
    # and keep its aspect, so the 3:4 panel shapes stay.
    orig_mosaic = viz.plt.subplot_mosaic
    orig_savefig = viz.savefig

    def mosaic(*args, **kwargs):
        width, height = kwargs.get('figsize', (15.75, 12))
        kwargs['figsize'] = (NATURE_DOUBLE_IN, height * NATURE_DOUBLE_IN / width)
        gridspec_kw = dict(kwargs.get('gridspec_kw') or {})
        gridspec_kw['wspace'] = 0.95
        kwargs['gridspec_kw'] = gridspec_kw
        return orig_mosaic(*args, **kwargs)

    def savefig(fig, filename, *args, **kwargs):
        _restyle_teamsize(fig)
        if ylabel is not None:
            # The small panels were laid out for 'Average disruption (1D)'; a longer name
            # runs into the neighbouring column, so they get the short form.
            live = [ax for ax in fig.axes if ax.axison and ax.yaxis.label.get_text()]
            widest = max(ax.get_position().width for ax in live)
            for ax in live:
                wide = ax.get_position().width >= widest - 1e-3
                ax.set_ylabel(ylabel if wide else ylabel_short or ylabel,
                              fontsize=ax.yaxis.label.get_fontsize())
        kwargs['tight_layout'] = False
        return orig_savefig(fig, out if out is not None else filename, *args, **kwargs)

    viz.plt.subplot_mosaic = mosaic
    viz.savefig = savefig
    try:
        with algo1_style(viz, color=color):
            viz.visualize_teamsize_D_merged(stat_folder=stat_folder, algorithm=algorithm,
                                            window=specs[0]['window'],
                                            pub_decades=specs[0]['pub_decades'],
                                            filename_suffix=f'-{specs[0]["window"]}')
    finally:
        viz.plt.subplot_mosaic = orig_mosaic
        viz.savefig = orig_savefig


def write_key_numbers(viz, *, stat_folder: Path, validation_folder: Path | None,
                      out_dir: Path, extra_lines: list | None = None) -> Path:
    """Write <out-dir>/<date>-numbers.tex: one \\newcommand per manuscript number.

    Copied from the base script's write_key_numbers. OAsize counts focal papers on this
    script's sample (pooled stat_folder, patched reflen floor). OAsizeM is that count
    divided by 1,000,000, truncated. ReflenFiveLoss stays the share with reflen below 5.
    """
    disrupt_cfg = viz.DISRUPT_CFG
    lines = []

    long_df = viz._load_window_long(stat_folder, 'nature2019', viz.COVARIATE_WINDOW)
    if long_df is None:
        raise RuntimeError('nature2019 diInf long-CSV missing; cannot count focal papers')
    n_focal = int(long_df['count'].sum())
    lines.append(viz._newcommand('OAsize', f'{n_focal:,}'))
    lines.append(viz._newcommand('OAsizeM', f'{n_focal // 1_000_000}'))
    log.info('OAsize (reflen>=%s, pub_year<=%s, including pre-1950) = %s; OAsizeM = %d',
             viz.REFLEN_MIN, viz.SAMPLE_YEAR_MAX, f'{n_focal:,}', n_focal // 1_000_000)

    # Reference-length filter loss: share of focal papers (pub_year <= SAMPLE_YEAR_MAX, before
    # any reflen filter) with reflen below the threshold. Bins 1..50 are single values.
    # Threshold 5 is fixed: this script patches REFLEN_MIN to 1, but the macro is ReflenFiveLoss.
    stats_inf = viz.load_all_algorithm_stats(stat_folder, ['nature2019'], window=viz.COVARIATE_WINDOW)
    seeds = stats_inf.get('nature2019') or {}
    raw_long = seeds[next(iter(seeds))].get('long') if seeds else None
    if raw_long is None:
        raise RuntimeError('nature2019 diInf long-CSV missing; cannot compute reflen loss')
    raw_long = viz._apply_sample_year_filter(raw_long, 'nature2019')
    reflen_level = raw_long.index.get_level_values('reflen_group').astype(str)
    n_before_reflen = float(raw_long['count'].sum())
    for threshold, name in ((5, 'ReflenFiveLoss'), (10, 'ReflenTenLoss')):
        dropped = reflen_level.isin([str(i) for i in range(1, threshold)])
        share = 100 * float(raw_long['count'].to_numpy()[np.asarray(dropped)].sum()) / n_before_reflen
        lines.append(viz._newcommand(name, f'{share:.2f}\\%'))
        log.info('reflen >= %d drops %.4f%% of %s focal papers',
                 threshold, share, f'{int(n_before_reflen):,}')

    auc_cfg = viz._validation_section(disrupt_cfg, 'validation-auc')
    style = viz._validation_auc_metric_style(auc_cfg)
    if style is None:
        raise RuntimeError('validation-auc needs two metrics (DI and 1D)')
    std_metric, oned_metric = style[0], style[1]
    configured = set(auc_cfg['benchmarks'])
    missing = [ds for ds, _suffix in viz._KEY_NUMBER_BENCHMARKS if ds not in configured]
    if missing:
        raise RuntimeError(f'validation-auc benchmarks missing from config: {missing}')
    _roc_csv, auc_csv = viz.resolve_validation_csvs(validation_folder)
    auc_df = viz._read_validation_table(auc_csv, viz._validation_window_from_config(disrupt_cfg))
    for prefix, metric in (('DI', std_metric), ('OneD', oned_metric)):
        shown = viz._rounded_benchmark_aucs(auc_df, viz._validation_scorer(metric, disrupt_cfg))
        lines.append(viz._newcommand(f'{prefix}AucLow', f'{min(shown.values()):.2f}'))
        lines.append(viz._newcommand(f'{prefix}AucHigh', f'{max(shown.values()):.2f}'))
        for _dataset, suffix in viz._KEY_NUMBER_BENCHMARKS:
            lines.append(viz._newcommand(f'{prefix}Auc{suffix.capitalize()}', f'{shown[suffix]:.2f}'))
    # Methods quotes the reference-count baseline range. It is a Stage H2 scorer, not a
    # visualization metric, so it is not in the DI / 1D loop above.
    ref_shown = viz._rounded_benchmark_aucs(auc_df, 'reference-count')
    lines.append(viz._newcommand('RefAucLow', f'{min(ref_shown.values()):.2f}'))
    lines.append(viz._newcommand('RefAucHigh', f'{max(ref_shown.values()):.2f}'))

    spec = viz._teamsize_d_default_spec(disrupt_cfg)
    ts_long = viz._teamsize_d_default_long(stat_folder, 'algo1')
    if ts_long is None:
        raise RuntimeError(f'algo1 {spec["window"]} long-CSV missing')
    ts = viz.weighted_marginal(ts_long, ['teamsize_group']).reindex(viz.TEAMSIZE_LABELS)
    single = float(ts.loc['1', 'mean_D'])
    largest = float(ts.loc['10+', 'mean_D'])
    lines.append(viz._newcommand('OneDSingleAuthor', f'{single:.2f}'))
    lines.append(viz._newcommand('OneDMaxAuthors', f'{largest:.2f}'))
    log.info('1D teamsize-D-default (window %s, pub_decades %s, %s papers): '
             'teamsize 1 = %.6f, 10+ = %.6f', spec['window'], spec['pub_decades'] or 'all',
             f'{int(ts_long["count"].sum()):,}', single, largest)

    lines.extend(extra_lines or [])
    out = Path(out_dir) / f'{_today()}-numbers.tex'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    log.info('wrote %s (%d macros)', out, len(lines))
    return out



# =============================================================================
# Run archive (AGENTS.md): snapshot of this script + log + metadata for every execution
# =============================================================================

def _archive_run(argv: list) -> Path | None:
    """Copy this script into experiment/<run-date>-visualize/ (fallback:
    project/experiment/...), tee the log there and record a metadata file at exit.

    The run date is read at execution start in America/New_York and kept for the whole run.
    Never overwrites: the snapshot is created exclusively; a same-second collision gets a
    fractional-second suffix."""
    import atexit
    import datetime as _dt
    import errno
    import hashlib
    import json
    import shutil
    import time
    import zoneinfo

    tz = zoneinfo.ZoneInfo('America/New_York')
    start = _dt.datetime.now(tz)
    run_date = start.strftime('%Y-%m-%d')
    job = 'visualize'
    candidates = [ROOT / 'experiment' / f'{run_date}-{job}',
                  Path(__file__).resolve().parents[1] / 'experiment' / f'{run_date}-{job}']
    folder = None
    for cand in candidates:
        try:
            cand.mkdir(parents=True, exist_ok=True)
            probe = cand / f'.probe-{start.strftime("%H%M%S%f")}'
            probe.touch()
            probe.unlink()
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
                continue
            raise
        folder = cand
        break
    if folder is None:
        raise SystemExit(f'no writable run directory among {candidates}; refusing to run unlogged')

    src = Path(__file__).resolve()
    run_id = start.strftime('%Y-%m-%d-%H-%M-%S')
    snapshot = None
    for attempt in range(5):
        suffix = run_id if attempt == 0 else f'{run_id}-{start.strftime("%f")}{attempt}'
        cand = folder / f'{src.stem}-{suffix}{src.suffix}'
        try:
            with open(cand, 'x'):
                pass
        except FileExistsError:
            continue
        shutil.copyfile(src, cand)
        snapshot = cand
        run_id = suffix
        break
    if snapshot is None:
        raise SystemExit(f'cannot create a unique snapshot in {folder}')

    log_path = folder / f'{run_date}-{job}-{run_id}.log'
    handler = logging.FileHandler(log_path, encoding='utf-8')
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(name)s: %(message)s'))
    logging.getLogger().addHandler(handler)
    digest = hashlib.sha256(snapshot.read_bytes()).hexdigest()
    meta = {
        'run_id': run_id, 'job': job, 'helper': 'run',
        'start': start.isoformat(), 'timezone': 'America/New_York',
        'command': [sys.executable] + list(argv), 'cwd': os.getcwd(),
        'source': str(src), 'snapshot': str(snapshot), 'snapshot_sha256': digest,
        'log': str(log_path),
        'versions': {'python': sys.version.split()[0], 'matplotlib': matplotlib.__version__,
                     'pandas': pd.__version__, 'numpy': np.__version__},
        'exit_status': None, 'end': None,
    }
    meta_path = folder / f'{run_date}-{job}-{run_id}-metadata.json'
    meta_path.write_text(json.dumps(meta, indent=2), encoding='utf-8')
    log.info('run archive: %s (snapshot %s)', folder, snapshot.name)

    def _finish():
        meta['end'] = _dt.datetime.now(tz).isoformat()
        meta['exit_status'] = _EXIT_STATUS.get('code')
        meta_path.write_text(json.dumps(meta, indent=2), encoding='utf-8')
        handler.flush()
    atexit.register(_finish)
    return folder


_EXIT_STATUS: dict = {}


# =============================================================================
# SI figures and the three robustness checks (plan: discussion/2026-07-16-visualize/
# 2026-07-16-visualize.md, section "2026-11-15 Visualize")
#
# (a) reflen >= ROBUST_REFLEN_MIN, uniform 1D, no citation window: the sample changes.
# (b) reflen >= 1, weighted 1D, no citation window: only the score changes.
# (c) reflen >= 1, uniform 1D, finite citation windows: only the window changes; the DI is our
#     own nature2019 implementation at that window (self-DI in Stage H2), and every window keeps
#     the cohort of data_filters.citation_window_based_analysis (the same cohort as
#     robustness-check-c5), so one window looks the same in every SI figure.
# =============================================================================

SI_FIGURES = ['SI-distribution', 'SI-reflen-N', 'SI-teamsize-oneD']
# Reference-count floors of the SI threshold figure (Petersen 2024 / Lin-Li-Wu 2025 use 5,
# Petersen 2025 uses 10).
THRESHOLD_FLOORS = (5, 10)
ROBUSTNESS_FIGURES = ['SI-robustness-check-a', 'SI-robustness-check-a5', 'SI-robustness-check-b',
                      'SI-robustness-check-c123', 'SI-robustness-check-c4', 'SI-robustness-check-c5']
# (robustness-check-b5, Fig 5 with the weighted 1D, removed 2026-11-21: the 2026-07-16 visualize note's table
#  says "Fig 5 ... (b) 不做".)
# Petersen 2025 keeps 10 <= r <= 200; only the floor is adopted (one variable at a time).
ROBUST_REFLEN_MIN = 10
FINITE_WINDOWS = ('di2', 'di5', 'di10', 'di20', 'di30')
ALL_WINDOWS = FINITE_WINDOWS + ('diInf',)
# Weighted 1D: ColorBrewer Paired light orange, the pale member of 1D's orange pair.
WEIGHTED_1D_COLOR = '#fdbf6f'
WEIGHTED_1D_LABEL = 'Weighted one-reference disruption index'
# Stage H2 scorer names (stageH2-auc.csv 'scorer' column).
SCORER_BUILTIN = 'builtin-DI'       # SciSciNet's transferred DI, the main-text Figure 4 baseline
SCORER_SELF_DI = 'self-DI'          # our nature2019 implementation at the folder's window
SCORER_1D = '1D'
SCORER_1DWC = '1Dwc'
# Merged-c curve source of the null weighted 1D (not in the 2026-10-30 folder yet: the
# ten-replica Stage L/M + merged-c rerun has to add it).
NULL_1DWC_SOURCE = 'e_null1Dwc'
_SI_LABEL = 7.0
_SI_TICK = 6.0
_SI_LEGEND = 5.0
_SI_LW = 1.4
_SI_MS = 3.0


def _set_reflen_floor(viz, reflen_min: int) -> None:
    """The reflen part of patch_base: rebind the base module's sample floor."""
    viz.REFLEN_MIN = reflen_min
    viz._ANALYSIS_FILTERS['reflen'] = f'>={reflen_min}'
    viz.REFLEN_EXCLUDE = [str(i) for i in range(1, reflen_min)]
    viz.REFLEN_LABELS_FILTERED = [l for l in viz.REFLEN_LABELS if l not in viz.REFLEN_EXCLUDE]
    viz.REFLEN_NUMERIC_FILTERED = [n for l, n in zip(viz.REFLEN_LABELS, viz.OBSERVATIONAL_REFLEN.NUMERIC)
                                   if l not in viz.REFLEN_EXCLUDE]
    viz.REFLEN_BIN_WIDTHS_FILTERED = pd.Series(
        [high - low + 1 for low, high, lbl in viz.OBSERVATIONAL_REFLEN.BIN_DEFS
         if lbl not in viz.REFLEN_EXCLUDE], index=viz.REFLEN_LABELS_FILTERED)
    viz._window_long_cache.clear()


@contextmanager
def reflen_floor(viz, reflen_min: int):
    """Temporarily raise the base module's reflen floor (robustness check (a))."""
    saved = viz.REFLEN_MIN
    _set_reflen_floor(viz, reflen_min)
    log.info('reflen floor -> %d', reflen_min)
    try:
        yield
    finally:
        _set_reflen_floor(viz, saved)
        log.info('reflen floor -> %d (restored)', saved)


@contextmanager
def algo1_style(viz, *, color: str | None = None, label: str | None = None):
    """Temporarily restyle 'algo1' in the base module (the weighted-1D figures reuse the 1D
    panel functions, which hard-code the algo1 colour)."""
    saved_color = viz.ALGORITHM2COLOR['algo1']
    saved_label = viz.ALGORITHM2LABEL.get('algo1')
    if color is not None:
        viz.ALGORITHM2COLOR['algo1'] = color
    if label is not None:
        viz.ALGORITHM2LABEL['algo1'] = label
    try:
        yield
    finally:
        viz.ALGORITHM2COLOR['algo1'] = saved_color
        viz.ALGORITHM2LABEL['algo1'] = saved_label


def _window_cap(viz, window: str) -> int | None:
    """Last pub_decade of *window*'s cohort (data_filters.citation_window_based_analysis)."""
    if window == 'builtin':
        return None
    return viz.WINDOW_SAMPLE_CAP[window]


def _capped(long_df, cap: int | None):
    if long_df is None or cap is None:
        return long_df
    decade = long_df.index.get_level_values('pub_decade').astype(int)
    return long_df[decade <= cap]


def _window_long(viz, stat_folder: Path, algo: str, window: str):
    """Base-filtered long frame of (algo, window) on that window's cohort."""
    long_df = viz._load_window_long(stat_folder, algo, window)
    if long_df is None:
        raise FileNotFoundError(f'no {algo}/{window} table in {stat_folder}')
    return _capped(long_df, _window_cap(viz, window))


@contextmanager
def _window_cache_override(viz, stat_folder: Path, algo: str, window: str, long_df):
    """Make base functions that go through _load_window_long see *long_df* for this key."""
    key = (str(stat_folder), algo, window)
    missing = object()
    saved = viz._window_long_cache.get(key, missing)
    viz._window_long_cache[key] = long_df
    try:
        yield
    finally:
        if saved is missing:
            viz._window_long_cache.pop(key, None)
        else:
            viz._window_long_cache[key] = saved


def _stats_capped(viz, stat_folder: Path, algo: str, window: str) -> dict:
    """load_all_algorithm_stats restricted to the window's cohort (for functions that take
    *all_stats* and call _get_long_df themselves)."""
    stats_w = viz.load_all_algorithm_stats(stat_folder, [algo], window=window)
    cap = _window_cap(viz, window)
    if cap is None:
        return stats_w
    out = {}
    for name, seeds in stats_w.items():
        out[name] = {seed: {**entry, 'long': _capped(entry.get('long'), cap)} for seed, entry in seeds.items()}
    return out


def _window_title(viz, window: str) -> str:
    if window == 'diInf':
        return 'No citation window'
    years = int(window[2:])
    cap = _window_cap(viz, window)
    cohort = f'papers before {cap + 10}' if cap is not None else 'all papers'
    return f'{years}-year window\n{cohort}'


def _finish_axes(fig, *, main_axes=None) -> None:
    """One label and tick size for every live axis of an SI figure; top/right spines off on the
    main axes (twin density axes keep their right spine)."""
    for ax in fig.axes:
        if not ax.axison:
            continue
        ax.xaxis.label.set_fontsize(_SI_LABEL)
        ax.yaxis.label.set_fontsize(_SI_LABEL)
        ax.tick_params(axis='both', which='both', labelsize=_SI_TICK)
        if ax.title.get_text():
            ax.title.set_fontsize(_SI_LABEL)
    for ax in (main_axes or []):
        ax.spines[['top', 'right']].set_visible(False)


def _small_legend(ax, *, title: str | None = None, loc='best', ncols: int = 1, handle_lw: float = 1.1):
    """Rebuild the legend that a base function drew, at the SI legend size."""
    leg = ax.get_legend()
    if leg is None:
        return
    handles = list(leg.legend_handles)
    labels = [t.get_text() for t in leg.get_texts()]
    if title is None:
        title = leg.get_title().get_text()
    leg.remove()
    for handle in handles:
        if hasattr(handle, 'set_linewidth'):
            handle.set_linewidth(handle_lw)
    ax.legend(handles, labels, title=title or None, loc=loc, ncols=ncols, frameon=False,
              fontsize=_SI_LEGEND, title_fontsize=_SI_LEGEND, borderaxespad=0.2,
              labelspacing=0.3, handlelength=1.6)


def _tidy_yticks(ax, nbins: int = 5) -> None:
    """At most *nbins* y ticks, printed with as many decimals as the ticks need (a fixed
    '%.2f' printed '0.01, 0.01, 0.00' on the small-range panels of the robustness figures).
    The decimals come from the tick values, not the step's magnitude: a 0.0025 step printed
    at three decimals read 0.000, 0.003, 0.005, 0.007."""
    from matplotlib.ticker import MaxNLocator
    ax.yaxis.set_major_locator(MaxNLocator(nbins=nbins))
    ticks = np.asarray(ax.get_yticks(), dtype=float)
    decimals = 2
    while decimals < 8 and not np.allclose(ticks, np.round(ticks, decimals), rtol=0, atol=1e-12):
        decimals += 1
    ax.yaxis.set_major_formatter(FormatStrFormatter(f'%.{decimals}f'))


def _shift_letter(ax, x_offset: float) -> None:
    """Move the panel letter of *ax* (a one-letter text left of the spine) to *x_offset*."""
    for text in ax.texts:
        raw = text.get_text().strip()
        if len(raw) == 1 and raw.isalpha() and text.get_position()[0] < 0:
            text.set_position((x_offset, text.get_position()[1]))


def _thin_lines(ax, lw: float = _SI_LW, ms: float = _SI_MS) -> None:
    for line in ax.get_lines():
        line.set_linewidth(lw)
        if line.get_marker() not in (None, 'None', 'none', '', '_'):
            line.set_markersize(ms)
    for coll in ax.collections:
        if hasattr(coll, 'set_linewidths'):
            coll.set_linewidths([lw * 0.6])


# ---- panel drawers: each draws one main-text panel on a given axes --------------------------

def _panel_di_teamsize(viz, ax, *, stat_folder: Path, window: str, zero_line: bool = True):
    """Figure 1c: mean DI vs team size (window 'builtin' = the main-text SciSciNet score,
    a finite window = our nature2019 at that window on its cohort)."""
    ts = viz._teamsize_D_marginal(stat_folder, 'nature2019', window, _window_cap(viz, window))
    if ts is None:
        raise FileNotFoundError(f'no nature2019/{window} table in {stat_folder}')
    x = np.arange(len(viz.TEAMSIZE_LABELS))
    ax.plot(x, ts['mean_D'].values, marker='s', markersize=_SI_MS, linewidth=_SI_LW,
            color=viz.ALGORITHM2COLOR['nature2019'])
    ax.set(xlabel='Team size', ylabel='Standard disruption index',
           xticks=list(x), xticklabels=viz.TEAMSIZE_LABELS)
    if zero_line:
        ax.axhline(0, color='grey', linewidth=0.5, linestyle=':')
    viz._align_rightmost_xticklabels(ax, ha='center')
    _tidy_yticks(ax)
    return ax


def _panel_di_reflen(viz, ax, *, stat_folder: Path, window: str, algorithm: str, legend: bool,
                     density_label: bool = True, density_ticks: bool = True):
    """Figure 2a / 2d: DI vs reference count, one line per team-size bin plus all papers, over
    the reference-count density."""
    if viz._plot_reflen_D_merged(ax, stat_folder, window=window, algorithm=algorithm) is None:
        raise FileNotFoundError(f'no {algorithm}/{window} table in {stat_folder}')
    _thin_puzzle_lines(ax)
    ax.set_ylabel('Standard disruption index')
    ax.set_title('')
    twin = _density_twin(ax)
    twin.tick_params(labelsize=_SI_TICK - 0.5)
    twin.yaxis.label.set_fontsize(_SI_LABEL)
    _tidy_yticks(twin, nbins=4)
    if not density_label:
        twin.set_ylabel('')
    if not density_ticks:
        twin.tick_params(axis='y', labelright=False)
    _tidy_yticks(ax)
    leg = ax.get_legend()
    if legend:
        _small_legend(ax, loc='upper right')
    elif leg is not None:
        leg.remove()
    return ax


def _panel_nratio(viz, ax, *, stat_folder: Path, all_stats):
    """Figure 3b: N_F and N_B shares of the real network vs reference count, log-log."""
    viz.visualize_reflen_N_ratio(algorithm='nature2019', stat_folder=stat_folder,
                                 all_stats=all_stats, ax=ax)
    ax.set_title('')
    _thin_lines(ax, lw=_SI_LW * 1.3)
    _small_legend(ax, loc='best')
    _loglog_axis(ax)
    for twin in ax.figure.axes:
        if twin is ax or not np.allclose(twin.get_position().bounds, ax.get_position().bounds):
            continue
        _thin_lines(twin, lw=_SI_LW * 1.3)
        _loglog_axis(twin)
    return ax


def _panel_teamsize_reflen(viz, fig, subplotspec, *, cov_df):
    """Figure 3c: mean reference count vs team size on a broken y axis. Returns (top, bottom)."""
    ts_df = viz.weighted_marginal(cov_df, ['teamsize_group']).reindex(viz.TEAMSIZE_LABELS)
    y = ts_df['mean_reflen'].astype(float)
    lo, hi = int(np.floor(y.min() - 1)), int(np.ceil(y.max() + 1))
    ticks = tuple(range(int(np.ceil(lo / 5)) * 5, hi + 1, 5))
    ax_hi, ax_lo = viz._plot_teamsize_reflen_broken_y_at(fig, subplotspec, ts_df,
                                                        hi_ylim=(lo, hi), hi_yticks=ticks)
    for ax in (ax_hi, ax_lo):
        ax.set_title('')
        _thin_lines(ax)
        ax.grid(False)
    _center_pair_ylabel(ax_hi, ax_lo)
    ax_hi.spines[['top', 'right']].set_visible(False)
    ax_lo.spines['right'].set_visible(False)
    return ax_hi, ax_lo


def _panel_1d_teamsize(viz, ax, *, long_df, ylabel: str):
    """Figure 5a: mean 1D vs team size on *long_df* (already filtered to the sample)."""
    ts = viz._plot_teamsize_D_1d_panel(ax, long_df, linewidth=_SI_LW, rightmost_xtick='center-aligned')
    if ts is None:
        raise RuntimeError('1D team-size panel: empty sample')
    _thin_lines(ax)
    ax.set_ylabel(ylabel)
    _tidy_yticks(ax)
    return ts


def _panel_null_reflen(viz, ax, *, curves: pd.DataFrame, source: str, base_color: str,
                       ycol: str, ylabel: str, linear_y: bool) -> bool:
    """Figure 3a / 3d: a null score vs reference count at fixed citation count (merged-c
    curves). False when *source* is not in the curves file (panel left with a note)."""
    sub = curves[curves['source'] == source]
    if sub.empty:
        log.warning('merged-c curves have no source %r; panel left empty', source)
        ax.text(0.5, 0.5, f'merged-c curve {source!r}\nnot computed yet',
                transform=ax.transAxes, ha='center', va='center', fontsize=_SI_LEGEND, color='0.4')
        ax.set_xlabel('Reference count')
        ax.set_ylabel(ylabel)
        ax.set_xticks([])
        ax.set_yticks([])
        return False
    tints = shades(base_color, len(C_GROUPS))
    colors = {g: tints[i] for i, (g, _, _) in enumerate(C_GROUPS)}
    _draw_merged_reflen(ax, sub, colors, ycol)
    ax.set_ylabel(ylabel)
    if linear_y:
        ax.axhline(0, color='k', lw=0.5)
    else:
        ax.set_yscale('log')
    ax.legend(frameon=True, framealpha=1.0, edgecolor='0.6', title='Citation count', alignment='left',
              fontsize=_SI_LEGEND - 0.5, title_fontsize=_SI_LEGEND, labelspacing=0.3,
              handlelength=1.4, handletextpad=0.4, borderpad=0.35)
    ax.tick_params(axis='x', labelsize=_SI_TICK - 1)
    return True


# ---- validation (Figure 4) on a given 3 x 3 region ------------------------------------------

def _read_h2(viz, folder: Path, window: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    roc_csv, auc_csv = viz.resolve_validation_csvs(folder)
    auc = viz._read_validation_table(auc_csv, window)
    roc = viz._read_validation_table(roc_csv, window)
    return auc, roc


def _window_validation_folder(base: Path, window: str) -> Path:
    """<base>/window-<W>y (this release: the published data-stat names) or <base>/<date>-<window>/ (exactly one)."""
    published = Path(base) / WINDOW_FOLDER.get(window, '')
    if window in WINDOW_FOLDER and published.is_dir():
        return published
    hits = sorted(p for p in Path(base).glob(f'*-{window}') if p.is_dir())
    if len(hits) != 1:
        raise FileNotFoundError(f'{base}: expected one folder *-{window}, found {hits}')
    return hits[0]


def _auc_rows(viz, auc: pd.DataFrame, scorers: list) -> list:
    """[(dataset, title, {scorer: auc or nan}, {scorer: n_pos})] in the main text's alphabetical
    display order."""
    benchmarks = viz._validation_section(viz.DISRUPT_CFG, 'validation-auc')['benchmarks']
    rows = []
    for ds in benchmarks:
        vals, npos = {}, {}
        for scorer, _label, _color in scorers:
            hit = auc[(auc['dataset'] == ds) & (auc['scorer'] == scorer)]
            if len(hit) != 1:
                raise ValueError(f'expected one AUC row for ({ds}, {scorer}), found {len(hit)}')
            vals[scorer] = float(hit['auc'].iloc[0])
            npos[scorer] = int(hit['n_pos_eligible'].iloc[0])
        rows.append((ds, viz.BENCHMARK_TITLES.get(ds, ds), vals, npos))
    rows.sort(key=lambda row: viz._benchmark_alpha_key(row[1]))
    return rows


def _wrap_scorer_label(label: str) -> str:
    return {'Standard disruption index': 'Standard\ndisruption index',
            'One-reference disruption index': 'One-reference\ndisruption index',
            WEIGHTED_1D_LABEL: 'Weighted one-reference\ndisruption index'}.get(label, label)


def _auc_dumbbell(viz, ax, rows: list, scorers: list, *, xtick_titles: bool = True,
                  legend: bool = True, notes: bool = True, wide: bool = False):
    """Vertical dumbbell per benchmark, one point per scorer (two or three). *wide* is for a
    short panel spanning several columns: the notes get a column of their own left of the first
    benchmark (on a short panel they reach the values near AUC = 1), and the legend is one row
    above the axes."""
    n = len(rows)
    for i, (ds, title, vals, _npos) in enumerate(rows):
        finite = [(vals[s], k) for k, (s, _l, _c) in enumerate(scorers) if np.isfinite(vals[s])]
        if len(finite) >= 2:
            ys = [v for v, _ in finite]
            ax.plot([i, i], [min(ys), max(ys)], color='0.75', lw=2.0, zorder=1, solid_capstyle='round')
        for v, k in finite:
            ax.scatter([i], [v], color=scorers[k][2], s=22, zorder=3, edgecolor='white', linewidth=0.4)
        finite.sort()
        for rank, (v, k) in enumerate(finite):
            if rank == len(finite) - 1:
                kw = dict(xytext=(0, 4), ha='center', va='bottom')
            elif rank == 0:
                kw = dict(xytext=(0, -4), ha='center', va='top')
            else:
                kw = dict(xytext=(4, 0), ha='left', va='center')
            ax.annotate(f'{v:.2f}', (i, v), textcoords='offset points', color=scorers[k][2],
                        fontsize=_SI_LEGEND, fontweight='bold', **kw)
        if not finite:
            ax.text(i, 0.5, 'n/a', ha='center', va='center', fontsize=_SI_LEGEND, color='0.5')
    ax.axhline(0.5, ls=':', color='0.6', lw=0.8, zorder=0)
    if notes:
        yaxis = ax.get_yaxis_transform()
        for y, text, va in ((0.01, 'completely wrong\ndiscrimination', 'bottom'),
                            (0.50, 'random\nguess', 'center'),
                            (1.01, 'perfect\ndiscrimination', 'bottom')):
            ax.text(0.01, y, text, transform=yaxis, color='0.5', fontsize=_SI_LEGEND - 0.8,
                    ha='left', va=va, clip_on=False)
    ax.set_xticks(range(n))
    ax.set_xticklabels([])
    ax.set_xlim(-1.1 if wide else -0.5, n - 0.5)
    ax.set_ylim(-0.04, 1.08)
    if xtick_titles:
        for i, (ds, title, _v, _n) in enumerate(rows):
            ax.annotate(viz.BENCHMARK_XTICK_TITLES.get(ds, title), xy=(i, 0),
                        xycoords=('data', 'axes fraction'), xytext=(0, -4),
                        textcoords='offset points', ha='center', va='top',
                        fontsize=_SI_LEGEND - 0.5, linespacing=0.95)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.set_ylabel('Validation accuracy (AUC)')
    if legend and wide:
        for _s, label, color in scorers:
            ax.scatter([], [], color=color, s=22, label=label)
        ax.legend(loc='lower right', bbox_to_anchor=(1.0, 1.0), ncols=len(scorers), borderaxespad=0.3,
                  frameon=False, fontsize=_SI_LEGEND - 0.5, handletextpad=0.3, columnspacing=1.2)
    elif legend:
        for _s, label, color in scorers:
            ax.scatter([], [], color=color, s=22, label=_wrap_scorer_label(label))
        # Above the AUC = 0 line and right of the 'completely wrong' note.
        ax.legend(loc='lower right', bbox_to_anchor=(1.0, 0.04), borderaxespad=0, frameon=False,
                  fontsize=_SI_LEGEND - 0.5, labelspacing=0.9, handletextpad=0.4)
    ax.grid(axis='y', ls=':', color='0.85', zorder=0)
    ax.spines[['top', 'right']].set_visible(False)
    return ax


def _roc_panel(ax, roc: pd.DataFrame, dataset: str, title: str, scorers: list, *, legend: bool,
               xlabel: bool, ylabel: bool, legend_fontsize: float = _SI_LEGEND - 0.5):
    for scorer, label, color in scorers:
        sub = roc[(roc['dataset'] == dataset) & (roc['scorer'] == scorer)]
        if sub.empty:
            log.warning('no ROC points for (%s, %s)', dataset, scorer)
            continue
        sub = sub.sort_values(['fpr', 'tpr'])
        if label == WEIGHTED_1D_LABEL:
            label = _wrap_scorer_label(label)
        ax.plot(sub['fpr'], sub['tpr'], color=color, lw=1.2, label=label)
    ax.plot([0, 1], [0, 1], '--', color='grey', lw=0.6, label='Random guess')
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1.045)
    ax.set_xticks([0, 0.5, 1])
    ax.set_yticks([0, 0.5, 1])
    ax.set_title(title, fontsize=_SI_LABEL - 0.5, loc='center')
    if legend:
        ax.legend(loc='lower right', frameon=False, fontsize=legend_fontsize, handlelength=1.4)
    if xlabel:
        ax.set_xlabel('False positive rate')
    if ylabel:
        ax.set_ylabel('True positive rate')
    ax.spines[['top', 'right']].set_visible(False)
    return ax


def _fig4_main_layout(gs) -> tuple:
    """The main-text Figure 4 arrangement on a 3 x 3 *gs*: AUC down column 0, ROC panels 3 x 2."""
    return gs[0:3, 0], [(gs[r, c], r == 2, c == 1) for r in range(3) for c in (1, 2)]


def _validation_block(viz, fig, auc_spec, roc_specs: list, *, auc: pd.DataFrame, roc: pd.DataFrame,
                      scorers: list, roc_legend_fontsize: float = _SI_LEGEND - 0.5,
                      auc_wide: bool = False) -> list:
    """Figure 4: the AUC dumbbell in *auc_spec* and one ROC panel per benchmark in *roc_specs*,
    a list of (subplotspec, xlabel, ylabel) in display order. Returns the axes in panel-letter
    order."""
    rows = _auc_rows(viz, auc, scorers)
    if len(roc_specs) != len(rows):
        raise ValueError(f'{len(rows)} benchmarks but {len(roc_specs)} ROC slots')
    ax_auc = fig.add_subplot(auc_spec)
    _auc_dumbbell(viz, ax_auc, rows, scorers, wide=auc_wide)
    axes = [ax_auc]
    for k, ((ds, title, _v, _n), (spec, xlabel, ylabel)) in enumerate(zip(rows, roc_specs)):
        ax = fig.add_subplot(spec)
        _roc_panel(ax, roc, ds, title, scorers, legend=(k == 0), xlabel=xlabel, ylabel=ylabel,
                   legend_fontsize=roc_legend_fontsize)
        axes.append(ax)
    for ds, title, vals, npos in rows:
        log.info('validation %s: %s', ds, ', '.join(f'{s}={vals[s]:.3f} (pos {npos[s]})' for s, _l, _c in scorers))
    return axes


def _scorers_main(viz) -> list:
    return [(SCORER_BUILTIN, 'Standard disruption index', viz.ALGORITHM2COLOR['nature2019']),
            (SCORER_1D, 'One-reference disruption index', viz.ALGORITHM2COLOR['algo1'])]


# ---- robustness check (a): reflen >= 10 ------------------------------------------------------

def robustness_check_a(viz, *, stat_folder: Path, validation_folder: Path, fig2_window: str,
                       reflen_min: int, out: Path):
    """Rows 1-2: Figure 1c, 2a, 2d / 3b, 3c, 5a on focal papers with reflen >= *reflen_min*;
    rows 3-5: Figure 4 from the Stage H2 run with the same floor."""
    auc, roc = _read_h2(viz, validation_folder, 'diInf')
    removed = None
    ledger = validation_folder / 'stageH2-sample-ledger.csv'
    if ledger.exists():
        led = pd.read_csv(ledger)
        hit = led[led['stage'].str.startswith('removed by reflen_lt_min')]
        removed = int(hit['n'].iloc[0]) if len(hit) else None
    if not removed:
        raise RuntimeError(f'{validation_folder}: its ledger removed no paper by reflen_lt_min; '
                           f'not a reflen >= {reflen_min} Stage H2 run')
    log.info('robustness (a): Stage H2 %s removed %s papers by reflen_lt_min', validation_folder.name, f'{removed:,}')

    fig = plt.figure(figsize=(NATURE_DOUBLE_IN, 10.4))
    outer = GridSpec(2, 1, figure=fig, height_ratios=[2.3, 3], hspace=0.22,
                     left=0.085, right=0.93, bottom=0.05, top=0.975)
    gs = outer[0].subgridspec(2, 3, wspace=0.5, hspace=0.5)
    bottom = outer[1].subgridspec(3, 3, width_ratios=[1.7, 1, 1], wspace=0.42, hspace=0.6)
    with reflen_floor(viz, reflen_min):
        ax_a = fig.add_subplot(gs[0, 0])
        ax_b = fig.add_subplot(gs[0, 1])
        ax_c = fig.add_subplot(gs[0, 2])
        ax_d = fig.add_subplot(gs[1, 0])
        ax_f = fig.add_subplot(gs[1, 2])
        _panel_di_teamsize(viz, ax_a, stat_folder=stat_folder, window='builtin')
        # On its own y range panel b has curves in every corner; panel c's upper right is empty.
        _panel_di_reflen(viz, ax_b, stat_folder=stat_folder, window=fig2_window, algorithm='nature2019',
                         legend=False, density_label=False, density_ticks=False)
        _panel_di_reflen(viz, ax_c, stat_folder=stat_folder, window='diInf', algorithm='shuffledDI',
                         legend=True)
        ax_b.set_title('Real citation network', fontsize=_SI_LABEL)
        ax_c.set_title('Randomized citation networks', fontsize=_SI_LABEL)
        # Each DI axis keeps its own autoscaled range: the two curves sit on different levels.
        _share_xlim(ax_b, ax_c)
        twin_b, twin_c = _density_twin(ax_b), _density_twin(ax_c)
        _share_ylim(twin_b, twin_c)
        _share_xlim(twin_b, twin_c)
        stats_inf = viz.load_all_algorithm_stats(stat_folder, ['nature2019'], window='diInf')
        _panel_nratio(viz, ax_d, stat_folder=stat_folder, all_stats=stats_inf)
        cov = viz.load_all_algorithm_stats(stat_folder, ['nature2019'], window=viz.COVARIATE_WINDOW)
        cov_df = viz._get_long_df(cov, 'nature2019')
        ax_e_hi, ax_e_lo = _panel_teamsize_reflen(viz, fig, gs[1, 1], cov_df=cov_df)
        ts_long = viz._teamsize_d_default_long(stat_folder, 'algo1')
        if ts_long is None:
            raise FileNotFoundError(f'no algo1 default-window table in {stat_folder}')
        _panel_1d_teamsize(viz, ax_f, long_df=ts_long, ylabel='One-reference\ndisruption index (1D)')
        n_focal = int(cov_df['count'].sum())
        log.info('robustness (a): reflen >= %d sample = %s focal papers', reflen_min, f'{n_focal:,}')
    auc_spec, roc_specs = _fig4_main_layout(bottom)
    val_axes = _validation_block(viz, fig, auc_spec, roc_specs, auc=auc, roc=roc, scorers=_scorers_main(viz))
    main_axes = [ax_a, ax_b, ax_c, ax_d, ax_e_hi, ax_f] + val_axes
    _finish_axes(fig, main_axes=[ax_a, ax_b, ax_c, ax_d, ax_f])
    ax_e_lo.tick_params(labelsize=_SI_TICK)
    viz._add_panel_labels(main_axes, x_offset=-0.26, fontsize=PANEL_LETTER)
    _shift_letter(val_axes[0], -0.16)        # the AUC column is 1.7x wider than the others
    viz.savefig(fig, filename=out, hide_top_spine=False, hide_right_spine=False, tight_layout=False)
    plt.close(fig)


# ---- robustness check (b): weighted 1D -------------------------------------------------------

def robustness_check_b(viz, *, merged_c_folder: Path, validation_folder: Path, linear_y: bool, out: Path):
    """3 x 3. Row 1: Figure 3d (null weighted 1D at fixed citation count) and Figure 4a over two
    cells; rows 2-3: the six Figure 4 ROC panels. Figure 4 with three scorers (DI, 1D, weighted 1D)."""
    auc, roc = _read_h2(viz, validation_folder, 'diInf')
    cv_l = pd.read_csv(_find_one(merged_c_folder, '*merged-groups-curves-vs-reflen.csv'),
                       dtype={'G': str, 'Lx': str})
    ycol = 'fine_fe' if linear_y else 'fine_fe_log'

    fig = plt.figure(figsize=(NATURE_DOUBLE_IN, 7.0))
    gs = GridSpec(3, 3, figure=fig, wspace=0.42, hspace=0.55,
                  left=0.085, right=0.975, bottom=0.065, top=0.965)
    ax_a = fig.add_subplot(gs[0, 0])
    _panel_null_reflen(viz, ax_a, curves=cv_l, source=NULL_1DWC_SOURCE, base_color=WEIGHTED_1D_COLOR,
                       ycol=ycol, ylabel='Weighted one-reference\ndisruption index', linear_y=linear_y)
    scorers = _scorers_main(viz) + [(SCORER_1DWC, WEIGHTED_1D_LABEL, WEIGHTED_1D_COLOR)]
    roc_specs = [(gs[1 + r, c], r == 1, c == 0) for r in range(2) for c in range(3)]
    # At the two-scorer size the three-entry ROC legend reaches the curves and the chance diagonal.
    val_axes = _validation_block(viz, fig, gs[0, 1:], roc_specs, auc=auc, roc=roc, scorers=scorers,
                                 roc_legend_fontsize=_SI_LEGEND - 1.0, auc_wide=True)
    _finish_axes(fig, main_axes=[ax_a])
    ax_a.tick_params(axis='x', labelsize=_SI_TICK - 1)
    viz._add_panel_labels([ax_a] + val_axes, x_offset=-0.26, fontsize=PANEL_LETTER)
    # The AUC panel spans two cells: keep its letter as far from the spine as on a one-cell panel.
    _shift_letter(val_axes[0], -0.26 * ax_a.get_position().width / val_axes[0].get_position().width)
    viz.savefig(fig, filename=out, hide_top_spine=False, hide_right_spine=False, tight_layout=False)
    plt.close(fig)


# ---- robustness check (c): citation windows --------------------------------------------------

def robustness_check_c123(viz, *, stat_folder: Path, out: Path):
    """3 rows (Figure 1c, 2a, 3b) x 5 columns (finite windows), each window on its own cohort."""
    n_w = len(FINITE_WINDOWS)
    fig = plt.figure(figsize=(NATURE_DOUBLE_IN, 6.3))
    gs = GridSpec(3, n_w, figure=fig, wspace=0.62, hspace=0.55,
                  left=0.075, right=0.935, bottom=0.07, top=0.92)
    axes_rows = [[], [], []]
    for j, window in enumerate(FINITE_WINDOWS):
        cap = _window_cap(viz, window)
        long_w = _window_long(viz, stat_folder, 'nature2019', window)
        log.info('robustness (c) %s: cohort pub_decade<=%s, n=%s', window, cap, f'{int(long_w["count"].sum()):,}')
        ax1 = fig.add_subplot(gs[0, j])
        _panel_di_teamsize(viz, ax1, stat_folder=stat_folder, window=window, zero_line=False)
        ax1.set_title(_window_title(viz, window), fontsize=_SI_LABEL - 0.5, pad=4)
        ax1.set_xticklabels([lbl if lbl in viz._COMBINED_WINDOWS_XSHOWN else '' for lbl in viz.TEAMSIZE_LABELS])
        ax2 = fig.add_subplot(gs[1, j])
        with _window_cache_override(viz, stat_folder, 'nature2019', window, long_w):
            _panel_di_reflen(viz, ax2, stat_folder=stat_folder, window=window, algorithm='nature2019',
                             legend=(j == 0), density_label=(j == n_w - 1), density_ticks=(j == n_w - 1))
        ax3 = fig.add_subplot(gs[2, j])
        _panel_nratio(viz, ax3, stat_folder=stat_folder,
                      all_stats=_stats_capped(viz, stat_folder, 'nature2019', window))
        for ax in (ax1, ax2, ax3):
            if j > 0:
                ax.set_ylabel('')
        axes_rows[0].append(ax1)
        axes_rows[1].append(ax2)
        axes_rows[2].append(ax3)
    main_axes = [ax for row in axes_rows for ax in row]
    _finish_axes(fig, main_axes=main_axes)
    for ax in axes_rows[1]:
        ax.tick_params(axis='x', labelsize=_SI_TICK - 1)
    viz._add_panel_labels(main_axes, x_offset=-0.30, y_offset=0.04, fontsize=PANEL_LETTER)
    viz.savefig(fig, filename=out, hide_top_spine=False, hide_right_spine=False, tight_layout=False)
    plt.close(fig)


def robustness_check_c4(viz, *, validation_base: Path, out: Path):
    """Figure 4a per citation window: one panel per benchmark, x = window, dumbbell between our
    DI (self-DI) and 1D at that window; the main-text SciSciNet DI is a hollow ring at the
    unrestricted window. Positives per window are printed under the axis."""
    rows_by_window = {}
    for window in ALL_WINDOWS:
        folder = _window_validation_folder(validation_base, window)
        auc, _roc = _read_h2(viz, folder, window)
        scorers = [(SCORER_SELF_DI, '', ''), (SCORER_1D, '', ''), (SCORER_BUILTIN, '', '')]
        rows_by_window[window] = {ds: (vals, npos) for ds, _t, vals, npos in _auc_rows(viz, auc, scorers)}
    order = _auc_rows(viz, _read_h2(viz, _window_validation_folder(validation_base, 'diInf'), 'diInf')[0],
                      [(SCORER_1D, '', '')])
    color_di = viz.ALGORITHM2COLOR['nature2019']
    color_1d = viz.ALGORITHM2COLOR['algo1']
    # Marker areas in pt^2. The SciSciNet DI usually lands on our DI at the unrestricted window,
    # so its ring is twice the dot's radius and stays visible around it.
    dot_s, ring_s, ring_lw = 18, 72, 0.8
    label_gap = 3.5 - np.sqrt(dot_s) / 2          # space between a dot's edge and its value
    fig, axes = plt.subplots(2, 3, figsize=(NATURE_DOUBLE_IN, 4.6))
    fig.subplots_adjust(left=0.07, right=0.985, bottom=0.14, top=0.93, wspace=0.32, hspace=0.62)
    x = np.arange(len(ALL_WINDOWS))
    for ax, (ds, title, _v, _n) in zip(axes.flat, order):
        for i, window in enumerate(ALL_WINDOWS):
            vals, npos = rows_by_window[window][ds]
            di, oned = vals[SCORER_SELF_DI], vals[SCORER_1D]
            builtin = vals[SCORER_BUILTIN] if window == 'diInf' else np.nan
            if np.isfinite(di) and np.isfinite(oned):
                ax.plot([i, i], [di, oned], color='0.75', lw=2.0, zorder=1, solid_capstyle='round')
                ax.scatter([i], [di], color=color_di, s=dot_s, zorder=3)
                ax.scatter([i], [oned], color=color_1d, s=dot_s, zorder=3)
                ax.annotate(f'{oned:.2f}', (i, oned), textcoords='offset points', xytext=(0, 3.5),
                            ha='center', va='bottom', color=color_1d, fontsize=_SI_LEGEND - 0.8, fontweight='bold')
                # Under the ring when there is one, so the ring does not cut the digits.
                if np.isfinite(builtin):
                    anchor = min(di, builtin)
                    drop = np.sqrt(ring_s) / 2 + ring_lw / 2 + label_gap
                else:
                    anchor, drop = di, 3.5
                ax.annotate(f'{di:.2f}', (i, anchor), textcoords='offset points', xytext=(0, -drop),
                            ha='center', va='top', color=color_di, fontsize=_SI_LEGEND - 0.8, fontweight='bold')
            else:
                ax.text(i, 0.5, 'n/a', ha='center', va='center', fontsize=_SI_LEGEND, color='0.5')
            if np.isfinite(builtin):
                ax.scatter([i], [builtin], facecolor='none', edgecolor=color_di, s=ring_s,
                           linewidth=ring_lw, zorder=4)
        ax.axhline(0.5, ls=':', color='0.6', lw=0.8, zorder=0)
        ax.set_xticks(list(x))
        # Second line: eligible positives of that window (the cohort shrinks with the window).
        ax.set_xticklabels([f'{w[2:] if w != "diInf" else "none"}\nn={rows_by_window[w][ds][1][SCORER_1D]}'
                            for w in ALL_WINDOWS], fontsize=_SI_TICK - 0.5, linespacing=1.1)
        ax.set_xlim(-0.5, len(ALL_WINDOWS) - 0.5)
        ax.set_ylim(-0.04, 1.08)
        ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
        ax.set_title(title, fontsize=_SI_LABEL - 0.5)
        ax.grid(axis='y', ls=':', color='0.85', zorder=0)
        ax.spines[['top', 'right']].set_visible(False)
    for ax in axes[1]:
        ax.set_xlabel('Citation window (years)')
    for ax in axes[:, 0]:
        ax.set_ylabel('Validation accuracy (AUC)')
    ax0 = axes.flat[0]
    ax0.scatter([], [], color=color_di, s=dot_s, label='Standard disruption index (our implementation)')
    ax0.scatter([], [], color=color_1d, s=dot_s, label='One-reference disruption index')
    ax0.scatter([], [], facecolor='none', edgecolor=color_di, s=ring_s, linewidth=ring_lw,
                label='Standard disruption index (SciSciNet, main text)')
    ax0.legend(loc='lower left', frameon=False, fontsize=_SI_LEGEND - 0.5, handletextpad=0.3,
               labelspacing=0.4, borderaxespad=0.2)
    _finish_axes(fig, main_axes=list(axes.flat))
    for ax in axes.flat:
        ax.tick_params(axis='x', labelsize=_SI_TICK - 0.5)
    viz._add_panel_labels(list(axes.flat), x_offset=-0.22, fontsize=PANEL_LETTER)
    viz.savefig(fig, filename=out, hide_top_spine=False, hide_right_spine=False, tight_layout=False)
    plt.close(fig)


_C5_BASE_MIN_FILL = 0.84        # visualize_teamsize_D_combined_windows: the line fills >= 84% of y


def _combined_windows_style_full_bars(viz, ax, ts, *, labelbottom: bool, linewidth: float,
                                      final_ylim: dict) -> None:
    """The base _combined_windows_style: the y range is every point and error bar plus 4%.

    Right after this call the base asserts that the line alone fills at least 84% of the y
    range. The sparse panels (the 1950s above all) have error bars too wide for that. Such a
    panel holds the line's own tight range while the base checks it, and its full range goes
    to *final_ylim*, which the caller applies before saving. The ticks are chosen for the full
    range, so the tick labels the base measures for its layout are the same in both ranges."""
    x = np.arange(len(viz.TEAMSIZE_LABELS))
    y = ts['mean_D'].to_numpy(dtype=float)
    count = ts['count'].to_numpy(dtype=float)
    std = ts['std_D'].to_numpy(dtype=float)
    with np.errstate(divide='ignore', invalid='ignore'):
        yerr = std / np.sqrt(count)
    yerr_plot = np.where(np.isfinite(yerr), yerr, 0.0)
    ax.errorbar(
        x, y, yerr=yerr_plot,
        color=viz.ALGORITHM2COLOR['algo1'], linewidth=linewidth, alpha=0.85,
        marker=viz.MARKERS['algo1'], markersize=viz._COMBINED_WINDOWS_MARKER,
        capsize=1.0, elinewidth=0.5,
    )
    ax.set_xlim(-0.6, len(x) - 0.4)
    labels = [lbl if lbl in viz._COMBINED_WINDOWS_XSHOWN else '' for lbl in viz.TEAMSIZE_LABELS]
    ax.set_xticks(x)
    ax.set_xticklabels(labels if labelbottom else [''] * len(x))
    ax.tick_params(axis='both', labelsize=viz._COMBINED_WINDOWS_TICK, length=2.0, width=0.5, pad=1)
    finite = np.isfinite(y)
    if not finite.any():
        raise RuntimeError('panel has no finite mean')
    base = y[finite]
    err = np.where(np.isfinite(yerr[finite]), yerr[finite], 0.0)
    y0, y1 = viz._combined_windows_tight_ylim(float(np.min(base - err)), float(np.max(base + err)))
    ticks = viz._combined_windows_three_ticks(y0, y1)
    ax.set_yticks(ticks)
    ax.yaxis.set_major_formatter(FormatStrFormatter(viz._combined_windows_ytick_format(float(ticks[1] - ticks[0]))))
    fill = float(base.max() - base.min()) / (y1 - y0)
    if fill < _C5_BASE_MIN_FILL:
        final_ylim[ax] = (y0, y1)
        ax.set_ylim(*viz._combined_windows_tight_ylim(float(base.min()), float(base.max())))
    else:
        ax.set_ylim(y0, y1)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    for spine in ax.spines.values():
        spine.set_linewidth(0.5)


def teamsize_D_combined_windows(viz, *, stat_folder: Path, algorithm: str, out: Path | None):
    """SI Figure teamsize-D-combined-windows (5 windows x 12 subsets), optionally renamed."""
    orig_savefig = viz.savefig
    orig_style = viz._combined_windows_style
    final_ylim = {}

    def savefig(fig, filename, *args, **kwargs):
        for ax, (y0, y1) in final_ylim.items():
            line_y = ax.get_lines()[0].get_ydata()
            line_y = line_y[np.isfinite(line_y)]
            ax.set_ylim(y0, y1)
            log.info('combined-windows: a panel widened to (%.4f, %.4f) to show every error bar; '
                     'the line fills %.2f of it', y0, y1, (line_y.max() - line_y.min()) / (y1 - y0))
        return orig_savefig(fig, out if out is not None else filename, *args, **kwargs)
    viz.savefig = savefig
    viz._combined_windows_style = lambda ax, ts, **kw: _combined_windows_style_full_bars(
        viz, ax, ts, final_ylim=final_ylim, **kw)
    try:
        viz.visualize_teamsize_D_combined_windows(stat_folder=stat_folder, algorithm=algorithm)
    finally:
        viz.savefig = orig_savefig
        viz._combined_windows_style = orig_style


# ---- SI figures ported from the 2026-08-15 base (reflen >= 1 sample) --------------------------

def si_distribution(viz, *, stat_folder: Path, all_stats, window: str, out: Path):
    """1 x 4: (a) team-size distribution, (b) reference-count density, (c) reference-count
    density by team size (the former diagnose-SI figure), (d) mean DI vs reference count by
    decade (the main-text Figure 1d score at *window*)."""
    fig, axes = plt.subplots(1, 4, figsize=(NATURE_DOUBLE_IN, 2.3))
    fig.subplots_adjust(left=0.075, right=0.99, bottom=0.17, top=0.9, wspace=0.5)
    ax_a, ax_b, ax_c, ax_d = axes.flat
    viz.visualize_teamsize_distribution(ax=ax_a, stat_folder=stat_folder, all_stats=all_stats)
    # Upright, so panel a's x label sits on the same line as the other three. A quarter page has
    # no room for ten labels (9 and 10+ touch), so it shows the c123 / c5 subset.
    ax_a.set_xticklabels([lbl if lbl in viz._COMBINED_WINDOWS_XSHOWN else '' for lbl in viz.TEAMSIZE_LABELS])
    viz._align_rightmost_xticklabels(ax_a, ha='center')
    viz.visualize_reflen_distribution(ax=ax_b, stat_folder=stat_folder, all_stats=all_stats,
                                      algorithms=['nature2019'])
    viz.visualize_reflen_distri_by_teamsize_original(ax=ax_c, stat_folder=stat_folder, all_stats=all_stats)
    _thin_lines(ax_c)
    # The small-team curves start high on the left; past 50 references every curve is below 0.02.
    _small_legend(ax_c, loc='upper right', ncols=2, handle_lw=_SI_LW)
    for line in (*ax_c.get_lines(), *ax_c.get_legend().legend_handles):
        line.set_alpha(0.8)
    viz.visualize_reflen_D_by_decade(ax=ax_d, algorithm='nature2019', stat_folder=stat_folder, window=window)
    _thin_lines(ax_d, lw=_SI_LW, ms=2.0)
    ax_d.set_ylabel('Standard disruption index')
    ax_d.axhline(0, color='grey', linewidth=0.5, linestyle=':')
    _small_legend(ax_d, loc='best', ncols=2, handle_lw=_SI_LW)
    _finish_axes(fig, main_axes=list(axes.flat))
    viz._add_panel_labels(list(axes.flat), x_offset=-0.3, fontsize=PANEL_LETTER)
    viz.savefig(fig, filename=out, hide_top_spine=False, hide_right_spine=False, tight_layout=False)
    plt.close(fig)


def _reflen_N_limits(viz, long_df) -> tuple[tuple, tuple]:
    """Decade-aligned (lo_ylim, hi_ylim) that contain N_F/N_B (low panel) and N_R (high)."""
    rl = viz.weighted_marginal(long_df, ['reflen_group']).reindex(viz.REFLEN_LABELS_FILTERED[:-1])
    low = rl[['mean_ita', 'mean_tau']].to_numpy(dtype=float).ravel()
    high = rl['mean_kappa'].to_numpy(dtype=float)
    low = low[np.isfinite(low) & (low > 0)]
    high = high[np.isfinite(high) & (high > 0)]
    lo = (10 ** np.floor(np.log10(low.min())), 10 ** np.ceil(np.log10(low.max())))
    hi = (10 ** np.floor(np.log10(high.min())), 10 ** np.ceil(np.log10(high.max()) + 0.3))
    if hi[0] <= lo[1]:         # the ranges meet: start the high panel just under its smallest value
        hi = (hi[0] * 2 if hi[0] * 2 <= high.min() else hi[0], hi[1])
    log.info('reflen-N limits: low panel %s, high panel %s', lo, hi)
    return lo, hi


def si_reflen_N(viz, *, stat_folder: Path, all_stats, out: Path):
    """(a) mean N_F, N_B, N_R vs reference count (broken y); (b) their shares on the real network;
    (c) the shares on the randomized networks."""
    long_df = viz._get_long_df(all_stats, 'nature2019')
    lo, hi = _reflen_N_limits(viz, long_df)
    fig, axes = plt.subplots(ncols=3, nrows=1, figsize=(NATURE_DOUBLE_IN, 2.5))
    fig.subplots_adjust(left=0.095, right=0.985, bottom=0.17, top=0.86, wspace=0.42)
    panel_a = viz.visualize_reflen_N(ax=axes[0], algorithm='nature2019', stat_folder=stat_folder,
                                     all_stats=all_stats, lo_ylim=lo, hi_ylim=hi)
    for ax in panel_a:
        ax.set_title('')
        _thin_lines(ax, lw=_SI_LW * 1.3)
    _center_pair_ylabel(*panel_a)
    _small_legend(panel_a[0], loc='upper left', handle_lw=_SI_LW * 1.3)
    viz.visualize_reflen_N_ratio(ax=axes[1], algorithm='nature2019', stat_folder=stat_folder,
                                 all_stats=all_stats)
    viz.visualize_reflen_N_ratio(ax=axes[2], algorithm='shuffledDI', stat_folder=stat_folder,
                                 all_stats=all_stats, dual_axis=False)
    for ax in (axes[1], axes[2]):
        _thin_lines(ax, lw=_SI_LW * 1.3)
        _small_legend(ax, loc='best', handle_lw=_SI_LW * 1.3)
        # The base pins the bottom at 0, where the near-zero curves merge with the x axis.
        # Autoscaling restores the usual margin below 0, as on the puzzle panels a and d.
        ax.autoscale(enable=True, axis='y')
        for twin in fig.axes:
            if twin is not ax and np.allclose(twin.get_position().bounds, ax.get_position().bounds):
                _thin_lines(twin, lw=_SI_LW * 1.3)
                twin.autoscale(enable=True, axis='y')
    axes[1].set_title('Real citation network', fontsize=_SI_LABEL)
    axes[2].set_title('Randomized citation networks', fontsize=_SI_LABEL)
    for ax in (axes[1], axes[2]):
        ax.ticklabel_format(axis='y', style='plain', useOffset=False)
        _tidy_yticks(ax)
    _finish_axes(fig, main_axes=[panel_a[0], axes[1], axes[2]])
    panel_a[1].spines['right'].set_visible(False)
    viz._add_panel_labels([panel_a[0], axes[1], axes[2]], x_offset=-0.22, fontsize=PANEL_LETTER)
    _shift_letter(panel_a[0], -0.30)         # clear of the two-panel y label
    viz.savefig(fig, filename=out, hide_top_spine=False, hide_right_spine=False, tight_layout=False)
    plt.close(fig)


# ---- SI threshold figure: uniform 1D vs team size under reflen >= 5 and >= 10 --------------

def si_teamsize_oneD(viz, *, stat_folder: Path, out: Path, floors=THRESHOLD_FLOORS) -> pd.DataFrame:
    """1 x len(floors): mean uniform 1D vs team size, no citation window, under each
    reference-count floor (the 2026-11-19 finalize figure oneD-teamsize-robustness).
    Returns the plotted curves (floor, teamsize, n, mean, se); also written as <out>.csv."""
    fig, axes = plt.subplots(1, len(floors), figsize=(NATURE_DOUBLE_IN, 2.6), squeeze=False)
    rows = []
    for ax, floor in zip(axes[0], floors):
        with reflen_floor(viz, floor):
            long_df = _window_long(viz, stat_folder, 'algo1', 'diInf')
            ts = _panel_1d_teamsize(viz, ax, long_df=long_df, ylabel='Average disruption (1D)')
        ax.set_xlabel('Team size')
        ax.text(0.04, 0.96, f'Reference count $\\geq$ {floor}', transform=ax.transAxes,
                fontsize=_SI_LABEL, fontweight='bold', va='top', ha='left')
        se = ts['std_D'] / np.sqrt(ts['count'])
        log.info('SI-teamsize-oneD reflen>=%d: n=%s, 1 author=%.4f, 10+=%.4f, monotone=%s',
                 floor, f"{int(ts['count'].sum()):,}", ts['mean_D'].iloc[0], ts['mean_D'].iloc[-1],
                 bool(np.all(np.diff(ts['mean_D'].to_numpy()) >= 0)))
        for label, r in ts.iterrows():
            rows.append({'reflen_min': floor, 'teamsize': label, 'n': int(r['count']),
                         'mean': r['mean_D'], 'se': se.loc[label]})
    _finish_axes(fig, main_axes=list(axes[0]))
    fig.subplots_adjust(left=0.09, right=0.98, bottom=0.17, top=0.96, wspace=0.3)
    viz.savefig(fig, out)
    plt.close(fig)
    curves = pd.DataFrame(rows)
    curves.to_csv(out.with_suffix('.csv'), index=False)
    return curves


# ---- SI tables: reflen-teamsize regression and the validation robustness rows ---------------
# Ported from project/writing/2026-11-19-finalize/2026-11-19-si-robustness.py
# (which mirrored project/writing/2026-08-27-pooled-decade-controlled-slope.py).

_REG_TEAMSIZE_LABELS = [str(i) for i in range(1, 10)] + ['10+']
_REG_TEAMSIZE_NUMERIC = list(range(1, 10)) + [10]
_SI_BENCHMARKS = [('turing_award', 'ACM A.M. Turing Award'), ('lasker', 'Lasker Awards'), ('nobel', 'Nobel Prize'),
                  ('aps_milestones', r'\textit{Physical Review} Milestones'),
                  ('science_breakthrough', r'\textit{Science} Breakthroughs of the Year'),
                  ('cs_test_of_time', 'Test of Time awards')]


def _t_sf(t: float, df: int) -> float:
    """Student-t upper tail via the regularized incomplete beta (no scipy dependency)."""
    import math

    def betacf(a, b, x, itmax=300, eps=3e-16):
        qab, qap, qam = a + b, a + 1.0, a - 1.0
        c, d = 1.0, 1.0 - qab * x / qap
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        h = d
        for m in range(1, itmax + 1):
            m2 = 2 * m
            for aa in (m * (b - m) * x / ((qam + m2) * (a + m2)),
                       -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))):
                d = 1.0 + aa * d
                d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
                c = 1.0 + aa / c
                c = c if abs(c) > 1e-300 else 1e-300
                h *= d * c
            if abs(d * c - 1.0) < eps:
                break
        return h

    def betainc(a, b, x):
        if x <= 0:
            return 0.0
        if x >= 1:
            return 1.0
        front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
                         + a * math.log(x) + b * math.log1p(-x))
        if x < (a + 1) / (a + b + 2):
            return front * betacf(a, b, x) / a
        return 1.0 - front * betacf(b, a, 1 - x) / b

    half = 0.5 * betainc(df / 2.0, 0.5, df / (df + t * t))
    return half if t > 0 else 1.0 - half


def _regression_cells(df: pd.DataFrame) -> dict:
    """{(decade_label, teamsize): [mean_reflen, n]}: pre-1950 pooled, then 1950s..2010s."""
    from collections import defaultdict
    acc = defaultdict(lambda: [0.0, 0.0])
    for dec, ts, m, c in zip(df['pub_decade'], df['teamsize_group'], df['mean_reflen'], df['count']):
        key = ('pre1950' if dec < 1950 else int(dec), ts)
        acc[key][0] += m * c
        acc[key][1] += c
    return {k: [v[0] / v[1], v[1]] for k, v in acc.items() if v[1] > 0}


def _fe_regression(cells: dict, weight) -> dict:
    """WLS of cell mean reference count on team size with decade fixed effects;
    weight(decade, n_cell) -> analytic weight."""
    import math
    from collections import defaultdict
    by_dec = defaultdict(list)
    for (dec, ts), (y, cnt) in cells.items():
        by_dec[dec].append((_REG_TEAMSIZE_NUMERIC[_REG_TEAMSIZE_LABELS.index(ts)], y, cnt))
    num = den = 0.0
    centered = {}
    for dec, rows in by_dec.items():
        w = [weight(dec, c) for _, _, c in rows]
        sw = sum(w)
        xbar = sum(wi * x for wi, (x, _, _) in zip(w, rows)) / sw
        ybar = sum(wi * y for wi, (_, y, _) in zip(w, rows)) / sw
        num += sum(wi * (x - xbar) * (y - ybar) for wi, (x, y, _) in zip(w, rows))
        den += sum(wi * (x - xbar) ** 2 for wi, (x, _, _) in zip(w, rows))
        centered[dec] = (w, rows, xbar, ybar)
    beta = num / den
    rss = sum(wi * ((y - ybar) - beta * (x - xbar)) ** 2
              for (w, rows, xbar, ybar) in centered.values() for wi, (x, y, _) in zip(w, rows))
    dof = len(cells) - (len(by_dec) + 1)
    se = math.sqrt((rss / dof) / den)
    t = beta / se
    return {'beta': beta, 'se': se, 't': t, 'p_two_sided': 2 * _t_sf(abs(t), dof),
            'n_cells': len(cells), 'df': dof}


def reflen_teamsize_regression(pooled_csv: Path, *, reflen_min: int, max_decade: int) -> dict:
    """Decade-FE regression of mean reference count on team size on the pooled (c >= 1) diInf
    1D table: pub_decade <= max_decade, reflen >= reflen_min, display bins 1..9, 10+."""
    from collections import defaultdict
    df = pd.read_csv(pooled_csv, dtype={'teamsize_group': str, 'reflen_group': str})
    df = df[(df['pub_decade'] <= max_decade) & (df['reflen_group'].map(bin_low) >= reflen_min)].copy()
    df['teamsize_group'] = np.where(df['teamsize_group'].map(bin_low) >= 10, '10+', df['teamsize_group'])
    cells = _regression_cells(df)
    n_by_dec = defaultdict(float)
    for (dec, _), (_, cnt) in cells.items():
        n_by_dec[dec] += cnt
    decades = sorted(n_by_dec, key=lambda d: -1 if d == 'pre1950' else d)
    balanced = all(sum(1 for (d, _) in cells if d == dec) == len(_REG_TEAMSIZE_LABELS) for dec in decades)
    out = {'table': pooled_csv.name, 'reflen_min': reflen_min, 'max_decade': max_decade,
           'papers': int(round(sum(n_by_dec.values()))), 'n_cells': len(cells),
           'decades': [str(d) for d in decades], 'balanced': balanced,
           'decade_size_weighted': _fe_regression(cells, lambda dec, cnt: n_by_dec[dec]),
           'paper_level': _fe_regression(cells, lambda dec, cnt: cnt),
           'cell_mean_reflen': {f'{dec}|{ts}': cells[(dec, ts)][0] for dec in decades for ts in _REG_TEAMSIZE_LABELS},
           'cell_n': {f'{dec}|{ts}': int(round(cells[(dec, ts)][1])) for dec in decades for ts in _REG_TEAMSIZE_LABELS}}
    dsw, pl = out['decade_size_weighted'], out['paper_level']
    log.info('regression %s reflen>=%d: papers=%s cells=%d balanced=%s | decade-size beta=%.4f se=%.4f '
             'p=%.2e | paper-level beta=%.4f se=%.4f p=%.2e', pooled_csv.name, reflen_min, f"{out['papers']:,}",
             len(cells), balanced, dsw['beta'], dsw['se'], dsw['p_two_sided'], pl['beta'], pl['se'], pl['p_two_sided'])
    return out


def regression_tex(res: dict) -> str:
    def fmt_p(p):
        if p >= 1e-3:
            return f'{p:.4f}'
        mant, exp = f'{p:.1e}'.split('e')
        return f'${mant}\\times10^{{{int(exp)}}}$'
    dsw, pl = res['decade_size_weighted'], res['paper_level']
    lines = ['%% regression table rows (reflen >= %d, pub_decade <= %ds, %s papers, %d cells, df = %d)' % (
        res['reflen_min'], res['max_decade'], f"{res['papers']:,}", res['n_cells'], dsw['df'])]
    lines.append(f"Decade-size weighted & {dsw['beta']:.4f} & {dsw['se']:.4f} & {fmt_p(dsw['p_two_sided'])} \\\\")
    lines.append(f"Paper-level unweighted & {pl['beta']:.4f} & {pl['se']:.4f} & {fmt_p(pl['p_two_sided'])} \\\\")
    lines.append('')
    dec_label = {'pre1950': 'Pre-1950'}
    lines.append('% mean reference count by decade and team size')
    for dec in res['decades']:
        vals = ' & '.join(f"{res['cell_mean_reflen'][f'{dec}|{ts}']:.3f}" for ts in _REG_TEAMSIZE_LABELS)
        lines.append(f"{dec_label.get(dec, dec + 's')} & {vals} \\\\")
    lines.append('')
    lines.append('% number of papers by decade and team size')
    for dec in res['decades']:
        vals = ' & '.join(f"{res['cell_n'][f'{dec}|{ts}']:,}".replace(',', '\\,') for ts in _REG_TEAMSIZE_LABELS)
        lines.append(f"{dec_label.get(dec, dec + 's')} & {vals} \\\\")
    return '\n'.join(lines) + '\n'


def _auc_by_dataset_scorer(viz, folder: Path) -> dict:
    """{(dataset, scorer): row} of the folder's stageH2-auc.csv at the unrestricted window."""
    auc, _roc = _read_h2(viz, folder, 'diInf')
    return {(r['dataset'], r['scorer']): r for _, r in auc.iterrows()}


def validation_robustness_tex(viz, validation_folder: Path, validation_reflen10_folder: Path) -> str:
    """Rows of the SI table (si:tab:validation-robustness of the submitted SI): benchmark, eligible positives and
    AUCs (DI, 1D, weighted 1D, reference count) on the main sample, then eligible positives and AUCs (DI, 1D) on the
    reflen >= 10 sample. This release adds the weighted-1D column, which the submitted table carries but the
    2026-11-10 formatter did not emit (release review, 2026-12-10)."""
    import statistics as st
    r1 = _auc_by_dataset_scorer(viz, validation_folder)
    r10 = _auc_by_dataset_scorer(viz, validation_reflen10_folder)
    lines = ['% columns: benchmark, eligible positives (reflen>=1), DI AUC, 1D AUC, weighted-1D AUC, reference-count AUC, '
             'eligible positives (reflen>=10), DI AUC, 1D AUC']
    cols = {k: [] for k in ('di', 'oned', 'onedwc', 'ref', 'di10', 'oned10')}
    for key, name in _SI_BENCHMARKS:
        a, b, c, d = r1[(key, SCORER_BUILTIN)], r1[(key, SCORER_1D)], r1[(key, SCORER_1DWC)], r1[(key, 'reference-count')]
        e, f = r10[(key, SCORER_BUILTIN)], r10[(key, SCORER_1D)]
        for k, v in zip(cols, (a['auc'], b['auc'], c['auc'], d['auc'], e['auc'], f['auc'])):
            cols[k].append(float(v))
        lines.append(f"{name} & {int(a['n_pos_eligible'])} & {a['auc']:.3f} & \\textbf{{{b['auc']:.3f}}} & {c['auc']:.3f} & "
                     f"{d['auc']:.3f} & {int(e['n_pos_eligible'])} & {e['auc']:.3f} & \\textbf{{{f['auc']:.3f}}} \\\\")
    n1 = sum(int(r1[(k, SCORER_1D)]['n_pos_eligible']) for k, _ in _SI_BENCHMARKS)
    n10 = sum(int(r10[(k, SCORER_1D)]['n_pos_eligible']) for k, _ in _SI_BENCHMARKS)
    lines.append(f"Macro-average & {n1} & {st.mean(cols['di']):.3f} & \\textbf{{{st.mean(cols['oned']):.3f}}} & "
                 f"{st.mean(cols['onedwc']):.3f} & {st.mean(cols['ref']):.3f} & {n10} & {st.mean(cols['di10']):.3f} & "
                 f"\\textbf{{{st.mean(cols['oned10']):.3f}}} \\\\")
    return '\n'.join(lines) + '\n'


def write_si_tables(viz, *, stat_folder: Path, validation_folder: Path, validation_reflen10_folder: Path,
                    reflen_min: int, out_dir: Path) -> list:
    """<out-dir>/<date>-si-reflen-teamsize-regression.{tex,json} and
    <out-dir>/<date>-si-validation-robustness.tex."""
    date = _today()
    written = []
    res = reflen_teamsize_regression(stat_folder / 'di-algo1-diInf-long.csv', reflen_min=reflen_min,
                                     max_decade=viz.SAMPLE_DECADE_MAX)
    reg_tex = out_dir / f'{date}-si-reflen-teamsize-regression.tex'
    reg_tex.write_text(regression_tex(res), encoding='utf-8')
    reg_tex.with_suffix('.json').write_text(json.dumps(res, indent=1), encoding='utf-8')
    written += [reg_tex, reg_tex.with_suffix('.json')]
    val_tex = out_dir / f'{date}-si-validation-robustness.tex'
    val_tex.write_text(validation_robustness_tex(viz, validation_folder, validation_reflen10_folder), encoding='utf-8')
    written.append(val_tex)
    for p in written:
        log.info('wrote %s', p)
    return written


def write_robustness_numbers(viz, *, stat_folder: Path, validation_folder: Path,
                             validation_reflen10_folder: Path, reflen_min: int,
                             threshold_curves: pd.DataFrame | None = None) -> list:
    """Macros for the SI robustness text: AUC ranges of the three checks, the reflen >= 10
    sample size, and (when the threshold figure was drawn) its end points."""
    lines = []
    auc_inf, _ = _read_h2(viz, validation_folder, 'diInf')
    auc_10, _ = _read_h2(viz, validation_reflen10_folder, 'diInf')
    for prefix, auc, scorer in (('ReflenTenDI', auc_10, SCORER_BUILTIN), ('ReflenTenOneD', auc_10, SCORER_1D),
                                ('WeightedOneD', auc_inf, SCORER_1DWC)):
        shown = viz._rounded_benchmark_aucs(auc, scorer)
        lines.append(viz._newcommand(f'{prefix}AucLow', f'{min(shown.values()):.2f}'))
        lines.append(viz._newcommand(f'{prefix}AucHigh', f'{max(shown.values()):.2f}'))
    with reflen_floor(viz, reflen_min):
        long_df = viz._load_window_long(stat_folder, 'nature2019', viz.COVARIATE_WINDOW)
        n_focal = int(long_df['count'].sum())
    lines.append(viz._newcommand('ReflenTenOAsize', f'{n_focal:,}'))
    lines.append(viz._newcommand('ReflenTenOAsizeM', f'{n_focal // 1_000_000}'))
    if threshold_curves is not None:
        words = {5: 'Five', 10: 'Ten'}
        for floor, cur in threshold_curves.groupby('reflen_min'):
            cur = cur.set_index('teamsize')
            name = words.get(int(floor), f'R{int(floor)}')
            lines.append(viz._newcommand(f'Reflen{name}OneDSingleAuthor', f"{cur.loc['1', 'mean']:.2f}"))
            lines.append(viz._newcommand(f'Reflen{name}OneDMaxAuthors', f"{cur.loc['10+', 'mean']:.2f}"))
            macro = f'Reflen{name}OAsizeM'
            if not any(f'\\{macro}}}' in line for line in lines):      # ReflenTenOAsizeM is set above
                lines.append(viz._newcommand(macro, f"{int(cur['n'].sum()) // 1_000_000}"))
    log.info('robustness macros: %s', '; '.join(lines))
    return lines


ALL_FIGURES = MAIN_FIGURES + SI_FIGURES + ROBUSTNESS_FIGURES


# =============================================================================
# main
# =============================================================================

def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--stat-folder', type=Path, default=DEFAULT_STAT_FOLDER,
                   help='Stage M five-level evaluation folder (default: 2026-10-30).')
    p.add_argument('--pooled-folder', type=Path, default=None,
                   help='Where the pooled four-level tables go (default: <stat-folder>-pooled-reflen<min>-c<min>).')
    p.add_argument('--rebuild-pooled', action='store_true', help='Re-pool even when the tables are up to date.')
    p.add_argument('--merged-c-folder', type=Path, default=DEFAULT_MERGED_C_FOLDER,
                   help='Folder with the merged-c curves CSVs of 2026-11-10 (Figure 3).')
    p.add_argument('--validation-folder', type=Path, default=DEFAULT_VALIDATION_FOLDER,
                   help='Stage H2 folder holding stageH2-auc.csv and stageH2-roc.csv.gz '
                        '(Figure 5, Figure 1 panel f, and the AUC macros). '
                        'Default: 2026-11-11-diInf, exact 1D with reflen >= 1.')
    p.add_argument('--validation-base', type=Path, default=DEFAULT_VALIDATION_BASE,
                   help='Folder holding one <date>-<window> Stage H2 folder per citation window '
                        '(robustness-check-c4). Default: the parent of --validation-folder.')
    p.add_argument('--validation-reflen10-folder', type=Path, default=DEFAULT_VALIDATION_REFLEN10_FOLDER,
                   help='Stage H2 diInf folder of the reflen >= 10 run (robustness-check-a, '
                        'ReflenTen*Auc macros).')
    p.add_argument('--robust-reflen-min', type=int, default=ROBUST_REFLEN_MIN,
                   help='Reference-count floor of robustness check (a).')
    p.add_argument('--reflen-min', type=int, default=1)
    p.add_argument('--c-min', type=int, default=1,
                   help='Lifetime-citer floor of the sample (citation_group floor at diInf and builtin only; '
                        'finite windows follow disrupt.yaml citation_within_window).')
    p.add_argument('--fig2-window', default='builtin', choices=['builtin', 'diInf'],
                   help="Score of Figure 2a: 'builtin' = SciSciNet transferred DI (as on the current "
                        "paper-fig2 c), 'diInf' = nature2019 on the OpenAlex network (same network as 2b).")
    p.add_argument('--fig2-yscale', default='linear', choices=['linear', 'symlog'])
    p.add_argument('--fig3-linear-y', action='store_true', help='Figure 3 on linear y (default: log y as v3).')
    p.add_argument('--out-dir', type=Path, default=DEFAULT_OUT_DIR)
    p.add_argument('--allow-existing-out-dir', action='store_true', help='write into a non-empty --out-dir (default: refuse)')
    p.add_argument('--only', default=None, help='Comma-separated subset of: ' + ', '.join(ALL_FIGURES))
    args = p.parse_args()
    _archive_run(sys.argv)

    figures = ALL_FIGURES if args.only is None else [f.strip() for f in args.only.split(',') if f.strip()]
    unknown = [f for f in figures if f not in ALL_FIGURES]
    if unknown:
        raise SystemExit(f'unknown figure(s): {unknown}; choose from {ALL_FIGURES}')

    pooled = args.pooled_folder or args.stat_folder.parent / (
        f'{args.stat_folder.name}-pooled-reflen{args.reflen_min}-c{args.c_min}')
    build_pooled_folder(args.stat_folder, pooled, c_min=args.c_min, rebuild=args.rebuild_pooled,
                        cfg=_load_disrupt_cfg())

    viz = _load_module('oa_viz', BASE_SCRIPT)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    if any(args.out_dir.iterdir()) and not args.allow_existing_out_dir:      # this release: never overwrite an earlier run's evidence
        raise SystemExit(f'{args.out_dir} is not empty; choose a new --out-dir or pass --allow-existing-out-dir')
    patch_base(viz, reflen_min=args.reflen_min, stat_folder=pooled, out_dir=args.out_dir,
               teamsize_cmap=plt.cm.viridis, validation_folder=args.validation_folder)
    validation_folder = args.validation_folder
    log.info('validation folder: %s', validation_folder)
    auc_csv = validation_folder / viz.VALIDATION_AUC_NAME
    date = _today()

    def out_name(name: str) -> Path:
        return args.out_dir / f'{date}-{name}.pdf'

    log.info('sample: reflen>=%d, lifetime c>=%d (no in-window floor), pub_year<=%d; stat_folder=%s; figures=%s',
             args.reflen_min, args.c_min, viz.SAMPLE_YEAR_MAX, pooled, figures)

    if 'figure1' in figures:
        f1 = _load_module('figure1_2026_09_24', FIGURE1_SCRIPT)
        f1.viz = viz                                   # the figure-1 script loaded its own copy; use the patched one
        figure1(viz, f1, stat_folder=pooled, auc_csv=auc_csv, out=out_name('figure1'))
    if 'main-puzzle' in figures:
        puzzle(viz, stat_folder=pooled, real_window=args.fig2_window, yscale=args.fig2_yscale,
               out=out_name('main-puzzle'))
    if 'main-diagnose-debias' in figures:
        diagnose_debias(viz, merged_c_folder=args.merged_c_folder, stat_folder=pooled,
                        linear_y=args.fig3_linear_y, out=out_name('main-diagnose-debias'))
    if 'main-validation' in figures:
        validation_combined(viz, validation_folder=validation_folder, out=out_name('main-validation'))
    if 'main-teamsize-D' in figures:
        teamsize_D_combined(viz, stat_folder=pooled, out=out_name('main-teamsize-D'))

    # SI figures (base modules on the reflen >= 1 sample).
    if any(f in figures for f in ('SI-distribution', 'SI-reflen-N')):
        si_stats = viz.load_all_algorithm_stats(pooled, ['nature2019', 'shuffledDI'], window=viz.COVARIATE_WINDOW)
    if 'SI-distribution' in figures:
        si_distribution(viz, stat_folder=pooled, all_stats=si_stats, window=args.fig2_window,
                        out=out_name('SI-distribution'))
    if 'SI-reflen-N' in figures:
        si_reflen_N(viz, stat_folder=pooled, all_stats=si_stats, out=out_name('SI-reflen-N'))
    threshold_curves = None
    if 'SI-teamsize-oneD' in figures:
        threshold_curves = si_teamsize_oneD(viz, stat_folder=pooled, out=out_name('SI-teamsize-oneD'))

    # Robustness checks.
    if 'SI-robustness-check-a' in figures:
        robustness_check_a(viz, stat_folder=pooled, validation_folder=args.validation_reflen10_folder,
                           fig2_window=args.fig2_window, reflen_min=args.robust_reflen_min,
                           out=out_name('SI-robustness-check-a'))
    if 'SI-robustness-check-a5' in figures:
        with reflen_floor(viz, args.robust_reflen_min):
            teamsize_D_combined(viz, stat_folder=pooled, out=out_name('SI-robustness-check-a5'))
    if 'SI-robustness-check-b' in figures:
        robustness_check_b(viz, merged_c_folder=args.merged_c_folder, validation_folder=validation_folder,
                           linear_y=args.fig3_linear_y, out=out_name('SI-robustness-check-b'))
    if 'SI-robustness-check-c123' in figures:
        robustness_check_c123(viz, stat_folder=pooled, out=out_name('SI-robustness-check-c123'))
    if 'SI-robustness-check-c4' in figures:
        robustness_check_c4(viz, validation_base=args.validation_base, out=out_name('SI-robustness-check-c4'))
    if 'SI-robustness-check-c5' in figures:
        teamsize_D_combined_windows(viz, stat_folder=pooled, algorithm='algo1',
                                    out=out_name('SI-robustness-check-c5'))

    extra = []
    try:
        extra = write_robustness_numbers(viz, stat_folder=pooled, validation_folder=validation_folder,
                                         validation_reflen10_folder=args.validation_reflen10_folder,
                                         reflen_min=args.robust_reflen_min, threshold_curves=threshold_curves)
        write_si_tables(viz, stat_folder=pooled, validation_folder=validation_folder,
                        validation_reflen10_folder=args.validation_reflen10_folder,
                        reflen_min=args.reflen_min, out_dir=args.out_dir)
    except FileNotFoundError as exc:
        log.warning('robustness macros / SI tables skipped: %s', exc)
    write_key_numbers(viz, stat_folder=pooled, validation_folder=validation_folder,
                      out_dir=args.out_dir, extra_lines=extra)
    return 0


if __name__ == '__main__':
    def _main_recorded():
        try:
            _EXIT_STATUS['code'] = main()
        except BaseException:
            _EXIT_STATUS['code'] = 1
            raise
        return _EXIT_STATUS['code']
    sys.exit(_archive.run(_main_recorded, _RUN_META))        # this release: exit code / SystemExit / exception recorded in the run metadata
