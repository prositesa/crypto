"""``risk limits`` (Phase 4 plan R12 part 1): what it prints, the --limits file, the exit codes.

Owner document: the Phase 4 plan of 2026-10-15 (.cache/p4-design/PLAN.md, task R12 and
    AMENDMENT 8 section 6 R12), master-prompt M77.

Every run here is offline: the wiring is a fake that hands in the registry's ``risk.limits.*``
values (plus one aggregate key outside the limit set) and core's offline ceiling copy. Nothing
reads a key, a Vault, a network, a store or the host clock. The goldens are byte-exact: a change
of a default, a ceiling of the offline copy or the layout shows here first.
"""

import ast
import asyncio
import hashlib
import io
import json
import subprocess
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path
from types import FrameType, MappingProxyType
from typing import Any, Final, Literal, cast

import pytest

from tests.unit.risk.support import make_verdict, verdict_fields
from tests.unit.risk.test_paper_config_source import _risk_selection
from trader.admin.ctl import app, market, risk, risk_render
from trader.admin.ctl.exit_codes import (
    EXIT_CHECK_FAILED,
    EXIT_NOT_RUN,
    EXIT_OK,
    EXIT_UNVERIFIED,
    EXIT_USAGE,
    UNVERIFIABLE_CODES,
    exit_code_for_verdict,
)
from trader.admin.ctl.risk import CeilingCopy, offline_ceiling_copy, registry_limit_values
from trader.config.keys import default_registry
from trader.risk import inputs as risk_inputs
from trader.risk import paper_guard
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import MarginType
from trader_domain.guard_wire import (
    B3Steps,
    CeilingKey,
    CeilingView,
    GlobalSteps,
    MarginMode,
    StepsPending,
    VenueSteps,
)
from trader_domain.risk_ceilings import PaperSteps
from trader_domain.risk_codes import CodeDomain, CodeKind, RiskCode, catalogue_order, code_kind
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_limits import (
    LIMIT_KEYS,
    LIMIT_PREFIX,
    LimitSetStatus,
    RiskLimitSet,
    looser_keys,
)
from trader_domain.risk_ports import GuardUnavailable
from trader_domain.risk_records import content_hash
from trader_domain.risk_verdict import RiskVerdict, VerdictDecision
from trader_domain.venues import VenueId

ROOT: Final = Path(__file__).resolve().parents[3]
EXAMPLE: Final = ROOT / "tests" / "integration" / "risk" / "data" / "limits_user_example.json"
ENTRY: Final = Path(risk.__file__).resolve().with_name("entry.py")
"""The entry module next to the imported ``risk`` (read as text: it is not imported here)."""
OUTSIDE_KEY: Final = LIMIT_PREFIX + "agg.one_venue_per_underlying"
CANARY: Final = "CANARYc0ffee5a1t"
"""A value text that a refusal must never echo (it appears in no legitimate output)."""
DEFAULT_HASH: Final = "b389a7b9c45a2c3108c2a80edce9585d1b30f8320709da47f1172238ad03e459"
CEILING_HASH: Final = "fc0a4316b45684ce966de7cd7b01f6cd8316c9e5f6062f8ce04f7ff9839a5cca"
STEPS_HASH: Final = "9cb4cb7b53923bb95cc8185b0fee01c928683b919e05233b6e691b848fe40b6e"
JSON_SHA256: Final = "77a555c38fb01187aa3a7cf5e9627105c959ac4953e8be5766159a055a86e66f"
SUBPROCESS_TIMEOUT_S: Final = 120
_DEFAULT: Final = LimitSetStatus.REGISTRY_DEFAULT


# ---------------------------------------------------------------------------------------------
# A console, a wiring and a runner
# ---------------------------------------------------------------------------------------------


@dataclass
class Sink:
    """One output stream that keeps its lines."""

    lines: list[str] = field(default_factory=list)

    def line(self, text: str = "") -> None:
        self.lines.append(text)


@dataclass(frozen=True)
class Console:
    """The two streams a ``risk`` handler writes to (``risk.RiskConsole``)."""

    out: Sink = field(default_factory=Sink)
    err: Sink = field(default_factory=Sink)


def limit_values() -> dict[str, object]:
    """The registry's value of every key of the limit set, plus one aggregate key outside it."""
    registry = registry_limit_values(default_registry())
    values: dict[str, object] = {key: registry[key] for key in LIMIT_KEYS}
    values[OUTSIDE_KEY] = True
    return values


@dataclass
class FakeLimitsWiring:
    """The world of ``risk limits``: the values in force and the ceiling copy (or a refusal)."""

    values: Mapping[str, object] = field(default_factory=limit_values)
    answer: object = None
    """What ``ceiling_copy`` hands back; None means the offline copy of the limit set given (a
    copy given here stands for his mirror: it holds its own numbers, whatever set is in force)."""
    unavailable: bool = False
    events: list[str] = field(default_factory=list)
    given: list[RiskLimitSet] = field(default_factory=list)

    def limit_values(self) -> Mapping[str, object]:
        self.events.append("limit_values")
        return self.values

    def ceiling_copy(self, offline: RiskLimitSet) -> CeilingCopy:
        self.events.append("ceiling_copy")
        self.given.append(offline)
        if self.unavailable:
            raise GuardUnavailable("no view of the ceilings")
        if self.answer is None:
            return offline_ceiling_copy(offline)
        return cast("CeilingCopy", self.answer)


@dataclass(frozen=True)
class Result:
    code: int
    out: str
    err: str

    @property
    def everything(self) -> str:
        return self.out + self.err


def run(argv: Sequence[str], wiring: FakeLimitsWiring | None = None) -> Result:
    """``risk <argv>`` through the dispatcher, with the fake wiring unless one is given."""
    console = Console()
    code = app.run_risk(console, wiring or FakeLimitsWiring(), ["risk", *argv])
    return Result(code, _text(console.out.lines), _text(console.err.lines))


def _text(lines: list[str]) -> str:
    return "".join(f"{line}\n" for line in lines)


def write_limits(tmp_path: Path, document: object, name: str = "limits.json") -> str:
    path = tmp_path / name
    path.write_text(json.dumps(document), encoding="utf-8")
    return str(path)


def offline_view() -> CeilingCopy:
    return offline_ceiling_copy(RiskLimitSet.from_values(limit_values(), status=_DEFAULT))


def with_ceiling(key: CeilingKey, value: Decimal | MarginMode) -> CeilingCopy:
    """The offline copy with one ceiling changed (a stand-in for his own numbers)."""
    copy = offline_view()
    values = MappingProxyType({**copy.ceilings.values, key: value})
    return replace(copy, ceilings=replace(copy.ceilings, values=values))


def with_liquidity(**changes: object) -> CeilingCopy:
    """The offline copy with some of his liquidity numbers changed."""
    copy = offline_view()
    liquidity = replace(copy.ceilings.liquidity, **cast("dict[str, Any]", changes))
    return replace(copy, ceilings=replace(copy.ceilings, liquidity=liquidity))


def mirror() -> FakeLimitsWiring:
    """A wiring whose copy holds its own numbers (the registry's, as his mirror would hold them):
    unlike the offline copy, it does not repeat the liquidity numbers of the set in force."""
    return FakeLimitsWiring(answer=offline_view())


# ---------------------------------------------------------------------------------------------
# The golden renders
# ---------------------------------------------------------------------------------------------

GOLDEN_TEXT: Final = """\
RISK LIMITS (no key, nothing sent, nothing stored)
valid for SIMULATION and PAPER only
label: proposed default, not financial advice, to be calibrated
status: REGISTRY_DEFAULT
limit set sha256: b389a7b9c45a2c3108c2a80edce9585d1b30f8320709da47f1172238ad03e459

M77 BLOCK (what the LIVE TRADING CONFIRMATION shows)
  risk per trade              0.005 (0.5%)
  maximum exposure            1.5 (150%) of equity, gross
  leverage                    5x
  daily loss limit            0.02 (2%)
  withdrawal permission       from exchange status (trader-ctl exchange status)

LIMITS (every risk.limits.* key; a fraction is also shown as a percent)
  risk.limits.max_risk_per_trade_fraction                 0.005 (0.5%)
  risk.limits.initial_risk_fraction                       0.0025 (0.25%)
  risk.limits.probe_risk_fraction                         0.001 (0.1%)
  risk.limits.kelly_fraction                              0.25 (25%)
  risk.limits.vol_multiplier_floor                        0.25
  risk.limits.max_position_notional_fraction              0.25 (25%)
  risk.limits.max_underlying_notional_fraction            0.25 (25%)
  risk.limits.max_gross_exposure_fraction                 1.5 (150%)
  risk.limits.max_net_exposure_fraction                   1.0 (100%)
  risk.limits.max_coin_collateral_fraction                1.0 (100%)
  risk.limits.max_open_risk_fraction                      0.015 (1.5%)
  risk.limits.max_cluster_risk_fraction                   0.010 (1%)
  risk.limits.max_sector_risk_fraction                    0.0075 (0.75%)
  risk.limits.allowed_families                            CRYPTO_PERPETUAL, QUARTERLY_DELIVERY,
                                                          TRADIFI_PERPETUAL, COIN_M_PERPETUAL,
                                                          COIN_M_DELIVERY
  risk.limits.max_open_positions                          6
  risk.limits.max_portfolio_cvar_fraction                 0.04 (4%)
  risk.limits.max_stress_loss_fraction                    0.12 (12%)
  risk.limits.max_position_stress_fraction                0.03 (3%)
  risk.limits.max_margin_fraction                         0.60 (60%)
  risk.limits.max_leverage                                5
  risk.limits.min_liq_buffer_ratio                        3.0
  risk.limits.min_liq_sigma_multiple                      4.0
  risk.limits.min_liq_distance_fraction                   0.08 (8%)
  risk.limits.allowed_margin_types                        ISOLATED
  risk.limits.daily_loss_fraction                         0.02 (2%)
  risk.limits.max_drawdown_fraction                       0.10 (10%)
  risk.limits.drawdown_breach_action                      FLATTEN
  risk.limits.loss_velocity_fraction                      0.015 (1.5%)
  risk.limits.loss_velocity_window_s                      3600
  risk.limits.max_consecutive_losses                      10
  risk.limits.data_outage_trip_s                          1800
  risk.limits.data_outage_trip_episodes                   6
  risk.limits.ai_invalid_trip_count                       5
  risk.limits.ai_malformed_trip_count                     3
  risk.limits.engine_fault_trip_count                     20
  risk.limits.min_time_to_delivery_s                      172800
  risk.limits.tradfi_closed_session_entries               false
  risk.limits.tradfi_pre_close_cutoff_s                   1800
  risk.limits.controlled_live_capital_fraction            0.10 (10%)
  risk.limits.min_quote_volume_24h                        5000000
  risk.limits.max_notional_share_of_volume_24h            0.001 (0.1%)
  risk.limits.max_notional_share_of_depth                 0.10 (10%)
  risk.limits.new_listing_cooldown_hours                  72
  risk.limits.family.crypto_perpetual.max_risk_fraction   0.015 (1.5%)
  risk.limits.family.crypto_perpetual.max_leverage        5
  risk.limits.family.crypto_perpetual.max_spread_bps      15
  risk.limits.family.quarterly_delivery.max_risk_fraction 0.005 (0.5%)
  risk.limits.family.quarterly_delivery.max_leverage      5
  risk.limits.family.quarterly_delivery.max_spread_bps    25
  risk.limits.family.tradifi_perpetual.max_risk_fraction  0.0075 (0.75%)
  risk.limits.family.tradifi_perpetual.max_leverage       3
  risk.limits.family.tradifi_perpetual.max_spread_bps     30
  risk.limits.family.coin_m_perpetual.max_risk_fraction   0.0075 (0.75%)
  risk.limits.family.coin_m_perpetual.max_leverage        3
  risk.limits.family.coin_m_perpetual.max_spread_bps      20
  risk.limits.family.coin_m_delivery.max_risk_fraction    0.005 (0.5%)
  risk.limits.family.coin_m_delivery.max_leverage         3
  risk.limits.family.coin_m_delivery.max_spread_bps       20

OUTSIDE THE LIMIT SET (the aggregate layer reads them; not in its sha256)
  risk.limits.agg.one_venue_per_underlying                true

CEILINGS AND STEPS
  enforced by the safe box; no ctl command writes a ceiling
  source                      offline ceiling copy (core's copy of his numbers; the safe-box mirror
                              replaces it once SI9's client exists)
  ceiling set sha256          fc0a4316b45684ce966de7cd7b01f6cd8316c9e5f6062f8ce04f7ff9839a5cca
  version                     1
  RISK_PER_TRADE              0.10 (10%)
  DAILY_LOSS                  0.20 (20%)
  DRAWDOWN_FLATTEN            0.25 (25%)
  DRAWDOWN_REST_S             86400
  TOTAL_LOSS                  0.40 (40%)
  LEVERAGE                    50
  LIQ_BUFFER_MULT             3
  FAST_DAILY_LOSS             0.10 (10%)
  OPEN_POSITIONS              10
  MARGIN_MODE                 ISOLATED
  min quote volume 24h        5000000
  max share of volume 24h     0.001 (0.1%)
  new listing cooldown hours  72
  max spread bps              CRYPTO_PERPETUAL 15, QUARTERLY_DELIVERY 25, TRADIFI_PERPETUAL 30,
                              COIN_M_PERPETUAL 20, COIN_M_DELIVERY 20
  max slippage bps            CRYPTO_PERPETUAL 15, QUARTERLY_DELIVERY 25, TRADIFI_PERPETUAL 30,
                              COIN_M_PERPETUAL 20, COIN_M_DELIVERY 20
  allowed families            CRYPTO_PERPETUAL, QUARTERLY_DELIVERY, TRADIFI_PERPETUAL,
                              COIN_M_PERPETUAL, COIN_M_DELIVERY
  gap budget                  on
  fee rate f_v                BINANCE 0.0006 (0.06%)
  slippage allowance          0.002 (0.2%)
  m_min                       0.005 (0.5%)
  band tolerance              5 bps and 2 ticks
  steps sha256                9cb4cb7b53923bb95cc8185b0fee01c928683b919e05233b6e691b848fe40b6e
  steps BINANCE               risk per trade 0.005 (0.5%), daily loss 0.10 (10%), drawdown 0.15
                              (15%)
  reset floor BINANCE         daily none, drawdown none
  B3 steps BINANCE            daily loss 0.10 (10%), drawdown 0.15 (15%)
  fast step (global)          0.02 (2%)
  limits above his ceilings   none
"""


def test_the_text_render_is_the_golden_and_exit_zero() -> None:
    wiring = FakeLimitsWiring()
    result = run(["limits"], wiring)
    assert result.code == EXIT_OK
    assert result.err == ""
    assert result.out == GOLDEN_TEXT
    assert wiring.events == ["limit_values", "ceiling_copy"]
    assert [limits.content_hash for limits in wiring.given] == [DEFAULT_HASH]


def test_the_golden_hashes_are_the_ones_the_objects_compute() -> None:
    defaults = RiskLimitSet.from_values(limit_values(), status=_DEFAULT)
    assert defaults.content_hash == DEFAULT_HASH
    copy = offline_ceiling_copy(defaults)
    assert copy.ceilings.sha256 == CEILING_HASH
    assert risk.steps_sha256(copy.steps) == STEPS_HASH


def test_the_production_wiring_prints_the_same_limit_set_and_ceilings() -> None:
    # The real wiring reads every risk.limits.* key of the registry: the limit set and the
    # ceilings are the golden's; only the list of aggregate keys outside the set may be longer.
    console = Console()
    assert app.run_risk(console, risk.OfflineLimitsWiring(), ["risk", "limits"]) == EXIT_OK
    produced, golden = console.out.lines, GOLDEN_TEXT.splitlines()
    cut = golden.index("OUTSIDE THE LIMIT SET (the aggregate layer reads them; not in its sha256)")
    tail = golden.index("CEILINGS AND STEPS") - 1
    assert produced[:cut] == golden[:cut]
    assert produced[produced.index(golden[tail + 1]) - 1 :] == golden[tail:]
    outside = produced[cut + 1 : produced.index(golden[tail + 1]) - 1]
    assert f"  {OUTSIDE_KEY}" in {line[: len(OUTSIDE_KEY) + 2] for line in outside}


def test_the_json_render_is_pinned_and_says_the_same() -> None:
    result = run(["limits", "--json"])
    assert result.code == EXIT_OK
    assert result.err == ""
    assert hashlib.sha256(result.out.encode("ascii")).hexdigest() == JSON_SHA256
    document = json.loads(result.out)
    assert list(document) == [
        "command",
        "validity",
        "label",
        "status",
        "limit_set_sha256",
        "from_file",
        "m77",
        "limits",
        "outside_limit_set",
        "ceilings",
        "steps",
        "ceiling_check",
    ]
    assert document["validity"] == "valid for SIMULATION and PAPER only"
    assert (document["status"], document["limit_set_sha256"]) == ("REGISTRY_DEFAULT", DEFAULT_HASH)
    assert document["from_file"] is False
    assert document["m77"] == {
        "risk_per_trade": {"value": "0.005", "percent": "0.5"},
        "max_exposure": {"value": "1.5", "percent": "150"},
        "leverage_cap": 5,
        "daily_loss": {"value": "0.02", "percent": "2"},
        "withdrawal_permission": "from exchange status",
    }
    assert [entry["key"] for entry in document["limits"]] == list(LIMIT_KEYS)
    assert document["limits"][0] == {
        "key": "risk.limits.max_risk_per_trade_fraction",
        "value": "0.005",
        "percent": "0.5",
    }
    assert {"key": "risk.limits.max_leverage", "value": 5, "percent": None} in document["limits"]
    assert document["outside_limit_set"] == [{"key": OUTSIDE_KEY, "value": True, "percent": None}]
    ceilings = document["ceilings"]
    assert ceilings["enforcement"] == "enforced by the safe box"
    assert ceilings["sha256"] == CEILING_HASH
    assert ceilings["values"]["LEVERAGE"] == {"value": "50", "percent": None}
    assert ceilings["values"]["RISK_PER_TRADE"] == {"value": "0.10", "percent": "10"}
    assert ceilings["f_v"] == {"BINANCE": {"value": "0.0006", "percent": "0.06"}}
    assert document["steps"]["sha256"] == STEPS_HASH
    assert document["steps"]["fast"] == {
        "fast": {"value": "0.02", "percent": "2"},
        "last_up_ns": None,
    }
    assert document["ceiling_check"] == {"checked": True, "note": None, "above_ceilings": []}


def test_every_key_is_shown_and_a_fraction_with_its_exact_percent() -> None:
    lines = run(["limits"]).out.splitlines()
    defaults = RiskLimitSet.from_values(limit_values(), status=_DEFAULT)
    for key, value in defaults.to_values().items():
        shown = next(line for line in lines if line.startswith(f"  {key} "))
        if key.endswith("_fraction") or "_share_" in key:
            assert shown.endswith(f" ({risk_render.percent_text(cast('Decimal', value))}%)"), key
        else:
            assert "%" not in shown, key


@pytest.mark.parametrize(
    ("value", "percent"),
    [
        ("0.005", "0.5"),
        ("0.0025", "0.25"),
        ("1.5", "150"),
        ("0.10", "10"),
        ("1", "100"),
        ("0", "0"),
        ("1E-7", "0.00001"),
        ("0.0006", "0.06"),
        ("0.010", "1"),
        ("0.0750", "7.5"),
    ],
)
def test_a_percent_is_the_fraction_moved_two_places_exactly(value: str, percent: str) -> None:
    assert risk_render.percent_text(Decimal(value)) == percent
    assert (
        risk_render.fraction_text(Decimal(value)) == f"{format(Decimal(value), 'f')} ({percent}%)"
    )


def test_a_value_that_is_not_a_finite_decimal_has_no_percent() -> None:
    assert risk_render.fraction_text(None) == "none"
    assert risk_render.fraction_text(3) == "3"
    assert risk_render.fraction_text(Decimal("NaN")) == "NaN"
    assert risk_render.is_fraction_key("risk.limits.max_notional_share_of_depth")
    assert risk_render.is_fraction_key("risk.limits.kelly_fraction")
    assert not risk_render.is_fraction_key("risk.limits.min_liq_buffer_ratio")


def test_the_report_names_the_m77_block_validity_and_the_safe_box() -> None:
    lines = run(["limits"]).out.splitlines()
    assert lines[1] == "valid for SIMULATION and PAPER only"
    block = lines[lines.index("M77 BLOCK (what the LIVE TRADING CONFIRMATION shows)") :][:6]
    assert [line[:30].strip() for line in block[1:]] == [
        "risk per trade",
        "maximum exposure",
        "leverage",
        "daily loss limit",
        "withdrawal permission",
    ]
    assert "from exchange status" in block[5]
    assert "  enforced by the safe box; no ctl command writes a ceiling" in lines


# ---------------------------------------------------------------------------------------------
# The --limits file
# ---------------------------------------------------------------------------------------------

EXAMPLE_VALUES: Final[Mapping[str, object]] = MappingProxyType(
    {
        "risk.limits.max_risk_per_trade_fraction": Decimal("0.004"),
        "risk.limits.daily_loss_fraction": Decimal("0.015"),
        "risk.limits.max_drawdown_fraction": Decimal("0.08"),
        "risk.limits.max_open_positions": 4,
        "risk.limits.max_leverage": 4,
        "risk.limits.family.crypto_perpetual.max_leverage": 4,
        "risk.limits.family.quarterly_delivery.max_leverage": 4,
        "risk.limits.allowed_margin_types": (MarginType.ISOLATED,),
        "risk.limits.tradfi_closed_session_entries": False,
    }
)
"""The example file's values in the registry's types (the file writes numbers as strings)."""


def test_the_example_file_is_a_user_set_that_only_tightens() -> None:
    result = run(["limits", "--limits", str(EXAMPLE)])
    assert result.code == EXIT_OK
    assert result.err == ""
    defaults = RiskLimitSet.from_values(limit_values(), status=_DEFAULT)
    expected = RiskLimitSet.from_values(
        {**limit_values(), **EXAMPLE_VALUES}, status=LimitSetStatus.USER_SET
    )
    assert looser_keys(expected, defaults) == ()
    assert expected.content_hash != DEFAULT_HASH
    lines = result.out.splitlines()
    assert lines[3:6] == [
        "status: USER_SET",
        f"limit set sha256: {expected.content_hash}",
        "limits file: your values over the registry defaults, checked, not stored",
    ]
    assert "  risk per trade              0.004 (0.4%)" in lines
    assert "  leverage                    4x" in lines
    assert "  daily loss limit            0.015 (1.5%)" in lines
    assert f"  {'risk.limits.max_open_positions':<55} 4" in lines
    assert lines[-1] == "  limits above his ceilings   none"
    assert json.loads(EXAMPLE.read_text(encoding="utf-8")).keys() == EXAMPLE_VALUES.keys()


def test_the_file_as_json_and_with_the_equals_form(tmp_path: Path) -> None:
    path = write_limits(tmp_path, {"risk.limits.max_open_positions": "5"})
    result = run(["limits", f"--limits={path}", "--json"])
    assert result.code == EXIT_OK
    document = json.loads(result.out)
    assert (document["status"], document["from_file"]) == ("USER_SET", True)
    assert {"key": "risk.limits.max_open_positions", "value": 5, "percent": None} in document[
        "limits"
    ]
    assert run(["limits", "--json", "--limits", path]).out == result.out


def test_an_empty_file_is_the_defaults_under_the_user_status(tmp_path: Path) -> None:
    result = run(["limits", "--limits", write_limits(tmp_path, {})])
    assert result.code == EXIT_OK
    assert "status: USER_SET" in result.out
    assert f"limit set sha256: {DEFAULT_HASH}" in result.out  # the hash names the numbers alone


def test_a_file_value_of_a_key_outside_the_set_is_shown(tmp_path: Path) -> None:
    path = write_limits(tmp_path, {OUTSIDE_KEY: False})
    result = run(["limits", "--limits", path])
    assert result.code == EXIT_OK, result.err
    assert f"  {OUTSIDE_KEY:<55} false" in result.out.splitlines()
    assert f"limit set sha256: {DEFAULT_HASH}" in result.out  # outside the set's hash
    document = json.loads(run(["limits", "--limits", path, "--json"]).out)
    assert document["outside_limit_set"] == [{"key": OUTSIDE_KEY, "value": False, "percent": None}]


def _refused(tmp_path: Path, document: object, wiring: FakeLimitsWiring | None = None) -> Result:
    result = run(["limits", "--limits", write_limits(tmp_path, document)], wiring)
    assert result.code == EXIT_USAGE
    assert result.out == ""
    assert result.err.startswith(
        "error: the --limits file is refused; nothing was stored and no value is shown\n"
    )
    return result


@pytest.mark.parametrize(
    ("document", "issue"),
    [
        ({"risk.limits.no_such_key": "1"}, "UNKNOWN_KEY risk.limits.no_such_key:"),
        ({"exec.intent.ttl_s": "5"}, "UNKNOWN_KEY exec.intent.ttl_s: only a risk.limits.* key"),
        (
            {"risk.limits.max_risk_per_trade_fraction": 0.004},
            (
                "WRONG_TYPE risk.limits.max_risk_per_trade_fraction: a number is written as a "
                'string such as "0.004"'
            ),
        ),
        (
            {"risk.limits.max_open_positions": 4},
            (
                "WRONG_TYPE risk.limits.max_open_positions: a number is written as a string such "
                'as "3"'
            ),
        ),
        ({"risk.limits.max_open_positions": "4.0"}, "WRONG_TYPE risk.limits.max_open_positions:"),
        ({"risk.limits.max_open_positions": "-1"}, "WRONG_TYPE risk.limits.max_open_positions:"),
        (
            {"risk.limits.max_open_positions": "\u0664"},
            "WRONG_TYPE risk.limits.max_open_positions:",
        ),
        (
            {"risk.limits.tradfi_closed_session_entries": "false"},
            "WRONG_TYPE risk.limits.tradfi_closed_session_entries:",
        ),
        (
            {"risk.limits.allowed_families": [1.5]},
            "WRONG_TYPE risk.limits.allowed_families: not the registry's form of this key",
        ),
        (
            {"risk.limits.max_risk_per_trade_fraction": "-0.1"},
            "risk.limits.max_risk_per_trade_fraction:",
        ),
        (
            {"risk.limits.initial_risk_fraction": "0.006"},
            "CONTRADICTION risk.limits.initial_risk_fraction: rule 1 of the hard limits",
        ),
    ],
)
def test_a_bad_key_type_or_rule_exits_two_and_names_the_key(
    tmp_path: Path, document: dict[str, object], issue: str
) -> None:
    result = _refused(tmp_path, document)
    assert issue in " ".join(result.err.split())


FIXED_CEILING_CASES: Final = (
    ({"risk.limits.max_open_positions": "12"}, "OPEN_POSITIONS"),
    ({"risk.limits.max_leverage": "60"}, "LEVERAGE"),
    ({"risk.limits.min_liq_buffer_ratio": "2.5"}, "LIQ_BUFFER_MULT"),
    ({"risk.limits.allowed_margin_types": ["ISOLATED", "CROSSED"]}, "MARGIN_MODE"),
)
"""Keys bounded by a ceiling the offline copy holds itself (one of its ten fixed ceilings)."""
LIQUIDITY_CASES: Final = (
    ({"risk.limits.min_quote_volume_24h": "1000"}, "liquidity.min_quote_volume_24h"),
    (
        {"risk.limits.max_notional_share_of_volume_24h": "0.002"},
        "liquidity.max_notional_share_of_volume_24h",
    ),
    ({"risk.limits.new_listing_cooldown_hours": "24"}, "liquidity.new_listing_cooldown_hours"),
    (
        {"risk.limits.family.crypto_perpetual.max_spread_bps": "40"},
        "liquidity.max_spread_bps.CRYPTO_PERPETUAL",
    ),
)
"""Keys bounded by his liquidity numbers: the offline copy repeats the set in force there, his
mirror holds its own."""


def _assert_class_violation(result: Result, key: str, ceiling: str) -> None:
    flat = " ".join(result.err.split())
    assert f"CLASS_VIOLATION {key}: looser than his {ceiling} ceiling" in flat
    assert "only the safe box changes a ceiling" in flat


@pytest.mark.parametrize(("document", "ceiling"), [*FIXED_CEILING_CASES, *LIQUIDITY_CASES])
def test_a_key_looser_than_his_mirror_ceiling_is_refused_and_named(
    tmp_path: Path, document: dict[str, object], ceiling: str
) -> None:
    wiring = mirror()
    result = _refused(tmp_path, document, wiring)
    (key,) = document
    _assert_class_violation(result, key, ceiling)
    assert [limits.status for limits in wiring.given] == [LimitSetStatus.USER_SET]


@pytest.mark.parametrize(("document", "ceiling"), FIXED_CEILING_CASES)
def test_offline_the_fixed_ceilings_bound_the_file(
    tmp_path: Path, document: dict[str, object], ceiling: str
) -> None:
    result = _refused(tmp_path, document)
    (key,) = document
    _assert_class_violation(result, key, ceiling)


def test_offline_the_copy_repeats_the_files_liquidity_numbers_as_paper_does(
    tmp_path: Path,
) -> None:
    # The PAPER virtual guard repeats the liquidity numbers, spreads and allowed families of the
    # configured set (paper_guard, pinned to offline_ceiling_copy below), so offline they bound
    # nothing: a file may set them as PAPER would accept them, and the copy shows the file's.
    document = {key: value for case, _ in LIQUIDITY_CASES for key, value in case.items()}
    wiring = FakeLimitsWiring()
    result = run(["limits", "--limits", write_limits(tmp_path, document)], wiring)
    assert result.code == EXIT_OK, result.err
    typed = {
        "risk.limits.min_quote_volume_24h": Decimal(1000),
        "risk.limits.max_notional_share_of_volume_24h": Decimal("0.002"),
        "risk.limits.new_listing_cooldown_hours": 24,
        "risk.limits.family.crypto_perpetual.max_spread_bps": Decimal(40),
    }
    user = RiskLimitSet.from_values({**limit_values(), **typed}, status=LimitSetStatus.USER_SET)
    assert [limits.content_hash for limits in wiring.given] == [user.content_hash]
    assert [limits.status for limits in wiring.given] == [LimitSetStatus.USER_SET]
    expected = offline_ceiling_copy(user).ceilings.sha256
    assert expected != CEILING_HASH
    lines = result.out.splitlines()
    assert f"  ceiling set sha256          {expected}" in lines
    assert "  min quote volume 24h        1000" in lines
    assert "  max share of volume 24h     0.002 (0.2%)" in lines
    assert "  new listing cooldown hours  24" in lines
    spreads = "CRYPTO_PERPETUAL 40, QUARTERLY_DELIVERY 25, TRADIFI_PERPETUAL 30,"
    assert f"  max spread bps              {spreads}" in lines
    assert lines[-1] == "  limits above his ceilings   none"


def test_a_value_at_his_ceiling_is_tighter_or_equal_and_accepted(tmp_path: Path) -> None:
    document = {
        "risk.limits.max_open_positions": "10",
        "risk.limits.min_liq_buffer_ratio": "3",
        "risk.limits.family.crypto_perpetual.max_spread_bps": "15",
    }
    assert run(["limits", "--limits", write_limits(tmp_path, document)]).code == EXIT_OK


def test_every_refused_key_is_named_at_once(tmp_path: Path) -> None:
    result = _refused(
        tmp_path,
        {
            "risk.limits.first_unknown": "1",
            "risk.limits.max_open_positions": 4,
            "risk.limits.second_unknown": "1",
        },
    )
    issues = [line for line in result.err.splitlines() if line[:2] == "  " and line[2] != " "]
    assert len(issues) == 3
    for key in ("first_unknown", "max_open_positions", "second_unknown"):
        assert f"risk.limits.{key}:" in result.err


@pytest.mark.parametrize(
    "document",
    [
        {"risk.limits.max_risk_per_trade_fraction": CANARY},
        {"risk.limits.max_open_positions": CANARY},
        {"risk.limits.drawdown_breach_action": CANARY},
        {"risk.limits.allowed_families": [CANARY]},
        {"risk.limits.tradfi_closed_session_entries": CANARY},
    ],
)
def test_a_refusal_never_echoes_the_value(tmp_path: Path, document: dict[str, object]) -> None:
    result = _refused(tmp_path, document)
    assert CANARY not in result.everything
    assert CANARY[:10] not in result.everything


@pytest.mark.parametrize(
    ("content", "kind"),
    [
        pytest.param(b"", "PARSE", id="empty"),
        pytest.param(b"not json", "PARSE", id="not-json"),
        pytest.param(b'{"risk.limits.max_open_positions": NaN}', "PARSE", id="nan"),
        pytest.param(
            b'{"risk.limits.max_open_positions": "4", "risk.limits.max_open_positions": "5"}',
            "PARSE",
            id="repeated-key",
        ),
        pytest.param(b'["risk.limits.max_open_positions"]', "MALFORMED_ROW", id="array"),
        pytest.param(b'"risk.limits.max_open_positions"', "MALFORMED_ROW", id="string"),
        pytest.param(b'{"risk.limits.max_open_positions": "\xff"}', "PARSE", id="not-utf8"),
        pytest.param(b" " * (risk.LIMITS_FILE_MAX_BYTES + 1), "MALFORMED_ROW", id="too-large"),
    ],
)
def test_a_bad_file_is_refused_as_the_flag(tmp_path: Path, content: bytes, kind: str) -> None:
    path = tmp_path / "limits.json"
    path.write_bytes(content)
    result = run(["limits", "--limits", str(path)])
    assert result.code == EXIT_USAGE
    assert result.out == ""
    assert result.err.splitlines()[1].startswith(f"  {kind} --limits: ")


def test_a_missing_file_is_refused_without_its_path(tmp_path: Path) -> None:
    missing = tmp_path / f"{CANARY}.json"
    result = run(["limits", "--limits", str(missing)])
    assert result.code == EXIT_USAGE
    assert "UNREADABLE --limits: the file cannot be read (FileNotFoundError)" in result.err
    assert CANARY not in result.everything


# ---------------------------------------------------------------------------------------------
# His ceilings: binding, unreadable, malformed
# ---------------------------------------------------------------------------------------------


def test_a_default_above_his_ceiling_is_named_and_his_ceiling_binds(tmp_path: Path) -> None:
    tight = with_ceiling(CeilingKey.RISK_PER_TRADE, Decimal("0.004"))
    result = run(["limits"], FakeLimitsWiring(answer=tight))
    assert result.code == EXIT_OK
    assert result.out.endswith(
        "  limits above his ceilings   risk.limits.max_risk_per_trade_fraction (his ceiling binds "
        "there)\n"
    )
    # A file that does not touch that key is not refused for it ...
    other = write_limits(tmp_path, {"risk.limits.max_open_positions": "4"}, "other.json")
    assert run(["limits", "--limits", other], FakeLimitsWiring(answer=tight)).code == EXIT_OK
    # ... a file that sets it above his ceiling is, and one that meets it clears the line.
    above = write_limits(
        tmp_path, {"risk.limits.max_risk_per_trade_fraction": "0.0045"}, "above.json"
    )
    refused = run(["limits", "--limits", above], FakeLimitsWiring(answer=tight))
    assert refused.code == EXIT_USAGE
    assert "CLASS_VIOLATION risk.limits.max_risk_per_trade_fraction" in refused.err
    meets = write_limits(tmp_path, {"risk.limits.max_risk_per_trade_fraction": "0.004"}, "m.json")
    accepted = run(["limits", "--limits", meets], FakeLimitsWiring(answer=tight))
    assert accepted.code == EXIT_OK
    assert accepted.out.endswith("  limits above his ceilings   none\n")


def test_his_leverage_ceiling_bounds_every_family_cap(tmp_path: Path) -> None:
    low = with_ceiling(CeilingKey.LEVERAGE, Decimal(4))
    result = run(["limits", "--json"], FakeLimitsWiring(answer=low))
    assert json.loads(result.out)["ceiling_check"]["above_ceilings"] == [
        "risk.limits.max_leverage",
        "risk.limits.family.crypto_perpetual.max_leverage",
        "risk.limits.family.quarterly_delivery.max_leverage",
    ]
    document = {"risk.limits.family.tradifi_perpetual.max_leverage": "3"}
    path = write_limits(tmp_path, document)
    assert run(["limits", "--limits", path], FakeLimitsWiring(answer=low)).code == EXIT_OK


def test_his_allowed_families_bound_the_allowed_families(tmp_path: Path) -> None:
    copy = offline_view()
    narrow = replace(
        copy,
        ceilings=replace(copy.ceilings, allowed_families=(ContractFamily.CRYPTO_PERPETUAL,)),
    )
    result = run(["limits", "--json"], FakeLimitsWiring(answer=narrow))
    assert result.code == EXIT_OK
    assert json.loads(result.out)["ceiling_check"]["above_ceilings"] == [
        "risk.limits.allowed_families"
    ]
    wide = {"risk.limits.allowed_families": ["CRYPTO_PERPETUAL", "QUARTERLY_DELIVERY"]}
    refused = _refused(tmp_path, wide, FakeLimitsWiring(answer=narrow))
    _assert_class_violation(refused, "risk.limits.allowed_families", "allowed_families")
    inside = write_limits(
        tmp_path, {"risk.limits.allowed_families": ["CRYPTO_PERPETUAL"]}, "i.json"
    )
    accepted = run(["limits", "--limits", inside], FakeLimitsWiring(answer=narrow))
    assert accepted.code == EXIT_OK
    assert accepted.out.endswith("  limits above his ceilings   none\n")


def test_unreadable_ceilings_are_shown_as_not_read_and_exit_three(tmp_path: Path) -> None:
    wiring = FakeLimitsWiring(unavailable=True)
    result = run(["limits"], wiring)
    assert result.code == EXIT_UNVERIFIED
    assert result.out.endswith(
        "CEILINGS AND STEPS\n"
        "  enforced by the safe box; no ctl command writes a ceiling\n"
        "  ceilings                    not read: no view of his ceilings (GuardUnavailable)\n"
        "  nothing was checked against his ceilings\n"
    )
    document = json.loads(run(["limits", "--json"], FakeLimitsWiring(unavailable=True)).out)
    assert (document["ceilings"], document["steps"]) == (None, None)
    assert document["ceiling_check"]["checked"] is False
    # a file is still checked by the registry and the rules, but not against his ceilings
    path = write_limits(tmp_path, {"risk.limits.max_open_positions": "12"})
    assert run(["limits", "--limits", path], FakeLimitsWiring(unavailable=True)).code == (
        EXIT_UNVERIFIED
    )


@pytest.mark.parametrize(
    "answer",
    [
        "not a copy",
        replace(offline_view(), ceilings=cast("CeilingView", "not a view")),
        replace(offline_view(), steps=cast("PaperSteps", "not steps")),
    ],
    ids=["not-a-copy", "not-a-view", "not-steps"],
)
def test_an_answer_that_is_not_a_view_is_not_read(answer: object) -> None:
    result = run(["limits"], FakeLimitsWiring(answer=answer))
    assert result.code == EXIT_UNVERIFIED
    assert "not read: the answer was not a view of his ceilings and steps" in result.out


@pytest.mark.parametrize(
    ("key", "value"),
    [
        (CeilingKey.LEVERAGE, Decimal("2.5")),
        (CeilingKey.OPEN_POSITIONS, Decimal("Infinity")),
        (CeilingKey.RISK_PER_TRADE, Decimal("NaN")),
    ],
)
def test_malformed_ceilings_are_no_bound_at_all(key: CeilingKey, value: Decimal) -> None:
    result = run(["limits"], FakeLimitsWiring(answer=with_ceiling(key, value)))
    assert result.code == EXIT_UNVERIFIED
    assert (
        "  ceiling check               his ceilings are not well formed: nothing was checked"
        in result.out
    )
    assert risk.ceiling_bounds(with_ceiling(key, value).ceilings) is None


_SPREADS_WITHOUT_PERPETUAL: Final = MappingProxyType(
    {
        family: bps
        for family, bps in offline_view().ceilings.liquidity.max_spread_bps.items()
        if family is not ContractFamily.CRYPTO_PERPETUAL
    }
)


@pytest.mark.parametrize(
    "changes",
    [
        {"min_quote_volume_24h": Decimal("NaN")},
        {"min_quote_volume_24h": Decimal("Infinity")},
        {"min_quote_volume_24h": 5_000_000},
        {"max_notional_share_of_volume_24h": Decimal("NaN")},
        {"max_notional_share_of_volume_24h": Decimal("-Infinity")},
        {"max_notional_share_of_volume_24h": "0.001"},
        {"new_listing_cooldown_hours": Decimal(72)},
        {"new_listing_cooldown_hours": True},
        {"new_listing_cooldown_hours": -1},
        {"max_spread_bps": _SPREADS_WITHOUT_PERPETUAL},
    ],
    ids=[
        "volume-nan",
        "volume-infinity",
        "volume-int",
        "share-nan",
        "share-minus-infinity",
        "share-text",
        "cooldown-decimal",
        "cooldown-bool",
        "cooldown-negative",
        "no-spread-for-an-allowed-family",
    ],
)
def test_malformed_liquidity_ceilings_are_no_bound_at_all(changes: dict[str, object]) -> None:
    # The engine refuses such a view too (trader.risk.inputs._live_values: CALC_FAILURE); the
    # report says so instead of judging a file or the defaults against it.
    copy = with_liquidity(**changes)
    assert risk.ceiling_bounds(copy.ceilings) is None
    result = run(["limits"], FakeLimitsWiring(answer=copy))
    assert result.code == EXIT_UNVERIFIED
    assert (
        "  ceiling check               his ceilings are not well formed: nothing was checked"
        in result.out
    )
    assert "limits above his ceilings" not in result.out


def test_the_ceiling_keys_are_the_risk_inputs_table() -> None:
    decimal = tuple(
        (ceiling, LIMIT_PREFIX + name) for ceiling, name in risk_inputs._DECIMAL_CEILINGS
    )
    whole = tuple((ceiling, LIMIT_PREFIX + name) for ceiling, name in risk_inputs._WHOLE_CEILINGS)
    assert (decimal, whole) == (risk._DECIMAL_CEILING_KEYS, risk._WHOLE_CEILING_KEYS)


# ---------------------------------------------------------------------------------------------
# The offline copy is the PAPER and SIMULATION virtual guard's profile
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_the_offline_copy_is_the_virtual_guard_profile(book: RiskBook) -> None:
    selection = replace(_risk_selection(), book=book)
    profile = paper_guard._build_initial_profile(selection, book, SystemClock())
    copy = offline_ceiling_copy(selection.configured_limits, book=book)
    assert copy.ceilings.sha256 == profile.ceilings.sha256
    assert replace(copy.ceilings, as_of_ns=profile.ceilings.as_of_ns) == profile.ceilings
    assert copy.steps == profile.steps
    assert copy.ceilings.as_of_ns == 0
    assert copy.source == risk.OFFLINE_SOURCE


def test_the_offline_copy_hash_names_the_book() -> None:
    limits = RiskLimitSet.from_values(limit_values(), status=_DEFAULT)
    paper = offline_ceiling_copy(limits, book=RiskBook.PAPER)
    simulation = offline_ceiling_copy(limits, book=RiskBook.SIMULATION)
    assert paper.ceilings.sha256 != simulation.ceilings.sha256


@pytest.mark.parametrize("book", [RiskBook.LIVE, RiskBook.BACKTEST])
def test_the_offline_copy_never_serves_live_or_another_book(book: RiskBook) -> None:
    limits = RiskLimitSet.from_values(limit_values(), status=_DEFAULT)
    with pytest.raises(ValueError, match="PAPER and SIMULATION only"):
        offline_ceiling_copy(limits, book=book)


def test_the_offline_copy_checks_its_arguments() -> None:
    limits = RiskLimitSet.from_values(limit_values(), status=_DEFAULT)
    with pytest.raises(TypeError):
        offline_ceiling_copy(cast("RiskLimitSet", limit_values()))
    for as_of_ns in (-1, True, 1.0):
        with pytest.raises(ValueError, match="as_of_ns"):
            offline_ceiling_copy(limits, as_of_ns=cast("int", as_of_ns))


def risen_steps() -> PaperSteps:
    """Guard steps with every field set and every number distinct (no field is None)."""
    venue = VenueId.BINANCE
    return PaperSteps(
        venues=MappingProxyType(
            {
                venue: VenueSteps(
                    risk_per_trade=Decimal("0.006"),
                    daily_loss=Decimal("0.11"),
                    drawdown=Decimal("0.16"),
                    last_up_ns=1_000,
                )
            }
        ),
        fast=GlobalSteps(fast=Decimal("0.03"), last_up_ns=2_000),
        pending=MappingProxyType(
            {venue: StepsPending(daily=Decimal("0.05"), drawdown=Decimal("0.07"))}
        ),
        b3=MappingProxyType({venue: B3Steps(daily_loss=Decimal("0.12"), drawdown=Decimal("0.17"))}),
    )


RISEN_STEPS_HASH: Final = "365531f559d9d715ccc5f94f84b3e1f774f19646354ea498d4a7669b193b409b"


def test_the_steps_hash_is_the_hash_of_every_field_under_its_own_name() -> None:
    expected = content_hash(
        {
            "domain": "trader.ctl.risk.guard-steps/v1",
            "venues": {
                "BINANCE": {
                    "risk_per_trade": Decimal("0.006"),
                    "daily_loss": Decimal("0.11"),
                    "drawdown": Decimal("0.16"),
                    "last_up_ns": 1_000,
                }
            },
            "fast": {"fast": Decimal("0.03"), "last_up_ns": 2_000},
            "pending": {"BINANCE": {"daily": Decimal("0.05"), "drawdown": Decimal("0.07")}},
            "b3": {"BINANCE": {"daily_loss": Decimal("0.12"), "drawdown": Decimal("0.17")}},
        }
    )
    assert risk.steps_sha256(risen_steps()) == expected == RISEN_STEPS_HASH


def _one_step_moved() -> dict[str, PaperSteps]:
    steps = offline_view().steps
    (venue,) = steps.venues
    step, floor, b3 = steps.venues[venue], steps.pending[venue], steps.b3[venue]

    def venues(**changes: Any) -> PaperSteps:
        return replace(steps, venues={venue: replace(step, **changes)})

    def pending(**changes: Any) -> PaperSteps:
        return replace(steps, pending={venue: replace(floor, **changes)})

    def b3s(**changes: Any) -> PaperSteps:
        return replace(steps, b3={venue: replace(b3, **changes)})

    return {
        "risk_per_trade": venues(risk_per_trade=Decimal("0.006")),
        "daily_loss": venues(daily_loss=Decimal("0.11")),
        "drawdown": venues(drawdown=Decimal("0.16")),
        "last_up_ns": venues(last_up_ns=1),
        "pending daily": pending(daily=Decimal("0.05")),
        "pending drawdown": pending(drawdown=Decimal("0.05")),
        "b3 daily_loss": b3s(daily_loss=Decimal("0.11")),
        "b3 drawdown": b3s(drawdown=Decimal("0.16")),
        "fast": replace(steps, fast=GlobalSteps(fast=Decimal("0.03"), last_up_ns=None)),
        "fast last_up_ns": replace(steps, fast=GlobalSteps(fast=steps.fast.fast, last_up_ns=1)),
    }


def test_the_steps_hash_follows_every_step() -> None:
    assert risk.steps_sha256(offline_view().steps) == STEPS_HASH
    hashes = {name: risk.steps_sha256(steps) for name, steps in _one_step_moved().items()}
    assert STEPS_HASH not in hashes.values()
    assert len(set(hashes.values())) == len(hashes), hashes


def test_the_steps_render_names_each_field() -> None:
    copy = replace(offline_view(), steps=risen_steps())
    lines = run(["limits"], FakeLimitsWiring(answer=copy)).out.splitlines()
    assert f"  steps sha256                {RISEN_STEPS_HASH}" in lines
    assert "  reset floor BINANCE         daily 0.05 (5%), drawdown 0.07 (7%)" in lines
    assert "  B3 steps BINANCE            daily loss 0.12 (12%), drawdown 0.17 (17%)" in lines
    assert "  fast step (global)          0.03 (3%)" in lines
    start = lines.index(
        "  steps BINANCE               risk per trade 0.006 (0.6%), daily loss 0.11 (11%), "
        "drawdown 0.16"
    )
    assert lines[start + 1] == "                              (16%)"
    steps = json.loads(run(["limits", "--json"], FakeLimitsWiring(answer=copy)).out)["steps"]
    assert steps == {
        "sha256": RISEN_STEPS_HASH,
        "venues": {
            "BINANCE": {
                "risk_per_trade": {"value": "0.006", "percent": "0.6"},
                "daily_loss": {"value": "0.11", "percent": "11"},
                "drawdown": {"value": "0.16", "percent": "16"},
                "last_up_ns": 1_000,
            }
        },
        "pending": {
            "BINANCE": {
                "daily": {"value": "0.05", "percent": "5"},
                "drawdown": {"value": "0.07", "percent": "7"},
            }
        },
        "b3": {
            "BINANCE": {
                "daily_loss": {"value": "0.12", "percent": "12"},
                "drawdown": {"value": "0.17", "percent": "17"},
            }
        },
        "fast": {"fast": {"value": "0.03", "percent": "3"}, "last_up_ns": 2_000},
    }


# ---------------------------------------------------------------------------------------------
# Usage, faults and the route
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["bogus"],
        [CANARY],
        ["limits", CANARY],
        ["limits", "--bogus"],
        ["limits", "--json", "--json"],
        ["limits", "--json=yes"],
        ["limits", "--limits"],
        ["limits", "--limits="],
        ["limits", "--limits", "--json"],
        ["limits", "--limits", "a.json", "--limits", "b.json"],
    ],
)
def test_a_usage_error_exits_two_before_the_wiring_is_touched(argv: list[str]) -> None:
    wiring = FakeLimitsWiring()
    result = run(argv, wiring)
    assert result.code == EXIT_USAGE
    assert result.out == ""
    assert "  risk limits [--limits FILE] [--json]" in result.err
    assert CANARY not in result.everything
    assert wiring.events == []


def test_the_dispatcher_sends_any_other_group_to_the_usage() -> None:
    console = Console()
    assert app.run_risk(console, FakeLimitsWiring(), ["market", "universe"]) == EXIT_USAGE
    assert console.out.lines == []
    assert "  risk limits [--limits FILE] [--json]" in console.err.lines
    assert "  risk limits [--limits FILE] [--json]" in app.usage_lines()


def test_a_limit_set_that_cannot_be_built_is_exit_four() -> None:
    values = limit_values()
    del values["risk.limits.max_leverage"]
    result = run(["limits"], FakeLimitsWiring(values=values))
    assert result.code == EXIT_NOT_RUN
    assert result.out == ""
    assert result.err == (
        "error: the limit set of the registry cannot be built (ValueError); nothing was shown\n"
    )


def test_an_unexpected_fault_is_exit_four_with_its_type_name_only() -> None:
    class Broken(FakeLimitsWiring):
        def limit_values(self) -> Mapping[str, object]:
            raise RuntimeError(CANARY)

    result = run(["limits"], Broken())
    assert result.code == EXIT_NOT_RUN
    assert result.err == "error: unexpected RuntimeError; nothing was stored or sent\n"
    assert CANARY not in result.everything


class _Flushes(io.StringIO):
    """A text stream that counts its flushes."""

    def __init__(self) -> None:
        super().__init__()
        self.flushes = 0

    def flush(self) -> None:
        self.flushes += 1
        super().flush()


def test_the_route_streams_mask_a_private_key_header_and_flush_each_line() -> None:
    stream = _Flushes()
    sink = risk.StreamSink(stream)
    sink.line("  source  -----BEGIN RSA PRIVATE KEY----- MIIE")
    sink.line("  source  -----BEGIN PUBLIC KEY-----")
    sink.line()
    assert stream.getvalue() == "***\n  source  -----BEGIN PUBLIC KEY-----\n\n"
    assert stream.flushes == 3


def test_the_route_console_masks_what_the_copy_says() -> None:
    out, err = io.StringIO(), io.StringIO()
    console = risk.StreamConsole(out=risk.StreamSink(out), err=risk.StreamSink(err))
    copy = replace(offline_view(), source="-----BEGIN PRIVATE KEY-----")
    for flags in ([], ["--json"]):
        code = risk.run_risk(console, FakeLimitsWiring(answer=copy), ["limits", *flags])
        assert code == EXIT_OK
    assert "PRIVATE KEY" not in out.getvalue()
    assert out.getvalue().count("***\n") == 2
    assert err.getvalue() == ""


def test_main_is_the_route_of_the_group(capsys: pytest.CaptureFixture[str]) -> None:
    assert risk.main(["risk", "limits"]) == EXIT_OK
    captured = capsys.readouterr()
    console = Console()
    assert app.run_risk(console, risk.OfflineLimitsWiring(), ["risk", "limits"]) == EXIT_OK
    assert captured.out == _text(console.out.lines)
    assert captured.out.startswith(f"{risk_render.TITLE}\n{risk_render.VALIDITY_LINE}\n")
    assert captured.err == ""


@pytest.mark.parametrize(
    "argv", [[], ["market", "universe"], ["market", "limits"], ["limits"], ["risk"], [CANARY]]
)
def test_main_gives_the_group_usage_for_anything_else(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert risk.main(argv) == EXIT_USAGE
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "  risk limits [--limits FILE] [--json]" in captured.err.splitlines()
    assert CANARY not in captured.err


def test_main_reads_the_words_of_the_process_when_given_none(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["ctl", "risk", "limits", "--json"])
    assert risk.main() == EXIT_OK
    assert json.loads(capsys.readouterr().out)["status"] == "REGISTRY_DEFAULT"


class _VaultBuiltError(AssertionError):
    """The stand-in of ``WindowsVault`` was called."""


def _entry_main() -> tuple[Callable[[list[str]], int], list[str]]:
    """``main`` of ``trader.admin.ctl.entry``, run from its own source with the real ``risk`` and
    ``market`` modules and stand-ins for the Vault and the market route. entry imports the Windows
    vault at module level until task L6, so it is read here, never imported."""
    tree = ast.parse(ENTRY.read_text(encoding="utf-8"))
    body: list[ast.stmt] = [
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main"
    ]
    called: list[str] = []

    def vault() -> None:
        called.append("WindowsVault")
        raise _VaultBuiltError

    def market_route(_arguments: Sequence[str]) -> int:
        called.append("_main_market")
        return EXIT_NOT_RUN

    namespace: dict[str, object] = {
        "sys": sys,
        "Sequence": Sequence,
        "market": market,
        "risk": risk,
        "WindowsVault": vault,
        "_main_market": market_route,
    }
    exec(compile(ast.Module(body=body, type_ignores=[]), str(ENTRY), "exec"), namespace)  # noqa: S102
    return cast("Callable[[list[str]], int]", namespace["main"]), called


def test_entry_routes_the_risk_group_to_its_route_before_any_vault(
    capsys: pytest.CaptureFixture[str],
) -> None:
    main, called = _entry_main()
    assert main(["risk", "limits"]) == EXIT_OK
    assert capsys.readouterr().out.startswith(f"{risk_render.TITLE}\n")
    assert main(["risk", "bogus"]) == EXIT_USAGE
    assert "  risk limits [--limits FILE] [--json]" in capsys.readouterr().err.splitlines()
    assert called == []
    # the stand-ins are live: the market group takes its route, any other group builds the Vault
    assert main(["market", "universe"]) == EXIT_NOT_RUN
    with pytest.raises(_VaultBuiltError):
        main(["key", "list"])
    assert called == ["_main_market", "WindowsVault"]


def test_the_route_loads_no_vault_key_store_or_signing_code() -> None:
    # The route is run, not only imported, in a fresh interpreter: a lazy import counts too.
    src = Path(risk.__file__).resolve().parents[3]
    code = (
        "import io, json, sys\n"
        f"sys.path.insert(0, {str(src)!r})\n"
        "from trader.admin.ctl import risk\n"
        "out, err = io.StringIO(), io.StringIO()\n"
        "sys.stdout, sys.stderr = out, err\n"
        "codes = [\n"
        "    risk.main(['risk', 'limits']),\n"
        "    risk.main(['risk', 'limits', '--json']),\n"
        f"    risk.main(['risk', 'limits', '--limits', {str(EXAMPLE)!r}]),\n"
        "    risk.main(['risk', 'bogus']),\n"
        "]\n"
        "sys.stdout, sys.stderr = sys.__stdout__, sys.__stderr__\n"
        "head = out.getvalue().splitlines()[0]\n"
        "print(json.dumps({'codes': codes, 'head': head, 'modules': sorted(sys.modules)}))\n"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=SUBPROCESS_TIMEOUT_S,
        check=True,
        stdin=subprocess.DEVNULL,
    )
    report = json.loads(result.stdout)
    assert report["codes"] == [EXIT_OK, EXIT_OK, EXIT_OK, EXIT_USAGE]
    assert report["head"] == risk_render.TITLE
    _assert_the_route_closure(report["modules"])


def test_the_module_command_sends_the_risk_group_to_its_route() -> None:
    # D-R12-2: ``python -m trader.admin.ctl risk limits`` reaches risk.main, never entry.
    src = Path(risk.__file__).resolve().parents[3]
    code = (
        "import io, json, runpy, sys\n"
        f"sys.path.insert(0, {str(src)!r})\n"
        "sys.argv = ['trader.admin.ctl', 'risk', 'limits']\n"
        "out = io.StringIO()\n"
        "sys.stdout = out\n"
        "try:\n"
        "    runpy.run_module('trader.admin.ctl', run_name='__main__', alter_sys=True)\n"
        "except SystemExit as stop:\n"
        "    code = stop.code\n"
        "else:\n"
        "    code = None\n"
        "sys.stdout = sys.__stdout__\n"
        "head = out.getvalue().splitlines()[0]\n"
        "print(json.dumps({'code': code, 'head': head, 'modules': sorted(sys.modules)}))\n"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=SUBPROCESS_TIMEOUT_S,
        check=True,
        stdin=subprocess.DEVNULL,
    )
    report = json.loads(result.stdout)
    assert report["code"] == EXIT_OK
    assert report["head"] == risk_render.TITLE
    _assert_the_route_closure(report["modules"])


def _assert_the_route_closure(loaded: list[str]) -> None:
    assert "trader.admin.ctl.risk" in loaded
    forbidden = (
        "trader.admin.ctl.app",
        "trader.admin.ctl.entry",
        "trader.admin.ctl.market",
        "trader.admin.vault",
        "trader.adapters",
        "trader.store",
        "trader.sys.preflight",
        "trader_safebox",
        "keyring",
        "win32cred",
        "win32crypt",
        "pywintypes",
    )
    assert [name for name in loaded if name.startswith(forbidden)] == []
    signing = ("signing", "signer", "hmac_key")
    assert [name for name in loaded if any(word in name for word in signing)] == []


# ---------------------------------------------------------------------------------------------
# ASCII only
# ---------------------------------------------------------------------------------------------


def test_every_output_is_ascii(tmp_path: Path) -> None:
    hostile = "risk.limits.\u00e9t\u00e9\u202e\x1b[31m"
    # what a mirror says reaches the report as it is: its source name is not ASCII here
    foreign = FakeLimitsWiring(answer=replace(offline_view(), source="caf\u00e9 mirror\x1b[0m"))
    runs = [
        run(["limits"]),
        run(["limits", "--json"]),
        run(["limits", "--limits", str(EXAMPLE)]),
        run(["limits", "--limits", write_limits(tmp_path, {hostile: "1"})]),
        run(["limits"], FakeLimitsWiring(unavailable=True)),
        run(["bogus"]),
        run(["limits"], foreign),
        run(["limits", "--json"], foreign),
    ]
    for result in runs:
        assert result.everything.isascii()
        assert "\x1b" not in result.everything
    refusal = runs[3].err
    assert "risk.limits.\\xe9t\\xe9??[31m:" in refusal
    assert "  source                      caf\\xe9 mirror?[0m" in runs[6].out.splitlines()
    assert json.loads(runs[7].out)["ceilings"]["source"] == "caf\u00e9 mirror\x1b[0m"
    assert '"source": "caf\\u00e9 mirror\\u001b[0m",' in runs[7].out


# ---------------------------------------------------------------------------------------------
# exit_code_for_verdict
# ---------------------------------------------------------------------------------------------

_NO_SIZE: Final[Mapping[str, object]] = MappingProxyType(
    {
        "approved_quantity": None,
        "approved_notional_usd": None,
        "approved_notional_fraction": None,
        "effective_leverage": None,
        "margin_type": None,
        "margin_asset": None,
        "valid_until_utc_ns": None,
        "reservation_id": None,
    }
)


def rejected(*codes: RiskCode, book: RiskBook = RiskBook.PAPER) -> RiskVerdict:
    fields = verdict_fields(
        decision=VerdictDecision.REJECTED, reason_codes=catalogue_order(codes), book=book
    )
    fields.update(_NO_SIZE)
    return RiskVerdict(**fields)


def test_the_unverifiable_codes_are_every_no_trade_condition_stats_and_calc() -> None:
    assert (
        frozenset(code for code in RiskCode if code.domain is CodeDomain.NTC)
        | {RiskCode.STATS_UNAVAILABLE, RiskCode.CALC_FAILURE}
        == UNVERIFIABLE_CODES
    )
    assert RiskCode.GUARD_UNAVAILABLE in UNVERIFIABLE_CODES
    assert RiskCode.LIMIT_LEVERAGE not in UNVERIFIABLE_CODES


def test_no_verdict_is_four_and_an_approval_is_zero() -> None:
    assert exit_code_for_verdict(None) == EXIT_NOT_RUN
    assert exit_code_for_verdict(make_verdict()) == EXIT_OK
    clipped = make_verdict(
        decision=VerdictDecision.APPROVED_CLIPPED,
        reason_codes=(RiskCode.LIMIT_RISK_PER_TRADE, RiskCode.SIZE_CLIPPED),
        binding_constraint=RiskCode.LIMIT_RISK_PER_TRADE,
    )
    assert exit_code_for_verdict(clipped) == EXIT_OK
    with_info = make_verdict(reason_codes=(RiskCode.KELLY_NO_EDGE,))
    assert exit_code_for_verdict(with_info) == EXIT_OK


@pytest.mark.parametrize(
    "code",
    [code for code in RiskCode if CodeKind.R in code_kind(code, live=False)],
)
def test_one_rejecting_code_maps_to_one_or_three(code: RiskCode) -> None:
    expected = EXIT_UNVERIFIED if code in UNVERIFIABLE_CODES else EXIT_CHECK_FAILED
    assert exit_code_for_verdict(rejected(code)) == expected


def test_a_limit_among_unverifiable_codes_is_one_and_information_never_decides() -> None:
    stale, calc = RiskCode.STALE_MARKET_DATA, RiskCode.CALC_FAILURE
    assert exit_code_for_verdict(rejected(stale, calc)) == EXIT_UNVERIFIED
    assert exit_code_for_verdict(rejected(stale, RiskCode.LIMIT_DRAWDOWN)) == EXIT_CHECK_FAILED
    assert exit_code_for_verdict(rejected(stale, RiskCode.SIZE_CLIPPED)) == EXIT_UNVERIFIED
    assert exit_code_for_verdict(rejected(stale, RiskCode.DUPLICATE_INTENT)) == EXIT_UNVERIFIED


def test_kelly_no_edge_rejects_in_live_only() -> None:
    paper = rejected(RiskCode.STALE_MARKET_DATA, RiskCode.KELLY_NO_EDGE)
    live = rejected(RiskCode.STALE_MARKET_DATA, RiskCode.KELLY_NO_EDGE, book=RiskBook.LIVE)
    assert exit_code_for_verdict(paper) == EXIT_UNVERIFIED
    assert exit_code_for_verdict(live) == EXIT_CHECK_FAILED


def test_r12_check_parser_detaches_all_options_before_any_runtime() -> None:
    parsed = risk.parse_check_arguments(
        [
            "--intent=i.json",
            "--limits",
            "l.json",
            "--book=b.json",
            "--equity",
            "12000.50",
            "--mode=SIMULATION",
            "--wait-s",
            "600",
        ]
    )
    assert parsed == risk.CheckArguments(
        intent_file="i.json",
        limits_file="l.json",
        book_file="b.json",
        equity=Decimal("12000.50"),
        mode=RiskBook.SIMULATION,
        wait_s=600,
    )
    assert risk.parse_check_arguments(["--intent", "i.json"]) == risk.CheckArguments("i.json")


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["i.json"],
        ["--intent"],
        ["--intent="],
        ["--intent", "--book"],
        ["--intent=i.json", "--intent=j.json"],
        ["--intent=i.json", "--unknown=1"],
        ["--intent=i.json", "--mode=LIVE"],
        ["--intent=i.json", "--mode=BACKTEST"],
        ["--intent=i.json", "--mode=paper"],
        ["--intent=i.json", "--equity=0"],
        ["--intent=i.json", "--equity=-1"],
        ["--intent=i.json", "--equity=NaN"],
        ["--intent=i.json", "--equity=Infinity"],
        ["--intent=i.json", "--equity=1e100000"],
        ["--intent=i.json", "--equity=" + "1" * 65],
        ["--intent=i.json", "--wait-s=0"],
        ["--intent=i.json", "--wait-s=601"],
        ["--intent=i.json", "--wait-s=1.5"],
        ["--intent=i.json", "--wait-s=٣"],
        ["--intent=i.json", "--wait-s=1", "--wait-s=2"],
    ],
)
def test_r12_check_parser_refuses_unsafe_or_ambiguous_options(args: list[str]) -> None:
    with pytest.raises(risk.RiskUsageError):
        risk.parse_check_arguments(args)


def test_the_exit_code_is_read_from_an_exact_verdict_only() -> None:
    class Sub(RiskVerdict):
        pass

    with pytest.raises(TypeError, match="exact RiskVerdict"):
        exit_code_for_verdict(Sub(**verdict_fields()))
    with pytest.raises(TypeError, match="exact RiskVerdict"):
        exit_code_for_verdict(cast("RiskVerdict", verdict_fields()))


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_r12_check_computes_a_preview_on_one_native_public_graph(
    tmp_path: Path, book: RiskBook
) -> None:
    from tests.unit.ctl.risk_support import (  # noqa: PLC0415 - command's public fake seam
        ScenarioRiskWiring,
        run_risk_check,
        scenario_intent,
    )

    path = tmp_path / "intent.json"
    path.write_text(scenario_intent().model_dump_json(), encoding="utf-8")
    wiring = ScenarioRiskWiring()
    with _r12_failure_evidence() as evidence:
        code, stdout, stderr = run_risk_check(
            wiring,
            [
                "check",
                "--intent",
                str(path),
                "--mode",
                book.value,
                "--wait-s",
                "10",
                "--equity",
                "10000",
            ],
        )
    if code != EXIT_OK:
        evidence.emit_failure()
    assert code == EXIT_OK, (stdout, stderr, wiring.results, evidence.payload())
    assert stderr == ""
    assert risk_inputs.OFFLINE_GUARD_NOTE in stdout
    for label in (
        "quantity",
        "notional USD",
        "effective leverage",
        "margin",
        "liquidation distance",
        "request weight used",
        "utilization",
    ):
        assert label in stdout
    assert stdout.isascii()
    assert all(len(line) <= risk_render.LINE_WIDTH for line in stdout.splitlines())
    assert wiring.runtime is not None
    assert wiring.hub is not None
    assert not wiring.hub.running
    assert wiring.hub.live_tasks == 0
    assert {"BTCUSDT", "ETHUSDT"} <= set(wiring.hub.watched)
    assert wiring.hub.diagnostics().sync.builds_completed > 0
    assert wiring.hub.diagnostics().sync.snapshots_stale == 0
    repository = wiring.runtime.clock_bundle.repository
    assert repository.virtual_account(book) is wiring.runtime.account
    assert repository.market_source().capture() is not None
    assert repository.clock_source().capture().snapshot.samples
    snapshot = repository.read(book)
    assert snapshot is not None
    assert snapshot.ledger.items == ()
    assert repository._capture_root().records == ()
    assert wiring.runtime.genesis.seed_origin.actor_kind == "HUMAN"
    result = wiring.results[0]
    assert result.verdict.book is book
    assert result.verdict.dry_run
    assert result.verdict.reservation_id is None
    assert result.verdict.decision in {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}
    assert result.public_data_gaps == ()
    assert result.used_request_weight > 0
    assert wiring.http is not None
    assert wiring.http.closed
    assert wiring.streams is not None
    assert wiring.streams.closed
    assert wiring.depth_emissions
    assert all(previous + 1 == current for _, _, _, previous, current in wiring.depth_emissions)
    for symbol in {symbol for symbol, _ in wiring.http.depth_snapshots}:
        snapshots = [value for product, value in wiring.http.depth_snapshots if product == symbol]
        assert snapshots == sorted(snapshots)


@pytest.mark.parametrize(
    ("conflicts", "missing", "approved"), [(1, False, True), (3, False, False), (0, True, False)]
)
def test_r12_catalog_read_recovery_requires_a_fresh_native_publication(
    conflicts: int, missing: bool, approved: bool
) -> None:
    from tests.unit.ctl.risk_support import ScenarioRiskWiring  # noqa: PLC0415
    from trader.admin.ctl.risk_wiring import _bootstrap_risk_listings  # noqa: PLC0415
    from trader.risk.inputs import OwnedInstruments  # noqa: PLC0415
    from trader_domain.clock import NS_PER_S  # noqa: PLC0415
    from trader_domain.venues import ContractVenue, InstrumentKey  # noqa: PLC0415

    wiring = ScenarioRiskWiring(catalog_conflicts=conflicts, missing_risk_symbol=missing)

    async def check_contract() -> None:
        async with wiring.catalog_contract() as (resources, runtime, inputs):
            key = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
            repository = runtime.clock_bundle.repository
            before = repository.read(RiskBook.PAPER)
            assert before is not None
            # This is the explicit helper contract's input, not a command deadline override.
            deadline = resources.clock.monotonic_ns() + 10 * NS_PER_S
            await wiring.observe_catalog_bootstrap(_bootstrap_risk_listings)(
                {key}, deadline, resources, runtime, inputs
            )
            assert wiring.http is not None
            reads = wiring.http.catalog_reads - 2
            evidence = {
                "window": wiring.catalog_window,
                "reads": wiring.http.catalog_events,
                "publications": wiring.catalog_publications,
                "interleavings": wiring.catalog_interleavings,
            }
            owned = OwnedInstruments(repository.market_source()).instrument(key)
            if approved:
                assert owned is not None, evidence
                assert reads == 2, evidence
                assert wiring.catalog_interleavings == [True], evidence
            else:
                assert owned is None, evidence
                if missing:
                    assert reads == 1, evidence
                    assert wiring.catalog_interleavings == [], evidence
                else:
                    assert reads == 3, evidence
                    assert wiring.catalog_interleavings == [True] * reads, evidence
            assert repository.read(RiskBook.PAPER) == before
            assert before.ledger.items == ()
            assert repository._capture_root().records == ()

    asyncio.run(check_contract())
    assert wiring.http is not None
    assert wiring.http.closed
    assert wiring.streams is not None
    assert wiring.streams.closed


@pytest.mark.parametrize(("conflicts", "missing"), [(3, False), (0, True)])
def test_r12_full_command_missing_or_conflicted_listing_remains_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, conflicts: int, missing: bool
) -> None:
    from tests.unit.ctl.risk_support import (  # noqa: PLC0415
        ScenarioRiskWiring,
        run_risk_check,
        scenario_intent,
    )
    from trader.admin.ctl import risk_wiring  # noqa: PLC0415

    path = tmp_path / "intent.json"
    path.write_text(scenario_intent().model_dump_json(), encoding="utf-8")
    wiring = ScenarioRiskWiring(catalog_conflicts=conflicts, missing_risk_symbol=missing)
    monkeypatch.setattr(
        risk_wiring,
        "_bootstrap_risk_listings",
        wiring.observe_catalog_bootstrap(risk_wiring._bootstrap_risk_listings),
    )
    code, _stdout, stderr = run_risk_check(
        wiring, ["check", "--intent", str(path), "--wait-s", "10"]
    )
    assert stderr == ""
    assert wiring.http is not None
    reads = wiring.http.catalog_reads - 2
    evidence = {
        "window": wiring.catalog_window,
        "reads": wiring.http.catalog_events,
        "publications": wiring.catalog_publications,
        "interleavings": wiring.catalog_interleavings,
    }
    assert code == EXIT_CHECK_FAILED, (code, _stdout, stderr, wiring.results, evidence)
    if missing:
        assert reads == 1
        assert wiring.catalog_interleavings == []
    else:
        assert 1 <= reads <= 3
        assert wiring.catalog_interleavings == [True] * reads
    result = wiring.results[0]
    assert RiskCode.INSTRUMENT_UNMAPPED in result.verdict.reason_codes
    assert result.verdict.dry_run
    assert result.verdict.reservation_id is None
    assert wiring.runtime is not None
    repository = wiring.runtime.clock_bundle.repository
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    assert snapshot.ledger.items == ()
    assert repository._capture_root().records == ()


def test_r12_check_production_projection_keeps_missing_public_observations_unknown(
    tmp_path: Path,
) -> None:
    from tests.unit.ctl.risk_support import (  # noqa: PLC0415
        ScenarioRiskWiring,
        run_risk_check,
        scenario_intent,
    )

    path = tmp_path / "intent.json"
    path.write_text(scenario_intent().model_dump_json(), encoding="utf-8")
    wiring = ScenarioRiskWiring(measured=False)
    code, stdout, stderr = run_risk_check(wiring, ["check", "--intent", str(path), "--wait-s", "1"])
    assert stderr == ""
    assert wiring.results, stderr
    result = wiring.results[0]
    assert code == exit_code_for_verdict(result.verdict)
    assert code != EXIT_OK
    assert result.verdict.decision is VerdictDecision.REJECTED
    assert result.public_data_gaps == (
        "rolling 24h quote volume unavailable",
        "last trade price unavailable",
        "independent funding pair unavailable",
    )
    assert "public input gap" in stdout


@pytest.mark.parametrize(
    ("operation", "status"),
    [
        ("risk_listing", 503),
        ("schedule", 503),
        ("klines", 503),
        ("depth", 503),
        ("depth", 429),
        ("schedule", 200),
    ],
)
def test_r12_optional_public_read_failure_reaches_the_native_verdict(
    tmp_path: Path, operation: str, status: int
) -> None:
    from tests.unit.ctl.risk_support import (  # noqa: PLC0415
        ScenarioRiskWiring,
        run_risk_check,
        scenario_intent,
    )

    path = tmp_path / "intent.json"
    path.write_text(scenario_intent().model_dump_json(), encoding="utf-8")
    wiring = ScenarioRiskWiring(optional_failure=operation, failure_status=status)
    code, stdout, stderr = run_risk_check(wiring, ["check", "--intent", str(path), "--wait-s", "1"])
    assert wiring.http is not None
    assert operation in wiring.http.failed_operations
    assert stderr == "", (code, stdout, stderr)
    assert len(wiring.results) == 1
    result = wiring.results[0]
    assert code == exit_code_for_verdict(result.verdict)
    assert result.verdict.dry_run
    assert result.verdict.reservation_id is None
    assert result.used_request_weight > 0
    assert any(operation in gap for gap in result.public_data_gaps)
    assert "request weight used:" in stdout
    assert "CANARY-R12-PUBLIC-FAILURE" not in stdout + stderr
    assert stdout.isascii()
    assert wiring.runtime is not None
    repository = wiring.runtime.clock_bundle.repository
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    assert snapshot.ledger.items == ()
    assert repository._capture_root().records == ()
    assert wiring.http.closed
    assert wiring.streams is not None
    assert wiring.streams.closed


def test_r12_nontrading_symbol_is_refused_without_requesting_its_depth(tmp_path: Path) -> None:
    from tests.unit.ctl.risk_support import (  # noqa: PLC0415
        ScenarioRiskWiring,
        run_risk_check,
        scenario_intent,
    )

    path = tmp_path / "intent.json"
    path.write_text(scenario_intent().model_dump_json(), encoding="utf-8")
    wiring = ScenarioRiskWiring(nontrading_symbol=True)
    code, stdout, stderr = run_risk_check(wiring, ["check", "--intent", str(path), "--wait-s", "1"])
    assert stderr == "", (code, stdout, stderr)
    assert len(wiring.results) == 1
    verdict = wiring.results[0].verdict
    assert verdict.decision is VerdictDecision.REJECTED
    assert code == exit_code_for_verdict(verdict)
    assert code != EXIT_OK
    assert wiring.http is not None
    assert not any(symbol == "BTCUSDT" for symbol, _ in wiring.http.depth_snapshots)


@pytest.mark.parametrize("operation", ["clock", "unexpected"])
def test_r12_required_clock_and_unexpected_errors_remain_not_run(
    tmp_path: Path, operation: str
) -> None:
    from tests.unit.ctl.risk_support import (  # noqa: PLC0415
        ScenarioRiskWiring,
        run_risk_check,
        scenario_intent,
    )

    path = tmp_path / "intent.json"
    path.write_text(scenario_intent().model_dump_json(), encoding="utf-8")
    wiring = ScenarioRiskWiring(optional_failure=operation)
    code, stdout, stderr = run_risk_check(wiring, ["check", "--intent", str(path), "--wait-s", "1"])
    assert code == EXIT_NOT_RUN
    assert wiring.results == []
    assert stdout == ""
    assert stderr.startswith("error: unexpected ")
    assert "CANARY-R12-PUBLIC-FAILURE" not in stderr
    if operation == "unexpected":
        assert "unexpected ValueError;" in stderr


@pytest.mark.parametrize(
    "clock_endpoint_fails", [False, True], ids=["native-refresh", "unavailable"]
)
def test_r12_invalidated_clock_uses_a_fresh_native_probe_before_corrected_time(
    tmp_path: Path, clock_endpoint_fails: bool
) -> None:
    from tests.unit.ctl.risk_support import (  # noqa: PLC0415
        ScenarioRiskWiring,
        run_risk_check,
        scenario_intent,
    )

    path = tmp_path / "intent.json"
    path.write_text(scenario_intent().model_dump_json(), encoding="utf-8")
    wiring = ScenarioRiskWiring(
        invalidate_clock_after_schedule=True,
        fail_clock_after_invalidation=clock_endpoint_fails,
    )
    code, stdout, stderr = run_risk_check(wiring, ["check", "--intent", str(path), "--wait-s", "1"])
    assert wiring.clock_invalidated
    assert wiring.clock_was_unavailable_after_invalidation
    assert wiring.http is not None
    assert type(wiring.http.clock) is SystemClock
    assert wiring.http.time_requests_after_invalidation >= 1
    if clock_endpoint_fails:
        assert code == EXIT_NOT_RUN
        assert wiring.results == []
        assert stdout == ""
        assert stderr.startswith("error: unexpected ")
    else:
        assert stderr == "", (code, stdout, stderr)
        assert len(wiring.results) == 1
        verdict = wiring.results[0].verdict
        assert code == exit_code_for_verdict(verdict)
        assert verdict.dry_run
        assert verdict.reservation_id is None
        assert "request weight used:" in stdout
        # Native invalidation and refresh do not grant any approval or refresh other facts.
        assert wiring.runtime is not None
        configuration = wiring.runtime.configuration_view
        assert configuration is not None
        assert configuration.availability.value == "ACTIVE"
        repository = wiring.runtime.clock_bundle.repository
        snapshot = repository.read(RiskBook.PAPER)
        assert snapshot is not None
        assert snapshot.ledger.items == ()
        assert repository._capture_root().records == ()
    assert "CANARY-R12-PUBLIC-TIME-UNAVAILABLE" not in stdout + stderr
    assert wiring.http.closed
    assert wiring.streams is not None
    assert wiring.streams.closed


def test_r12_check_native_calculation_reads_every_position_of_the_explicit_book(
    tmp_path: Path,
) -> None:
    from tests.unit.ctl.risk_support import (  # noqa: PLC0415
        DATA,
        MeasuredScenarioInputs,
        ScenarioRiskWiring,
        run_risk_check,
        scenario_intent,
    )

    path = tmp_path / "intent.json"
    path.write_text(scenario_intent().model_dump_json(), encoding="utf-8")
    wiring = ScenarioRiskWiring()
    with _r12_failure_evidence() as evidence:
        code, _stdout, stderr = run_risk_check(
            wiring,
            [
                "check",
                "--intent",
                str(path),
                "--book",
                str(DATA / "book_four_longs.json"),
                "--wait-s",
                "1",
            ],
        )
        assert stderr == ""
        assert wiring.results
        assert code == exit_code_for_verdict(wiring.results[0].verdict)
        assert wiring.runtime is not None
        account = wiring.runtime.account.account(RiskBook.PAPER, VenueId.BINANCE)
    if account is None:
        evidence.emit_failure()
    assert account is not None, evidence.payload()
    expected = {row.held.key for row in risk.read_book_file(str(DATA / "book_four_longs.json"))}
    assert len(expected) == 4
    assert {row.key for row in account.positions} == expected
    assert isinstance(wiring.projections, MeasuredScenarioInputs)
    assert expected <= set(wiring.projections.quoted_keys)
    snapshot = wiring.runtime.clock_bundle.repository.read(RiskBook.PAPER)
    assert snapshot is not None
    assert snapshot.ledger.items == ()
    assert wiring.runtime.clock_bundle.repository._capture_root().records == ()
    assert wiring.results[0].verdict.dry_run
    assert wiring.results[0].verdict.reservation_id is None


@pytest.mark.parametrize("mode", [None, "PAPER", "SIMULATION"])
def test_r12_check_refuses_live_file_before_opening_any_public_resource(
    tmp_path: Path, mode: str | None
) -> None:
    from tests.unit.ctl.risk_support import (  # noqa: PLC0415
        ScenarioRiskWiring,
        run_risk_check,
        scenario_intent,
    )

    raw = json.loads(scenario_intent().model_dump_json())
    raw["book"] = "LIVE"
    path = tmp_path / "live.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    wiring = ScenarioRiskWiring()
    args = ["check", "--intent", str(path)]
    if mode is not None:
        args.extend(["--mode", mode])
    code, stdout, stderr = run_risk_check(wiring, args)
    assert code == EXIT_USAGE
    assert stdout == ""
    assert stderr
    assert wiring.opened == 0
    assert wiring.results == []


def test_r12_book_fixture_is_explicit_static_rows_and_refuses_financial_json_numbers(
    tmp_path: Path,
) -> None:
    from tests.unit.ctl.risk_support import DATA  # noqa: PLC0415

    rows = risk.read_book_file(str(DATA / "book_four_longs.json"))
    assert len(rows) == 4
    assert all(row.held.quantity == Decimal("0.1") for row in rows)
    raw = json.loads((DATA / "book_four_longs.json").read_text(encoding="utf-8"))
    raw[0]["held"]["entry_price"] = 100
    path = tmp_path / "numeric-book.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="decimal strings"):
        risk.read_book_file(str(path))


@pytest.mark.parametrize(
    "filename", ["intent_btc_long.json", "intent_tradfi_long.json", "intent_coinm_long.json"]
)
def test_r12_intent_fixtures_use_the_real_strict_intent_schema(filename: str) -> None:
    from tests.unit.ctl.risk_support import DATA  # noqa: PLC0415
    from trader_domain.risk_intent import parse_intent_json  # noqa: PLC0415

    intent = parse_intent_json((DATA / filename).read_text(encoding="utf-8"))
    assert intent.book is RiskBook.PAPER
    assert intent.entry_price == Decimal(1000)


@dataclass
class _R12FailureEvidence:
    """Bounded native observations, rendered only by an existing failed assertion."""

    gate: Any = None
    failed_requires: list[dict[str, object]] = field(default_factory=list)
    account_none: list[dict[str, object]] = field(default_factory=list)

    def payload(self) -> dict[str, object]:
        result: dict[str, object] = {
            "failed_requires": self.failed_requires,
            "account_none": self.account_none,
            "timing_qualification": (
                "Profile observer may affect timing; no original cause inferred."
            ),
        }
        if self.gate is None:
            return result
        gate = self.gate
        inputs, policy = gate.inputs, gate.policy
        market = gate.market
        mark = None if market is None else market.mark
        fees = None if gate.spec is None else inputs.fee_rates(gate.spec.key)
        liquidity = None if market is None else market.liquidity
        volume = None if liquidity is None else liquidity.volume
        top = None if liquidity is None else liquidity.top
        depth = None if liquidity is None else liquidity.depth
        result["actual_gate_operands"] = {
            "book": inputs.book.value,
            "now_utc_ns": inputs.now_utc_ns,
            "codes": tuple(code.value for code in gate.codes),
            "policy_gate_codes": tuple(code.value for code in policy.gate_codes),
            "spec_present": gate.spec is not None,
            "onboard_ms": None if gate.spec is None else gate.spec.onboard_ms,
            "market_present": market is not None,
            "mark_at": None if mark is None else mark.as_of_utc_ns,
            "mark_funding_present": mark is not None and mark.funding_rate is not None,
            "fees_at": None if fees is None else fees.as_of_utc_ns,
            "max_fee_age_ns": gate.settings.fee_max_age_ns,
            "source": None if liquidity is None else liquidity.source.value,
            "volume_at": None if volume is None else volume.as_of_utc_ns,
            "volume_value": None if volume is None else str(volume.quote_volume_24h),
            "min_volume": str(gate.limits.min_quote_volume_24h),
            "top_at": None if top is None else top.as_of_utc_ns,
            "depth_at": None if depth is None else depth.as_of_utc_ns,
            "depth_band": None if depth is None else str(depth.band_fraction),
            "max_price_age_ns": policy.book_terms.max_price_age_ns,
            "max_depth_age_ns": gate.settings.depth_snapshot_max_age_ns,
            "max_account_age_ns": policy.book_terms.max_account_age_ns,
            "operating_at": inputs.operating.as_of_utc_ns,
            "max_operating_age_ns": gate.settings.operating_max_age_ns,
            "accounts": tuple(
                (row.venue_id.value, row.as_of_utc_ns, row.reconciled, len(row.positions))
                for row in inputs.accounts
            ),
        }
        return result

    def emit_failure(self) -> None:
        """Write bounded allowlisted JSON only after an existing predicate has failed."""
        encoded = json.dumps(
            {"r12_failure_evidence": self.payload()},
            ensure_ascii=True,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        max_bytes = 32 * 1024
        if len(encoded) + 1 > max_bytes:
            encoded = json.dumps(
                {
                    "r12_failure_evidence": {
                        "size_limit_exceeded": True,
                        "encoded_bytes": len(encoded) + 1,
                        "max_bytes": max_bytes,
                    },
                },
                ensure_ascii=True,
                separators=(",", ":"),
                sort_keys=True,
            )
        sys.stderr.write(encoded + "\n")


def _r12_native_exception_label(
    caught: BaseException | None, expected: type[BaseException]
) -> str | None:
    caught_label = None
    if type(caught) is expected:
        # Native messages are fixed literals, not arbitrary exception payloads.
        allowed = {
            "creation clock bracket is reversed",
            "no stable original corrected observation",
            "virtual time needs its actual Binance clock",
            "no selected original offset",
        }
        caught_label = str(caught) if str(caught) in allowed else "UNLISTED_NATIVE_MESSAGE"
    return caught_label


@contextmanager
def _r12_failure_evidence() -> Iterator[_R12FailureEvidence]:
    """Observe original code returns; no method replacement, clock read or reprojection.

    Same held-code profile pattern as test_paper_guard_wiring._on_return. Only the two
    diagnostic test contexts install it; finally restores the caller's original profiler.
    """
    from trader.risk import virtual_account as virtual  # noqa: PLC0415
    from trader_domain import risk_evaluate as evaluated  # noqa: PLC0415

    evidence = _R12FailureEvidence()
    gate_run = evaluated._GateRun.run.__code__
    gate_require = evaluated._GateRun.require.__code__
    account_code = virtual.VirtualAccount.account.__code__
    project_code = virtual._project.__code__
    projects: dict[int, Any] = {}
    previous = sys.getprofile()

    def observe(
        frame: FrameType,
        event: Literal["call", "return", "c_call", "c_return", "c_exception"],
        argument: Any,
    ) -> None:
        if event == "return" and (
            frame.f_code is gate_run
            or frame.f_code is gate_require
            or frame.f_code is project_code
            or frame.f_code is account_code
        ):
            local = frame.f_locals
            if frame.f_code is gate_run:
                evidence.gate = local["self"]
            elif frame.f_code is gate_require and (
                local.get("condition") is False or local.get("condition") is None
            ):
                caller = frame.f_back
                evidence.failed_requires.append(
                    {
                        "function": None if caller is None else caller.f_code.co_name,
                        "line": None if caller is None else caller.f_lineno,
                        "code": local["code"].value,
                    }
                )
                del evidence.failed_requires[:-64]
            elif frame.f_code is project_code:
                caller = frame.f_back
                for _ in range(8):
                    if caller is None or caller.f_code is account_code:
                        break
                    caller = caller.f_back
                if caller is not None and caller.f_code is account_code:
                    projects[id(caller)] = local.get("observed")
            elif frame.f_code is account_code:
                observed = projects.pop(id(frame), None)
                if argument is None:
                    owner = local["self"]
                    caught = sys.exception()
                    caught_label = _r12_native_exception_label(
                        caught, virtual.VirtualGenesisUnavailable
                    )
                    evidence.account_none.append(
                        {
                            "function": frame.f_code.co_name,
                            "line": frame.f_lineno,
                            "configured_book": owner._book.value,
                            "requested_book": local["book"].value,
                            "requested_venue": local["venue"].value,
                            "virtual_type": type(local.get("virtual")).__name__,
                            "now_local": local.get("now"),
                            "genesis_at": None
                            if "genesis" not in local
                            else local["genesis"].as_of_utc_ns,
                            "native_exception": caught_label,
                            "project": None
                            if observed is None
                            else {
                                "selected": observed.selected_sample_index,
                                "selection_stable": observed.selection_stable,
                                "state_reasons_stable": observed.state_reasons_stable,
                                "before_usable": observed.before.estimate.usable_for_signing,
                                "after_usable": observed.after.estimate.usable_for_signing,
                            },
                        }
                    )
                    del evidence.account_none[:-16]
        if previous is not None:
            previous(frame, event, argument)

    sys.setprofile(observe)
    try:
        yield evidence
    finally:
        sys.setprofile(previous)
