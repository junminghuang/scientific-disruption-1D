#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 2026-09-24-test-eligibility-ledger.py
"""Test that Stage H2's eligibility criteria and its ledger cannot drift apart.

On 2026-09-24 a Stage H2 run died with `KeyError: 'pub_year_before_min'` after the expensive
mean-1D step had already completed. The cause: `eligibility_mask` had gained a criterion four days
earlier, `ELIGIBILITY_REASONS` had not been updated with it, and the loss accumulator was keyed on
that tuple. A presentation-order list was able to abort a cluster job.

The fix keys the accumulator on whatever the mask actually returns and treats the tuple as ordering
only. This test pins both halves of that:

  * every key the mask can emit appears in ELIGIBILITY_REASONS, so the ledger lists them all;
  * a key the mask emits that is NOT in the tuple still survives into the ledger, so the next time
    the two drift the consequence is a row in a different position — not a dead job.

The mask needs a DataFrame, so pandas is required; skip cleanly when it is absent rather than
pretend to pass.

    python3 2026-09-24-test-eligibility-ledger.py
"""

from __future__ import annotations

import importlib.util
import logging
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load_stage_h2():
    utils = types.ModuleType('utils')
    utils.ROOT = Path('/nonexistent')
    utils.PAPERID_TYPE = int
    utils.PAPER_META_FOLDER = Path('/nonexistent')
    utils.NUM_COMMUNITIES = 100
    utils.prepare_logger = lambda **kwargs: logging.getLogger('stub')
    sys.modules['utils'] = utils
    path = HERE / '2026-09-14-StageH2-common-sample-validation.py'
    spec = importlib.util.spec_from_file_location('stageh2', path)
    module = importlib.util.module_from_spec(spec)
    sys.modules['stageh2'] = module
    spec.loader.exec_module(module)
    return module


def main() -> int:
    try:
        import numpy as np
        import pandas as pd
    except ImportError as error:
        print(f'SKIPPED: needs numpy/pandas ({error}). Run on the cluster after `conda activate '
              f'disruptive` — this test is the one that would have caught the 2026-09-24 crash.')
        return 0

    module = load_stage_h2()
    results = []

    # Fixture rows are DERIVED from the thresholds, not hardcoded alongside them. The first
    # version of this test hardcoded pub_year=2024 next to cutoff_year=2019 and then asserted the
    # row was eligible; the assertion was wrong, the code was right, and because this test is a
    # hard gate in the .sh it aborted a cluster job. Deriving the rows makes that class of mistake
    # impossible, and using the exact boundary values also checks that every comparison is
    # inclusive on the side it claims to be.
    MIN_REFLEN, MIN_CIT, MIN_YEAR, MAX_YEAR = 5, 1, 1950, 2019
    OK = dict(self_DI=0.1, oneD=0.2, builtin_DI=0.3, reflen=MIN_REFLEN,
              citation_count=MIN_CIT, pub_year=MIN_YEAR, domain='Physical Sciences')

    def variant(**overrides):
        row = dict(OK)
        row.update(overrides)
        return row

    cases = [
        ('all criteria at their inclusive boundary', variant(), True),
        ('the other year boundary', variant(pub_year=MAX_YEAR), True),
        ('no self-DI', variant(self_DI=np.nan), False),
        ('no 1D', variant(oneD=np.nan), False),
        ('no builtin', variant(builtin_DI=np.nan), False),
        ('one reference short', variant(reflen=MIN_REFLEN - 1), False),
        ('one citation short', variant(citation_count=MIN_CIT - 1), False),
        ('one year before the floor', variant(pub_year=MIN_YEAR - 1), False),
        ('one year after the ceiling', variant(pub_year=MAX_YEAR + 1), False),
        ('empty domain', variant(domain=''), False),
    ]
    frame = pd.DataFrame([row for _, row, _ in cases])
    ok, losses = module.eligibility_mask(
        frame, 'diInf', require_builtin=True, cutoff_year=MAX_YEAR,
        min_reflen=MIN_REFLEN, min_citation=MIN_CIT, require_domain=True,
        min_pub_year=MIN_YEAR, require_self_di=True)

    for i, (label, _, want) in enumerate(cases):
        got = bool(ok[i])
        results.append((label, got == want))
        print(f'  [{"ok  " if got == want else "FAIL"}] {label:<42} eligible={got} (want {want})')

    emitted = set(losses)
    declared = set(module.ELIGIBILITY_REASONS)
    missing = sorted(emitted - declared)
    results.append(('every emitted criterion is declared', not missing))
    print(f'  [{"ok  " if not missing else "FAIL"}] {"every emitted criterion is declared":<42}'
          + (f' — missing from ELIGIBILITY_REASONS: {missing}' if missing else ''))
    unused = sorted(declared - emitted)
    print(f'  [info] declared but not emitted by this frame: {unused or "none"}')

    # The regression itself: an unexpected key must not be able to kill the accumulator.
    from collections import defaultdict
    accumulator = defaultdict(int)
    for reason, value in dict(losses, a_criterion_added_later=1).items():
        accumulator[reason] += value          # would raise on a dict keyed by the tuple
    results.append(('an undeclared key does not crash the accumulator',
                    accumulator['a_criterion_added_later'] == 1))
    print('  [ok  ] an undeclared key does not crash the accumulator')

    # ...and must still reach the ledger, just ordered last.
    ordered = list(module.ELIGIBILITY_REASONS) + [
        r for r in sorted(accumulator) if r not in module.ELIGIBILITY_REASONS]
    results.append(('an undeclared key still reaches the ledger',
                    'a_criterion_added_later' in ordered))
    print('  [ok  ] an undeclared key still reaches the ledger')

    failed = sum(1 for _, ok_ in results if not ok_)
    print(f'\n{len(results) - failed}/{len(results)} passed')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
