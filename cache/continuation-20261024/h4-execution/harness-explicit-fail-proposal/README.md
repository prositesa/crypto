# Explicit pytest.fail recognition — proposal only

The locked and locally installed pytest is9.1.1. Static source inspection establishes that `pytest.fail` re-exports `_pytest.outcomes.fail`, an `_Fail` instance whose `Exception` is exactly `Failed`; its call raises that exact class. `XFailed` is a subclass, so exact identity matters. No pytest import, test, smoke, mutant or Docker execution was performed for this proposal.

Propose replacing only the recognition expression on `fresh_pytest.py:127`:

```python
actual_assertion = isinstance(exception, AssertionError) or type(exception) is pytest.fail.Exception
```

The existing `actual_assertion and report.when == "call"` stays. The three other scripts remain byte-identical. Same-source green baseline, exact primary selectors, zero JUnit errors/skips, full imported origins, profile/settings equality, forbidden import/collection messages and byte-exact restoration all remain required. ValueError, IndexError, decimal.Inexact, arbitrary classes called Failed and subclasses such as XFailed remain ineligible under the default policy. A pytest.fail during setup/teardown or reporting an import failure still cannot qualify.

The two intended rows are C3-M1 (current-root sequential commits) and C3-M22 (valid copied safe-box canary commit). Both actual primary test functions call `_bound`, which deliberately turns an invalid refusal into `pytest.fail("commit refused: ...", pytrace=False)`. Their existing original fixtures, selectors and exact failure sites are retained in the pinned C3 appendix. This proposal claims no current native baseline or actual mutant outcome for either row: a fresh exact same-source green baseline is a prerequisite for any later trial.

Root review and a separately released v2 implementation/validation are required. Frozen harness, source, historical raw outcomes and completed20/56 campaigns remain unchanged. This document grants no execution release or fresh kill credit.
