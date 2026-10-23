"""Scratch editor for KR0: the Kraken rows of tests/architecture/test_tripwires.py."""

import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text(encoding="utf-8")


def rep(old: str, new: str, count: int = 1) -> None:
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


rep(
    '''from tests.architecture.rules.scope_mv import MV_GRANTS, MV_PACKAGES, MV_PLAN, PINNED_MV_RESTRICTED
''',
    '''from tests.architecture.rules.scope_kr import KR_GRANTS, KR_PACKAGES, KR_PLAN, PINNED_KR_RESTRICTED
from tests.architecture.rules.scope_mv import MV_GRANTS, MV_PACKAGES, MV_PLAN, PINNED_MV_RESTRICTED
''',
)

rep(
    '''BEFORE_SAFEBOX_PACKAGES = CODE_PACKAGES
CODE_PACKAGES |= SB_PACKAGES
ALL_GRANTS += SB_GRANTS
''',
    '''BEFORE_SAFEBOX_PACKAGES = CODE_PACKAGES
CODE_PACKAGES |= SB_PACKAGES
ALL_GRANTS += SB_GRANTS
# The Kraken build (.cache/kr-design/PLAN.md, task KR0) opens the Kraken adapter package and adds
# its own grant table, empty after KR0, both from tests/architecture/rules/scope_kr.py (appended,
# as above).
BEFORE_KRAKEN_PACKAGES = CODE_PACKAGES
CODE_PACKAGES |= KR_PACKAGES
ALL_GRANTS += KR_GRANTS
''',
)

rep(
    '''def test_packages_that_a_later_phase_owns_are_empty() -> None:''',
    '''# --- the Kraken build (.cache/kr-design/PLAN.md, task KR0): its package and grants -------------


def test_the_kraken_grants_name_a_file_that_exists_and_the_plan() -> None:
    """Vacuously true while KR_GRANTS is empty; binds every row that a later KR task appends."""
    for grant in KR_GRANTS:
        assert (PROJECT_ROOT / grant.path).is_file(), grant.path
        assert ".cache/kr-design" in grant.document, grant
        assert grant.reason.strip(), grant


def test_the_kraken_build_adds_exactly_its_pinned_restricted_grants() -> None:
    """The restricted rows KR_GRANTS adds (by identity against every earlier table) are exactly
    PINNED_KR_RESTRICTED, in order: none after KR0, so nothing that trades is granted."""
    earlier = PHASE_2_GRANTS + PHASE_3_GRANTS + PHASE_4_GRANTS + MV_GRANTS + SB_GRANTS
    added = new_restricted_grants(earlier, KR_GRANTS)
    assert [(grant.path, grant.rule, grant.detail) for grant in added] == list(PINNED_KR_RESTRICTED)
    assert KR_GRANTS == () == PINNED_KR_RESTRICTED  # task KR0: no grant and no key


def test_the_kraken_package_is_new_exists_and_names_the_plan() -> None:
    assert not KR_PACKAGES & BEFORE_KRAKEN_PACKAGES
    for earlier in (STEP_1B_PACKAGES, PHASE_2_PACKAGES, PHASE_3_PACKAGES, PHASE_4_PACKAGES):
        assert not KR_PACKAGES & earlier
    assert not KR_PACKAGES & MV_PACKAGES
    assert not KR_PACKAGES & SB_PACKAGES
    assert set(_packages()) >= KR_PACKAGES
    assert all(_may_hold_code(name) for name in KR_PACKAGES)
    for name in KR_PACKAGES:
        text = (SRC_ROOT / name.replace(".", "/") / "__init__.py").read_text(encoding="utf-8")
        assert KR_PLAN in text, name
        assert not names_phase(text, 1), name
    # opening the Kraken adapter opens neither its parent package nor an engine of a later phase
    assert not _may_hold_code("trader.adapters")
    assert not _may_hold_code("trader.execution")


def test_packages_that_a_later_phase_owns_are_empty() -> None:''',
)

p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
