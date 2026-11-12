"""FN28 dead-man page facts and the Q9 external-heartbeat decision; all values are synthetic.

Local times follow the FN24 order of the fixture outage: ALIVE_MS (the last heartbeat) <
START_MS (this process started) < PROTECTED_MS (S7) < RECOVERED_MS (S11) < READ_MS (the
router-down read) < NOW_MS (the page instant). Each control runs its subject on concrete inputs;
a mutation test beside it rewrites the original module source once (exact single match),
executes it in a fresh namespace and shows the same control RED. The controls take a module
namespace, so the original and every mutant build their own page types.
"""

import ast
import hashlib
from collections.abc import Callable, Mapping
from decimal import Decimal
from typing import Any, Final

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain import guard_page
from trader_domain.contract_family import ContractFamily, ContractVenue, quantity_unit_of
from trader_domain.guard_page import (
    CORE_SERVICE_STATES,
    EXTERNAL_HEARTBEAT_INTERVAL_MS,
    GUARD_FIXED_TEXT_AR,
    PING_CORE_STATES,
    ComponentState,
    GuardComponent,
    OutageRow,
    group_by_venue,
)
from trader_domain.guard_view import (
    LiquidationSource,
    ProtectionState,
    ProtectionView,
    ProtectiveKind,
    ProtectiveLeg,
    RouterDownView,
)
from trader_domain.health_wire import CoreHealth
from trader_domain.outage_model import BootClass, OutageRecord, OutageWindow, PositionState
from trader_domain.outage_model import ProtectionState as Evidence
from trader_domain.portal_view import AgeState
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import MarginType, VenuePosition, VenueScope
from trader_domain.venues import InstrumentKey, venue_of

D = Decimal
MS = 1_000_000

ALIVE_MS = 1_800_000_000_000
START_MS = ALIVE_MS + 120_000
PROTECTED_MS = START_MS + 5_000
RECOVERED_MS = START_MS + 8_000
NOW_MS = RECOVERED_MS + 60_000
READ_MS = NOW_MS - 1_000
DAY_MS = 86_400_000
HOUR_MS = 3_600_000

BTC = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
BTC_COIN = InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP")
BYBIT_BTC = InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT")
OKX_BTC = InstrumentKey(ContractVenue.OKX_SWAP, "BTC-USDT-SWAP")
KRAKEN_BTC = InstrumentKey(ContractVenue.KRAKEN_PF, "PF_XBTUSD")

type Namespace = Mapping[str, Any]

_ORIGINAL: Final[Namespace] = vars(guard_page)
_SOURCE: Final = PROJECT_ROOT / "src" / "trader_domain" / "guard_page.py"

# PLAN FN28 (.cache/p17-design/PLAN.md line 1467), escaped so this file pins the exact code points.
_PLAN_FIXED_TEXT: Final = (
    "\u0625\u0630\u0627 \u0627\u0646\u0642\u0637\u0639\u062a \u0627\u0644"
    "\u0643\u0647\u0631\u0628\u0627\u0621 \u0623\u0648 \u0627\u0644\u0625"
    "\u0646\u062a\u0631\u0646\u062a \u0641\u0627\u0644\u0628\u0648\u0627"
    "\u0628\u0629 \u062a\u062a\u0648\u0642\u0641 \u0648\u0644\u0627 \u064a"
    "\u0635\u0644\u0643 \u0634\u064a\u0621 \u0645\u0646 \u0627\u0644\u0631"
    "\u0627\u0648\u062a\u0631\u061b \u0623\u0648\u0627\u0645\u0631 \u0627"
    "\u0644\u0648\u0642\u0641 \u0639\u0644\u0649 Binance \u062a\u0628\u0642"
    "\u0649 \u062a\u0639\u0645\u0644\u060c \u0648\u064a\u0645\u0643\u0646"
    "\u0643 \u0631\u0624\u064a\u062a\u0647\u0627 \u0641\u064a \u062a\u0637"
    "\u0628\u064a\u0642 Binance. \u0627\u0644\u0635\u0645\u062a \u0644\u064a"
    "\u0633 \u062f\u0644\u064a\u0644\u0627\u064b \u0639\u0644\u0649 \u0627"
    "\u0644\u0633\u0644\u0627\u0645\u0629"
)
_PLAN_FIXED_TEXT_BYTES: Final = 292
_PLAN_FIXED_TEXT_SHA256: Final = "b2119fd109cb4b8d04ed549dea7fb6cb70e0da7d1bdeb9b443f78bf1d6e382b3"


def _mutant(old: str, new: str) -> Namespace:
    """The original module source with one exact edit, executed in a fresh namespace."""
    text = _SOURCE.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"mutation anchor not unique: {old!r}"
    namespace: dict[str, Any] = {"__name__": "mutant_guard_page"}
    exec(compile(text.replace(old, new), str(_SOURCE), "exec"), namespace)  # noqa: S102
    return namespace


def _refused(build: Callable[[], object]) -> bool:
    """Whether building the value (or deciding) is refused by its own validation."""
    try:
        build()
    except (TypeError, ValueError):
        return True
    return False


# ---------------------------------------------------------------------------------------------
# fixtures: the router-down table, the outage records, the header and the components
# ---------------------------------------------------------------------------------------------


def _leg(
    kind: ProtectiveKind,
    order_id: str,
    price: str | None,
    *,
    verified: bool = True,
    callback_rate: str | None = None,
) -> ProtectiveLeg:
    return ProtectiveLeg(
        kind,
        order_id,
        None if price is None else D(price),
        (READ_MS - 500) * MS if verified else None,
        None if callback_rate is None else D(callback_rate),
    )


def _row(
    instrument: InstrumentKey,
    state: ProtectionState,
    legs: tuple[ProtectiveLeg, ...],
    **overrides: Any,
) -> ProtectionView:
    fields: dict[str, Any] = {
        "instrument": instrument,
        "mode": RiskBook.LIVE,
        "state": state,
        "as_of_ms": READ_MS,
        "source_version": "fixture-v1",
        "size": D("0.002"),
        "entry_price": D("82000.00"),
        "mark_price": D("82100.00"),
        "liquidation_price": D("41000.00"),
        "liquidation_source": LiquidationSource.EXCHANGE_POSITION,
        "legs": legs,
    }
    fields.update(overrides)
    return ProtectionView(**fields)


BTC_ROW = _row(
    BTC,
    ProtectionState.VERIFIED,
    (
        _leg(ProtectiveKind.STOP, "stop-1", "81518.60"),
        _leg(ProtectiveKind.TRAILING, "trail-1", None, callback_rate="0.5"),
    ),
)
OKX_ROW = _row(
    OKX_BTC,
    ProtectionState.UNKNOWN,
    (_leg(ProtectiveKind.STOP, "okx-stop-1", "81500.0", verified=False),),
    size=D("-100"),
    liquidation_price=None,
    liquidation_reason="not read yet",
    liquidation_source=None,
    reason="protection read failed",
)
KRAKEN_ROW = _row(
    KRAKEN_BTC,
    ProtectionState.VERIFIED,
    (_leg(ProtectiveKind.STOP, "kr-stop-1", "81000"),),
    size=D("0.5"),
    liquidation_price=D("40000"),
    liquidation_source=LiquidationSource.COMPUTED_ESTIMATE,
)
COIN_ROW = _row(
    BTC_COIN,
    ProtectionState.PENDING,
    (
        _leg(ProtectiveKind.STOP, "coin-stop-1", "81400.0"),
        _leg(ProtectiveKind.TAKE_PROFIT, "coin-tp-1", "83000.0", verified=False),
    ),
    size=D("2"),
)
BYBIT_ROW = _row(
    BYBIT_BTC,
    ProtectionState.MISSING,
    (_leg(ProtectiveKind.TAKE_PROFIT, "by-tp-1", "83000.0"),),
    reason="no stop read",
)
TABLE = RouterDownView((BTC_ROW, OKX_ROW, KRAKEN_ROW, COIN_ROW, BYBIT_ROW), READ_MS, "fixture-v1")


def _view(*rows: ProtectionView, as_of_ms: int = READ_MS) -> RouterDownView:
    return RouterDownView(rows, as_of_ms, "fixture-v1")


def _position(evidence: Evidence, *, book: RiskBook = RiskBook.LIVE) -> PositionState:
    segment = ContractVenue.USD_M
    position = VenuePosition.model_validate(
        {
            "scope": VenueScope(book=book, venue_id=venue_of(segment), segment=segment),
            "key": BTC,
            "family": ContractFamily.CRYPTO_PERPETUAL,
            "signed_quantity": D("0.002"),
            "qty_unit": quantity_unit_of(segment),
            "entry_price": D("82000"),
            "mark_price": D("82100"),
            "liquidation_price": D("41000"),
            "leverage": 5,
            "margin_type": MarginType.ISOLATED,
            "margin_asset": "USDT",
            "unrealized_pnl": D("0.2"),
            "update_time_ms": ALIVE_MS,
        }
    )
    verified = evidence is Evidence.VERIFIED
    return PositionState(position, evidence, PROTECTED_MS if verified else None)


OLD_START_MS = ALIVE_MS - DAY_MS
OLD_END_MS = OLD_START_MS + 15_000
OLD_OUTAGE = OutageRecord(
    boot_class=BootClass.PROCESS_RESTART,
    window=OutageWindow(start_ms=OLD_START_MS, end_ms=OLD_END_MS),
    protected_ms=OLD_END_MS + 2_000,
    recovered_ms=OLD_END_MS + 4_000,
    gap_events=(),
    positions_before=(),
    positions_after=(),
)
UNREAD_START_MS = ALIVE_MS - HOUR_MS
UNREAD_OUTAGE = OutageRecord(
    boot_class=BootClass.PROCESS_RESTART,
    window=OutageWindow(start_ms=UNREAD_START_MS, end_ms=UNREAD_START_MS + 20_000),
)
LATEST_OUTAGE = OutageRecord(
    boot_class=BootClass.HOST_REBOOT,
    window=OutageWindow(start_ms=ALIVE_MS, end_ms=START_MS),
    container_start_ms=ALIVE_MS + 30_000,
    protected_ms=PROTECTED_MS,
    recovered_ms=RECOVERED_MS,
    gap_events=(),
    positions_before=(_position(Evidence.VERIFIED),),
    # A PAPER position is never his money: only the LIVE after-positions decide "protected".
    positions_after=(
        _position(Evidence.VERIFIED),
        _position(Evidence.PENDING, book=RiskBook.PAPER),
    ),
)
OUTAGES = (OLD_OUTAGE, UNREAD_OUTAGE, LATEST_OUTAGE)

HEARTBEAT = AgeState.of(NOW_MS - 4_000, NOW_MS, 30_000)
# (component, state, (age ms, stale ms) or None, reason)
type ComponentSpec = tuple[str, str, tuple[int, int] | None, str | None]
COMPONENTS: Final[tuple[ComponentSpec, ...]] = (
    ("RECORDER", "OK", (2_000, 60_000), None),
    ("ARCHIVE", "OK", (7_200_000, 3_600_000), None),
    ("BRAINS", "FAILED", (30_000, 120_000), "no brain answered"),
    ("DISK", "OK", (10_000, 60_000), None),
    ("CLOCK", "OK", (1_000, 60_000), None),
    ("DRILLS", "UNKNOWN", None, "no drill recorded yet"),
)


def _header(ns: Namespace, **overrides: Any) -> Any:
    fields: dict[str, Any] = {
        "core_state": "RUNNING",
        "heartbeat": HEARTBEAT,
        "live_on": False,
        "live_reason": "STOP LIVE pressed by him",
        "last_restart": BootClass.HOST_REBOOT,
    }
    fields.update(overrides)
    return ns["GuardHeader"](**fields)


def _components(
    ns: Namespace, specs: tuple[ComponentSpec, ...] = COMPONENTS, *, at_ms: int = NOW_MS
) -> tuple[Any, ...]:
    rows = []
    for name, state, age, reason in specs:
        observed = None if age is None else AgeState.of(at_ms - age[0], at_ms, age[1])
        rows.append(
            ns["ComponentRow"](
                component=ns["GuardComponent"](name),
                state=ns["ComponentState"](state),
                age=observed,
                reason=reason,
            )
        )
    return tuple(rows)


def _page(ns: Namespace, **overrides: Any) -> Any:
    fields: dict[str, Any] = {
        "as_of_ms": NOW_MS,
        "header": _header(ns),
        "router_down": TABLE,
        "outages": OUTAGES,
        "components": _components(ns),
    }
    fields.update(overrides)
    return ns["GuardPage"](**fields)


# ---------------------------------------------------------------------------------------------
# the page golden from the fixture outage
# ---------------------------------------------------------------------------------------------


def _row_facts(row: ProtectionView) -> tuple[object, ...]:
    legs = [
        (
            leg.kind.value,
            leg.exchange_order_id,
            None if leg.price is None else str(leg.price),
            leg.verified,
            None if leg.callback_rate is None else str(leg.callback_rate),
        )
        for leg in row.legs
    ]
    source = None if row.liquidation_source is None else row.liquidation_source.value
    liquidation = None if row.liquidation_price is None else str(row.liquidation_price)
    return (
        row.instrument.text,
        row.state.value,
        str(row.size),
        liquidation,
        source,
        row.reason,
        legs,
    )


def _facts(page: Any) -> dict[str, object]:
    header = page.header
    return {
        "header": (
            header.core_state,
            (header.heartbeat.age_ms, header.heartbeat.status.value),
            header.live_on,
            header.live_reason,
            header.last_restart.value,
        ),
        "venues": [
            (
                group.venue.value,
                group.verified_count,
                group.unprotected_count,
                [_row_facts(row) for row in group.rows],
            )
            for group in page.venue_groups
        ],
        "outages": [
            (
                row.boot_class.value,
                row.start_ms,
                row.end_ms,
                row.duration_ms,
                row.protected_ms,
                row.recovered_ms,
                row.live_protected,
            )
            for row in page.outage_rows
        ],
        "components": [
            (
                row.component.value,
                row.state.value,
                None if row.age is None else (row.age.age_ms, row.age.status.value),
                row.reason,
            )
            for row in page.components
        ],
    }


GOLDEN: Final = {
    "header": ("RUNNING", (4_000, "FRESH"), False, "STOP LIVE pressed by him", "HOST_REBOOT"),
    "venues": [
        (
            "BINANCE",
            1,
            1,
            [
                (
                    "USD_M:BTCUSDT",
                    "VERIFIED",
                    "0.002",
                    "41000.00",
                    "EXCHANGE_POSITION",
                    None,
                    [
                        ("STOP", "stop-1", "81518.60", True, None),
                        ("TRAILING", "trail-1", None, True, "0.5"),
                    ],
                ),
                (
                    "COIN_M:BTCUSD_PERP",
                    "PENDING",
                    "2",
                    "41000.00",
                    "EXCHANGE_POSITION",
                    None,
                    [
                        ("STOP", "coin-stop-1", "81400.0", True, None),
                        ("TAKE_PROFIT", "coin-tp-1", "83000.0", False, None),
                    ],
                ),
            ],
        ),
        (
            "BYBIT",
            0,
            1,
            [
                (
                    "BYBIT_LINEAR:BTCUSDT",
                    "MISSING",
                    "0.002",
                    "41000.00",
                    "EXCHANGE_POSITION",
                    "no stop read",
                    [("TAKE_PROFIT", "by-tp-1", "83000.0", True, None)],
                )
            ],
        ),
        (
            "OKX",
            0,
            1,
            [
                (
                    "OKX_SWAP:BTC-USDT-SWAP",
                    "UNKNOWN",
                    "-100",
                    None,
                    None,
                    "protection read failed",
                    [("STOP", "okx-stop-1", "81500.0", False, None)],
                )
            ],
        ),
        (
            "KRAKEN",
            1,
            0,
            [
                (
                    "KRAKEN_PF:PF_XBTUSD",
                    "VERIFIED",
                    "0.5",
                    "40000",
                    "COMPUTED_ESTIMATE",
                    None,
                    [("STOP", "kr-stop-1", "81000", True, None)],
                )
            ],
        ),
    ],
    "outages": [
        (
            "PROCESS_RESTART",
            1_799_913_600_000,
            1_799_913_615_000,
            15_000,
            1_799_913_617_000,
            1_799_913_619_000,
            True,
        ),
        ("PROCESS_RESTART", 1_799_996_400_000, 1_799_996_420_000, 20_000, None, None, None),
        (
            "HOST_REBOOT",
            1_800_000_000_000,
            1_800_000_120_000,
            120_000,
            1_800_000_125_000,
            1_800_000_128_000,
            True,
        ),
    ],
    "components": [
        ("RECORDER", "OK", (2_000, "FRESH"), None),
        ("ARCHIVE", "OK", (7_200_000, "STALE"), None),
        ("BRAINS", "FAILED", (30_000, "FRESH"), "no brain answered"),
        ("DISK", "OK", (10_000, "FRESH"), None),
        ("CLOCK", "OK", (1_000, "FRESH"), None),
        ("DRILLS", "UNKNOWN", None, "no drill recorded yet"),
    ],
}


def test_the_page_golden_from_a_fixture_outage() -> None:
    page = _page(_ORIGINAL)
    assert _facts(page) == GOLDEN
    assert page.fixed_text is GUARD_FIXED_TEXT_AR
    assert page.router_down is TABLE
    assert TABLE.unprotected_count == 3
    assert group_by_venue(TABLE) == page.venue_groups


def test_the_vocabularies_are_closed_and_pinned() -> None:
    assert CORE_SERVICE_STATES == ("STARTING", "RUNNING", "STOPPING")
    annotation = CoreHealth.model_fields["service_state"].annotation
    assert getattr(annotation, "__args__", None) == CORE_SERVICE_STATES
    assert "DEGRADED" not in CORE_SERVICE_STATES
    assert sorted(PING_CORE_STATES) == ["RUNNING"]
    assert EXTERNAL_HEARTBEAT_INTERVAL_MS == 60_000
    assert [member.value for member in GuardComponent] == [
        "RECORDER",
        "ARCHIVE",
        "BRAINS",
        "DISK",
        "CLOCK",
        "DRILLS",
    ]
    assert [member.value for member in ComponentState] == ["OK", "FAILED", "UNKNOWN"]


def test_guard_page_imports_only_the_l0_vocabulary() -> None:
    tree = ast.parse(_SOURCE.read_text(encoding="utf-8"), filename=str(_SOURCE))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    assert imported == {
        "dataclasses",
        "enum",
        "typing",
        "trader_domain.guard_view",
        "trader_domain.health_wire",
        "trader_domain.outage_model",
        "trader_domain.portal_view",
        "trader_domain.risk_intent",
        "trader_domain.venues",
    }
    assert not any(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open"
        for node in ast.walk(tree)
    )


# ---------------------------------------------------------------------------------------------
# the fixed text
# ---------------------------------------------------------------------------------------------


def _check_fixed_text(ns: Namespace) -> list[str]:
    """The constant is the plan's text, byte for byte."""
    data = ns["GUARD_FIXED_TEXT_AR"].encode("utf-8")
    faults: list[str] = []
    if data != _PLAN_FIXED_TEXT.encode("utf-8"):
        faults.append("the bytes differ from the plan text")
    if len(data) != _PLAN_FIXED_TEXT_BYTES:
        faults.append(f"{len(data)} bytes")
    if hashlib.sha256(data).hexdigest() != _PLAN_FIXED_TEXT_SHA256:
        faults.append("the sha256 differs")
    return faults


def test_the_fixed_text_is_the_plan_text_byte_for_byte() -> None:
    assert _check_fixed_text(_ORIGINAL) == []
    # The source file holds it as ONE constant (adjacent literals are one AST constant).
    tree = ast.parse(_SOURCE.read_text(encoding="utf-8"), filename=str(_SOURCE))
    literals = [
        node.value.value
        for node in tree.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == "GUARD_FIXED_TEXT_AR"
        and isinstance(node.value, ast.Constant)
    ]
    assert literals == [GUARD_FIXED_TEXT_AR]


@pytest.mark.parametrize(
    ("old", "new", "faults"),
    [
        (
            # the last literal piece, "... the safety", with a period added
            '"\u0639\u0644\u0649 \u0627\u0644\u0633\u0644\u0627\u0645\u0629"',
            '"\u0639\u0644\u0649 \u0627\u0644\u0633\u0644\u0627\u0645\u0629."',
            ["the bytes differ from the plan text", "293 bytes", "the sha256 differs"],
        ),
        (
            # the space at the end of the first literal piece dropped
            '\u0623\u0648\u0627\u0645\u0631 "',
            '\u0623\u0648\u0627\u0645\u0631"',
            ["the bytes differ from the plan text", "291 bytes", "the sha256 differs"],
        ),
        (
            # the Arabic comma replaced by an ASCII comma
            "\u062a\u0639\u0645\u0644\u060c",
            "\u062a\u0639\u0645\u0644,",
            ["the bytes differ from the plan text", "291 bytes", "the sha256 differs"],
        ),
    ],
    ids=["period-added", "piece-space-dropped", "ascii-comma"],
)
def test_fixed_text_control_is_red_for_each_mutant(old: str, new: str, faults: list[str]) -> None:
    assert _check_fixed_text(_mutant(old, new)) == faults


# ---------------------------------------------------------------------------------------------
# the header
# ---------------------------------------------------------------------------------------------

_HEADER_CASES: Final[tuple[tuple[str, dict[str, Any], bool], ...]] = (
    ("RUNNING with its heartbeat age", {}, False),
    ("STARTING", {"core_state": "STARTING"}, False),
    ("STOPPING", {"core_state": "STOPPING"}, False),
    ("an unknown core keeps its last heartbeat age", {"core_state": None}, False),
    (
        "nothing known",
        {
            "core_state": None,
            "heartbeat": None,
            "live_on": None,
            "live_reason": "not read",
            "last_restart": None,
        },
        False,
    ),
    ("LIVE on", {"live_on": True, "live_reason": None}, False),
    ("DEGRADED is not a core state", {"core_state": "DEGRADED"}, True),
    ("lower-case running", {"core_state": "running"}, True),
    ("RUNNING without its heartbeat age", {"heartbeat": None}, True),
    ("a heartbeat as milliseconds", {"heartbeat": 4_000}, True),
    ("LIVE on with a reason", {"live_on": True, "live_reason": "authorized"}, True),
    ("LIVE off without a reason", {"live_reason": None}, True),
    ("LIVE unknown without a reason", {"live_on": None, "live_reason": None}, True),
    ("LIVE off with a blank reason", {"live_reason": " "}, True),
    ("LIVE as text", {"live_on": "ON"}, True),
    ("a restart class as text", {"last_restart": "HOST_REBOOT"}, True),
)


def _check_header(ns: Namespace) -> list[str]:
    """Core state from CoreHealth's vocabulary with its age; LIVE with its reason; boot class."""
    faults: list[str] = []
    for label, overrides, expected in _HEADER_CASES:

        def build(overrides: dict[str, Any] = overrides) -> object:
            return _header(ns, **overrides)

        refused = _refused(build)
        if refused is not expected:
            faults.append(f"{label}: refused={refused}")
    return faults


def test_the_header_states_its_facts_with_their_ages_and_reasons() -> None:
    assert _check_header(_ORIGINAL) == []
    unknown = _header(_ORIGINAL, core_state=None, last_restart=None)
    assert (unknown.core_state, unknown.last_restart) == (None, None)
    assert unknown.heartbeat is HEARTBEAT


@pytest.mark.parametrize(
    ("old", "new", "faults"),
    [
        (
            "if type(value) is not str or value not in CORE_SERVICE_STATES:",
            "if type(value) is not str:",
            [
                "DEGRADED is not a core state: refused=False",
                "lower-case running: refused=False",
            ],
        ),
        (
            "if state is not None and self.heartbeat is None:",
            "if False:",
            ["RUNNING without its heartbeat age: refused=False"],
        ),
        (
            'raise ValueError("LIVE on carries no reason")',
            "pass",
            ["LIVE on with a reason: refused=False"],
        ),
        (
            '_text(self.live_reason, "live_reason")',
            "pass",
            [
                "LIVE off without a reason: refused=False",
                "LIVE unknown without a reason: refused=False",
                "LIVE off with a blank reason: refused=False",
            ],
        ),
    ],
    ids=["degraded-accepted", "state-without-age", "live-on-reason", "live-off-no-reason"],
)
def test_header_control_is_red_for_each_mutant(old: str, new: str, faults: list[str]) -> None:
    assert _check_header(_mutant(old, new)) == faults


# ---------------------------------------------------------------------------------------------
# the router-down table per venue
# ---------------------------------------------------------------------------------------------


def _check_venue_groups(ns: Namespace) -> list[str]:
    """One group per venue (both Binance segments are one account), in VenueId order."""
    faults: list[str] = []
    groups = ns["group_by_venue"](TABLE)
    layout = [(group.venue.value, [row.instrument.text for row in group.rows]) for group in groups]
    expected = [
        ("BINANCE", ["USD_M:BTCUSDT", "COIN_M:BTCUSD_PERP"]),
        ("BYBIT", ["BYBIT_LINEAR:BTCUSDT"]),
        ("OKX", ["OKX_SWAP:BTC-USDT-SWAP"]),
        ("KRAKEN", ["KRAKEN_PF:PF_XBTUSD"]),
    ]
    if layout != expected:
        faults.append(f"groups {layout}")
    if ns["group_by_venue"](_view()) != ():
        faults.append("a flat view has groups")
    group = ns["VenueGroup"]
    venue = BTC.venue
    cases: tuple[tuple[str, tuple[ProtectionView, ...], bool], ...] = (
        ("both Binance segments", (BTC_ROW, COIN_ROW), False),
        ("one instrument twice in a group", (BTC_ROW, BTC_ROW), True),
        ("an OKX row in the Binance group", (BTC_ROW, OKX_ROW), True),
        ("an empty group", (), True),
    )
    for label, rows, expected_refused in cases:

        def build(rows: tuple[ProtectionView, ...] = rows) -> object:
            return group(venue, rows)

        refused = _refused(build)
        if refused is not expected_refused:
            faults.append(f"{label}: refused={refused}")
    return faults


def test_the_router_down_table_is_grouped_per_venue() -> None:
    assert _check_venue_groups(_ORIGINAL) == []
    binance = group_by_venue(TABLE)[0]
    assert (binance.verified_count, binance.unprotected_count) == (1, 1)
    with pytest.raises(TypeError, match="one RouterDownView"):
        group_by_venue(TABLE.rows)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="duplicate instrument"):
        RouterDownView((BTC_ROW, BTC_ROW), READ_MS, "fixture-v1")


@pytest.mark.parametrize(
    ("old", "new", "faults"),
    [
        (
            "for venue in VenueId:",
            "for venue in sorted(VenueId):",
            [
                (
                    "groups [('BINANCE', ['USD_M:BTCUSDT', 'COIN_M:BTCUSD_PERP']), "
                    "('BYBIT', ['BYBIT_LINEAR:BTCUSDT']), ('KRAKEN', ['KRAKEN_PF:PF_XBTUSD']), "
                    "('OKX', ['OKX_SWAP:BTC-USDT-SWAP'])]"
                )
            ],
        ),
        (
            "if len(set(instruments)) != len(instruments):",
            "if False:",
            ["one instrument twice in a group: refused=False"],
        ),
        (
            "if any(row.venue is not self.venue for row in self.rows):",
            "if False:",
            ["an OKX row in the Binance group: refused=False"],
        ),
        ("if not self.rows:", "if False:", ["an empty group: refused=False"]),
    ],
    ids=["venue-order", "duplicate-instrument", "foreign-venue", "empty-group"],
)
def test_venue_group_control_is_red_for_each_mutant(old: str, new: str, faults: list[str]) -> None:
    assert _check_venue_groups(_mutant(old, new)) == faults


# ---------------------------------------------------------------------------------------------
# the outage history
# ---------------------------------------------------------------------------------------------


def _check_outage_rows(ns: Namespace) -> list[str]:
    """Class, window, duration, S7 and S11 times, and LIVE protection, each with its UNKNOWN."""
    row = ns["OutageRow"]
    faults: list[str] = []
    latest = row(LATEST_OUTAGE)
    columns = (latest.boot_class, latest.start_ms, latest.end_ms, latest.duration_ms)
    if columns != (BootClass.HOST_REBOOT, ALIVE_MS, START_MS, 120_000):
        faults.append(f"latest columns {columns}")
    if (latest.protected_ms, latest.recovered_ms) != (PROTECTED_MS, RECOVERED_MS):
        faults.append("latest S7/S11 times")
    live_pending = OutageRecord(
        boot_class=BootClass.PROCESS_RESTART,
        window=OutageWindow(start_ms=ALIVE_MS, end_ms=START_MS),
        positions_after=(_position(Evidence.PENDING),),
    )
    paper_pending = OutageRecord(
        boot_class=BootClass.PROCESS_RESTART,
        window=OutageWindow(start_ms=ALIVE_MS, end_ms=START_MS),
        positions_after=(_position(Evidence.PENDING, book=RiskBook.PAPER),),
    )
    cases: tuple[tuple[str, OutageRecord, bool | None], ...] = (
        ("the latest outage", LATEST_OUTAGE, True),
        ("a flat recovery", OLD_OUTAGE, True),
        ("unread after-positions", UNREAD_OUTAGE, None),
        ("a LIVE position not verified", live_pending, False),
        ("only a PAPER position not verified", paper_pending, True),
    )
    for label, record, expected in cases:
        protected = row(record).live_protected
        if protected is not expected:
            faults.append(f"{label}: live_protected={protected}")
    if (row(UNREAD_OUTAGE).protected_ms, row(UNREAD_OUTAGE).recovered_ms) != (None, None):
        faults.append("unread S7/S11 times are not UNKNOWN")
    if not _refused(lambda: row(LATEST_OUTAGE.window)):
        faults.append("a row from a window alone")
    return faults


def test_outage_history_rows_come_from_their_records() -> None:
    assert _check_outage_rows(_ORIGINAL) == []
    assert OutageRow(LATEST_OUTAGE).record is LATEST_OUTAGE


@pytest.mark.parametrize(
    ("old", "new", "faults"),
    [
        (
            "if self.record.positions_after is None:",
            "if False:",
            ["unread after-positions: live_protected=False"],
        ),
        (
            "return self.record.protected_in(RiskBook.LIVE)",
            "return self.record.all_protected",
            [
                "the latest outage: live_protected=False",
                "only a PAPER position not verified: live_protected=False",
            ],
        ),
        (
            "return self.record.window.duration_ms",
            "return self.record.window.end_ms - self.record.window.start_ms + 1",
            [
                (
                    "latest columns (<BootClass.HOST_REBOOT: 'HOST_REBOOT'>, "
                    "1800000000000, 1800000120000, 120001)"
                )
            ],
        ),
    ],
    ids=["unknown-as-unprotected", "paper-decides", "duration-off-by-one"],
)
def test_outage_row_control_is_red_for_each_mutant(old: str, new: str, faults: list[str]) -> None:
    assert _check_outage_rows(_mutant(old, new)) == faults


# ---------------------------------------------------------------------------------------------
# the components
# ---------------------------------------------------------------------------------------------

_AGE: Final = AgeState.of(NOW_MS - 1_000, NOW_MS, 60_000)
_COMPONENT_CASES: Final[tuple[tuple[str, str, AgeState | None, str | None, bool], ...]] = (
    ("OK with its age", "OK", _AGE, None, False),
    ("FAILED with its age and reason", "FAILED", _AGE, "disk below 10 GiB", False),
    ("UNKNOWN never observed", "UNKNOWN", None, "never read", False),
    ("UNKNOWN with the age of its last attempt", "UNKNOWN", _AGE, "read failed", False),
    ("OK without its age", "OK", None, None, True),
    ("FAILED without its age", "FAILED", None, "disk below 10 GiB", True),
    ("OK with a reason", "OK", _AGE, "fine", True),
    ("FAILED without a reason", "FAILED", _AGE, None, True),
    ("UNKNOWN without a reason", "UNKNOWN", None, None, True),
)


def _check_component_rows(ns: Namespace) -> list[str]:
    """An observed state carries its age; FAILED and UNKNOWN say why; OK says nothing more."""
    faults: list[str] = []
    for label, state, age, reason, expected in _COMPONENT_CASES:

        def build(
            state: str = state, age: AgeState | None = age, reason: str | None = reason
        ) -> object:
            return ns["ComponentRow"](
                component=ns["GuardComponent"].DISK,
                state=ns["ComponentState"](state),
                age=age,
                reason=reason,
            )

        refused = _refused(build)
        if refused is not expected:
            faults.append(f"{label}: refused={refused}")
    row, component, state_of = ns["ComponentRow"], ns["GuardComponent"], ns["ComponentState"]
    if not _refused(lambda: row(component="DISK", state=state_of.OK, age=_AGE)):
        faults.append("a component as text: refused=False")
    if not _refused(lambda: row(component=component.DISK, state="OK", age=_AGE)):
        faults.append("a state as text: refused=False")
    return faults


def test_component_rows_carry_state_age_and_reason() -> None:
    assert _check_component_rows(_ORIGINAL) == []


@pytest.mark.parametrize(
    ("old", "new", "faults"),
    [
        (
            "if self.state is not ComponentState.UNKNOWN and self.age is None:",
            "if False:",
            ["OK without its age: refused=False", "FAILED without its age: refused=False"],
        ),
        (
            'raise ValueError("an OK component carries no reason")',
            "pass",
            ["OK with a reason: refused=False"],
        ),
        (
            '_text(self.reason, "reason")',
            "pass",
            ["FAILED without a reason: refused=False", "UNKNOWN without a reason: refused=False"],
        ),
    ],
    ids=["observed-without-age", "ok-with-reason", "not-ok-without-reason"],
)
def test_component_row_control_is_red_for_each_mutant(
    old: str, new: str, faults: list[str]
) -> None:
    assert _check_component_rows(_mutant(old, new)) == faults


# ---------------------------------------------------------------------------------------------
# the page: every component once, every age at the page instant, every outage once
# ---------------------------------------------------------------------------------------------


def _page_cases(ns: Namespace) -> tuple[tuple[str, Callable[[], object], bool], ...]:
    twice = (*COMPONENTS[:5], COMPONENTS[0])
    swapped = (*COMPONENTS[:3], COMPONENTS[4], COMPONENTS[3], COMPONENTS[5])
    late_heartbeat = AgeState.of(NOW_MS - 4_000, NOW_MS - 1, 30_000)
    return (
        ("the fixture page", lambda: _page(ns), False),
        ("RECORDER twice", lambda: _page(ns, components=_components(ns, twice)), True),
        ("DISK and CLOCK swapped", lambda: _page(ns, components=_components(ns, swapped)), True),
        ("DRILLS missing", lambda: _page(ns, components=_components(ns, COMPONENTS[:5])), True),
        (
            "a heartbeat age taken at another instant",
            lambda: _page(ns, header=_header(ns, heartbeat=late_heartbeat)),
            True,
        ),
        (
            "a component age taken at another instant",
            lambda: _page(ns, components=_components(ns, at_ms=NOW_MS + 1)),
            True,
        ),
        ("an outage listed twice", lambda: _page(ns, outages=(*OUTAGES, LATEST_OUTAGE)), True),
        ("outages as a list", lambda: _page(ns, outages=list(OUTAGES)), True),
        ("no outage yet", lambda: _page(ns, outages=()), False),
        (
            "a router-down read later than the page shows as FUTURE",
            lambda: _page(ns, router_down=_view(as_of_ms=NOW_MS + 5)),
            False,
        ),
        ("a negative page instant", lambda: _page(ns, as_of_ms=-1), True),
    )


def _check_page(ns: Namespace) -> list[str]:
    faults: list[str] = []
    for label, build, expected in _page_cases(ns):
        refused = _refused(build)
        if refused is not expected:
            faults.append(f"{label}: refused={refused}")
    return faults


def test_the_page_lists_every_component_once_with_ages_at_its_instant() -> None:
    assert _check_page(_ORIGINAL) == []
    future = _page(_ORIGINAL, router_down=_view(as_of_ms=NOW_MS + 5))
    assert future.router_down.freshness(NOW_MS, 2_000).status.value == "FUTURE"


@pytest.mark.parametrize(
    ("old", "new", "faults"),
    [
        (
            "if tuple(row.component for row in self.components) != tuple(GuardComponent):",
            "if len(self.components) != len(GuardComponent):",
            ["RECORDER twice: refused=False", "DISK and CLOCK swapped: refused=False"],
        ),
        (
            "if age is not None and age.as_of_ms + age.age_ms != self.as_of_ms:",
            "if False:",
            [
                "a heartbeat age taken at another instant: refused=False",
                "a component age taken at another instant: refused=False",
            ],
        ),
        (
            "if len(set(windows)) != len(windows):",
            "if False:",
            ["an outage listed twice: refused=False"],
        ),
    ],
    ids=["component-set", "age-instant", "outage-twice"],
)
def test_page_control_is_red_for_each_mutant(old: str, new: str, faults: list[str]) -> None:
    assert _check_page(_mutant(old, new)) == faults


# ---------------------------------------------------------------------------------------------
# the external heartbeat (Q9)
# ---------------------------------------------------------------------------------------------

VERIFIED_VIEW = _view(BTC_ROW, KRAKEN_ROW)
# (label, service state, S11 RUNNING-or-DEGRADED flag, router-down view, last ping,
#  expected: True/False due, None refused). The flag column is ``object`` so a non-bool can be
# shown refused.
type PingCase = tuple[str, str | None, object, RouterDownView | None, int | None, bool | None]
_PING_CASES: Final[tuple[PingCase, ...]] = (
    ("first ping while running and verified", "RUNNING", True, VERIFIED_VIEW, None, True),
    ("60 000 ms after the last ping", "RUNNING", True, VERIFIED_VIEW, NOW_MS - 60_000, True),
    ("59 999 ms after the last ping", "RUNNING", True, VERIFIED_VIEW, NOW_MS - 59_999, False),
    ("a ping at this same instant", "RUNNING", True, VERIFIED_VIEW, NOW_MS, False),
    ("a PENDING position", "RUNNING", True, _view(BTC_ROW, COIN_ROW), None, False),
    ("a MISSING position", "RUNNING", True, _view(BYBIT_ROW), None, False),
    ("an UNKNOWN position", "RUNNING", True, _view(OKX_ROW), None, False),
    ("flat (a known empty set)", "RUNNING", True, _view(), None, True),
    ("unread positions", "RUNNING", True, None, None, False),
    ("STARTING", "STARTING", True, VERIFIED_VIEW, None, False),
    ("STOPPING", "STOPPING", True, VERIFIED_VIEW, None, False),
    ("core unknown", None, True, VERIFIED_VIEW, None, False),
    ("S11 HALTED or WAITING", "RUNNING", False, VERIFIED_VIEW, None, False),
    ("S11 not read", "RUNNING", None, VERIFIED_VIEW, None, False),
    ("an int S11 flag", "RUNNING", 1, VERIFIED_VIEW, None, None),
    ("DEGRADED is not a core state", "DEGRADED", True, VERIFIED_VIEW, None, None),
    ("lower-case running", "running", True, VERIFIED_VIEW, None, None),
    ("a ping 1 ms in the future", "RUNNING", True, VERIFIED_VIEW, NOW_MS + 1, None),
    ("a ping in the future while STOPPING", "STOPPING", True, VERIFIED_VIEW, NOW_MS + 1, None),
    ("a ping in the future while S11 HALTED", "RUNNING", False, VERIFIED_VIEW, NOW_MS + 1, None),
    (
        "a protection read 1 ms in the future",
        "RUNNING",
        True,
        _view(as_of_ms=NOW_MS + 1),
        None,
        None,
    ),
)


def _check_ping(ns: Namespace) -> list[str]:
    """Due only while RUNNING, S11 allows it, every position is VERIFIED and 60 s have passed."""
    decide = ns["external_heartbeat_due"]
    faults: list[str] = []
    for label, core_state, s11_flag, view, last_ping_ms, expected in _PING_CASES:
        outcome: bool | None
        try:
            outcome = decide(
                core_state=core_state,
                s11_running_or_degraded=s11_flag,
                router_down=view,
                last_ping_ms=last_ping_ms,
                now_ms=NOW_MS,
            )
        except (TypeError, ValueError):
            outcome = None
        if outcome is not expected:
            shown = "refused" if outcome is None else f"due={outcome}"
            faults.append(f"{label}: {shown}")
    return faults


def test_the_external_heartbeat_is_due_only_while_everything_is_verified() -> None:
    assert _check_ping(_ORIGINAL) == []


def test_ping_inputs_are_typed() -> None:
    decide = _ORIGINAL["external_heartbeat_due"]
    valid: dict[str, object] = {
        "core_state": "RUNNING",
        "s11_running_or_degraded": True,
        "router_down": VERIFIED_VIEW,
        "last_ping_ms": None,
        "now_ms": NOW_MS,
    }
    assert decide(**valid) is True
    with pytest.raises(TypeError, match="RouterDownView or None"):
        decide(**(valid | {"router_down": TABLE.rows}))
    with pytest.raises(TypeError, match="s11_running_or_degraded must be a native bool or None"):
        decide(**(valid | {"s11_running_or_degraded": "RUNNING"}))
    with pytest.raises(ValueError, match="now_ms must be a non-negative integer"):
        decide(**(valid | {"now_ms": 1.0}))
    with pytest.raises(ValueError, match="last_ping_ms must be a non-negative integer"):
        decide(**(valid | {"last_ping_ms": -1}))
    with pytest.raises(TypeError, match="s11_running_or_degraded"):
        decide(**{key: value for key, value in valid.items() if key != "s11_running_or_degraded"})


@pytest.mark.parametrize(
    ("old", "new", "faults"),
    [
        (
            "row.state is ProtectionState.VERIFIED for row in view.rows",
            (
                "row.state not in (ProtectionState.MISSING, ProtectionState.UNKNOWN) "
                "for row in view.rows"
            ),
            ["a PENDING position: due=True"],
        ),
        (
            "now - last >= EXTERNAL_HEARTBEAT_INTERVAL_MS",
            "now - last > EXTERNAL_HEARTBEAT_INTERVAL_MS",
            ["60 000 ms after the last ping: due=False"],
        ),
        (
            "EXTERNAL_HEARTBEAT_INTERVAL_MS: Final = 60_000",
            "EXTERNAL_HEARTBEAT_INTERVAL_MS: Final = 59_999",
            ["59 999 ms after the last ping: due=True"],
        ),
        (
            'raise ValueError("the clock went backwards since the last ping")',
            "return False",
            [
                "a ping 1 ms in the future: due=False",
                "a ping in the future while STOPPING: due=False",
                "a ping in the future while S11 HALTED: due=False",
            ],
        ),
        (
            'raise ValueError("the clock went backwards since the protection read")',
            "return False",
            ["a protection read 1 ms in the future: due=False"],
        ),
        (
            "if state not in PING_CORE_STATES:",
            "if state is None:",
            ["STARTING: due=True", "STOPPING: due=True"],
        ),
        (
            "if s11_running_or_degraded is not True:",
            "if s11_running_or_degraded is False:",
            ["S11 not read: due=True"],
        ),
        (
            "if s11_running_or_degraded is not True:",
            "if False:",
            ["S11 HALTED or WAITING: due=True", "S11 not read: due=True"],
        ),
        (
            (
                "if s11_running_or_degraded is not None and "
                "type(s11_running_or_degraded) is not bool:"
            ),
            "if False:",
            ["an int S11 flag: due=False"],
        ),
        (
            "router_down is None or not _all_verified(router_down)",
            "router_down is not None and not _all_verified(router_down)",
            ["unread positions: due=True"],
        ),
        (
            "return all(",
            "return bool(view.rows) and all(",
            ["flat (a known empty set): due=False"],
        ),
        (
            "if type(value) is not str or value not in CORE_SERVICE_STATES:",
            "if type(value) is not str:",
            ["DEGRADED is not a core state: due=False", "lower-case running: due=False"],
        ),
    ],
    ids=[
        "ping-ignores-pending",
        "60s-boundary",
        "interval-59999",
        "clock-back-ping",
        "clock-back-read",
        "any-known-state",
        "s11-unread-qualifies",
        "s11-halted-pings",
        "s11-flag-untyped",
        "unread-as-flat",
        "flat-never-pings",
        "degraded-accepted",
    ],
)
def test_ping_control_is_red_for_each_mutant(old: str, new: str, faults: list[str]) -> None:
    assert _check_ping(_mutant(old, new)) == faults
