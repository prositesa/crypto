"""Boundary test, part 3: static tripwires over the real tree (Step 1b scope law and code rules).

Each test scans real files with a rule from ``tests/architecture/rules`` and fails with the list
of findings (``path:line [rule] detail``). The rules themselves are proven able to fail by
``tests/unit/boundary``. Every scan also proves it looked at something, so a wrong path or an
empty glob cannot turn a tripwire into a green no-op.
"""

from pathlib import Path

from tests.architecture.rules.clock import CLOCK_MODULE, scan_host_clock
from tests.architecture.rules.encoding import open_call_count, scan_encodings
from tests.architecture.rules.hygiene import scan_import_time_state, scan_suppressions
from tests.architecture.rules.money import scan_money_floats
from tests.architecture.rules.scope import (
    names_phase_one,
    package_content_findings,
    scan_scope_law,
)
from tests.architecture.rules.sources import (
    CODE_ROOTS,
    SRC_ROOT,
    Violation,
    label_of,
    parse_source,
    python_files,
    scan_files,
)
from tests.conftest import PROJECT_ROOT

ALL_CODE = python_files(*CODE_ROOTS)
SRC_CODE = python_files("src")

# The packages whose docstring names Phase 1 as their owner phase and that may therefore hold
# code in Step 1b (ARCHITECTURE AR-P-01: helpers, configuration schema and loader, Store opener).
STEP_1B_PACKAGES = frozenset({"trader_domain", "trader.config", "trader.store"})
# `trader` itself says "Phases 1 to 19, per sub-package": it names Phase 1 but holds no code.
ROOT_PACKAGE = "trader"


def _render(findings: list[Violation]) -> list[str]:
    return [finding.render() for finding in findings]


def _packages() -> dict[str, Path]:
    return {
        init.parent.relative_to(SRC_ROOT).as_posix().replace("/", "."): init.parent
        for init in sorted(SRC_ROOT.rglob("__init__.py"))
    }


def test_the_scans_look_at_real_files() -> None:
    assert len(SRC_CODE) >= len(_packages())
    assert {path.parent.name for path in ALL_CODE} >= {"trader_domain", "scaffold", "architecture"}
    assert PROJECT_ROOT / CLOCK_MODULE in SRC_CODE


# --- CLK: the host clock is read in one module ---------------------------------------------


def test_no_host_clock_read_outside_the_clock_module() -> None:
    findings = scan_files(scan_host_clock, ALL_CODE, exempt=frozenset({CLOCK_MODULE}))
    assert _render(findings) == []


def test_the_clock_module_really_reads_the_host_clock() -> None:
    """The exemption is not vacuous: without it, the clock module is exactly what gets flagged."""
    findings = scan_files(scan_host_clock, [PROJECT_ROOT / CLOCK_MODULE])
    details = " ".join(finding.detail for finding in findings)
    assert "time.time_ns" in details
    assert "time.monotonic_ns" in details
    assert {finding.rule for finding in findings} == {"CLK-1"}


# --- ENC: every text open names its encoding -----------------------------------------------


def test_every_text_open_and_decode_names_utf8() -> None:
    assert _render(scan_files(scan_encodings, ALL_CODE)) == []


def test_the_encoding_scan_recognises_real_opens() -> None:
    total = sum(
        open_call_count(parse_source(path.read_bytes(), label_of(path))) for path in ALL_CODE
    )
    assert total > 0


# --- MON: money is Decimal ------------------------------------------------------------------


def test_no_float_in_a_money_field() -> None:
    assert _render(scan_files(scan_money_floats, SRC_CODE)) == []


# --- SCOPE: the Step 1b scope law -----------------------------------------------------------


def test_step_1b_scope_law_holds_in_src() -> None:
    """No network, credential, process, order or later-phase code anywhere in src/."""
    assert _render(scan_files(scan_scope_law, SRC_CODE)) == []


def _may_hold_code(name: str) -> bool:
    """True for a Step 1b package and for anything nested inside one."""
    return any(name == package or name.startswith(f"{package}.") for package in STEP_1B_PACKAGES)


def test_package_docstrings_name_the_owner_phase_that_the_scope_table_uses() -> None:
    declared = {
        name
        for name, directory in _packages().items()
        if names_phase_one((directory / "__init__.py").read_text(encoding="utf-8"))
    }
    assert declared >= STEP_1B_PACKAGES
    assert {name for name in declared if not _may_hold_code(name)} == {ROOT_PACKAGE}


def test_packages_that_a_later_phase_owns_are_empty() -> None:
    findings: list[Violation] = []
    for name, directory in _packages().items():
        if not _may_hold_code(name):
            findings += package_content_findings(directory, SRC_ROOT)
    assert _render(findings) == []


# --- HYG: no import-time work, no mutable globals, no silenced code rules -------------------


def test_no_import_time_side_effect_and_no_mutable_global_in_src() -> None:
    assert _render(scan_files(scan_import_time_state, SRC_CODE)) == []


def test_no_code_rule_is_silenced_with_noqa_in_src() -> None:
    findings: list[Violation] = []
    for path in SRC_CODE:
        findings += scan_suppressions(path.read_text(encoding="utf-8"), label_of(path))
    assert _render(findings) == []
