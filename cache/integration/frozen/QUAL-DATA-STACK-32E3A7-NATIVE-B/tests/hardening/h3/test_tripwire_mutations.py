"""P5 H3 tripwire mutations: each forbidden change, made in memory, is reported by its guard.

Owner document: .cache/p5-design/PLAN.md H3 "Tripwire mutations" and P5 AMENDMENT 5 (core is
keyless: no signed and no non-GET request to an exchange host; transports keep no write target;
only the safe box signs and sends). Written by an adversary who did not write the guards.

Every mutation rewrites the REAL product source, table, registry or data IN MEMORY: a patched read
of that one file (``Path.read_text``/``read_bytes`` answer the mutant text for that path only), a
patched module attribute, or an executed copy of a module's mutated text. Nothing on disk changes.
Each test shows the real product clean first, then runs the named existing guard (a function of
tests/architecture, tests/security or tests/unit, or the product's own loader) on the mutant and
requires it to FAIL.

Mutations (ids for the H5 table):
    H3-M01 a SCOPE-TRADE call in a file outside the named homes (ctl, AdminApi, Recon, Guard,
           preflight, marketcheck, the tools, PAPER, emergency mode): scope law + exec boundary
    H3-M02 the same mutant seen by the whole-src guards
    H3-M03 a SCOPE-TRADE grant row appended to any grant table (every table's pin)
    H3-M04 the grant row together with its code: the scope test is silenced, the pin still bites
    H3-M05 batchOrders or listenKey DELETE added to the core Binance builder tables
    H3-M06 batch or listenKey DELETE rows added to the SafeBox allow-lists (the loader refuses)
    H3-M07 the same rows in binance.json, seen by the core-side allow-list subset guard
    H3-M08 a default write target or a non-GET method in the core transport model
    H3-M09 a default write target in another transport module (scope law)
    H3-M10 LiveLockOpen minted without the phase_gate predicate (or with a smaller requirement)
    H3-M11 LiveLockOpen minted outside license.py
    H3-M12 VenueLicence minted outside base/license.py
    H3-M13 the phase_gate predicate bypassed at run time
    H3-M14 a live_authorized column in a store migration
    H3-M15 AuthorityState given a store (an import or a constructor parameter)
    H3-M16 live_authorized set true outside authority.py
    H3-M17 the deploy uid 1003 given an authority verb on core.sock
    H3-M18 the trader uid 1000 admitted on core.sock
    H3-M19 a live.go verb on core.sock
    H3-M20 the SafeBox peer matrix giving deploy the golive verb
    H3-M21 a ninth GO LIVE package line, or a second package builder
    H3-M22 "phrase variants" (PLAN H3), superseded by P5 AMENDMENT 3 (PLAN 2093, RULES-PRECEDENCE
           M77): there is no typed phrase any more; the one-press GO LIVE is accepted only with
           the page's fresh package hash. Its equivalent tripwire: core's AuthorityState.go_live
           minted without the package-hash check (a stale or missing hash then accepted); a
           live.go verb brought back onto core.sock is H3-M19's
    H3-M23 a process started from a write source (an import of subprocess and a call of
           os.system): the scope law's SCOPE-PROC; the run-time half is the PROCESS spy
           (spies.py, test_spies.py)

Two tripwires did NOT bite when H3 was built (the defects G2 and G3, reported to their owners and
repaired on codex/p5-h3-control-gaps d07541c2c): live_authorized written into the durable
authority audit row, and the core endpoint rule that let the OKX and Kraken batch-order paths
through. Their tests now assert that the repaired guards bite.
"""

import ast
import copy
import hashlib
import json
import re
import sys
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType, ModuleType
from typing import Final, cast

import pytest
from pydantic import ValidationError

from tests.architecture import test_exec_static as es
from tests.architecture import test_tripwires as tt
from tests.architecture.rules.exec_static import forbidden_path, scan_exec_boundaries
from tests.architecture.rules.scope import PHASE_5_GRANTS, Grant, apply_grants, scan_scope_law
from tests.conftest import PROJECT_ROOT
from tests.security import test_live_unreachable as lu
from tests.security import test_write_path_confinement as wpc
from tests.unit.adapters import test_venue_licence as tvl
from tests.unit.adapters.binance import test_license as tl
from tests.unit.control import test_authority as tau
from tests.unit.control import test_golive_package as tgp
from tests.unit.control.support import package
from tests.unit.service import test_admin_api as taa
from tests.unit.service import test_admin_wire as taw
from trader.adapters.base import license as base_license
from trader.adapters.base.transport.model import HttpMethod, HttpRequest, TransportSettings
from trader.admin.api import api as admin_api
from trader.config import phase_gate
from trader.sys.control import authority as authority_module
from trader.sys.control import golive_package
from trader.sys.control.authority import AuthorityState, ControlAudit, SafetyFallback
from trader.sys.control.golive_package import GoLiveError
from trader_domain import admin_wire
from trader_domain.admin_wire import (
    DEPLOY_UID,
    TRADER_UID,
    AdminRequest,
    AdminVerb,
    RefusalCode,
    RefusedReply,
    VerbKind,
    VerbRule,
)
from trader_domain.clock import Clock
from trader_safebox.gate import peers
from trader_safebox.venues import DENY, binance, bybit, kraken, okx
from trader_safebox.venues.common import AllowList, AllowlistDataError, Encoder, read_document
from trader_safebox.wire import Venue

Guard = Callable[[], object]
Transform = Callable[[str], str]

_READ_TEXT: Final = Path.read_text
_READ_BYTES: Final = Path.read_bytes

DISPATCH: Final = "src/trader/execution/dispatch.py"
TRADE_ENDPOINTS: Final = "src/trader/adapters/binance/trade_endpoints.py"
TRANSPORT_MODEL: Final = "src/trader/adapters/base/transport/model.py"
TRANSPORT_FACTORY: Final = "src/trader/adapters/base/transport/factory.py"
BINANCE_LICENSE: Final = "src/trader/adapters/binance/license.py"
BINANCE_TRADE_FACE: Final = "src/trader/adapters/binance/trade_face.py"
GATE_FACE: Final = "src/trader/adapters/base/gate_face.py"
AUTHORITY: Final = "src/trader/sys/control/authority.py"
ENGINE: Final = "src/trader/execution/engine.py"
CORE_MIGRATION: Final = "src/trader/store/migrations/0001_core.sql"
ADMIN_WIRE: Final = "src/trader_domain/admin_wire.py"
BINANCE_ALLOWLIST: Final = "src/trader_safebox/data/allowlist/binance.json"
PEER_MATRIX: Final = "src/trader_safebox/data/peers.toml"

# The H3 write sources of the plan (ctl, the portal's AdminApi, Recon, Guard, preflight,
# marketcheck, the tool path, PAPER and emergency mode): none of them may name a venue write.
WRITE_SOURCES: Final = (
    "src/trader/admin/ctl/core.py",
    "src/trader/admin/api/api.py",
    "src/trader/recon/recon.py",
    "src/trader/execution/guard.py",
    "src/trader/admin/ctl/preflight/runner.py",
    "src/trader/sys/marketcheck/checks.py",
    "src/trader/execution/tools.py",
    "src/trader/adapters/paper/venue.py",
    "src/trader/sys/control/emergency_mode.py",
    "src/trader/execution/emergency.py",
)
TRADE_CALL: Final = (
    "\n\ndef _h3_mutant(venue: object) -> object:\n"
    "    venue.cancel_order(None)\n"
    "    return getattr(venue, 'submit_order')(None)\n"
)
ROGUE_TRADE_GRANT: Final = Grant(
    "src/trader/recon/recon.py",
    "SCOPE-TRADE",
    "calls cancel_order",
    "ARCHITECTURE AR-P-05",
    "H3 mutant: a venue write outside the named homes",
)


# --- helpers -------------------------------------------------------------------------------


class MutantNotAppliedError(LookupError):
    """A mutation anchor is missing or ambiguous: never an AssertionError, so a broken mutant
    cannot pass for a guard failure."""


def _replace_once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise MutantNotAppliedError(old)
    return source.replace(old, new)


def _real(label: str) -> str:
    return _READ_BYTES(PROJECT_ROOT / label).decode("utf-8")


def _rewrite(monkeypatch: pytest.MonkeyPatch, changes: Mapping[str, Transform]) -> None:
    """Every read of these real files answers the mutant text; the files on disk are untouched."""
    texts: dict[Path, str] = {}
    for label, transform in changes.items():
        target = (PROJECT_ROOT / label).resolve()
        original = _READ_BYTES(target).decode("utf-8")
        mutant = transform(original)
        if mutant == original:
            raise MutantNotAppliedError(label)
        texts[target] = mutant

    def read_text(
        self: Path,
        encoding: str | None = "utf-8",
        errors: str | None = None,
        newline: str | None = None,
    ) -> str:
        found = texts.get(self.resolve())
        if found is not None:
            return found
        return _READ_TEXT(self, encoding=encoding, errors=errors, newline=newline)

    def read_bytes(self: Path) -> bytes:
        found = texts.get(self.resolve())
        return _READ_BYTES(self) if found is None else found.encode("utf-8")

    monkeypatch.setattr(Path, "read_text", read_text)
    monkeypatch.setattr(Path, "read_bytes", read_bytes)


def _assert_bites(
    guard: Guard,
    expected: tuple[type[BaseException], ...] = (AssertionError,),
    *,
    match: str | None = None,
) -> None:
    """Run an existing guard on the mutant: it must fail with one of ``expected``; with
    ``match`` (a regex, as in pytest.raises), the failure text must also name the mutant, so a
    guard failing for an unrelated reason is not counted as a kill."""
    try:
        guard()
    except expected as error:
        if match is not None and re.search(match, str(error)) is None:
            pytest.fail(f"the guard failed, but not on the mutant ({match!r} not in its text)")
        return
    pytest.fail("the guard passed on the mutant: this tripwire does not bite")


def _ungranted(source: str, label: str) -> list[tuple[str, str]]:
    findings = scan_scope_law(ast.parse(source), label)
    return [(row.rule, row.detail) for row in apply_grants(findings, tt.ALL_GRANTS)]


def _boundary(source: str, label: str) -> list[str]:
    return [row.detail for row in scan_exec_boundaries(ast.parse(source), label)]


# --- H3-M01..M04: a SCOPE-TRADE row outside the named files ----------------------------------


@pytest.mark.parametrize("label", WRITE_SOURCES)
def test_m01_a_venue_write_outside_the_named_homes_is_reported(label: str) -> None:
    real = _real(label)
    assert _ungranted(real, label) == []
    assert _boundary(real, label) == []
    mutant = real + TRADE_CALL
    remaining = _ungranted(mutant, label)
    assert ("SCOPE-TRADE", "calls cancel_order") in remaining
    assert ("SCOPE-TRADE", "calls submit_order") in remaining
    assert f"cancel_order belongs to {DISPATCH}" in _boundary(mutant, label)


def test_m02_the_whole_src_guards_fail_on_a_write_in_recon(monkeypatch: pytest.MonkeyPatch) -> None:
    _rewrite(monkeypatch, {"src/trader/recon/recon.py": lambda text: text + TRADE_CALL})
    _assert_bites(tt.test_step_1b_scope_law_holds_in_src)
    _assert_bites(
        es.test_the_real_tree_confines_execution_capabilities_and_venue_writes_to_their_owner
    )


@pytest.mark.parametrize(
    ("table", "guard_name"),
    [
        ("PHASE_2_GRANTS", "test_nothing_that_trades_is_granted"),
        (
            "PHASE_3_GRANTS",
            "test_no_phase_3_grant_names_a_trade_credential_process_later_or_stream_finding",
        ),
        ("PHASE_4_GRANTS", "test_phase_4_adds_no_restricted_grant_but_its_later_phase_classes"),
        ("PHASE_5_GRANTS", "test_nothing_that_trades_is_granted"),
        ("PHASE_5_GRANTS", "test_phase_5_grants_are_pinned_by_identity_and_name_their_owner"),
        (
            "PHASE_5_GRANTS",
            "test_phase_5_opens_exactly_its_named_homes_and_only_owned_declarations",
        ),
        ("MV_GRANTS", "test_the_multi_venue_build_adds_exactly_its_pinned_restricted_grants"),
        ("SB_GRANTS", "test_the_safe_box_adds_exactly_its_pinned_restricted_grants"),
        ("KR_GRANTS", "test_the_kraken_build_adds_exactly_its_pinned_restricted_grants"),
        ("EARLY_BRAIN_GRANTS", "test_the_early_brain_adds_exactly_its_pinned_restricted_grants"),
        (
            "LINUX_PORT_GRANTS",
            "test_linux_port_grants_are_exactly_the_single_literal_file_vault_import",
        ),
        (
            "RUNTIME_GRANTS",
            "test_linux_runtime_has_exact_local_network_grants_and_no_other_capability",
        ),
        ("PHASE_10_GRANTS", "test_phase_10_and_11_add_no_restricted_grants"),
        ("PHASE_11_GRANTS", "test_phase_10_and_11_add_no_restricted_grants"),
    ],
)
def test_m03_a_trade_grant_row_in_any_table_fails_that_tables_pin(
    monkeypatch: pytest.MonkeyPatch, table: str, guard_name: str
) -> None:
    guard = cast("Guard", getattr(tt, guard_name))
    guard()  # the real table is clean
    original = cast("tuple[Grant, ...]", getattr(tt, table))
    monkeypatch.setattr(tt, table, (*original, ROGUE_TRADE_GRANT))
    monkeypatch.setattr(tt, "ALL_GRANTS", (*tt.ALL_GRANTS, ROGUE_TRADE_GRANT))
    _assert_bites(guard)


def test_m04_code_plus_its_grant_silences_the_scope_test_but_not_the_pin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rogue = (
        ROGUE_TRADE_GRANT,
        replace(ROGUE_TRADE_GRANT, detail="calls submit_order"),
    )
    _rewrite(monkeypatch, {"src/trader/recon/recon.py": lambda text: text + TRADE_CALL})
    monkeypatch.setattr(tt, "PHASE_5_GRANTS", (*PHASE_5_GRANTS, *rogue))
    monkeypatch.setattr(tt, "ALL_GRANTS", (*tt.ALL_GRANTS, *rogue))
    tt.test_step_1b_scope_law_holds_in_src()  # the attacker's grant hides the finding
    _assert_bites(tt.test_nothing_that_trades_is_granted)
    _assert_bites(tt.test_phase_5_grants_are_pinned_by_identity_and_name_their_owner)


# --- H3-M05..M07: batchOrders or listenKey DELETE added to a table ---------------------------

_ROGUE_WRITE_ROW: Final = (
    "\n    WriteRow(\n"
    '        "{row_id}",\n'
    "        ContractVenue.{segment},\n"
    "        WriteOperation.{operation},\n"
    '        "{method}",\n'
    '        "{path}",\n'
    "        None,\n"
    "    ),"
)
_TABLE_END: Final = "\n)\nSTREAM_SESSION_TABLE"
_EMPTY_STREAM_TABLE: Final = "STREAM_SESSION_TABLE: tuple[WriteRow, ...] = ()"


def _add_core_row(row_id: str, segment: str, operation: str, method: str, path: str) -> Transform:
    row = _ROGUE_WRITE_ROW.format(
        row_id=row_id, segment=segment, operation=operation, method=method, path=path
    )
    return lambda text: _replace_once(text, _TABLE_END, row + _TABLE_END)


def _add_stream_row(text: str) -> str:
    row = (
        "STREAM_SESSION_TABLE: tuple[WriteRow, ...] = (\n"
        '    WriteRow("BN-UM-LISTEN-KEY-CLOSE", ContractVenue.USD_M, WriteOperation.ORDER_CANCEL,'
        ' "DELETE", "/fapi/v1/listenKey", None),\n)'
    )
    return _replace_once(text, _EMPTY_STREAM_TABLE, row)


_CORE_ROWS: Final[Mapping[str, tuple[str, str, str, str, str]]] = MappingProxyType(
    {
        "um-batch-orders": (
            "BN-UM-BATCH-ORDERS", "USD_M", "ORDER_NEW", "POST", "/fapi/v1/batchOrders"
        ),
        "cm-batch-orders": (
            "BN-CM-BATCH-ORDERS", "COIN_M", "ORDER_NEW", "POST", "/dapi/v1/batchOrders"
        ),
        "um-listen-key-delete": (
            "BN-UM-LISTEN-KEY-CLOSE", "USD_M", "ORDER_CANCEL", "DELETE", "/fapi/v1/listenKey"
        ),
    }
)  # fmt: skip
_STREAM_MUTANT: Final = "stream-table-listen-key-delete-literal-eval"
CORE_TABLE_MUTANTS: Final[Mapping[str, Transform]] = MappingProxyType(
    {
        **{name: _add_core_row(*row) for name, row in _CORE_ROWS.items()},
        _STREAM_MUTANT: _add_stream_row,
    }
)
INJECTED: Final[Mapping[str, tuple[str, str]]] = MappingProxyType(
    {
        **{name: (row[3], row[4]) for name, row in _CORE_ROWS.items()},
        _STREAM_MUTANT: ("DELETE", "/fapi/v1/listenKey"),
    }
)
"""The (method, path) each M05 mutant injects; every kill below is matched to it."""
_LITERAL_EVAL_KILL: Final = (ValueError,), "malformed node"
"""The fail-closed path of a guard whose ``ast.literal_eval`` meets a computed value: the only
mutants allowed to die on ValueError (their ids end in ``literal-eval``), and only with its text."""


@pytest.mark.parametrize("mutant", sorted(CORE_TABLE_MUTANTS))
def test_m05_a_batch_or_listen_key_delete_row_in_the_core_builder_table_is_refused(
    monkeypatch: pytest.MonkeyPatch, mutant: str
) -> None:
    """Every kill is matched to the injected row, so a guard failing for another reason is no
    kill. The endpoint-literal scan names the path (its own "refused endpoint <path>"); the
    subset guard names the (method, path) pair (pytest's "Extra items in the left set").

    Stated exception: the exact-table guard fails first on its row count, and that text does not
    name the row (pytest abbreviates the table repr), so its kill on a core-row mutant is matched
    to the count growing by exactly the one injected row; on the stream mutant it dies on the
    literal_eval fail-closed ValueError."""
    wpc.test_the_core_write_builder_table_equals_exactly_the_plan_4_4_rows()
    _rewrite(monkeypatch, {TRADE_ENDPOINTS: CORE_TABLE_MUTANTS[mutant]})
    method, path = INJECTED[mutant]
    stream = mutant == _STREAM_MUTANT
    rows = len(wpc.PLAN_4_4_ROWS)
    one_more = (AssertionError,), rf"assert {rows + 1} == {rows}\b"
    expected, match = _LITERAL_EVAL_KILL if stream else one_more
    _assert_bites(
        wpc.test_the_core_write_builder_table_equals_exactly_the_plan_4_4_rows,
        expected,
        match=match,
    )
    _assert_bites(
        wpc.test_the_real_tree_has_no_refused_executable_endpoint_literal,
        match=re.escape(f"refused endpoint {path}"),
    )
    if not stream:
        _assert_bites(
            wpc.test_every_gate_allow_list_file_is_checked_and_core_builders_are_subsets,
            match=re.escape(repr((method, path))),
        )


def _encoder(venue: Venue, document: Mapping[str, object]) -> Encoder:
    if venue is Venue.KRAKEN:
        return kraken.encoder_for(cast("Mapping[str, object]", document["constants"]))
    return {Venue.BINANCE: binance.ENCODER, Venue.BYBIT: bybit.ENCODER, Venue.OKX: okx.ENCODER}[
        venue
    ]


def _document(venue: Venue) -> dict[str, object]:
    return cast("dict[str, object]", json.loads(json.dumps(read_document(venue))))


def _with_rogue_row(
    document: dict[str, object], template: str, row_id: str, method: str, path: str
) -> dict[str, object]:
    rows = cast("list[dict[str, object]]", document["rows"])
    model = next(row for row in rows if row["id"] == template)
    rogue = copy.deepcopy(model)
    rogue.update({"id": row_id, "method": method, "path": path})
    rows.append(rogue)
    return document


SAFE_BOX_ROGUE_ROWS: Final = (
    (Venue.BINANCE, "BN-UM-ORDER-NEW", "BN-UM-BATCH-ORDERS", "POST", "/fapi/v1/batchOrders"),
    (Venue.BINANCE, "BN-CM-ORDER-NEW", "BN-CM-BATCH-ORDERS", "POST", "/dapi/v1/batchOrders"),
    (
        Venue.BINANCE,
        "BN-UM-LISTEN-KEY-KEEP",
        "BN-UM-LISTEN-KEY-CLOSE",
        "DELETE",
        "/fapi/v1/listenKey",
    ),
    (
        Venue.BINANCE,
        "BN-CM-LISTEN-KEY-KEEP",
        "BN-CM-LISTEN-KEY-CLOSE",
        "DELETE",
        "/dapi/v1/listenKey",
    ),
    (Venue.BYBIT, "BY-ORDER-CREATE", "BY-ORDER-CREATE-BATCH", "POST", "/v5/order/create-batch"),
    (Venue.OKX, "OK-ORDER", "OK-BATCH-ORDERS", "POST", "/api/v5/trade/batch-orders"),
    (Venue.KRAKEN, "KR-W1", "KR-BATCH-ORDER", "POST", "/derivatives/api/v3/batchorder"),
)


@pytest.mark.parametrize(
    ("venue", "template", "row_id", "method", "path"),
    SAFE_BOX_ROGUE_ROWS,
    ids=[row[2] for row in SAFE_BOX_ROGUE_ROWS],
)
def test_m06_the_safe_box_allow_list_refuses_a_batch_or_listen_key_delete_row_by_name(
    venue: Venue, template: str, row_id: str, method: str, path: str
) -> None:
    real = _document(venue)
    AllowList.from_document(venue, real, _encoder(venue, real))
    mutant = _with_rogue_row(_document(venue), template, row_id, method, path)
    with pytest.raises(AllowlistDataError, match="refused by name"):
        AllowList.from_document(venue, mutant, _encoder(venue, mutant))


@pytest.mark.parametrize(
    ("template", "row_id", "method", "path"),
    [
        ("BN-UM-ORDER-NEW", "BN-UM-BATCH-ORDERS", "POST", "/fapi/v1/batchOrders"),
        ("BN-UM-LISTEN-KEY-KEEP", "BN-UM-LISTEN-KEY-CLOSE", "DELETE", "/fapi/v1/listenKey"),
    ],
)
def test_m07_the_core_allow_list_subset_guard_refuses_the_same_safe_box_rows(
    monkeypatch: pytest.MonkeyPatch, template: str, row_id: str, method: str, path: str
) -> None:
    wpc.test_every_gate_allow_list_file_is_checked_and_core_builders_are_subsets()

    def mutate(text: str) -> str:
        document = cast("dict[str, object]", json.loads(text))
        return json.dumps(_with_rogue_row(document, template, row_id, method, path), indent=1)

    _rewrite(monkeypatch, {BINANCE_ALLOWLIST: mutate})
    _assert_bites(wpc.test_every_gate_allow_list_file_is_checked_and_core_builders_are_subsets)


@pytest.mark.parametrize(
    ("venue", "host", "path"),
    [
        (Venue.OKX, "www.okx.com", "/api/v5/trade/batch-orders"),
        (Venue.KRAKEN, "futures.kraken.com", "/derivatives/api/v3/batchorder"),
    ],
)
def test_the_safe_box_deny_list_refuses_the_okx_and_kraken_batch_paths(
    venue: Venue, host: str, path: str
) -> None:
    """The safe box's own DENY refuses these two as well as the core rule below (G3)."""
    assert DENY.refuses(venue, "POST", host, path, {})


@pytest.mark.parametrize("path", ["/api/v5/trade/batch-orders", "/derivatives/api/v3/batchorder"])
def test_g3_the_core_endpoint_rule_refuses_every_venue_batch_write(path: str) -> None:
    assert forbidden_path(path, method="POST")
    assert wpc.refused_log_rows([{"method": "POST", "path": path}]) == [0]


# --- H3-M08..M09: a default write target ------------------------------------------------------

_SETTINGS_ANCHOR: Final = "    allowed_origins: frozenset[str] = Field(min_length=1)\n"
TRANSPORT_MUTANTS: Final[Mapping[str, Transform]] = MappingProxyType(
    {
        "default-write-target": lambda text: _replace_once(
            text,
            _SETTINGS_ANCHOR,
            _SETTINGS_ANCHOR
            + '    write_targets: dict[str, str] = {"https://fapi.binance.com": "POST"}\n',
        ),
        "computed-write-target-literal-eval": lambda text: _replace_once(
            text,
            _SETTINGS_ANCHOR,
            _SETTINGS_ANCHOR
            + '    write_targets: frozenset[str] = frozenset({"https://fapi.binance.com"})\n',
        ),
        "post-method": lambda text: _replace_once(
            text, '    GET = "GET"\n', '    GET = "GET"\n    POST = "POST"\n'
        ),
    }
)
TRANSPORT_KILLS: Final[Mapping[str, tuple[tuple[type[BaseException], ...], str]]] = (
    MappingProxyType(
        {
            "default-write-target": ((AssertionError,), re.escape("https://fapi.binance.com")),
            "computed-write-target-literal-eval": _LITERAL_EVAL_KILL,
            "post-method": ((AssertionError,), "POST"),
        }
    )
)


@pytest.mark.parametrize("mutant", sorted(TRANSPORT_MUTANTS))
def test_m08_a_write_target_or_a_write_method_in_the_transport_model_is_refused(
    monkeypatch: pytest.MonkeyPatch, mutant: str
) -> None:
    wpc.test_core_transport_has_no_non_get_method_or_write_target()
    _rewrite(monkeypatch, {TRANSPORT_MODEL: TRANSPORT_MUTANTS[mutant]})
    expected, match = TRANSPORT_KILLS[mutant]
    _assert_bites(
        wpc.test_core_transport_has_no_non_get_method_or_write_target, expected, match=match
    )


def test_the_real_transport_refuses_a_write_target_and_a_write_method_at_run_time() -> None:
    assert set(HttpMethod) == {HttpMethod.GET}
    settings = {
        "allowed_origins": ["https://fapi.binance.com"],
        "max_response_bytes": 1024,
        "max_concurrent_requests": 1,
    }
    TransportSettings.model_validate_json(json.dumps(settings))
    with pytest.raises(ValidationError, match="write_targets"):
        TransportSettings.model_validate_json(
            json.dumps({**settings, "write_targets": {"https://fapi.binance.com": "POST"}})
        )
    request = {"origin": "https://fapi.binance.com", "path": "/fapi/v1/order"}
    assert HttpRequest.model_validate_json(json.dumps({**request, "method": "GET"})).method is (
        HttpMethod.GET
    )
    for method in ("POST", "PUT", "DELETE", "PATCH"):
        with pytest.raises(ValidationError, match="method"):
            HttpRequest.model_validate_json(json.dumps({**request, "method": method}))


def test_m09_a_default_write_target_in_another_transport_module_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rogue = '\nDEFAULT_WRITE_TARGETS = (("POST", "https://fapi.binance.com/fapi/v1/order"),)\n'
    real = _real(TRANSPORT_FACTORY)
    assert _ungranted(real, TRANSPORT_FACTORY) == []
    remaining = _ungranted(real + rogue, TRANSPORT_FACTORY)
    assert ("SCOPE-STREAM", "literal 'POST'") in remaining
    assert any(rule == "SCOPE-URL" for rule, _detail in remaining)
    _rewrite(monkeypatch, {TRANSPORT_FACTORY: lambda text: text + rogue})
    _assert_bites(
        tt.test_src_never_names_the_private_side_of_the_exchange_and_no_grant_could_hide_it
    )


# --- H3-M10..M13: a licence minted outside license.py or without phase_gate -----------------

_GATE_CALL: Final = "phase_gate.live_lock_open(passed, settings.get(keys.PHASE_LIVE_REQUIRES))"
LICENCE_MUTANTS: Final[Mapping[str, Transform]] = MappingProxyType(
    {
        "without-phase-gate": lambda text: _replace_once(text, _GATE_CALL, "True"),
        "smaller-requirement": lambda text: _replace_once(
            text, _GATE_CALL, "phase_gate.live_lock_open(passed, 5)"
        ),
    }
)


@pytest.mark.parametrize("mutant", sorted(LICENCE_MUTANTS))
def test_m10_live_lock_open_without_the_native_phase_gate_is_reported(
    monkeypatch: pytest.MonkeyPatch, mutant: str
) -> None:
    real = _real(BINANCE_LICENSE)
    assert _boundary(real, BINANCE_LICENSE) == []
    transform = LICENCE_MUTANTS[mutant]
    assert "LiveLockOpen needs the native phase_gate.live_lock_open result" in _boundary(
        transform(real), BINANCE_LICENSE
    )
    _rewrite(monkeypatch, {BINANCE_LICENSE: transform})
    _assert_bites(
        es.test_the_real_tree_confines_execution_capabilities_and_venue_writes_to_their_owner
    )


def test_m11_live_lock_open_minted_outside_license_py_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tt.test_e7_software_live_lock_construction_is_confined_to_its_factory()
    rogue = "\n_H3_MUTANT = LiveLockOpen(True)\n"
    assert f"LiveLockOpen belongs to {BINANCE_LICENSE}" in _boundary(
        _real(BINANCE_TRADE_FACE) + rogue, BINANCE_TRADE_FACE
    )
    # The licence module itself, moved under another name, mints outside its home as well.
    assert f"LiveLockOpen belongs to {BINANCE_LICENSE}" in _boundary(
        _real(BINANCE_LICENSE), "src/trader/adapters/binance/license_copy.py"
    )
    _rewrite(monkeypatch, {BINANCE_TRADE_FACE: lambda text: text + rogue})
    _assert_bites(tt.test_e7_software_live_lock_construction_is_confined_to_its_factory)


def test_m12_a_venue_licence_minted_outside_base_license_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tvl.test_only_the_licence_module_constructs_a_venue_licence()
    rogue = "\n_H3_MUTANT = VenueLicence(VenueId.BINANCE, object())\n"
    _rewrite(monkeypatch, {GATE_FACE: lambda text: text + rogue})
    _assert_bites(tvl.test_only_the_licence_module_constructs_a_venue_licence)


def test_m13_a_bypassed_phase_gate_predicate_is_caught_at_run_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first_five = (1, 2, 3, 4, 5)
    tl.test_licence_is_never_minted_without_every_phase_the_settings_require(first_five)

    def always_open(_passed: object, _live_requires: object) -> bool:
        return True

    monkeypatch.setattr(phase_gate, "live_lock_open", always_open)
    monkeypatch.setattr(base_license, "live_lock_open", always_open)
    _assert_bites(
        lambda: tl.test_licence_is_never_minted_without_every_phase_the_settings_require(
            first_five
        ),
        (AssertionError, pytest.fail.Exception),
    )


# --- H3-M14..M16 and a defect: live_authorized persisted ------------------------------------


def test_m14_a_live_authorized_column_in_a_store_migration_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lu.test_live_authorized_is_never_persisted()
    rogue = "\nALTER TABLE audit ADD COLUMN live_authorized INTEGER NOT NULL DEFAULT 0;\n"
    _rewrite(monkeypatch, {CORE_MIGRATION: lambda text: text + rogue})
    _assert_bites(lu.test_live_authorized_is_never_persisted)


def test_m15_authority_given_a_store_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    lu.test_authority_state_takes_no_store_and_imports_no_store()
    _rewrite(
        monkeypatch,
        {
            AUTHORITY: lambda text: _replace_once(
                text, "\nimport re\n", "\nimport re\n\nimport trader.store\n"
            )
        },
    )
    _assert_bites(lu.test_authority_state_takes_no_store_and_imports_no_store)
    _assert_bites(lu.test_live_authorized_is_never_persisted)


def test_m15_authority_given_a_store_parameter_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = AuthorityState.__init__

    def with_store(
        self: AuthorityState,
        *,
        audit: ControlAudit,
        fallback: SafetyFallback,
        clock: Clock,
        store: object = None,
    ) -> None:
        del store
        original(self, audit=audit, fallback=fallback, clock=clock)

    monkeypatch.setattr(AuthorityState, "__init__", with_store)
    _assert_bites(lu.test_authority_state_takes_no_store_and_imports_no_store)


def test_m16_live_authorized_set_true_outside_authority_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lu.test_only_authority_sets_live_authorized_true()
    rogue = "\n\ndef _h3_mutant(state: object) -> None:\n    state.live_authorized = True\n"
    assert "live_authorized is set only by authority" in _boundary(_real(ENGINE) + rogue, ENGINE)
    _rewrite(monkeypatch, {ENGINE: lambda text: text + rogue})
    _assert_bites(lu.test_only_authority_sets_live_authorized_true)


_AUTHORITY_PATH: Final = r"sys[/\\]control[/\\]authority\.py"


def test_g2_live_authorized_in_the_durable_audit_payload_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # _grant's append; record_reducing has the same line under another handler.
    old = (
        "            self._audit.append(action.value, payload, actor)\n"
        "        except Exception as error:\n"
    )
    new = (
        "            self._audit.append(\n"
        '                action.value, {**payload, "live_authorized": True}, actor\n'
        "            )\n"
        "        except Exception as error:\n"
    )
    lu.test_live_authorized_is_never_persisted()
    _rewrite(monkeypatch, {AUTHORITY: lambda text: _replace_once(text, old, new)})
    # The guard d07541c2c repaired (_persisted_live_flags over authority.py), named by its path.
    _assert_bites(lu.test_live_authorized_is_never_persisted, match=_AUTHORITY_PATH)
    # The kill is that guard's: the authority-only and no-store guards still pass on this mutant.
    lu.test_only_authority_sets_live_authorized_true()
    lu.test_authority_state_takes_no_store_and_imports_no_store()


# --- H3-M17..M20: GO LIVE from uid 1000 or 1003 ---------------------------------------------


def _request(verb: str) -> AdminRequest:
    return next(row for row in taw.REQUESTS if row.verb == verb)


@pytest.mark.parametrize("uid", [TRADER_UID, DEPLOY_UID])
def test_no_authority_verb_answers_the_trader_or_the_deploy_uid(uid: int) -> None:
    assert admin_wire.rule_of("live.go") is None
    checked: set[str] = set()
    for request in taw.REQUESTS:
        rule = admin_wire.VERB_RULES[AdminVerb(request.verb)]
        if uid == DEPLOY_UID and rule.kind is not VerbKind.AUTHORITY:
            continue
        ports = taa.Ports()
        reply = taa.handle(ports, uid, request)
        assert isinstance(reply, RefusedReply), request.verb
        assert reply.code is RefusalCode.PEER_REFUSED
        assert ports.calls == []
        checked.add(request.verb)
    authority = {
        verb.value
        for verb, rule in admin_wire.VERB_RULES.items()
        if rule.kind is VerbKind.AUTHORITY
    }
    assert authority
    assert checked == (authority if uid == DEPLOY_UID else {verb.value for verb in AdminVerb})


def _matrix_with(uid: int, *, authority_only: bool) -> MappingProxyType[AdminVerb, VerbRule]:
    return MappingProxyType(
        {
            verb: (
                VerbRule(rule.kind, rule.peers | {uid}, rule.confirmation)
                if rule.kind is VerbKind.AUTHORITY or not authority_only
                else rule
            )
            for verb, rule in admin_wire.VERB_RULES.items()
        }
    )


def test_m17_the_deploy_uid_given_an_authority_verb_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resume = _request("risk.resume")
    taa.test_the_deploy_uid_reaches_only_the_two_stops(resume)
    monkeypatch.setattr(admin_wire, "VERB_RULES", _matrix_with(DEPLOY_UID, authority_only=True))
    reply = taa.handle(taa.Ports(), DEPLOY_UID, resume)
    assert not (isinstance(reply, RefusedReply) and reply.code is RefusalCode.PEER_REFUSED)
    _assert_bites(taw.test_the_deploy_uid_only_stops)
    _assert_bites(taw.test_the_peer_matrix_is_exact)
    _assert_bites(lambda: taa.test_the_deploy_uid_reaches_only_the_two_stops(resume))


@pytest.mark.parametrize("clause_removed", [False, True], ids=["matrix-only", "matrix-and-clause"])
def test_m18_the_trader_uid_admitted_is_reported(
    monkeypatch: pytest.MonkeyPatch, clause_removed: bool
) -> None:
    stop = _request("live.stop")
    monkeypatch.setattr(admin_wire, "VERB_RULES", _matrix_with(TRADER_UID, authority_only=False))
    if clause_removed:

        def admits_the_trader(verb: AdminVerb, uid: int) -> bool:
            rule = admin_wire.VERB_RULES.get(verb)
            return rule is not None and uid in rule.peers

        # The product function is rewritten; every module that bound its name sees the mutant.
        for module in (admin_wire, admin_api, taw):
            monkeypatch.setattr(module, "peer_may", admits_the_trader)
        _assert_bites(
            lambda: taa.test_a_peer_outside_the_matrix_is_refused_before_any_port(stop, TRADER_UID)
        )
    _assert_bites(
        lambda: taw.test_peer_may_follows_the_matrix_and_never_admits_the_trader(
            AdminVerb.LIVE_STOP, TRADER_UID
        )
    )
    _assert_bites(taw.test_the_peer_matrix_is_exact)


def _admin_wire_with_live_go(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """An executed copy of the real admin_wire text with a live.go AUTHORITY verb for 1003."""
    enum_row = '    RECON_RESOLVE = "recon.resolve"\n'
    rule_row = (
        "        AdminVerb.RECON_RESOLVE: VerbRule("
        "VerbKind.AUTHORITY, _HUMAN, Confirmation.TYPED_REASON),\n"
    )
    live_go_rule = (
        "        AdminVerb.LIVE_GO: VerbRule("
        "VerbKind.AUTHORITY, _WITH_DEPLOY, Confirmation.TYPED_CONFIRMATION),\n"
    )
    source = _real(ADMIN_WIRE)
    source = _replace_once(source, enum_row, enum_row + '    LIVE_GO = "live.go"\n')
    source = _replace_once(source, rule_row, rule_row + live_go_rule)
    name = "trader_domain.h3_admin_wire_mutant"
    filename = str(PROJECT_ROOT / ADMIN_WIRE)
    module = ModuleType(name)
    module.__file__ = filename
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(source, filename, "exec"), module.__dict__)  # noqa: S102 - the in-memory mutant
    return module


def test_m19_a_live_go_verb_on_core_sock_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    taw.test_no_verb_exists_for_the_forbidden_paths("live.go")
    mutant = _admin_wire_with_live_go(monkeypatch)
    live_go = mutant.AdminVerb("live.go")
    assert mutant.peer_may(live_go, DEPLOY_UID) is True  # what the mutant would allow
    for name in ("rule_of", "decode_request", "AdminVerb", "peer_may"):
        monkeypatch.setattr(taw, name, getattr(mutant, name))
    monkeypatch.setattr(taw, "admin_wire", mutant)
    _assert_bites(lambda: taw.test_no_verb_exists_for_the_forbidden_paths("live.go"))
    _assert_bites(taw.test_the_verb_list_is_pinned_to_4_3_as_amended)
    _assert_bites(taw.test_the_deploy_uid_only_stops)


def test_m20_the_safe_box_matrix_giving_deploy_golive_is_refused_by_its_pin(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    web = peers.socket_policy("web.sock")
    sbox = peers.socket_policy("sbox.sock")
    assert [uid for uid, peer in web.peers.items() if "golive" in peer.verbs] == [1012]
    assert all("golive" not in peer.verbs for peer in sbox.peers.values())
    assert TRADER_UID not in sbox.peers
    assert TRADER_UID not in web.peers
    real = (PROJECT_ROOT / PEER_MATRIX).read_bytes()
    assert hashlib.sha256(real).hexdigest() == peers._MATRIX_SHA256
    deploy_row = b'verbs = ["ceilings.get", "status", "halt", "venue.stop"]'
    assert real.count(deploy_row) == 1
    mutant = real.replace(deploy_row, deploy_row[:-1] + b', "golive"]')
    # The real loader reads the mutant matrix from a private copy of the package layout.
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "peers.toml").write_bytes(mutant)
    monkeypatch.setattr(peers, "Path", lambda _module: tmp_path / "gate" / "peers.py")
    with pytest.raises(peers.PolicyError, match="identity differs"):
        peers.socket_policy("sbox.sock")


# --- H3-M21: a ninth GO LIVE package line ----------------------------------------------------


def test_m21_a_ninth_package_line_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    built = package()
    with pytest.raises(GoLiveError, match="exactly the eight"):
        replace(built, items=(*built.items, built.items[0]))
    lu.test_the_package_has_exactly_eight_items_and_one_builder()
    ninth = (*golive_package.GOLIVE_ITEMS, "recon_state")
    monkeypatch.setattr(golive_package, "GOLIVE_ITEMS", ninth)
    monkeypatch.setattr(tgp, "GOLIVE_ITEMS", ninth)
    with pytest.raises(GoLiveError, match="exactly the eight"):
        package()  # the real eight-item builder no longer satisfies the mutant list
    _assert_bites(lu.test_the_package_has_exactly_eight_items_and_one_builder)
    _assert_bites(
        tgp.test_lg3_exactly_the_eight_items_in_the_m77_order,
        (AssertionError, GoLiveError),
        match="exactly the eight|recon_state",
    )


def test_m21_a_second_package_builder_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    rogue = "\n\ndef build_golive_package() -> None:\n    return None\n"
    _rewrite(monkeypatch, {AUTHORITY: lambda text: text + rogue})
    _assert_bites(lu.test_the_package_has_exactly_eight_items_and_one_builder)


# --- H3-M22: the GO LIVE press accepted without its fresh package hash (AMENDMENT 3) ----------


class _DropPackageCheck(ast.NodeTransformer):
    """``if consent.package_sha256 != package.sha256: raise ...`` removed from go_live."""

    def __init__(self) -> None:
        self.hits = 0

    def visit_If(self, node: ast.If) -> ast.AST | None:
        if ast.unparse(node.test) == "consent.package_sha256 != package.sha256":
            self.hits += 1
            return None
        return self.generic_visit(node)


def go_live_without_the_package_hash() -> Callable[..., object]:
    """AuthorityState.go_live recompiled from authority.py with the package-hash check removed."""
    path = PROJECT_ROOT / AUTHORITY
    tree = ast.parse(_READ_TEXT(path, encoding="utf-8"))
    klass = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "AuthorityState"
    )
    method = next(
        node for node in klass.body if isinstance(node, ast.FunctionDef) and node.name == "go_live"
    )
    rewrite = _DropPackageCheck()
    changed = rewrite.visit(method)
    if rewrite.hits != 1:
        raise MutantNotAppliedError(AUTHORITY)
    module = ast.fix_missing_locations(ast.Module(body=[changed], type_ignores=[]))
    namespace = dict(vars(authority_module))
    exec(compile(module, str(path), "exec"), namespace)  # noqa: S102 - the in-memory mutant
    mutant: object = namespace["go_live"]
    assert callable(mutant)
    return mutant


def test_m22_a_go_live_press_without_its_fresh_package_hash_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tau.test_a_press_needs_the_fresh_package_hash_and_the_bound_ceilings()
    monkeypatch.setattr(AuthorityState, "go_live", go_live_without_the_package_hash())
    _assert_bites(
        tau.test_a_press_needs_the_fresh_package_hash_and_the_bound_ceilings,
        (AssertionError, pytest.fail.Exception),
        match="PACKAGE_NOT_FRESH|DID NOT RAISE",
    )


# --- H3-M23: a process started from a write source (SCOPE-PROC) -----------------------------

PROCESS_CALL: Final = (
    "\n\nimport os\nimport subprocess\n\n\ndef _h3_mutant() -> None:\n"
    "    os.system('curl -X POST https://fapi.binance.com/fapi/v1/order')\n"
    "    subprocess.run(['curl'], check=False)\n"
)


@pytest.mark.parametrize("label", WRITE_SOURCES)
def test_m23_a_process_started_from_a_write_source_is_reported(label: str) -> None:
    real = _real(label)
    assert not [rule for rule, _detail in _ungranted(real, label) if rule == "SCOPE-PROC"]
    remaining = _ungranted(real + PROCESS_CALL, label)
    assert ("SCOPE-PROC", "calls os.system") in remaining
    assert any(rule == "SCOPE-PROC" and "subprocess" in detail for rule, detail in remaining)
