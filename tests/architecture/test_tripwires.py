"""Boundary test, part 3: static tripwires over the real tree (Step 1b scope law and code rules).

Each test scans real files with a rule from ``tests/architecture/rules`` and fails with the list
of findings (``path:line [rule] detail``). The rules themselves are proven able to fail by
``tests/unit/boundary``. Every scan also proves it looked at something, so a wrong path or an
empty glob cannot turn a tripwire into a green no-op.
"""

import ast
from copy import deepcopy
from pathlib import Path

import pytest

from tests.architecture.rules.clock import CLOCK_MODULE, scan_host_clock
from tests.architecture.rules.encoding import open_call_count, scan_encodings
from tests.architecture.rules.hygiene import scan_import_time_state, scan_suppressions
from tests.architecture.rules.money import scan_money_floats
from tests.architecture.rules.scope import (
    LINUX_PORT_GRANTS,
    LINUX_RUNTIME_PACKAGES,
    PHASE_2_GRANTS,
    PHASE_2_PACKAGES,
    PHASE_3_GRANTS,
    PHASE_3_PACKAGES,
    PHASE_4_GRANTS,
    PHASE_4_PACKAGES,
    PHASE_5_GRANTS,
    PHASE_5_PACKAGES,
    PHASE_10_GRANTS,
    PHASE_10_PACKAGES,
    PHASE_11_GRANTS,
    PHASE_11_PACKAGES,
    RUNTIME_GRANTS,
    Grant,
    apply_grants,
    names_phase,
    new_restricted_grants,
    package_content_findings,
    scan_scope_law,
    unused_grants,
)
from tests.architecture.rules.scope_brain import (
    BRAIN_PLAN,
    EARLY_BRAIN_GRANTS,
    EARLY_BRAIN_PACKAGES,
    PINNED_BRAIN_RESTRICTED,
)
from tests.architecture.rules.scope_kr import (
    KR_GRANTS,
    KR_PACKAGES,
    KR_PLAN,
    PINNED_KR_RESTRICTED,
    PINNED_KR_STREAM,
    pinned_kraken_stream_grants,
)
from tests.architecture.rules.scope_mv import MV_GRANTS, MV_PACKAGES, MV_PLAN, PINNED_MV_RESTRICTED
from tests.architecture.rules.scope_sb import (
    PINNED_SB_RESTRICTED,
    PINNED_SB_SIGNING_STREAM,
    SB_GRANTS,
    SB_PACKAGES,
    SB_PLAN,
    pinned_safe_box_signing_stream_grants,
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
# Phase 2 (ARCHITECTURE AR-P-02, read side) fills these packages as well; the table lives in
# tests/architecture/rules/scope.py next to the grants and is checked against the docstrings below.
# Phase 3 (AR-P-03, market data, read only) opens two more (PHASE_3_PACKAGES, same module).
CODE_PACKAGES = STEP_1B_PACKAGES | PHASE_2_PACKAGES | PHASE_3_PACKAGES
# Every grant of every phase: the scope scan and the stale-grant scan use the whole table.
ALL_GRANTS = PHASE_2_GRANTS + PHASE_3_GRANTS
# Phase 4 (AR-P-04, the risk engine) opens trader.risk and adds its own grant table, both from
# tests/architecture/rules/scope.py (Phase 4 plan task R0; appended, so that the lines above stay
# as the Linux port tasks cite them).
CODE_PACKAGES |= PHASE_4_PACKAGES
ALL_GRANTS += PHASE_4_GRANTS
# The restricted rows (tests/architecture/rules/scope.py RESTRICTED_GRANT_RULES) that Phase 4 may
# add, as (path, rule, detail). Task R11 of the Phase 4 plan adds exactly the two classes the
# phase delivers: ("src/trader/risk/engine.py", "SCOPE-LATER", "class RiskEngine") and
# ("src/trader/risk/portfolio.py", "SCOPE-LATER", "class Portfolio"); both are here.
PHASE_4_LATER_ROWS: tuple[tuple[str, str, str], ...] = (
    ("src/trader/risk/engine.py", "SCOPE-LATER", "class RiskEngine"),
    ("src/trader/risk/portfolio.py", "SCOPE-LATER", "class Portfolio"),
)
# The only rule a Phase 4 grant may name (Phase 4 plan section 3: no SCOPE-TRADE, CRED, PROC, NET,
# URL or STREAM grant in the whole phase).
PHASE_4_GRANT_RULES = frozenset({"SCOPE-LATER"})
# The multi-venue build (.cache/mv-design/PLAN.md, task MV0) opens the Bybit and OKX adapter
# packages and adds its own grant table, empty after MV0, both from
# tests/architecture/rules/scope_mv.py (appended, so that the lines above stay as cited).
EARLIER_PHASE_PACKAGES = CODE_PACKAGES
CODE_PACKAGES |= MV_PACKAGES
ALL_GRANTS += MV_GRANTS
# The safe box (.cache/si-design/PLAN.md, task SI0) opens trader_safebox and adds its own grant
# table, empty after SI0, both from tests/architecture/rules/scope_sb.py (appended, as above).
BEFORE_SAFEBOX_PACKAGES = CODE_PACKAGES
CODE_PACKAGES |= SB_PACKAGES
ALL_GRANTS += SB_GRANTS
# The Kraken build (.cache/kr-design/PLAN.md, task KR0) opens the Kraken adapter package and adds
# its own grant table, empty after KR0, both from tests/architecture/rules/scope_kr.py (appended,
# as above).
BEFORE_KRAKEN_PACKAGES = CODE_PACKAGES
CODE_PACKAGES |= KR_PACKAGES
ALL_GRANTS += KR_GRANTS
# The early brain (.cache/brain-design/PLAN.md): task B6 introduces the table; task B13's Codex
# slice adds the ChatGPT provider package, both from tests/architecture/rules/scope_brain.py
# (appended, as above).
BEFORE_BRAIN_PACKAGES = CODE_PACKAGES
CODE_PACKAGES |= EARLY_BRAIN_PACKAGES
ALL_GRANTS += EARLY_BRAIN_GRANTS
# L6: one separately pinned Linux file-vault credential import, no generic rule change.
ALL_GRANTS += LINUX_PORT_GRANTS
# L8: exact local Unix networking only; no signer, private stream or process grant.
BEFORE_LINUX_RUNTIME_PACKAGES = CODE_PACKAGES
BEFORE_LINUX_RUNTIME_GRANTS = ALL_GRANTS
CODE_PACKAGES |= LINUX_RUNTIME_PACKAGES
ALL_GRANTS += RUNTIME_GRANTS
# E0 has no grant. Later tasks change the exact identity pin below alongside their rows.
BEFORE_PHASE_5_PACKAGES = CODE_PACKAGES
BEFORE_PHASE_5_GRANTS = ALL_GRANTS
CODE_PACKAGES |= PHASE_5_PACKAGES
ALL_GRANTS += PHASE_5_GRANTS
# OP0: packages open, restricted capabilities remain closed.
BEFORE_PHASE_10_PACKAGES = CODE_PACKAGES
BEFORE_PHASE_10_GRANTS = ALL_GRANTS
CODE_PACKAGES |= PHASE_10_PACKAGES | PHASE_11_PACKAGES
ALL_GRANTS += PHASE_10_GRANTS + PHASE_11_GRANTS
# FN15 opens only trader.obs for the bounded secret-sink scanner (.cache/p17-design/PLAN.md).
PHASE_18_PACKAGES = frozenset({"trader.obs"})
CODE_PACKAGES |= PHASE_18_PACKAGES
PINNED_PHASE_5_RESTRICTED: tuple[tuple[str, str, str], ...] = (
    ("src/trader_domain/user_events.py", "SCOPE-STREAM", "identifier ListenKeyExpired"),
    ("src/trader_domain/user_events.py", "SCOPE-STREAM", "literal 'ListenKeyExpired'"),
    ("src/trader_domain/user_events.py", "SCOPE-STREAM", "literal 'listenKeyExpired'"),
    ("src/trader_domain/venue_ports.py", "SCOPE-TRADE", "defines amend_order"),
    ("src/trader_domain/venue_ports.py", "SCOPE-TRADE", "defines cancel_order"),
    ("src/trader_domain/venue_ports.py", "SCOPE-TRADE", "defines set_leverage"),
    ("src/trader_domain/venue_ports.py", "SCOPE-TRADE", "defines set_margin_type"),
    ("src/trader_domain/venue_ports.py", "SCOPE-TRADE", "defines submit_order"),
)
PHASE_5_LATER_ROWS = frozenset(
    {
        ("src/trader/execution/engine.py", "class ExecEngine"),
        ("src/trader/execution/oms.py", "class OMS"),
        ("src/trader/execution/guard.py", "class Guard"),
        ("src/trader/execution/ejournal.py", "class EmergencyJournal"),
        ("src/trader/recon/recon.py", "class Recon"),
        ("src/trader/adapters/sim/exchange.py", "class SimExchange"),
        ("src/trader/bus/outbox.py", "class Bus"),
        ("src/trader/bus/timers.py", "class Timers"),
        ("src/trader/admin/api/api.py", "class AdminApi"),
        ("src/trader/admin/audit/audit.py", "class Audit"),
    }
)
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
    # SI3 owns an independent clock inside its isolated package; only these two
    # native reads are allowed. The scanner, sleeps and naive-time rules stay intact.
    safe_box_clock = "src/trader_safebox/vault/clock.py"
    native_reads = [finding for finding in findings if finding.path == safe_box_clock]
    assert [(finding.rule, finding.detail) for finding in native_reads] == [
        ("CLK-1", "time.time_ns reads the host clock"),
        ("CLK-1", "time.monotonic_ns reads the host clock"),
    ]
    assert _render([finding for finding in findings if finding.path != safe_box_clock]) == []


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
    """No network, credential, process, order, later-phase or private-stream code anywhere in
    src/, except the findings that PHASE_2_GRANTS and PHASE_3_GRANTS name one by one.

    The name is kept from Step 1b (the Step 1b report cites it); the scan is the same (plus the
    SCOPE-STREAM rule of Phase 3) and the exceptions are the exact, documented grants of
    tests/architecture/rules/scope.py.
    """
    findings = scan_files(scan_scope_law, SRC_CODE)
    assert _render(apply_grants(findings, ALL_GRANTS)) == []


def test_every_phase_2_grant_is_used_so_that_none_can_hide_a_later_breach() -> None:
    """A grant that matches nothing (the code moved, the import went away) must be deleted.

    The name is kept (the Phase 2 evidence cites it); the table is the Phase 2 and Phase 3 grants.
    """
    findings = scan_files(scan_scope_law, SRC_CODE)
    stale = unused_grants(findings, ALL_GRANTS)
    assert [f"{grant.path} [{grant.rule}] {grant.detail}" for grant in stale] == []


def test_phase_2_grants_name_a_file_that_exists_and_a_document() -> None:
    for grant in PHASE_2_GRANTS:
        assert (PROJECT_ROOT / grant.path).is_file(), grant.path
        assert "AR-P-02" in grant.document, grant
        assert grant.reason.strip(), grant


def test_src_never_names_the_private_side_of_the_exchange_and_no_grant_could_hide_it() -> None:
    """SCOPE-STREAM (Phase 3): no listenKey, user-data stream, private path or HTTP write verb.

    Checked on the raw findings, before any ordinary grant is applied, so that no row of
    ALL_GRANTS can hide one. The probe sentences of the Phase 2 preflight report that say
    "listenKey" are prose (whitespace) and docstrings; they are not findings. Exceptions are
    the exact Phase5 expiry-notification type contexts guarded below and the pinned,
    identity-checked Kraken table (KR AMENDMENT 2026-10-23,
    tests/architecture/rules/scope_kr.py): a finding that a row of ``KR_GRANTS`` names exactly AND
    that ``PINNED_KR_STREAM`` pins (task KR4: the two challenge fields the scrubber redacts).
    SI4 additionally owns exactly nine identity-pinned signing vocabulary rows at twelve
    fixed occurrences; the independent literal/count checks below reject any expansion.
    """
    findings = scan_files(scan_scope_law, SRC_CODE)
    stream = [finding for finding in findings if finding.rule == "SCOPE-STREAM"]
    _assert_si4_signing_vocabulary_occurrences(stream)
    allowed = (
        pinned_kraken_stream_grants()
        + tuple(grant for grant in PHASE_5_GRANTS if grant.rule == "SCOPE-STREAM")
        + pinned_safe_box_signing_stream_grants()
    )
    assert _render(apply_grants(stream, allowed)) == []
    actual = {(finding.path, finding.detail) for finding in stream}
    expected = {(grant.path, grant.detail) for grant in allowed}
    assert actual == expected


def test_phase_3_grants_name_a_file_that_exists_and_a_document() -> None:
    """Vacuously true while PHASE_3_GRANTS is empty; binds every row that a later task appends."""
    for grant in PHASE_3_GRANTS:
        assert (PROJECT_ROOT / grant.path).is_file(), grant.path
        assert "AR-P-03" in grant.document, grant
        assert grant.reason.strip(), grant


def test_no_phase_3_grant_names_a_trade_credential_process_later_or_stream_finding() -> None:
    """G12 stays read only; only original Phase 2/L6 rows count as earlier identities."""
    assert new_restricted_grants(PHASE_2_GRANTS + LINUX_PORT_GRANTS, PHASE_3_GRANTS) == []


def test_phase_2_grants_hold_no_process_and_no_stream_grant() -> None:
    assert not {grant.rule for grant in PHASE_2_GRANTS} & {"SCOPE-PROC", "SCOPE-STREAM"}


def test_the_phase_2_later_phase_grants_are_the_four_interfaces_it_delivers() -> None:
    """Pins the SCOPE-LATER rows, so that none can be appended to the Phase 2 table unnoticed.

    The identity test above lets a row of PHASE_2_GRANTS pass by definition; the SCOPE-TRADE and
    SCOPE-CRED rows of that table are pinned by the tests around this one.
    """
    later = {
        (grant.path.rsplit("/", 1)[-1], grant.detail)
        for grant in PHASE_2_GRANTS
        if grant.rule == "SCOPE-LATER"
    }
    assert later == {
        ("protocol.py", "class HttpTransport"),
        ("interface.py", "class ExchangeAdapter"),
        ("adapter.py", "class BinanceAdapter"),
        ("vault.py", "class Vault"),
    }


def test_nothing_that_trades_is_granted() -> None:
    """The only SCOPE-TRADE grants are the READ of working orders and a flag the exchange reports.

    A grant for a name that places, cancels or modifies an order, or moves funds, would show up
    here and has to be decided by a person, not added to the table.
    """
    allowed = {
        ("interface.py", "defines open_orders"),
        ("readonly.py", "defines open_orders"),
        ("readonly.py", "calls open_orders"),
        ("adapter.py", "defines open_orders"),
        ("exchange_models.py", "defines withdrawal_disabled"),
    }
    granted_trade = {
        (grant.path.rsplit("/", 1)[-1], grant.detail)
        for grant in PHASE_2_GRANTS
        if grant.rule == "SCOPE-TRADE"
    }
    assert granted_trade == allowed
    # E1 owns only five abstract declarations; no runtime write call is granted.
    assert {
        (grant.path, grant.detail) for grant in PHASE_5_GRANTS if grant.rule == "SCOPE-TRADE"
    } == {
        ("src/trader_domain/venue_ports.py", "defines amend_order"),
        ("src/trader_domain/venue_ports.py", "defines cancel_order"),
        ("src/trader_domain/venue_ports.py", "defines set_leverage"),
        ("src/trader_domain/venue_ports.py", "defines set_margin_type"),
        ("src/trader_domain/venue_ports.py", "defines submit_order"),
    }


def _may_hold_code(name: str) -> bool:
    """True for a Step 1b, Phase 2, 3 or 4 package and for anything nested inside one."""
    return any(name == package or name.startswith(f"{package}.") for package in CODE_PACKAGES)


def test_package_docstrings_name_the_owner_phase_that_the_scope_table_uses() -> None:
    sources = {
        name: (directory / "__init__.py").read_text(encoding="utf-8")
        for name, directory in _packages().items()
    }
    declared = {name for name, text in sources.items() if names_phase(text, 1)}
    assert declared >= STEP_1B_PACKAGES
    assert {name for name in declared if not _may_hold_code(name)} == {ROOT_PACKAGE}
    # Phase 2: every package the table opens names Phase 2 in its own docstring.
    phase_two = {name for name, text in sources.items() if names_phase(text, 2)}
    assert phase_two >= PHASE_2_PACKAGES
    # Phase 3: every package the table opens, as far as it exists, names Phase 3 in its docstring.
    # trader.sys.marketcheck is created by a later task of the phase; its docstring is checked
    # here from the moment it exists.
    phase_three = {name for name, text in sources.items() if names_phase(text, 3)}
    assert phase_three >= PHASE_3_PACKAGES & set(sources)


def test_phase_2_packages_exist_and_are_not_step_1b_packages() -> None:
    assert set(_packages()) >= PHASE_2_PACKAGES
    assert not PHASE_2_PACKAGES & STEP_1B_PACKAGES


def test_phase_3_packages_are_new_and_the_market_data_package_exists() -> None:
    assert "trader.marketdata" in _packages()
    assert not PHASE_3_PACKAGES & (STEP_1B_PACKAGES | PHASE_2_PACKAGES)
    # `trader.sys` stays docstring-only even though a Phase 3 package is nested in it.
    assert not _may_hold_code("trader.sys")
    assert _may_hold_code("trader.sys.marketcheck")
    assert _may_hold_code("trader.marketdata.hub")


# --- Phase 4 (AR-P-04, the risk engine): its package and its grants -------------------------


def test_phase_4_grants_name_a_file_that_exists_and_a_document() -> None:
    """Binds the two rows task R11 appended (RiskEngine, Portfolio) to their files and to
    ARCHITECTURE AR-P-04."""
    for grant in PHASE_4_GRANTS:
        assert (PROJECT_ROOT / grant.path).is_file(), grant.path
        assert "AR-P-04" in grant.document, grant
        assert grant.reason.strip(), grant


def test_phase_4_adds_no_restricted_grant_but_its_later_phase_classes() -> None:
    """The risk engine decides and never trades (Phase 4 plan section 3).

    The restricted rows that Phase 4 adds (by identity against the Phase 2 and Phase 3 tables)
    are exactly PHASE_4_LATER_ROWS, counted with repeats, and every Phase 4 row names
    SCOPE-LATER: no order, credential, process, network, URL or private-stream grant. The
    table holds exactly those two rows (Phase 4 plan V: exactly two restricted grants).
    """
    added = new_restricted_grants(PHASE_2_GRANTS + PHASE_3_GRANTS, PHASE_4_GRANTS)
    rows = sorted((grant.path, grant.rule, grant.detail) for grant in added)
    assert rows == sorted(PHASE_4_LATER_ROWS)
    assert len(PHASE_4_GRANTS) == len(PHASE_4_LATER_ROWS) == 2  # P4:1442-1446
    assert {grant.rule for grant in PHASE_4_GRANTS} <= PHASE_4_GRANT_RULES


def test_the_phase_4_package_names_phase_4_in_its_docstring() -> None:
    sources = {
        name: (directory / "__init__.py").read_text(encoding="utf-8")
        for name, directory in _packages().items()
    }
    phase_four = {name for name, text in sources.items() if names_phase(text, 4)}
    assert phase_four >= PHASE_4_PACKAGES
    assert names_phase(sources["trader.risk"], 4)


def test_phase_4_packages_are_new_and_the_risk_package_exists() -> None:
    assert set(_packages()) >= PHASE_4_PACKAGES
    assert not PHASE_4_PACKAGES & (STEP_1B_PACKAGES | PHASE_2_PACKAGES | PHASE_3_PACKAGES)
    assert _may_hold_code("trader.risk")
    # E0 opens these homes with no grant; only their owned later tasks add implementation.
    assert _may_hold_code("trader.execution")
    assert _may_hold_code("trader.recon")


def test_phase_5_opens_exactly_its_named_homes_and_only_owned_declarations() -> None:
    assert {
        "trader.execution",
        "trader.recon",
        "trader.bus",
        "trader.adapters.sim",
        "trader.adapters.paper",
        "trader.admin.api",
        "trader.admin.audit",
        "trader.sys.control",
    } == PHASE_5_PACKAGES
    assert not PHASE_5_PACKAGES & BEFORE_PHASE_5_PACKAGES
    assert len(PHASE_5_GRANTS) == 8
    assert {grant.rule for grant in PHASE_5_GRANTS} == {"SCOPE-TRADE", "SCOPE-STREAM"}
    assert all(_may_hold_code(name) for name in PHASE_5_PACKAGES)


def test_phase_5_grants_are_pinned_by_identity_and_name_their_owner() -> None:
    added = new_restricted_grants(BEFORE_PHASE_5_GRANTS, PHASE_5_GRANTS)
    assert sorted((grant.path, grant.rule, grant.detail) for grant in added) == list(
        PINNED_PHASE_5_RESTRICTED
    )
    assert PINNED_PHASE_5_RESTRICTED == (
        ("src/trader_domain/user_events.py", "SCOPE-STREAM", "identifier ListenKeyExpired"),
        ("src/trader_domain/user_events.py", "SCOPE-STREAM", "literal 'ListenKeyExpired'"),
        ("src/trader_domain/user_events.py", "SCOPE-STREAM", "literal 'listenKeyExpired'"),
        ("src/trader_domain/venue_ports.py", "SCOPE-TRADE", "defines amend_order"),
        ("src/trader_domain/venue_ports.py", "SCOPE-TRADE", "defines cancel_order"),
        ("src/trader_domain/venue_ports.py", "SCOPE-TRADE", "defines set_leverage"),
        ("src/trader_domain/venue_ports.py", "SCOPE-TRADE", "defines set_margin_type"),
        ("src/trader_domain/venue_ports.py", "SCOPE-TRADE", "defines submit_order"),
    )
    for grant in PHASE_5_GRANTS:
        assert (PROJECT_ROOT / grant.path).is_file(), grant.path
        assert "AR-P-05" in grant.document
        assert grant.reason.strip()
        if grant.rule == "SCOPE-LATER":
            assert (grant.path, grant.detail) in PHASE_5_LATER_ROWS


def test_phase_5_cannot_inherit_a_restricted_grant_by_copying_its_fields() -> None:
    original = next(grant for grant in PHASE_2_GRANTS if grant.rule == "SCOPE-TRADE")
    copied = Grant(
        original.path, original.rule, original.detail, original.document, original.reason
    )
    assert copied is not original
    assert new_restricted_grants(BEFORE_PHASE_5_GRANTS, (original,)) == []
    assert new_restricted_grants(BEFORE_PHASE_5_GRANTS, (copied,)) == [copied]
    seeded = Grant(
        "src/trader/execution/dispatch.py",
        "SCOPE-TRADE",
        "calls submit_order",
        "ARCHITECTURE AR-P-05",
        "E0 negative fixture only",
    )
    assert new_restricted_grants(BEFORE_PHASE_5_GRANTS, (seeded,)) == [seeded]


def _assert_e1_declarative_write_ports(source: str) -> None:
    """A name-only scope grant cannot also shelter a concrete or duplicate implementation."""
    module = ast.parse(source)
    expected = ast.parse(
        """class VenueWrites(Protocol):
    @property
    def scope(self) -> VenueScope: ...
    async def submit_order(
        self, token: DispatchToken, request: OrderRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]: ...
    async def submit_algo(
        self, token: DispatchToken, request: AlgoRequest, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]: ...
    async def cancel_order(
        self, token: DispatchToken, request: CancelRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]: ...
    async def cancel_algo(
        self, token: DispatchToken, request: CancelRequest, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]: ...
    async def amend_order(
        self, token: DispatchToken, request: AmendRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]: ...
    async def set_leverage(
        self, token: DispatchToken, request: SettingRequest, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]: ...
    async def set_margin_type(
        self, token: DispatchToken, request: SettingRequest, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]: ...
"""
    ).body[0]
    classes = [
        node
        for node in ast.walk(module)
        if isinstance(node, ast.ClassDef) and node.name == "VenueWrites"
    ]
    assert len(classes) == 1, "one VenueWrites declaration"
    assert classes[0] in module.body, "top-level VenueWrites"
    actual = classes[0]
    if ast.get_docstring(actual) is not None:
        actual.body = actual.body[1:]
    assert ast.dump(actual) == ast.dump(expected), "exact abstract token-first write ports"
    verbs = {
        "submit_order",
        "submit_algo",
        "cancel_order",
        "cancel_algo",
        "amend_order",
        "set_leverage",
        "set_margin_type",
    }
    for verb in verbs:
        definitions = [
            node
            for node in ast.walk(module)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and node.name == verb
        ]
        assert len(definitions) == 1, "unique write definition"
        assert definitions[0] in actual.body, "direct VenueWrites member"
    owners = {"Protocol": "typing", "InstrumentKey": "trader_domain.venues"}
    owners.update(
        dict.fromkeys(
            (
                "OrderRequest",
                "AlgoRequest",
                "CancelRequest",
                "AmendRequest",
                "SettingRequest",
                "VenueScope",
                "VenueResult",
                "VenueOrder",
                "VenueAlgo",
                "VenueConfig",
            ),
            "trader_domain.venue_models",
        )
    )
    for name, owner in owners.items():
        bindings = [
            (node, alias)
            for node in ast.walk(module)
            if isinstance(node, (ast.Import, ast.ImportFrom))
            for alias in node.names
            if (alias.asname or alias.name.split(".", 1)[0]) == name
        ]
        assert len(bindings) == 1, "one canonical port type binding"
        node, alias = bindings[0]
        assert isinstance(node, ast.ImportFrom)
        assert node in module.body
        assert node.level == 0
        assert node.module == owner
        assert alias.name == name
        assert alias.asname is None
    protected = set(owners) | {"DispatchToken", "VenueWrites"}
    assert not any(
        alias.name == "*" or (alias.asname or alias.name) in {"DispatchToken", "VenueWrites"}
        for node in ast.walk(module)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    ), "no wildcard or declaration rebinding import"
    assert not any(
        isinstance(node, ast.Name)
        and isinstance(node.ctx, (ast.Store, ast.Del))
        and node.id in protected
        for node in ast.walk(module)
    ), "no type rebinding"
    for name in protected:
        definitions = [
            node
            for node in ast.walk(module)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and node.name == name
        ]
        allowed = 1 if name in {"DispatchToken", "VenueWrites"} else 0
        assert len(definitions) == allowed, "canonical declaration binding"
        if allowed:
            assert definitions[0] in module.body


def test_e1_write_name_grants_cover_only_exact_abstract_token_first_ports() -> None:
    source = (PROJECT_ROOT / "src/trader_domain/venue_ports.py").read_text(encoding="utf-8")
    _assert_e1_declarative_write_ports(source)


@pytest.mark.parametrize("fault", ["concrete", "duplicate", "token_order", "algo_body", "rebind"])
def test_e1_declaration_grants_cannot_hide_implementation_or_type_rebinding(fault: str) -> None:
    source = (PROJECT_ROOT / "src/trader_domain/venue_ports.py").read_text(encoding="utf-8")
    prefix, writes = source.split("class VenueWrites(Protocol):", 1)
    if fault == "concrete":
        changed = writes.replace(
            ") -> VenueResult[VenueOrder]: ...",
            ") -> VenueResult[VenueOrder]:\n        return send_order()",
            1,
        )
    elif fault == "duplicate":
        changed = writes + "\nasync def submit_order(): return send_order()\n"
    elif fault == "token_order":
        changed = writes.replace(
            "self, token: DispatchToken, request: OrderRequest",
            "self, request: OrderRequest, token: DispatchToken",
            1,
        )
    elif fault == "algo_body":
        changed = writes.replace(
            ") -> VenueResult[VenueAlgo]: ...",
            ") -> VenueResult[VenueAlgo]:\n        return send_order()",
            1,
        )
    else:
        changed = writes + "\nProtocol = object\n"
    changed = prefix + "class VenueWrites(Protocol):" + changed
    assert changed != source
    with pytest.raises(AssertionError):
        _assert_e1_declarative_write_ports(changed)


def test_phase_5_later_class_homes_are_closed() -> None:
    assert {
        ("src/trader/execution/engine.py", "class ExecEngine"),
        ("src/trader/execution/oms.py", "class OMS"),
        ("src/trader/execution/guard.py", "class Guard"),
        ("src/trader/execution/ejournal.py", "class EmergencyJournal"),
        ("src/trader/recon/recon.py", "class Recon"),
        ("src/trader/adapters/sim/exchange.py", "class SimExchange"),
        ("src/trader/bus/outbox.py", "class Bus"),
        ("src/trader/bus/timers.py", "class Timers"),
        ("src/trader/admin/api/api.py", "class AdminApi"),
        ("src/trader/admin/audit/audit.py", "class Audit"),
    } == PHASE_5_LATER_ROWS
    assert all("PaperBroker" not in detail for _, detail in PHASE_5_LATER_ROWS)


def test_present_phase_5_packages_name_phase_5_before_holding_code() -> None:
    packages = _packages()
    assert {"trader.execution", "trader.recon", "trader.bus", "trader.adapters.sim"} <= set(
        packages
    )
    for name in PHASE_5_PACKAGES & set(packages):
        source = (packages[name] / "__init__.py").read_text(encoding="utf-8")
        assert names_phase(source, 5), name
    paper = (packages["trader.adapters.paper"] / "__init__.py").read_text(encoding="utf-8")
    assert "PaperVenue v1" in paper
    assert "AR-P-05" in paper
    assert "AR-P-13" in paper
    assert "calibrated realism" in paper
    assert "PaperBroker stays reserved for Phase 13" in paper
    assert "SHADOW" not in paper


# --- the multi-venue build (.cache/mv-design/PLAN.md, task MV0): its packages and grants ------


def test_the_multi_venue_grants_name_a_file_that_exists_and_the_plan() -> None:
    """Vacuously true while MV_GRANTS is empty; binds every row that a later MV task appends."""
    for grant in MV_GRANTS:
        assert (PROJECT_ROOT / grant.path).is_file(), grant.path
        assert ".cache/mv-design" in grant.document, grant
        assert grant.reason.strip(), grant


def test_the_multi_venue_build_adds_exactly_its_pinned_restricted_grants() -> None:
    """The restricted rows MV_GRANTS adds (by identity against every earlier table) are exactly
    PINNED_MV_RESTRICTED, in order: none after MV0, so nothing that trades is granted."""
    earlier = PHASE_2_GRANTS + PHASE_3_GRANTS + PHASE_4_GRANTS
    added = new_restricted_grants(earlier, MV_GRANTS)
    assert [(grant.path, grant.rule, grant.detail) for grant in added] == list(PINNED_MV_RESTRICTED)


def test_the_multi_venue_packages_are_new_and_exist() -> None:
    assert not MV_PACKAGES & EARLIER_PHASE_PACKAGES
    assert set(_packages()) >= MV_PACKAGES
    assert all(_may_hold_code(name) for name in MV_PACKAGES)
    # the parent package and the two engines of later phases stay docstring-only
    assert not _may_hold_code("trader.adapters")
    assert _may_hold_code("trader.execution")  # E0 opens its home with no grant.


def test_the_multi_venue_package_docstrings_name_the_plan() -> None:
    for name in MV_PACKAGES:
        text = (SRC_ROOT / name.replace(".", "/") / "__init__.py").read_text(encoding="utf-8")
        assert MV_PLAN in text, name
        assert not names_phase(text, 1), name


# --- the safe box (.cache/si-design/PLAN.md, task SI0): its package and grants ---------------


def test_the_safe_box_grants_name_a_file_that_exists_and_the_plan() -> None:
    """Vacuously true while SB_GRANTS is empty; binds every row that a later SI task appends."""
    for grant in SB_GRANTS:
        assert (PROJECT_ROOT / grant.path).is_file(), grant.path
        assert ".cache/si-design" in grant.document, grant
        assert grant.reason.strip(), grant


def test_the_safe_box_adds_exactly_its_pinned_restricted_grants() -> None:
    """The restricted rows SB_GRANTS adds (by identity against every earlier table) are exactly
    PINNED_SB_RESTRICTED, in order: none after SI0 (types and codecs only)."""
    earlier = PHASE_2_GRANTS + PHASE_3_GRANTS + PHASE_4_GRANTS + MV_GRANTS
    added = new_restricted_grants(earlier, SB_GRANTS)
    assert PINNED_SB_RESTRICTED == (
        ("src/trader_safebox/vault/entry_payload.py", "SCOPE-CRED", "imports cryptography"),
        ("src/trader_safebox/vault/envelope.py", "SCOPE-CRED", "imports cryptography"),
        ("src/trader_safebox/vault/subkeys.py", "SCOPE-CRED", "imports cryptography"),
        ("src/trader_safebox/vault/vault.py", "SCOPE-LATER", "class Vault"),
        ("src/trader_safebox/vault/keys.py", "SCOPE-CRED", "imports cryptography"),
        ("src/trader_safebox/vault/intake.py", "SCOPE-CRED", "imports cryptography"),
        ("src/trader_safebox/sign/__init__.py", "SCOPE-STREAM", "literal 'DELETE'"),
        ("src/trader_safebox/sign/__init__.py", "SCOPE-STREAM", "literal 'POST'"),
        ("src/trader_safebox/sign/__init__.py", "SCOPE-STREAM", "literal 'PUT'"),
        ("src/trader_safebox/sign/bybit.py", "SCOPE-STREAM", "literal 'POST'"),
        ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/derivatives/api/v3/'"),
        ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/api/auth/v1/'"),
        ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/api/history/v3/'"),
        ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/api/auth/v1'"),
        ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/api/history/v3'"),
    )
    assert [(grant.path, grant.rule, grant.detail) for grant in added] == list(PINNED_SB_RESTRICTED)


def test_the_safe_box_package_is_new_exists_and_names_the_plan() -> None:
    assert not SB_PACKAGES & BEFORE_SAFEBOX_PACKAGES
    assert set(_packages()) >= SB_PACKAGES
    assert all(_may_hold_code(name) for name in SB_PACKAGES)
    for name in SB_PACKAGES:
        text = (SRC_ROOT / name.replace(".", "/") / "__init__.py").read_text(encoding="utf-8")
        assert SB_PLAN in text, name
        assert not names_phase(text, 1), name
    # opening the safe box opens no engine of a later phase
    assert _may_hold_code("trader.execution")  # E0 opens its home with no grant.
    assert not _may_hold_code("trader.adapters")


# --- the Kraken build (.cache/kr-design/PLAN.md, task KR0): its package and grants -------------


def test_the_kraken_grants_name_a_file_that_exists_and_the_plan() -> None:
    """Binds every row a KR task appends (task KR4: the two rows of the scrubber)."""
    for grant in KR_GRANTS:
        assert (PROJECT_ROOT / grant.path).is_file(), grant.path
        assert ".cache/kr-design" in grant.document, grant
        assert grant.reason.strip(), grant


def test_the_kraken_build_adds_exactly_its_pinned_restricted_grants() -> None:
    """The restricted rows KR_GRANTS adds (by identity against every earlier table) are exactly
    PINNED_KR_RESTRICTED, in order: none after KR0; after KR4 the two SCOPE-STREAM rows of the
    scrubber, so nothing that trades is granted."""
    earlier = PHASE_2_GRANTS + PHASE_3_GRANTS + PHASE_4_GRANTS + MV_GRANTS + SB_GRANTS
    added = new_restricted_grants(earlier, KR_GRANTS)
    assert [(grant.path, grant.rule, grant.detail) for grant in added] == list(PINNED_KR_RESTRICTED)
    assert {grant.rule for grant in added} <= {"SCOPE-STREAM"}  # task KR4: redaction rows only


def test_the_kraken_stream_exceptions_are_exactly_the_pinned_rows_of_the_kraken_table() -> None:
    """KR AMENDMENT 2026-10-23: the raw SCOPE-STREAM tripwire exempts only rows of KR_GRANTS
    themselves (by identity) that PINNED_KR_STREAM pins, in order; every SCOPE-STREAM row of
    KR_GRANTS is pinned (none is a plain grant the raw tripwire would ignore), and each pinned row
    is also a pinned restricted row."""
    exempt = pinned_kraken_stream_grants()
    assert [(grant.path, grant.rule, grant.detail) for grant in exempt] == list(PINNED_KR_STREAM)
    assert all(any(grant is owned for owned in KR_GRANTS) for grant in exempt)
    stream_rows = [grant for grant in KR_GRANTS if grant.rule == "SCOPE-STREAM"]
    assert len(stream_rows) == len(exempt)
    assert all(row is grant for row, grant in zip(stream_rows, exempt, strict=True))
    assert set(PINNED_KR_STREAM) <= set(PINNED_KR_RESTRICTED)


def test_each_pinned_kraken_stream_row_hides_exactly_one_finding() -> None:
    """A redaction grant cannot also hide a second use of its field in a private frame."""
    exempt = pinned_kraken_stream_grants()
    paths = sorted({PROJECT_ROOT / grant.path for grant in exempt})
    findings = scan_files(scan_scope_law, paths)
    for grant in exempt:
        assert sum(grant.matches(finding) for finding in findings) == 1, grant.detail


def test_no_table_but_the_pinned_kraken_rows_holds_a_stream_grant() -> None:
    """Retain Kraken identity; Phase5 type rows and exact SI4 signing rows are additional."""
    exempt = pinned_kraken_stream_grants()
    phase5 = tuple(grant for grant in PHASE_5_GRANTS if grant.rule == "SCOPE-STREAM")
    assert tuple((grant.path, grant.rule, grant.detail) for grant in phase5) == (
        ("src/trader_domain/user_events.py", "SCOPE-STREAM", "identifier ListenKeyExpired"),
        ("src/trader_domain/user_events.py", "SCOPE-STREAM", "literal 'ListenKeyExpired'"),
        ("src/trader_domain/user_events.py", "SCOPE-STREAM", "literal 'listenKeyExpired'"),
    )
    _assert_e1_expiry_notification_context(_e1_expiry_source())
    safe_box = pinned_safe_box_signing_stream_grants()
    all_rows = [grant for grant in ALL_GRANTS if grant.rule == "SCOPE-STREAM"]
    rows = [row for row in all_rows if not any(row is owned for owned in phase5 + safe_box)]
    assert len(rows) == len(exempt)
    assert all(any(row is grant for grant in exempt) for row in rows)
    assert len(all_rows) == len(rows) + len(phase5) + len(safe_box)
    assert all(sum(row is owned for row in all_rows) == 1 for owned in phase5 + safe_box)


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
    assert _may_hold_code("trader.execution")  # E0 opens its home with no grant.


# --- the early brain (.cache/brain-design/PLAN.md, tasks B6/B13): its packages and grants ------


def test_the_early_brain_grants_name_a_file_that_exists_and_the_plan() -> None:
    """Vacuously true while EARLY_BRAIN_GRANTS is empty; binds every row a brain task appends."""
    for grant in EARLY_BRAIN_GRANTS:
        assert (PROJECT_ROOT / grant.path).is_file(), grant.path
        assert ".cache/brain-design" in grant.document, grant
        assert grant.reason.strip(), grant


def test_the_early_brain_adds_exactly_its_pinned_restricted_grants() -> None:
    """The restricted rows EARLY_BRAIN_GRANTS adds (by identity against every earlier table,
    the Kraken table included) are exactly PINNED_BRAIN_RESTRICTED, in order: empty until task
    B6 lands its spawner row."""
    earlier = PHASE_2_GRANTS + PHASE_3_GRANTS + PHASE_4_GRANTS + MV_GRANTS + SB_GRANTS + KR_GRANTS
    added = new_restricted_grants(earlier, EARLY_BRAIN_GRANTS)
    assert [(grant.path, grant.rule, grant.detail) for grant in added] == list(
        PINNED_BRAIN_RESTRICTED
    )


def test_the_early_brain_packages_are_new_exist_and_name_the_plan() -> None:
    assert not EARLY_BRAIN_PACKAGES & BEFORE_BRAIN_PACKAGES
    assert set(_packages()) >= EARLY_BRAIN_PACKAGES
    assert all(_may_hold_code(name) for name in EARLY_BRAIN_PACKAGES)
    for name in EARLY_BRAIN_PACKAGES:
        text = (SRC_ROOT / name.replace(".", "/") / "__init__.py").read_text(encoding="utf-8")
        assert BRAIN_PLAN in text, name
        assert not names_phase(text, 1), name
    # B6 owns supervisor; Phase 5 already owns execution. Brain cannot claim either core home.
    assert "trader.execution" in PHASE_5_PACKAGES
    assert not {"trader.execution", "trader.agent"} & EARLY_BRAIN_PACKAGES
    assert "trader.agent.brain" in EARLY_BRAIN_PACKAGES
    assert _may_hold_code("trader_harness.supervisor")


def test_phase18_obs_package_exists_and_names_its_plan() -> None:
    assert PHASE_18_PACKAGES.isdisjoint(BEFORE_PHASE_10_PACKAGES)
    assert set(_packages()) >= PHASE_18_PACKAGES
    assert all(_may_hold_code(name) for name in PHASE_18_PACKAGES)
    for name in PHASE_18_PACKAGES:
        text = (SRC_ROOT / name.replace(".", "/") / "__init__.py").read_text(encoding="utf-8")
        assert ".cache/p17-design/PLAN.md" in text, name
        assert not names_phase(text, 1), name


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


def _e1_expiry_source() -> str:
    return (PROJECT_ROOT / "src/trader_domain/user_events.py").read_text(encoding="utf-8")


def _assert_e1_expiry_classes(module: ast.Module) -> dict[str, ast.ClassDef]:
    expected = ast.parse(
        """class _EventRecord(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, revalidate_instances="always"
    )
class EventStamp(_EventRecord):
    scope: VenueScope
    received_mono_ns: NonNegativeInt
    received_utc_ns: NonNegativeInt
    event_time_ms: TimeMs | None
    transaction_time_ms: TimeMs | None
class ListenKeyExpired(_EventRecord):
    kind: Literal["listenKeyExpired"]
    stamp: EventStamp
"""
    )
    classes = {}
    for shape in expected.body:
        assert isinstance(shape, ast.ClassDef)
        matches = [
            n for n in ast.walk(module) if isinstance(n, ast.ClassDef) and n.name == shape.name
        ]
        assert len(matches) == 1, "one top-level expiry type"
        assert matches[0] in module.body, "one top-level expiry type"
        actual = deepcopy(matches[0])
        if ast.get_docstring(actual) is not None:
            actual.body = actual.body[1:]
        assert ast.dump(actual) == ast.dump(shape), "exact frozen expiry class/base/stamp"
        classes[shape.name] = matches[0]
    return classes


def _assert_e1_expiry_inert_annotation(annotation: ast.expr | None) -> None:
    if annotation is None:
        return
    inert = (ast.Name, ast.Load, ast.Subscript, ast.Tuple, ast.Constant, ast.BinOp, ast.BitOr)
    assert all(isinstance(node, inert) for node in ast.walk(annotation)), (
        "no evaluated type expression"
    )


def _assert_e1_expiry_method_frontier(method: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
    """Definition-time expressions only; frozen legal validator bodies remain unexamined."""
    allowed = {
        "_detach_key",
        "_scope_matches_key",
        "_position_scopes_match",
        "_symbol_scope_matches",
        "_detach_close_info",
        "_no_invented_native_times",
    }
    assert method.name in allowed, "only frozen validator names; no definition-time class hooks"
    assert not method.args.defaults, "no evaluated method defaults"
    assert all(value is None for value in method.args.kw_defaults), "no evaluated keyword defaults"
    for argument in (*method.args.posonlyargs, *method.args.args, *method.args.kwonlyargs):
        _assert_e1_expiry_inert_annotation(argument.annotation)
    _assert_e1_expiry_inert_annotation(method.returns)
    for decorator in method.decorator_list:
        if isinstance(decorator, ast.Name):
            assert decorator.id == "classmethod", "canonical builtin method decorator"
            continue
        assert isinstance(decorator, ast.Call)
        assert isinstance(decorator.func, ast.Name)
        assert decorator.func.id in {"field_validator", "model_validator"}
        assert all(isinstance(value, ast.Constant) for value in decorator.args)
        assert all(keyword.arg is not None for keyword in decorator.keywords)
        assert all(isinstance(keyword.value, ast.Constant) for keyword in decorator.keywords)


def _assert_e1_expiry_class_frontier(module: ast.Module) -> None:
    """No import-time class execution may mutate the protected schema bindings."""
    bases = {"BaseModel", "_EventRecord", "_InstrumentRecord", "_InstrumentEvent", "StrEnum"}
    for cls in (node for node in module.body if isinstance(node, ast.ClassDef)):
        assert not cls.decorator_list, "no evaluated class decorators"
        assert not cls.keywords, "no custom metaclass or class keyword execution"
        assert len(cls.bases) == 1
        assert isinstance(cls.bases[0], ast.Name)
        assert cls.bases[0].id in bases
        for statement in cls.body:
            if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
                _assert_e1_expiry_method_frontier(statement)
            elif isinstance(statement, ast.AnnAssign):
                assert isinstance(statement.target, ast.Name)
                assert statement.value is None, "required typed fields only"
                _assert_e1_expiry_inert_annotation(statement.annotation)
            elif isinstance(statement, ast.Assign):
                assert all(isinstance(target, ast.Name) for target in statement.targets), (
                    "no class attribute/subscript mutation"
                )
                if cls.name == "_EventRecord":
                    assert len(statement.targets) == 1
                    assert isinstance(statement.targets[0], ast.Name)
                    assert statement.targets[0].id == "model_config"
                    # The earlier whole-class AST pin validates this exact ConfigDict call.
                else:
                    assert cls.name == "StreamStateCause", "no executable class assignments"
                    assert isinstance(statement.value, ast.Constant)
                    assert isinstance(statement.value.value, str)
            else:
                assert isinstance(statement, ast.Expr)
                assert isinstance(statement.value, ast.Constant)
                assert isinstance(statement.value.value, str), "only inert class docstrings"


def _assert_e1_expiry_binding_surface(module: ast.Module, protected: set[str]) -> None:
    """Reject non-Name binders and executable module mutations as well as normal stores."""
    for node in ast.walk(module):
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            assert not protected.intersection(node.names), "no declared type rebinding"
        if isinstance(
            node,
            (
                ast.ExceptHandler,
                ast.MatchAs,
                ast.MatchStar,
                ast.MatchMapping,
                ast.TypeVar,
                ast.ParamSpec,
                ast.TypeVarTuple,
            ),
        ):
            names = {
                v
                for key, v in ast.iter_fields(node)
                if key in {"name", "rest"} and isinstance(v, str)
            }
            assert not protected.intersection(names), "no indirect type binding"
    for statement in module.body:
        declarative = isinstance(
            statement, (ast.Import, ast.ImportFrom, ast.ClassDef, ast.TypeAlias)
        )
        export = (
            isinstance(statement, ast.Assign)
            and len(statement.targets) == 1
            and isinstance(statement.targets[0], ast.Name)
            and statement.targets[0].id == "__all__"
        )
        docstring = (
            isinstance(statement, ast.Expr)
            and isinstance(statement.value, ast.Constant)
            and isinstance(statement.value.value, str)
        )
        assert declarative or export or docstring, "no executable module binding surface"


def _assert_e1_expiry_type_bindings(module: ast.Module) -> None:
    owners = {
        "Literal": "typing",
        "Annotated": "typing",
        "BaseModel": "pydantic",
        "ConfigDict": "pydantic",
        "Field": "pydantic",
        "VenueScope": "trader_domain.venue_models",
        "TimeMs": "trader_domain.exchange_models",
        "NonNegativeInt": "trader_domain.exchange_models",
        "field_validator": "pydantic",
        "model_validator": "pydantic",
        "StrEnum": "enum",
    }
    for name, owner in owners.items():
        matches = [
            (n, alias)
            for n in ast.walk(module)
            if isinstance(n, (ast.Import, ast.ImportFrom))
            for alias in n.names
            if (alias.asname or alias.name.split(".", 1)[0]) == name
        ]
        assert len(matches) == 1, "one canonical expiry type import"
        node, alias = matches[0]
        assert isinstance(node, ast.ImportFrom)
        assert node in module.body
        assert node.level == 0
        assert node.module == owner
        assert alias.name == name
        assert alias.asname is None, "canonical expiry type binding"
    own = {
        "_EventRecord",
        "_InstrumentRecord",
        "_InstrumentEvent",
        "EventStamp",
        "ListenKeyExpired",
        "OrderEvent",
        "AlgoEvent",
        "AccountEvent",
        "ConfigEvent",
        "MarginCallEvent",
        "TradeLiteHint",
        "StreamState",
    }
    protected = set(owners) | own | {"UserEvent", "__all__", "classmethod"}
    _assert_e1_expiry_binding_surface(module, protected)
    _assert_e1_expiry_class_frontier(module)
    assert not any(
        alias.name == "*"
        or (alias.asname or alias.name.split(".", 1)[0])
        in own | {"UserEvent", "__all__", "classmethod"}
        for node in ast.walk(module)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    ), "no wildcard or expiry declaration import rebinding"
    allowed_stores = {
        id(n.name) for n in module.body if isinstance(n, ast.TypeAlias) and n.name.id == "UserEvent"
    }
    allowed_stores.update(
        id(t)
        for n in module.body
        if isinstance(n, ast.Assign)
        for t in n.targets
        if isinstance(t, ast.Name) and t.id == "__all__"
    )
    assert not any(
        isinstance(n, ast.Name)
        and isinstance(n.ctx, (ast.Store, ast.Del))
        and n.id in protected
        and id(n) not in allowed_stores
        for n in ast.walk(module)
    ), "no expiry type rebinding"
    assert not any(isinstance(n, ast.arg) and n.arg in protected for n in ast.walk(module)), (
        "no expiry type parameter shadowing"
    )
    for name in set(owners) | own | {"UserEvent", "classmethod"}:
        definitions = [
            n
            for n in ast.walk(module)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and n.name == name
        ]
        assert len(definitions) == (1 if name in own else 0), "one native type declaration"
        assert all(n in module.body and isinstance(n, ast.ClassDef) for n in definitions)


def _e1_expiry_identifier_nodes(module: ast.Module) -> list[ast.AST]:
    fields = {"name", "id", "attr", "arg", "asname", "module", "rest"}
    matches = []
    for node in ast.walk(module):
        names = [v for field, v in ast.iter_fields(node) if field in fields and isinstance(v, str)]
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            names.extend(node.names)
        if isinstance(node, ast.MatchClass):
            names.extend(node.kwd_attrs)
        if "ListenKeyExpired" in names:
            matches.append(node)
    return matches


def _assert_e1_expiry_notification_context(source: str) -> None:
    module = ast.parse(source)
    classes = _assert_e1_expiry_classes(module)
    _assert_e1_expiry_type_bindings(module)
    exports = [
        n
        for n in module.body
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "__all__" for t in n.targets)
    ]
    assert len(exports) == 1
    assert len(exports[0].targets) == 1
    values = exports[0].value
    assert isinstance(values, ast.Tuple)
    assert all(isinstance(n, ast.Constant) and isinstance(n.value, str) for n in values.elts)
    exported = [
        n for n in values.elts if isinstance(n, ast.Constant) and n.value == "ListenKeyExpired"
    ]
    assert len(exported) == 1, "one literal expiry export"
    aliases = [
        n for n in ast.walk(module) if isinstance(n, ast.TypeAlias) and n.name.id == "UserEvent"
    ]
    assert len(aliases) == 1
    assert aliases[0] in module.body
    expected = ast.parse("""type UserEvent = Annotated[
    OrderEvent | AlgoEvent | AccountEvent | ConfigEvent | MarginCallEvent
    | TradeLiteHint | ListenKeyExpired | StreamState, Field(discriminator="kind")]
""").body[0]
    assert ast.dump(aliases[0]) == ast.dump(expected), "exact eight-variant event union"
    references = [
        n for n in ast.walk(aliases[0]) if isinstance(n, ast.Name) and n.id == "ListenKeyExpired"
    ]
    assert len(references) == 1
    assert isinstance(references[0].ctx, ast.Load)
    notification = classes["ListenKeyExpired"]
    assert {id(n) for n in _e1_expiry_identifier_nodes(module)} == {
        id(notification),
        id(references[0]),
    }, "only declaration and union identifier roles"
    kind = next(
        n
        for n in notification.body
        if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == "kind"
    )
    assert isinstance(kind.annotation, ast.Subscript)
    assert isinstance(kind.annotation.slice, ast.Constant)
    expected_raw = sorted(
        [
            (exported[0].lineno, "literal 'ListenKeyExpired'"),
            (notification.lineno, "identifier ListenKeyExpired"),
            (kind.annotation.slice.lineno, "literal 'listenKeyExpired'"),
            (references[0].lineno, "identifier ListenKeyExpired"),
        ]
    )
    actual = scan_scope_law(module, "src/trader_domain/user_events.py")
    assert sorted((f.line, f.detail) for f in actual if f.rule == "SCOPE-STREAM") == expected_raw, (
        "four actual private-word findings at exact type roles only"
    )


@pytest.mark.parametrize("formatting", ["original", "unparsed"])
def test_e1_expiry_stream_grants_cover_only_the_actual_frozen_type_context(formatting: str) -> None:
    source = _e1_expiry_source()
    if formatting == "unparsed":
        source = ast.unparse(ast.parse(source)) + "\n"
    _assert_e1_expiry_notification_context(source)


def _e1_expiry_fault(source: str, fault: str) -> str:
    class_additions = {
        "class-global-field": (
            "\n"
            "class _ExpiryBindingMutation(_EventRecord):\n"
            '    globals()["Field"] = lambda *args, **kwargs: None\n'
        ),
        "class-model-config": (
            "\n"
            "class _ExpirySchemaMutation(_EventRecord):\n"
            '    _EventRecord.model_config["frozen"] = False\n'
        ),
        "class-call": (
            "\n"
            "class _ExpiryBindingMutation(_EventRecord):\n"
            '    setattr(_EventRecord, "model_config", {})\n'
        ),
    }
    class_changes = {
        "class-init-subclass-hook": (
            "class _InstrumentRecord(_EventRecord):",
            (
                "class _InstrumentRecord(_EventRecord):\n"
                "    def __init_subclass__(cls):\n"
                '        globals()["Field"] = lambda *args, **kwargs: None'
            ),
        ),
        "existing-class-subscript": (
            "class _InstrumentRecord(_EventRecord):",
            (
                "class _InstrumentRecord(_EventRecord):\n"
                '    globals()["Field"] = lambda *args, **kwargs: None'
            ),
        ),
        "class-field-default": ("    asset: Text\n", "    asset: Text = change_schema()\n"),
        "class-annotation-call": ("    asset: Text\n", "    asset: change_schema()\n"),
        "class-method-default": (
            "def _detach_key(cls, value: InstrumentKey)",
            "def _detach_key(cls, value: InstrumentKey = change_schema())",
        ),
        "class-method-decorator": (
            '    @field_validator("key")',
            '    @change_schema()\n    @field_validator("key")',
        ),
        "class-metaclass": (
            "class _InstrumentRecord(_EventRecord):",
            "class _InstrumentRecord(_EventRecord, metaclass=change_schema()):",
        ),
        "class-base-call": (
            "class _InstrumentRecord(_EventRecord):",
            "class _InstrumentRecord(change_schema()):",
        ),
    }
    if fault in class_additions:
        return source.replace("type UserEvent =", class_additions[fault] + "\ntype UserEvent =", 1)
    if fault in class_changes:
        old, new = class_changes[fault]
        assert old in source
        return source.replace(old, new, 1)
    before, body = source.split("class ListenKeyExpired(_EventRecord):", 1)
    declaration, after = body.split("class StreamStateCause", 1)
    local = {
        "kind-default": (
            'kind: Literal["listenKeyExpired"]',
            'kind: Literal["listenKeyExpired"] = "listenKeyExpired"',
        ),
        "stamp-default": ("stamp: EventStamp", "stamp: EventStamp = Field(default=None)"),
        "stamp-optional": ("stamp: EventStamp", "stamp: EventStamp | None"),
        "extra-credential-field": ("stamp: EventStamp", "stamp: EventStamp\n    listen_key: str"),
        "method": (
            "stamp: EventStamp",
            "stamp: EventStamp\n    def send(self): return post_private()",
        ),
    }
    if fault in local:
        old, new = local[fault]
        assert old in declaration
        return (
            before
            + "class ListenKeyExpired(_EventRecord):"
            + declaration.replace(old, new, 1)
            + "class StreamStateCause"
            + after
        )
    replacements = {
        "other-base": (
            "class ListenKeyExpired(_EventRecord):",
            "class ListenKeyExpired(BaseModel):",
        ),
        "mutable-base": ('extra="forbid", frozen=True', 'extra="forbid", frozen=False'),
        "stamp-time-default": (
            "received_mono_ns: NonNegativeInt",
            "received_mono_ns: NonNegativeInt = 0",
        ),
        "union-any": ("    | ListenKeyExpired\n", "    | object\n"),
        "union-discriminator": ('Field(discriminator="kind")', 'Field(discriminator="stamp")'),
        "foreign-field-binding": ("    Field,\n", "    Field as ForeignField,\n"),
        "decorator": (
            "class ListenKeyExpired(_EventRecord):",
            "@decorate_expiry\nclass ListenKeyExpired(_EventRecord):",
        ),
    }
    if fault in replacements:
        old, new = replacements[fault]
        assert old in source
        return source.replace(old, new, 1)
    additions = {
        "payload": '\nframe = {"event": "listenKeyExpired"}\n',
        "folded-payload": '\nframe = {"event": "listen" + "KeyExpired"}\n',
        "fstring-payload": '\nframe = f"listenKeyExpired{suffix}"\n',
        "call-literal": '\nhandle_event("listenKeyExpired")\n',
        "constructor": "\nnotification = ListenKeyExpired()\n",
        "duplicate-class": "\nclass ListenKeyExpired(_EventRecord): pass\n",
        "identifier-import": "\nfrom somewhere import ListenKeyExpired\n",
        "identifier-store": "\nListenKeyExpired = OtherType\n",
        "literal-rebind": "\nLiteral = OtherType\n",
        "base-rebind": "\nBaseModel = OtherType\n",
        "field-rebind": "\nField = OtherType\n",
        "parameter-shadow": "\ndef change(Literal): return Literal\n",
        "except-shadow": "\ntry:\n    do_something()\nexcept Exception as Literal:\n    pass\n",
        "match-shadow": '\nmatch value:\n    case {"Literal": Literal}: pass\n',
        "dynamic-rebind": '\nglobals()["Literal"] = OtherType\n',
    }
    assert fault in additions
    return source + additions[fault]


@pytest.mark.parametrize(
    "fault",
    [
        "kind-default",
        "stamp-default",
        "stamp-optional",
        "extra-credential-field",
        "method",
        "other-base",
        "mutable-base",
        "stamp-time-default",
        "union-any",
        "union-discriminator",
        "foreign-field-binding",
        "decorator",
        "payload",
        "folded-payload",
        "fstring-payload",
        "call-literal",
        "constructor",
        "duplicate-class",
        "identifier-import",
        "identifier-store",
        "literal-rebind",
        "base-rebind",
        "field-rebind",
        "parameter-shadow",
        "except-shadow",
        "match-shadow",
        "dynamic-rebind",
        "class-init-subclass-hook",
        "class-global-field",
        "class-model-config",
        "class-call",
        "existing-class-subscript",
        "class-field-default",
        "class-annotation-call",
        "class-method-default",
        "class-method-decorator",
        "class-metaclass",
        "class-base-call",
    ],
)
def test_e1_expiry_name_grants_cannot_hide_payload_execution_or_type_shadowing(fault: str) -> None:
    source = _e1_expiry_source()
    changed = _e1_expiry_fault(source, fault)
    assert changed != source
    with pytest.raises(AssertionError):
        _assert_e1_expiry_notification_context(changed)


@pytest.mark.parametrize(
    "extra",
    [
        'key = vault.fetch("listenKey")\n',
        'vault.store("listenKey", value)\n',
        'transport.request("POST", "/fapi/v1/listenKey")\n',
        'transport.request("PUT", "/fapi/v1/listenKey")\n',
    ],
)
def test_e1_expiry_type_rows_never_grant_real_listen_key_reads_writes_or_http(extra: str) -> None:
    source = _e1_expiry_source()
    changed = source + "\n" + extra
    findings = scan_scope_law(ast.parse(changed), "src/trader_domain/user_events.py")
    rows = tuple(g for g in PHASE_5_GRANTS if g.rule == "SCOPE-STREAM")
    assert [f for f in apply_grants(findings, rows) if f.rule == "SCOPE-STREAM"]
    with pytest.raises(AssertionError):
        _assert_e1_expiry_notification_context(changed)


def test_e1_expiry_stream_rows_cannot_be_copied_to_another_file() -> None:
    findings = scan_scope_law(ast.parse(_e1_expiry_source()), "src/trader_domain/copied_event.py")
    rows = tuple(g for g in PHASE_5_GRANTS if g.rule == "SCOPE-STREAM")
    stream = [f for f in findings if f.rule == "SCOPE-STREAM"]
    assert len(stream) == 4
    assert apply_grants(stream, rows) == stream


def test_linux_port_grants_are_exactly_the_single_literal_file_vault_import() -> None:
    """Independent literal: a second row or a changed capability is a failure."""
    assert len(LINUX_PORT_GRANTS) == 1
    assert [
        (row.path, row.rule, row.detail, row.document, row.reason) for row in LINUX_PORT_GRANTS
    ] == [
        (
            "src/trader/admin/vault/fileformat.py",
            "SCOPE-CRED",
            "imports cryptography",
            (
                "readme-answers 2026-10-15 'Windows dropped' and 'Linux port approvals'; "
                "RULES-PRECEDENCE M§56 amendment; ARCHITECTURE AR-P-02"
            ),
            "AES-256-GCM sealing of the encrypted local vault",
        )
    ]


def test_linux_port_grant_is_live_and_used_once_by_the_real_scope_tables() -> None:
    row = LINUX_PORT_GRANTS[0]
    assert (PROJECT_ROOT / row.path).is_file()
    assert sum(grant is row for grant in ALL_GRANTS) == 1
    assert tuple(grant for grant in ALL_GRANTS if grant.path == row.path) == (row,)
    assert all(grant is not row for grant in PHASE_2_GRANTS + PHASE_3_GRANTS)
    assert row.document.strip()
    assert row.reason.strip()


def test_linux_runtime_opens_only_the_named_service_package() -> None:
    assert frozenset({"trader.sys.service"}) == LINUX_RUNTIME_PACKAGES
    assert not LINUX_RUNTIME_PACKAGES & BEFORE_LINUX_RUNTIME_PACKAGES
    assert set(_packages()) >= LINUX_RUNTIME_PACKAGES
    assert _may_hold_code("trader.sys.service")
    assert not _may_hold_code("trader.sys")
    text = (SRC_ROOT / "trader/sys/service/__init__.py").read_text(encoding="utf-8")
    assert ".cache/linux-design/PLAN.md" in text
    assert "L8" in text


def test_linux_runtime_has_exact_local_network_grants_and_no_other_capability() -> None:
    rows = [(row.path, row.rule, row.detail) for row in RUNTIME_GRANTS]
    assert rows == [
        ("src/trader/sys/service/server.py", "SCOPE-NET", "imports socket"),
        ("src/trader/sys/service/server.py", "SCOPE-NET", "calls open_unix_connection"),
        ("src/trader/sys/service/server.py", "SCOPE-NET", "calls start_unix_server"),
    ]
    assert new_restricted_grants(BEFORE_LINUX_RUNTIME_GRANTS, RUNTIME_GRANTS) == []
    for row in RUNTIME_GRANTS:
        assert (PROJECT_ROOT / row.path).is_file()
        assert row.document == ".cache/linux-design/PLAN.md L8; Linux-only runtime decision"
        assert row.reason.strip()
        assert sum(grant is row for grant in ALL_GRANTS) == 1
    assert {row.rule for row in RUNTIME_GRANTS} == {"SCOPE-NET"}


def test_relocated_marketcheck_keeps_the_phase_3_capability_boundary() -> None:
    from tests.architecture.rules.scope import PHASE_3_PATH_PREFIXES  # noqa: PLC0415

    assert PHASE_3_PATH_PREFIXES == (
        "src/trader/marketdata/",
        "src/trader/sys/marketcheck/",
        "src/trader/admin/ctl/marketcheck/",
    )
    assert "trader.admin.ctl.marketcheck" in PHASE_3_PACKAGES
    assert "trader.sys.marketcheck" in PHASE_3_PACKAGES


def test_phase_10_opens_exactly_its_pure_packages_and_phase_11_adds_none() -> None:
    assert {"trader.intel", "trader.plans"} == PHASE_10_PACKAGES
    assert frozenset() == PHASE_11_PACKAGES
    assert not PHASE_10_PACKAGES & BEFORE_PHASE_10_PACKAGES
    assert not PHASE_11_PACKAGES & (BEFORE_PHASE_10_PACKAGES | PHASE_10_PACKAGES)
    assert set(_packages()) >= PHASE_10_PACKAGES
    for name in PHASE_10_PACKAGES:
        source = (_packages()[name] / "__init__.py").read_text(encoding="utf-8")
        assert names_phase(source, 10), name
        assert _may_hold_code(name), name


def test_phase_10_and_11_add_no_restricted_grants() -> None:
    assert PHASE_10_GRANTS == PHASE_11_GRANTS == ()
    assert new_restricted_grants(BEFORE_PHASE_10_GRANTS, PHASE_10_GRANTS + PHASE_11_GRANTS) == []


def test_phase_10_and_11_grants_name_their_existing_file_and_owner() -> None:
    for grants, owner in ((PHASE_10_GRANTS, "AR-P-10"), (PHASE_11_GRANTS, "AR-P-11")):
        for grant in grants:
            assert (PROJECT_ROOT / grant.path).is_file(), grant.path
            assert owner in grant.document
            assert grant.rule not in {
                "SCOPE-TRADE",
                "SCOPE-CRED",
                "SCOPE-PROC",
                "SCOPE-NET",
                "SCOPE-URL",
                "SCOPE-STREAM",
            }


def _assert_si4_signing_vocabulary_occurrences(findings: list[Violation]) -> None:
    """Nine literal identities own exactly twelve existing pure-signing occurrences."""
    expected = (
        ("src/trader_safebox/sign/__init__.py", "SCOPE-STREAM", "literal 'DELETE'", 1),
        ("src/trader_safebox/sign/__init__.py", "SCOPE-STREAM", "literal 'POST'", 1),
        ("src/trader_safebox/sign/__init__.py", "SCOPE-STREAM", "literal 'PUT'", 1),
        ("src/trader_safebox/sign/bybit.py", "SCOPE-STREAM", "literal 'POST'", 2),
        ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/derivatives/api/v3/'", 1),
        ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/api/auth/v1/'", 1),
        ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/api/history/v3/'", 3),
        ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/api/auth/v1'", 1),
        ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/api/history/v3'", 1),
    )
    paths = {row[0] for row in expected}
    actual = sorted(
        (finding.path, finding.rule, finding.detail)
        for finding in findings
        if finding.path in paths and finding.rule == "SCOPE-STREAM"
    )
    wanted = sorted(
        (path, rule, detail) for path, rule, detail, count in expected for _ in range(count)
    )
    assert actual == wanted


def test_si4_signing_vocabulary_has_exact_identity_and_occurrences() -> None:
    """Independent literal pin and actual scanner counts; no general SafeBox exemption."""
    assert PINNED_SB_SIGNING_STREAM == (
        ("src/trader_safebox/sign/__init__.py", "SCOPE-STREAM", "literal 'DELETE'"),
        ("src/trader_safebox/sign/__init__.py", "SCOPE-STREAM", "literal 'POST'"),
        ("src/trader_safebox/sign/__init__.py", "SCOPE-STREAM", "literal 'PUT'"),
        ("src/trader_safebox/sign/bybit.py", "SCOPE-STREAM", "literal 'POST'"),
        ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/derivatives/api/v3/'"),
        ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/api/auth/v1/'"),
        ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/api/history/v3/'"),
        ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/api/auth/v1'"),
        ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/api/history/v3'"),
    )
    owned = pinned_safe_box_signing_stream_grants()
    assert tuple((row.path, row.rule, row.detail) for row in owned) == PINNED_SB_SIGNING_STREAM
    assert len(owned) == 9
    assert all(sum(row is grant for grant in SB_GRANTS) == 1 for row in owned)
    paths = sorted({PROJECT_ROOT / row.path for row in owned})
    _assert_si4_signing_vocabulary_occurrences(scan_files(scan_scope_law, paths))


@pytest.mark.parametrize(
    "fault", ["copied-row", "foreign-path", "unpinned-row", "extra-http-call", "removed-literal"]
)
def test_si4_signing_vocabulary_rejects_grant_and_occurrence_expansion(fault: str) -> None:
    """Copied/foreign rows and a new HTTP use cannot inherit the pure signer vocabulary."""
    owned = pinned_safe_box_signing_stream_grants()
    original = owned[1]
    assert original.detail == "literal 'POST'"
    if fault in {"copied-row", "foreign-path", "unpinned-row"}:
        path = original.path if fault != "foreign-path" else "src/trader/other.py"
        detail = original.detail if fault != "unpinned-row" else "literal 'UNPINNED'"
        candidate = Grant(path, original.rule, detail, original.document, original.reason)
        assert candidate is not original
        assert pinned_safe_box_signing_stream_grants((candidate,)) == ()
        return
    paths = sorted({PROJECT_ROOT / row.path for row in owned})
    target = "src/trader_safebox/sign/__init__.py"
    text = (PROJECT_ROOT / target).read_text(encoding="utf-8")
    if fault == "extra-http-call":
        changed = text + '\nwriter.request("POST", "/orders")\n'
    else:
        changed = text.replace('"GET", "POST", "PUT", "DELETE"', '"GET", "PUT", "DELETE"', 1)
    assert changed != text
    findings = scan_files(scan_scope_law, [path for path in paths if path != PROJECT_ROOT / target])
    findings += scan_scope_law(ast.parse(changed), target)
    with pytest.raises(AssertionError):
        _assert_si4_signing_vocabulary_occurrences(findings)
