#!/usr/bin/env python3
"""Produce overview figure.
Author: Junming Huang

The network is turned 90 degrees clockwise so the citing papers form a row.
The title, the formula, and the letters inside the nodes stay upright.
Copied from 2026-09-24-figure1.py; that file is unchanged.

Manuscript Figure 1 on a 2x5 grid.

Column 0 is 3/4 of the row height, column 1 is 1/4, and columns 2-4 are
half the row height. a+b span columns 0-1, c is column 2, f is column 0,
and g spans columns 1-2. Axes variables match the panel letters.

  a  mean authors per Nobel-winning paper vs matched counterpart papers
  b  standard disruption index on the shared network
  c  SciSciNet built-in D vs team size
  d  mean reference count vs team size
  e  built-in D vs reference count
  f  built-in D vs reference-balanced D
  g  1D definition
  h  AUC on the six expert benchmarks
  i  1D vs team size
"""

from __future__ import annotations

import colorsys
import csv
import importlib.util
import logging
import subprocess
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1] / 'code'      # this release: <repo>/code (utils.py); ROOT below = data workspace
sys.path.insert(0, str(CODE))
from utils import VISUALIZATIONS_FOLDER, ROOT  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    'oa_viz', Path(__file__).resolve().parent / '2026-08-15-visualize-openalex.py',
)
viz = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(viz)

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.font_manager import FontProperties  # noqa: E402
from matplotlib.patches import Circle, FancyBboxPatch, Polygon, Rectangle  # noqa: E402
from matplotlib.ticker import ScalarFormatter  # noqa: E402
from matplotlib.text import OffsetFrom  # noqa: E402

logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
log = logging.getLogger('figure1')

plt.rcParams['pdf.fonttype'] = 42
plt.rcParams['ps.fonttype'] = 42
plt.rcParams['font.size'] = 7
plt.rcParams['axes.labelsize'] = 7
plt.rcParams['xtick.labelsize'] = 6.5
plt.rcParams['ytick.labelsize'] = 6.5

# Component colors are visualization.colors.components in disrupt.yaml (N_F, N_B, N_r).
NF = viz.COLORS['N_F']
NB = viz.COLORS['N_B']
NR = viz.COLORS['N_r']
GRAY_NODE, GRAY_EDGE, GRAY_TEXT = '#e0e0e0', '#c8c8c8', '#6a6a6a'


def _hex_hls(hex_color: str) -> tuple[float, float, float]:
    rgb = tuple(int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return colorsys.rgb_to_hls(*rgb)


def _hls_hex(hue: float, light: float, sat: float) -> str:
    rgb = colorsys.hls_to_rgb(hue, light, sat)
    return '#{:02x}{:02x}{:02x}'.format(*(round(channel * 255) for channel in rgb))


def _panel_a_colors() -> tuple[str, str]:
    """Gold and gray at the saturation and lightness of the component colors."""
    parsed = [_hex_hls(color) for color in (NF, NB, NR)]
    light = sum(item[1] for item in parsed) / len(parsed)
    sat = sum(item[2] for item in parsed) / len(parsed)
    return _hls_hex(42 / 360, light, sat), _hls_hex(0.0, light, 0.0)


_AWARD_GOLD, _COUNTERPART_GRAY = _panel_a_colors()
REF_ON, FOCAL = '#555555', '#2b2b2b'
INK = '#201e1d'

# Shared geometry, no R3 and no C6. Pitch matches the 2026-09-19 figure:
# R₁ sits near C₁, R₂ sits on F's row, C's are one pitch apart.
_LAYOUT = {
    'R₁': (0.00, 1.05),
    'R₂': (0.00, -1.05),
    'F': (2.35, 0.00),
    'C₁': (4.55, 2.10),
    'C₂': (4.55, 1.05),
    'C₃': (4.55, 0.00),
    'C₄': (4.55, -1.05),
    'C₅': (4.55, -2.10),
}
# Clockwise quarter-turn, then R and C reversed left to right, with the
# three rows packed on the vertical axis. R₁ is left of R₂; C₁ is left of C₅.
_Y_PACK = 0.60
_ROT_LAYOUT = {
    'R₁': (-1.05, 0.00),
    'R₂': (1.05, 0.00),
    'F': (0.00, -2.35 * _Y_PACK),
    'C₁': (-2.10, -4.55 * _Y_PACK),
    'C₂': (-1.05, -4.55 * _Y_PACK),
    'C₃': (0.00, -4.55 * _Y_PACK),
    'C₄': (1.05, -4.55 * _Y_PACK),
    'C₅': (2.10, -4.55 * _Y_PACK),
}
_ROT_X0, _ROT_X1 = -2.10, 2.10
_ROT_Y0, _ROT_Y1 = -4.55 * _Y_PACK, 0.0
_ROT_W = _ROT_X1 - _ROT_X0
_ROT_H = _ROT_Y1 - _ROT_Y0
_CITES = ('C₁', 'C₂', 'C₃', 'C₄', 'C₅')
# Where each citing paper sends an arrow. Arrow color follows that C.
_C_TARGETS = {
    'C₁': ('F', 'R₁'),
    'C₂': ('F', 'R₁'),
    'C₃': ('F', 'R₂'),
    'C₄': ('F',),
    'C₅': ('R₂',),
}


# Widths as a fraction of the row height: 3/4, 1/4, 1/2, 1/2, 1/2.
# Column 0 is 1.5 times a ratio-2 column, which is the cell f occupies.
_COL_RATIOS = (2.5, 1, 2, 2, 2)
_WSPACE, _HSPACE = 0.6, 0.25
_MARGINS = (0.05, 0.98, 0.10, 0.98)  # left, right, bottom, top

# Whole-panel boxes, each (left, bottom, width, height) as a fraction of its
# parent cell. a and b share the top-left cell. The two g diagrams share panel g.
# Raising `bottom` moves that block up; raising `height` makes it taller.
_POS_A = (-0.1, 0.5, 1.1, 0.5)
_POS_B = (-0.1, -0.1, 1.1, 0.5)
_POS_G_UPPER = (0.0, 0.45, 1.0, 0.5)
_POS_G_LOWER = (0.0, -0.1, 1.0, 0.5)

# Same arrow metrics for b and for both diagrams in g.
_NET_STYLE = dict(label=6.4, arrow_gap=0.8, arrow_lw=1.5, arrow_head=7.5, rotate_cw=True)
# Point size of every formula in b and g, including the 1D average line.
_FORMULA_SIZE = 7.0
# Left edge of every formula, as a fraction of that diagram's inset width.
# A larger _FORMULA_SIZE grows the formula to the right of this edge.
_FORMULA_LEFT = 0.62
_NODE_SHAPE = 1.5
# Labels, ticks, legends, and notes on c, d, e, f, h, and i. 1.0 keeps today's sizes.
_PLOT_FONT_SCALE = 1.5
# Panel letters.
_PANEL_LETTER_XOFFSETS = [('a', -35), ('b', -5), ('c', -55), ('d', -30), ('e', -60),
                          ('f', -33), ('g', -5), ('h', -50), ('i', -45)]

def _figure_size():
    """Page size where a ratio-2 column is half the row height, at the same
    width it had when the ratios were (2, 1, 2, 2, 2) on an 11.8 in page.

    Column 0 is then exactly 1.5 times that old column, which is panel f.
    """
    ratios = _COL_RATIOS
    wspace, hspace = _WSPACE, _HSPACE
    left, right, bottom, top = _MARGINS
    average = sum(ratios) / len(ratios)
    total = sum(ratios) + wspace * (len(ratios) - 1) * average
    old_average = 9 / 5
    old_total = 9 + wspace * 4 * old_average
    fig_w = 11.8 * total / old_total
    fig_h = (fig_w * (right - left) * 4 * (2 + hspace)
             / (total * (top - bottom)))
    return fig_w, fig_h


def _today() -> str:
    return subprocess.check_output(
        ['bash', '-lc', 'TZ=America/New_York date +%F'], text=True,
    ).strip()


# Panel letters. Titles that sit on the same row use _LETTER_DY and va='bottom'.
_LETTER_SIZE = 11
_LETTER_DY = 1


def _letter_center_dy(fig):
    """Point offset of the panel letter's vertical center, above the axes corner."""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    prop = FontProperties(size=_LETTER_SIZE, weight='bold')
    _w, height, descent = renderer.get_text_width_height_descent('b', prop, ismath=False)
    # va='bottom' puts the bottom of that box at _LETTER_DY.
    return _LETTER_DY + 0.5 * (height + descent) * 72.0 / fig.dpi


def _panel_letter(ax, letter, x=-11):
    """Letter above the axes' top-left corner.

    ``x`` is a point offset from that corner. Negative values move left of
    the spine. ``xycoords`` only places the anchor; the offset is in points
    (``textcoords='offset points'``), so it is not confined to the axes box.
    """
    ax.annotate(
        letter, xy=(0, 1), xycoords='axes fraction',
        xytext=(x, _LETTER_DY), textcoords='offset points',
        fontsize=_LETTER_SIZE, fontweight='bold', ha='left', va='bottom',
        annotation_clip=False, zorder=20,
    )


def _iso_limits(ax, width, height, *, y_down=False, x_align='left'):
    """Limits whose data units are square, without moving the axes box."""
    pos = ax.get_position()
    fig = ax.figure
    aw = pos.width * fig.get_figwidth()
    ah = pos.height * fig.get_figheight()
    scale = max(width / aw, height / ah)
    span_w, span_h = scale * aw, scale * ah
    extra_w, extra_h = span_w - width, span_h - height
    if x_align == 'center':
        pad = extra_w / 2
        ax.set_xlim(-pad, width + pad)
    else:
        ax.set_xlim(-extra_w * 0.04, width + extra_w * 0.96)
    if y_down:
        ax.set_ylim(height + extra_h * 0.55, -extra_h * 0.45)
    else:
        ax.set_ylim(-extra_h * 0.06, height + extra_h * 0.94)
    ax.set_axis_off()


def _person(ax, ox, oy, scale, color, clip_frac=None):
    def xy(px, py):
        return ox + px * scale, oy + py * scale

    head = Circle(xy(15, 8), 7 * scale, facecolor=color, edgecolor='none', lw=0)
    body = Polygon(
        [xy(*p) for p in ((15, 18), (26, 25.5), (26, 50), (4, 50), (4, 25.5))],
        closed=True, facecolor=color, edgecolor='none', lw=0,
    )
    ax.add_patch(head)
    ax.add_patch(body)
    if clip_frac is not None:
        x0, y0 = xy(30 * clip_frac, 0)
        ax.add_patch(Rectangle(
            (x0, y0), 30 * scale * (1 - clip_frac) + 0.6, 54 * scale,
            facecolor='white', edgecolor='none', lw=0, zorder=5,
        ))


def _nobel_teamsize_means() -> tuple[float, float]:
    """Nobel mean team size and the domain-by-decade matched corpus mean.

    Reads the latest summary in data-intermediate/nobel-teamsize/. Medians are
    not returned: on this sample they are the same for both groups.
    """
    folder = ROOT / 'data-intermediate' / 'nobel-teamsize'
    published = ROOT / 'data-publish' / 'data-stat' / 'award-teamsize-summary.csv'   # this release: the data-stat/ name
    if (ROOT / 'data-publish').is_dir():                      # a release workspace: the published file is required, no fallback
        if not published.is_file():
            raise FileNotFoundError(f'{published} is missing (download data-stat with code/download-data.py stat)')
        paths = [published]
    else:                                                     # the production tree (cluster): the newest award run, as before
        paths = sorted(folder.glob('*-award-teamsize-summary.csv'))
        if not paths:
            raise FileNotFoundError(f'no award-teamsize summary in {folder}')
    path = paths[-1]
    with path.open(newline='', encoding='utf-8') as handle:
        rows = {row['dataset']: row for row in csv.DictReader(handle)}
    nobel = float(rows['nobel']['mean_teamsize'])
    matched = float(rows['nobel']['corpus_mean_matched'])
    log.info('panel a from %s: Nobel mean %.2f, matched mean %.2f', path.name, nobel, matched)
    return nobel, matched


def _people_clips(mean: float) -> tuple[float, list[float | None]]:
    """Round to the printed mean, then one stick figure per whole author plus a fraction."""
    shown = round(float(mean), 2)
    full = int(shown)
    frac = round(shown - full, 2)
    clips: list[float | None] = [None] * full
    if frac > 0:
        clips.append(frac)
    return shown, clips


def _draw_a(ax):
    """Stick figures filling the cell width, in a band half a cell tall.

    The blank above the first title goes first. If the block still overflows,
    the gap above the counterpart title shrinks, and only then the people.
    Nobel figures are gold and the matched counterparts are gray. The count
    and the clipped last figure follow the printed mean.
    """
    pos = ax.get_position()
    fig = ax.figure
    aw = pos.width * fig.get_figwidth()
    ah = pos.height * fig.get_figheight()
    # Square units from the band height. 117 units is the budget the people
    # already fit, so a wider cell leaves empty space on the right.
    data_h = 117.0
    data_w = data_h * aw / max(ah, 1e-6)
    ax.set_xlim(0, data_w)
    ax.set_ylim(data_h, 0)
    ax.set_axis_off()

    def placed(person_s, mid_gap):
        # The Nobel title is drawn on the panel-letter row, above this axes,
        # so the people can use the band and still stop short of panel b.
        rule1 = 4.0
        people1 = rule1 + 2.5
        med1 = people1 + 50 * person_s + 6.0
        title2 = med1 + mid_gap
        rule2 = title2 + 6.0
        people2 = rule2 + 2.5
        med2 = people2 + 50 * person_s + 6.0
        return med2 + 2.0, (rule1, people1, med1, title2, rule2, people2, med2)

    person_s, mid_gap = 0.8235, 16.0
    used, ys = placed(person_s, mid_gap)
    if used > data_h:
        mid_gap = 12.0
        used, ys = placed(person_s, mid_gap)
    if used > data_h:
        lo, hi = 0.45, person_s
        for _ in range(14):
            mid = 0.5 * (lo + hi)
            used, ys = placed(mid, mid_gap)
            if used > data_h:
                hi = mid
            else:
                lo = mid
        person_s = lo
        _used, ys = placed(person_s, mid_gap)
    rule1, people1, med1, title2, rule2, people2, med2 = ys
    nobel_mean, matched_mean = _nobel_teamsize_means()
    nobel_shown, nobel_clips = _people_clips(nobel_mean)
    matched_shown, matched_clips = _people_clips(matched_mean)
    ax.figure.canvas.draw()
    ax.annotate(
        'Authors per Nobel-winning paper',
        xy=(0, 1), xycoords='axes fraction',
        xytext=(8.0 / _data_per_pt(ax), _LETTER_DY), textcoords='offset points',
        ha='left', va='bottom', fontsize=8, fontweight='bold', color=INK,
        annotation_clip=False, zorder=6,
    )
    ax.add_patch(Rectangle((8, rule1), 224, 0.9, facecolor=_AWARD_GOLD, alpha=0.85, lw=0))
    for i, clip in enumerate(nobel_clips):
        _person(ax, 8 + 34 * i * person_s, people1, person_s, _AWARD_GOLD, clip_frac=clip)
    ax.text(8, med1, f'Mean team size: {nobel_shown:.2f}', fontsize=6.5, color=INK, alpha=0.62,
            ha='left', va='center')
    ax.text(8, title2, 'Authors per counterpart paper', fontsize=8,
            fontweight='bold', color=INK, ha='left', va='center')
    ax.add_patch(Rectangle((8, rule2), 224, 0.9, facecolor=_COUNTERPART_GRAY, alpha=0.85, lw=0))
    for i, clip in enumerate(matched_clips):
        _person(ax, 8 + 34 * i * person_s, people2, person_s, _COUNTERPART_GRAY, clip_frac=clip)
    ax.text(8, med2, f'Mean team size: {matched_shown:.2f}', fontsize=6.5, color=INK, alpha=0.62,
            ha='left', va='center')


def _arrow(ax, p, q, color, lw=0.9, dashed=False, shrinkA=6.0, shrinkB=6.0, head=7.0):
    ax.annotate(
        '', xy=q, xytext=p,
        arrowprops=dict(
            arrowstyle='-|>', color=color, lw=lw,
            linestyle=(0, (1.5, 1.35)) if dashed else '-',
            mutation_scale=head, shrinkA=shrinkA, shrinkB=shrinkB,
        ),
        zorder=2 if dashed else 1,
    )


def _data_per_pt(ax):
    """Data units per typographic point, after limits are set."""
    p0 = ax.transData.transform((0.0, 0.0))
    p1 = ax.transData.transform((1.0, 0.0))
    pixels = abs(p1[0] - p0[0])
    return ax.figure.dpi / (72.0 * max(pixels, 1e-6))


def _text_pt(fig, s, size):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    prop = FontProperties(size=size, weight='bold')
    width, height, descent = renderer.get_text_width_height_descent(s, prop, ismath=False)
    scale = 72.0 / fig.dpi
    return width * scale, (height + descent) * scale


def _circ(ax, c, r, color, label, text_color='white', size=4.5, hollow=False):
    if hollow:
        ax.add_patch(Circle(
            c, r, facecolor='white', edgecolor=GRAY_EDGE,
            linestyle=(0, (1.5, 1.15)), linewidth=0.8, zorder=3,
        ))
    else:
        ax.add_patch(Circle(c, r, facecolor=color, edgecolor='none', lw=0, zorder=3))
    ax.text(*c, label, ha='center', va='center', color=text_color,
            fontsize=size, fontweight='bold', zorder=4)


def _box_node(ax, c, w, h, color, label, text_color='white', size=4.5, hollow=False):
    if hollow:
        face, edge, lw, ls = 'white', GRAY_EDGE, 0.8, (0, (1.5, 1.15))
    else:
        face, edge, lw, ls = color, 'none', 0, '-'
    ax.add_patch(FancyBboxPatch(
        (c[0] - w / 2, c[1] - h / 2), w, h,
        boxstyle='round,pad=0,rounding_size=0.06',
        facecolor=face, edgecolor=edge, linewidth=lw, linestyle=ls, zorder=3,
    ))
    ax.text(*c, label, ha='center', va='center', color=text_color,
            fontsize=size, fontweight='bold', zorder=4)


def _diamond(ax, c, r, label, size=4.5):
    cx, cy = c
    ax.add_patch(Polygon(
        [(cx, cy + r), (cx + r, cy), (cx, cy - r), (cx - r, cy)],
        closed=True, facecolor=FOCAL, edgecolor='none', lw=0, zorder=3,
    ))
    ax.text(cx, cy, label, ha='center', va='center', color='white',
            fontsize=size, fontweight='bold', zorder=4)


def _pt(ax, xy, dx, dy, text, color, size, ha='left', va='baseline'):
    ax.annotate(
        text, xy=xy, xytext=(dx, dy), textcoords='offset points',
        ha=ha, va=va, color=color, fontsize=size,
        annotation_clip=False, zorder=6,
    )


def _measure(fig, s, size):
    """Width, height above baseline, and descent of one mathtext atom, in points."""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    prop = FontProperties(size=size)
    width, height, descent = renderer.get_text_width_height_descent(s, prop, ismath=True)
    scale = 72.0 / fig.dpi
    return width * scale, height * scale, descent * scale


def _row_metrics(fig, atoms, size, gap):
    widths, heights, descents = [], [], []
    for expr, _color in atoms:
        width, height, descent = _measure(fig, expr, size)
        widths.append(width)
        heights.append(height)
        descents.append(descent)
    total = sum(widths) + gap * (len(atoms) - 1)
    return total, max(heights), max(descents), widths


def _place_row(ax, xy, x, dy, atoms, size, gap, widths):
    for (expr, color), width in zip(atoms, widths):
        _pt(ax, xy, x, dy, expr, color, size)
        x += width + gap
    return x


def _hbar(ax, xy, x0, x1, y):
    """Fraction bar in point offsets from a data anchor. annotate, so it does not autoscale."""
    origin = OffsetFrom(ax.transData, xy, unit='points')
    ax.annotate(
        '', xy=(x1, y), xytext=(x0, y),
        xycoords=origin, textcoords=origin,
        arrowprops=dict(arrowstyle='-', color=INK, lw=0.7, shrinkA=0, shrinkB=0),
        annotation_clip=False, zorder=6,
    )


def _n_term(sub, sup):
    if sup:
        return rf'$N_{{{sub}}}^{{{sup}}}$'
    return rf'$N_{{{sub}}}$'


def _colored_fraction(ax, xy, value, size, sup=None, head=r'$\mathrm{DI}$', align='center'):
    """Stacked fraction. Each N (with its own scripts) is one mathtext atom of one color.

    mathtext lays out that atom's superscript and subscript. Neighbours are placed
    from the measured width, so the scripts do not run into the next glyph.
    """
    num = [(_n_term('F', sup), NF), ('$-$', INK), (_n_term('B', sup), NB)]
    den = [
        (_n_term('F', sup), NF), ('$+$', INK),
        (_n_term('B', sup), NB), ('$+$', INK),
        (_n_term('R', sup), NR),
    ]
    gap = size * 0.06
    fig = ax.figure
    num_w, _num_h, num_d, num_ws = _row_metrics(fig, num, size, gap)
    den_w, den_h, _den_d, den_ws = _row_metrics(fig, den, size, gap)
    bar_w = max(num_w, den_w) + size * 0.12
    head_w, _hh, _hd = _measure(fig, head, size)
    eq_w, eq_h, eq_d = _measure(fig, '$=$', size)
    val = f'$={value}$'
    val_w, _vh, _vd = _measure(fig, val, size)
    axis = (eq_h - eq_d) / 2.0
    pad = size * 0.07
    total = head_w + gap + eq_w + gap + bar_w + gap + val_w
    x = 0.0 if align == 'left' else -total / 2
    _pt(ax, xy, x, 0, head, INK, size)
    x += head_w + gap
    _pt(ax, xy, x, 0, '$=$', INK, size)
    x += eq_w + gap
    _place_row(ax, xy, x + (bar_w - num_w) / 2, axis + pad + num_d, num, size, gap, num_ws)
    _place_row(ax, xy, x + (bar_w - den_w) / 2, axis - pad - den_h, den, size, gap, den_ws)
    _hbar(ax, xy, x, x + bar_w, axis)
    _pt(ax, xy, x + bar_w + gap, 0, val, INK, size)


def _draw_network(ax, ox, oy, scale, cite_colors, gray_refs, label=6.5,
                  arrow_gap=2.0, arrow_lw=0.8, arrow_head=7.0, y_scale=None,
                  rotate_cw=False):
    """One citation diagram.

    *cite_colors* is the color of C₁..C₅. None means that C is unused: gray
    node, and every arrow it sends is a gray dashed line. An arrow that lands
    on a reference in *gray_refs* is gray dashed too, even when that C is
    colored. Other arrows take the C's color. F→R is black when R is black,
    gray dashed when R is gray.
    Node boxes are twice the text-fitting size, so the glyph sits inside
    with a margin. *arrow_gap* is the point gap between the arrow and the node.
    """
    ax.figure.canvas.draw()
    dpt = _data_per_pt(ax)
    if y_scale is None:
        y_scale = scale

    def at(name):
        if rotate_cw:
            # Clockwise quarter-turn, then R and C reversed left-to-right.
            # The three rows are already packed on the vertical axis.
            x, y = _ROT_LAYOUT[name]
        else:
            x, y = _LAYOUT[name]
        return ox + x * scale, oy + y * y_scale

    def pt(length):
        return length * dpt

    # Rotated diagrams use a larger disk so the glyph still sits inside
    # after the rows are packed closer together.
    shape = _NODE_SHAPE if rotate_cw else 2.0
    rw, rh = _text_pt(ax.figure, 'R₁', label)
    box_w = pt((rw + 8.0) * shape)
    box_h = pt((rh + 6.0) * shape)
    cw, ch = _text_pt(ax.figure, 'C₁', label * 0.92)
    radius_pt = (0.62 * max(cw, ch) + 3.0) * shape
    radius = pt(radius_pt)
    fw, fh = _text_pt(ax.figure, 'F', label)
    diamond_pt = (0.85 * max(fw, fh) + 3.2) * shape
    diamond_r = pt(diamond_pt)
    box_half_pt = (rw + 8.0) * shape / 2.0

    def _reach(name):
        # Stop at the shape's edge. Diamonds and boxes are met side-on, inside
        # the vertex radius, so a smaller reach keeps the head next to the edge.
        if name in _CITES:
            return radius_pt + arrow_gap
        if name == 'F':
            return diamond_pt * 0.72 + arrow_gap
        return box_half_pt * 0.9 + arrow_gap

    cite_color = dict(zip(_CITES, cite_colors))
    for name, targets in _C_TARGETS.items():
        color = cite_color[name]
        for dst in targets:
            # A colored C still sends a gray dashed arrow into an unused reference.
            dashed = color is None or dst in gray_refs
            _arrow(ax, at(name), at(dst), GRAY_EDGE if dashed else color,
                   lw=arrow_lw * (0.85 if dashed else 1.0), dashed=dashed,
                   shrinkA=_reach(name), shrinkB=_reach(dst), head=arrow_head)
    for ref in ('R₁', 'R₂'):
        dashed = ref in gray_refs
        _arrow(ax, at('F'), at(ref), GRAY_EDGE if dashed else INK,
               lw=arrow_lw * (0.85 if dashed else 1.0), dashed=dashed,
               shrinkA=_reach('F'), shrinkB=_reach(ref), head=arrow_head)
    for name in ('R₁', 'R₂'):
        unused = name in gray_refs
        _box_node(
            ax, at(name), box_w, box_h,
            REF_ON, name,
            GRAY_TEXT if unused else 'white', size=label,
            hollow=unused,
        )
    _diamond(ax, at('F'), diamond_r, 'F', size=label)
    for name in _CITES:
        color = cite_color[name]
        unused = color is None
        _circ(
            ax, at(name), radius,
            color if color is not None else GRAY_EDGE, name,
            GRAY_TEXT if unused else 'white', size=label * 0.92,
            hollow=unused,
        )





def _node_overhang_pt(fig, label):
    """Point overhang of the outer nodes past the layout centres. Matches _draw_network."""
    shape = _NODE_SHAPE
    rw, rh = _text_pt(fig, 'R₁', label)
    cw, ch = _text_pt(fig, 'C₁', label * 0.92)
    radius = (0.62 * max(cw, ch) + 3.0) * shape
    box_half_w = (rw + 8.0) * shape / 2.0
    box_half_h = (rh + 6.0) * shape / 2.0
    return radius, box_half_w, box_half_h


def _paint_network(ax, left, bottom, scale, cite_colors, gray_refs, y_scale=None):
    """One clockwise-rotated network. (left, bottom) is the node-bbox corner.

    *scale* is the horizontal data-units per layout unit. *y_scale* packs the
    three rows. Returns the right edge and the vertical centre.
    """
    if y_scale is None:
        y_scale = scale
    ox = left - _ROT_X0 * scale
    oy = bottom - _ROT_Y0 * y_scale
    _draw_network(
        ax, ox, oy, scale, cite_colors, gray_refs, y_scale=y_scale, **_NET_STYLE,
    )
    return left + _ROT_W * scale, bottom + _ROT_H * y_scale / 2


def _place_network(ax, cite_colors, gray_refs):
    """Draw one network so its nodes touch the inset, stopping at the formula.

    The formula's left edge is `_FORMULA_LEFT` across this axes. Horizontal
    and vertical pitch stretch to fill the inset up to that edge. Node disks
    stay the point size set by `_NODE_SHAPE`.
    """
    x0, x1, y0, y1, dpt = _prepare_diagram(ax)
    radius_pt, box_half_w_pt, box_half_h_pt = _node_overhang_pt(
        ax.figure, _NET_STYLE['label'],
    )
    radius = radius_pt * dpt
    box_half_w = box_half_w_pt * dpt
    box_half_h = box_half_h_pt * dpt
    # One point inside the spines, and a few points of air before the formula.
    pad = 1.0 * dpt
    gap = 8.0 * dpt
    formula_x = x0 + _FORMULA_LEFT * (x1 - x0)
    span = formula_x - gap - (x0 + pad)
    # C₁ and C₅ are the usual left and right edges.
    x_scale = (span - 2.0 * radius) / _ROT_W
    left = x0 + pad + radius
    # R boxes sit 1.05 layout units in from those disks. If a box still
    # sticks out, the boxes become the left and right edges.
    if left + 1.05 * x_scale - box_half_w < x0 + pad:
        x_scale = (span - 2.0 * box_half_w) / 2.10
        left = x0 + pad + box_half_w - 1.05 * x_scale
    y_scale = ((y1 - pad) - (y0 + pad) - box_half_h - radius) / _ROT_H
    x_scale = max(x_scale, 1e-4)
    y_scale = max(y_scale, 1e-4)
    # `bottom` is the C-row centre. `left` is the C₁ centre, set above.
    bottom = y0 + pad + radius
    _right, cy = _paint_network(
        ax, left, bottom, x_scale, cite_colors, gray_refs, y_scale=y_scale,
    )
    return formula_x, cy, y0, y1, dpt


def _prepare_diagram(ax):
    """Square data units, white cover, and the point size of one data unit."""
    ax.set_facecolor('white')
    ax.patch.set_alpha(1)
    pos = ax.get_position()
    aw = pos.width * ax.figure.get_figwidth()
    ah = pos.height * ax.figure.get_figheight()
    height = 8.0
    width = height * aw / max(ah, 1e-6)
    _iso_limits(ax, width, height)
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    ax.add_patch(Rectangle(
        (x0, y0), x1 - x0, y1 - y0,
        facecolor='white', edgecolor='none', lw=0, zorder=0,
    ))
    ax.figure.canvas.draw()
    return x0, x1, y0, y1, _data_per_pt(ax)


def _draw_di_wide(ax):
    """Panel b. Same network as each 1D diagram; every C is used."""
    formula_x, cy, _y0, _y1, _dpt = _place_network(
        ax, cite_colors=(NB, NB, NB, NF, NR), gray_refs=set(),
    )
    ax.annotate(
        'Standard Disruption Index (DI)',
        xy=(0.5, 1), xycoords='axes fraction',
        xytext=(0, _letter_center_dy(ax.figure)), textcoords='offset points',
        ha='center', va='center', fontsize=7, fontweight='bold', color=INK,
        annotation_clip=False, zorder=6,
    )
    _colored_fraction(ax, (formula_x, cy - 4 * _dpt), '-0.4', size=_FORMULA_SIZE,
                      head=r'$\mathrm{DI}$', align='left')


def _draw_f(ax):
    """1D panel. Two networks of the same size as b, stacked, formulas on the right."""
    ax.set_axis_off()
    ax.annotate(
        'One-Reference Disruption Index (1D)',
        xy=(0.5, 1), xycoords='axes fraction',
        xytext=(0, _LETTER_DY), textcoords='offset points',
        ha='center', va='bottom', fontsize=8, fontweight='bold',
        color=INK, annotation_clip=False, zorder=6,
    )
    # Each diagram is 0.45 of the cell. The top tenth stays clear of the title.
    upper = ax.inset_axes(list(_POS_G_UPPER))
    lower = ax.inset_axes(list(_POS_G_LOWER))
    # Upper evaluates R₁: C = green, green, blue, blue, gray. R₂ is unused.
    formula_x, cy_hi, _y0, _y1, _dpt = _place_network(
        upper, cite_colors=(NB, NB, NF, NF, None), gray_refs={'R₂'},
    )
    # Lower evaluates R₂: C = blue, blue, green, blue, brown. R₁ is unused.
    formula_x_lo, cy_lo, y0, _y1b, dpt_lo = _place_network(
        lower, cite_colors=(NF, NF, NB, NF, NR), gray_refs={'R₁'},
    )
    _colored_fraction(
        upper, (formula_x, cy_hi), '0.0', size=_FORMULA_SIZE,
        sup='R_1', head=r'$\mathrm{1D}^{R_1}$', align='left',
    )
    _colored_fraction(
        lower, (formula_x_lo, cy_lo + 8 * dpt_lo), '0.4', size=_FORMULA_SIZE,
        sup='R_2', head=r'$\mathrm{1D}^{R_2}$', align='left',
    )
    _pt(lower, (formula_x_lo+0.8, y0 + 4 * dpt_lo), 0, 0,
        r'$\mathrm{1D}=(0+0.4)/2=0.2$', INK, _FORMULA_SIZE,
        ha='left', va='bottom')


def _tame_validation(ax):
    """validation-auc is written for a large square. On this cell the side notes
    and the long legend cover the dots, so drop the notes, shorten the legend,
    and turn the benchmark names upright under the spine."""
    ax.yaxis.label.set_fontsize(6)
    ax.tick_params(labelsize=6)
    legend = ax.get_legend()
    if legend is not None:
        for text in legend.get_texts():
            raw = text.get_text()
            text.set_text('Standard Disruption (DI)' if raw.lower().startswith('standard') else 'One-reference Disruption (1D)')
            text.set_fontsize(5)
        handles = list(getattr(legend, 'legend_handles', ()))
        labels = [t.get_text() for t in legend.get_texts()]
        legend.remove()
        legend = ax.legend(
            handles[::-1], labels[::-1], loc='lower left',
            bbox_to_anchor=(0.02, 0.02), frameon=False, fontsize=5,
            handletextpad=0.4,
        )
        for handle in getattr(legend, 'legend_handles', ()):
            if hasattr(handle, 'set_sizes'):
                handle.set_sizes([18])
    for text in ax.texts:
        raw = text.get_text()
        if raw in ('worse than\nchance', 'random\nguess', 'perfect\ndiscrimination'):
            text.set_visible(False)
            continue
        if '\n' in raw:
            text.set_fontsize(5.1)
            text.set_rotation(90)
            text.set_ha('center')
            text.set_va('top')
            # Rotation 90 turns each line's right edge into the top of the
            # label. Right-align the lines so those ends meet each other
            # (the "g" in Turing with the "d" in Award), not the x-axis.
            text.set_multialignment('right')
            text.xyann = (0, -6)
        elif hasattr(text, 'xyann'):
            text.set_fontsize(4.6)
            _dx, dy = text.xyann
            text.xyann = (0, 3.2 if dy > 0 else -3.6)
    ax.text(-0.4, 0.49, 'random\nguess', color='gray', fontsize=4, ha='left', va='top')
    for coll in ax.collections:
        sizes = coll.get_sizes()
        if len(sizes):
            coll.set_sizes([18] * len(sizes))


def _hairlines(ax, horizontal=(), vertical=()):
    """Grid lines at chosen data values, same weight as the plotters' ax.grid."""
    # Above the axes patch (zorder 1) and under the data lines (zorder 2).
    kw = dict(color='black', lw=0.4, alpha=0.25, zorder=1.5)
    for y in horizontal:
        ax.axhline(y, **kw)
    for x in vertical:
        ax.axvline(x, **kw)


def _rightmost_xticklabel(ax, format):
    """Style the rightmost x tick. Replaces the rotate and align helpers.

    ``rotate`` is the old rotate helper: 45 degrees, anchored on the right.
    ``margin`` anchors that label on the left so it grows into the margin.
    """
    labels = [label for label in ax.get_xticklabels() if label.get_text()]
    if not labels:
        return
    label = max(labels, key=lambda item: item.get_position()[0])
    if format == 'rotate':
        label.set_rotation(45)
        label.set_ha('right')
    elif format == 'margin':
        label.set_ha('left')
    else:
        raise ValueError(f"format must be 'rotate' or 'margin', got {format!r}")


def _sci_yaxis(ax, exponent):
    """Show y ticks as a mantissa. The printed number times 10^exponent is the data value.

    The factor is drawn once, above the spine: left spines on the left, right spines
    on the right.
    """
    fmt = ScalarFormatter(useMathText=True, useOffset=False)
    fmt.set_scientific(True)
    fmt.set_powerlimits((exponent, exponent))
    ax.yaxis.set_major_formatter(fmt)
    labels = [label for label in ax.get_yticklabels() if label.get_text()]
    offset = ax.yaxis.get_offset_text()
    if labels:
        offset.set_fontsize(labels[0].get_fontsize())
        offset.set_color(labels[0].get_color())
    if ax.yaxis.get_ticks_position() in ('right', 'default right'):
        ax.yaxis.set_offset_position('right')


def _quiet_labels(ax):
    ax.xaxis.label.set_fontsize(7)
    ax.yaxis.label.set_fontsize(6.5)
    ax.tick_params(labelsize=6.5)


def _scale_panel_fonts(ax, scale):
    """Multiply every text size already on *ax*. Panel letters are added later."""
    if scale == 1:
        return
    ax.xaxis.label.set_fontsize(ax.xaxis.label.get_fontsize() * scale)
    ax.yaxis.label.set_fontsize(ax.yaxis.label.get_fontsize() * scale)
    for label in (*ax.get_xticklabels(), *ax.get_yticklabels()):
        label.set_fontsize(label.get_fontsize() * scale)
    for text in ax.texts:
        text.set_fontsize(text.get_fontsize() * scale)
    legend = ax.get_legend()
    if legend is None:
        return
    for text in legend.get_texts():
        text.set_fontsize(text.get_fontsize() * scale)
    title = legend.get_title()
    if title is not None and title.get_text():
        title.set_fontsize(title.get_fontsize() * scale)


def main():
    stat_folder = viz.DEFAULT_STAT_FOLDER
    log.info('stat folder %s', stat_folder)
    stats_inf = viz.load_all_algorithm_stats(
        stat_folder, ['nature2019'], window=viz.COVARIATE_WINDOW)

    left, right, bottom, top = _MARGINS
    fig = plt.figure(figsize=_figure_size())
    gs = fig.add_gridspec(
        2, 5, width_ratios=list(_COL_RATIOS), wspace=_WSPACE, hspace=_HSPACE,
        left=left, right=right, bottom=bottom, top=top,
    )
    # Names match the panel letters. a+b share columns 0–1; f is column 0.
    ax_a = fig.add_subplot(gs[0, 0:2])
    ax_c = fig.add_subplot(gs[0, 2])
    ax_d = fig.add_subplot(gs[0, 3])
    ax_e = fig.add_subplot(gs[0, 4])
    ax_f = fig.add_subplot(gs[1, 0])
    ax_g = fig.add_subplot(gs[1, 1:3])
    ax_h = fig.add_subplot(gs[1, 3])
    ax_i = fig.add_subplot(gs[1, 4])

    # Each of a, b, and the two g diagrams fills its own _POS_* box.
    ax_a.set_axis_off()
    stick = ax_a.inset_axes(list(_POS_A))
    _draw_a(stick)
    ax_b = ax_a.inset_axes(list(_POS_B))
    _draw_di_wide(ax_b)
    ax_b.set_zorder(5)
    viz.visualize_teamsize_D_builtin(ax=ax_c, stat_folder=stat_folder)
    viz.visualize_teamsize_reflen(
        ax=ax_d, stat_folder=stat_folder, all_stats=stats_inf, algorithms=['nature2019'],
        ylim=(28, 42), yticks=[28, 30, 35, 40], yticklabels=['0', '30', '35', '40'], ybreak=(28.5,29.5)
        )
    viz.visualize_reflen_D(
        ax=ax_e, stat_folder=stat_folder, window='builtin', algorithms=['nature2019'])

    before = set(fig.axes)
    viz.visualize_teamsize_D_builtin_vs_diInf(ax=ax_f, stat_folder=stat_folder)
    twin = next(iter(set(fig.axes) - before))
    for spine_ax in (ax_f, twin):
        spine_ax.spines['top'].set_visible(False)
    twin.yaxis.label.set_fontsize(5.5)
    ax_f.yaxis.label.set_fontsize(5.5)

    _draw_f(ax_g)
    if viz.visualize_validation_auc(ax=ax_h) is None:
        raise RuntimeError('validation-auc panel produced no axes')
    _tame_validation(ax_h)
    viz.visualize_teamsize_1D(ax=ax_i, stat_folder=stat_folder)

    for ax in (ax_c, ax_d, ax_e, ax_i):
        ax.spines[['top', 'right']].set_visible(False)
        _quiet_labels(ax)
    _quiet_labels(ax_f)
    _quiet_labels(ax_h)
    for ax in (ax_c, ax_d, ax_e, ax_f, twin, ax_h, ax_i):
        _scale_panel_fonts(ax, _PLOT_FONT_SCALE)

    for line in list(ax_c.lines):
        yd = line.get_ydata()
        marker = line.get_marker()
        if (len(yd) == 2 and abs(float(yd[0])) < 1e-12 and abs(float(yd[1])) < 1e-12
                and marker in (None, 'None', 'none', '')):
            line.remove()
    _hairlines(ax_e, horizontal=(0.0, 0.004, 0.008), vertical=(10, 100))
    _hairlines(ax_i, horizontal=(0.19, 0.22, 0.25), vertical=range(10))
    for ax in (ax_c, ax_d, ax_f, ax_i):
        _rightmost_xticklabel(ax, 'margin')

    ax_c.yaxis.label.set_text('Standard Disruption Index')
    ax_e.yaxis.label.set_text('Standard Disruption Index')
    ax_f.yaxis.label.set_text('Standard Disruption Index')
    ax_i.yaxis.label.set_text('One-Reference Disruption Index (1D)')
    twin.spines['left'].set_visible(False)
    twin.spines['top'].set_visible(False)
    purple = viz.BUILTIN_REFLEN_D_COLOR
    ax_f.spines['left'].set_color(purple)
    ax_f.spines['left'].set_linewidth(0.8)
    ax_f.tick_params(axis='y', colors=purple, labelcolor=purple)
    ax_f.yaxis.label.set_color(purple)
    ax_h.yaxis.label.set_text('Validation accuracy\n(area under the ROC curve)')

    for ax in (ax_c, ax_e, ax_f):
        _sci_yaxis(ax, -3)
    _sci_yaxis(twin, -2)
    _sci_yaxis(ax_i, -1)

    # x is points from the axes' top-left corner. More negative moves further left
    for ax, (letter, x) in zip([ax_a, ax_b, ax_c, ax_d, ax_e, ax_f, ax_g, ax_h, ax_i], _PANEL_LETTER_XOFFSETS):
        _panel_letter(ax, letter, x)

    out = VISUALIZATIONS_FOLDER / f'{_today()}-figure1.pdf'
    fig.savefig(out)
    plt.close(fig)
    log.info('wrote %s', out)
    return out


if __name__ == '__main__':
    main()
