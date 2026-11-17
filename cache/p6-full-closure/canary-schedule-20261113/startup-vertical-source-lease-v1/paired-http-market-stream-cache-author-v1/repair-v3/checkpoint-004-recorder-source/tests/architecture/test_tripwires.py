"""Boundary test, part 3: static tripwires over the real tree (Step 1b scope law and code rules).

Each test scans real files with a rule from ``tests/architecture/rules`` and fails with the list
of findings (``path:line [rule] detail``). The rules themselves are proven able to fail by
``tests/unit/boundary``. Every scan also proves it looked at something, so a wrong path or an
empty glob cannot turn a tripwire into a green no-op.
"""

import ast
import re
from copy import deepcopy
from pathlib import Path
from types import CodeType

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
    PHASE_19_GRANTS,
    PHASE_19_PACKAGES,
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
from tests.architecture.rules.scope_mv import (
    MV_GRANTS,
    MV_PACKAGES,
    MV_PLAN,
    PINNED_MV_RESTRICTED,
    pinned_mv_stream_grants,
)
from tests.architecture.rules.scope_portal import (
    EARLY_PORTAL_GRANTS,
    EARLY_PORTAL_PACKAGES,
    EARLY_PORTAL_PLANS,
    PINNED_PORTAL_DISABLE_METHODS,
    PINNED_PORTAL_HTTP_STREAM,
    PORTAL_APP_GRANTS,
    PORTAL_CORE_GRANTS,
    PORTAL_DISABLE_GRANTS,
    PORTAL_HTTP_GRANTS,
    pinned_portal_http_stream_grants,
)
from tests.architecture.rules.scope_sb import (
    PINNED_SB_CONSENT_STREAM,
    PINNED_SB_GATE_STREAM,
    PINNED_SB_GUARD_STREAM,
    PINNED_SB_PAGE_STREAM,
    PINNED_SB_RESTRICTED,
    PINNED_SB_SIGNING_STREAM,
    SB_GRANTS,
    SB_PACKAGES,
    SB_PLAN,
    pinned_safe_box_consent_stream_grants,
    pinned_safe_box_gate_stream_grants,
    pinned_safe_box_guard_stream_grants,
    pinned_safe_box_page_stream_grants,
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
# Phase 6 Linux L12 / brain B11: exact local operator pairing networking only.
BEFORE_EARLY_PORTAL_PACKAGES = CODE_PACKAGES
BEFORE_EARLY_PORTAL_GRANTS = ALL_GRANTS
CODE_PACKAGES |= EARLY_PORTAL_PACKAGES
ALL_GRANTS += PORTAL_HTTP_GRANTS
ALL_GRANTS += EARLY_PORTAL_GRANTS
ALL_GRANTS += PORTAL_CORE_GRANTS
ALL_GRANTS += PORTAL_DISABLE_GRANTS
ALL_GRANTS += PORTAL_APP_GRANTS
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
CODE_PACKAGES |= PHASE_19_PACKAGES
ALL_GRANTS += PHASE_19_GRANTS
# FN15 opens only trader.obs for the bounded secret-sink scanner (.cache/p17-design/PLAN.md).
PHASE_18_PACKAGES = frozenset({"trader.obs"})
CODE_PACKAGES |= PHASE_18_PACKAGES
PINNED_PHASE_5_RESTRICTED: tuple[tuple[str, str, str], ...] = (
    (
        "src/trader/adapters/binance/trade_endpoints.py",
        "SCOPE-STREAM",
        "literal '/dapi/v1/algoOrder'",
    ),
    (
        "src/trader/adapters/binance/trade_endpoints.py",
        "SCOPE-STREAM",
        "literal '/dapi/v1/leverage'",
    ),
    (
        "src/trader/adapters/binance/trade_endpoints.py",
        "SCOPE-STREAM",
        "literal '/dapi/v1/marginType'",
    ),
    ("src/trader/adapters/binance/trade_endpoints.py", "SCOPE-STREAM", "literal '/dapi/v1/order'"),
    (
        "src/trader/adapters/binance/trade_endpoints.py",
        "SCOPE-STREAM",
        "literal '/fapi/v1/algoOrder'",
    ),
    (
        "src/trader/adapters/binance/trade_endpoints.py",
        "SCOPE-STREAM",
        "literal '/fapi/v1/leverage'",
    ),
    (
        "src/trader/adapters/binance/trade_endpoints.py",
        "SCOPE-STREAM",
        "literal '/fapi/v1/marginType'",
    ),
    ("src/trader/adapters/binance/trade_endpoints.py", "SCOPE-STREAM", "literal '/fapi/v1/order'"),
    ("src/trader/adapters/binance/trade_endpoints.py", "SCOPE-STREAM", "literal 'DELETE'"),
    ("src/trader/adapters/binance/trade_endpoints.py", "SCOPE-STREAM", "literal 'POST'"),
    ("src/trader/adapters/binance/trade_endpoints.py", "SCOPE-STREAM", "literal 'PUT'"),
    ("src/trader/adapters/binance/trade_face.py", "SCOPE-TRADE", "defines amend_order"),
    ("src/trader/adapters/binance/trade_face.py", "SCOPE-TRADE", "defines cancel_order"),
    ("src/trader/adapters/binance/trade_face.py", "SCOPE-TRADE", "defines set_leverage"),
    ("src/trader/adapters/binance/trade_face.py", "SCOPE-TRADE", "defines set_margin_type"),
    ("src/trader/adapters/binance/trade_face.py", "SCOPE-TRADE", "defines submit_order"),
    ("src/trader/adapters/paper/venue.py", "SCOPE-STREAM", "identifier ListenKeyExpired"),
    ("src/trader/adapters/paper/venue.py", "SCOPE-STREAM", "literal 'listenKeyExpired'"),
    ("src/trader/adapters/paper/venue.py", "SCOPE-TRADE", "defines amend_order"),
    ("src/trader/adapters/paper/venue.py", "SCOPE-TRADE", "defines cancel_order"),
    ("src/trader/adapters/paper/venue.py", "SCOPE-TRADE", "defines set_leverage"),
    ("src/trader/adapters/paper/venue.py", "SCOPE-TRADE", "defines set_margin_type"),
    ("src/trader/adapters/paper/venue.py", "SCOPE-TRADE", "defines submit_order"),
    ("src/trader/adapters/sim/exchange.py", "SCOPE-LATER", "class SimExchange"),
    ("src/trader/adapters/sim/exchange.py", "SCOPE-STREAM", "identifier LISTENKEY_EXPIRE"),
    ("src/trader/adapters/sim/exchange.py", "SCOPE-STREAM", "identifier ListenKeyExpired"),
    ("src/trader/adapters/sim/exchange.py", "SCOPE-STREAM", "literal 'listenKeyExpired'"),
    ("src/trader/adapters/sim/exchange.py", "SCOPE-TRADE", "defines amend_order"),
    ("src/trader/adapters/sim/exchange.py", "SCOPE-TRADE", "defines cancel_order"),
    ("src/trader/adapters/sim/exchange.py", "SCOPE-TRADE", "defines set_leverage"),
    ("src/trader/adapters/sim/exchange.py", "SCOPE-TRADE", "defines set_margin_type"),
    ("src/trader/adapters/sim/exchange.py", "SCOPE-TRADE", "defines submit_order"),
    ("src/trader/adapters/sim/scripts.py", "SCOPE-STREAM", "identifier LISTENKEY_EXPIRE"),
    ("src/trader/adapters/sim/scripts.py", "SCOPE-STREAM", "literal 'LISTENKEY_EXPIRE'"),
    ("src/trader/admin/api/api.py", "SCOPE-LATER", "class AdminApi"),
    ("src/trader/admin/audit/audit.py", "SCOPE-LATER", "class Audit"),
    ("src/trader/bus/outbox.py", "SCOPE-LATER", "class Bus"),
    ("src/trader/bus/timers.py", "SCOPE-LATER", "class Timers"),
    ("src/trader/execution/dispatch.py", "SCOPE-TRADE", "calls amend_order"),
    ("src/trader/execution/dispatch.py", "SCOPE-TRADE", "calls cancel_order"),
    ("src/trader/execution/dispatch.py", "SCOPE-TRADE", "calls set_leverage"),
    ("src/trader/execution/dispatch.py", "SCOPE-TRADE", "calls set_margin_type"),
    ("src/trader/execution/dispatch.py", "SCOPE-TRADE", "calls submit_order"),
    ("src/trader/execution/ejournal.py", "SCOPE-LATER", "class EmergencyJournal"),
    ("src/trader/execution/engine.py", "SCOPE-LATER", "class ExecEngine"),
    ("src/trader/execution/guard.py", "SCOPE-LATER", "class Guard"),
    ("src/trader/execution/oms.py", "SCOPE-LATER", "class OMS"),
    ("src/trader/recon/recon.py", "SCOPE-LATER", "class Recon"),
    ("src/trader_domain/binance_write.py", "SCOPE-STREAM", "literal 'newOrderRespType'"),
    ("src/trader_domain/exec_journal.py", "SCOPE-STREAM", "literal 'listenkey'"),
    ("src/trader_domain/recon_model.py", "SCOPE-STREAM", "identifier ListenKeyExpired"),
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
    _assert_e2_journal_denylist_context(_e2_journal_source())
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
    fixed occurrences; the independent literal/count checks below reject any expansion. SI5 owns
    the identity-pinned gate I/O rows of sbox's own listenKey and private sessions (ATK-21),
    each at its pinned occurrence count in the gate files only. SI6 owns the identity-pinned
    guard read paths of guard/shell.py (4.5 U20, 4.4 rule 5 (ii)), each at its pinned count.
    """
    findings = scan_files(scan_scope_law, SRC_CODE)
    stream = [finding for finding in findings if finding.rule == "SCOPE-STREAM"]
    _assert_si4_signing_vocabulary_occurrences(stream)
    _assert_si5_gate_stream_occurrences(stream)
    _assert_si7_local_sql_context(
        (SRC_ROOT / "trader_safebox/ledger.py").read_text(encoding="utf-8")
    )
    _assert_si6_guard_stream_occurrences(stream)
    _assert_si8_page_stream_occurrences(stream)
    _assert_l12_http_policy_data_context(
        (SRC_ROOT / "trader_domain/portal_http_prelude.py").read_text(encoding="utf-8"),
        (SRC_ROOT / "trader_dash/security.py").read_text(encoding="utf-8"),
    )
    allowed = (
        pinned_kraken_stream_grants()
        + tuple(grant for grant in PHASE_5_GRANTS if grant.rule == "SCOPE-STREAM")
        + pinned_safe_box_signing_stream_grants()
        + pinned_safe_box_gate_stream_grants()
        + pinned_safe_box_consent_stream_grants()
        + pinned_safe_box_guard_stream_grants()
        + pinned_safe_box_page_stream_grants()
        + pinned_mv_stream_grants()  # MV17/MV18: the write tables' identity-pinned rows
        + pinned_portal_http_stream_grants()  # L12/FN2: exact browser method DATA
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
    # E1 owns five port definitions; E8 owns five keyless builder definitions.
    # E11 adds the five exact token-first native dispatcher call grants.
    assert {
        (grant.path, grant.detail) for grant in PHASE_5_GRANTS if grant.rule == "SCOPE-TRADE"
    } == {
        ("src/trader/execution/dispatch.py", "calls amend_order"),
        ("src/trader/execution/dispatch.py", "calls cancel_order"),
        ("src/trader/execution/dispatch.py", "calls set_leverage"),
        ("src/trader/execution/dispatch.py", "calls set_margin_type"),
        ("src/trader/execution/dispatch.py", "calls submit_order"),
        ("src/trader_domain/venue_ports.py", "defines amend_order"),
        ("src/trader_domain/venue_ports.py", "defines cancel_order"),
        ("src/trader_domain/venue_ports.py", "defines set_leverage"),
        ("src/trader_domain/venue_ports.py", "defines set_margin_type"),
        ("src/trader_domain/venue_ports.py", "defines submit_order"),
        ("src/trader/adapters/binance/trade_face.py", "defines amend_order"),
        ("src/trader/adapters/binance/trade_face.py", "defines cancel_order"),
        ("src/trader/adapters/binance/trade_face.py", "defines set_leverage"),
        ("src/trader/adapters/binance/trade_face.py", "defines set_margin_type"),
        ("src/trader/adapters/binance/trade_face.py", "defines submit_order"),
        ("src/trader/adapters/paper/venue.py", "defines amend_order"),
        ("src/trader/adapters/paper/venue.py", "defines cancel_order"),
        ("src/trader/adapters/paper/venue.py", "defines set_leverage"),
        ("src/trader/adapters/paper/venue.py", "defines set_margin_type"),
        ("src/trader/adapters/paper/venue.py", "defines submit_order"),
        ("src/trader/adapters/sim/exchange.py", "defines amend_order"),
        ("src/trader/adapters/sim/exchange.py", "defines cancel_order"),
        ("src/trader/adapters/sim/exchange.py", "defines set_leverage"),
        ("src/trader/adapters/sim/exchange.py", "defines set_margin_type"),
        ("src/trader/adapters/sim/exchange.py", "defines submit_order"),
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
    assert len(PHASE_5_GRANTS) == 62
    assert {grant.rule for grant in PHASE_5_GRANTS} == {
        "SCOPE-NET",
        "SCOPE-TRADE",
        "SCOPE-STREAM",
        "SCOPE-LATER",
    }
    assert all(_may_hold_code(name) for name in PHASE_5_PACKAGES)


def test_phase_5_grants_are_pinned_by_identity_and_name_their_owner() -> None:
    added = new_restricted_grants(BEFORE_PHASE_5_GRANTS, PHASE_5_GRANTS)
    assert sorted((grant.path, grant.rule, grant.detail) for grant in added) == list(
        PINNED_PHASE_5_RESTRICTED
    )
    assert PINNED_PHASE_5_RESTRICTED == (
        (
            "src/trader/adapters/binance/trade_endpoints.py",
            "SCOPE-STREAM",
            "literal '/dapi/v1/algoOrder'",
        ),
        (
            "src/trader/adapters/binance/trade_endpoints.py",
            "SCOPE-STREAM",
            "literal '/dapi/v1/leverage'",
        ),
        (
            "src/trader/adapters/binance/trade_endpoints.py",
            "SCOPE-STREAM",
            "literal '/dapi/v1/marginType'",
        ),
        (
            "src/trader/adapters/binance/trade_endpoints.py",
            "SCOPE-STREAM",
            "literal '/dapi/v1/order'",
        ),
        (
            "src/trader/adapters/binance/trade_endpoints.py",
            "SCOPE-STREAM",
            "literal '/fapi/v1/algoOrder'",
        ),
        (
            "src/trader/adapters/binance/trade_endpoints.py",
            "SCOPE-STREAM",
            "literal '/fapi/v1/leverage'",
        ),
        (
            "src/trader/adapters/binance/trade_endpoints.py",
            "SCOPE-STREAM",
            "literal '/fapi/v1/marginType'",
        ),
        (
            "src/trader/adapters/binance/trade_endpoints.py",
            "SCOPE-STREAM",
            "literal '/fapi/v1/order'",
        ),
        ("src/trader/adapters/binance/trade_endpoints.py", "SCOPE-STREAM", "literal 'DELETE'"),
        ("src/trader/adapters/binance/trade_endpoints.py", "SCOPE-STREAM", "literal 'POST'"),
        ("src/trader/adapters/binance/trade_endpoints.py", "SCOPE-STREAM", "literal 'PUT'"),
        ("src/trader/adapters/binance/trade_face.py", "SCOPE-TRADE", "defines amend_order"),
        ("src/trader/adapters/binance/trade_face.py", "SCOPE-TRADE", "defines cancel_order"),
        ("src/trader/adapters/binance/trade_face.py", "SCOPE-TRADE", "defines set_leverage"),
        ("src/trader/adapters/binance/trade_face.py", "SCOPE-TRADE", "defines set_margin_type"),
        ("src/trader/adapters/binance/trade_face.py", "SCOPE-TRADE", "defines submit_order"),
        ("src/trader/adapters/paper/venue.py", "SCOPE-STREAM", "identifier ListenKeyExpired"),
        ("src/trader/adapters/paper/venue.py", "SCOPE-STREAM", "literal 'listenKeyExpired'"),
        ("src/trader/adapters/paper/venue.py", "SCOPE-TRADE", "defines amend_order"),
        ("src/trader/adapters/paper/venue.py", "SCOPE-TRADE", "defines cancel_order"),
        ("src/trader/adapters/paper/venue.py", "SCOPE-TRADE", "defines set_leverage"),
        ("src/trader/adapters/paper/venue.py", "SCOPE-TRADE", "defines set_margin_type"),
        ("src/trader/adapters/paper/venue.py", "SCOPE-TRADE", "defines submit_order"),
        ("src/trader/adapters/sim/exchange.py", "SCOPE-LATER", "class SimExchange"),
        ("src/trader/adapters/sim/exchange.py", "SCOPE-STREAM", "identifier LISTENKEY_EXPIRE"),
        ("src/trader/adapters/sim/exchange.py", "SCOPE-STREAM", "identifier ListenKeyExpired"),
        ("src/trader/adapters/sim/exchange.py", "SCOPE-STREAM", "literal 'listenKeyExpired'"),
        ("src/trader/adapters/sim/exchange.py", "SCOPE-TRADE", "defines amend_order"),
        ("src/trader/adapters/sim/exchange.py", "SCOPE-TRADE", "defines cancel_order"),
        ("src/trader/adapters/sim/exchange.py", "SCOPE-TRADE", "defines set_leverage"),
        ("src/trader/adapters/sim/exchange.py", "SCOPE-TRADE", "defines set_margin_type"),
        ("src/trader/adapters/sim/exchange.py", "SCOPE-TRADE", "defines submit_order"),
        ("src/trader/adapters/sim/scripts.py", "SCOPE-STREAM", "identifier LISTENKEY_EXPIRE"),
        ("src/trader/adapters/sim/scripts.py", "SCOPE-STREAM", "literal 'LISTENKEY_EXPIRE'"),
        ("src/trader/admin/api/api.py", "SCOPE-LATER", "class AdminApi"),
        ("src/trader/admin/audit/audit.py", "SCOPE-LATER", "class Audit"),
        ("src/trader/bus/outbox.py", "SCOPE-LATER", "class Bus"),
        ("src/trader/bus/timers.py", "SCOPE-LATER", "class Timers"),
        ("src/trader/execution/dispatch.py", "SCOPE-TRADE", "calls amend_order"),
        ("src/trader/execution/dispatch.py", "SCOPE-TRADE", "calls cancel_order"),
        ("src/trader/execution/dispatch.py", "SCOPE-TRADE", "calls set_leverage"),
        ("src/trader/execution/dispatch.py", "SCOPE-TRADE", "calls set_margin_type"),
        ("src/trader/execution/dispatch.py", "SCOPE-TRADE", "calls submit_order"),
        ("src/trader/execution/ejournal.py", "SCOPE-LATER", "class EmergencyJournal"),
        ("src/trader/execution/engine.py", "SCOPE-LATER", "class ExecEngine"),
        ("src/trader/execution/guard.py", "SCOPE-LATER", "class Guard"),
        ("src/trader/execution/oms.py", "SCOPE-LATER", "class OMS"),
        ("src/trader/recon/recon.py", "SCOPE-LATER", "class Recon"),
        ("src/trader_domain/binance_write.py", "SCOPE-STREAM", "literal 'newOrderRespType'"),
        ("src/trader_domain/exec_journal.py", "SCOPE-STREAM", "literal 'listenkey'"),
        ("src/trader_domain/recon_model.py", "SCOPE-STREAM", "identifier ListenKeyExpired"),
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
        ("src/trader_safebox/attestd/export.py", "SCOPE-CRED", "imports cryptography"),
        ("src/trader_safebox/gate/server.py", "SCOPE-LATER", "class Guard"),
        ("src/trader_safebox/gate/weight.py", "SCOPE-STREAM", "literal 'BN-CM-LISTEN-KEY-KEEP'"),
        ("src/trader_safebox/gate/weight.py", "SCOPE-STREAM", "literal 'BN-CM-LISTEN-KEY-NEW'"),
        ("src/trader_safebox/gate/weight.py", "SCOPE-STREAM", "literal 'BN-UM-LISTEN-KEY-KEEP'"),
        ("src/trader_safebox/gate/weight.py", "SCOPE-STREAM", "literal 'BN-UM-LISTEN-KEY-NEW'"),
        ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "identifier ListenKey"),
        ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "identifier ListenKeys"),
        ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "identifier _LISTEN_KEY_RE"),
        ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'BN-CM-LISTEN-KEY-KEEP'"),
        ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'BN-CM-LISTEN-KEY-NEW'"),
        ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'BN-UM-LISTEN-KEY-KEEP'"),
        ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'BN-UM-LISTEN-KEY-NEW'"),
        ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'ListenKey(***)'"),
        ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'POST'"),
        ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'PUT'"),
        ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'listenKey'"),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "identifier ListenKey"),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "identifier ListenKeys"),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "identifier _listen_keys"),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "identifier listen_keys"),
        (
            "src/trader_safebox/gate/websock.py",
            "SCOPE-STREAM",
            "identifier trader_safebox.gate.listenkey",
        ),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "kraken frame event"),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal '/private/ws/'"),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal '/v5/private'"),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal '/ws/v5/private'"),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'account_log'"),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'listenKey'"),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'listenKeyExpired'"),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'notifications_auth'"),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'open_orders_verbose'"),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'open_positions'"),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'original_challenge'"),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'signed_challenge'"),
        ("src/trader_safebox/gate/bench.py", "SCOPE-CRED", "imports cryptography"),
        ("src/trader_safebox/gate/peerauth.py", "SCOPE-CRED", "imports cryptography"),
        ("src/trader_safebox/gate/portal.py", "SCOPE-CRED", "imports cryptography"),
        ("src/trader_safebox/ledger.py", "SCOPE-STREAM", "literal 'DELETE'"),
        ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/v5/order/realtime'"),
        (
            "src/trader_safebox/guard/shell.py",
            "SCOPE-STREAM",
            "literal '/v5/account/transaction-log'",
        ),
        ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/api/v5/account/bills'"),
        (
            "src/trader_safebox/guard/shell.py",
            "SCOPE-STREAM",
            "literal '/derivatives/api/v3/leveragepreferences'",
        ),
        (
            "src/trader_safebox/guard/shell.py",
            "SCOPE-STREAM",
            "literal '/derivatives/api/v3/pnlpreferences'",
        ),
        ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/fapi/v1/order'"),
        ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/fapi/v1/algoOrder'"),
        ("src/trader_safebox/approve/web.py", "SCOPE-STREAM", "identifier POST"),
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
        (
            "src/trader/adapters/binance/trade_endpoints.py",
            "SCOPE-STREAM",
            "literal '/dapi/v1/algoOrder'",
        ),
        (
            "src/trader/adapters/binance/trade_endpoints.py",
            "SCOPE-STREAM",
            "literal '/dapi/v1/leverage'",
        ),
        (
            "src/trader/adapters/binance/trade_endpoints.py",
            "SCOPE-STREAM",
            "literal '/dapi/v1/marginType'",
        ),
        (
            "src/trader/adapters/binance/trade_endpoints.py",
            "SCOPE-STREAM",
            "literal '/dapi/v1/order'",
        ),
        (
            "src/trader/adapters/binance/trade_endpoints.py",
            "SCOPE-STREAM",
            "literal '/fapi/v1/algoOrder'",
        ),
        (
            "src/trader/adapters/binance/trade_endpoints.py",
            "SCOPE-STREAM",
            "literal '/fapi/v1/leverage'",
        ),
        (
            "src/trader/adapters/binance/trade_endpoints.py",
            "SCOPE-STREAM",
            "literal '/fapi/v1/marginType'",
        ),
        (
            "src/trader/adapters/binance/trade_endpoints.py",
            "SCOPE-STREAM",
            "literal '/fapi/v1/order'",
        ),
        ("src/trader/adapters/binance/trade_endpoints.py", "SCOPE-STREAM", "literal 'DELETE'"),
        ("src/trader/adapters/binance/trade_endpoints.py", "SCOPE-STREAM", "literal 'POST'"),
        ("src/trader/adapters/binance/trade_endpoints.py", "SCOPE-STREAM", "literal 'PUT'"),
        ("src/trader_domain/binance_write.py", "SCOPE-STREAM", "literal 'newOrderRespType'"),
        ("src/trader_domain/recon_model.py", "SCOPE-STREAM", "identifier ListenKeyExpired"),
        ("src/trader_domain/user_events.py", "SCOPE-STREAM", "identifier ListenKeyExpired"),
        ("src/trader_domain/user_events.py", "SCOPE-STREAM", "literal 'ListenKeyExpired'"),
        ("src/trader_domain/user_events.py", "SCOPE-STREAM", "literal 'listenKeyExpired'"),
        ("src/trader_domain/exec_journal.py", "SCOPE-STREAM", "literal 'listenkey'"),
        ("src/trader/adapters/sim/exchange.py", "SCOPE-STREAM", "identifier LISTENKEY_EXPIRE"),
        ("src/trader/adapters/sim/exchange.py", "SCOPE-STREAM", "identifier ListenKeyExpired"),
        ("src/trader/adapters/sim/exchange.py", "SCOPE-STREAM", "literal 'listenKeyExpired'"),
        ("src/trader/adapters/sim/scripts.py", "SCOPE-STREAM", "identifier LISTENKEY_EXPIRE"),
        ("src/trader/adapters/sim/scripts.py", "SCOPE-STREAM", "literal 'LISTENKEY_EXPIRE'"),
        ("src/trader/adapters/paper/venue.py", "SCOPE-STREAM", "identifier ListenKeyExpired"),
        ("src/trader/adapters/paper/venue.py", "SCOPE-STREAM", "literal 'listenKeyExpired'"),
    )
    _assert_e2_journal_denylist_context(_e2_journal_source())
    _assert_e1_expiry_notification_context(_e1_expiry_source())
    _assert_e3_expiry_consumer_context(
        (SRC_ROOT / "trader_domain/recon_model.py").read_text(encoding="utf-8")
    )
    _assert_e10_sim_expiry_data_context(
        (SRC_ROOT / "trader/adapters/sim/exchange.py").read_text(encoding="utf-8"),
        (SRC_ROOT / "trader/adapters/sim/scripts.py").read_text(encoding="utf-8"),
    )
    safe_box = (
        pinned_safe_box_signing_stream_grants()
        + pinned_safe_box_gate_stream_grants()
        + pinned_safe_box_consent_stream_grants()
    )
    safe_box += pinned_safe_box_guard_stream_grants()
    safe_box += pinned_safe_box_page_stream_grants()
    safe_box += pinned_mv_stream_grants()  # MV17/MV18: identity-pinned write-table rows
    safe_box += pinned_portal_http_stream_grants()  # L12/FN2: exact browser method DATA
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


def test_the_early_portal_opens_only_its_own_package_and_names_both_plans() -> None:
    assert {"trader_dash"} == EARLY_PORTAL_PACKAGES
    assert EARLY_PORTAL_PACKAGES.isdisjoint(BEFORE_EARLY_PORTAL_PACKAGES)
    assert set(_packages()) >= EARLY_PORTAL_PACKAGES
    assert all(_may_hold_code(name) for name in EARLY_PORTAL_PACKAGES)
    text = (SRC_ROOT / "trader_dash" / "__init__.py").read_text(encoding="utf-8")
    assert all(plan in text for plan in EARLY_PORTAL_PLANS)
    assert not names_phase(text, 1)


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


def _e2_journal_source() -> str:
    return (PROJECT_ROOT / "src/trader_domain/exec_journal.py").read_text(encoding="utf-8")


def _e2_named(node: ast.AST, name: str) -> bool:
    return isinstance(node, ast.Name) and node.id == name


def _e2_call(node: ast.AST, name: str) -> ast.Call:
    assert isinstance(node, ast.Call)
    assert _e2_named(node.func, name)
    assert not node.keywords
    return node


def _e2_instance_test(node: ast.AST, value: str, kind: str) -> None:
    call = _e2_call(node, "isinstance")
    assert len(call.args) == 2
    assert _e2_named(call.args[0], value)
    assert _e2_named(call.args[1], kind)


def _e2_recurse(node: ast.stmt, value: str) -> None:
    assert isinstance(node, ast.Expr)
    call = _e2_call(node.value, "_safe")
    assert len(call.args) == 1
    assert _e2_named(call.args[0], value)


def _e2_denylist_binding(source: str, label: str) -> ast.FunctionDef:
    assert label == "src/trader_domain/exec_journal.py", "one owned file"
    module = ast.parse(source)
    assignments = [
        n
        for n in module.body
        if isinstance(n, ast.Assign)
        and len(n.targets) == 1
        and _e2_named(n.targets[0], "_SECRET_FIELDS")
    ]
    assert len(assignments) == 1, "one immutable denylist binding"
    declaration = assignments[0]
    call = _e2_call(declaration.value, "frozenset")
    assert len(call.args) == 1
    assert isinstance(call.args[0], ast.Set)
    entries = call.args[0].elts
    assert all(isinstance(n, ast.Constant) and type(n.value) is str for n in entries)
    assert {n.value for n in entries if isinstance(n, ast.Constant)} == {
        "timestamp",
        "recvwindow",
        "signature",
        "apikey",
        "secret",
        "apisecret",
        "authorization",
        "authent",
        "password",
        "token",
        "listenkey",
        "xmbxapikey",
    }, "required credential/signing names remain denied"
    sensitive = [
        n
        for n in ast.walk(module)
        if isinstance(n, ast.Constant)
        and isinstance(n.value, str)
        and re.sub(r"[^a-z0-9]", "", n.value.casefold()) == "listenkey"
    ]
    assert len(sensitive) == 1, "one field-name occurrence"
    assert any(sensitive[0] is n for n in entries), "denylist only"
    protected = {"_SECRET_FIELDS", "_safe", "frozenset"}
    stores = [
        n
        for n in ast.walk(module)
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)) and n.id in protected
    ]
    assert stores == declaration.targets, "no rebinding"
    assert not any(
        alias.asname in protected or alias.name in protected
        for n in ast.walk(module)
        if isinstance(n, (ast.Import, ast.ImportFrom))
        for alias in n.names
    ), "no imported rebinding"
    definitions = [
        n
        for n in ast.walk(module)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        and n.name in protected
    ]
    assert len(definitions) == 1
    assert isinstance(definitions[0], ast.FunctionDef)
    function = definitions[0]
    assert function in module.body
    assert function.name == "_safe"
    loads = [
        n
        for n in ast.walk(module)
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id == "_SECRET_FIELDS"
    ]
    assert len(loads) == 1, "the denylist cannot become readable credential data"
    return function


def _e2_rejects_sensitive_key(node: ast.If, key: str) -> None:
    assert not node.orelse
    assert isinstance(node.test, ast.BoolOp)
    assert isinstance(node.test.op, ast.Or)
    comparisons = [
        n
        for n in node.test.values
        if isinstance(n, ast.Compare)
        and len(n.comparators) == 1
        and _e2_named(n.comparators[0], "_SECRET_FIELDS")
    ]
    assert len(comparisons) == 1
    compare = comparisons[0]
    assert len(compare.ops) == 1
    assert isinstance(compare.ops[0], ast.In)
    normalized = compare.left
    assert isinstance(normalized, ast.Call)
    assert isinstance(normalized.func, ast.Attribute)
    assert _e2_named(normalized.func.value, "re")
    assert normalized.func.attr == "sub"
    assert not normalized.keywords
    assert len(normalized.args) == 3
    assert ast.literal_eval(normalized.args[0]) == r"[^a-z0-9]"
    assert ast.literal_eval(normalized.args[1]) == ""
    folded = normalized.args[2]
    assert isinstance(folded, ast.Call)
    assert isinstance(folded.func, ast.Attribute)
    assert _e2_named(folded.func.value, key)
    assert folded.func.attr == "casefold"
    assert not folded.args
    assert not folded.keywords
    assert len(node.body) == 1
    assert isinstance(node.body[0], ast.Raise)
    assert node.body[0].exc is not None
    refusal = _e2_call(node.body[0].exc, "JournalModelError")
    assert len(refusal.args) == 1
    assert ast.literal_eval(refusal.args[0]) == "JOURNAL_SENSITIVE_FIELD"


def _assert_e2_journal_denylist_context(
    source: str, label: str = "src/trader_domain/exec_journal.py"
) -> None:
    """A lexical field-name grant permits only a recursive, rejection-only context."""
    function = _e2_denylist_binding(source, label)
    assert len(function.args.args) == 1
    assert not function.args.defaults
    assert not function.args.posonlyargs
    assert not function.args.kwonlyargs
    assert function.args.vararg is None
    assert function.args.kwarg is None
    value = function.args.args[0].arg
    assert len(function.body) == 1
    assert isinstance(function.body[0], ast.If)
    dictionary = function.body[0]
    _e2_instance_test(dictionary.test, value, "dict")
    assert len(dictionary.body) == 1
    assert isinstance(dictionary.body[0], ast.For)
    loop = dictionary.body[0]
    assert not loop.orelse
    assert isinstance(loop.target, ast.Tuple)
    assert len(loop.target.elts) == 2
    assert all(isinstance(n, ast.Name) for n in loop.target.elts)
    key_node, item_node = loop.target.elts
    assert isinstance(key_node, ast.Name)
    assert isinstance(item_node, ast.Name)
    assert isinstance(loop.iter, ast.Call)
    assert isinstance(loop.iter.func, ast.Attribute)
    assert _e2_named(loop.iter.func.value, value)
    assert loop.iter.func.attr == "items"
    assert not loop.iter.args
    assert not loop.iter.keywords
    assert len(loop.body) == 2
    assert isinstance(loop.body[0], ast.If)
    _e2_rejects_sensitive_key(loop.body[0], key_node.id)
    _e2_recurse(loop.body[1], item_node.id)
    assert len(dictionary.orelse) == 1
    assert isinstance(dictionary.orelse[0], ast.If)
    sequence = dictionary.orelse[0]
    _e2_instance_test(sequence.test, value, "list")
    assert not sequence.orelse
    assert len(sequence.body) == 1
    assert isinstance(sequence.body[0], ast.For)
    items = sequence.body[0]
    assert not items.orelse
    assert _e2_named(items.iter, value)
    assert isinstance(items.target, ast.Name)
    assert len(items.body) == 1
    _e2_recurse(items.body[0], items.target.id)


def test_e2_journal_stream_name_grant_is_only_an_immutable_refusal() -> None:
    source = _e2_journal_source()
    _assert_e2_journal_denylist_context(source)
    rows = tuple(g for g in PHASE_5_GRANTS if g.path == "src/trader_domain/exec_journal.py")
    assert tuple((g.rule, g.detail) for g in rows) == (("SCOPE-STREAM", "literal 'listenkey'"),)
    findings = scan_scope_law(ast.parse(source), "src/trader_domain/exec_journal.py")
    assert len(findings) == 1
    assert rows[0].matches(findings[0])


@pytest.mark.parametrize(
    "fault", ["extra", "read", "store", "call", "mutable", "no_rejection", "no_descent", "copied"]
)
def test_e2_journal_field_name_row_never_grants_credential_use(fault: str) -> None:
    source = _e2_journal_source()
    label = "src/trader_domain/exec_journal.py"
    if fault == "extra":
        changed = source + '\nvalue = "listenkey"\n'
    elif fault == "read":
        changed = source + '\ndef read(): return vault.fetch("listenkey")\n'
    elif fault == "store":
        changed = source + '\ndef store(): return vault.store("listenkey", value)\n'
    elif fault == "call":
        changed = source + '\ndef call(): return transport.request("POST", "/listenkey")\n'
    elif fault == "mutable":
        changed = source.replace("_SECRET_FIELDS = frozenset(", "_SECRET_FIELDS = list(", 1)
    elif fault == "no_rejection":
        changed = source.replace('raise JournalModelError("JOURNAL_SENSITIVE_FIELD")', "return", 1)
    elif fault == "no_descent":
        changed = source.replace("            _safe(item)", "            pass", 1)
    else:
        changed = source
        label = "src/trader_domain/copied_journal.py"
    assert changed != source or label != "src/trader_domain/exec_journal.py"
    with pytest.raises(AssertionError):
        _assert_e2_journal_denylist_context(changed, label)


def test_e4_e5_class_definition_grants_do_not_follow_names_to_other_homes() -> None:
    grants = tuple(grant for grant in PHASE_5_GRANTS if grant.rule == "SCOPE-LATER")
    assert len(grants) == 10
    for name, owned in (
        ("SimExchange", "src/trader/adapters/sim/exchange.py"),
        ("Bus", "src/trader/bus/outbox.py"),
        ("Timers", "src/trader/bus/timers.py"),
        ("ExecEngine", "src/trader/execution/engine.py"),
        ("OMS", "src/trader/execution/oms.py"),
        ("Guard", "src/trader/execution/guard.py"),
        ("Audit", "src/trader/admin/audit/audit.py"),
        ("EmergencyJournal", "src/trader/execution/ejournal.py"),
        ("Recon", "src/trader/recon/recon.py"),
        ("AdminApi", "src/trader/admin/api/api.py"),
    ):
        fixture = ast.parse(f"class {name}: pass")
        own = scan_scope_law(fixture, owned)
        other = scan_scope_law(fixture, "src/trader/execution/foreign.py")
        assert _render(apply_grants(own, grants)) == []
        assert len(other) == 1
        assert other[0].rule == "SCOPE-LATER"
        assert apply_grants(other, grants) == other


def _assert_e3_expiry_consumer_context(source: str) -> None:
    """An exact DATA name grant cannot hide constructing or executing an expiry payload."""
    module = ast.parse(source)
    expected = ast.parse("""
from trader_domain.user_events import ListenKeyExpired
type BufferedNativeEvent = (
    OrderEvent | AlgoEvent | AccountEvent | ConfigEvent | MarginCallEvent |
    TradeLiteHint | ListenKeyExpired | StreamState
)
_BUFFER_EVENT_TYPES: Final = (
    OrderEvent, AlgoEvent, AccountEvent, ConfigEvent, MarginCallEvent,
    TradeLiteHint, ListenKeyExpired, StreamState
)
def _join_event(join: _BufferJoin, buffered: BufferedEvent) -> bool:
    event = buffered.event
    previous_effects = len(join.reducer_effects)
    issue = _event_problem(join.packet, buffered, join.now, join.limits)
    if issue is not None:
        join.note(issue, buffered, None)
        return False
    if isinstance(event, OrderEvent):
        _apply_buffered_order(join, buffered, event)
    elif isinstance(event, AlgoEvent):
        _apply_buffered_algo(join, buffered, event)
    else:
        # These native partial/lifecycle payloads are retained, never converted to
        # a fabricated complete VenuePosition/AccountState/fill or healthy cache.
        code = (
            StreamJoinCode.FULL_RESYNC
            if isinstance(event, (StreamState, ListenKeyExpired, MarginCallEvent))
            else StreamJoinCode.UNSUPPORTED_PROJECTION
        )
        join.note(code, buffered, None)
        return True
    # Stale/superseded observations have not handled a later eligible delivery.
    # Native unresolved contributions still consume their identity exactly once.
    return len(join.reducer_effects) > previous_effects
""")
    imports = [
        (node, alias)
        for node in ast.walk(module)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
        if alias.name == "ListenKeyExpired" or alias.asname == "ListenKeyExpired"
    ]
    assert len(imports) == 1, "one canonical notification import"
    statement, alias = imports[0]
    assert statement in module.body
    assert isinstance(statement, ast.ImportFrom)
    assert statement.level == 0
    assert statement.module == "trader_domain.user_events"
    assert alias.asname is None
    assert alias.name == "ListenKeyExpired"
    selected: list[ast.AST] = [alias]
    for template in expected.body[1:]:
        assert isinstance(template, (ast.TypeAlias, ast.AnnAssign, ast.FunctionDef))
        if isinstance(template, ast.TypeAlias):
            name = template.name.id
        elif isinstance(template, ast.AnnAssign):
            assert isinstance(template.target, ast.Name)
            name = template.target.id
        else:
            name = template.name
        nodes = [
            node
            for node in module.body
            if (isinstance(node, ast.TypeAlias) and node.name.id == name)
            or (
                isinstance(node, ast.AnnAssign)
                and isinstance(node.target, ast.Name)
                and node.target.id == name
            )
            or (isinstance(node, ast.FunctionDef) and node.name == name)
        ]
        assert len(nodes) == 1, "one canonical consumer context"
        assert ast.dump(nodes[0]) == ast.dump(template), "exact inert type or resync context"
        selected.append(nodes[0])
    allowed = {
        id(node)
        for context in selected
        for node in ast.walk(context)
        if isinstance(node, (ast.Name, ast.alias))
        and (
            getattr(node, "id", None) == "ListenKeyExpired"
            or getattr(node, "name", None) == "ListenKeyExpired"
        )
    }
    actual = {
        id(node)
        for node in ast.walk(module)
        if isinstance(node, (ast.Name, ast.alias))
        and (
            getattr(node, "id", None) == "ListenKeyExpired"
            or getattr(node, "name", None) == "ListenKeyExpired"
        )
    }
    assert len(actual) == 4, "exactly four native DATA uses"
    assert actual == allowed, "only the four native DATA uses"
    protected = {"ListenKeyExpired", "isinstance"}
    for node in ast.walk(module):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            assert node.id not in protected, "no notification/builtin rebinding"
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.arg)):
            assert (node.arg if isinstance(node, ast.arg) else node.name) not in protected
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            assert not protected.intersection(node.names)
        elif isinstance(node, ast.Attribute):
            assert node.attr != "ListenKeyExpired", "no qualified extra notification use"
        elif isinstance(node, (ast.TypeVar, ast.ParamSpec, ast.TypeVarTuple)):
            assert node.name not in protected, "no type parameter shadowing"
        elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar, ast.MatchMapping)):
            assert not protected.intersection(
                value
                for key, value in ast.iter_fields(node)
                if key in {"name", "rest"} and isinstance(value, str)
            )
        elif isinstance(node, ast.alias):
            assert node.name != "*"
            assert (node.asname or node.name.split(".")[0]) != "isinstance"


def test_e3_expiry_consumer_grant_is_exactly_the_four_native_data_contexts() -> None:
    source = (SRC_ROOT / "trader_domain/recon_model.py").read_text(encoding="utf-8")
    _assert_e3_expiry_consumer_context(source)
    findings = [
        row
        for row in scan_scope_law(ast.parse(source), "src/trader_domain/recon_model.py")
        if row.rule == "SCOPE-STREAM"
    ]
    assert len(findings) == 4
    grants = tuple(
        grant for grant in PHASE_5_GRANTS if grant.path == "src/trader_domain/recon_model.py"
    )
    assert len(grants) == 1
    assert apply_grants(findings, grants) == []
    other = scan_scope_law(ast.parse(source), "src/trader_domain/copied_recon.py")
    assert [row for row in apply_grants(other, grants) if row.rule == "SCOPE-STREAM"]


@pytest.mark.parametrize(
    "fault",
    [
        "constructor",
        "alias",
        "type-call",
        "tuple-call",
        "import-alias",
        "foreign-owner",
        "rebind",
        "builtin-shadow",
        "extra-function",
        "classification",
        "qualified",
        "type-shadow",
    ],
)
def test_e3_expiry_consumer_grant_cannot_hide_execution_or_new_binding(fault: str) -> None:
    source = (SRC_ROOT / "trader_domain/recon_model.py").read_text(encoding="utf-8")
    additions = {
        "constructor": "\nListenKeyExpired()\n",
        "alias": "\nAlias = ListenKeyExpired\n",
        "rebind": "\nListenKeyExpired = object\n",
        "builtin-shadow": "\ndef isinstance(value, kind): return True\n",
        "extra-function": "\ndef invoke(): return ListenKeyExpired()\n",
        "qualified": "\nuser_events.ListenKeyExpired()\n",
        "type-shadow": "\ntype Foo[isinstance] = int\n",
    }
    if fault in additions:
        source += additions[fault]
    elif fault == "type-call":
        source = source.replace("| ListenKeyExpired\n", "| ListenKeyExpired()\n", 1)
    elif fault == "tuple-call":
        source = source.replace(
            "    ListenKeyExpired,\n    StreamState,\n)\n\n\n@dataclass",
            "    ListenKeyExpired(),\n    StreamState,\n)\n\n\n@dataclass",
            1,
        )
    elif fault == "import-alias":
        source = source.replace("    ListenKeyExpired,", "    ListenKeyExpired as Alias,", 1)
    elif fault == "foreign-owner":
        source = source.replace(
            "from trader_domain.user_events import (", "from foreign_module import (", 1
        )
    else:
        source = source.replace(
            "if isinstance(event, (StreamState, ListenKeyExpired, MarginCallEvent))",
            "if ListenKeyExpired(event)",
            1,
        )
    with pytest.raises(AssertionError):
        _assert_e3_expiry_consumer_context(source)


# P5 AMENDMENT 5 E7: one local socket import, never a Core HTTP write/signing exception.
def _assert_e7_keyless_unix_context(source: str) -> None:
    tree = ast.parse(source)
    plain_imports = [
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    ]
    assert plain_imports == ["asyncio", "re", "socket", "struct", "sys"]
    assert all(
        alias.asname is None
        for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    )
    allowed_from = {
        "dataclasses",
        "enum",
        "typing",
        "trader.adapters.base.license",
        "trader_domain.canonical_json",
        "trader_domain.clock",
        "trader_domain.guard_wire",
    }
    assert all(
        node.module in allowed_from and node.level == 0
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    )
    assert not any(
        isinstance(node, ast.Name)
        and isinstance(node.ctx, (ast.Store, ast.Del))
        and node.id in {"asyncio", "socket", "struct", "_SOCKET_PATH"}
        for node in ast.walk(tree)
        if not (
            isinstance(node, ast.Name)
            and node.id == "_SOCKET_PATH"
            and node.lineno
            == next(
                n.lineno
                for n in tree.body
                if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "_SOCKET_PATH" for t in n.targets)
            )
        )
    )
    assignments = [
        node
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "_SOCKET_PATH" for t in node.targets)
    ]
    assert len(assignments) == 1
    assert isinstance(assignments[0].value, ast.Constant)
    assert assignments[0].value.value == "/run/trader-sbox/sbox.sock"
    socket_attrs = [
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "socket"
    ]
    assert sorted(socket_attrs) == ["SOL_SOCKET", "SO_PEERCRED"]
    asyncio_attrs = [
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "asyncio"
    ]
    assert set(asyncio_attrs) <= {"StreamReader", "StreamWriter", "timeout", "open_unix_connection"}
    connections = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "asyncio"
        and node.func.attr == "open_unix_connection"
    ]
    assert len(connections) == 1
    expected_connection = ast.parse("asyncio.open_unix_connection(_SOCKET_PATH)").body[0]
    assert isinstance(expected_connection, ast.Expr)
    assert ast.dump(connections[0], include_attributes=False) == ast.dump(
        expected_connection.value,
        include_attributes=False,
    )
    cls = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "SignedVenueClient"
    )
    peer = next(
        node
        for node in cls.body
        if isinstance(node, ast.FunctionDef) and node.name == "_check_peer"
    )
    expected = ast.parse("""def _check_peer(writer, pin):
        peer_socket = writer.get_extra_info("socket")
        if peer_socket is None:
            raise ClientRefusedError("SBOX_PEER_UNOBSERVED")
        raw: object = peer_socket.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _UCRED_BYTES)
        if type(raw) is not bytes or len(raw) != _UCRED_BYTES:
            raise ClientRefusedError("SBOX_PEER_UNOBSERVED")
        _pid, uid, _gid = struct.unpack("=iII", raw)
        if uid != pin.uid:
            raise ClientRefusedError("SBOX_PEER_REFUSED")
""").body[0]
    assert isinstance(expected, ast.FunctionDef)
    assert [ast.dump(n, include_attributes=False) for n in peer.body] == [
        ast.dump(n, include_attributes=False) for n in expected.body
    ]
    exchange = next(
        node
        for node in cls.body
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "_exchange"
    )
    calls = [
        node
        for node in ast.walk(exchange)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    ]
    peer_calls = [
        node
        for node in calls
        if isinstance(node.func, ast.Attribute) and node.func.attr == "_check_peer"
    ]
    frame_calls = [
        node
        for node in calls
        if isinstance(node.func, ast.Attribute) and node.func.attr == "_roundtrip"
    ]
    assert len(peer_calls) == len(frame_calls) == 1
    assert peer_calls[0].lineno < frame_calls[0].lineno
    pin = next(
        node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "ImagePeerPin"
    )
    assert "self.uid != _SBOX_UID" in ast.unparse(pin)
    constants = {
        node.targets[0].id: node.value.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and isinstance(node.value, ast.Constant)
    }
    assert constants["_SBOX_UID"] == 1010
    assert constants["_UCRED_BYTES"] == 12


def test_e7_unix_grant_is_exact_live_and_context_bounded() -> None:
    network = tuple(grant for grant in PHASE_5_GRANTS if grant.rule == "SCOPE-NET")
    assert {(item.path, item.detail) for item in network} == {
        ("src/trader/adapters/base/sbox_client.py", "imports socket"),
        ("src/trader/adapters/base/sbox_client.py", "calls open_unix_connection"),
        ("src/trader/admin/ctl/core.py", "calls open_unix_connection"),  # E17 ctl core client
    }
    grants = tuple(item for item in network if item.path.endswith("/sbox_client.py"))
    assert len(grants) == 2
    grant = next(item for item in grants if item.detail == "imports socket")
    assert {(item.path, item.rule, item.detail) for item in grants} == {
        ("src/trader/adapters/base/sbox_client.py", "SCOPE-NET", "imports socket"),
        ("src/trader/adapters/base/sbox_client.py", "SCOPE-NET", "calls open_unix_connection"),
    }
    assert all("AMENDMENT 5" in item.document for item in grants)
    assert all("SI4.4" in item.document for item in grants)
    source = (PROJECT_ROOT / grant.path).read_text(encoding="utf-8")
    _assert_e7_keyless_unix_context(source)
    findings = scan_scope_law(ast.parse(source), grant.path)
    assert len([item for item in findings if item.rule == "SCOPE-NET"]) == 2
    assert apply_grants(findings, grants) == []


@pytest.mark.parametrize(
    "fault",
    ["path", "tcp", "alias", "socket_call", "signing", "env", "uid", "peer_check", "peer_order"],
)
def test_e7_socket_import_never_grants_other_network_or_authority(fault: str) -> None:
    source = (PROJECT_ROOT / "src/trader/adapters/base/sbox_client.py").read_text(encoding="utf-8")
    if fault == "path":
        changed = source.replace("/run/trader-sbox/sbox.sock", "/run/foreign.sock")
    elif fault == "tcp":
        changed = source.replace(
            "asyncio.open_unix_connection(_SOCKET_PATH)",
            'asyncio.open_connection("localhost", 8080)',
        )
    elif fault == "alias":
        changed = source.replace("import socket", "import socket as network")
    elif fault == "socket_call":
        changed = source + "\nsocket.socket()\n"
    elif fault == "signing":
        changed = source + "\nimport cryptography\n"
    elif fault == "env":
        changed = source + "\nimport os\n"
    elif fault == "uid":
        changed = source.replace("_SBOX_UID = 1010", "_SBOX_UID = 1000")
    elif fault == "peer_check":
        changed = source.replace("if uid != pin.uid:", "if False:")
    else:
        changed = source.replace("            self._check_peer(writer, pin)", "            pass")
    assert changed != source
    with pytest.raises(AssertionError):
        _assert_e7_keyless_unix_context(changed)


def test_e7_software_live_lock_construction_is_confined_to_its_factory() -> None:
    sites: list[str] = []
    for path in SRC_CODE:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        sites.extend(
            label_of(path)
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "LiveLockOpen"
        )
    assert sites == ["src/trader/adapters/binance/license.py"]


_E8_TABLE_EXPECTED = (
    ("BN-UM-ORDER-NEW", "USD_M", "ORDER_NEW", "POST", "/fapi/v1/order", None),
    ("BN-UM-ORDER-CANCEL", "USD_M", "ORDER_CANCEL", "DELETE", "/fapi/v1/order", None),
    ("BN-UM-ORDER-AMEND", "USD_M", "ORDER_AMEND", "PUT", "/fapi/v1/order", None),
    ("BN-UM-ALGO-NEW", "USD_M", "ALGO_NEW", "POST", "/fapi/v1/algoOrder", None),
    ("BN-UM-ALGO-CANCEL", "USD_M", "ALGO_CANCEL", "DELETE", "/fapi/v1/algoOrder", None),
    ("BN-UM-LEVERAGE", "USD_M", "LEVERAGE", "POST", "/fapi/v1/leverage", None),
    ("BN-UM-MARGIN-TYPE", "USD_M", "MARGIN_TYPE", "POST", "/fapi/v1/marginType", None),
    ("BN-CM-ORDER-NEW", "COIN_M", "ORDER_NEW", "POST", "/dapi/v1/order", None),
    ("BN-CM-ORDER-CANCEL", "COIN_M", "ORDER_CANCEL", "DELETE", "/dapi/v1/order", None),
    ("BN-CM-ORDER-AMEND", "COIN_M", "ORDER_AMEND", "PUT", "/dapi/v1/order", None),
    ("BN-CM-ALGO-NEW", "COIN_M", "ALGO_NEW", "POST", "/dapi/v1/algoOrder", False),
    ("BN-CM-ALGO-CANCEL", "COIN_M", "ALGO_CANCEL", "DELETE", "/dapi/v1/algoOrder", False),
    ("BN-CM-LEVERAGE", "COIN_M", "LEVERAGE", "POST", "/dapi/v1/leverage", None),
    ("BN-CM-MARGIN-TYPE", "COIN_M", "MARGIN_TYPE", "POST", "/dapi/v1/marginType", None),
)


def _assert_e8_table_context(source: str) -> None:
    tree = ast.parse(source)
    assert len(tree.body) == 7
    imports = [node for node in tree.body if isinstance(node, ast.ImportFrom)]
    assert [node.module for node in imports] == [
        "trader_domain.contract_family",
        "trader_domain.venue_write_binding",
        "trader_domain.venues",
    ]
    assert all(
        node.level == 0 and all(alias.asname is None and alias.name != "*" for alias in node.names)
        for node in imports
    )
    assert not any(isinstance(node, ast.ClassDef) for node in tree.body)
    assignments = {
        node.target.id: node
        for node in tree.body
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
    }
    assert set(assignments) == {"WRITE_TABLE", "STREAM_SESSION_TABLE"}
    table = assignments["WRITE_TABLE"].value
    session = assignments["STREAM_SESSION_TABLE"].value
    assert isinstance(table, ast.Tuple)
    assert isinstance(session, ast.Tuple)
    assert session.elts == []
    actual: list[tuple[object, ...]] = []
    for element in table.elts:
        assert isinstance(element, ast.Call)
        assert isinstance(element.func, ast.Name)
        assert element.func.id == "WriteRow"
        assert len(element.args) in {5, 6}
        name, segment, operation, method, path = element.args[:5]
        assert isinstance(segment, ast.Attribute)
        assert isinstance(segment.value, ast.Name)
        assert segment.value.id == "ContractVenue"
        assert isinstance(operation, ast.Attribute)
        assert isinstance(operation.value, ast.Name)
        assert operation.value.id == "WriteOperation"
        if len(element.args) == 6:
            assert element.keywords == []
            verified = ast.literal_eval(element.args[5])
        else:
            assert len(element.keywords) == 1
            assert element.keywords[0].arg == "algo_params_verified"
            verified = ast.literal_eval(element.keywords[0].value)
        assert verified is None or type(verified) is bool
        actual.append(
            (
                ast.literal_eval(name),
                segment.attr,
                operation.attr,
                ast.literal_eval(method),
                ast.literal_eval(path),
                verified,
            )
        )
    assert tuple(actual) == _E8_TABLE_EXPECTED
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "WriteRow"
    ]
    assert len(calls) == 14
    protected = {"WriteRow", "WriteOperation", "ContractVenue"}
    assert not any(
        isinstance(node, ast.Name)
        and isinstance(node.ctx, (ast.Store, ast.Del))
        and node.id in protected
        for node in ast.walk(tree)
    )
    assert not any(isinstance(node, ast.Import) for node in ast.walk(tree))
    lookup = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
    assert len(lookup) == 1
    assert lookup[0].name == "row_for"
    called = {
        node.func.id
        for node in ast.walk(lookup[0])
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert called == {"require_binance_segment", "type", "ValueError", "next"}


def _assert_e8_face_context(source: str) -> None:
    tree = ast.parse(source)
    assert not any(
        isinstance(node, ast.Import)
        and any(alias.name not in {"asyncio", "hashlib", "re"} for alias in node.names)
        for node in ast.walk(tree)
    )
    allowed = {
        "dataclasses",
        "typing",
        "pydantic",
        # MV17/MV18 review: the face records shared with the Bybit/OKX gate faces; data only,
        # pinned by _assert_shared_face_records below.
        "trader.adapters.base.face_context",
        "trader.adapters.base.sbox_client",
        "trader.adapters.binance.parse_trade",
        "trader_domain.binance_write",
        "trader_domain.clock",
        "trader_domain.contract_family",
        "trader_domain.exec_ids",
        "trader_domain.guard_wire",
        "trader_domain.outcomes",
        "trader_domain.risk_intent",
        "trader_domain.venue_models",
        "trader_domain.venue_ports",
        "trader_domain.venue_write_binding",
        "trader_domain.venues",
    }
    # The amend record (DurableAmendContext) reaches the face only inside the shared
    # DispatchContext of face_context.py, whose one exact import _assert_shared_face_records
    # pins; the face itself imports nothing from trader_domain.venue_amend.
    assert all(
        node.level == 0 and node.module in allowed
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    )
    cls = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "BinanceTradeFace"
    )
    names = {
        "submit_order": ("ORDER_NEW", "OrderRequest"),
        "submit_algo": ("ALGO_NEW", "AlgoRequest"),
        "cancel_order": ("ORDER_CANCEL", "CancelRequest"),
        "cancel_algo": ("ALGO_CANCEL", "CancelRequest"),
        "amend_order": ("ORDER_AMEND", "AmendRequest"),
        "set_leverage": ("LEVERAGE", "SettingRequest"),
        "set_margin_type": ("MARGIN_TYPE", "SettingRequest"),
    }
    public = {
        node.name
        for node in cls.body
        if isinstance(node, ast.AsyncFunctionDef) and not node.name.startswith("_")
    }
    assert public == set(names)
    for name, (operation, model) in names.items():
        function = next(
            node
            for node in cls.body
            if isinstance(node, ast.AsyncFunctionDef) and node.name == name
        )
        assert [arg.arg for arg in function.args.args] == ["self", "token", "request"]
        assert function.args.args[1].annotation is not None
        assert function.args.args[2].annotation is not None
        assert ast.unparse(function.args.args[1].annotation) == "DispatchToken"
        assert ast.unparse(function.args.args[2].annotation) == model
        assert [arg.arg for arg in function.args.kwonlyargs] == ["deadline_ns"]
        assert function.args.kw_defaults == [None]
        assert len(function.body) == 1
        assert isinstance(function.body[0], ast.Return)
        assert function.body[0].value is not None
        expected = ast.parse(
            f"VenueResult(await self._run(WriteOperation.{operation}, "
            "token, request, deadline_ns), None)",
            mode="eval",
        )
        assert ast.dump(function.body[0].value, include_attributes=False) == ast.dump(
            expected.body, include_attributes=False
        )
    # PR20 review M1: the face holds no copy of the parameter rules; it rebuilds the frame
    # with the ONE domain builder that also produced the stored TX1 request.
    assert not any(
        isinstance(node, ast.Constant) and node.value == "newOrderRespType"
        for node in ast.walk(tree)
    )
    builder_imports = [
        node
        for node in tree.body
        if isinstance(node, ast.ImportFrom) and node.module == "trader_domain.binance_write"
    ]
    assert len(builder_imports) == 1
    assert [(item.name, item.asname) for item in builder_imports[0].names] == [
        ("REQUEST_ID", None),
        ("NativeRequest", None),
        ("WriteBuildError", None),
        ("build_write_request", None),
        ("frame_sha256", None),
        ("request_kind", None),
    ]
    wire = next(
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "_wire"
    )
    assert [
        node.func.id
        for node in ast.walk(wire)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    ].count("build_write_request") == 1


def _assert_e8_builder_context(source: str) -> None:
    """The one pure request builder: no I/O import, exact data imports, one response field."""
    tree = ast.parse(source)
    assert all(
        alias.name in {"hashlib", "re"}
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    )
    allowed = {
        "decimal",
        "fractions",
        "pydantic",
        "trader_domain.contract_family",
        "trader_domain.guard_wire",
        "trader_domain.venue_amend",
        "trader_domain.venue_models",
        "trader_domain.venue_write_binding",
        "trader_domain.venues",
    }
    assert all(
        node.level == 0 and node.module in allowed
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    )
    assert not any(isinstance(node, (ast.AsyncFunctionDef, ast.Await)) for node in ast.walk(tree))
    fields = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and node.value == "newOrderRespType"
    ]
    assert len(fields) == 1
    assert any(
        isinstance(node, ast.Dict) and any(key is fields[0] for key in node.keys)
        for node in ast.walk(tree)
    )
    value = next(
        node.values[index]
        for node in ast.walk(tree)
        if isinstance(node, ast.Dict)
        for index, key in enumerate(node.keys)
        if key is fields[0]
    )
    assert ast.dump(value, include_attributes=False) == ast.dump(
        ast.parse("request.resp_type.value", mode="eval").body, include_attributes=False
    )


_SHARED_FACE_RECORDS = (
    "RegistryBinding",
    "RegistrySource",
    "RegistryInput",
    "DispatchContext",
    "DispatchContextSource",
    "GateWriter",
)


def _assert_shared_face_records(source: str) -> None:
    """The face records every face shares hold data and seams only: no plain import, no I/O or
    client module, no function body other than a Protocol stub, nothing else defined."""
    tree = ast.parse(source)
    assert not any(isinstance(node, ast.Import) for node in ast.walk(tree))
    allowed = {
        "dataclasses",
        "typing",
        "trader_domain.exec_ids",
        "trader_domain.guard_wire",
        "trader_domain.venue_amend",
        "trader_domain.venue_models",
        "trader_domain.venue_write_binding",
        "trader_domain.venues",
    }
    assert all(
        node.level == 0 and node.module in allowed
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    )
    # P5 E8 (PR52 review): the amend record is DATA, imported exactly once and by its own name,
    # never another venue_amend helper (moved here with DispatchContext from the Binance face).
    amendment_imports = [
        node
        for node in tree.body
        if isinstance(node, ast.ImportFrom) and node.module == "trader_domain.venue_amend"
    ]
    assert len(amendment_imports) == 1
    assert [(item.name, item.asname) for item in amendment_imports[0].names] == [
        ("DurableAmendContext", None)
    ]
    classes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
    assert tuple(node.name for node in classes) == _SHARED_FACE_RECORDS
    assert all(
        isinstance(node, (ast.ImportFrom, ast.ClassDef))
        or (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        )
        for node in tree.body
    )
    decorators = {id(item) for node in classes for item in node.decorator_list}
    assert all(
        id(node) in decorators and isinstance(node.func, ast.Name) and node.func.id == "dataclass"
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
    )
    for function in (node for node in ast.walk(tree) if isinstance(node, ast.AsyncFunctionDef)):
        assert len(function.body) == 1
        assert isinstance(function.body[0], ast.Expr)
        assert isinstance(function.body[0].value, ast.Constant)
        assert function.body[0].value.value is Ellipsis
    assert not any(isinstance(node, ast.FunctionDef) for node in ast.walk(tree))


def test_e8_exact_builder_data_and_gate_bridge_contexts() -> None:
    _assert_shared_face_records(
        (PROJECT_ROOT / "src/trader/adapters/base/face_context.py").read_text(encoding="utf-8")
    )
    _assert_e8_table_context(
        (PROJECT_ROOT / "src/trader/adapters/binance/trade_endpoints.py").read_text(
            encoding="utf-8"
        )
    )
    _assert_e8_face_context(
        (PROJECT_ROOT / "src/trader/adapters/binance/trade_face.py").read_text(encoding="utf-8")
    )
    _assert_e8_builder_context(
        (PROJECT_ROOT / "src/trader_domain/binance_write.py").read_text(encoding="utf-8")
    )


@pytest.mark.parametrize(
    "addition",
    [
        "import socket\n",
        "from trader.adapters.base.sbox_client import SbxClient\n",
        "def send() -> None:\n    pass\n",
        "class Sender:\n    pass\n",
        "open('foreign', 'w')\n",
    ],
)
def test_the_shared_face_records_cannot_grow_io_or_behaviour(addition: str) -> None:
    source = (PROJECT_ROOT / "src/trader/adapters/base/face_context.py").read_text(encoding="utf-8")
    _assert_shared_face_records(source)
    with pytest.raises(AssertionError):
        _assert_shared_face_records(source + "\n" + addition)


@pytest.mark.parametrize("fault", ["path", "verb", "stream", "execute", "alias"])
def test_e8_builder_literal_grants_cannot_hide_another_route_or_io(fault: str) -> None:
    source = (PROJECT_ROOT / "src/trader/adapters/binance/trade_endpoints.py").read_text(
        encoding="utf-8"
    )
    if fault == "path":
        changed = source.replace("/fapi/v1/order", "/fapi/v1/batchOrders", 1)
    elif fault == "verb":
        changed = source.replace('"POST"', '"PATCH"', 1)
    elif fault == "stream":
        changed = source.replace(
            "STREAM_SESSION_TABLE: tuple[WriteRow, ...] = ()",
            "STREAM_SESSION_TABLE: tuple[WriteRow, ...] = (WRITE_TABLE[0],)",
        )
    elif fault == "execute":
        changed = source + "\nopen('foreign', 'w')\n"
    else:
        changed = source.replace(
            "from trader_domain.venue_write_binding import WriteOperation, WriteRow",
            "from trader_domain.venue_write_binding import WriteOperation, WriteRow as make",
        )
    assert changed != source
    with pytest.raises(AssertionError):
        _assert_e8_table_context(changed)


@pytest.mark.parametrize("fault", ["response_parameter", "builder_io", "builder_copy"])
def test_e8_one_builder_keeps_its_exact_response_field_and_no_io(fault: str) -> None:
    builder = (PROJECT_ROOT / "src/trader_domain/binance_write.py").read_text(encoding="utf-8")
    face = (PROJECT_ROOT / "src/trader/adapters/binance/trade_face.py").read_text(encoding="utf-8")
    if fault == "response_parameter":
        changed = builder.replace(
            '"newOrderRespType": request.resp_type.value', '"newOrderRespType": send()', 1
        )
        assert changed != builder
        with pytest.raises(AssertionError):
            _assert_e8_builder_context(changed)
    elif fault == "builder_io":
        changed = builder + "\nimport socket\n"
        with pytest.raises(AssertionError):
            _assert_e8_builder_context(changed)
    else:
        # A second copy of the parameter rules in the face would drift from the stored hash.
        changed = face + '\n_COPY = {"newOrderRespType": "RESULT"}\n'
        with pytest.raises(AssertionError):
            _assert_e8_face_context(changed)


@pytest.mark.parametrize("fault", ["token", "http_import", "mapping"])
def test_e8_named_write_grants_remain_token_first_keyless_bridge_only(fault: str) -> None:
    source = (PROJECT_ROOT / "src/trader/adapters/binance/trade_face.py").read_text(
        encoding="utf-8"
    )
    if fault == "token":
        changed = source.replace(
            "self, token: DispatchToken, request: OrderRequest",
            "self, request: OrderRequest, token: DispatchToken",
            1,
        )
    elif fault == "http_import":
        changed = source + "\nimport http.client\n"
    else:
        changed = source.replace(
            "self._run(WriteOperation.ORDER_NEW, token",
            "self._run(WriteOperation.LEVERAGE, token",
            1,
        )
    assert changed != source
    with pytest.raises(AssertionError):
        _assert_e8_face_context(changed)


def _assert_e8_shared_data(source: str) -> None:
    tree = ast.parse(source)
    assert len(tree.body) == 6
    imports = [node for node in tree.body if isinstance(node, ast.ImportFrom)]
    assert [node.module for node in imports] == [
        "dataclasses",
        "enum",
        "trader_domain.contract_family",
    ]
    assert all(
        node.level == 0 and all(alias.asname is None and alias.name != "*" for alias in node.names)
        for node in imports
    )
    classes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
    assert [node.name for node in classes] == ["WriteOperation", "WriteRow"]
    operation, row = classes
    values = {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in operation.body
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
    }
    assert values == {
        name: name
        for name in (
            "ORDER_NEW",
            "ORDER_CANCEL",
            "ORDER_AMEND",
            "ALGO_NEW",
            "ALGO_CANCEL",
            "LEVERAGE",
            "MARGIN_TYPE",
        )
    }
    assert len(operation.body) == 7
    assert len(row.decorator_list) == 1
    decorator = row.decorator_list[0]
    assert isinstance(decorator, ast.Call)
    assert isinstance(decorator.func, ast.Name)
    assert decorator.func.id == "dataclass"
    assert decorator.args == []
    assert {item.arg: ast.literal_eval(item.value) for item in decorator.keywords} == {
        "frozen": True,
        "slots": True,
    }
    fields = [node for node in row.body if isinstance(node, ast.AnnAssign)]
    assert len(row.body) == 7
    assert [(ast.unparse(node.target), ast.unparse(node.annotation)) for node in fields] == [
        ("endpoint_id", "str"),
        ("segment", "ContractVenue"),
        ("operation", "WriteOperation"),
        ("method", "str"),
        ("path", "str"),
        ("algo_params_verified", "bool | None"),
    ]
    assert all(node.value is None for node in fields)
    assert not any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Import))
        for node in ast.walk(tree)
    )


def test_e8_shared_binding_types_are_frozen_pure_data_without_defaults() -> None:
    source = (PROJECT_ROOT / "src/trader_domain/venue_write_binding.py").read_text(encoding="utf-8")
    _assert_e8_shared_data(source)


@pytest.mark.parametrize("fault", ["core_import", "mutable", "default", "execute"])
def test_e8_shared_type_move_cannot_add_runtime_or_authority(fault: str) -> None:
    source = (PROJECT_ROOT / "src/trader_domain/venue_write_binding.py").read_text(encoding="utf-8")
    if fault == "core_import":
        changed = source + "\nimport trader.config\n"
    elif fault == "mutable":
        changed = source.replace("frozen=True", "frozen=False")
    elif fault == "default":
        changed = source.replace("endpoint_id: str", "endpoint_id: str = 'FOREIGN'")
    else:
        changed = source + "\nopen('foreign')\n"
    assert changed != source
    with pytest.raises(AssertionError):
        _assert_e8_shared_data(changed)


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


@pytest.mark.parametrize("replacement", ["DurableAmendContext as unchecked", "native_request"])
def test_e8_amendment_data_import_is_exact_and_cannot_borrow_another_helper(
    replacement: str,
) -> None:
    # The amend record moved with DispatchContext into the shared face records (MV17/MV18).
    source = (SRC_ROOT / "trader/adapters/base/face_context.py").read_text(encoding="utf-8")
    changed = source.replace(
        "from trader_domain.venue_amend import DurableAmendContext",
        "from trader_domain.venue_amend import " + replacement,
    )
    assert changed != source
    with pytest.raises(AssertionError):
        _assert_shared_face_records(changed)


def test_e8_face_cannot_import_the_amend_helpers_itself() -> None:
    """The Binance face reads the amend record only through the shared DispatchContext."""
    source = (SRC_ROOT / "trader/adapters/binance/trade_face.py").read_text(encoding="utf-8")
    _assert_e8_face_context(source)
    for added in ("DurableAmendContext", "native_request"):
        changed = source.replace(
            "import asyncio\n",
            f"import asyncio\nfrom trader_domain.venue_amend import {added}\n",
            1,
        )
        assert changed != source
        with pytest.raises(AssertionError):
            _assert_e8_face_context(changed)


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


SI5_GATE_FILES = frozenset(
    {
        "src/trader_safebox/gate/listenkey.py",
        "src/trader_safebox/gate/weight.py",
        "src/trader_safebox/gate/websock.py",
    }
)


def _assert_si5_gate_stream_occurrences(findings: list[Violation]) -> None:
    """The SI5 gate I/O identities at exactly their occurrences; any other stream finding in a
    gate file, or one more occurrence of a pinned one, fails."""
    expected = (
        ("src/trader_safebox/gate/weight.py", "SCOPE-STREAM", "literal 'BN-CM-LISTEN-KEY-KEEP'", 1),
        ("src/trader_safebox/gate/weight.py", "SCOPE-STREAM", "literal 'BN-CM-LISTEN-KEY-NEW'", 1),
        ("src/trader_safebox/gate/weight.py", "SCOPE-STREAM", "literal 'BN-UM-LISTEN-KEY-KEEP'", 1),
        ("src/trader_safebox/gate/weight.py", "SCOPE-STREAM", "literal 'BN-UM-LISTEN-KEY-NEW'", 1),
        ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "identifier ListenKey", 5),
        ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "identifier ListenKeys", 1),
        ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "identifier _LISTEN_KEY_RE", 2),
        (
            "src/trader_safebox/gate/listenkey.py",
            "SCOPE-STREAM",
            "literal 'BN-CM-LISTEN-KEY-KEEP'",
            1,
        ),
        (
            "src/trader_safebox/gate/listenkey.py",
            "SCOPE-STREAM",
            "literal 'BN-CM-LISTEN-KEY-NEW'",
            1,
        ),
        (
            "src/trader_safebox/gate/listenkey.py",
            "SCOPE-STREAM",
            "literal 'BN-UM-LISTEN-KEY-KEEP'",
            1,
        ),
        (
            "src/trader_safebox/gate/listenkey.py",
            "SCOPE-STREAM",
            "literal 'BN-UM-LISTEN-KEY-NEW'",
            1,
        ),
        ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'ListenKey(***)'", 3),
        ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'POST'", 1),
        ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'PUT'", 1),
        ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'listenKey'", 2),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "identifier ListenKey", 5),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "identifier ListenKeys", 3),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "identifier _listen_keys", 8),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "identifier listen_keys", 4),
        (
            "src/trader_safebox/gate/websock.py",
            "SCOPE-STREAM",
            "identifier trader_safebox.gate.listenkey",
            1,
        ),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "kraken frame event", 1),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal '/private/ws/'", 1),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal '/v5/private'", 1),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal '/ws/v5/private'", 1),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'account_log'", 1),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'listenKey'", 1),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'listenKeyExpired'", 1),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'notifications_auth'", 1),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'open_orders_verbose'", 1),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'open_positions'", 1),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'original_challenge'", 2),
        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'signed_challenge'", 2),
    )
    actual = sorted(
        (finding.path, finding.rule, finding.detail)
        for finding in findings
        if finding.path.startswith("src/trader_safebox/gate/") and finding.rule == "SCOPE-STREAM"
    )
    wanted = sorted(
        (path, rule, detail) for path, rule, detail, count in expected for _ in range(count)
    )
    assert actual == wanted
    assert {row[0] for row in expected} == SI5_GATE_FILES
    assert tuple(row[:3] for row in expected) == PINNED_SB_GATE_STREAM


SI6_GUARD_FILES = frozenset({"src/trader_safebox/guard/shell.py"})


def _assert_si6_guard_stream_occurrences(findings: list[Violation]) -> None:
    """The SI6 guard read paths at exactly their occurrences; any other stream finding in a guard
    file, or one more occurrence of a pinned one, fails."""
    expected = (
        ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/v5/order/realtime'", 1),
        (
            "src/trader_safebox/guard/shell.py",
            "SCOPE-STREAM",
            "literal '/v5/account/transaction-log'",
            1,
        ),
        ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/api/v5/account/bills'", 1),
        (
            "src/trader_safebox/guard/shell.py",
            "SCOPE-STREAM",
            "literal '/derivatives/api/v3/leveragepreferences'",
            1,
        ),
        (
            "src/trader_safebox/guard/shell.py",
            "SCOPE-STREAM",
            "literal '/derivatives/api/v3/pnlpreferences'",
            1,
        ),
        ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/fapi/v1/order'", 2),
        ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/fapi/v1/algoOrder'", 1),
    )
    actual = sorted(
        (finding.path, finding.rule, finding.detail)
        for finding in findings
        if finding.path.startswith("src/trader_safebox/guard/") and finding.rule == "SCOPE-STREAM"
    )
    wanted = sorted(
        (path, rule, detail) for path, rule, detail, count in expected for _ in range(count)
    )
    assert actual == wanted
    assert {row[0] for row in expected} == SI6_GUARD_FILES
    assert tuple(row[:3] for row in expected) == PINNED_SB_GUARD_STREAM


def _assert_si8_page_stream_occurrences(findings: list[Violation]) -> None:
    """The SI8 page's one stream identity (sbweb's inbound POST, 4.8) at exactly one occurrence;
    any other stream finding under approve/ fails."""
    expected = (("src/trader_safebox/approve/web.py", "SCOPE-STREAM", "identifier POST", 1),)
    actual = sorted(
        (finding.path, finding.rule, finding.detail)
        for finding in findings
        if finding.path.startswith("src/trader_safebox/approve/") and finding.rule == "SCOPE-STREAM"
    )
    wanted = sorted(
        (path, rule, detail) for path, rule, detail, count in expected for _ in range(count)
    )
    assert actual == wanted
    assert tuple(row[:3] for row in expected) == PINNED_SB_PAGE_STREAM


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


# E10: independently literal-pinned DATA contexts, never a private stream capability.
def _assert_e10_sim_expiry_data_context(exchange_source: str, script_source: str) -> None:
    exchange, script = ast.parse(exchange_source), ast.parse(script_source)
    parents = {child: node for node in ast.walk(exchange) for child in ast.iter_child_nodes(node)}
    imports = [
        node
        for node in exchange.body
        if isinstance(node, ast.ImportFrom) and node.module == "trader_domain.user_events"
    ]
    assert len(imports) == 1
    assert [
        (alias.name, alias.asname) for alias in imports[0].names if alias.name == "ListenKeyExpired"
    ] == [("ListenKeyExpired", None)]
    calls = [
        node
        for node in ast.walk(exchange)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "ListenKeyExpired"
    ]
    assert len(calls) == 1
    expected = ast.parse(
        'ListenKeyExpired(kind="listenKeyExpired", stamp=self._stamp(self.clock.now_utc_ns()))',
        mode="eval",
    ).body
    assert ast.dump(calls[0], include_attributes=False) == ast.dump(
        expected, include_attributes=False
    )
    assert isinstance(parents[calls[0]], ast.Yield)
    owner = parents[calls[0]]
    while owner in parents and not isinstance(owner, (ast.FunctionDef, ast.AsyncFunctionDef)):
        owner = parents[owner]
    assert isinstance(owner, ast.AsyncFunctionDef)
    assert owner.name == "events"
    names = [
        node
        for node in ast.walk(exchange)
        if isinstance(node, ast.Name) and node.id == "ListenKeyExpired"
    ]
    assert names == [calls[0].func]
    literals = [
        node
        for node in ast.walk(exchange)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and "listenkey" in node.value.lower()
    ]
    assert len(literals) == 1
    assert literals[0].value == "listenKeyExpired"
    attributes = [
        node
        for node in ast.walk(exchange)
        if isinstance(node, ast.Attribute) and node.attr == "LISTENKEY_EXPIRE"
    ]
    assert len(attributes) == 2
    for node in attributes:
        assert isinstance(node.value, ast.Name)
        assert node.value.id == "FaultKind"
        parent = parents[node]
        if isinstance(parent, ast.Compare):
            expected_compare = ast.parse(
                "fault.kind is FaultKind.LISTENKEY_EXPIRE", mode="eval"
            ).body
            assert ast.dump(parent, include_attributes=False) == ast.dump(
                expected_compare, include_attributes=False
            )
        else:
            assert isinstance(parent, ast.Set)
            expected_set = ast.parse(
                "{FaultKind.LISTENKEY_EXPIRE, FaultKind.DISCONNECT_24H}", mode="eval"
            ).body
            assert ast.dump(parent, include_attributes=False) == ast.dump(
                expected_set, include_attributes=False
            )
    _assert_e10_sim_expiry_catalog(script)
    # No shadowing of the native notification type or fault enum can inherit a grant.
    for module in (exchange, script):
        assert not [
            node
            for node in ast.walk(module)
            if isinstance(node, ast.Name)
            and isinstance(node.ctx, ast.Store)
            and node.id in {"ListenKeyExpired", "FaultKind"}
        ]


def _assert_e10_sim_expiry_catalog(script: ast.Module) -> None:
    classes = [
        node for node in script.body if isinstance(node, ast.ClassDef) and node.name == "FaultKind"
    ]
    assert len(classes) == 1
    assert len(classes[0].bases) == 1
    assert isinstance(classes[0].bases[0], ast.Name)
    assert classes[0].bases[0].id == "StrEnum"
    assignments = [
        node
        for node in classes[0].body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "LISTENKEY_EXPIRE"
            for target in node.targets
        )
    ]
    assert len(assignments) == 1
    assert ast.dump(assignments[0], include_attributes=False) == ast.dump(
        ast.parse('LISTENKEY_EXPIRE = "LISTENKEY_EXPIRE"').body[0], include_attributes=False
    )
    script_names = [
        node
        for node in ast.walk(script)
        if isinstance(node, ast.Name) and node.id == "LISTENKEY_EXPIRE"
    ]
    assert script_names == assignments[0].targets
    script_literals = [
        node
        for node in ast.walk(script)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and "listenkey" in node.value.lower()
    ]
    assert len(script_literals) == 1
    assert script_literals[0] is assignments[0].value
    script_attributes = [
        node
        for node in ast.walk(script)
        if isinstance(node, ast.Attribute) and node.attr == "LISTENKEY_EXPIRE"
    ]
    assert len(script_attributes) == 1
    sets = [
        node
        for node in script.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == "STREAM_KINDS"
    ]
    assert len(sets) == 1
    expected_annotation = ast.parse("Final[frozenset[FaultKind]]", mode="eval").body
    assert ast.dump(sets[0].annotation, include_attributes=False) == ast.dump(
        expected_annotation, include_attributes=False
    )
    bindings = [
        node
        for node in ast.walk(script)
        if isinstance(node, ast.Name)
        and isinstance(node.ctx, ast.Store)
        and node.id == "STREAM_KINDS"
    ]
    assert bindings == [sets[0].target]
    assert isinstance(sets[0].value, ast.Call)
    expected_stream = ast.parse(
        (
            "frozenset({FaultKind.STREAM_DROP, FaultKind.STREAM_DUP, "
            "FaultKind.STREAM_REORDER, FaultKind.STREAM_DELAY, "
            "FaultKind.LISTENKEY_EXPIRE, FaultKind.DISCONNECT_24H})"
        ),
        mode="eval",
    ).body
    assert ast.dump(sets[0].value, include_attributes=False) == ast.dump(
        expected_stream, include_attributes=False
    )


def test_e10_sim_expiry_data_context_is_exact() -> None:
    _assert_e10_sim_expiry_data_context(
        (SRC_ROOT / "trader/adapters/sim/exchange.py").read_text(encoding="utf-8"),
        (SRC_ROOT / "trader/adapters/sim/scripts.py").read_text(encoding="utf-8"),
    )


@pytest.mark.parametrize(
    "fault", ["native-call", "payload", "read", "extra-name", "shadow", "catalog", "extra-literal"]
)
def test_e10_sim_expiry_data_rows_cannot_hide_runtime_private_use(fault: str) -> None:
    exchange = (SRC_ROOT / "trader/adapters/sim/exchange.py").read_text(encoding="utf-8")
    script = (SRC_ROOT / "trader/adapters/sim/scripts.py").read_text(encoding="utf-8")
    if fault == "native-call":
        exchange = exchange.replace('kind="listenKeyExpired"', "kind=fetch()", 1)
    elif fault == "payload":
        exchange = exchange.replace(
            "stamp=self._stamp(self.clock.now_utc_ns())", "stamp=read_credentials()", 1
        )
    elif fault == "read":
        exchange += "\nListenKeyExpired.read()\n"
    elif fault == "extra-name":
        exchange += "\nother = FaultKind.LISTENKEY_EXPIRE\n"
    elif fault == "shadow":
        exchange += "\nListenKeyExpired = dict\n"
    elif fault == "catalog":
        script = script.replace(
            'LISTENKEY_EXPIRE = "LISTENKEY_EXPIRE"', "LISTENKEY_EXPIRE = read_secret()", 1
        )
    else:
        script += '\nother = "LISTENKEY_EXPIRE"\n'
    with pytest.raises(AssertionError):
        _assert_e10_sim_expiry_data_context(exchange, script)


def _assert_si7_local_sql_context(source: str) -> None:
    tree = ast.parse(source)
    literals = [n for n in ast.walk(tree) if isinstance(n, ast.Constant) and n.value == "DELETE"]
    assert len(literals) == 1
    owner = next(
        n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "LedgerTransaction"
    )
    method = next(n for n in owner.body if isinstance(n, ast.FunctionDef) and n.name == "change")
    expected = ast.dump(
        ast.parse(
            'words[0].upper() not in {"CREATE", "INSERT", "UPDATE", "DELETE"}', mode="eval"
        ).body
    )
    comparisons = [
        n for n in ast.walk(method) if isinstance(n, ast.Compare) and ast.dump(n) == expected
    ]
    assert len(comparisons) == 1
    assert any(n is literals[0] for n in ast.walk(comparisons[0]))


def test_si7_local_sql_row_is_identity_owned_and_confined_to_its_validator() -> None:
    owned = pinned_safe_box_consent_stream_grants()
    assert len(owned) == 1
    row = owned[0]
    assert (row.path, row.rule, row.detail) == PINNED_SB_CONSENT_STREAM[0]
    copied = Grant(row.path, row.rule, row.detail, row.document, row.reason)
    assert copied == row
    assert copied is not row
    assert pinned_safe_box_consent_stream_grants((copied,)) == ()
    assert pinned_safe_box_consent_stream_grants((row,)) == (row,)
    _assert_si7_local_sql_context(
        (SRC_ROOT / row.path.removeprefix("src/")).read_text(encoding="utf-8")
    )


@pytest.mark.parametrize("fault", ["extra", "other_context", "reversed_guard", "moved_method"])
def test_si7_local_sql_row_cannot_hide_another_delete_context(fault: str) -> None:
    source = (SRC_ROOT / "trader_safebox/ledger.py").read_text(encoding="utf-8")
    expression = 'words[0].upper() not in {"CREATE", "INSERT", "UPDATE", "DELETE"}'
    assert expression in source
    if fault == "extra":
        changed = source + '\n_extra = "DELETE"\n'
    elif fault == "other_context":
        changed = (
            source.replace('"UPDATE", "DELETE"', '"UPDATE", "SELECT"') + '\n_extra = "DELETE"\n'
        )
    elif fault == "reversed_guard":
        changed = source.replace(expression, expression.replace("not in", "in"))
    else:
        changed = source.replace("def change(", "def other(")
    assert changed != source
    with pytest.raises((AssertionError, StopIteration)):
        _assert_si7_local_sql_context(changed)


def _assert_l12_closed_vocabulary_bindings(
    prelude: ast.Module, security: ast.Module, owner: ast.ClassDef
) -> None:
    closed_names = {"StrEnum", "WriteMethod"}
    for tree, expected_imports in (
        (prelude, [(0, "enum", "StrEnum", None)]),
        (
            security,
            [
                (0, "enum", "StrEnum", None),
                (0, "trader_domain.portal_http_prelude", "WriteMethod", None),
            ],
        ),
    ):
        import_bindings: list[tuple[int, str | None, str, str | None]] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert all(alias.name != "*" for alias in node.names)
                import_bindings.extend(
                    (node.level, node.module, alias.name, alias.asname)
                    for alias in node.names
                    if (alias.asname or alias.name) in closed_names
                )
            elif isinstance(node, ast.Import):
                assert not any(
                    (alias.asname or alias.name.split(".")[0]) in closed_names
                    for alias in node.names
                )
            elif isinstance(node, ast.arg):
                assert node.arg not in closed_names
            elif isinstance(node, (ast.Global, ast.Nonlocal)):
                assert closed_names.isdisjoint(node.names)
            elif not isinstance(node, ast.alias):
                if getattr(node, "name", None) in closed_names:
                    assert node is owner
                assert getattr(node, "rest", None) not in closed_names
        assert import_bindings == expected_imports


def _assert_l12_http_policy_data_context(prelude_source: str, security_source: str) -> None:
    """The exact browser vocabulary cannot grant another occurrence or HTTP use."""
    prelude, security = ast.parse(prelude_source), ast.parse(security_source)
    expected = (
        ("src/trader_domain/portal_http_prelude.py", "SCOPE-STREAM", "identifier POST"),
        ("src/trader_domain/portal_http_prelude.py", "SCOPE-STREAM", "literal 'POST'"),
        ("src/trader_domain/portal_http_prelude.py", "SCOPE-STREAM", "identifier PUT"),
        ("src/trader_domain/portal_http_prelude.py", "SCOPE-STREAM", "literal 'PUT'"),
        ("src/trader_domain/portal_http_prelude.py", "SCOPE-STREAM", "identifier DELETE"),
        ("src/trader_domain/portal_http_prelude.py", "SCOPE-STREAM", "literal 'DELETE'"),
        ("src/trader_dash/security.py", "SCOPE-STREAM", "identifier POST"),
        ("src/trader_dash/security.py", "SCOPE-STREAM", "identifier POST"),
        ("src/trader_dash/security.py", "SCOPE-STREAM", "identifier POST"),
    )
    findings = scan_scope_law(prelude, "src/trader_domain/portal_http_prelude.py")
    findings += scan_scope_law(security, "src/trader_dash/security.py")
    assert sorted((row.path, row.rule, row.detail) for row in findings) == sorted(expected)
    owners = [n for n in prelude.body if isinstance(n, ast.ClassDef) and n.name == "WriteMethod"]
    assert len(owners) == 1
    owner = owners[0]
    assert owner.decorator_list == []
    assert owner.keywords == []
    assert owner.type_params == []
    _assert_l12_closed_vocabulary_bindings(prelude, security, owner)
    assert [ast.dump(base) for base in owner.bases] == [
        ast.dump(ast.parse("StrEnum", mode="eval").body)
    ]
    assert [ast.dump(node) for node in owner.body] == [
        ast.dump(node) for node in ast.parse('POST = "POST"\nPUT = "PUT"\nDELETE = "DELETE"').body
    ]
    assert any(
        isinstance(node, ast.ImportFrom)
        and node.module == "enum"
        and any(alias.name == "StrEnum" and alias.asname is None for alias in node.names)
        for node in prelude.body
    )
    for tree in (prelude, security):
        assert not any(
            isinstance(node, ast.Name)
            and node.id in {"WriteMethod", "StrEnum"}
            and isinstance(node.ctx, ast.Store)
            for node in ast.walk(tree)
        )
    assert not any(
        isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "WriteMethod"
        for node in ast.walk(security)
    )
    assert any(
        isinstance(node, ast.ImportFrom)
        and node.module == "trader_domain.portal_http_prelude"
        and any(alias.name == "WriteMethod" and alias.asname is None for alias in node.names)
        for node in security.body
    )
    portal = next(
        node
        for node in security.body
        if isinstance(node, ast.ClassDef) and node.name == "PortalSecurity"
    )
    verb_uses = [
        node
        for node in ast.walk(security)
        if isinstance(node, ast.Attribute) and node.attr == "POST"
    ]
    assert len(verb_uses) == 3
    contexts = (
        ("_initial_metadata", "self._metadata(facts, WriteMethod.POST)"),
        ("rotate_csrf", "self._ordinary(facts, cookie, WriteMethod.POST)"),
        ("rotate_csrf", "self._metadata(facts, WriteMethod.POST)"),
    )
    owned_uses = []
    for method_name, expression in contexts:
        methods = [
            node
            for node in portal.body
            if isinstance(node, ast.FunctionDef) and node.name == method_name
        ]
        assert len(methods) == 1
        method = methods[0]
        if method_name == "_initial_metadata":
            assert [arg.arg for arg in method.args.args] == ["self", "facts", "path", "expected"]
        expected_call = ast.dump(ast.parse(expression, mode="eval").body)
        calls = [
            node
            for node in ast.walk(method)
            if isinstance(node, ast.Call) and ast.dump(node) == expected_call
        ]
        assert len(calls) == 1
        owned_uses.append(calls[0].args[-1])
    assert len({id(node) for node in owned_uses}) == 3
    assert all(any(node is owned for owned in owned_uses) for node in verb_uses)


def test_l12_http_policy_rows_are_owned_data_with_exact_context() -> None:
    assert PINNED_PORTAL_HTTP_STREAM == (
        ("src/trader_domain/portal_http_prelude.py", "SCOPE-STREAM", "identifier POST"),
        ("src/trader_domain/portal_http_prelude.py", "SCOPE-STREAM", "literal 'POST'"),
        ("src/trader_domain/portal_http_prelude.py", "SCOPE-STREAM", "identifier PUT"),
        ("src/trader_domain/portal_http_prelude.py", "SCOPE-STREAM", "literal 'PUT'"),
        ("src/trader_domain/portal_http_prelude.py", "SCOPE-STREAM", "identifier DELETE"),
        ("src/trader_domain/portal_http_prelude.py", "SCOPE-STREAM", "literal 'DELETE'"),
        ("src/trader_dash/security.py", "SCOPE-STREAM", "identifier POST"),
    )
    owned = pinned_portal_http_stream_grants()
    assert len(owned) == 7
    assert tuple((row.path, row.rule, row.detail) for row in owned) == PINNED_PORTAL_HTTP_STREAM
    assert all(sum(row is grant for grant in ALL_GRANTS) == 1 for row in owned)
    earlier = PHASE_2_GRANTS + PHASE_3_GRANTS + PHASE_4_GRANTS + MV_GRANTS + SB_GRANTS + KR_GRANTS
    assert new_restricted_grants(earlier, PORTAL_HTTP_GRANTS) == list(owned)
    for row in owned:
        assert row.document == (
            ".cache/linux-design/PLAN.md L12; .cache/brain-design/PLAN.md B11; "
            ".cache/p17-design/PLAN.md FN2"
        )
        copied = Grant(row.path, row.rule, row.detail, row.document, row.reason)
        foreign = Grant("src/trader/other.py", row.rule, row.detail, row.document, row.reason)
        assert copied == row
        assert copied is not row
        assert pinned_portal_http_stream_grants((copied, foreign)) == ()
        assert pinned_portal_http_stream_grants((row,)) == (row,)
    _assert_l12_http_policy_data_context(
        (SRC_ROOT / "trader_domain/portal_http_prelude.py").read_text(encoding="utf-8"),
        (SRC_ROOT / "trader_dash/security.py").read_text(encoding="utf-8"),
    )


@pytest.mark.parametrize(
    "fault",
    [
        "extra-method",
        "wrong-value",
        "enum-executable",
        "method-shadow",
        "extra-consumer",
        "foreign-call",
        "moved-vocabulary",
        "foreign-import",
    ],
)
def test_l12_http_policy_rows_reject_context_or_capability_expansion(fault: str) -> None:
    prelude = (SRC_ROOT / "trader_domain/portal_http_prelude.py").read_text(encoding="utf-8")
    security = (SRC_ROOT / "trader_dash/security.py").read_text(encoding="utf-8")
    original = prelude, security
    if fault == "extra-method":
        prelude = prelude.replace('    POST = "POST"', '    PATCH = "PATCH"\n    POST = "POST"', 1)
    elif fault == "wrong-value":
        prelude = prelude.replace('    POST = "POST"', '    POST = "PUT"', 1)
    elif fault == "enum-executable":
        prelude = prelude.replace(
            '    POST = "POST"', '    effect = foreign_call()\n    POST = "POST"', 1
        )
    elif fault == "method-shadow":
        prelude += "\nWriteMethod = dict\n"
    elif fault == "extra-consumer":
        security += "\nother = WriteMethod.POST\n"
    elif fault == "foreign-call":
        security = security.replace(
            "self._metadata(facts, WriteMethod.POST)", "client.request(facts, WriteMethod.POST)", 1
        )
    elif fault == "moved-vocabulary":
        prelude = prelude.replace('    POST = "POST"\n', "", 1) + '\nPOST = "POST"\n'
    else:
        security = security.replace(
            "from trader_domain.portal_http_prelude import", "from foreign.policy import", 1
        )
    assert (prelude, security) != original
    with pytest.raises((AssertionError, StopIteration)):
        _assert_l12_http_policy_data_context(prelude, security)


@pytest.mark.parametrize(
    "fault",
    [
        "decorated-enum",
        "enum-metaclass",
        "enum-type-parameter",
        "import-shadow",
        "relative-import",
        "wildcard-import",
    ],
)
def test_l12_closed_declaration_rejects_binding_expansion(fault: str) -> None:
    prelude = (SRC_ROOT / "trader_domain/portal_http_prelude.py").read_text(encoding="utf-8")
    security = (SRC_ROOT / "trader_dash/security.py").read_text(encoding="utf-8")
    original = prelude
    if fault == "decorated-enum":
        prelude = prelude.replace(
            "class WriteMethod(StrEnum):", "@foreign_decorator\nclass WriteMethod(StrEnum):", 1
        )
    elif fault == "enum-metaclass":
        prelude = prelude.replace(
            "class WriteMethod(StrEnum):", "class WriteMethod(StrEnum, metaclass=foreign_class):", 1
        )
    elif fault == "enum-type-parameter":
        prelude = prelude.replace(
            "class WriteMethod(StrEnum):", "class WriteMethod[T = foreign_call()](StrEnum):", 1
        )
    elif fault == "import-shadow":
        prelude = prelude.replace(
            "class WriteMethod(StrEnum):",
            "from enum import Enum as StrEnum\n\nclass WriteMethod(StrEnum):",
            1,
        )
    elif fault == "relative-import":
        prelude = prelude.replace("from enum import StrEnum", "from .enum import StrEnum", 1)
    else:
        prelude += "\nfrom trader_domain.foreign_policy import *\n"
    assert prelude != original
    with pytest.raises((AssertionError, StopIteration)):
        _assert_l12_http_policy_data_context(prelude, security)


def _assert_portal_pairing_network_context(source: str) -> None:
    tree = ast.parse(source)
    constants = {
        node.target.id: node.value
        for node in tree.body
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
    }
    for name, expected in {
        "PORTAL_UID": 1002,
        "DEPLOY_UID": 1003,
        "SOCKET_GID": 1004,
        "DIRECTORY_MODE": 0o750,
        "SOCKET_MODE": 0o660,
        "IO_TIMEOUT_S": 1,
        "MAX_CLIENTS": 4,
    }.items():
        value = constants[name]
        assert value is not None
        assert ast.literal_eval(value) == expected
    for name, expected_path in {
        "PAIR_SOCKET": "/run/trader-portal/pair.sock",
        "_STATE_ROOT": "/data/portal",
    }.items():
        value = constants[name]
        assert isinstance(value, ast.Call)
        assert isinstance(value.func, ast.Name)
        assert value.func.id == "Path"
        assert len(value.args) == 1
        assert not value.keywords
        assert ast.literal_eval(value.args[0]) == expected_path
    socket_calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "socket"
    ]
    assert len(socket_calls) == 1
    expected_socket = ast.parse("socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)", mode="eval")
    assert ast.dump(socket_calls[0]) == ast.dump(expected_socket.body)
    native = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_native_process"
    )
    expected_native = ast.parse(
        """def _native_process() -> None:
    _require(
        condition=sys.platform == "linux"
        and os.getresuid() == (PORTAL_UID,) * 3
        and os.getresgid() == (PORTAL_UID,) * 3
    )
"""
    ).body[0]
    assert ast.dump(native) == ast.dump(expected_native)
    peer = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_peer_identity"
    )
    peer_reads = [
        node
        for node in ast.walk(peer)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "getsockopt"
    ]
    assert len(peer_reads) == 1
    expected_peer = ast.parse(
        "peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _PEER.size)", mode="eval"
    )
    assert ast.dump(peer_reads[0]) == ast.dump(expected_peer.body)
    expected_admission = ast.parse(
        "_require(condition=pid >= 0 and uid == DEPLOY_UID and gid >= 0)", mode="eval"
    )
    assert any(
        isinstance(node, ast.Call) and ast.dump(node) == ast.dump(expected_admission.body)
        for node in ast.walk(peer)
    )
    expected_io = {
        "_exact": ["sock_recv"],
        "_frame": ["sock_recv"],
        "_accept": ["sock_accept"],
        "_serve": ["sock_sendall"],
    }
    found: dict[str, list[str]] = {}
    for function in ast.walk(tree):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        names = [
            call.func.attr
            for call in ast.walk(function)
            if isinstance(call, ast.Call)
            and isinstance(call.func, ast.Attribute)
            and call.func.attr in {"sock_recv", "sock_accept", "sock_sendall"}
        ]
        if names:
            assert function.name not in found
            found[function.name] = sorted(names)
    assert found == {name: sorted(names) for name, names in expected_io.items()}


def test_early_portal_pairing_network_grants_are_exact_live_and_bounded() -> None:
    source = (SRC_ROOT / "trader_dash/pairing.py").read_text(encoding="utf-8")
    _assert_portal_pairing_network_context(source)
    findings = scan_scope_law(ast.parse(source), "src/trader_dash/pairing.py")
    assert [(row.path, row.rule, row.detail) for row in EARLY_PORTAL_GRANTS] == [
        ("src/trader_dash/pairing.py", "SCOPE-NET", "imports socket"),
        ("src/trader_dash/pairing.py", "SCOPE-NET", "calls sock_recv"),
        ("src/trader_dash/pairing.py", "SCOPE-NET", "calls sock_accept"),
        ("src/trader_dash/pairing.py", "SCOPE-NET", "calls sock_sendall"),
    ]
    assert len(findings) == 5
    assert [sum(row.matches(finding) for finding in findings) for row in EARLY_PORTAL_GRANTS] == [
        1,
        2,
        1,
        1,
    ]
    assert apply_grants(findings, EARLY_PORTAL_GRANTS) == []
    assert new_restricted_grants(BEFORE_EARLY_PORTAL_GRANTS, EARLY_PORTAL_GRANTS) == []
    assert all(sum(row is grant for grant in ALL_GRANTS) == 1 for row in EARLY_PORTAL_GRANTS)
    assert all(
        all(plan in row.document for plan in EARLY_PORTAL_PLANS) and row.reason
        for row in EARLY_PORTAL_GRANTS
    )


@pytest.mark.parametrize(
    "fault",
    [
        "inet",
        "portal_root",
        "core_peer",
        "other_path",
        "other_state",
        "extra_socket",
        "platform",
        "peer_option",
    ],
)
def test_early_portal_pairing_grant_does_not_admit_another_transport(fault: str) -> None:
    source = (SRC_ROOT / "trader_dash/pairing.py").read_text(encoding="utf-8")
    replacements = {
        "inet": (
            "socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)",
            "socket.socket(socket.AF_INET, socket.SOCK_STREAM)",
        ),
        "portal_root": ("PORTAL_UID: Final = 1002", "PORTAL_UID: Final = 0"),
        "core_peer": ("DEPLOY_UID: Final = 1003", "DEPLOY_UID: Final = 1001"),
        "other_path": ('Path("/run/trader-portal/pair.sock")', 'Path("/run/foreign.sock")'),
        "other_state": ('Path("/data/portal")', 'Path("/data/foreign")'),
        "platform": ('sys.platform == "linux"', 'sys.platform == "win32"'),
        "peer_option": ("socket.SO_PEERCRED, _PEER.size", "socket.SO_TYPE, _PEER.size"),
    }
    if fault == "extra_socket":
        changed = source + "\nforeign = socket.socket(socket.AF_INET, socket.SOCK_STREAM)\n"
    else:
        before, after = replacements[fault]
        assert source.count(before) == 1
        changed = source.replace(before, after, 1)
    assert changed != source
    with pytest.raises(AssertionError):
        _assert_portal_pairing_network_context(changed)


def _portal_core_class(tree: ast.Module, name: str) -> ast.ClassDef:
    rows = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == name]
    assert len(rows) == 1
    assert not rows[0].bases
    assert not rows[0].keywords
    assert not rows[0].type_params
    return rows[0]


def _portal_core_function(
    owner: ast.Module | ast.ClassDef, name: str
) -> ast.FunctionDef | ast.AsyncFunctionDef:
    rows = [
        node
        for node in owner.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name
    ]
    assert len(rows) == 1
    assert not rows[0].decorator_list
    assert not rows[0].type_params
    return rows[0]


def _portal_core_statements(body: list[ast.stmt], source: str, count: int = 1) -> list[ast.stmt]:
    expected = ast.parse(source).body
    assert len(expected) == 1
    rows = [node for node in body if ast.dump(node) == ast.dump(expected[0])]
    assert len(rows) == count
    return rows


def _portal_core_calls(node: ast.AST, source: str, count: int = 1) -> list[ast.Call]:
    expected = ast.parse(source, mode="eval").body
    assert isinstance(expected, ast.Call)
    rows = [
        call
        for call in ast.walk(node)
        if isinstance(call, ast.Call) and ast.dump(call) == ast.dump(expected)
    ]
    assert len(rows) == count
    return rows


def _assert_portal_core_bindings(tree: ast.Module) -> None:
    bindings = [
        (0, "", alias.name, alias.asname)
        if isinstance(node, ast.Import)
        else (node.level, node.module, alias.name, alias.asname)
        for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    ]
    expected = {
        (0, "__future__", "annotations", None),
        *(
            (0, "", name, None)
            for name in ("asyncio", "inspect", "os", "socket", "stat", "struct", "sys")
        ),
        (0, "collections.abc", "Awaitable", None),
        (0, "collections.abc", "Callable", None),
        (0, "dataclasses", "dataclass", None),
        (0, "dataclasses", "field", None),
        (0, "pathlib", "Path", None),
        (0, "typing", "Final", None),
        (0, "typing", "TYPE_CHECKING", None),
        (0, "typing", "cast", None),
        (0, "typing", "Self", None),
        (0, "types", "FunctionType", None),
        (0, "types", "MethodType", None),
        (0, "types", "CodeType", None),
        (0, "types", "TracebackType", None),
        (0, "trader_dash.security", "PortalSecurity", None),
        (0, "trader_dash.security", "http_source_check", None),
        (0, "trader_domain", "brain_adminwire", "aw"),
        (0, "trader_domain", "health_wire", "hw"),
        (0, "trader_domain.brain_catalog", "ProviderId", None),
        (0, "trader_domain.brain_portal_view", "BrainPortalView", None),
        (0, "trader_domain.brain_portal_view", "PortalRead", None),
        (0, "trader_domain.brain_records", "AdminVerb", None),
        (0, "trader_domain.health_wire", "FRAME_HEADER_BYTES", None),
        (0, "trader_domain.health_wire", "WireError", None),
        (0, "trader_domain.health_wire", "frame_length", None),
        (0, "trader_domain.portal_devices", "DeviceRecord", None),
        (0, "trader_domain.portal_http_prelude", "WriteMethod", None),
        (0, "trader_domain.portal_security", "RequestFacts", None),
    }
    assert len(bindings) == len(expected)
    assert set(bindings) == expected
    _portal_core_statements(
        tree.body,
        "if TYPE_CHECKING:\n    from collections.abc import Awaitable, Callable\n"
        "    from types import CodeType, TracebackType\n    from typing import Self",
    )
    protected = {alias or name for _, _, name, alias in expected}
    assert not any(
        (
            isinstance(node, ast.Name)
            and isinstance(node.ctx, (ast.Store, ast.Del))
            and node.id in protected
        )
        or (isinstance(node, ast.arg) and node.arg in protected)
        or (
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and node.name in protected
        )
        for node in ast.walk(tree)
    )
    socket_names = [
        node for node in ast.walk(tree) if isinstance(node, ast.Name) and node.id == "socket"
    ]
    socket_attrs = [
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "socket"
    ]
    assert len(socket_names) == len(socket_attrs) == 2
    assert sorted(socket_attrs) == ["SOL_SOCKET", "SO_PEERCRED"]


def _assert_portal_core_roles(tree: ast.Module) -> None:
    values = {
        node.target.id: node.value
        for node in tree.body
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
    }
    for name, expected in {
        "_CORE_UID": 1001,
        "_PORTAL_UID": 1002,
        "_SOCKET_MODE": 0o660,
        "_VERSION": 2,
    }.items():
        value = values[name]
        assert value is not None
        assert ast.literal_eval(value) == expected
    flags = ast.parse("os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC", mode="eval")
    directory_flags = values["_DIRECTORY"]
    assert directory_flags is not None
    assert ast.dump(directory_flags) == ast.dump(flags.body)
    _portal_core_calls(tree, 'struct.Struct("3i")')
    require = _portal_core_function(tree, "_require")
    expected_require = ast.parse(
        "def _require(*, condition: bool) -> None:\n"
        "    if not condition:\n        raise PortalCoreRefusedError\n"
    ).body[0]
    assert ast.dump(require) == ast.dump(expected_require)
    identity = _portal_core_function(tree, "_identity")
    _portal_core_statements(
        identity.body, "return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid"
    )
    directory = _portal_core_function(tree, "_directory")
    _portal_core_statements(
        directory.body,
        "_require(condition=stat.S_ISDIR(info.st_mode) and info.st_uid in "
        "(0, _CORE_UID) and stat.S_IMODE(info.st_mode) & 0o022 == 0)",
    )


def _assert_portal_core_endpoint(tree: ast.Module) -> None:
    endpoint = _portal_core_class(tree, "_Endpoint")
    assert len(endpoint.decorator_list) == 1
    assert ast.dump(endpoint.decorator_list[0]) == ast.dump(
        ast.Name(id="dataclass", ctx=ast.Load())
    )
    opened = _portal_core_function(endpoint, "open")
    _portal_core_statements(
        opened.body,
        "_require(condition=not self.directories and self.path.is_absolute() "
        'and self.path.name == "core.sock" and ".." not in self.path.parts)',
    )
    _portal_core_statements(
        opened.body, "info = os.stat(self.path.name, dir_fd=descriptor, follow_symlinks=False)"
    )
    _portal_core_statements(
        opened.body,
        "_require(condition=stat.S_ISSOCK(info.st_mode) and info.st_uid == "
        "_CORE_UID and stat.S_IMODE(info.st_mode) == _SOCKET_MODE and "
        "info.st_nlink == 1)",
    )
    _portal_core_statements(opened.body, "self.socket_identity = _identity(info)")
    _portal_core_statements(opened.body, "self.check()")
    directory = _portal_core_function(endpoint, "_open_directory")
    _portal_core_statements(directory.body, "descriptor = os.open(name, _DIRECTORY, dir_fd=parent)")
    _portal_core_calls(directory, "os.fstat(descriptor)")
    _portal_core_statements(
        directory.body, "self.directories.append((descriptor, _identity(info)))"
    )
    _portal_core_statements(directory.body, "_directory(info)")
    check = _portal_core_function(endpoint, "check")
    _portal_core_statements(
        check.body, "_require(condition=os.geteuid() == _PORTAL_UID and bool(self.directories))"
    )
    loops = [node for node in check.body if isinstance(node, ast.For)]
    assert len(loops) == 1
    _portal_core_calls(loops[0], "enumerate(self.directories)")
    _portal_core_statements(loops[0].body, "info = os.fstat(descriptor)")
    _portal_core_statements(loops[0].body, "_directory(info)")
    _portal_core_statements(loops[0].body, "_require(condition=_identity(info) == original)")
    _portal_core_calls(loops[0], 'Path("/").stat(follow_symlinks=False)')
    _portal_core_calls(
        loops[0],
        "os.stat(self.path.parts[index], dir_fd=self.directories[index - "
        "1][0], follow_symlinks=False)",
    )
    _portal_core_statements(loops[0].body, "_require(condition=_identity(path_info) == original)")
    _portal_core_statements(
        check.body,
        "info = os.stat(self.path.name, dir_fd=self.directories[-1][0], follow_symlinks=False)",
    )
    _portal_core_statements(
        check.body,
        "_require(condition=self.socket_identity is not None and "
        "_identity(info) == self.socket_identity and "
        "stat.S_ISSOCK(info.st_mode) and info.st_nlink == 1)",
    )


def _assert_portal_core_peer(tree: ast.Module) -> None:
    peer = _portal_core_function(tree, "_peer")
    _portal_core_statements(peer.body, "endpoint.check()")
    _portal_core_statements(peer.body, 'native = writer.get_extra_info("socket")')
    _portal_core_statements(peer.body, "_require(condition=native is not None)")
    _portal_core_statements(
        peer.body,
        "pid, uid, gid = _PEER.unpack(native.getsockopt(socket.SOL_SOCKET, "
        "socket.SO_PEERCRED, _PEER.size))",
    )
    _portal_core_statements(peer.body, "info = os.fstat(native.fileno())")
    _portal_core_statements(
        peer.body,
        "_require(condition=pid > 0 and uid == _CORE_UID and gid >= 0 and "
        "stat.S_ISSOCK(info.st_mode) and native.getpeername() == "
        "str(endpoint.path))",
    )
    _portal_core_statements(
        peer.body, "return native, native.fileno(), _identity(info), pid, uid, gid"
    )


def _portal_core_single_local_binding(
    tree: ast.Module, owner: ast.AsyncFunctionDef, name: str, source: str
) -> None:
    """Seal the actual consumed local, including all Store/Del binding shapes."""
    assignment = _portal_core_statements(
        [node for node in ast.walk(owner) if isinstance(node, ast.stmt)], source
    )[0]
    assert isinstance(assignment, ast.Assign)
    assert len(assignment.targets) == 1
    target = assignment.targets[0]
    assert isinstance(target, ast.Name)
    assert target.id == name
    assert any(node is owner for node in ast.walk(tree))
    stores = [
        node
        for node in ast.walk(owner)
        if isinstance(node, ast.Name)
        and node.id == name
        and isinstance(node.ctx, (ast.Store, ast.Del))
    ]
    assert len(stores) == 1
    assert stores[0] is target
    assert not any(
        (isinstance(node, ast.arg) and node.arg == name)
        or (isinstance(node, (ast.Global, ast.Nonlocal)) and name in node.names)
        for node in ast.walk(owner)
    )


def _assert_portal_core_frame_provenance(tree: ast.Module, read: ast.AsyncFunctionDef) -> None:
    _portal_core_single_local_binding(
        tree,
        read,
        "native_query",
        "native_query = PortalRead.model_validate({name: getattr(query, name) "
        "for name in PortalRead.model_fields}, strict=True)",
    )
    _portal_core_single_local_binding(
        tree,
        read,
        "message",
        "message = aw.AdminPortalReadV2(v=2, request_id=os.urandom(16).hex(), "
        'verb="brain.status", projection="private-portal/v1", query=native_query)',
    )
    _portal_core_single_local_binding(tree, read, "frame", "frame = aw.encode_request(message)")


def _assert_portal_core_request(client: ast.ClassDef) -> ast.AsyncFunctionDef:
    assert not client.decorator_list
    constructor = _portal_core_function(client, "__init__")
    _portal_core_statements(constructor.body, "_require(condition=isinstance(raw_path, Path))")
    _portal_core_statements(
        constructor.body,
        '_require(condition=raw_path.is_absolute() and raw_path.name == "core.sock")',
    )
    _portal_core_statements(constructor.body, "self._path = raw_path")
    read = _portal_core_function(client, "read")
    assert isinstance(read, ast.AsyncFunctionDef)
    _portal_core_statements(
        read.body,
        "_require(condition=not self._closed and not self._busy and "
        "self._cleanup is None and os.geteuid() == _PORTAL_UID and "
        "type(query) is PortalRead)",
    )
    _portal_core_calls(
        read,
        "PortalRead.model_validate({name: getattr(query, name) for name in "
        "PortalRead.model_fields}, strict=True)",
    )
    _portal_core_calls(
        read,
        "aw.AdminPortalReadV2(v=2, request_id=os.urandom(16).hex(), "
        'verb="brain.status", projection="private-portal/v1", '
        "query=native_query)",
    )
    _portal_core_statements(read.body, "frame = aw.encode_request(message)")
    _portal_core_statements(read.body, "endpoint = _Endpoint(self._path)")
    return read


def _assert_portal_core_exchange(tree: ast.Module, read: ast.AsyncFunctionDef) -> None:
    connections = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "open_unix_connection"
    ]
    client = _portal_core_class(tree, "PortalCoreClient")
    disable = _portal_core_function(client, "disable")
    health = _portal_core_function(client, "health")
    market = _portal_core_function(_portal_core_class(tree, "_MarketChannel"), "_open")
    assert len(connections) == 4
    assert connections == (
        _portal_core_calls(
            market,
            "asyncio.open_unix_connection(self._path, "
            "limit=hw.MAX_FRAME_BYTES + FRAME_HEADER_BYTES)",
        )
        + _portal_core_calls(read, "asyncio.open_unix_connection(self._path)")
        + _portal_core_calls(disable, "asyncio.open_unix_connection(self._path)")
        + _portal_core_calls(health, "asyncio.open_unix_connection(self._path)")
    )
    deadline = _portal_core_calls(read, "asyncio.timeout(_TIMEOUT_S)")[0]
    protected = [
        node
        for node in ast.walk(read)
        if isinstance(node, ast.AsyncWith)
        and len(node.items) == 1
        and node.items[0].context_expr is deadline
    ]
    assert len(protected) == 1
    body = protected[0].body
    critical = (
        "endpoint.open()",
        "reader, writer = await asyncio.open_unix_connection(self._path)",
        "original = _peer(writer, endpoint)",
        "writer.write(frame)",
        "await writer.drain()",
        "header = await reader.readexactly(FRAME_HEADER_BYTES)",
        "body = await reader.readexactly(frame_length(header))",
        "reply = aw.decode_reply(header + body)",
        "_require(condition=reply.request_id == message.request_id and reply.v == _VERSION)",
        "_require(condition=type(reply) is aw.AdminPortalStateV2)",
        "_require(condition=reply.query == native_query)",
        '_require(condition=await reader.read(1) == b"")',
        "result = reply.view",
    )
    positions = [_portal_core_statements(body, source)[0].lineno for source in critical]
    assert positions == sorted(positions)
    checks = _portal_core_statements(
        body, "_require(condition=_peer(writer, endpoint) == original)", 2
    )
    assert positions[4] < checks[0].lineno < positions[5]
    assert positions[-2] < checks[1].lineno < positions[-1]
    _portal_core_calls(read, "_peer(writer, endpoint)", 3)
    assert (
        len(
            [
                n
                for n in ast.walk(read)
                if isinstance(n, ast.Call)
                and isinstance(n.func, ast.Attribute)
                and n.func.attr == "write"
            ]
        )
        == 1
    )


def _assert_portal_core_cleanup(
    tree: ast.Module, client: ast.ClassDef, read: ast.AsyncFunctionDef
) -> None:
    exchange = _portal_core_function(tree, "_close_exchange")
    _portal_core_calls(exchange, "writer.close()")
    _portal_core_calls(exchange, "writer.wait_closed()")
    closing = [node for node in exchange.body if isinstance(node, ast.Try)]
    assert len(closing) == 1
    assert len(closing[0].handlers) == 1
    _portal_core_calls(closing[0].handlers[0], "endpoint.close()")
    _portal_core_statements(closing[0].orelse, "endpoint.close()")
    endpoint = _portal_core_class(tree, "_Endpoint")
    close = _portal_core_function(endpoint, "close")
    _portal_core_calls(close, "reversed(self.directories)")
    _portal_core_calls(close, "_require(condition=_identity(os.fstat(descriptor)) == original)")
    _portal_core_calls(close, "os.close(descriptor)")
    finish = _portal_core_function(client, "_finish")
    _portal_core_statements(
        finish.body, "task = asyncio.create_task(_close_exchange(writer, endpoint))"
    )
    _portal_core_statements(finish.body, "self._cleanup = task")
    _portal_core_calls(finish, "asyncio.shield(task)", 2)
    final = [node for node in finish.body if isinstance(node, ast.Try)]
    assert len(final) == 1
    _portal_core_statements(
        final[0].finalbody,
        "if task.done() and not task.cancelled() and task.exception() is "
        "None:\n    self._cleanup = None",
    )
    owned = [node for node in read.body if isinstance(node, ast.Try)]
    assert len(owned) == 1
    assert len(owned[0].handlers) == 1
    expected_failure = ast.parse(
        "try:\n    pass\n"
        "except BaseException as primary:\n"
        "    try:\n        await self._finish(writer, endpoint)\n"
        "    except BaseException as secondary:\n"
        "        raise primary from secondary\n    raise\n"
    ).body[0]
    assert isinstance(expected_failure, ast.Try)
    assert ast.dump(owned[0].handlers[0]) == ast.dump(expected_failure.handlers[0])
    _portal_core_statements(owned[0].orelse, "await self._finish(writer, endpoint)")
    _portal_core_statements(owned[0].orelse, "return result")


def _assert_portal_core_network_context(source: str) -> None:
    """A finite native read boundary, independent of whole-file bytes or formatting."""
    tree = ast.parse(source)
    _assert_portal_core_bindings(tree)
    _assert_portal_core_roles(tree)
    _assert_portal_core_endpoint(tree)
    _assert_portal_core_peer(tree)
    client = _portal_core_class(tree, "PortalCoreClient")
    read = _assert_portal_core_request(client)
    _assert_portal_core_frame_provenance(tree, read)
    _assert_portal_core_exchange(tree, read)
    _assert_portal_core_cleanup(tree, client, read)
    _assert_portal_disable_exchange(tree, client)
    _assert_portal_health_exchange(tree, client)
    _assert_portal_market_context(tree)


def test_portal_core_network_grants_are_exact_live_and_context_bounded() -> None:
    source = (SRC_ROOT / "trader_dash/core.py").read_text(encoding="utf-8")
    _assert_portal_core_network_context(source)
    _assert_portal_core_network_context(ast.unparse(ast.parse(source)))
    findings = [
        finding
        for finding in scan_scope_law(ast.parse(source), "src/trader_dash/core.py")
        if finding.rule == "SCOPE-NET"
    ]
    assert [(row.path, row.rule, row.detail) for row in PORTAL_CORE_GRANTS] == [
        ("src/trader_dash/core.py", "SCOPE-NET", "imports socket"),
        ("src/trader_dash/core.py", "SCOPE-NET", "calls open_unix_connection"),
    ]
    assert len(findings) == 5
    assert [sum(row.matches(finding) for finding in findings) for row in PORTAL_CORE_GRANTS] == [
        1,
        4,
    ]
    assert apply_grants(findings, PORTAL_CORE_GRANTS) == []
    assert new_restricted_grants(BEFORE_EARLY_PORTAL_GRANTS, PORTAL_CORE_GRANTS) == []
    assert all(sum(row is grant for grant in ALL_GRANTS) == 1 for row in PORTAL_CORE_GRANTS)
    assert all(
        all(plan in row.document for plan in EARLY_PORTAL_PLANS) and row.reason
        for row in PORTAL_CORE_GRANTS
    )
    assert all(
        all(row is not old for old in PORTAL_HTTP_GRANTS + EARLY_PORTAL_GRANTS)
        for row in PORTAL_CORE_GRANTS
    )


@pytest.mark.parametrize(
    "fault",
    [
        "inet",
        "extra_socket",
        "other_path",
        "portal_role",
        "core_role",
        "peer_option",
        "peer_uid",
        "no_first_peer",
        "write_verb",
        "mixed_tag",
        "skip_eof",
        "correlation",
        "unsafe_parent_flags",
        "unsafe_parent_mode",
        "follow_socket",
        "unowned_cleanup",
        "condition_neutralized",
        "frame_replaced",
        "cleanup_unawaited",
    ],
)
def test_portal_core_import_grant_cannot_admit_a_changed_native_context(fault: str) -> None:
    source = (SRC_ROOT / "trader_dash/core.py").read_text(encoding="utf-8")
    replacements = {
        "other_path": (
            "asyncio.open_unix_connection(self._path)",
            'asyncio.open_unix_connection(Path("/run/foreign.sock"))',
        ),
        "portal_role": ("_PORTAL_UID: Final = 1002", "_PORTAL_UID: Final = 0"),
        "core_role": ("_CORE_UID: Final = 1001", "_CORE_UID: Final = 1002"),
        "peer_option": ("socket.SO_PEERCRED, _PEER.size", "socket.SO_TYPE, _PEER.size"),
        "peer_uid": ("and uid == _CORE_UID", "and uid == _PORTAL_UID"),
        "no_first_peer": ("original = _peer(writer, endpoint)", "original = None"),
        "write_verb": ('verb="brain.status"', 'verb="brain.signin.start"'),
        "mixed_tag": ('projection="private-portal/v1"', 'projection="other-family/v1"'),
        "skip_eof": ('_require(condition=await reader.read(1) == b"")', "_require(condition=True)"),
        "correlation": (
            "reply.request_id == message.request_id",
            "reply.request_id == reply.request_id",
        ),
        "unsafe_parent_flags": ("os.O_DIRECTORY | os.O_NOFOLLOW", "os.O_DIRECTORY | os.O_CREAT"),
        "unsafe_parent_mode": (
            "stat.S_IMODE(info.st_mode) & 0o022 == 0",
            "stat.S_IMODE(info.st_mode) & 0o000 == 0",
        ),
        "follow_socket": (
            "os.stat(self.path.name, dir_fd=descriptor, follow_symlinks=False)",
            "os.stat(self.path.name, dir_fd=descriptor, follow_symlinks=True)",
        ),
        "unowned_cleanup": (
            "asyncio.create_task(_close_exchange(writer, endpoint))",
            "asyncio.create_task(_close_exchange(None, endpoint))",
        ),
        "condition_neutralized": (
            "def _require(*, condition: bool) -> None:\n    if not condition:",
            (
                "def _require(*, condition: bool) -> None:\n    condition = True\n    "
                "if not condition:"
            ),
        ),
        "frame_replaced": (
            "frame = aw.encode_request(message)",
            'frame = aw.encode_request(message)\n        frame = b"FOREIGN_FRAME_DATA"',
        ),
        "cleanup_unawaited": (
            "                await self._finish(writer, endpoint)",
            "                self._finish(writer, endpoint)",
        ),
    }
    if fault in {"inet", "extra_socket"}:
        family = "AF_INET" if fault == "inet" else "AF_UNIX"
        changed = source + f"\nforeign = socket.socket(socket.{family}, socket.SOCK_STREAM)\n"
    else:
        before, after = replacements[fault]
        if source.count(before) == 1:
            changed = source.replace(before, after, 1)
        else:
            tree = ast.parse(source)
            read = _portal_core_function(_portal_core_class(tree, "PortalCoreClient"), "read")
            assert isinstance(read, ast.AsyncFunctionDef)
            assert read.end_lineno is not None
            lines = source.splitlines(keepends=True)
            span = "".join(lines[read.lineno - 1 : read.end_lineno])
            parsed = ast.parse("class Owned:\n" + span).body[0]
            assert isinstance(parsed, ast.ClassDef)
            assert ast.dump(parsed.body[0]) == ast.dump(read)
            assert span.count(before) == 1
            replaced = span.replace(before, after, 1)
            ast.parse("class Owned:\n" + replaced)
            assert replaced.replace(after, before, 1) == span
            changed = (
                "".join(lines[: read.lineno - 1]) + replaced + "".join(lines[read.end_lineno :])
            )
    assert changed != source
    # The original scanner and these two rows alone cannot enforce native context.
    findings = [
        finding
        for finding in scan_scope_law(ast.parse(changed), "src/trader_dash/core.py")
        if finding.rule == "SCOPE-NET"
    ]
    assert apply_grants(findings, PORTAL_CORE_GRANTS) == []
    with pytest.raises(AssertionError):
        _assert_portal_core_network_context(changed)


def _assert_portal_app_import_context(tree: ast.Module) -> None:
    framework = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "fastapi"
    ]
    assert len(framework) == 1
    assert framework[0] in tree.body
    assert ast.dump(framework[0]) == ast.dump(ast.parse("from fastapi import FastAPI").body[0])
    types = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "starlette.types"
    ]
    assert len(types) == 1
    assert ast.dump(types[0]) == ast.dump(
        ast.parse("from starlette.types import Message, Receive, Scope, Send").body[0]
    )
    checking = [
        node
        for node in tree.body
        if isinstance(node, ast.If)
        and ast.dump(node.test) == ast.dump(ast.Name("TYPE_CHECKING", ast.Load()))
    ]
    assert len(checking) == 1
    assert not checking[0].orelse
    assert all(node in checking[0].body for node in types)
    _assert_portal_app_unshadowed_imports(tree, framework, types)


def _assert_portal_app_unshadowed_imports(
    tree: ast.Module, framework: list[ast.ImportFrom], types: list[ast.ImportFrom]
) -> None:
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                name = alias.asname or alias.name.split(".")[0]
                if alias.name.split(".")[0] in {"fastapi", "starlette"}:
                    assert node in framework + types
                if name == "FastAPI":
                    assert node is framework[0]
                if name == "TYPE_CHECKING":
                    assert isinstance(node, ast.ImportFrom)
                    assert node in tree.body
                    assert node.module == "typing"
                    assert alias.asname is None
        if isinstance(node, ast.Name) and node.id in {"FastAPI", "TYPE_CHECKING"}:
            assert isinstance(node.ctx, ast.Load)
        if isinstance(node, ast.arg):
            assert node.arg not in {"FastAPI", "TYPE_CHECKING"}
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            assert node.name not in {"FastAPI", "TYPE_CHECKING"}


def _assert_portal_app_factory_context(tree: ast.Module) -> None:
    expected = ast.parse(
        """
def _framework(owner: _HTTP | _Runtime) -> FastAPI:
    _sources(owner)
    _held(condition=type(owner) in (_HTTP, _Runtime))
    application = FastAPI(
        debug=False, docs_url=None, redoc_url=None, openapi_url=None,
        redirect_slashes=False,
        lifespan=owner.lifespan if type(owner) is _Runtime else None,
    )
    application.mount("/", owner)
    return application

def compose_http_app(security: PortalSecurity, client: PortalCoreClient) -> FastAPI:
    _sources(security, client)
    return _framework(_HTTP(security, client))

def create_app(core_path: Path) -> FastAPI:
    _sources()
    _held(
        condition=type(core_path) is type(Path("/"))
        and core_path.is_absolute() and core_path.name == "core.sock"
    )
    return _framework(_Runtime(core_path))
"""
    )
    for template in expected.body:
        assert isinstance(template, ast.FunctionDef)
        actual = _portal_core_function(tree, template.name)
        assert isinstance(actual, ast.FunctionDef)
        assert ast.dump(actual.args) == ast.dump(template.args)
        assert actual.returns is not None
        assert template.returns is not None
        assert ast.dump(actual.returns) == ast.dump(template.returns)
        body = actual.body
        if (
            isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)
        ):
            body = body[1:]
        assert [ast.dump(node) for node in body] == [ast.dump(node) for node in template.body]


def _assert_portal_app_network_context(source: str) -> None:
    tree = ast.parse(source)
    _assert_portal_app_import_context(tree)
    _assert_portal_app_factory_context(tree)
    constructors = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "FastAPI"
    ]
    assert len(constructors) == 1
    mounts = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "mount"
    ]
    assert len(mounts) == 1
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "FastAPI":
            parent = parents[node]
            assert (
                (parent is constructors[0] and constructors[0].func is node)
                or (isinstance(parent, ast.FunctionDef) and parent.returns is node)
                or (isinstance(parent, ast.arg) and parent.annotation is node)
            )


def _assert_portal_app_grant_identity(rows: tuple[Grant, ...], grants: tuple[Grant, ...]) -> None:
    assert len(rows) == len(PORTAL_APP_GRANTS) == 2
    assert all(row is owned for row, owned in zip(rows, PORTAL_APP_GRANTS, strict=True))
    assert all(sum(row is grant for grant in grants) == 1 for row in rows)


def test_portal_app_framework_grants_are_exact_live_and_context_bounded() -> None:
    source = (SRC_ROOT / "trader_dash/app.py").read_text(encoding="utf-8")
    _assert_portal_app_network_context(source)
    _assert_portal_app_network_context(ast.unparse(ast.parse(source)))
    findings = [
        finding
        for finding in scan_scope_law(ast.parse(source), "src/trader_dash/app.py")
        if finding.rule == "SCOPE-NET"
    ]
    assert [(row.path, row.rule, row.detail) for row in PORTAL_APP_GRANTS] == [
        ("src/trader_dash/app.py", "SCOPE-NET", "imports fastapi"),
        ("src/trader_dash/app.py", "SCOPE-NET", "imports starlette"),
    ]
    assert len(findings) == 2
    assert [sum(row.matches(finding) for finding in findings) for row in PORTAL_APP_GRANTS] == [
        1,
        1,
    ]
    assert apply_grants(findings, PORTAL_APP_GRANTS) == []
    assert new_restricted_grants(BEFORE_EARLY_PORTAL_GRANTS, PORTAL_APP_GRANTS) == []
    _assert_portal_app_grant_identity(PORTAL_APP_GRANTS, ALL_GRANTS)
    assert all(
        all(plan in row.document for plan in EARLY_PORTAL_PLANS) and row.reason
        for row in PORTAL_APP_GRANTS
    )
    assert all(
        all(row is not old for old in PORTAL_HTTP_GRANTS + EARLY_PORTAL_GRANTS + PORTAL_CORE_GRANTS)
        for row in PORTAL_APP_GRANTS
    )


@pytest.mark.parametrize("fault", ["copied_rows", "duplicate_wiring", "missing_wiring"])
def test_portal_app_framework_rows_require_original_identity_and_one_wiring(fault: str) -> None:
    rows, grants = PORTAL_APP_GRANTS, ALL_GRANTS
    if fault == "copied_rows":
        rows = tuple(
            Grant(row.path, row.rule, row.detail, row.document, row.reason)
            for row in PORTAL_APP_GRANTS
        )
    elif fault == "duplicate_wiring":
        grants += PORTAL_APP_GRANTS[:1]
    else:
        assert fault == "missing_wiring"
        grants = tuple(row for row in ALL_GRANTS if row is not PORTAL_APP_GRANTS[0])
    with pytest.raises(AssertionError):
        _assert_portal_app_grant_identity(rows, grants)


@pytest.mark.parametrize(
    "fault",
    [
        "framework_target",
        "runtime_types",
        "debug",
        "docs",
        "lifespan",
        "root_mount",
        "foreign_mount_owner",
        "extra_constructor",
        "rebind_application",
        "default_path",
        "caller_auth_flag",
        "caller_callback",
        "framework_rebind",
    ],
)
def test_portal_app_framework_imports_cannot_admit_a_changed_context(fault: str) -> None:
    source = (SRC_ROOT / "trader_dash/app.py").read_text(encoding="utf-8")
    replacements = {
        "framework_target": (
            "from fastapi import FastAPI",
            "from fastapi import APIRouter as FastAPI",
        ),
        "runtime_types": ("if TYPE_CHECKING:", "if True:"),
        "debug": ("debug=False", "debug=True"),
        "docs": ("docs_url=None", 'docs_url="/docs"'),
        "lifespan": (
            "lifespan=owner.lifespan if type(owner) is _Runtime else None",
            "lifespan=None",
        ),
        "root_mount": ('application.mount("/", owner)', 'application.mount("/other", owner)'),
        "foreign_mount_owner": (
            'application.mount("/", owner)',
            'application.mount("/", object())',
        ),
        "extra_constructor": (
            "def _framework(owner:",
            "foreign = FastAPI()\n\ndef _framework(owner:",
        ),
        "rebind_application": (
            '    application.mount("/", owner)',
            '    application = object()\n    application.mount("/", owner)',
        ),
        "default_path": (
            "def create_app(core_path: Path)",
            'def create_app(core_path: Path = Path("/run/foreign/core.sock"))',
        ),
        "caller_auth_flag": (
            "def create_app(core_path: Path)",
            "def create_app(core_path: Path, *, authenticated: bool = False)",
        ),
        "caller_callback": (
            "def create_app(core_path: Path)",
            "def create_app(core_path: Path, callback: object)",
        ),
        "framework_rebind": (
            "def _framework(owner:",
            "FastAPI = object\n\ndef _framework(owner:",
        ),
    }
    before, after = replacements[fault]
    assert source.count(before) == 1
    changed = source.replace(before, after, 1)
    assert changed != source
    findings = [
        finding
        for finding in scan_scope_law(ast.parse(changed), "src/trader_dash/app.py")
        if finding.rule == "SCOPE-NET"
    ]
    # Identical raw import findings alone cannot qualify their consumed framework context.
    assert len(findings) == 2
    assert apply_grants(findings, PORTAL_APP_GRANTS) == []
    with pytest.raises(AssertionError):
        _assert_portal_app_network_context(changed)


@pytest.mark.parametrize("fault", ["listener", "provider", "credentials", "process", "write"])
def test_portal_app_import_rows_do_not_grant_unrelated_capabilities(fault: str) -> None:
    source = (SRC_ROOT / "trader_dash/app.py").read_text(encoding="utf-8")
    additions = {
        "listener": ("\nimport socket\nforeign = socket.socket(socket.AF_INET)\n", "SCOPE-NET"),
        "provider": ('\nforeign = "https://api.openai.com/v1/responses"\n', "SCOPE-URL"),
        "credentials": ("\nimport cryptography\n", "SCOPE-CRED"),
        "process": ("\nimport subprocess\n", "SCOPE-PROC"),
        "write": ('\nclient.post("/foreign")\n', "SCOPE-STREAM"),
    }
    addition, rule = additions[fault]
    findings = scan_scope_law(ast.parse(source + addition), "src/trader_dash/app.py")
    remaining = apply_grants(findings, PORTAL_APP_GRANTS)
    assert remaining
    assert rule in {finding.rule for finding in remaining}


def _portal_disable_qualified_owner(tree: ast.Module, node: ast.AST) -> str:
    owners = [
        candidate.name
        for candidate in ast.walk(tree)
        if isinstance(candidate, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        and any(child is node for child in ast.walk(candidate))
    ]
    return ".".join(owners)


def _assert_portal_disable_methods(app_source: str, core_source: str) -> None:
    contexts = []
    for path, source in (
        ("src/trader_dash/app.py", app_source),
        ("src/trader_dash/core.py", core_source),
    ):
        tree = ast.parse(source)
        imports = [
            node
            for node in tree.body
            if isinstance(node, ast.ImportFrom)
            and node.module == "trader_domain.portal_http_prelude"
        ]
        assert len(imports) == 1
        assert ast.dump(imports[0]) == ast.dump(
            ast.parse("from trader_domain.portal_http_prelude import WriteMethod").body[0]
        )
        assert not any(
            isinstance(node, ast.Name)
            and node.id == "WriteMethod"
            and isinstance(node.ctx, (ast.Store, ast.Del))
            for node in ast.walk(tree)
        )
        references = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Attribute) and ast.unparse(node) == "WriteMethod.POST"
        ]
        for node in sorted(references, key=lambda reference: reference.lineno):
            contexts.append((path, _portal_disable_qualified_owner(tree, node)))
            calls = [
                call
                for call in ast.walk(tree)
                if isinstance(call, ast.Call) and any(arg is node for arg in call.args)
            ]
            assert len(calls) == 1
            expected = (
                "self._security.paired_write(value.facts, value.cookie, WriteMethod.POST)"
                if path.endswith("app.py")
                else "security.paired_write(facts, cookie, WriteMethod.POST)"
            )
            assert ast.dump(calls[0]) == ast.dump(ast.parse(expected, mode="eval").body)
    assert contexts == list(PINNED_PORTAL_DISABLE_METHODS)


def _assert_portal_disable_exchange(tree: ast.Module, client: ast.ClassDef) -> None:
    disable = _portal_core_function(client, "disable")
    assert isinstance(disable, ast.AsyncFunctionDef)
    assert [arg.arg for arg in disable.args.args] == [
        "self",
        "security",
        "facts",
        "cookie",
        "provider",
        "settings_sha256",
    ]
    assert not disable.args.defaults
    assert not disable.args.kwonlyargs
    assert disable.args.vararg is None
    assert disable.args.kwarg is None
    _portal_core_statements(
        disable.body,
        "_require(condition=not self._closed and not self._busy and self._cleanup is None "
        "and os.geteuid() == _PORTAL_UID and type(security) is PortalSecurity "
        "and type(facts) is RequestFacts and type(provider) is ProviderId)",
    )
    deadline = _portal_core_calls(disable, "asyncio.timeout(_TIMEOUT_S)")[0]
    scopes = [
        node
        for node in ast.walk(disable)
        if isinstance(node, ast.AsyncWith) and node.items[0].context_expr is deadline
    ]
    assert len(scopes) == 1
    body = scopes[0].body
    authority = _portal_core_calls(
        disable, "security.paired_write(facts, cookie, WriteMethod.POST)"
    )[0]
    effects = [
        node
        for node in body
        if isinstance(node, ast.With) and node.items[0].context_expr is authority
    ]
    assert len(effects) == 1
    expected = ast.parse(
        "with security.paired_write(facts, cookie, WriteMethod.POST):\n"
        "    token = security._cookie(cookie)\n"
        '    device = security._call("lookup", token)\n'
        "    if type(device) is not DeviceRecord:\n"
        "        raise PortalCoreRefusedError\n"
        "    message = aw.AdminWriteV2(v=2, request_id=os.urandom(16).hex(), "
        "verb=AdminVerb.PROVIDER_DISABLE, device_id=device.token_digest, provider_id=provider, "
        "if_settings_sha256=settings_sha256, changes=())\n"
        "    frame = aw.encode_request(message)\n"
        "    _disable_sources()\n"
        "    http_source_check(security)\n"
        "    _require(condition=not self._closed and _peer(writer, endpoint) == original)\n"
        "    writer.write(frame)\n"
    ).body[0]
    assert ast.dump(effects[0]) == ast.dump(expected)
    assert not any(isinstance(node, ast.Await) for node in ast.walk(effects[0]))
    _portal_core_calls(disable, "_disable_sources()", 4)
    _portal_core_single_local_binding(
        tree,
        disable,
        "message",
        "message = aw.AdminWriteV2(v=2, request_id=os.urandom(16).hex(), "
        "verb=AdminVerb.PROVIDER_DISABLE, device_id=device.token_digest, provider_id=provider, "
        "if_settings_sha256=settings_sha256, changes=())",
    )
    _portal_core_single_local_binding(tree, disable, "frame", "frame = aw.encode_request(message)")
    critical = (
        "endpoint.open()",
        "reader, writer = await asyncio.open_unix_connection(self._path)",
        "original = _peer(writer, endpoint)",
        "http_source_check(security)",
    )
    source_checks = _portal_core_statements(body, "_disable_sources()", 2)
    positions = [_portal_core_statements(body, source)[0].lineno for source in critical]
    positions.insert(3, source_checks[0].lineno)
    assert positions == sorted(positions)
    assert positions[-1] < effects[0].lineno
    body_read = _portal_core_statements(
        body, "body = await reader.readexactly(frame_length(header))"
    )[0]
    decoded = _portal_core_statements(body, "reply = aw.decode_reply(header + body)")[0]
    predecode = body.index(source_checks[1])
    assert 0 < predecode < len(body) - 1
    assert body[predecode - 1] is body_read
    assert body[predecode + 1] is decoded
    assert (
        body[body.index(effects[0]) + 1] is _portal_core_statements(body, "await writer.drain()")[0]
    )
    _portal_core_statements(
        body, "_require(condition=reply.request_id == message.request_id and reply.v == _VERSION)"
    )
    _portal_core_statements(
        body,
        "if not isinstance(reply, (aw.AdminStateV2, aw.AdminRefusedV2)):\n"
        "    raise PortalCoreRefusedError",
    )
    _portal_core_statements(
        body, "_require(condition=type(reply) in (aw.AdminStateV2, aw.AdminRefusedV2))"
    )
    eof = _portal_core_statements(body, '_require(condition=await reader.read(1) == b"")')[0]
    peers = _portal_core_statements(
        body, "_require(condition=_peer(writer, endpoint) == original)", 2
    )
    assert peers[0].lineno < eof.lineno < peers[1].lineno
    _portal_core_calls(disable, "_peer(writer, endpoint)", 4)
    closing = _portal_core_calls(disable, "self._finish(writer, endpoint)", 2)
    assert all(
        any(isinstance(node, ast.Await) and node.value is call for node in ast.walk(disable))
        for call in closing
    )
    outer = [node for node in disable.body if isinstance(node, ast.Try)]
    assert len(outer) == 1
    success = ast.parse(
        "await self._finish(writer, endpoint)\n_disable_sources()\nreturn reply"
    ).body
    assert [ast.dump(node) for node in outer[0].orelse] == [ast.dump(node) for node in success]
    assert not any(
        isinstance(node, (ast.For, ast.While, ast.AsyncFor)) for node in ast.walk(disable)
    )
    _portal_core_statements(disable.body, "endpoint = _Endpoint(self._path)")
    _assert_portal_disable_channel_uses(disable)


def _assert_portal_disable_channel_uses(disable: ast.AsyncFunctionDef) -> None:
    """Only the owned channel may consume the closed frame; no foreign handoff."""
    parents = {
        child: parent for parent in ast.walk(disable) for child in ast.iter_child_nodes(parent)
    }
    templates = {
        "writer": (
            ("writer.write(frame)", 1),
            ("writer.drain()", 1),
            ("_peer(writer, endpoint)", 4),
            ("self._finish(writer, endpoint)", 2),
        ),
        "reader": (
            ("reader.readexactly(FRAME_HEADER_BYTES)", 1),
            ("reader.readexactly(frame_length(header))", 1),
            ("reader.read(1)", 1),
        ),
    }
    for name, calls in templates.items():
        allowed = [
            call for source, count in calls for call in _portal_core_calls(disable, source, count)
        ]
        loads = [
            node
            for node in ast.walk(disable)
            if isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Load)
        ]
        assert len(loads) == len(allowed)
        for node in loads:
            parent = parents[node]
            call = parents[parent] if isinstance(parent, ast.Attribute) else parent
            assert any(call is owned for owned in allowed)
        stores = [
            node
            for node in ast.walk(disable)
            if isinstance(node, ast.Name)
            and node.id == name
            and isinstance(node.ctx, (ast.Store, ast.Del))
        ]
        assert len(stores) == (2 if name == "writer" else 1)


def _assert_portal_disable_app(source: str) -> None:
    tree = ast.parse(source)
    route = _portal_core_function(tree, "_disable_route")
    assert ast.dump(route.body[0]) == ast.dump(
        ast.parse(
            'return path.startswith("/api/v1/brains/") and path.endswith("/disable") '
            'and "/" not in path[len("/api/v1/brains/") : -len("/disable")]'
        ).body[0]
    )
    http = _portal_core_class(tree, "_HTTP")
    dispatch = _portal_core_function(http, "_request")
    _portal_core_statements(
        dispatch.body,
        "if _disable_route(value.path):\n    return await self._disable(value, receive)",
    )
    disable = _portal_core_function(http, "_disable")
    assert isinstance(disable, ast.AsyncFunctionDef)
    _portal_core_calls(
        disable, "self._client.disable(self._security, value.facts, value.cookie, provider, digest)"
    )
    _portal_core_calls(disable, '_security_operation("_read_body")')
    _portal_core_calls(disable, 'frozenset({"if_settings_sha256"})')
    _portal_core_calls(disable, 'ProviderId(value.path[len("/api/v1/brains/") : -len("/disable")])')
    _portal_core_calls(disable, "_SETTINGS_SHA.fullmatch(digest)")
    _portal_core_calls(disable, "core_source._disable_sources()")
    statements = [node for node in ast.walk(disable) if isinstance(node, ast.If)]
    refusal = [
        node for node in statements if ast.unparse(node.test) == "type(reply) is aw.AdminRefusedV2"
    ]
    assert len(refusal) == 1
    assert ast.dump(refusal[0].body[0]) == ast.dump(
        ast.parse("return _Reply(_SAFE_BODY, status=409)").body[0]
    )
    _portal_core_calls(disable, 'canonical_bytes(reply.model_dump(mode="json"))')
    for name in ("_disable", "_send", "_admit"):
        function = _portal_core_function(http, name)
        call = _portal_core_calls(
            function, "self._security.paired_write(value.facts, value.cookie, WriteMethod.POST)"
        )[0]
        scopes = [
            node
            for node in ast.walk(function)
            if isinstance(node, ast.With) and node.items[0].context_expr is call
        ]
        assert len(scopes) == 1
        if name == "_send":
            assert ast.dump(scopes[0].body[0]) == ast.dump(
                ast.parse('await send(cast("Message", message))').body[0]
            )
        elif name == "_disable":
            assert scopes[0] in disable.body


def _assert_portal_disable_origins(core_source: str, security_source: str) -> None:
    core = ast.parse(core_source)
    security = ast.parse(security_source)
    for tree, statement in (
        (core, "_DISABLE_REQUEST: Final = aw.AdminWriteV2"),
        (core, "_DISABLE_REPLIES: Final = (aw.AdminStateV2, aw.AdminRefusedV2)"),
        (
            security,
            '_HTTP_WRITE_BODY: Final = _Definition.of(PortalSecurity.paired_write, "__wrapped__")',
        ),
        (security, "_HTTP_WRITE_CLOSURE: Final = PortalSecurity.paired_write.__closure__"),
        (
            security,
            (
                "_HTTP_METHOD_SOURCES: Final = tuple(_Definition.of(PortalSecurity, name) "
                'for name in ("_check", "_metadata", "_read_body", '
                '"_ordinary", "_cookie", "_call", "paired_write", "_stream_current", '
                '"paired_stream", "_health_current", "healthz", "_static_current", '
                '"static", "_static_error_current"))'
            ),
        ),
    ):
        assignment = _portal_core_statements(tree.body, statement)[0]
        assert isinstance(assignment, ast.AnnAssign)
        assert isinstance(assignment.target, ast.Name)
        stores = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Name)
            and node.id == assignment.target.id
            and isinstance(node.ctx, (ast.Store, ast.Del))
        ]
        assert stores == [assignment.target]
    checker = _portal_core_function(core, "_disable_sources")
    _portal_core_statements(checker.body, "_require(condition=aw.AdminWriteV2 is _DISABLE_REQUEST)")
    _portal_core_statements(
        checker.body,
        "_require(condition=aw.AdminStateV2 is _DISABLE_REPLIES[0] "
        "and aw.AdminRefusedV2 is _DISABLE_REPLIES[1])",
    )
    declarations = _portal_core_function(security, "http_source_declarations")
    guards = [node for node in declarations.body if isinstance(node, ast.Try)]
    assert len(guards) == 1
    guarded = guards[0]
    _portal_core_statements(guarded.body, "_HTTP_WRITE_BODY.check()")
    _portal_core_statements(
        guarded.body,
        "if PortalSecurity.paired_write.__closure__ is not _HTTP_WRITE_CLOSURE "
        "or _HTTP_WRITE_CLOSURE is None or len(_HTTP_WRITE_CLOSURE) != 1:\n"
        '    raise CustodyHeldError("PORTAL_HTTP_DECLARATIONS_HELD")',
    )
    _portal_core_statements(
        guarded.body,
        "try:\n    write_body = _HTTP_WRITE_CLOSURE[0].cell_contents\n"
        "except ValueError as error:\n"
        '    raise CustodyHeldError("PORTAL_HTTP_DECLARATIONS_HELD") from error',
    )
    _portal_core_statements(
        guarded.body,
        "if write_body is not _HTTP_WRITE_BODY.function:\n"
        '    raise CustodyHeldError("PORTAL_HTTP_DECLARATIONS_HELD")',
    )


def _assert_portal_disable_owned_table(table: tuple[Grant, ...]) -> None:
    assert len(table) == len(PORTAL_DISABLE_GRANTS) == 2
    assert all(actual is owned for actual, owned in zip(table, PORTAL_DISABLE_GRANTS, strict=True))
    assert [(row.path, row.rule, row.detail) for row in table] == [
        ("src/trader_dash/app.py", "SCOPE-STREAM", "identifier POST"),
        ("src/trader_dash/core.py", "SCOPE-STREAM", "identifier POST"),
    ]
    assert all(sum(row is owned for row in ALL_GRANTS) == 1 for owned in table)
    assert all(
        all(plan in row.document for plan in EARLY_PORTAL_PLANS) and row.reason for row in table
    )


def test_portal_disable_method_rows_and_all_original_raw_findings_are_closed() -> None:
    app_source = (SRC_ROOT / "trader_dash/app.py").read_text(encoding="utf-8")
    core_source = (SRC_ROOT / "trader_dash/core.py").read_text(encoding="utf-8")
    _assert_portal_disable_owned_table(PORTAL_DISABLE_GRANTS)
    _assert_portal_disable_methods(app_source, core_source)
    _assert_portal_disable_methods(
        ast.unparse(ast.parse(app_source)), ast.unparse(ast.parse(core_source))
    )
    _assert_portal_disable_app(app_source)
    _assert_portal_disable_app(ast.unparse(ast.parse(app_source)))
    _assert_portal_core_network_context(core_source)
    security_source = (SRC_ROOT / "trader_dash/security.py").read_text(encoding="utf-8")
    _assert_portal_disable_origins(core_source, security_source)
    findings = []
    for path in ("trader_dash/app.py", "trader_dash/core.py", "trader_dash/security.py"):
        source = (SRC_ROOT / path).read_text(encoding="utf-8")
        findings.extend(scan_scope_law(ast.parse(source), "src/" + path))
    assert len(findings) == 14
    assert [sum(row.matches(finding) for finding in findings) for row in PORTAL_DISABLE_GRANTS] == [
        3,
        1,
    ]
    assert (
        apply_grants(
            findings,
            PORTAL_APP_GRANTS + PORTAL_CORE_GRANTS + PORTAL_HTTP_GRANTS + PORTAL_DISABLE_GRANTS,
        )
        == []
    )


@pytest.mark.parametrize("fault", ["foreign", "missing", "duplicate"])
def test_portal_disable_method_grants_require_owned_identity(fault: str) -> None:
    rows = PORTAL_DISABLE_GRANTS
    if fault == "foreign":
        original = rows[0]
        rows = (
            Grant(
                original.path, original.rule, original.detail, original.document, original.reason
            ),
            rows[1],
        )
    elif fault == "missing":
        rows = rows[:1]
    else:
        rows += rows[:1]
    with pytest.raises(AssertionError):
        _assert_portal_disable_owned_table(rows)


@pytest.mark.parametrize(
    "fault", ["device", "verb", "changes", "lookup", "scope", "await", "frame", "correlation"]
)
def test_portal_disable_same_raw_method_rows_refuse_changed_consumption(fault: str) -> None:
    source = (SRC_ROOT / "trader_dash/core.py").read_text(encoding="utf-8")
    replacements = {
        "device": ("device_id=device.token_digest", 'device_id="caller"'),
        "verb": ("verb=AdminVerb.PROVIDER_DISABLE", "verb=AdminVerb.PROVIDER_ENABLE"),
        "changes": ("changes=(),", "changes=(foreign_change,),"),
        "lookup": ('security._call("lookup", token)', 'security._call("records", token)'),
        "scope": (
            "security.paired_write(facts, cookie, WriteMethod.POST)",
            "security.paired_read(facts, cookie, WriteMethod.POST)",
        ),
        "await": (
            "                        frame = aw.encode_request(message)",
            (
                "                        await asyncio.sleep(0)\n"
                "                        frame = aw.encode_request(message)"
            ),
        ),
        "frame": (
            "                        frame = aw.encode_request(message)",
            (
                "                        frame = aw.encode_request(message)\n"
                '                        frame = b"FOREIGN_DATA"'
            ),
        ),
        "correlation": (
            "reply.request_id == message.request_id",
            "reply.request_id == reply.request_id",
        ),
    }
    before, after = replacements[fault]
    if fault == "correlation":
        assert source.count(before) == 2
        position = source.rindex(before)
        changed = source[:position] + source[position:].replace(before, after, 1)
    else:
        assert source.count(before) == 1
        changed = source.replace(before, after, 1)
    assert changed != source
    findings = scan_scope_law(ast.parse(changed), "src/trader_dash/core.py")
    assert len(findings) == 6
    assert apply_grants(findings, PORTAL_CORE_GRANTS + PORTAL_DISABLE_GRANTS) == []
    with pytest.raises(AssertionError):
        _assert_portal_core_network_context(changed)


@pytest.mark.parametrize(
    "fault",
    [
        "predecode_missing",
        "predecode_moved",
        "predecode_neutralized",
        "postcleanup_missing",
        "postcleanup_moved",
        "postcleanup_neutralized",
    ],
)
def test_portal_disable_source_fences_keep_owned_roles_with_same_raw_findings(fault: str) -> None:
    source = (SRC_ROOT / "trader_dash/core.py").read_text(encoding="utf-8")
    _assert_portal_core_network_context(source)
    _assert_portal_core_network_context(ast.unparse(ast.parse(source)))
    original = scan_scope_law(ast.parse(source), "src/trader_dash/core.py")
    assert len(original) == 6
    assert apply_grants(original, PORTAL_CORE_GRANTS + PORTAL_DISABLE_GRANTS) == []

    tree = ast.parse(source)
    client = _portal_core_class(tree, "PortalCoreClient")
    disable = _portal_core_function(client, "disable")
    assert isinstance(disable, ast.AsyncFunctionDef)
    if fault.startswith("predecode_"):
        deadline = _portal_core_calls(disable, "asyncio.timeout(_TIMEOUT_S)")[0]
        scopes = [
            node
            for node in ast.walk(disable)
            if isinstance(node, ast.AsyncWith) and node.items[0].context_expr is deadline
        ]
        assert len(scopes) == 1
        body = scopes[0].body
        fence = _portal_core_statements(body, "_disable_sources()", 2)[1]
    else:
        outer = [node for node in disable.body if isinstance(node, ast.Try)]
        assert len(outer) == 1
        body = outer[0].orelse
        fence = _portal_core_statements(body, "_disable_sources()")[0]
    position = body.index(fence)
    if fault.endswith("_missing"):
        del body[position]
    elif fault.endswith("_moved"):
        other = position + 1 if fault.startswith("predecode_") else position - 1
        body[position], body[other] = body[other], body[position]
    else:
        assert fault.endswith("_neutralized")
        body[position] = ast.If(test=ast.Constant(value=False), body=[fence], orelse=[])
    changed = ast.unparse(tree)
    assert changed != ast.unparse(ast.parse(source))
    expected_calls = 3 if fault.endswith("_missing") else 4
    _portal_core_calls(ast.parse(changed), "_disable_sources()", expected_calls)
    findings = scan_scope_law(ast.parse(changed), "src/trader_dash/core.py")
    assert sorted((row.path, row.rule, row.detail) for row in findings) == sorted(
        (row.path, row.rule, row.detail) for row in original
    )
    assert apply_grants(findings, PORTAL_CORE_GRANTS + PORTAL_DISABLE_GRANTS) == []
    with pytest.raises(AssertionError):
        _assert_portal_core_network_context(changed)


def _assert_portal_health_exchange(tree: ast.Module, client: ast.ClassDef) -> None:
    health = _portal_core_function(client, "health")
    assert isinstance(health, ast.AsyncFunctionDef)
    assert [arg.arg for arg in health.args.args] == ["self"]
    assert not health.args.defaults
    assert not health.args.kwonlyargs
    assert health.args.vararg is None
    assert health.args.kwarg is None
    _portal_core_statements(
        health.body,
        "_require(condition=not self._closed and not self._busy and self._cleanup is None "
        "and os.geteuid() == _PORTAL_UID)",
    )
    request_check = _portal_core_statements(health.body, "_health_sources()")[0]
    request_id = _portal_core_statements(health.body, "request_id = os.urandom(16).hex()")[0]
    frame = _portal_core_statements(health.body, "frame = _HEALTH_ORIGINALS[1][0](request_id)")[0]
    assert health.body.index(request_check) + 1 == health.body.index(request_id)
    assert health.body.index(request_id) + 1 == health.body.index(frame)
    _portal_core_single_local_binding(tree, health, "request_id", ast.unparse(request_id))
    _portal_core_single_local_binding(tree, health, "frame", ast.unparse(frame))
    _portal_core_statements(health.body, "endpoint = _Endpoint(self._path)")
    deadline = _portal_core_calls(health, "asyncio.timeout(_TIMEOUT_S)")[0]
    scopes = [
        node
        for node in ast.walk(health)
        if isinstance(node, ast.AsyncWith) and node.items[0].context_expr is deadline
    ]
    assert len(scopes) == 1
    expected = ast.parse(
        "endpoint.open()\n"
        "reader, writer = await asyncio.open_unix_connection(self._path)\n"
        "original = _peer(writer, endpoint)\n"
        "_health_sources()\n"
        "_require(condition=not self._closed)\n"
        "writer.write(frame)\n"
        "await writer.drain()\n"
        "_require(condition=_peer(writer, endpoint) == original)\n"
        "header = await reader.readexactly(FRAME_HEADER_BYTES)\n"
        "_health_sources()\n"
        "body = await reader.readexactly(_HEALTH_ORIGINALS[3][0](header))\n"
        '_require(condition=await reader.read(1) == b"")\n'
        "_require(condition=_peer(writer, endpoint) == original)\n"
    ).body
    assert [ast.dump(node) for node in scopes[0].body] == [ast.dump(node) for node in expected]
    # Only this owned frame/channel can consume the third Unix callsite.
    channel_calls = [
        node
        for node in ast.walk(health)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id in {"reader", "writer"}
    ]
    assert len(channel_calls) == 5
    assert {ast.unparse(node) for node in channel_calls} == {
        "writer.write(frame)",
        "writer.drain()",
        "reader.readexactly(FRAME_HEADER_BYTES)",
        "reader.readexactly(_HEALTH_ORIGINALS[3][0](header))",
        "reader.read(1)",
    }
    _portal_core_calls(health, "_health_sources()", 4)
    _portal_core_calls(health, "_peer(writer, endpoint)", 3)
    _portal_core_calls(health, "endpoint.open()")
    owned = [node for node in health.body if isinstance(node, ast.Try)]
    assert len(owned) == 1
    failure = ast.parse(
        "try:\n    pass\nexcept BaseException as primary:\n"
        "    try:\n        await self._finish(writer, endpoint)\n"
        "    except BaseException as secondary:\n        raise primary from secondary\n"
        "    raise\n"
    ).body[0]
    assert isinstance(failure, ast.Try)
    assert len(owned[0].handlers) == 1
    assert ast.dump(owned[0].handlers[0]) == ast.dump(failure.handlers[0])
    expected_success = ast.parse(
        "await self._finish(writer, endpoint)\n"
        "try:\n"
        "    _require(condition=not self._closed)\n"
        "    _health_sources()\n"
        "    return _HEALTH_ORIGINALS[2][0](header + body, request_id)\n"
        "except (WireError, ValueError):\n    raise PortalCoreRefusedError from None\n"
    ).body
    assert [ast.dump(node) for node in owned[0].orelse] == [
        ast.dump(node) for node in expected_success
    ]
    _portal_core_statements(owned[0].finalbody, "self._busy, self._operation = False, None")


def _assert_portal_health_app(source: str, security_source: str) -> None:
    tree = ast.parse(source)
    http = _portal_core_class(tree, "_HTTP")
    health = _portal_core_function(http, "_health")
    _portal_core_calls(health, "self._security.healthz(value.facts)")
    _portal_core_calls(health, "_body(receive, 0)")
    _portal_core_calls(health, "self._client.health()")
    _portal_core_calls(health, "self._health_check()")
    _portal_core_calls(health, '_Reply(b"", status=200 if state == "RUNNING" else 503)')
    assert not any(
        isinstance(node, ast.Attribute) and node.attr in {"paired_read", "paired_write"}
        for node in ast.walk(health)
    )
    send = _portal_core_function(http, "_health_send")
    loops = [node for node in send.body if isinstance(node, ast.For)]
    assert len(loops) == 1
    expected = ast.parse(
        "self._health_check()\n"
        "with self._security.healthz(value.facts):\n"
        "    await send(cast('Message', message))\n"
        "self._health_check()\n"
    ).body
    assert [ast.dump(node) for node in loops[0].body] == [ast.dump(node) for node in expected]
    security = ast.parse(security_source)
    current = _portal_core_function(
        _portal_core_class(security, "PortalSecurity"), "_health_current"
    )
    _portal_core_calls(current, "self._check()", 2)
    _portal_core_calls(current, "retained.check_request(native, self._policy, None)")
    assert not any(
        isinstance(node, ast.Attribute)
        and node.attr in {"lookup", "paired_read", "paired_write", "_cookie", "_ordinary"}
        for node in ast.walk(current)
    )
    _assert_portal_health_delegates(security)


def _portal_health_context(tree: ast.Module) -> ast.FunctionDef:
    owner = _portal_core_class(tree, "PortalSecurity")
    matches = [
        node for node in owner.body if isinstance(node, ast.FunctionDef) and node.name == "healthz"
    ]
    assert len(matches) == 1
    context = matches[0]
    assert [ast.dump(node) for node in context.decorator_list] == [
        ast.dump(ast.Name("contextmanager", ast.Load()))
    ]
    imports = [
        node
        for node in tree.body
        if isinstance(node, ast.ImportFrom) and node.module == "contextlib"
    ]
    assert len(imports) == 1
    assert ast.dump(imports[0]) == ast.dump(
        ast.parse("from contextlib import contextmanager").body[0]
    )
    return context


def _portal_health_local(owner: ast.FunctionDef, name: str) -> ast.FunctionDef:
    matches = [
        node for node in owner.body if isinstance(node, ast.FunctionDef) and node.name == name
    ]
    assert len(matches) == 1
    assert not matches[0].decorator_list
    return matches[0]


def _assert_portal_health_delegates(tree: ast.Module) -> None:
    context = _portal_health_context(tree)
    capture = _portal_core_statements(
        context.body, "factory, code, namespace, bindings, closure = _HTTP_HEALTH_FACTORY"
    )[0]
    guard = _portal_core_statements(
        context.body,
        "if (factory is not _health_scope or factory.__code__ is not code "
        "or factory.__globals__ is not namespace or factory.__closure__ is not closure "
        "or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)):\n"
        '    raise CustodyHeldError("PORTAL_HEALTH_SOURCE_HELD")',
    )[0]
    consume = _portal_core_statements(context.body, "current, hold = factory(self, facts)")[0]
    position = context.body.index(capture)
    assert context.body[position + 1] is guard
    assert context.body[position + 2] is consume
    _portal_core_calls(context, "current()", 3)
    _portal_core_calls(context, "hold()", 3)
    assert not any(
        isinstance(node, ast.Attribute) and node.attr in {"_check", "_refuse", "_health_current"}
        for node in ast.walk(context)
    )
    _assert_portal_health_origin_path(tree)
    scope = _portal_core_function(tree, "_health_scope")
    assert isinstance(scope, ast.FunctionDef)
    _portal_core_statements(scope.body, "origins = _HTTP_HEALTH_PATH")
    _portal_core_statements(scope.body, "error_origins = _HTTP_HEALTH_ERRORS")
    _portal_core_statements(
        scope.body, 'held_error = CustodyHeldError("PORTAL_HEALTH_SOURCE_HELD")'
    )
    _portal_core_statements(scope.body, "current_definition = origins[0][0]")
    _portal_core_statements(scope.body, "refusal_definition = origins[2][0]")
    current = _portal_health_local(scope, "current")
    expected_current = ast.parse(
        "if not errors_authentic() or not all(authentic(*origin) for origin in origins):\n"
        "    raise held_error\n"
        "current_definition.function(security, facts)\n"
    ).body
    assert [ast.dump(node) for node in current.body] == [
        ast.dump(node) for node in expected_current
    ]
    hold = _portal_health_local(scope, "hold")
    expected_hold = ast.parse(
        "if not errors_authentic() or not all(authentic(*origin) for origin in origins[2:]):\n"
        "    raise held_error\n"
        "refusal_definition.function(security, held_reason)\n"
        "raise held_error\n"
    ).body
    assert [ast.dump(node) for node in hold.body] == [ast.dump(node) for node in expected_hold]
    _assert_portal_health_authentic(_portal_health_local(scope, "authentic"))


def _assert_portal_health_origin_path(tree: ast.Module) -> None:
    expected = (
        "_HTTP_HEALTH_PATH: Final = tuple("
        "(definition, definition.function.__closure__, "
        "tuple(cell.cell_contents for cell in definition.function.__closure__ or ())) "
        "for definition in (_HTTP_HEALTH_CURRENT, "
        '_Definition.of(PortalSecurity, "_check"), _Definition.of(PortalSecurity, "_refuse"), '
        '_Definition.of(_Definition, "check"), '
        '_Definition(None, "_status", cast("FunctionType", _status), _status.__code__, '
        "_status.__globals__, tuple((key, _status.__globals__.get(key, _ABSENT)) "
        "for key in _status.__code__.co_names)), "
        '_Definition.of(SecurityEvent, "__init__"), '
        '_Definition.of(AdmissionRefusedError, "__init__"), '
        '_Definition.of(_SourceHeldError, "__init__")))'
    )
    _portal_core_statements(tree.body, expected)


def _assert_portal_health_authentic(authentic: ast.FunctionDef) -> None:
    _portal_core_statements(authentic.body, "function = definition.function")
    _portal_core_statements(authentic.body, "namespace = definition.namespace")
    _portal_core_statements(
        authentic.body,
        "original = (namespace.get(definition.name, missing) if definition.owner is None "
        "else static(definition.owner, definition.name, missing))",
    )
    _portal_core_statements(
        authentic.body,
        "if (original is not function or function.__code__ is not definition.code "
        "or function.__globals__ is not namespace "
        "or any(namespace.get(key, missing) is not value for key, value in definition.bindings) "
        "or (definition.owner is original_type "
        "and static(security, definition.name, missing) is not function)):\n    return False",
    )
    _portal_core_statements(authentic.body, "actual_closure = function.__closure__")
    _portal_core_statements(authentic.body, "if actual_closure is not closure:\n    return False")
    _portal_core_statements(authentic.body, "cells = actual_closure or ()")
    _portal_core_statements(
        authentic.body,
        "try:\n    return len(cells) == len(contents) and all("
        "cell.cell_contents is value for cell, value in "
        "zip(cells, contents, strict=True))\n"
        "except ValueError:\n    return False",
    )


def test_portal_health_transport_and_public_watchdog_context_are_closed() -> None:
    source = (SRC_ROOT / "trader_dash/core.py").read_text(encoding="utf-8")
    for text in (source, ast.unparse(ast.parse(source))):
        tree = ast.parse(text)
        _assert_portal_health_exchange(tree, _portal_core_class(tree, "PortalCoreClient"))
    app_source = (SRC_ROOT / "trader_dash/app.py").read_text(encoding="utf-8")
    security_source = (SRC_ROOT / "trader_dash/security.py").read_text(encoding="utf-8")
    _assert_portal_health_app(app_source, security_source)
    _assert_portal_health_app(
        ast.unparse(ast.parse(app_source)), ast.unparse(ast.parse(security_source))
    )


@pytest.mark.parametrize(
    "fault",
    [
        "path",
        "prepeer",
        "prewrite_source",
        "closed_owner",
        "frame",
        "cap",
        "eof",
        "late_peer",
        "cleanup",
        "late_source",
        "correlation",
        "decode_before_cleanup",
    ],
)
def test_portal_health_third_owned_channel_refuses_same_raw_mutants(fault: str) -> None:
    source = (SRC_ROOT / "trader_dash/core.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    client = _portal_core_class(tree, "PortalCoreClient")
    health = _portal_core_function(client, "health")
    assert isinstance(health, ast.AsyncFunctionDef)
    _assert_portal_health_exchange(tree, client)
    assert health.end_lineno is not None
    lines = source.splitlines(keepends=True)
    span = "".join(lines[health.lineno - 1 : health.end_lineno])
    replacements = {
        "path": (
            "asyncio.open_unix_connection(self._path)",
            'asyncio.open_unix_connection(Path("/run/foreign.sock"))',
        ),
        "prepeer": ("original = _peer(writer, endpoint)", "original = None"),
        "prewrite_source": (
            "                    _health_sources()\n                    _require",
            "                    pass\n                    _require",
        ),
        "closed_owner": ("_require(condition=not self._closed)", "_require(condition=True)"),
        "frame": ("writer.write(frame)", 'writer.write(b"FOREIGN")'),
        "cap": ("_HEALTH_ORIGINALS[3][0](header)", "256 * 1024"),
        "eof": ('_require(condition=await reader.read(1) == b"")', "_require(condition=True)"),
        "late_peer": (
            (
                "                    _require(condition=_peer(writer, endpoint) == original)\n"
                "            except"
            ),
            "                    _require(condition=True)\n            except",
        ),
        "cleanup": (
            "            await self._finish(writer, endpoint)\n            try:",
            "            self._finish(writer, endpoint)\n            try:",
        ),
        "late_source": (
            "                _health_sources()\n                return",
            "                pass\n                return",
        ),
        "correlation": (
            "_HEALTH_ORIGINALS[2][0](header + body, request_id)",
            '_HEALTH_ORIGINALS[2][0](header + body, "other")',
        ),
        "decode_before_cleanup": (
            "            await self._finish(writer, endpoint)\n            try:",
            (
                "            _HEALTH_ORIGINALS[2][0](header + body, request_id)\n"
                "            await self._finish(writer, endpoint)\n            try:"
            ),
        ),
    }
    before, after = replacements[fault]
    assert span.count(before) == (2 if fault == "closed_owner" else 1)
    changed_span = span.replace(before, after, 1)
    assert changed_span.replace(after, before, 1) == span
    changed = (
        "".join(lines[: health.lineno - 1]) + changed_span + "".join(lines[health.end_lineno :])
    )
    original = scan_scope_law(tree, "src/trader_dash/core.py")
    findings = scan_scope_law(ast.parse(changed), "src/trader_dash/core.py")
    assert [(row.rule, row.detail) for row in findings] == [
        (row.rule, row.detail) for row in original
    ]
    assert apply_grants(findings, PORTAL_CORE_GRANTS + PORTAL_DISABLE_GRANTS) == []
    changed_tree = ast.parse(changed)
    with pytest.raises(AssertionError):
        _assert_portal_health_exchange(
            changed_tree, _portal_core_class(changed_tree, "PortalCoreClient")
        )


@pytest.mark.parametrize(
    "fault",
    ["check_missing", "refuse_missing", "instance_bypass", "late_current_guard", "unchecked_hold"],
)
def test_health_resumed_delegate_guard_refuses_same_raw_origin_mutants(fault: str) -> None:
    source = (SRC_ROOT / "trader_dash/security.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    _assert_portal_health_delegates(tree)
    original = scan_scope_law(tree, "src/trader_dash/security.py")
    if fault in {"check_missing", "refuse_missing"}:
        declarations = [
            node
            for node in tree.body
            if isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "_HTTP_HEALTH_PATH"
        ]
        assert len(declarations) == 1
        value = declarations[0].value
        assert isinstance(value, ast.Call)
        generator = value.args[0]
        assert isinstance(generator, ast.GeneratorExp)
        origins = generator.generators[0].iter
        assert isinstance(origins, ast.Tuple)
        assert len(origins.elts) == 8
        origins.elts[1 if fault == "check_missing" else 2] = ast.Name(
            "_HTTP_HEALTH_CURRENT", ast.Load()
        )
    else:
        scope = _portal_core_function(tree, "_health_scope")
        assert isinstance(scope, ast.FunctionDef)
        if fault == "late_current_guard":
            current = _portal_health_local(scope, "current")
            assert len(current.body) == 2
            current.body[0], current.body[1] = current.body[1], current.body[0]
        elif fault == "unchecked_hold":
            _portal_health_local(scope, "hold").body[0] = ast.Pass()
        else:
            assert fault == "instance_bypass"
            authentic = _portal_health_local(scope, "authentic")
            calls = _portal_core_calls(authentic, "static(security, definition.name, missing)")
            calls[0].args[0] = ast.Name("original_type", ast.Load())
    changed = ast.unparse(tree)
    findings = scan_scope_law(ast.parse(changed), "src/trader_dash/security.py")
    assert [(row.rule, row.detail) for row in findings] == [
        (row.rule, row.detail) for row in original
    ]
    assert apply_grants(findings, PORTAL_HTTP_GRANTS) == []
    with pytest.raises(AssertionError):
        _assert_portal_health_delegates(ast.parse(changed))


def _portal_static_decorated_function(owner: ast.ClassDef, name: str) -> ast.FunctionDef:
    """Only the two original decorated static-portal contexts; plain selectors stay strict."""
    decorators = {("_Input", "of"): "classmethod", ("PortalSecurity", "static"): "contextmanager"}
    context = owner.name, name
    assert context in decorators
    rows = [
        node
        for node in owner.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name
    ]
    assert len(rows) == 1
    selected = rows[0]
    assert isinstance(selected, ast.FunctionDef)
    assert not selected.type_params
    assert [ast.dump(node) for node in selected.decorator_list] == [
        ast.dump(ast.Name(decorators[context], ast.Load()))
    ]
    return selected


def _portal_static_source_grants(relative: str) -> tuple[Grant, ...]:
    """Select existing identity-owned subject rows; this defines no new permission."""
    assert relative in {"src/trader_dash/app.py", "src/trader_dash/security.py"}
    original = (
        PORTAL_APP_GRANTS + PORTAL_DISABLE_GRANTS
        if relative == "src/trader_dash/app.py"
        else PORTAL_HTTP_GRANTS
    )
    rows = tuple(grant for grant in original if grant.path == relative)
    assert len(rows) == (3 if relative == "src/trader_dash/app.py" else 1)
    return rows


def _portal_static_routes(app_tree: ast.Module, asset_tree: ast.Module) -> None:
    routes = [
        node
        for node in app_tree.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == "_STATIC_ROUTES"
    ]
    assert len(routes) == 1
    value = routes[0].value
    assert isinstance(value, ast.Call)
    assert ast.unparse(value.func) == "frozenset"
    assert len(value.args) == 1
    assert not value.keywords
    actual = ast.literal_eval(value.args[0])
    specs = [
        node
        for node in asset_tree.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == "_SPECS"
    ]
    assert len(specs) == 1
    assert isinstance(specs[0].value, ast.Tuple)
    expected: set[str] = set()
    for spec in specs[0].value.elts:
        assert isinstance(spec, ast.Call)
        assert ast.unparse(spec.func) == "_Spec"
        route, digest = ast.literal_eval(spec.args[1]), ast.literal_eval(spec.args[2])
        assert type(route) is str
        assert type(digest) is str
        if route == "/":
            assert ast.unparse(spec.args[5]) == "ResponseKind.SHELL"
        else:
            assert "." + digest + "." in route
            assert ast.unparse(spec.args[5]) == "ResponseKind.HASHED_STATIC"
        expected.add(route)
    assert len(expected) == 6
    assert actual == expected


def _assert_portal_static_app(source: str, asset_source: str) -> None:
    tree = ast.parse(source)
    _portal_static_routes(tree, ast.parse(asset_source))
    http = _portal_core_class(tree, "_HTTP")
    init = _portal_core_function(http, "__init__")
    assert [arg.arg for arg in init.args.args] == ["self", "security", "client"]
    assert init.args.vararg is init.args.kwarg is None
    assert not init.args.kwonlyargs
    _portal_core_statements(init.body, "self._assets = self._original_assets = PortalAssets()")
    _portal_core_statements(init.body, "_asset_sources()")
    source_check = _portal_core_function(tree, "_asset_sources")
    _portal_core_statements(
        source_check.body,
        '_held(condition=inspect.getattr_static(PortalAssets, "__new__") is _ASSET_NEW)',
    )
    _portal_core_calls(source_check, "_ASSET_ORIGIN.check()")
    _portal_core_calls(source_check, "_ASSET_ORIGIN.original()()")
    parser = _portal_static_decorated_function(_portal_core_class(tree, "_Input"), "of")
    _portal_core_statements(
        parser.body,
        'if client is None or scope.get("scheme") != "https":\n'
        '    raise ValueError("PORTAL_NATIVE_HTTP_METADATA")',
    )
    kinds = [
        node for node in ast.walk(parser) if isinstance(node, ast.keyword) and node.arg == "kind"
    ]
    assert len(kinds) == 1
    assert ast.dump(kinds[0].value) == ast.dump(
        ast.parse(
            'policy.RequestKind.HEALTHZ if path == "/healthz" else '
            "policy.RequestKind.STATIC if path in _STATIC_ROUTES else "
            "policy.RequestKind.STREAM if path == stream_source.PATH else "
            "policy.RequestKind.WRITE if path == PAIR_PATH or _disable_route(path) "
            "else policy.RequestKind.READ",
            mode="eval",
        ).body
    )
    dispatch = _portal_core_function(http, "_execute")
    _portal_core_calls(dispatch, "_HTTP_STATIC_REQUEST.original()(self, value, receive)")
    _portal_core_calls(dispatch, "_HTTP_STATIC_SEND.original()(self, value, reply, send)")
    metadata = _portal_core_function(http, "_static_metadata")
    _portal_core_statements(
        metadata.body,
        "if (value.path not in _STATIC_ROUTES or value.query "
        'or value.headers.get("content-length", "0") != "0" '
        'or "transfer-encoding" in value.headers):\n'
        "    self._refuse(policy.RequestRefusal.MALFORMED)",
    )
    current = _portal_core_function(http, "_static_check")
    source_guard = _portal_core_statements(
        current.body,
        "if (source is not _sources or source.__code__ is not code "
        "or source.__globals__ is not namespace "
        "or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)):\n"
        "    raise PortalHTTPHeldError",
    )[0]
    source_call = _portal_core_statements(
        current.body, "source(self, self._security, self._client)"
    )[0]
    assert current.body.index(source_guard) + 1 == current.body.index(source_call)
    _portal_core_statements(
        current.body, "_held(condition=bundle is None or self._assets is bundle)"
    )
    _portal_core_calls(current, "_ASSET_CHECK.original()(self._assets, asset)")
    selection = _portal_core_function(http, "_static_select")
    _portal_core_statements(selection.body, "_HTTP_STATIC_CHECK.original()(self, bundle=bundle)")
    scopes = [node for node in selection.body if isinstance(node, ast.With)]
    assert len(scopes) == 1
    expected = ast.parse(
        "_HTTP_STATIC_METADATA.original()(self, value)\n"
        "asset = _ASSET_SELECT.original()(bundle, value.path)\n"
        "_held(condition=type(asset) is PortalAsset)\n"
        'selected = cast("PortalAsset", asset)\n'
        "_HTTP_STATIC_CHECK.original()(self, selected, bundle)\nreturn selected"
    ).body
    assert [ast.dump(node) for node in scopes[0].body] == [ast.dump(node) for node in expected]
    request = _portal_core_function(http, "_static")
    _portal_core_statements(request.body, "bundle = self._assets")
    request_scopes = [node for node in request.body if isinstance(node, ast.With)]
    assert len(request_scopes) == 1
    expected = ast.parse(
        "_HTTP_STATIC_METADATA.original()(self, value)\n"
        "await _body(receive, 0)\n"
        "asset = _HTTP_STATIC_SELECT.original()(self, value, bundle)\n"
        "return _Reply(asset.body)"
    ).body
    assert [ast.dump(node) for node in request_scopes[0].body] == [
        ast.dump(node) for node in expected
    ]
    _portal_static_send(http)


def _portal_static_send(http: ast.ClassDef) -> None:
    request = _portal_core_function(http, "_static")
    send = _portal_core_function(http, "_static_send")
    deadlines = [node for node in send.body if isinstance(node, ast.AsyncWith)]
    assert len(deadlines) == 1
    assert ast.unparse(deadlines[0].items[0].context_expr) == "asyncio.timeout(_BODY_TIMEOUT_S)"
    loops = [node for node in deadlines[0].body if isinstance(node, ast.For)]
    assert len(loops) == 1
    expected = ast.parse(
        "_HTTP_STATIC_CHECK.original()(self, asset, bundle)\n"
        "with self._security.static(value.facts):\n"
        "    _HTTP_STATIC_METADATA.original()(self, value)\n"
        '    await send(cast("Message", message))\n'
        "    _HTTP_STATIC_CHECK.original()(self, asset, bundle)\n"
        "    _HTTP_STATIC_METADATA.original()(self, value)"
    ).body
    assert [ast.dump(node) for node in loops[0].body] == [ast.dump(node) for node in expected]
    _portal_core_calls(send, "policy.response_headers(asset.kind)")
    _portal_core_calls(send, "asset.media_type.encode('ascii')")
    _portal_core_calls(send, "str(asset.size).encode('ascii')")
    heads = [node for node in ast.walk(send) if isinstance(node, ast.IfExp)]
    assert len(heads) == 1
    assert ast.dump(heads[0]) == ast.dump(
        ast.parse('b"" if value.facts.method == "HEAD" else asset.body', mode="eval").body
    )
    for operation in (request, send):
        assert not any(
            isinstance(node, ast.Attribute)
            and node.attr in {"health", "read", "disable", "paired_read", "paired_write"}
            for node in ast.walk(operation)
        )


def _assert_portal_static_security(source: str) -> None:
    tree = ast.parse(source)
    owner = _portal_core_class(tree, "PortalSecurity")
    current = _portal_core_function(owner, "_static_current")
    _portal_core_statements(
        current.body,
        "if type(facts) is not _FACTS or facts.kind is not retained.RequestKind.STATIC:\n"
        "    self._refuse(retained.RequestRefusal.MALFORMED)",
    )
    _portal_core_calls(current, "retained.check_request(native, self._policy, None)")
    assert not any(
        isinstance(node, ast.Attribute)
        and node.attr in {"lookup", "_cookie", "_ordinary", "check_csrf"}
        for node in ast.walk(current)
    )
    contexts = [
        node for node in owner.body if isinstance(node, ast.FunctionDef) and node.name == "static"
    ]
    assert len(contexts) == 1
    context = contexts[0]
    assert isinstance(context, ast.FunctionDef)
    assert [ast.dump(node) for node in context.decorator_list] == [
        ast.dump(ast.Name("contextmanager", ast.Load()))
    ]
    _portal_core_statements(
        context.body, "guard, code, namespace, bindings, closure = _HTTP_STATIC_GUARD"
    )
    _portal_core_calls(context, "guard(self, facts, held_error)", 3)
    guard_source = (
        "if (guard is not _static_scope or guard.__code__ is not code "
        "or guard.__globals__ is not namespace or guard.__closure__ is not closure "
        "or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)):\n"
        "    raise held_error"
    )
    guards = _portal_core_statements(
        [node for node in ast.walk(context) if isinstance(node, ast.stmt)], guard_source, 3
    )
    assert len(guards) == 3
    scope = _portal_core_function(tree, "_static_scope")
    assert not any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        for statement in scope.body
        for node in ast.walk(statement)
    )
    loops = [node for node in scope.body if isinstance(node, ast.For)]
    assert len(loops) == 2
    origins = loops[1]
    assert ast.unparse(origins.iter) == "_HTTP_STATIC_PATH"
    _portal_core_statements(
        origins.body,
        "if (original is not function or function.__code__ is not def"
        "inition.code or function.__globals__ is not namespace or any"
        "(namespace.get(key, _ABSENT) is not value for key, value in "
        "definition.bindings) or (definition.owner is PortalSecurity "
        "and inspect.getattr_static(security, definition.name, _ABSEN"
        "T) is not function) or function.__closure__ is not closure):"
        "\n    raise held_error",
    )
    _portal_core_calls(scope, "_HTTP_STATIC_CURRENT.function(security, facts)")
    path = _portal_core_statements(
        tree.body,
        "_HTTP_STATIC_PATH: Final = tuple(((definition, definition.function.__closure__"
        ", tuple((cell.cell_contents for cell in definition.function.__closure__ or ())"
        ")) for definition in (_HTTP_STATIC_CURRENT, _Definition.of(PortalSecurity, '_c"
        "heck'), _Definition.of(PortalSecurity, '_refuse'), _Definition.of(_Definition,"
        " 'check'), _Definition(None, '_status', cast('FunctionType', _status), _status"
        ".__code__, _status.__globals__, tuple(((key, _status.__globals__.get(key, _ABS"
        "ENT)) for key in _status.__code__.co_names))), _Definition.of(SecurityEvent, '"
        "__init__'), _Definition.of(AdmissionRefusedError, '__init__'), _Definition.of("
        "_SourceHeldError, '__init__'), _Definition.of(PortalSecurity, 'static'), _Defi"
        "nition(PortalSecurity.static, '__wrapped__', _HTTP_STATIC_GENERATOR, _HTTP_STA"
        "TIC_GENERATOR.__code__, _HTTP_STATIC_GENERATOR.__globals__, tuple(((key, _HTTP"
        "_STATIC_GENERATOR.__globals__.get(key, _ABSENT)) for key in _HTTP_STATIC_GENER"
        "ATOR.__code__.co_names if key != '_HTTP_STATIC_GUARD'))), _HTTP_STATIC_ERROR_C"
        "URRENT)))",
    )
    assert len(path) == 1


def test_static_http_has_original_six_routes_admission_headers_and_lifetime() -> None:
    app_source = (SRC_ROOT / "trader_dash/app.py").read_text(encoding="utf-8")
    asset_source = (SRC_ROOT / "trader_dash/assets.py").read_text(encoding="utf-8")
    security_source = (SRC_ROOT / "trader_dash/security.py").read_text(encoding="utf-8")
    for text in (app_source, ast.unparse(ast.parse(app_source))):
        _assert_portal_static_app(text, asset_source)
    for text in (security_source, ast.unparse(ast.parse(security_source))):
        _assert_portal_static_security(text)


@pytest.mark.parametrize(
    "fault",
    ["route-kind", "local-bundle", "lookup-order", "post-send", "head", "deadline"],
)
def test_static_http_refuses_same_raw_context_mutants(fault: str) -> None:
    source = (SRC_ROOT / "trader_dash/app.py").read_text(encoding="utf-8")
    assets_source = (SRC_ROOT / "trader_dash/assets.py").read_text(encoding="utf-8")
    _assert_portal_static_app(source, assets_source)
    tree = ast.parse(source)
    original = scan_scope_law(tree, "src/trader_dash/app.py")
    http = _portal_core_class(tree, "_HTTP")
    if fault == "route-kind":
        parser = _portal_static_decorated_function(_portal_core_class(tree, "_Input"), "of")
        names = [
            node
            for node in ast.walk(parser)
            if isinstance(node, ast.Attribute) and node.attr == "STATIC"
        ]
        assert len(names) == 1
        names[0].attr = "HEALTHZ"
    elif fault == "local-bundle":
        current = _portal_core_function(http, "_static_check")
        predicate = _portal_core_calls(
            current, "_held(condition=bundle is None or self._assets is bundle)"
        )[0]
        predicate.keywords[0].value = ast.Constant(value=True)
    elif fault == "lookup-order":
        selection = _portal_core_function(http, "_static_select")
        scopes = [node for node in selection.body if isinstance(node, ast.With)]
        assert len(scopes) == 1
        scopes[0].body[0], scopes[0].body[1] = scopes[0].body[1], scopes[0].body[0]
    else:
        send = _portal_core_function(http, "_static_send")
        if fault == "head":
            branches = [node for node in ast.walk(send) if isinstance(node, ast.IfExp)]
            assert len(branches) == 1
            branches[0].body = ast.Attribute(ast.Name("asset", ast.Load()), "body", ast.Load())
        elif fault == "deadline":
            calls = _portal_core_calls(send, "asyncio.timeout(_BODY_TIMEOUT_S)")
            calls[0].args[0] = ast.Constant(10)
        else:
            scopes = [node for node in ast.walk(send) if isinstance(node, ast.With)]
            assert len(scopes) == 1
            scopes[0].body[2] = ast.Pass()
    changed = ast.unparse(ast.fix_missing_locations(tree))
    findings = scan_scope_law(ast.parse(changed), "src/trader_dash/app.py")
    assert [(row.rule, row.detail) for row in findings] == [
        (row.rule, row.detail) for row in original
    ]
    assert apply_grants(findings, _portal_static_source_grants("src/trader_dash/app.py")) == []
    with pytest.raises(AssertionError):
        _assert_portal_static_app(changed, assets_source)


@pytest.mark.parametrize(
    "fault", ["kind", "guard-code", "instance", "defining-code", "closure", "dispatch"]
)
def test_static_resumed_security_refuses_same_raw_delegate_mutants(fault: str) -> None:
    source = (SRC_ROOT / "trader_dash/security.py").read_text(encoding="utf-8")
    _assert_portal_static_security(source)
    tree = ast.parse(source)
    original = scan_scope_law(tree, "src/trader_dash/security.py")
    owner = _portal_core_class(tree, "PortalSecurity")
    if fault == "kind":
        current = _portal_core_function(owner, "_static_current")
        values = [
            node
            for node in ast.walk(current)
            if isinstance(node, ast.Attribute) and node.attr == "STATIC"
        ]
        assert len(values) == 1
        values[0].attr = "HEALTHZ"
    elif fault == "guard-code":
        context = _portal_static_decorated_function(owner, "static")
        values = [
            node
            for node in ast.walk(context)
            if isinstance(node, ast.Attribute) and node.attr == "__code__"
        ]
        assert len(values) == 3
        values[1].attr = "__globals__"
    else:
        scope = _portal_core_function(tree, "_static_scope")
        if fault == "dispatch":
            call = _portal_core_calls(scope, "_HTTP_STATIC_CURRENT.function(security, facts)")[0]
            call.func = ast.Attribute(
                ast.Name("security", ast.Load()), "_static_current", ast.Load()
            )
        elif fault == "instance":
            call = _portal_core_calls(
                scope, "inspect.getattr_static(security, definition.name, _ABSENT)"
            )[0]
            call.args[0] = ast.Name("PortalSecurity", ast.Load())
        elif fault == "closure":
            comparisons = [
                node
                for node in ast.walk(scope)
                if isinstance(node, ast.Compare)
                and ast.unparse(node) == "function.__closure__ is not closure"
            ]
            assert len(comparisons) == 1
            comparisons[0].comparators[0] = ast.Attribute(
                ast.Name("function", ast.Load()), "__closure__", ast.Load()
            )
        else:
            comparisons = [
                node
                for node in ast.walk(scope)
                if isinstance(node, ast.Compare)
                and ast.unparse(node) == "function.__code__ is not definition.code"
            ]
            assert len(comparisons) == 1
            comparisons[0].comparators[0] = ast.Attribute(
                ast.Name("function", ast.Load()), "__code__", ast.Load()
            )
    changed = ast.unparse(ast.fix_missing_locations(tree))
    findings = scan_scope_law(ast.parse(changed), "src/trader_dash/security.py")
    assert [(row.rule, row.detail) for row in findings] == [
        (row.rule, row.detail) for row in original
    ]
    assert apply_grants(findings, PORTAL_HTTP_GRANTS) == []
    with pytest.raises(AssertionError):
        _assert_portal_static_security(changed)


def _assert_static_fixed_failure_sender(source: str) -> None:
    tree = ast.parse(source)
    http = _portal_core_class(tree, "_HTTP")
    sender = _portal_core_function(http, "_static_refused")
    _portal_core_statements(sender.body, "function, code, headers, body = _SAFE_RESPONSE")
    _portal_core_statements(
        sender.body, "if function.__code__ is not code:\n    raise PortalHTTPHeldError"
    )
    _portal_core_calls(sender, "function(send, status, headers, body)")
    assert not any(
        isinstance(node, ast.Attribute) and node.attr == "response_headers"
        for node in ast.walk(sender)
    )
    refused = _portal_core_function(http, "_request_refused")
    _portal_core_statements(
        refused.body,
        'if scope.get("path") in _STATIC_ROUTES:\n'
        '    await cast("Awaitable[None]", _HTTP_STATIC_REFUSED.original()(self, send, status))\n'
        "else:\n"
        '    await cast("Awaitable[None]", _HTTP_PUBLIC_REFUSED.origi'
        "nal()(self, scope, send, status))",
    )
    failed = _portal_core_function(http, "_request_failed")
    _portal_core_calls(failed, "_HTTP_STATIC_REFUSED.original()(self, send, 503)")
    _portal_core_statements(failed.body, "if started:\n    return")
    assert not any(isinstance(node, ast.Name) and node.id == "_error" for node in ast.walk(failed))
    dispatch = _portal_core_function(http, "__call__")
    _portal_core_calls(
        dispatch, "_HTTP_REQUEST_REFUSED.original()(self, scope, send, error.event.status)"
    )
    _portal_core_calls(dispatch, "_HTTP_REQUEST_REFUSED.original()(self, scope, send, 503)")
    _portal_core_calls(
        dispatch, "_HTTP_REQUEST_FAILED.original()(self, scope, send, primary, started=started)"
    )


def _assert_static_native_held_error(source: str) -> None:
    tree = ast.parse(source)
    owner = _portal_core_class(tree, "PortalSecurity")
    ctor = _portal_core_function(owner, "__init__")
    _portal_core_statements(tree.body, "_NATIVE_ERROR_NEW: Final = RuntimeError.__new__")
    _portal_core_statements(tree.body, "_NATIVE_ERROR_INIT: Final = BaseException.__init__")
    allocation = _portal_core_statements(
        ctor.body, 'static_held = _NATIVE_ERROR_NEW(CustodyHeldError, "PORTAL_STATIC_SOURCE_HELD")'
    )[0]
    initialize = _portal_core_statements(
        ctor.body, '_NATIVE_ERROR_INIT(static_held, "PORTAL_STATIC_SOURCE_HELD")'
    )[0]
    guards = [
        node
        for node in ctor.body
        if isinstance(node, ast.If) and "_NATIVE_ERROR_NEW" in ast.unparse(node.test)
    ]
    assert len(guards) == 1
    assert ctor.body.index(guards[0]) < ctor.body.index(allocation) < ctor.body.index(initialize)
    assert ctor.body.index(initialize) < next(
        index
        for index, node in enumerate(ctor.body)
        if any(
            isinstance(item, ast.Attribute) and isinstance(item.ctx, ast.Store)
            for item in ast.walk(node)
        )
    )
    for expression in [
        "CustodyHeldError is not _HTTP_STATIC_ERRORS[-1][0]",
        "type(CustodyHeldError) is not type",
        "_NATIVE_ERROR_NEW is not RuntimeError.__new__",
        "_NATIVE_ERROR_INIT is not BaseException.__init__",
        (
            'type.__getattribute__(CustodyHeldError, "__mro__") != (Custo'
            "dyHeldError, RuntimeError, Exception, BaseException, object)"
        ),
        (
            'any(name in type.__getattribute__(CustodyHeldError, "__dict_'
            '_") for name in ("__new__", "__init__"))'
        ),
    ]:
        assert any(
            ast.dump(node) == ast.dump(ast.parse(expression, mode="eval").body)
            for node in ast.walk(guards[0].test)
        )
    current = _portal_core_function(owner, "_static_error_current")
    _portal_core_statements(current.body, "error_class: object = _HTTP_STATIC_ERRORS[-1][0]")
    fresh = _portal_core_statements(
        current.body,
        (
            'held_error = _NATIVE_ERROR_NEW(cast("type[CustodyHeldError]", error_class), '
            '"PORTAL_STATIC_SOURCE_HELD")'
        ),
    )[0]
    initialize_fresh = _portal_core_statements(
        current.body, '_NATIVE_ERROR_INIT(held_error, "PORTAL_STATIC_SOURCE_HELD")'
    )[0]
    native_guard = [
        node
        for node in current.body
        if isinstance(node, ast.If) and "_NATIVE_ERROR_NEW" in ast.unparse(node.test)
    ]
    assert len(native_guard) == 1
    assert current.body.index(native_guard[0]) < current.body.index(fresh)
    assert current.body.index(fresh) < current.body.index(initialize_fresh)
    _portal_core_statements(current.body, "return held_error")
    for method in (ctor, current):
        assert not any(
            isinstance(node, ast.Attribute)
            and node.attr in {"_static_held", "_original_static_held"}
            for node in ast.walk(method)
        )
    assert not any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "CustodyHeldError"
        for node in ast.walk(current)
    )
    scope = _portal_core_function(tree, "_static_scope")
    assert [arg.arg for arg in scope.args.args] == ["security", "facts", "held_error"]
    assert not any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "CustodyHeldError"
        for node in ast.walk(scope)
    )
    checker = _portal_core_function(tree, "http_source_check")
    entry = _portal_core_calls(checker, "_HTTP_STATIC_ERROR_CURRENT.check()")[0]
    selected_allocation = _portal_core_calls(
        checker, "_HTTP_STATIC_ERROR_CURRENT.function(security)"
    )[0]
    declarations = _portal_core_calls(checker, "http_source_declarations()")[0]
    assert entry.lineno < selected_allocation.lineno < declarations.lineno


def test_static_failure_producers_keep_fixed_operands_and_native_constructor_origin() -> None:
    app_source = (SRC_ROOT / "trader_dash/app.py").read_text(encoding="utf-8")
    security_source = (SRC_ROOT / "trader_dash/security.py").read_text(encoding="utf-8")
    for source in (app_source, ast.unparse(ast.parse(app_source))):
        _assert_static_fixed_failure_sender(source)
    for source in (security_source, ast.unparse(ast.parse(security_source))):
        _assert_static_native_held_error(source)


@pytest.mark.parametrize(
    "fault",
    [
        "live-header",
        "sender-code",
        "late-ctor-guard",
        "live-ctor",
        "missing-native-init",
    ],
)
def test_static_failure_producers_refuse_same_raw_native_and_fallback_mutants(fault: str) -> None:
    relative = (
        "trader_dash/app.py"
        if fault in {"live-header", "sender-code"}
        else "trader_dash/security.py"
    )
    source = (SRC_ROOT / relative).read_text(encoding="utf-8")
    check = (
        _assert_static_fixed_failure_sender
        if relative.endswith("app.py")
        else _assert_static_native_held_error
    )
    check(source)
    tree = ast.parse(source)
    original = scan_scope_law(tree, "src/" + relative)
    if fault in {"live-header", "sender-code"}:
        sender = _portal_core_function(_portal_core_class(tree, "_HTTP"), "_static_refused")
        if fault == "live-header":
            call = _portal_core_calls(sender, "function(send, status, headers, body)")[0]
            call.func = ast.Name("_error", ast.Load())
            call.args = call.args[:2]
        else:
            guards = [node for node in sender.body if isinstance(node, ast.If)]
            assert len(guards) == 1
            guards[0].test = ast.Constant(value=False)
    else:
        ctor = _portal_core_function(_portal_core_class(tree, "PortalSecurity"), "__init__")
        allocation = _portal_core_statements(
            ctor.body,
            'static_held = _NATIVE_ERROR_NEW(CustodyHeldError, "PORTAL_STATIC_SOURCE_HELD")',
        )[0]
        if fault == "late-ctor-guard":
            guards = [
                node
                for node in ctor.body
                if isinstance(node, ast.If) and "_NATIVE_ERROR_NEW" in ast.unparse(node.test)
            ]
            assert len(guards) == 1
            ctor.body.remove(guards[0])
            ctor.body.insert(ctor.body.index(allocation) + 1, guards[0])
        elif fault == "live-ctor":
            calls = _portal_core_calls(
                ctor, '_NATIVE_ERROR_NEW(CustodyHeldError, "PORTAL_STATIC_SOURCE_HELD")'
            )
            calls[0].func = ast.Name("CustodyHeldError", ast.Load())
            calls[0].args = calls[0].args[1:]
        else:
            calls = _portal_core_calls(
                ctor, '_NATIVE_ERROR_INIT(static_held, "PORTAL_STATIC_SOURCE_HELD")'
            )
            calls[0].func = ast.Name("foreign_init", ast.Load())
    changed = ast.unparse(ast.fix_missing_locations(tree))
    findings = scan_scope_law(ast.parse(changed), "src/" + relative)
    assert [(row.rule, row.detail) for row in findings] == [
        (row.rule, row.detail) for row in original
    ]
    assert apply_grants(findings, _portal_static_source_grants("src/" + relative)) == []
    with pytest.raises(AssertionError):
        check(changed)


def _assert_static_import_capture_order(app_source: str, security_source: str) -> None:
    tree = ast.parse(security_source)
    anchors = {
        node.target.id: index
        for index, node in enumerate(tree.body)
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
    }
    assert (
        anchors["_HTTP_STATIC_ERRORS"]
        < anchors["_HTTP_STATIC_ERROR_CURRENT"]
        < anchors["_HTTP_STATIC_GENERATOR"]
        < anchors["_HTTP_STATIC_PATH"]
        < anchors["_HTTP_STATIC_GUARD"]
        < anchors["_HTTP_STATIC_BODY"]
    )
    # The path-local duplicate excludes exactly one cyclic name. The complete
    # importer/body capsules retain it; generic matchers never exclude it.
    _assert_portal_static_security(security_source)
    owner = _portal_core_class(tree, "PortalSecurity")
    context = next(
        node for node in owner.body if isinstance(node, ast.FunctionDef) and node.name == "static"
    )
    assert [ast.dump(node) for node in context.body[1:4]] == [
        ast.dump(node)
        for node in ast.parse(
            "_HTTP_STATIC_ERROR_CURRENT.check()\n"
            "held_error = _HTTP_STATIC_ERROR_CURRENT.function(self)\n"
            "guard, code, namespace, bindings, closure = _HTTP_STATIC_GUARD"
        ).body
    ]
    checker = _portal_core_function(tree, "http_source_check")
    _portal_core_calls(checker, "_HTTP_STATIC_BODY.check()")
    _portal_core_statements(
        tree.body, '_HTTP_STATIC_BODY: Final = _Definition.of(PortalSecurity.static, "__wrapped__")'
    )
    definition = _portal_core_class(tree, "_Definition")
    capture = next(
        node for node in definition.body if isinstance(node, ast.FunctionDef) and node.name == "of"
    )
    _portal_core_calls(capture, "namespace.get(key, _ABSENT)")
    assert not any(isinstance(node, ast.comprehension) and node.ifs for node in ast.walk(capture))
    app_tree = ast.parse(app_source)
    sources = _portal_core_function(app_tree, "_sources")
    checked = _portal_core_calls(sources, "operation.check()")[0]
    selected = _portal_core_calls(sources, "http_source_check(owner)")[0]
    assert checked.lineno < selected.lineno
    source_table = next(
        node
        for node in app_tree.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == "_SOURCES"
    )
    for row in [
        '(security_source, ("http_source_check", "http_source_declarations"))',
        '(PortalSecurity.static, ("__wrapped__",))',
    ]:
        assert any(
            ast.dump(node) == ast.dump(ast.parse(row, mode="eval").body)
            for node in ast.walk(source_table)
        )
    operation = _portal_core_class(app_tree, "_Operation")
    capture = next(
        node for node in operation.body if isinstance(node, ast.FunctionDef) and node.name == "of"
    )
    filters = [node for node in ast.walk(capture) if isinstance(node, ast.comprehension)]
    assert len(filters) == 1
    assert [ast.dump(node) for node in filters[0].ifs] == [
        ast.dump(ast.parse('key != "_SOURCES"', mode="eval").body)
    ]
    http = _portal_core_class(app_tree, "_HTTP")
    _portal_core_calls(
        _portal_core_function(http, "_static_check"), "source(self, self._security, self._client)"
    )
    for name in ("_static", "_static_select", "_static_send"):
        method = _portal_core_function(http, name)
        check_calls = (
            _portal_core_calls(method, "_HTTP_STATIC_CHECK.original()(self, bundle=bundle)")
            if name != "_static_send"
            else _portal_core_calls(method, "_HTTP_STATIC_SELECT.original()(self, value, bundle)")
        )
        contexts = [node for node in ast.walk(method) if isinstance(node, ast.With)]
        assert check_calls[0].lineno < contexts[0].lineno
    sender = _portal_core_function(http, "_static_send")
    sends = _portal_core_calls(sender, 'send(cast("Message", message))')
    checks = _portal_core_calls(sender, "_HTTP_STATIC_CHECK.original()(self, asset, bundle)", 2)
    assert checks[0].lineno < sends[0].lineno < checks[1].lineno


def test_static_import_capsules_capture_defined_inputs_before_actual_asgi_guard_use() -> None:
    app_source = (SRC_ROOT / "trader_dash/app.py").read_text(encoding="utf-8")
    security_source = (SRC_ROOT / "trader_dash/security.py").read_text(encoding="utf-8")
    _assert_static_import_capture_order(app_source, security_source)
    _assert_static_import_capture_order(
        ast.unparse(ast.parse(app_source)), ast.unparse(ast.parse(security_source))
    )


@pytest.mark.parametrize(
    "fault", ["factory-order", "body-anchor", "wrapper-exclusion", "importer-origin"]
)
def test_static_capture_cycle_refuses_same_raw_order_and_importer_mutants(fault: str) -> None:
    app_source = (SRC_ROOT / "trader_dash/app.py").read_text(encoding="utf-8")
    security_source = (SRC_ROOT / "trader_dash/security.py").read_text(encoding="utf-8")
    _assert_static_import_capture_order(app_source, security_source)
    source = app_source if fault == "importer-origin" else security_source
    relative = (
        "src/trader_dash/app.py" if fault == "importer-origin" else "src/trader_dash/security.py"
    )
    tree = ast.parse(source)
    original = scan_scope_law(tree, relative)
    if fault == "factory-order":
        anchors = {
            node.target.id: node
            for node in tree.body
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
        }
        chosen = anchors["_HTTP_STATIC_ERROR_CURRENT"]
        tree.body.remove(chosen)
        tree.body.insert(tree.body.index(anchors["_HTTP_STATIC_ERRORS"]), chosen)
    elif fault == "body-anchor":
        checker = _portal_core_function(tree, "http_source_check")
        call = _portal_core_calls(checker, "_HTTP_STATIC_BODY.check()")[0]
        call.func = ast.Name("http_source_declarations", ast.Load())
    elif fault == "wrapper-exclusion":
        filters = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Compare) and ast.unparse(node) == "key != '_HTTP_STATIC_GUARD'"
        ]
        assert len(filters) == 1
        filters[0].comparators[0] = ast.Constant("different_name_DATA")
    else:
        rows = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Tuple)
            and ast.dump(node)
            == ast.dump(ast.parse('(PortalSecurity.static, ("__wrapped__",))', mode="eval").body)
        ]
        assert len(rows) == 1
        assert isinstance(rows[0].elts[0], ast.Attribute)
        rows[0].elts[0].attr = "healthz"
    changed = ast.unparse(ast.fix_missing_locations(tree))
    findings = scan_scope_law(ast.parse(changed), relative)
    assert [(row.rule, row.detail) for row in findings] == [
        (row.rule, row.detail) for row in original
    ]
    assert apply_grants(findings, _portal_static_source_grants(relative)) == []
    with pytest.raises(AssertionError):
        _assert_static_import_capture_order(
            changed if fault == "importer-origin" else app_source,
            security_source if fault == "importer-origin" else changed,
        )


def _assert_definition_verifier_first_call(app_source: str, security_source: str) -> None:
    tree = ast.parse(security_source)
    owner = _portal_core_class(tree, "_Definition")
    checker = _portal_core_function(tree, "http_source_check")
    origins = _portal_core_statements(
        tree.body,
        "_HTTP_DEFINITION_ORIGIN: Final = (_Definition, "
        'type.__getattribute__(_Definition, "__mro__"), '
        'tuple(type.__getattribute__(_Definition, "__dict__").items()), '
        "_Definition.check, _Definition.check.__code__, _Definition.check.__globals__, "
        "tuple((key, _Definition.check.__globals__.get(key, _ABSENT)) "
        "for key in _Definition.check.__code__.co_names), _Definition.check.__closure__)",
    )
    assert owner.end_lineno is not None
    assert owner.end_lineno < origins[0].lineno
    operations = next(
        node
        for node in tree.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == "_OPERATIONS"
    )
    assert origins[0].lineno < operations.lineno
    _portal_core_statements(
        checker.body,
        (
            "owner, mro, class_bindings, verifier, code, namespace, bindings, closure ="
            " _HTTP_DEFINITION_ORIGIN"
        ),
    )
    guards = [
        node
        for node in checker.body
        if isinstance(node, ast.If) and "_Definition is not owner" in ast.unparse(node.test)
    ]
    assert len(guards) == 1
    guard = guards[0]
    first = _portal_core_calls(checker, "_HTTP_STATIC_ERROR_CURRENT.check()")[0]
    assert guard.end_lineno is not None
    assert guard.end_lineno < first.lineno
    assert not any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "check"
        and node.lineno < first.lineno
        for node in ast.walk(checker)
    )
    for expression in [
        "_Definition is not owner",
        "type(owner) is not type",
        "type(verifier) is not FunctionType",
        'type.__getattribute__(owner, "__mro__") is not mro',
        'len(type.__getattribute__(owner, "__dict__")) != len(class_bindings)',
        (
            'any(type.__getattribute__(owner, "__dict__").get(key, _ABSENT) is not valu'
            "e for key, value in class_bindings)"
        ),
        'inspect.getattr_static(owner, "check", _ABSENT) is not verifier',
        "verifier.__code__ is not code",
        "verifier.__globals__ is not namespace",
        "verifier.__closure__ is not closure",
        "any(namespace.get(key, _ABSENT) is not value for key, value in bindings)",
        (
            'any(type(definition) is not owner or inspect.getattr_static(definition, "c'
            'heck", _ABSENT) is not verifier for definition in (_HTTP_STATIC_ERROR_CURR'
            "ENT, *_HTTP_METHOD_SOURCES, _HTTP_WRITE_BODY, _HTTP_HEALTH_BODY, _HTTP_STA"
            "TIC_BODY, _HTTP_JSON_LOADS, _HTTP_HEADERS, *_GRAMMAR, *_OPERATIONS.values("
            ")))"
        ),
    ]:
        assert any(
            ast.dump(node) == ast.dump(ast.parse(expression, mode="eval").body)
            for node in ast.walk(guard.test)
        )
    _portal_core_calls(
        guard,
        (
            '_NATIVE_ERROR_NEW(cast("type[CustodyHeldError]", error_class), "PORTAL_HTT'
            'P_VERIFIER_SOURCE_HELD")'
        ),
    )
    _portal_core_calls(guard, '_NATIVE_ERROR_INIT(held_error, "PORTAL_HTTP_VERIFIER_SOURCE_HELD")')
    _portal_core_statements(guard.body, "raise held_error")
    assert not any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in {"CustodyHeldError", "verifier"}
        for node in ast.walk(guard)
    )
    _assert_static_import_capture_order(app_source, security_source)


def test_selected_definition_verifier_has_raw_origin_before_first_asgi_check() -> None:
    app_source = (SRC_ROOT / "trader_dash/app.py").read_text(encoding="utf-8")
    security_source = (SRC_ROOT / "trader_dash/security.py").read_text(encoding="utf-8")
    _assert_definition_verifier_first_call(app_source, security_source)
    _assert_definition_verifier_first_call(
        ast.unparse(ast.parse(app_source)), ast.unparse(ast.parse(security_source))
    )


@pytest.mark.parametrize(
    "fault",
    [
        "late-guard",
        "class-binding",
        "verifier-code",
        "verifier-closure",
        "receiver-origin",
        "native-fallback",
        "declaring-origin",
    ],
)
def test_selected_verifier_guard_refuses_same_raw_pre_dispatch_origin_mutants(fault: str) -> None:
    app_source = (SRC_ROOT / "trader_dash/app.py").read_text(encoding="utf-8")
    security_source = (SRC_ROOT / "trader_dash/security.py").read_text(encoding="utf-8")
    _assert_definition_verifier_first_call(app_source, security_source)
    tree = ast.parse(security_source)
    original = scan_scope_law(tree, "src/trader_dash/security.py")
    checker = _portal_core_function(tree, "http_source_check")
    guard = next(
        node
        for node in checker.body
        if isinstance(node, ast.If) and "_Definition is not owner" in ast.unparse(node.test)
    )
    if fault == "late-guard":
        statement = _portal_core_statements(checker.body, "_HTTP_STATIC_ERROR_CURRENT.check()")[0]
        checker.body.remove(guard)
        checker.body.insert(checker.body.index(statement) + 1, guard)
    elif fault in {"class-binding", "verifier-code", "verifier-closure", "receiver-origin"}:
        assert isinstance(guard.test, ast.BoolOp)
        expected = {
            "class-binding": "_Definition is not owner",
            "verifier-code": "verifier.__code__ is not code",
            "verifier-closure": "verifier.__closure__ is not closure",
        }
        selected = next(
            node
            for node in guard.test.values
            if (
                fault == "receiver-origin"
                and isinstance(node, ast.Call)
                and any(
                    isinstance(item, ast.Name) and item.id == "definition"
                    for item in ast.walk(node)
                )
            )
            or (fault != "receiver-origin" and ast.unparse(node) == expected[fault])
        )
        guard.test.values[guard.test.values.index(selected)] = ast.Constant(value=False)
    elif fault == "native-fallback":
        call = _portal_core_calls(
            guard,
            (
                '_NATIVE_ERROR_NEW(cast("type[CustodyHeldError]", error_class), "PORTAL_HTT'
                'P_VERIFIER_SOURCE_HELD")'
            ),
        )[0]
        call.func = ast.Name("CustodyHeldError", ast.Load())
        call.args = call.args[1:]
    else:
        origin = next(
            node
            for node in tree.body
            if isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "_HTTP_DEFINITION_ORIGIN"
        )
        assert isinstance(origin.value, ast.Tuple)
        origin.value.elts[0] = ast.Name("PortalSecurity", ast.Load())
    changed = ast.unparse(ast.fix_missing_locations(tree))
    findings = scan_scope_law(ast.parse(changed), "src/trader_dash/security.py")
    assert [(row.rule, row.detail) for row in findings] == [
        (row.rule, row.detail) for row in original
    ]
    assert apply_grants(findings, PORTAL_HTTP_GRANTS) == []
    with pytest.raises(AssertionError):
        _assert_definition_verifier_first_call(app_source, changed)


_HTTP_OPERATION_CAPSULES = (
    ("_STREAM_CLOSE_ORIGIN", "HTTPMarketStream", "close"),
    ("_STREAM_ORIGIN", "stream_source", "stream_source_check"),
    ("_SAFE_REFUSAL", "PortalSecurity", "_refuse"),
    ("_RUNTIME_REFUSED", "_Runtime", "_refused"),
    ("_RUNTIME_HEALTH_REFUSED", "_Runtime", "_health_refused"),
    ("_HTTP_HEALTH_REFUSED", "_HTTP", "_health_refused"),
    ("_HTTP_STATIC_REFUSED", "_HTTP", "_static_refused"),
    ("_HTTP_REQUEST_REFUSED", "_HTTP", "_request_refused"),
    ("_HTTP_REQUEST_FAILED", "_HTTP", "_request_failed"),
    ("_HTTP_PUBLIC_REFUSED", "_HTTP", "_public_refused"),
    ("_HTTP_PUBLIC_FAILED", "_HTTP", "_public_failed"),
    ("_HTTP_ADMIT", "_HTTP", "_admit"),
    ("_HTTP_BEGIN_CLOSE", "_HTTP", "begin_close"),
    ("_HTTP_STATIC_CHECK", "_HTTP", "_static_check"),
    ("_HTTP_STATIC_METADATA", "_HTTP", "_static_metadata"),
    ("_HTTP_STATIC_SELECT", "_HTTP", "_static_select"),
    ("_HTTP_STATIC_REQUEST", "_HTTP", "_static"),
    ("_HTTP_STATIC_SEND", "_HTTP", "_static_send"),
    ("_ASSET_ORIGIN", "asset_source", "_origin"),
    ("_ASSET_SELECT", "PortalAssets", "select"),
    ("_ASSET_CHECK", "PortalAssets", "check"),
    ("_CLIENT_CLOSE", "PortalCoreClient", "close"),
    ("_PAIR_CLOSE", "PortalPairingServer", "close"),
    ("_CUSTODY_CLOSE", "DeviceCustody", "close"),
)


def _http_compiled_names(source: str) -> dict[str, tuple[str, ...]]:
    """Compile only: never execute/import product code to inspect its globals census."""
    pending = [compile(source, "<HTTP-operation-source>", "exec", dont_inherit=True)]
    result: dict[str, tuple[str, ...]] = {}
    while pending:
        code = pending.pop()
        result[code.co_qualname] = code.co_names
        pending.extend(value for value in code.co_consts if isinstance(value, CodeType))
    return result


def _http_module_binding_lines(tree: ast.Module) -> dict[str, list[int]]:
    result: dict[str, list[int]] = {}
    for node in tree.body:
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.asname or alias.name.split(".")[0] for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            assert all(alias.name != "*" for alias in node.names)
            names = [alias.asname or alias.name for alias in node.names]
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names = [node.name]
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = [
                value.id
                for target in targets
                for value in ast.walk(target)
                if isinstance(value, ast.Name) and isinstance(value.ctx, ast.Store)
            ]
        for name in names:
            result.setdefault(name, []).append(node.lineno)
    return result


def _http_operation_nodes(tree: ast.Module) -> dict[str, ast.AnnAssign]:
    result: dict[str, ast.AnnAssign] = {}
    actual: dict[str, tuple[str, str]] = {}
    for node in tree.body:
        if not (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and isinstance(node.value, ast.Call)
            and ast.unparse(node.value.func) == "_Operation.of"
        ):
            continue
        assert len(node.value.args) == 2
        assert not node.value.keywords
        member: object = ast.literal_eval(node.value.args[1])
        assert type(member) is str
        assert node.target.id not in result
        result[node.target.id] = node
        actual[node.target.id] = ast.unparse(node.value.args[0]), member
    assert actual == {name: (owner, member) for name, owner, member in _HTTP_OPERATION_CAPSULES}
    return result


def _http_operation_capture_graph(source: str) -> dict[str, tuple[str, ...]]:
    tree = ast.parse(source)
    capsules = _http_operation_nodes(tree)
    code_names = _http_compiled_names(source)
    declarations = _http_module_binding_lines(tree)
    classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
    graph: dict[str, tuple[str, ...]] = {}
    for name, owner, member in _HTTP_OPERATION_CAPSULES:
        if owner not in classes:
            # Imported owners were defined by their original modules before app import.
            # This guard grants no cross-module or whole-heap origin acceptance.
            continue
        method = _portal_core_function(classes[owner], member)
        assert not method.decorator_list
        selected = code_names[owner + "." + member]
        references = tuple(key for key in selected if key in declarations)
        graph[name] = references
        for dependency in references:
            # Check every declaration, including a later rebinding, not merely
            # whether an earlier occurrence made the name appear present.
            assert max(declarations[dependency]) < capsules[name].lineno, (name, dependency)
    assert len(graph) == 15
    return graph


def test_http_operation_capsules_capture_only_initialized_module_bindings() -> None:
    source = (SRC_ROOT / "trader_dash/app.py").read_text(encoding="utf-8")
    original = _http_operation_capture_graph(source)
    normalized = _http_operation_capture_graph(ast.unparse(ast.parse(source)))
    assert original == normalized


@pytest.mark.parametrize(
    ("consumer", "dependency"),
    [
        ("_HTTP_REQUEST_REFUSED", "_HTTP_PUBLIC_REFUSED"),
        ("_HTTP_REQUEST_FAILED", "_HTTP_PUBLIC_FAILED"),
        ("_HTTP_ADMIT", "_HTTP_STATIC_METADATA"),
        ("_HTTP_STATIC_CHECK", "_ASSET_CHECK"),
        ("_HTTP_STATIC_SELECT", "_ASSET_SELECT"),
    ],
)
def test_http_operation_graph_refuses_same_raw_forward_capture_mutants(
    consumer: str, dependency: str
) -> None:
    source = (SRC_ROOT / "trader_dash/app.py").read_text(encoding="utf-8")
    graph = _http_operation_capture_graph(source)
    assert dependency in graph[consumer]
    tree = ast.parse(source)
    original = scan_scope_law(tree, "src/trader_dash/app.py")
    capsules = _http_operation_nodes(tree)
    provider = capsules[dependency]
    tree.body.remove(provider)
    tree.body.insert(tree.body.index(capsules[consumer]) + 1, provider)
    changed = ast.unparse(ast.fix_missing_locations(tree))
    _http_operation_nodes(ast.parse(changed))  # Exact same capsule name/owner/member census.
    findings = scan_scope_law(ast.parse(changed), "src/trader_dash/app.py")
    assert [(row.rule, row.detail) for row in findings] == [
        (row.rule, row.detail) for row in original
    ]
    assert apply_grants(findings, _portal_static_source_grants("src/trader_dash/app.py")) == []
    with pytest.raises(AssertionError, match=dependency):
        _http_operation_capture_graph(changed)


@pytest.mark.parametrize(
    ("module", "owner_name", "member"),
    [("app", "_Input", "of"), ("security", "PortalSecurity", "static")],
)
@pytest.mark.parametrize(
    "fault", ["missing", "wrong", "extra", "type_parameters", "async_duplicate", "async_only"]
)
def test_static_decorated_selectors_reject_same_source_decorator_drift(
    module: str, owner_name: str, member: str, fault: str
) -> None:
    relative = "src/trader_dash/" + module + ".py"
    source = (SRC_ROOT / "trader_dash" / (module + ".py")).read_text(encoding="utf-8")
    tree = ast.parse(source)
    owner = _portal_core_class(tree, owner_name)
    selected = _portal_static_decorated_function(owner, member)
    original = scan_scope_law(tree, relative)
    if fault == "missing":
        selected.decorator_list.clear()
    elif fault == "wrong":
        selected.decorator_list[:] = [ast.Name("staticmethod", ast.Load())]
    elif fault == "extra":
        selected.decorator_list.append(ast.Name("extra_guard_DATA", ast.Load()))
    elif fault == "type_parameters":
        parameterized = ast.parse("def marker[StaticMemberDATA](): pass").body[0]
        assert isinstance(parameterized, ast.FunctionDef)
        selected.type_params[:] = parameterized.type_params
    else:
        declaration = ast.unparse(selected)
        signature = f"def {member}("
        assert declaration.count(signature) == 1
        asynchronous = ast.parse(declaration.replace(signature, "async " + signature, 1)).body[0]
        assert isinstance(asynchronous, ast.AsyncFunctionDef)
        if fault == "async_duplicate":
            owner.body.append(asynchronous)
        else:
            assert fault == "async_only"
            owner.body[owner.body.index(selected)] = asynchronous
    changed = ast.unparse(ast.fix_missing_locations(tree))
    findings = scan_scope_law(ast.parse(changed), relative)
    assert [(row.rule, row.detail) for row in findings] == [
        (row.rule, row.detail) for row in original
    ]
    with pytest.raises(AssertionError):
        _portal_static_decorated_function(
            _portal_core_class(ast.parse(changed), owner_name), member
        )


@pytest.mark.parametrize("relative", ["src/trader_dash/app.py", "src/trader_dash/security.py"])
def test_static_source_rows_are_original_subject_grants_without_new_authority(
    relative: str,
) -> None:
    rows = _portal_static_source_grants(relative)
    original = PORTAL_APP_GRANTS + PORTAL_DISABLE_GRANTS + PORTAL_HTTP_GRANTS
    assert all(any(row is old for old in original) and row.path == relative for row in rows)
    assert [(row.rule, row.detail) for row in rows] == (
        [
            ("SCOPE-NET", "imports fastapi"),
            ("SCOPE-NET", "imports starlette"),
            ("SCOPE-STREAM", "identifier POST"),
        ]
        if relative == "src/trader_dash/app.py"
        else [("SCOPE-STREAM", "identifier POST")]
    )
    with pytest.raises(AssertionError):
        _portal_static_source_grants("src/trader_dash/foreign.py")


def _portal_market_method(tree: ast.Module, name: str) -> ast.AsyncFunctionDef:
    method = _portal_core_function(_portal_core_class(tree, "_MarketChannel"), name)
    assert isinstance(method, ast.AsyncFunctionDef)
    assert [arg.arg for arg in method.args.args] == ["self"]
    assert not method.args.defaults
    assert not method.args.kwonlyargs
    assert method.args.vararg is None
    assert method.args.kwarg is None
    return method


def _portal_market_sequence(body: list[ast.stmt], sources: tuple[str, ...]) -> None:
    """The selected security steps stay adjacent in their actual owner block."""
    expected = [ast.dump(ast.parse(source).body[0]) for source in sources]
    actual = [ast.dump(node) for node in body]
    positions = [
        index
        for index in range(len(actual) - len(expected) + 1)
        if actual[index : index + len(expected)] == expected
    ]
    assert len(positions) == 1


def _portal_market_deadline(method: ast.AsyncFunctionDef) -> ast.AsyncWith:
    deadline = _portal_core_calls(method, "asyncio.timeout(_TIMEOUT_S)")[0]
    scopes = [
        node
        for node in method.body
        if isinstance(node, ast.AsyncWith)
        and len(node.items) == 1
        and node.items[0].context_expr is deadline
    ]
    assert len(scopes) == 1
    return scopes[0]


def _assert_portal_market_reservation(tree: ast.Module) -> None:
    client = _portal_core_class(tree, "PortalCoreClient")
    subscribe = _portal_core_function(client, "subscribe")
    _portal_market_sequence(
        subscribe.body,
        (
            "function()",
            "_require(condition=not self._closed and self._market_channel is None)",
            "channel = _MarketChannel(self, symbols)",
            "self._market_channel = channel",
            "return channel",
        ),
    )
    channel = _portal_core_class(tree, "_MarketChannel")
    constructor = _portal_core_function(channel, "__init__")
    _portal_market_sequence(
        constructor.body,
        (
            "_market_sources()",
            "_require(condition=type(parent) is PortalCoreClient and not parent._closed)",
            "self._parent = parent",
            "self._path = parent._path",
            "self._request_id = os.urandom(16).hex()",
            "self._frame = _MARKET_WIRE_ORIGINALS[1][0](symbols, self._request_id)",
            "self._endpoint = _Endpoint(self._path)",
        ),
    )
    _portal_core_statements(constructor.body, "self._sequence = 0")
    _portal_core_statements(constructor.body, "self._loss = (0, 0, 0)")
    current = _portal_core_function(channel, "_current")
    _portal_core_statements(
        current.body,
        "_require(condition=not self._closed and not self._parent._closed "
        "and self._parent._market_channel is self and self._parent._path is self._path "
        "and os.geteuid() == _PORTAL_UID)",
    )


def _assert_portal_market_open(tree: ast.Module) -> None:
    opened = _portal_market_method(tree, "_open")
    _portal_market_sequence(
        opened.body,
        (
            "check, _close, sources = _market_scope(self)",
            "check()",
            'storage = object.__getattribute__(self, "__dict__")',
        ),
    )
    scope = _portal_market_deadline(opened)
    assert len(opened.body) == 5
    assert len(scope.body) == 15
    _portal_market_sequence(
        scope.body,
        (
            "endpoint = _market_endpoint(self)",
            "_MARKET_ENDPOINT_FUNCTIONS[0](endpoint)",
            (
                "reader, writer = await asyncio.open_unix_connection("
                "self._path, limit=hw.MAX_FRAME_BYTES + FRAME_HEADER_BYTES)"
            ),
            'storage["_reader"], storage["_writer"] = reader, writer',
            "sources()",
            "_market_endpoint(self)",
            "self._peer_identity = _peer(writer, self._endpoint)",
            "check()",
            "writer.write(self._frame)",
            "await writer.drain()",
            "check()",
            "frame = await self._frame_read()",
        ),
    )
    _portal_market_sequence(
        scope.body,
        (
            "if frame is None:\n    raise PortalCoreRefusedError",
            "_MARKET_WIRE_ORIGINALS[2][0](frame, self._request_id)",
            "check()",
        ),
    )
    _portal_core_calls(opened, "writer.write(self._frame)")
    _portal_core_calls(opened, "writer.drain()")
    _portal_core_calls(opened, "self._frame_read()")
    finish = _portal_core_statements(opened.body, "return None")[0]
    assert opened.body[-1] is finish


def _assert_portal_market_frame(tree: ast.Module) -> None:
    method = _portal_market_method(tree, "_frame_read")
    scope = _portal_market_deadline(method)
    assert len(method.body) == 9
    assert len(scope.body) == 5
    _portal_market_sequence(
        method.body,
        (
            "check, _close, _sources = _market_scope(self)",
            "check()",
            "reader = self._reader",
            "if reader is None:\n    raise PortalCoreRefusedError",
            "first = await reader.read(1)",
            "check()",
            "if not first:\n    return None",
        ),
    )
    first = _portal_core_statements(method.body, "first = await reader.read(1)")[0]
    assert method.body.index(first) < method.body.index(scope)
    _portal_market_sequence(
        scope.body,
        (
            "header = first + await reader.readexactly(FRAME_HEADER_BYTES - 1)",
            "check()",
            "size = _MARKET_WIRE_ORIGINALS[4][0](header)",
            "body = await reader.readexactly(size)",
            "check()",
        ),
    )
    _portal_core_calls(method, "reader.read(1)")
    _portal_core_calls(method, "reader.readexactly(FRAME_HEADER_BYTES - 1)")
    _portal_core_calls(method, "reader.readexactly(size)")
    _portal_core_statements(method.body, "return header + body")


def _portal_market_owned_try(method: ast.AsyncFunctionDef, awaited: str) -> ast.Try:
    assert method.name in {"__aenter__", "next"}
    owned = [node for node in method.body if isinstance(node, ast.Try)]
    assert len(owned) == 1
    expected = ast.parse(
        "try:\n    pass\n"
        "except (OSError, TimeoutError, WireError, ValueError, asyncio.IncompleteReadError):\n"
        "    try:\n        await close()\n"
        "    except BaseException as secondary:\n        raise refused from secondary\n"
        "    raise refused from None\n"
        "except BaseException as primary:\n"
        "    try:\n        await close()\n"
        "    except BaseException as secondary:\n        raise primary from secondary\n"
        "    raise\n"
    ).body[0]
    assert isinstance(expected, ast.Try)
    assert [ast.dump(node) for node in owned[0].handlers] == [
        ast.dump(node) for node in expected.handlers
    ]
    assert len(owned[0].finalbody) == 1
    terminal = "task is not None and task.done()" if method.name == "next" else "task.done()"
    _portal_core_statements(owned[0].finalbody, f'if {terminal}:\n    storage["_operation"] = None')
    _portal_market_sequence(owned[0].body, (awaited, "check()"))
    return owned[0]


def _assert_portal_market_updates(tree: ast.Module) -> None:
    method = _portal_market_method(tree, "next")
    assert len(method.body) == 7
    _portal_market_sequence(
        method.body,
        (
            "check, close, _sources = _market_scope(self)",
            'storage = object.__getattribute__(self, "__dict__")',
            "refused = PortalCoreRefusedError()",
        ),
    )
    _portal_market_sequence(
        method.body,
        (
            "_require(condition=self._entered and self._operation is None)",
            "task: asyncio.Task[bytes | None] | None = None",
            "update: hw.MarketUpdate | None = None",
        ),
    )
    owned = _portal_market_owned_try(method, "frame = await task")
    assert len(owned.body) == 5
    _portal_market_sequence(
        owned.body,
        (
            "check()",
            "task = self._operation = asyncio.create_task(self._frame_read())",
            "frame = await task",
            "check()",
        ),
    )
    _portal_core_calls(method, "_market_scope(self)")
    updates = [node for node in owned.body if isinstance(node, ast.If)]
    assert len(updates) == 1
    assert ast.dump(updates[0].test) == ast.dump(ast.parse("frame is not None", mode="eval").body)
    _portal_market_sequence(
        updates[0].body,
        (
            "update = _MARKET_WIRE_ORIGINALS[3][0](frame, self._request_id)",
            "check()",
            "counts = (update.dropped, update.conflated, update.rejected)",
            (
                "_require(condition=update.sequence == self._sequence + 1 and all("
                "current >= old for current, old in zip(counts, self._loss, strict=True)))"
            ),
            "self._sequence, self._loss = update.sequence, counts",
        ),
    )
    _portal_market_sequence(
        owned.orelse,
        ("if update is None:\n    await close()\n    raise StopAsyncIteration", "return update"),
    )


def _assert_portal_market_entry(tree: ast.Module) -> None:
    method = _portal_market_method(tree, "__aenter__")
    _portal_market_sequence(
        method.body,
        (
            "_require(condition=not self._entered and self._operation is None)",
            "self._entered = True",
            "task = self._operation = asyncio.create_task(self._open())",
        ),
    )
    _portal_market_owned_try(method, "await task")


def _assert_portal_market_retirement(tree: ast.Module) -> None:
    method = _portal_market_method(tree, "close")
    _portal_market_sequence(
        method.body,
        (
            "check = _market_cleanup_scope()",
            "check()",
            "endpoint = _market_endpoint_storage(self)",
        ),
    )
    _portal_core_calls(method, "_market_scope(self)", 0)
    active = [
        node
        for node in method.body
        if isinstance(node, ast.If) and "task" in ast.unparse(node.test)
    ]
    assert len(active) == 1
    assert ast.dump(active[0].test) == ast.dump(
        ast.parse("task is not None and task is not asyncio.current_task()", mode="eval").body
    )
    _portal_market_sequence(
        active[0].body,
        (
            "task.cancel()",
            "result = await asyncio.gather(task, return_exceptions=True)",
            "check()",
        ),
    )
    _portal_core_statements(
        method.body,
        "if cleanup is None:\n    cleanup = self._cleanup = asyncio.create_task("
        "_market_close_exchange(self._writer, endpoint))",
    )
    owned = [node for node in method.body if isinstance(node, ast.Try)]
    assert len(owned) == 1
    _portal_market_sequence(owned[0].body, ("await asyncio.shield(cleanup)", "check()"))
    success = _portal_core_statements(
        owned[0].orelse,
        "if not cleanup.cancelled() and cleanup.exception() is None:\n"
        "    self._cleanup = None\n    self._writer = self._reader = None\n"
        "    self._operation = None\n    if self._parent._market_channel is self:\n"
        "        self._parent._market_channel = None",
    )
    assert len(success) == 1
    exchange = _portal_core_function(tree, "_market_close_exchange")
    _portal_core_calls(exchange, "writer.close()")
    _portal_core_calls(exchange, "writer.wait_closed()")
    _portal_core_calls(exchange, "close(endpoint)", 2)
    failures = [node for node in ast.walk(exchange) if isinstance(node, ast.ExceptHandler)]
    _portal_core_statements(failures[1].body, "raise primary from secondary")


def _assert_portal_market_exit(tree: ast.Module) -> None:
    method = _portal_core_function(_portal_core_class(tree, "_MarketChannel"), "__aexit__")
    owned = [node for node in method.body if isinstance(node, ast.Try)]
    assert len(owned) == 2
    _portal_market_sequence(
        owned[0].body,
        (
            "check = _market_cleanup_scope()",
            "check()",
            "close, code, namespace, closure, contents = self._closer_origin",
            (
                "valid = (self._closer is close and close.__code__ is code "
                "and close.__globals__ is namespace and close.__closure__ is closure "
                "and all(cell.cell_contents is value "
                "for cell, value in zip(closure or (), contents, strict=True)))"
            ),
        ),
    )
    _portal_market_sequence(owned[1].body, ("await close()",))
    _portal_core_statements(
        method.body,
        'if not valid:\n    refused = _MARKET_ERROR("PORTAL_CORE_READ_REFUSED")\n'
        "    if primary is not None:\n        raise primary from refused\n    raise refused",
    )
    handlers = owned[1].handlers
    assert len(handlers) == 1
    _portal_core_statements(
        handlers[0].body, "if primary is not None:\n    raise primary from secondary"
    )


def _assert_portal_market_context(tree: ast.Module) -> None:
    _assert_portal_market_reservation(tree)
    _assert_portal_market_open(tree)
    _assert_portal_market_frame(tree)
    _assert_portal_market_entry(tree)
    _assert_portal_market_updates(tree)
    _assert_portal_market_retirement(tree)
    _assert_portal_market_exit(tree)


def test_portal_market_fourth_owned_channel_context_is_closed() -> None:
    source = (SRC_ROOT / "trader_dash/core.py").read_text(encoding="utf-8")
    _assert_portal_core_network_context(source)
    _assert_portal_core_network_context(ast.unparse(ast.parse(source)))


def test_portal_market_annotation_bindings_cannot_move_into_runtime() -> None:
    source = (SRC_ROOT / "trader_dash/core.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    _assert_portal_core_bindings(tree)
    blocks = [
        node
        for node in tree.body
        if isinstance(node, ast.If)
        and ast.dump(node.test) == ast.dump(ast.parse("TYPE_CHECKING", mode="eval").body)
    ]
    assert len(blocks) == 1
    original = scan_scope_law(tree, "src/trader_dash/core.py")
    blocks[0].test = ast.Constant(value=True)
    findings = scan_scope_law(tree, "src/trader_dash/core.py")
    assert [(row.rule, row.detail) for row in findings] == [
        (row.rule, row.detail) for row in original
    ]
    assert apply_grants(findings, PORTAL_CORE_GRANTS + PORTAL_DISABLE_GRANTS) == []
    with pytest.raises(AssertionError):
        _assert_portal_core_bindings(tree)


@pytest.mark.parametrize(
    ("owner", "method", "before", "after"),
    [
        ("PortalCoreClient", "subscribe", "self._market_channel is None", "True"),
        ("_MarketChannel", "__init__", "symbols, self._request_id", 'symbols, "foreign"'),
        ("_MarketChannel", "_current", "os.geteuid() == _PORTAL_UID", "os.geteuid() == _CORE_UID"),
        (
            "_MarketChannel",
            "_open",
            "endpoint = _market_endpoint(self)",
            "endpoint = self._endpoint",
        ),
        ("_MarketChannel", "_open", "_MARKET_ENDPOINT_FUNCTIONS[0](endpoint)", "pass"),
        ("_MarketChannel", "_open", "self._path, limit=", 'Path("/run/foreign.sock"), limit='),
        (
            "_MarketChannel",
            "_open",
            "limit=hw.MAX_FRAME_BYTES + FRAME_HEADER_BYTES",
            "limit=hw.MAX_FRAME_BYTES * 2",
        ),
        (
            "_MarketChannel",
            "_open",
            "asyncio.timeout(_TIMEOUT_S)",
            "asyncio.timeout(_TIMEOUT_S + 1)",
        ),
        (
            "_MarketChannel",
            "_open",
            'storage["_reader"], storage["_writer"] = reader, writer\n            sources()',
            'sources()\n            storage["_reader"], storage["_writer"] = reader, writer',
        ),
        (
            "_MarketChannel",
            "_open",
            "self._peer_identity = _peer(writer, self._endpoint)",
            "self._peer_identity = None",
        ),
        ("_MarketChannel", "_open", "writer.write(self._frame)", 'writer.write(b"FOREIGN")'),
        ("_MarketChannel", "_open", "await writer.drain()", "writer.drain()"),
        (
            "_MarketChannel",
            "_open",
            "_MARKET_WIRE_ORIGINALS[2][0](frame, self._request_id)",
            '_MARKET_WIRE_ORIGINALS[2][0](frame, "foreign")',
        ),
        ("_MarketChannel", "_open", "return None", "return await self._open()"),
        (
            "_MarketChannel",
            "_frame_read",
            "        first = await reader.read(1)",
            (
                "        async with asyncio.timeout(_TIMEOUT_S):\n"
                "            first = await reader.read(1)"
            ),
        ),
        (
            "_MarketChannel",
            "_frame_read",
            "asyncio.timeout(_TIMEOUT_S)",
            "asyncio.timeout(_TIMEOUT_S + 1)",
        ),
        ("_MarketChannel", "_frame_read", "FRAME_HEADER_BYTES - 1", "FRAME_HEADER_BYTES"),
        (
            "_MarketChannel",
            "_frame_read",
            "_MARKET_WIRE_ORIGINALS[4][0](header)",
            "hw.MAX_FRAME_BYTES",
        ),
        (
            "_MarketChannel",
            "__aenter__",
            "task = self._operation = asyncio.create_task(self._open())",
            "task = asyncio.create_task(self._open())",
        ),
        ("_MarketChannel", "next", "self._sequence + 1", "self._sequence + 0"),
        ("_MarketChannel", "next", "current >= old", "current >= 0"),
        (
            "_MarketChannel",
            "next",
            "_MARKET_WIRE_ORIGINALS[3][0](frame, self._request_id)",
            '_MARKET_WIRE_ORIGINALS[3][0](frame, "foreign")',
        ),
        ("_MarketChannel", "next", "if task is not None and task.done():", "if True:"),
        ("_MarketChannel", "close", "task.cancel()", "pass"),
        (
            "_MarketChannel",
            "close",
            "await asyncio.gather(task, return_exceptions=True)",
            "asyncio.gather(task, return_exceptions=True)",
        ),
        (
            "_MarketChannel",
            "close",
            "_market_close_exchange(self._writer, endpoint)",
            "_market_close_exchange(None, endpoint)",
        ),
        (
            "_MarketChannel",
            "close",
            "        try:\n            await asyncio.shield(cleanup)\n            check()",
            "        try:\n            asyncio.shield(cleanup)\n            check()",
        ),
        (
            "_MarketChannel",
            "close",
            "if not cleanup.cancelled() and cleanup.exception() is None:",
            "if True:",
        ),
        (
            "_MarketChannel",
            "close",
            "check = _market_cleanup_scope()",
            "check, _close, _sources = _market_scope(self)",
        ),
        ("_MarketChannel", "__aexit__", "and close.__code__ is code", "and code is code"),
        (
            "module",
            "_market_close_exchange",
            "raise primary from secondary",
            "raise secondary from primary",
        ),
    ],
)
def test_portal_market_fourth_channel_refuses_same_raw_mutants(
    owner: str, method: str, before: str, after: str
) -> None:
    source = (SRC_ROOT / "trader_dash/core.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    _assert_portal_market_context(tree)
    declaration = tree if owner == "module" else _portal_core_class(tree, owner)
    selected = _portal_core_function(declaration, method)
    assert selected.end_lineno is not None
    lines = source.splitlines(keepends=True)
    span = "".join(lines[selected.lineno - 1 : selected.end_lineno])
    assert span.count(before) == 1
    replaced = span.replace(before, after, 1)
    assert replaced.replace(after, before, 1) == span
    changed = (
        "".join(lines[: selected.lineno - 1]) + replaced + "".join(lines[selected.end_lineno :])
    )
    original = scan_scope_law(tree, "src/trader_dash/core.py")
    findings = scan_scope_law(ast.parse(changed), "src/trader_dash/core.py")
    assert [(row.rule, row.detail) for row in findings] == [
        (row.rule, row.detail) for row in original
    ]
    assert apply_grants(findings, PORTAL_CORE_GRANTS + PORTAL_DISABLE_GRANTS) == []
    with pytest.raises(AssertionError):
        _assert_portal_market_context(ast.parse(changed))


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (
            "check, close, _sources = _market_scope(self)",
            "check, close, _sources = (_require, self.close, _require)",
        ),
        (
            "check, close, _sources = _market_scope(self)",
            "check, close, _sources = _market_scope(self)\n        check()",
        ),
        (
            "        try:\n            check()\n            task = self._operation",
            "        check()\n        try:\n            task = self._operation",
        ),
        (
            "        try:\n            check()\n            task = self._operation",
            "        try:\n            pass\n            task = self._operation",
        ),
        (
            "        try:\n            check()\n            task = self._operation",
            (
                "        try:\n            if False:\n                check()\n"
                "            task = self._operation"
            ),
        ),
        (
            (
                "            check()\n            task = self._operation = "
                "asyncio.create_task(self._frame_read())"
            ),
            (
                "            task = self._operation = asyncio.create_task(self._frame_read())\n"
                "            check()"
            ),
        ),
        (
            (
                "        _require(condition=self._entered and self._operation is None)\n"
                "        task: asyncio.Task[bytes | None] | None = None\n"
                "        update: hw.MarketUpdate | None = None\n        try:\n            check()"
            ),
            (
                "        pass\n        task: asyncio.Task[bytes | None] | None = None\n"
                "        update: hw.MarketUpdate | None = None\n        try:\n"
                "            _require(condition=self._entered and self._operation is None)\n"
                "            check()"
            ),
        ),
        ("if task is not None and task.done():", "if task.done():"),
        (
            (
                "        except (OSError, TimeoutError, WireError, ValueError, "
                "asyncio.IncompleteReadError):\n            try:\n                await close()"
            ),
            (
                "        except (OSError, TimeoutError, WireError, ValueError, "
                "asyncio.IncompleteReadError):\n            try:\n                close()"
            ),
        ),
        ("raise refused from secondary", "raise secondary from refused"),
    ],
    ids=[
        "untrusted-closer",
        "extra-unowned-check",
        "check-outside-fence",
        "check-omitted",
        "check-neutralized",
        "task-before-check",
        "concurrent-refusal-cleans-existing-read",
        "unadmitted-task-finally",
        "unawaited-retirement",
        "secondary-masks-refusal",
    ],
)
def test_portal_market_initial_currentness_failure_requires_owned_refusal_and_retirement(
    before: str, after: str
) -> None:
    source = (SRC_ROOT / "trader_dash/core.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    _assert_portal_market_context(tree)
    selected = _portal_core_function(_portal_core_class(tree, "_MarketChannel"), "next")
    assert selected.end_lineno is not None
    lines = source.splitlines(keepends=True)
    span = "".join(lines[selected.lineno - 1 : selected.end_lineno])
    assert span.count(before) == 1
    replaced = span.replace(before, after, 1)
    assert replaced.replace(after, before, 1) == span
    changed = (
        "".join(lines[: selected.lineno - 1]) + replaced + "".join(lines[selected.end_lineno :])
    )
    original = scan_scope_law(tree, "src/trader_dash/core.py")
    findings = scan_scope_law(ast.parse(changed), "src/trader_dash/core.py")
    assert [(row.rule, row.detail) for row in findings] == [
        (row.rule, row.detail) for row in original
    ]
    assert apply_grants(findings, PORTAL_CORE_GRANTS + PORTAL_DISABLE_GRANTS) == []
    with pytest.raises(AssertionError):
        _assert_portal_market_context(ast.parse(changed))


def _assert_paired_stream_app(source: str) -> None:
    tree = ast.parse(source)
    http = _portal_core_class(tree, "_HTTP")
    runtime = _portal_core_class(tree, "_Runtime")
    route = _portal_core_function(http, "_stream")
    _portal_core_calls(route, "stream_source.stream_query(value.query)")
    _portal_core_calls(route, "owner.run(symbols, receive, send)")
    _portal_core_calls(_portal_core_function(http, "_claim"), "asyncio.current_task()")
    assert "_stream_task" in ast.unparse(_portal_core_function(http, "_claim"))
    _portal_core_statements(
        [
            node
            for node in ast.walk(_portal_core_function(runtime, "_claim"))
            if isinstance(node, ast.stmt)
        ],
        "self._stream_operation = task",
    )
    assert "(self._operation, self._stream_operation)" in ast.unparse(
        _portal_core_function(runtime, "_retire_request")
    )
    assert "http.close_stream()" in ast.unparse(_portal_core_function(runtime, "_finish"))
    helper = (SRC_ROOT / "trader_dash/http_market_stream.py").read_text(encoding="utf-8")
    helper_tree = ast.parse(helper)
    owner = _portal_core_class(helper_tree, "HTTPMarketStream")
    relay = _portal_core_function(owner, "_relay")
    assert "self._client.subscribe(symbols)" in ast.unparse(relay)
    assert "await wait(asyncio.create_task(channel.next()))" in ast.unparse(relay)
    assert "policy.ResponseKind.STREAM" in ast.unparse(relay)
    assert "more_body" in ast.unparse(relay)
    assert "close_function(self)" in ast.unparse(_portal_core_function(owner, "run"))
    assert "self._operation = operation" in ast.unparse(_portal_core_function(owner, "_wait"))
    assert "self._cleanup_source" in ast.unparse(_portal_core_function(owner, "close"))


def test_paired_market_http_has_dedicated_slots_and_finite_native_consumption() -> None:
    _assert_paired_stream_app((SRC_ROOT / "trader_dash/app.py").read_text(encoding="utf-8"))


def test_paired_stream_security_reuses_current_custody_without_read_kind_alias() -> None:
    source = (SRC_ROOT / "trader_dash/security.py").read_text(encoding="utf-8")
    owner = _portal_core_class(ast.parse(source), "PortalSecurity")
    stream = ast.unparse(_portal_core_function(owner, "_stream_current"))
    read = ast.unparse(_portal_core_function(owner, "_read_current"))
    assert "RequestKind.STREAM" in stream
    assert "RequestKind.READ" not in stream
    assert "RequestKind.READ" in read
    assert "self._cookie(cookie)" in stream
    assert "_origin_matches" in stream
    assert "paired_stream" in source


@pytest.mark.parametrize("fault", ["shared-slot", "missing-retirement", "read-kind"])
def test_paired_stream_same_raw_context_changes_are_not_the_owned_source(fault: str) -> None:
    relative = "trader_dash/security.py" if fault == "read-kind" else "trader_dash/app.py"
    source = (SRC_ROOT / relative).read_text(encoding="utf-8")
    before, after = {
        "shared-slot": ("self._stream_operation = task", "self._operation = task"),
        "missing-retirement": (
            "(self._operation, self._stream_operation)",
            "(self._operation, self._operation)",
        ),
        "read-kind": (
            "facts.kind is not retained.RequestKind.STREAM",
            "facts.kind is not retained.RequestKind.READ",
        ),
    }[fault]
    assert before in source
    changed = source.replace(before, after, 1)
    assert changed != source
    assert scan_scope_law(ast.parse(changed), "src/" + relative) == scan_scope_law(
        ast.parse(source), "src/" + relative
    )
    if fault != "read-kind":
        with pytest.raises(AssertionError):
            _assert_paired_stream_app(changed)
    else:
        owner = _portal_core_class(ast.parse(changed), "PortalSecurity")
        with pytest.raises(AssertionError):
            assert "RequestKind.STREAM" in ast.unparse(
                _portal_core_function(owner, "_stream_current")
            )


def test_stream_helper_capsules_and_importer_keep_defined_source_order() -> None:
    source = (SRC_ROOT / "trader_dash/http_market_stream.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    bindings = _http_module_binding_lines(tree)
    compiled = _http_compiled_names(source)
    declarations = {
        node.target.id: node
        for node in tree.body
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
    }
    assert bindings["_CHECK_ORIGIN"][0] < bindings["_SOURCE_ROWS"][0]
    assert bindings["_FINISH_ORIGIN"][0] < bindings["_SOURCE_ROWS"][0]
    assert bindings["_CLASS_ROWS"][0] < bindings["_SOURCE_ROWS"][0]
    for name, members in {
        "_CHECK_ORIGIN": compiled["HTTPMarketStream._check"],
        "_FINISH_ORIGIN": compiled["HTTPMarketStream._finish"],
    }.items():
        for dependency in members:
            if dependency in bindings:
                assert max(bindings[dependency]) < declarations[name].lineno
    capsule = declarations["_SOURCE_ROWS"]
    filters = [
        item for item in ast.walk(capsule) if isinstance(item, ast.comprehension) and item.ifs
    ]
    assert len(filters) == 1
    assert [ast.unparse(item) for item in filters[0].ifs] == ["key != '_SOURCE_ROWS'"]
    app_source = (SRC_ROOT / "trader_dash/app.py").read_text(encoding="utf-8")
    app_tree = ast.parse(app_source)
    checker = _portal_core_function(app_tree, "_sources")
    check_calls = _portal_core_calls(checker, "_STREAM_ORIGIN.check()")
    original_calls = _portal_core_calls(checker, "_STREAM_ORIGIN.original()()")
    assert check_calls[0].lineno < original_calls[0].lineno


def _assert_stream_guard_controls(source: str) -> None:
    tree = ast.parse(source)
    owner = _portal_core_class(tree, "HTTPMarketStream")
    delivery = _portal_core_function(owner, "_deliver")
    scopes = [node for node in delivery.body if isinstance(node, ast.With)]
    assert len(scopes) == 1
    assert (
        ast.unparse(scopes[0].items[0].context_expr)
        == "self._security.paired_stream(self._facts, self._cookie)"
    )
    _portal_core_calls(scopes[0], "send(message)")
    relay = _portal_core_function(owner, "_relay")
    _portal_core_calls(relay, "channel.next()")
    _portal_core_calls(_portal_core_function(owner, "run"), "close_function(self)")
    assert "self._client.subscribe(symbols).next()" not in ast.unparse(relay)


@pytest.mark.parametrize("fault", ["missing-before-send", "new-first-read", "cleanup-live-alias"])
def test_stream_source_guards_refuse_same_scope_mutations(fault: str) -> None:
    source = (SRC_ROOT / "trader_dash/http_market_stream.py").read_text(encoding="utf-8")
    _assert_stream_guard_controls(source)
    expected = {
        "missing-before-send": (
            "with self._security.paired_stream(self._facts, self._cookie):",
            "if True:",
        ),
        "new-first-read": ("channel.next()", "self._client.subscribe(symbols).next()"),
        "cleanup-live-alias": ("await close_function(self)", "await self.close()"),
    }
    before, after = expected[fault]
    assert before in source
    changed = source.replace(before, after, 1)
    assert changed != source
    original = scan_scope_law(ast.parse(source), "src/trader_dash/http_market_stream.py")
    mutant = scan_scope_law(ast.parse(changed), "src/trader_dash/http_market_stream.py")
    assert original == mutant
    with pytest.raises(AssertionError):
        _assert_stream_guard_controls(changed)


def _assert_stream_review_repairs(app_source: str, helper_source: str) -> None:
    app_tree, helper_tree = ast.parse(app_source), ast.parse(helper_source)
    http = _portal_core_class(app_tree, "_HTTP")
    route = _portal_core_function(http, "_stream")
    closer = _portal_core_function(http, "close_stream")
    assert "owner.retired()" not in ast.unparse(route)
    assert "owner.retired()" not in ast.unparse(closer)
    assert "owner.close()" not in ast.unparse(closer)
    _portal_core_calls(route, 'storage.get("_retired")')
    _portal_core_calls(closer, "_STREAM_CLOSE_ORIGIN.original()")
    _portal_core_calls(closer, "close(owner)")
    owner = _portal_core_class(helper_tree, "HTTPMarketStream")
    relay = _portal_core_function(owner, "run")
    primary = next(node for node in relay.body if isinstance(node, ast.Try))
    assert len(primary.body) == 1
    assert isinstance(primary.body[0], ast.Try)
    inner = primary.body[0]
    handler_types: list[str] = []
    for handler in inner.handlers:
        assert handler.type is not None
        handler_types.append(ast.unparse(handler.type))
    assert handler_types == ["_DisconnectedError", "StopAsyncIteration"]
    assert len(primary.handlers) == 1
    assert primary.handlers[0].type is not None
    assert ast.unparse(primary.handlers[0].type) == "BaseException"
    assert "primary = caught_error" in ast.unparse(primary.handlers[0])
    assert "raise primary from secondary" in ast.unparse(primary.finalbody[-1])
    assert not any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        for method in owner.body
        if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef))
        for node in ast.walk(method)
        if node is not method
    )
    assert not any(
        isinstance(node, ast.FunctionDef) and node.name == "_scope" for node in helper_tree.body
    )
    for name in ("run", "_relay", "_wait", "_watch", "_deliver"):
        method = _portal_core_function(owner, name)
        calls = _portal_core_calls(method, "check(self)")
        assert len(calls) >= 2
        assert "check.__code__ is not check_code" in ast.unparse(method)
        assert "check.__globals__ is not check_namespace" in ast.unparse(method)
        assert "for key, value in check_bindings" in ast.unparse(method)
    witness = _portal_core_function(helper_tree, "stream_source_check")
    assert "StreamHeldError()" not in ast.unparse(witness)
    assert "_held()" not in ast.unparse(witness)
    _portal_core_calls(witness, '_NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")', 6)


def test_paired_stream_review_repairs_keep_primary_and_original_operations() -> None:
    _assert_stream_review_repairs(
        (SRC_ROOT / "trader_dash/app.py").read_text(encoding="utf-8"),
        (SRC_ROOT / "trader_dash/http_market_stream.py").read_text(encoding="utf-8"),
    )


@pytest.mark.parametrize("fault", ["retired-donor", "error-donor", "unguarded-operation"])
def test_paired_stream_review_repairs_reject_same_raw_mutants(fault: str) -> None:
    app_source = (SRC_ROOT / "trader_dash/app.py").read_text(encoding="utf-8")
    helper_source = (SRC_ROOT / "trader_dash/http_market_stream.py").read_text(encoding="utf-8")
    before, after = {
        "retired-donor": ('storage.get("_retired")', "owner.retired()"),
        "error-donor": (
            '_NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")',
            "StreamHeldError()",
        ),
        "unguarded-operation": ("check.__code__ is not check_code", "False"),
    }[fault]
    if fault == "retired-donor":
        changed_app, changed_helper = app_source.replace(before, after), helper_source
    else:
        changed_app, changed_helper = app_source, helper_source.replace(before, after)
    assert (changed_app, changed_helper) != (app_source, helper_source)
    with pytest.raises(AssertionError):
        _assert_stream_review_repairs(changed_app, changed_helper)
