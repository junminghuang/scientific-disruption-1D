#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 2026-09-14-test-streaming-auc.py
"""Correctness test for the streaming exact-AUC scheme used by Stage H2.

Stage H2 computes AUC and the ROC without holding the corpus in memory, by binary-searching every
negative against the sorted positive scores. That buys a ~50-million-row saving per metric and
costs index arithmetic that is easy to get wrong in exactly the ways that do not announce
themselves: an off-by-one in the suffix sum shifts the ROC by one vertex, and mishandled ties bias
the AUC by a few thousandths — enough to move a reported 0.87 without ever looking wrong.

This test reimplements the scheme in pure Python, one-for-one with the numpy version

    np.searchsorted(pos, v, 'right')  <->  bisect_right(pos, v)
    np.searchsorted(pos, v, 'left')   <->  bisect_left(pos, v)
    np.add.at(diff, right, 1)         <->  diff[right] += 1
    np.cumsum(diff[::-1])[::-1][1:]   <->  suffix sums from i+1

and checks it against brute force over every (positive, negative) pair. It runs without numpy, so
it can be run anywhere, including here.

    python3 2026-09-14-test-streaming-auc.py
"""

from __future__ import annotations

import random
from bisect import bisect_left, bisect_right
from typing import List, Sequence, Tuple


def brute_force_auc(pos: Sequence[float], neg: Sequence[float]) -> float:
    """AUC as the literal definition: P(pos > neg) + 0.5 P(pos == neg). O(P*N), reference only."""
    if not pos or not neg:
        return float('nan')
    wins = ties = 0
    for p in pos:
        for n in neg:
            if p > n:
                wins += 1
            elif p == n:
                ties += 1
    return (wins + 0.5 * ties) / (len(pos) * len(neg))


class StreamingAUCReference:
    """Pure-Python twin of Stage H2's StreamingAUC."""

    def __init__(self, positives: Sequence[float]):
        self.pos = sorted(positives)
        self.n_pos = len(self.pos)
        self.n_neg = 0
        self.win_sum = 0.0
        self.diff = [0] * (self.n_pos + 1)
        # Negatives that tie a positive exactly, recorded at that value's FIRST index in pos.
        # Without this the ROC cannot separate "negatives >= u" from "negatives > u", and the
        # vertical and horizontal parts of a tied step get merged into one diagonal.
        self.eq = [0] * (self.n_pos + 1)

    def add_negatives(self, scores: Sequence[float]) -> None:
        for v in scores:
            right = bisect_right(self.pos, v)     # #positives <= v
            left = bisect_left(self.pos, v)       # #positives <  v
            self.win_sum += (self.n_pos - right) + 0.5 * (right - left)
            self.diff[right] += 1
            if right > left:                      # v equals pos[left]
                self.eq[left] += 1
        self.n_neg += len(scores)

    def auc(self) -> float:
        if not self.n_pos or not self.n_neg:
            return float('nan')
        return self.win_sum / (self.n_pos * self.n_neg)

    def negatives_at_or_above_each_positive(self) -> List[int]:
        suffix = [0] * (self.n_pos + 2)
        for i in range(self.n_pos, -1, -1):
            suffix[i] = suffix[i + 1] + self.diff[i]
        return [suffix[i + 1] for i in range(self.n_pos)]

    def roc(self) -> Tuple[List[float], List[float]]:
        """Exact ROC vertices, walking the threshold from +inf down to -inf.

        Each distinct positive value u contributes TWO vertices, and dropping either one is the
        off-by-one that inflates the area:
          "just above u"  TPR = #{pos >  u}/P,  FPR = #{neg >  u}/N   — end of a horizontal run,
                                                                        where negatives above every
                                                                        positive accumulate at TPR 0
          "at u"          TPR = #{pos >= u}/P,  FPR = #{neg >= u}/N   — the vertical step
        Joining only the "at" points draws a diagonal across the horizontal run and counts area the
        classifier never earned. With one positive and no ties that error is the whole difference
        between an AUC of 0.46 and one of 0.73.
        """
        if not self.n_pos or not self.n_neg:
            return [0.0, 1.0], [0.0, 1.0]
        neg_ge = self.negatives_at_or_above_each_positive()
        unique = sorted(set(self.pos))
        fpr: List[float] = [0.0]
        tpr: List[float] = [0.0]
        for u in reversed(unique):                       # thresholds from high to low
            first = bisect_left(self.pos, u)
            last = bisect_right(self.pos, u)
            ge = neg_ge[first]
            gt = ge - self.eq[first]                     # #negatives strictly above u
            fpr.append(gt / self.n_neg)
            tpr.append((self.n_pos - last) / self.n_pos)
            fpr.append(ge / self.n_neg)
            tpr.append((self.n_pos - first) / self.n_pos)
        fpr.append(1.0)
        tpr.append(1.0)
        return fpr, tpr

    def auc_from_roc(self) -> float:
        fpr, tpr = self.roc()
        return sum((fpr[i + 1] - fpr[i]) * (tpr[i + 1] + tpr[i]) / 2.0 for i in range(len(fpr) - 1))


def brute_force_roc_point(pos: Sequence[float], neg: Sequence[float],
                          threshold: float) -> Tuple[float, float]:
    tpr = sum(1 for p in pos if p >= threshold) / len(pos)
    fpr = sum(1 for n in neg if n >= threshold) / len(neg)
    return fpr, tpr


def check(name: str, pos: List[float], neg: List[float], chunk: int = 7) -> bool:
    acc = StreamingAUCReference(pos)
    for i in range(0, len(neg), chunk):          # chunked, like the per-community streaming
        acc.add_negatives(neg[i:i + chunk])

    want = brute_force_auc(pos, neg)
    got = acc.auc()
    got_roc = acc.auc_from_roc()

    ok = abs(want - got) < 1e-12 and abs(want - got_roc) < 1e-12

    # every ROC vertex must equal the brute-force (FPR, TPR) at that threshold
    fpr, tpr = acc.roc()
    unique = sorted(set(pos), reverse=True)
    for k, threshold in enumerate(unique):
        # each distinct positive value emits ("just above", "at"); the "at" vertex is the second
        at = 1 + 2 * k + 1
        want_fpr, want_tpr = brute_force_roc_point(pos, neg, threshold)
        if abs(fpr[at] - want_fpr) > 1e-12 or abs(tpr[at] - want_tpr) > 1e-12:
            print(f'  {name}: ROC vertex at threshold {threshold}: '
                  f'got ({fpr[at]:.6f}, {tpr[at]:.6f}) want ({want_fpr:.6f}, {want_tpr:.6f})')
            ok = False
            break
    if ok and any(fpr[i + 1] < fpr[i] - 1e-12 for i in range(len(fpr) - 1)):
        print(f'  {name}: ROC FPR is not monotone')
        ok = False

    status = 'ok  ' if ok else 'FAIL'
    print(f'  [{status}] {name:34s} P={len(pos):4d} N={len(neg):5d} '
          f'AUC mw={got:.9f} roc={got_roc:.9f} brute={want:.9f}')
    return ok


def main() -> int:
    random.seed(20260914)     # fixed: a flaky correctness test is worse than none
    cases = []

    # 1. continuous scores, no ties, clearly separated — the easy case
    cases.append(('separated, no ties',
                  [random.gauss(1.0, 0.3) for _ in range(50)],
                  [random.gauss(0.0, 0.3) for _ in range(500)]))

    # 2. heavy ties: integer scores. This is the reference-count and citation-count baseline, where
    #    ties are the rule rather than the exception and a tie-blind AUC is visibly wrong.
    cases.append(('integer scores, heavy ties',
                  [float(random.randint(0, 12)) for _ in range(60)],
                  [float(random.randint(0, 12)) for _ in range(800)]))

    # 3. every score identical: AUC must be exactly 0.5
    cases.append(('all scores identical', [3.0] * 20, [3.0] * 100))

    # 4. positives strictly above every negative: AUC must be exactly 1
    cases.append(('perfect separation', [5.0, 6.0, 7.0], [0.0, 1.0, 2.0, 3.0]))

    # 5. positives strictly below: AUC must be exactly 0
    cases.append(('inverted separation', [0.0, 1.0], [5.0, 6.0, 7.0]))

    # 6. a single positive, the Turing-Award regime where n_pos is small
    cases.append(('single positive',
                  [0.5], [random.random() for _ in range(300)]))

    # 7. duplicated positive values, which is where the naive "TPR = (P-i)/P" breaks
    cases.append(('duplicated positive scores',
                  [1.0, 1.0, 1.0, 2.0, 2.0, 3.0],
                  [float(random.randint(0, 3)) for _ in range(200)]))

    # 8. negatives outside the positive range on both sides
    cases.append(('negatives straddling the range',
                  [4.0, 5.0, 6.0],
                  [-10.0, 0.0, 4.0, 5.0, 5.0, 100.0]))

    # 9. realistic scale-ish: D-score-like values in [-1, 1] with clustering at 0
    pos9 = [random.choice([0.0, round(random.uniform(-0.2, 0.9), 3)]) for _ in range(120)]
    neg9 = [random.choice([0.0, 0.0, round(random.uniform(-0.9, 0.5), 3)]) for _ in range(2000)]
    cases.append(('D-score-like, mass at zero', pos9, neg9))

    print('streaming exact AUC — checking against brute force over all pairs\n')
    results = [check(name, pos, neg) for name, pos, neg in cases]

    # 10. known-value spot checks, independent of the brute-force twin
    print('\nknown values:')
    exact = [
        ('all identical -> 0.5', [3.0] * 20, [3.0] * 100, 0.5),
        ('perfect -> 1.0', [5.0, 6.0], [0.0, 1.0], 1.0),
        ('inverted -> 0.0', [0.0, 1.0], [5.0, 6.0], 0.0),
        ('one tie among four pairs -> 0.875', [1.0, 2.0], [1.0, 0.0], 0.875),
    ]
    for name, pos, neg, want in exact:
        acc = StreamingAUCReference(pos)
        acc.add_negatives(neg)
        got = acc.auc()
        ok = abs(got - want) < 1e-12
        results.append(ok)
        print(f'  [{"ok  " if ok else "FAIL"}] {name:34s} got {got}')

    failed = results.count(False)
    print(f'\n{len(results) - failed}/{len(results)} passed')
    if failed:
        print('The index arithmetic in Stage H2 is WRONG — do not run it until this passes.')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
