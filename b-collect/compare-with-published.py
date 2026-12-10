#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compare regenerated statistical tables (run-stage-b.sh outputs) with the published data-stat/ folder, cell by cell.

Pairs are matched by the published name; the regenerated side is read from the run named by --date:
    di-<source>-<window>[-replica-<r>]-long.csv.gz   <- <ROOT>/data-intermediate/evaluation/<date>/
    merged-groups-*.csv, cohort-check.csv, extra-slopes.csv   <- .../evaluation/<date>-merged-c-groups-reflen1-v5/
    window-<W>/stageH2-*.csv(.gz)                            <- .../validation/<date>-exact1D/<date>-di<W>/
    window-unrestricted-ref10/stageH2-*.csv(.gz)             <- .../validation/<date>-exact1D-reflen10/<date>-diInf/
    award-teamsize-*.csv                                     <- .../nobel-teamsize/<date>-award-teamsize-*.csv
Rows are aligned on the table's key columns (not by position). Count columns (count, n_seeds, n_*) must agree exactly,
except the fractional per-cell counts of the pooled null tables (means over ten replicas), which must agree to 1e-7;
other numeric cells to a relative 1e-9; text cells exactly.

Declared exceptions (named in the report, never silent):
  * di-1Dwc-<finite window>-long.csv.gz: the citation-weighted 1D at finite windows is not published in data-raw/ and is not
    used in the paper; these tables are skipped.
  * window-<finite>/stageH2-*: rows/columns of scorer 1Dwc are dropped before comparing (same reason).
  * di-nature2019-builtin-long.csv.gz: mean_D_percentile / std_D_percentile are dropped; the production percentile reference
    set included SciSciNet-matched papers outside the published population (teamsize > 0 and reflen > 0).
  * award-teamsize-summary.csv n_in_corpus and award-teamsize-papers.csv in_corpus (+ metadata of ineligible rows): the
    production corpus membership was taken from the complete paper-meta, which data-raw/ does not carry for ineligible rows.
A table required by the manuscript that was not regenerated FAILS the comparison (exit 1) unless --allow-missing is
given (a declared smoke test); zero comparable pairs is a failure.

    python3 compare-with-published.py --date 2026-12-10            # the <date> of the run-stage-b.sh run (printed at its end)
    python3 compare-with-published.py --date 2026-12-10 --only stageM,mergedc --allow-missing
"""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'code'))
import archive  # noqa: E402
RUN = archive.start('compare-with-published')
from utils import ROOT  # noqa: E402

WINDOWS = {'window-2y': 'di2', 'window-5y': 'di5', 'window-10y': 'di10', 'window-20y': 'di20', 'window-30y': 'di30', 'window-unrestricted': 'diInf'}
MERGED = ['merged-groups-curves-vs-reflen', 'merged-groups-curves-vs-teamsize', 'merged-groups-slopes', 'merged-groups-definition', 'cohort-check', 'extra-slopes']
COUNT_COLS = {'count', 'n_seeds', 'n', 'n_pos', 'n_pos_eligible', 'n_pos_in_benchmark', 'n_pos_dropped', 'n_neg', 'n_ground_truth',
              'n_in_corpus', 'n_eligible', 'n_eligible_pre1950', 'n_eligible_without_corpus_cell', 'papers', 'papers_reflen_1_4',
              'papers_reflen_51_63', 'papers_reflen_64plus', 'n_focal'}
FRACTIONAL_OK = {'count', 'n', 'papers', 'papers_reflen_1_4', 'papers_reflen_51_63', 'papers_reflen_64plus'}   # replica means


def keys_for(name: str):
    if name.endswith('-long.csv.gz'):
        return ['domain', 'pub_decade', 'teamsize_group', 'reflen_group', 'citation_group']
    table = {'stageH2-auc.csv': ['window', 'dataset', 'scorer'], 'stageH2-roc.csv.gz': ['window', 'dataset', 'scorer', 'fpr', 'tpr'],
             'stageH2-sample-ledger.csv': ['window', 'stage'], 'award-teamsize-papers.csv': ['dataset', 'paper_id'],
             'award-teamsize-by-group.csv': ['dataset', 'domain', 'pub_decade'], 'award-teamsize-summary.csv': ['dataset'],
             'merged-groups-curves-vs-reflen.csv': ['source', 'G', 'Lx'], 'merged-groups-curves-vs-teamsize.csv': ['source', 'G', 'T'],
             'merged-groups-slopes.csv': ['source', 'axis', 'G'], 'extra-slopes.csv': ['source', 'axis', 'estimator'],
             'merged-groups-definition.csv': ['G'], 'cohort-check.csv': ['source']}
    if name in table:
        return table[name]
    return ['paper_id'] if name.startswith('stageH2-positives-') else None


def compare(new_path: Path, pub_path: Path, rel: str, exceptions: list) -> str:
    import numpy as np
    import pandas as pd
    if not new_path.exists():
        return 'MISSING (not regenerated)'
    a = pd.read_csv(new_path, dtype=str, keep_default_na=False)
    b = pd.read_csv(pub_path, dtype=str, keep_default_na=False)
    name = pub_path.name
    finite = rel.startswith('window-') and 'unrestricted' not in rel
    if finite and 'scorer' in a.columns:
        a, b = a[a['scorer'] != '1Dwc'], b[b['scorer'] != '1Dwc']
        exceptions.append(f'{rel}: rows scorer=1Dwc dropped (finite-window weighted 1D not published)')
    if finite and '1Dwc' in b.columns:
        a, b = a.drop(columns=['1Dwc'], errors='ignore'), b.drop(columns=['1Dwc'])
        exceptions.append(f'{rel}: column 1Dwc dropped (finite-window weighted 1D not published)')
    if name == 'di-nature2019-builtin-long.csv.gz':
        cols = ['mean_D_percentile', 'std_D_percentile']
        a, b = a.drop(columns=cols, errors='ignore'), b.drop(columns=cols, errors='ignore')
        exceptions.append(f'{rel}: {cols} dropped (percentile reference set of the prefilter universe)')
    if name == 'award-teamsize-summary.csv':
        a, b = a.drop(columns=['n_in_corpus'], errors='ignore'), b.drop(columns=['n_in_corpus'], errors='ignore')
        exceptions.append(f'{rel}: n_in_corpus dropped (prefilter corpus membership)')
    if name == 'award-teamsize-papers.csv':
        a, b = a.drop(columns=['in_corpus'], errors='ignore'), b.drop(columns=['in_corpus'], errors='ignore')
        for frame in (a, b):
            if 'eligible' in frame.columns:
                mask = frame['eligible'].str.lower() != 'true'
                for c in ['domain', 'pub_year', 'pub_decade', 'teamsize', 'reflen']:
                    if c in frame.columns:
                        frame.loc[mask, c] = ''
        exceptions.append(f'{rel}: in_corpus and the metadata of ineligible rows dropped (prefilter universe)')
    if list(a.columns) != list(b.columns):
        return f'COLUMNS differ: {sorted(set(a.columns) ^ set(b.columns))[:6]}'
    keys = keys_for(name)
    if keys is None:
        return 'NO KEY DECLARED for this table name'
    if len(a) != len(b):
        return f'ROWS differ: {len(a)} vs {len(b)}'
    a = a.sort_values(keys).reset_index(drop=True)
    b = b.sort_values(keys).reset_index(drop=True)
    if not (a[keys].to_numpy() == b[keys].to_numpy()).all():
        return 'KEYS differ (row sets are not the same)'
    bad = []
    for c in a.columns:
        if c in keys:
            continue
        x, y = pd.to_numeric(a[c], errors='coerce'), pd.to_numeric(b[c], errors='coerce')
        numeric = (x.notna() | (a[c] == '')).all() and (y.notna() | (b[c] == '')).all() and x.notna().any()
        if numeric:
            xv, yv = x.fillna(-1e300).to_numpy(float), y.fillna(-1e300).to_numpy(float)
            if c in COUNT_COLS or c.startswith('n_'):
                fractional = c in FRACTIONAL_OK and (np.any(np.mod(xv[xv > -1e299], 1) != 0) or np.any(np.mod(yv[yv > -1e299], 1) != 0))
                ok = np.isclose(xv, yv, rtol=0, atol=1e-7) if fractional else (xv == yv)
            else:
                ok = np.isclose(xv, yv, rtol=1e-9, atol=1e-12)
            if not ok.all():
                bad.append(f'{c}({int((~ok).sum())})')
        elif not (a[c].to_numpy() == b[c].to_numpy()).all():
            bad.append(f'{c}(text)')
    return 'identical' if not bad else 'DIFFERENT in ' + ', '.join(bad)


def resolve(exact: Path, folder: Path, pattern: str, notes: list) -> Path:
    """The dated file of this run, or, when a run crossed midnight (the production programs stamp their own date), the
    newest file matching the pattern in that run's folder. Reported in the notes."""
    if exact.exists():
        return exact
    cands = sorted(folder.glob(pattern)) if folder.is_dir() else []
    if cands:
        notes.append(f'{exact.name} absent; compared the newest {cands[-1].name}')
        return cands[-1]
    return exact


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--date', required=True, help='run date used by run-stage-b.sh (names the regenerated folders)')
    ap.add_argument('--published', type=Path, default=ROOT / 'data-publish' / 'data-stat')
    ap.add_argument('--only', default='stageM,mergedc,stageH2,award')
    ap.add_argument('--allow-missing', action='store_true', help='declared smoke test: a table that was not regenerated is reported, not a failure')
    args = ap.parse_args()
    I, P, d = ROOT / 'data-intermediate', args.published, args.date
    if not P.is_dir():
        print(f'FAIL: published data-stat not found: {P}'); archive.finish(RUN, 'exit 1'); return 1
    pairs, exceptions, notes = [], [], []
    if 'stageM' in args.only:
        for pub in sorted(P.glob('di-*-long.csv.gz')):
            if pub.name.startswith('di-1Dwc-') and '-diInf-' not in pub.name:
                exceptions.append(f'{pub.name}: skipped entirely (finite-window weighted 1D not published)'); continue
            pairs.append((I / 'evaluation' / d / pub.name, pub, pub.name))
    if 'mergedc' in args.only:
        folder = I / 'evaluation' / f'{d}-merged-c-groups-reflen1-v5'
        for name in MERGED:
            pairs.append((resolve(folder / f'{d}-{name}.csv', folder, f'*-{name}.csv', notes), P / f'{name}.csv', f'{name}.csv'))
    if 'stageH2' in args.only:
        for folder, w in WINDOWS.items():
            for pub in sorted((P / folder).glob('stageH2-*')):
                pairs.append((I / 'validation' / f'{d}-exact1D' / f'{d}-{w}' / pub.name, pub, f'{folder}/{pub.name}'))
        for pub in sorted((P / 'window-unrestricted-ref10').glob('stageH2-*')):
            pairs.append((I / 'validation' / f'{d}-exact1D-reflen10' / f'{d}-diInf' / pub.name, pub, f'window-unrestricted-ref10/{pub.name}'))
    if 'award' in args.only:
        for pub in sorted(P.glob('award-teamsize-*.csv')):
            pairs.append((resolve(I / 'nobel-teamsize' / f'{d}-{pub.name}', I / 'nobel-teamsize', f'*-{pub.name}', notes), pub, pub.name))
    if not pairs:
        print('FAIL: no published table selected for comparison'); archive.finish(RUN, 'exit 1'); return 1
    counts = {'identical': 0, 'different': 0, 'missing': 0}
    for new, pub, rel in pairs:
        verdict = compare(new, pub, rel, exceptions)
        key = 'identical' if verdict == 'identical' else 'missing' if verdict.startswith('MISSING') else 'different'
        counts[key] += 1
        print(f'{rel:62s} {verdict}')
    for line in notes:
        print('note:', line)
    print('\ndeclared exceptions:')
    for e in sorted(set(exceptions)):
        print('  ', e)
    print(f'\n{len(pairs)} published tables: {counts["identical"]} identical, {counts["different"]} different, {counts["missing"]} not regenerated')
    RUN['outputs'] = {'pairs': len(pairs), **counts, 'exceptions': sorted(set(exceptions)), 'notes': notes}
    if counts['missing'] and not args.allow_missing:
        print('FAIL: tables required by the manuscript were not regenerated (pass --allow-missing only for a declared smoke test)')
        return 1
    rc = 0 if counts['different'] == 0 else 1
    return rc


if __name__ == '__main__':
    sys.exit(archive.run(main))
