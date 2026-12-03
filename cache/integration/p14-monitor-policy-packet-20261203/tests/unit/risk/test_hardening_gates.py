"""Hardening H3: data-quality gating (Phase 4 plan section 6, H3; M§55; decisions D-16, D-17).

Every M§55 item of the H3 list must reach NO_TRADE for a risk-increasing intent TWICE: in L0
(``risk_evaluate.evaluate`` / ``decide``) and in its independent verifier, when the approval of
the healthy baseline is re-sealed onto the failing facts (``_resealed`` recomputes every hash and
seal, so the verifier must refuse on the raw fact itself, never because a hash moved). The items:

* forged (a ``gate_open`` flag that contradicts the state), aged, future, excluded and
  provisional verdicts, of the candidate AND of every held symbol (D-16);
* ``book_judged`` False with a missing, old, future or lab-proxy depth sample;
* global DEGRADED (open by D-16, but it never masks another failure), NO_TRADE and UNKNOWN, from
  the real Phase 3 aggregators;
* a held symbol in UNKNOWN (a real aggregate with its critical input missing);
* incomplete series, the forming bar, gaps, a stale series and zero-range tapes, judged by the
  real statistics kernels (``vol_estimate``, ``wilder_atr``) on the captured klines;
* a stale or future account or spec (the candidate's and a held symbol's);
* a missing or stale bracket, fee or funding value;
* an unusable clock; an unknown TradFi session (also of an instrument whose underlying has a
  trading schedule whatever its family label says); the delivery date judged on the owned
  exchange-corrected clock while the host clock is years wrong;
* NTC codes passed through verbatim (never replaced by a generic code);
* the multi-venue cases: a LIVE venue in UNKNOWN state, a held symbol of another (fresh or
  stale) venue in UNKNOWN, stale or missing AGGREGATE facts of another venue (rule MV-0, C26).

The inverse (INV-20, P4:268): every valid reduction (CLOSE, REDUCE, CANCEL_ENTRY, a protective
stop move) is APPROVED under every one of these failures, in L0 with and without the entry
operands, under a hostile AGGREGATE scope, and through the RiskEngine, which commits it.

Positive controls sit beside each refusal (the boundary value one step inside, the healthy
baseline approved and verified), so a refusal cannot come from a broken fixture. No property
file is added (P4:1786); the oracle values are the plan's, never an engine helper's.
"""

import asyncio
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from typing import Any, Final

import pytest

from tests.unit.domain.market_support import make_record
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.gate_support import global_verdict, projected_quality
from tests.unit.risk.input_support import (
    NOW_UTC_NS,
    make_operating,
    make_position,
    make_venue_operating,
    make_working_entry,
)
from tests.unit.risk.stats_support import CLOCK, completeness_of, fixture_bars, series_of
from tests.unit.risk.stats_support import stats_method as statistics_method
from tests.unit.risk.support import CLIENT_ORDER_ID, TRADE_ID
from tests.unit.risk.test_engine_aggregate import (
    BINANCE,
    BYBIT,
    LINEAR,
    OKX,
    STALE_UTC_NS,
    agg_policy,
    btc_long,
    live_world,
    scope,
    slot,
    with_slot,
    world,
)
from tests.unit.risk.test_engine_evaluate import (
    OWNED_MS,
    World,
    _clock_config,
    _close_world,
    _committed,
    _rig,
)
from tests.unit.risk.test_engine_rules import protective
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import MemoryRiskRepository
from trader_domain.candles import Timeframe
from trader_domain.canonical_json import canonical_sha256
from trader_domain.contract_family import ContractFamily, SessionGroup, UnderlyingKind
from trader_domain.guard_wire import encode
from trader_domain.market_models import SessionType
from trader_domain.market_quality import (
    Admission,
    DataState,
    GlobalState,
    InputKind,
    NoTradeCode,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import (
    AggregateContext,
    decide,
    decision_policy_hash,
    evaluate,
    evaluate_gates,
)
from trader_domain.risk_inputs import (
    BracketSource,
    FeeRates,
    FundingSample,
    InstrumentRiskSpec,
    LiquiditySource,
    MarketFacts,
    ReconciliationStatus,
    RiskInputs,
    SessionSegment,
    VenueActivationFacts,
    VenueStateName,
)
from trader_domain.risk_intent import IntentEffect
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_reservations import empty_ledger
from trader_domain.risk_state import (
    RiskObservation,
    RiskPolicy,
    StateStatus,
    TripKind,
    evaluate_trips,
)
from trader_domain.risk_stats import (
    VolEstimate,
    VolQuality,
    vol_estimate,
    wilder_atr,
)
from trader_domain.risk_verdict import GateReport, VerdictDecision
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import InstrumentKey, VenueId

D = Decimal
CRYPTO: Final = ContractFamily.CRYPTO_PERPETUAL
APPROVED: Final = {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}
BTC: Final = family_spec("BTC", CRYPTO)
ETH: Final = family_spec("ETH", CRYPTO)
SUBJECTS: Final = {"candidate": BTC.key, "held": ETH.key}
"""The candidate BTC entry and the ETH long the book holds (D-16: both are judged)."""
SUBJECT_IDS: Final = tuple(SUBJECTS)
OPEN_STATES: Final = (DataState.FRESH, DataState.QUIET, DataState.LAGGING)
"""The symbol states D-16 keeps open (Phase 3's entry rule): everything else closes."""
REDUCTIONS: Final = ("CLOSE", "REDUCE", "CANCEL_ENTRY", "MOVE_PROTECTION")


# --- the healthy baseline and the two lines of refusal ----------------------------------------


def _held_case() -> FamilyCase:
    """A PAPER BTC entry at 100 beside a held ETH long (1 ETH from 100, stop 99) on a fresh
    10,000 USD Binance account: every fact fresh, the healthy baseline of these attacks."""
    held = make_position(
        symbol=ETH.symbol,
        quantity=D(1),
        entry_price=D(100),
        stop_price=D(99),
        leverage=1,
        isolated_wallet=D(100),
    )
    return family_case(
        BTC, price=D(100), extra_specs=(ETH,), prices={"ETH": D(100)}, positions=(held,)
    )


def _approved(case: FamilyCase, aggregate: AggregateContext | None = None) -> GateAnswer:
    """``case`` is approved by L0 and its approval holds in the independent verifier."""
    answer = decide(*case, aggregate=aggregate)
    assert answer.verdict.decision in APPROVED, answer.verdict.reason_codes
    assert answer.approval is not None
    assert verify_approval(*case, answer, aggregate=aggregate)
    return answer


def _baseline() -> tuple[FamilyCase, GateAnswer]:
    case = _held_case()
    return case, _approved(case)


def _with(case: FamilyCase, **changes: object) -> FamilyCase:
    """``case`` with ``changes`` to its inputs."""
    return (case[0], case[1].model_copy(update=changes), *case[2:])


def _with_policy(case: FamilyCase, **changes: Any) -> FamilyCase:
    return (*case[:5], replace(case[5], **changes))


def _with_market(
    case: FamilyCase, key: InstrumentKey, change: Callable[[MarketFacts], MarketFacts]
) -> FamilyCase:
    """``case`` with the market facts of ``key`` changed (exactly one market matches)."""
    assert sum(market.key == key for market in case[1].markets) == 1
    markets = tuple(change(m) if m.key == key else m for m in case[1].markets)
    return _with(case, markets=markets)


def _with_quality(case: FamilyCase, key: InstrumentKey, **changes: object) -> FamilyCase:
    return _with_market(
        case, key, lambda m: m.model_copy(update={"quality": m.quality.model_copy(update=changes)})
    )


def _with_spec(case: FamilyCase, key: InstrumentKey, **changes: object) -> FamilyCase:
    assert sum(spec.key == key for spec in case[1].instruments) == 1
    specs = tuple(
        InstrumentRiskSpec.model_validate({**spec.model_dump(), **changes})
        if spec.key == key
        else spec
        for spec in case[1].instruments
    )
    return _with(case, instruments=specs)


def _resealed(
    answer: GateAnswer,
    attacked: FamilyCase,
    aggregate: AggregateContext | None = None,
) -> GateAnswer:
    """The approval ``answer`` (of the healthy baseline) re-sealed onto ``attacked``: the
    inputs, derived, policy and guard hashes, an open report and every seal recomputed, so only
    the raw facts differ."""
    _, inputs, _, _, derived, policy = attacked
    assert answer.approval is not None
    provenance = answer.approval.provenance
    assert provenance is not None
    if policy.guard is not None:
        provenance = provenance.model_copy(
            update={
                "guard_snapshot_sha256": sha256(encode(policy.guard)).hexdigest(),
                "guard_facts_seq": policy.guard.facts_seq,
            }
        )
    verdict = answer.verdict.model_copy(
        update={
            "inputs_hash": canonical_sha256(inputs.model_dump()),
            "policy_hash": decision_policy_hash(policy, aggregate),
            "derived_hash": derived.derived_hash,
            "gates": GateReport(codes=(), notes=()),
        }
    )
    approval = answer.approval.model_copy(
        update={
            "inputs_hash": verdict.inputs_hash,
            "verdict_hash": verdict.verdict_hash,
            "provenance": provenance,
        }
    ).sealed()
    return GateAnswer(verdict=verdict, approval=approval)


def _refused_twice(
    case: FamilyCase,
    answer: GateAnswer,
    attacked: FamilyCase,
    *codes: RiskCode,
    aggregate: AggregateContext | None = None,
) -> GateAnswer:
    """NO_TRADE in L0 (REJECTED, no payload, ``codes`` among its reasons) and in the verifier
    (``answer``, the approval of the healthy ``case``, re-sealed onto the attacked facts is
    refused)."""
    assert answer.verdict.inputs_hash == canonical_sha256(case[1].model_dump())
    assert answer.approval is not None
    refused = decide(*attacked, aggregate=aggregate)
    assert refused.verdict.effect is IntentEffect.RISK_INCREASING
    assert refused.verdict.decision is VerdictDecision.REJECTED
    assert refused.approval is None
    assert refused.protection_approval is None
    assert set(codes) <= set(refused.verdict.reason_codes), refused.verdict.reason_codes
    resealed = _resealed(answer, attacked, aggregate)
    assert not verify_approval(*attacked, resealed, aggregate=aggregate)
    return refused


def _age(value: int | None) -> int:
    """A configured age of the fixture policy (None would be an unknown age: never an open gate)."""
    assert value is not None
    return value


def _verdict_age(case: FamilyCase) -> int:
    return case[5].method.verdict_max_age_ms * 1_000_000


# --- verdicts: forged, aged, future, excluded, provisional --------------------------------------


@pytest.mark.parametrize("subject", SUBJECT_IDS)
@pytest.mark.parametrize("state", list(DataState))
def test_a_forged_gate_flag_never_decides_the_gate(subject: str, state: DataState) -> None:
    """``gate_open`` is evidence, never an authorization (D-16): a verdict whose flag says open
    while its state is STALE, GAP, DESYNC, CROSSED, INVALID, DISCONNECTED or UNKNOWN closes the
    entry, on the candidate and on a held symbol; FRESH, QUIET and LAGGING stay open whatever
    the flag says (a forged closed flag on a healthy verdict is not a refusal either)."""
    case, answer = _baseline()
    key = SUBJECTS[subject]
    if state in OPEN_STATES:
        for flag in (True, False):
            _approved(_with_quality(case, key, state=state, gate_open=flag, ntc_codes=()))
        return
    attacked = _with_quality(case, key, state=state, gate_open=True, ntc_codes=())
    _refused_twice(case, answer, attacked, RiskCode.CALC_FAILURE)


@pytest.mark.parametrize("subject", [*SUBJECT_IDS, "global"])
@pytest.mark.parametrize("offset_ns", [0, 1, None], ids=["at-limit", "aged", "future"])
def test_an_aged_or_future_verdict_is_stale_market_data(
    subject: str, offset_ns: int | None
) -> None:
    """A verdict older than ``risk.inv.verdict_max_age_ms`` by one nanosecond, or made after
    the evaluation moment, is NTC.STALE_MARKET_DATA for the candidate, a held symbol and the
    global feed; exactly at the age it is fresh (the inclusive boundary)."""
    case, answer = _baseline()
    now = case[1].now_utc_ns
    moment = now + 1 if offset_ns is None else now - _verdict_age(case) - offset_ns
    if subject == "global":
        attacked = _with(
            case, global_quality=case[1].global_quality.model_copy(update={"as_of_utc_ns": moment})
        )
    else:
        attacked = _with_quality(case, SUBJECTS[subject], as_of_utc_ns=moment)
    if offset_ns == 0:
        _approved(attacked)
        return
    _refused_twice(case, answer, attacked, RiskCode.STALE_MARKET_DATA)


@pytest.mark.parametrize("subject", SUBJECT_IDS)
@pytest.mark.parametrize("flag", ["excluded", "provisional"])
def test_an_excluded_or_provisional_verdict_closes_the_entry(subject: str, flag: str) -> None:
    """The real Phase 3 aggregate of an EXCLUDED admission, or one made without a global feed
    (provisional), closes the entry of the candidate and of a held symbol; the same verdict with
    its flag forged open and its codes stripped too."""
    case, answer = _baseline()
    key = SUBJECTS[subject]
    record = make_record(symbol=key.symbol, pair=key.symbol, base_asset=key.symbol[:3])
    quality, _ = projected_quality(
        judged_utc_ns=case[1].now_utc_ns,
        record=record,
        admission=Admission.EXCLUDED if flag == "excluded" else Admission.SCORED,
        provisional=flag == "provisional",
    )
    assert getattr(quality, flag) is True
    real = _with_market(case, key, lambda m: m.model_copy(update={"quality": quality}))
    _refused_twice(case, answer, real)
    forged = _with_quality(
        case, key, **{flag: True, "gate_open": True, "ntc_codes": (), "state": DataState.FRESH}
    )
    _refused_twice(case, answer, forged, RiskCode.CALC_FAILURE)


@pytest.mark.parametrize("subject", SUBJECT_IDS)
@pytest.mark.parametrize("sample", ["at-limit", "missing", "aged", "future", "proxy"])
def test_an_unjudged_book_needs_its_own_fresh_measured_depth(subject: str, sample: str) -> None:
    """``book_judged`` False (D-16): the symbol's own depth sample must exist, be no older than
    ``data.max_age_ms.depth_snapshot`` and be measured (a lab LIQUIDITY_PROXY never decides on
    PAPER or LIVE, hand-off H-5), else NTC.MISSING_ORDER_BOOK; on the candidate and on a held
    symbol, in L0 and in the verifier. Exactly at the age the sample is fresh."""
    case, answer = _baseline()
    key = SUBJECTS[subject]
    settings = case[5].gate_policy
    assert settings is not None
    now = case[1].now_utc_ns

    def unjudged(market: MarketFacts) -> MarketFacts:
        liquidity, depth = market.liquidity, market.liquidity.depth
        assert depth is not None
        moment = {
            "at-limit": now - settings.depth_snapshot_max_age_ns,
            "aged": now - settings.depth_snapshot_max_age_ns - 1,
            "future": now + 1,
        }.get(sample, depth.as_of_utc_ns)
        liquidity = liquidity.model_copy(
            update={
                "depth": None
                if sample == "missing"
                else depth.model_copy(update={"as_of_utc_ns": moment}),
                "source": LiquiditySource.LIQUIDITY_PROXY
                if sample == "proxy"
                else liquidity.source,
            }
        )
        quality = market.quality.model_copy(update={"book_judged": False})
        return market.model_copy(update={"quality": quality, "liquidity": liquidity})

    attacked = _with_market(case, key, unjudged)
    if sample == "at-limit":
        _approved(attacked)
        return
    _refused_twice(case, answer, attacked, RiskCode.MISSING_ORDER_BOOK)


# --- the global feed and a held symbol in UNKNOWN -----------------------------------------------


@pytest.mark.parametrize("state", [GlobalState.NO_TRADE, GlobalState.UNKNOWN])
def test_a_global_no_trade_or_unknown_closes_every_entry(state: GlobalState) -> None:
    """The real Phase 3 global verdict NO_TRADE or UNKNOWN closes the entry with its NTC codes
    verbatim (a generic CALC_FAILURE only when the feed carries none); the same state with its
    codes stripped (a forged feed) still closes it."""
    case, answer = _baseline()
    feed = case[1].global_quality.of(global_verdict(state), as_of_utc_ns=case[1].now_utc_ns)
    assert feed.state is state
    real = _with(case, global_quality=feed)
    expected = {RiskCode(code.value) for code in feed.ntc_codes} or {RiskCode.CALC_FAILURE}
    _refused_twice(case, answer, real, *expected)
    stripped = _with(case, global_quality=feed.model_copy(update={"ntc_codes": ()}))
    _refused_twice(case, answer, stripped, RiskCode.CALC_FAILURE)


def test_a_global_degraded_is_open_by_d16_but_masks_no_other_failure() -> None:
    """D-16 keeps Phase 3's rule: a real DEGRADED feed (a loop-lag WARN) alone leaves entries
    open, so that is the positive control. It never opens anything else: with a held symbol
    UNKNOWN, an aged symbol verdict or an aged DEGRADED feed the entry is refused."""
    case, answer = _baseline()
    feed = case[1].global_quality.of(
        global_verdict(GlobalState.DEGRADED), as_of_utc_ns=case[1].now_utc_ns
    )
    assert feed.state is GlobalState.DEGRADED
    degraded = _with(case, global_quality=feed)
    _approved(degraded)
    held_unknown = _with_quality(
        degraded, ETH.key, state=DataState.UNKNOWN, gate_open=True, ntc_codes=()
    )
    _refused_twice(case, answer, held_unknown, RiskCode.CALC_FAILURE)
    aged_symbol = _with_quality(
        degraded, BTC.key, as_of_utc_ns=case[1].now_utc_ns - _verdict_age(case) - 1
    )
    _refused_twice(case, answer, aged_symbol, RiskCode.STALE_MARKET_DATA)
    aged_feed = _with(
        case,
        global_quality=feed.model_copy(
            update={"as_of_utc_ns": case[1].now_utc_ns - _verdict_age(case) - 1}
        ),
    )
    _refused_twice(case, answer, aged_feed, RiskCode.STALE_MARKET_DATA)


@pytest.mark.parametrize("cause", ["missing-mark", "listing-unknown", "mark-unknown"])
def test_a_held_symbol_in_unknown_closes_entries_on_every_symbol(cause: str) -> None:
    """The real Phase 3 aggregate of the HELD ETH in UNKNOWN (its critical mark input missing or
    unknown, or its listing unknown) closes a BTC entry: unknown is never a pass, and the codes it
    carries come through verbatim."""
    case, answer = _baseline()
    quality, _ = projected_quality(
        judged_utc_ns=case[1].now_utc_ns,
        record=make_record(symbol=ETH.symbol, pair=ETH.symbol, base_asset="ETH"),
        omit=(InputKind.MARK,) if cause == "missing-mark" else (),
        states={InputKind.MARK: DataState.UNKNOWN} if cause == "mark-unknown" else None,
        admission=Admission.LISTING_UNKNOWN if cause == "listing-unknown" else Admission.SCORED,
    )
    assert quality.state is DataState.UNKNOWN
    attacked = _with_market(case, ETH.key, lambda m: m.model_copy(update={"quality": quality}))
    expected = {RiskCode(code.value) for code in quality.ntc_codes} or {RiskCode.CALC_FAILURE}
    _refused_twice(case, answer, attacked, *expected)


@pytest.mark.parametrize("subject", [*SUBJECT_IDS, "global"])
@pytest.mark.parametrize("code", list(NoTradeCode))
def test_an_ntc_code_is_passed_through_verbatim(subject: str, code: NoTradeCode) -> None:
    """A market-data NTC code alone closes the entry, of the candidate, of a held symbol or of
    the feed (its state otherwise healthy), and reaches the verdict VERBATIM: the same value,
    never replaced by a generic CALC_FAILURE; the catalogue keeps the market-data values."""
    assert RiskCode(code.value).value == code.value
    case, answer = _baseline()
    if subject == "global":
        attacked = _with(
            case, global_quality=case[1].global_quality.model_copy(update={"ntc_codes": (code,)})
        )
    else:
        attacked = _with_quality(case, SUBJECTS[subject], ntc_codes=(code,))
    refused = _refused_twice(case, answer, attacked, RiskCode(code.value))
    assert refused.verdict.reason_codes == (RiskCode(code.value),)
    assert code.value in {reason.value for reason in refused.verdict.reason_codes}


# --- statistics: incomplete series, the forming bar, gaps, zero-range tapes ---------------------


def _flattened(count: int) -> tuple[object, ...]:
    """The captured BTC 1h bars with the last ``count`` made zero-range."""
    bars = fixture_bars("BTCUSDT", "1h")
    tail = tuple(
        replace(bar, open=bar.close, high=bar.close, low=bar.close) for bar in bars[-count:]
    )
    return (*bars[:-count], *tail)


def _series_fault(fault: str) -> VolEstimate:
    """The real ``vol_estimate`` of the captured BTC series with ``fault`` (plan R5, series
    gates), at the captures' exchange clock and the statistics method of the captures."""
    method = statistics_method()
    bars = fixture_bars("BTCUSDT", "1h")
    middle = len(bars) // 2
    if fault == "healthy":
        series = series_of("BTCUSDT")
    elif fault == "incomplete":
        series = series_of("BTCUSDT", completeness=completeness_of(bars, incomplete=True))
    elif fault == "unknown-completeness":
        series = replace(series_of("BTCUSDT"), completeness_1h=None)
    elif fault == "store-gap":
        gapped = completeness_of(bars).model_copy(update={"gap_count": 1})
        series = series_of("BTCUSDT", completeness=gapped)
    elif fault == "missing-bar":
        hourly = (*bars[:middle], *bars[middle + 1 :])
        series = series_of("BTCUSDT", bars_1h=hourly, completeness=completeness_of(hourly))
    elif fault == "forming-bar":
        hourly = fixture_bars("BTCUSDT", "1h", forming=True)
        assert not hourly[-1].closed
        series = series_of("BTCUSDT", bars_1h=hourly, completeness=completeness_of(hourly))
    elif fault == "stale":
        hourly = bars[:-1]
        series = series_of("BTCUSDT", bars_1h=hourly, completeness=completeness_of(hourly))
    else:
        flat = _flattened(34)  # 34 of the last 168 bars: 0.202 > 0.20 (plan R5)
        series = series_of("BTCUSDT", bars_1h=flat, completeness=completeness_of(flat))  # type: ignore[arg-type]
    return vol_estimate(series, clock=CLOCK, method=method)


SERIES_FAULTS: Final = {
    "incomplete": VolQuality.INCOMPLETE,
    "unknown-completeness": VolQuality.INCOMPLETE,
    "store-gap": VolQuality.INCOMPLETE,
    "missing-bar": VolQuality.INCOMPLETE,
    "forming-bar": VolQuality.INCOMPLETE,
    "stale": VolQuality.STALE,
    "zero-range": VolQuality.UNRELIABLE,
}


def _with_volatility(case: FamilyCase, key: InstrumentKey, estimate: VolEstimate) -> FamilyCase:
    derived = case[4]
    rows = tuple(
        replace(row, volatility=replace(estimate, coin=row.volatility.coin))
        if row.key == key
        else row
        for row in derived.instruments
    )
    return (*case[:4], replace(derived, instruments=rows), case[5])


@pytest.mark.parametrize("subject", SUBJECT_IDS)
@pytest.mark.parametrize("fault", list(SERIES_FAULTS))
def test_a_series_that_fails_its_gates_is_stats_unavailable(subject: str, fault: str) -> None:
    """The real volatility kernel on the captured BTC klines: the healthy series is OK (the
    control); an incomplete or unknown store, a known gap, a missing bar, the forming bar, a
    series that does not end at the last closed bar, or more than a fifth of zero-range bars in
    the last 168 gives no sigma. That estimate, for the candidate or a held symbol, is
    RISK.STATS_UNAVAILABLE in L0 and refused by the verifier."""
    assert _series_fault("healthy").quality is VolQuality.OK
    estimate = _series_fault(fault)
    assert estimate.quality is SERIES_FAULTS[fault]
    assert estimate.sigma_now is None
    case, answer = _baseline()
    attacked = _with_volatility(case, SUBJECTS[subject], estimate)
    _refused_twice(case, answer, attacked, RiskCode.STATS_UNAVAILABLE)


@pytest.mark.parametrize("fault", ["forming-bar", "missing-bar", "short", "stale"])
def test_a_decision_atr_from_a_faulty_tape_is_stats_unavailable(fault: str) -> None:
    """The real ``wilder_atr`` on the captured BTC 1h tape (the intent's timeframe): with the
    forming bar, a missing bar, fewer than 14 bars or a tape that ends before the last closed
    bar it is not OK, and the stop sanity it feeds refuses the entry (STATS_UNAVAILABLE)."""
    bars = fixture_bars("BTCUSDT", "1h")
    assert wilder_atr(bars, timeframe=Timeframe.H1, clock=CLOCK).quality is VolQuality.OK
    tape = {
        "forming-bar": fixture_bars("BTCUSDT", "1h", forming=True),
        "missing-bar": (*bars[:-5], *bars[-4:]),
        "short": bars[-13:],
        "stale": bars[:-1],
    }[fault]
    atr = wilder_atr(tape, timeframe=Timeframe.H1, clock=CLOCK)
    assert atr.quality is not VolQuality.OK
    assert atr.atr is None
    case, answer = _baseline()
    derived = case[4]
    rows = tuple(
        replace(row, atr=atr) if row.key == BTC.key else row for row in derived.instruments
    )
    attacked: FamilyCase = (*case[:4], replace(derived, instruments=rows), case[5])
    _refused_twice(case, answer, attacked, RiskCode.STATS_UNAVAILABLE)


# --- a stale account or spec --------------------------------------------------------------------


@pytest.mark.parametrize("flaw", ["at-limit", "aged", "future", "unreconciled"])
def test_a_stale_future_or_unreconciled_account_refuses(flaw: str) -> None:
    """The paying account older than ``recon.account_max_age_ms`` by one nanosecond, read after
    the evaluation moment, or not reconciled, refuses the entry (CALC_FAILURE, or
    NTC.RECONCILIATION_PENDING); exactly at the age it is fresh."""
    case, answer = _baseline()
    account = case[1].accounts[0]
    now, age = case[1].now_utc_ns, case[5].book_terms.max_account_age_ns
    changes: dict[str, object] = {
        "at-limit": {"as_of_utc_ns": now - age},
        "aged": {"as_of_utc_ns": now - age - 1},
        "future": {"as_of_utc_ns": now + 1},
        "unreconciled": {"reconciled": False},
    }[flaw]  # type: ignore[assignment]
    attacked = _with(case, accounts=(account.model_copy(update=changes),))
    if flaw == "at-limit":
        _approved(attacked)
        return
    code = RiskCode.RECONCILIATION_PENDING if flaw == "unreconciled" else RiskCode.CALC_FAILURE
    _refused_twice(case, answer, attacked, code)


@pytest.mark.parametrize("subject", SUBJECT_IDS)
@pytest.mark.parametrize("flaw", ["at-limit", "aged", "future"])
def test_a_stale_or_future_spec_refuses(subject: str, flaw: str) -> None:
    """The instrument facts (the exchange's listing row) of the candidate AND of a held symbol
    (its contract facts value the held exposure the caps are judged on) older than the
    instrument age by one nanosecond, or read after the evaluation moment, are a stale spec:
    CALC_FAILURE in L0 and refused by the verifier. Exactly at the age the spec is fresh."""
    case, answer = _baseline()
    settings = case[5].gate_policy
    assert settings is not None
    now = case[1].now_utc_ns
    moment = {
        "at-limit": now - settings.instrument_max_age_ns,
        "aged": now - settings.instrument_max_age_ns - 1,
        "future": now + 1,
    }[flaw]
    attacked = _with_spec(case, SUBJECTS[subject], as_of_utc_ns=moment)
    if flaw == "at-limit":
        _approved(attacked)
        return
    # The evaluator checks its own raw gate even though evaluate also verifies its answer.
    raw = evaluate_gates(attacked[0], attacked[1], attacked[2], attacked[3], attacked[5])
    assert RiskCode.CALC_FAILURE in raw.codes
    _refused_twice(case, answer, attacked, RiskCode.CALC_FAILURE)


# --- a missing bracket, fee or funding value ----------------------------------------------------


def _signed(case: FamilyCase, as_of: int) -> FamilyCase:
    """The candidate's bracket table as a signed read made at ``as_of`` (its only table), with
    the guard's leverage bound cited on that same table, so its age is the only difference."""
    tables = tuple(
        table.model_copy(update={"source": BracketSource.SIGNED_READ, "as_of_utc_ns": as_of})
        if table.key == BTC.key
        else table
        for table in case[1].brackets
    )
    own = next(table for table in tables if table.key == BTC.key)
    bound = case[5].guard_leverage
    assert bound is not None
    cited = bound.model_copy(update={"bracket_sha256": canonical_sha256(own.model_dump())})
    return _with_policy(_with(case, brackets=tables), guard_leverage=cited)


BRACKET_FEE_FUNDING: Final = (
    "bracket-missing",
    "bracket-stale",
    "fee-missing",
    "fee-stale",
    "funding-rate-missing",
    "funding-sample-missing",
    "funding-sample-stale",
)


def _rows_aged[R: (FeeRates, FundingSample)](rows: tuple[R, ...], moment: int) -> tuple[R, ...]:
    """``rows`` with the candidate's row read at ``moment``."""
    return tuple(
        r.model_copy(update={"as_of_utc_ns": moment}) if r.key == BTC.key else r for r in rows
    )


def _bracket_fee_funding(case: FamilyCase, flaw: str) -> FamilyCase:
    """``case`` with the candidate's bracket, fee or funding fact missing or one nanosecond
    older than its age (``flaw``)."""
    settings = case[5].gate_policy
    assert settings is not None
    now, inputs, funding = case[1].now_utc_ns, case[1], case[5].funding
    builders: dict[str, Callable[[], FamilyCase]] = {
        "bracket-missing": lambda: _with(
            case, brackets=tuple(t for t in inputs.brackets if t.key != BTC.key)
        ),
        "bracket-stale": lambda: _signed(case, now - _age(settings.bracket_max_age_ns) - 1),
        "fee-missing": lambda: _with(case, fees=tuple(f for f in inputs.fees if f.key != BTC.key)),
        "fee-stale": lambda: _with(
            case, fees=_rows_aged(inputs.fees, now - _age(settings.fee_max_age_ns) - 1)
        ),
        "funding-rate-missing": lambda: _with_market(
            case,
            BTC.key,
            lambda m: m.model_copy(
                update={
                    "mark": None
                    if m.mark is None
                    else m.mark.model_copy(update={"funding_rate": None})
                }
            ),
        ),
        "funding-sample-missing": lambda: _with_policy(
            case, funding=tuple(f for f in funding if f.key != BTC.key)
        ),
        "funding-sample-stale": lambda: _with_policy(
            case, funding=_rows_aged(funding, now - case[5].max_guard_age_ns - 1)
        ),
    }
    return builders[flaw]()


@pytest.mark.parametrize("flaw", BRACKET_FEE_FUNDING)
def test_a_missing_or_stale_bracket_fee_or_funding_value_refuses(flaw: str) -> None:
    """No bracket table, a signed table older than its age, no fee row or a stale one, a mark
    without a funding rate, no explicit funding sample or a stale one: CALC_FAILURE (plan R10),
    never a default. The control: a fresh signed table is admissible on PAPER."""
    case, answer = _baseline()
    _approved(_signed(case, case[1].now_utc_ns))
    _refused_twice(case, answer, _bracket_fee_funding(case, flaw), RiskCode.CALC_FAILURE)


def test_a_live_book_never_sizes_on_the_synthetic_paper_bracket() -> None:
    """On LIVE the synthetic paper table is not admissible (D-11): with only that table the
    entry is refused CALC_FAILURE, in L0 and in the verifier."""
    case = live_world("ETH", VenueStateName.ACTIVE)
    answer = _approved(case)
    tables = tuple(
        table.model_copy(update={"source": BracketSource.SYNTHETIC_PAPER, "as_of_utc_ns": None})
        for table in case[1].brackets
    )
    _refused_twice(case, answer, _with(case, brackets=tables), RiskCode.CALC_FAILURE)


# --- an unusable clock, TradFi sessions, the delivery date -------------------------------------


@pytest.mark.parametrize("usable", [False, None])
def test_an_unusable_or_unknown_venue_clock_is_clock_skew(usable: bool | None) -> None:
    """The venue's clock not usable, or not known to be, is NTC.CLOCK_SKEW."""
    case, answer = _baseline()
    row = case[1].venue_operating[0].model_copy(update={"clock_usable": usable})
    _refused_twice(case, answer, _with(case, venue_operating=(row,)), RiskCode.CLOCK_SKEW)


@pytest.mark.parametrize("flaw", ["missing", "aged"])
def test_venue_facts_that_are_missing_or_aged_refuse(flaw: str) -> None:
    """Without the venue's operating facts nothing about its clock, link or reconciliation is
    known (NTC.VENUE_STATE_UNKNOWN); facts older than their age are CALC_FAILURE."""
    case, answer = _baseline()
    settings = case[5].gate_policy
    assert settings is not None
    if flaw == "missing":
        attacked = _with(case, venue_operating=())
        code = RiskCode.VENUE_STATE_UNKNOWN
    else:
        row = (
            case[1]
            .venue_operating[0]
            .model_copy(
                update={
                    "as_of_utc_ns": case[1].now_utc_ns - _age(settings.operating_max_age_ns) - 1
                }
            )
        )
        attacked = _with(case, venue_operating=(row,))
        code = RiskCode.CALC_FAILURE
    _refused_twice(case, answer, attacked, code)


def _tradfi() -> tuple[FamilyCase, GateAnswer]:
    case = family_case(family_spec("XAU", ContractFamily.TRADIFI_PERPETUAL), price=D(100))
    return case, _approved(case)


@pytest.mark.parametrize(
    "flaw", ["none", "aged", "unknown-type", "no-trading", "ends-at-cutoff", "other-group"]
)
def test_an_unknown_tradfi_session_refuses(flaw: str) -> None:
    """D-17: no TradFi entry while the session is unknown (no schedule, a schedule older than
    its age, a segment of type UNKNOWN or of another group), closed (NO_TRADING) or not known
    open through the pre-close cutoff (coverage ending exactly at it): NTC... SESSION_CLOSED."""
    case, answer = _tradfi()
    spec = case[1].instruments[0]
    settings = case[5].gate_policy
    assert settings is not None
    now_ms = case[1].now_utc_ns // 1_000_000
    cutoff_ms = case[2].tradfi_pre_close_cutoff_s * 1000

    def segment(kind: SessionType, end_ms: int, group: SessionGroup) -> SessionSegment:
        return SessionSegment(
            group=group, session_type=kind, start_ms=now_ms - 3_600_000, end_ms=end_ms
        )

    far = now_ms + cutoff_ms + 3_600_000
    sessions: tuple[SessionSegment, ...] | None = {
        "none": None,
        "aged": (segment(SessionType.REGULAR, far, spec.session_group),),
        "unknown-type": (segment(SessionType.UNKNOWN, far, spec.session_group),),
        "no-trading": (segment(SessionType.NO_TRADING, far, spec.session_group),),
        "ends-at-cutoff": (segment(SessionType.REGULAR, now_ms + cutoff_ms, spec.session_group),),
        "other-group": (segment(SessionType.REGULAR, far, SessionGroup.FX),),
    }[flaw]
    at = None
    if sessions is not None:
        at = case[1].now_utc_ns - (_age(settings.schedule_max_age_ns) + 1 if flaw == "aged" else 0)
    attacked = _with_market(
        case,
        spec.key,
        lambda m: m.model_copy(update={"sessions": sessions, "sessions_as_of_utc_ns": at}),
    )
    _refused_twice(case, answer, attacked, RiskCode.SESSION_CLOSED)


@pytest.mark.parametrize(
    ("underlying", "gated"),
    [
        (UnderlyingKind.EQUITY, True),
        (UnderlyingKind.COMMODITY, True),
        (UnderlyingKind.UNKNOWN, True),
        (UnderlyingKind.INDEX, False),
        (UnderlyingKind.COIN, False),
    ],
)
def test_a_scheduled_underlying_is_session_gated_whatever_its_family_says(
    underlying: UnderlyingKind, *, gated: bool
) -> None:
    """The trading schedule belongs to the UNDERLYING (the collector reads it by the
    underlying's session group). A spec labelled a crypto perpetual whose underlying is an
    equity or a commodity (a corrupted or inconsistent listing row), or whose underlying is not
    known, has an unknown session when no schedule is known: NTC... SESSION_CLOSED in L0 and in
    the verifier, never an entry sized as an around-the-clock coin. With an open schedule of its
    own group through the cutoff it is approved; a coin or an index has no schedule to wait for.

    Before the H3 fix both L0 and the verifier keyed the session gate on the family label alone
    and APPROVED the equity and commodity cases with no schedule known."""
    case, answer = _baseline()
    attacked = _with_spec(case, BTC.key, underlying_type=underlying)
    if not gated:
        _approved(attacked)
        return
    raw = evaluate_gates(attacked[0], attacked[1], attacked[2], attacked[3], attacked[5])
    assert RiskCode.SESSION_CLOSED in raw.codes
    _refused_twice(case, answer, attacked, RiskCode.SESSION_CLOSED)
    group = attacked[1].instrument(BTC.key)
    assert group is not None
    if group.session_group is SessionGroup.NONE:
        return  # an unknown underlying has no group a schedule could cover
    now_ms = case[1].now_utc_ns // 1_000_000
    open_segment = SessionSegment(
        group=group.session_group,
        session_type=SessionType.REGULAR,
        start_ms=now_ms - 86_400_000,
        end_ms=now_ms + 86_400_000,
    )
    scheduled = _with_market(
        attacked,
        BTC.key,
        lambda m: m.model_copy(
            update={"sessions": (open_segment,), "sessions_as_of_utc_ns": case[1].now_utc_ns}
        ),
    )
    _approved(scheduled)


@pytest.mark.parametrize("underlying", [UnderlyingKind.EQUITY, UnderlyingKind.COMMODITY])
@pytest.mark.parametrize("offset_ms", [-1, 0, 1], ids=["inside", "at-window", "outside"])
@pytest.mark.parametrize("direction", [-1, 1], ids=["after-transition", "before-transition"])
def test_a_scheduled_underlying_keeps_the_session_risk_brake(
    underlying: UnderlyingKind, offset_ms: int, direction: int
) -> None:
    """D-17 halves risk within 3600 s of a session transition, including the boundary.

    A 100 USD request at price 100 has one unit of quantity and a stop at 99: one USD of
    loss on 10,000 USD equity. The native listing is deliberately mislabeled CRYPTO, so only
    the actual scheduled underlying can select the brake. Both adjacent sessions are open.
    """
    case = _with_spec(family_case(BTC, price=D(100)), BTC.key, underlying_type=underlying)
    spec = case[1].instrument(BTC.key)
    assert spec is not None
    now_ms = case[1].now_utc_ns // 1_000_000
    transition = now_ms + direction * (3_600_000 + offset_ms)
    sessions = (
        SessionSegment(
            group=spec.session_group,
            session_type=SessionType.REGULAR,
            start_ms=now_ms - 86_400_000,
            end_ms=transition,
        ),
        SessionSegment(
            group=spec.session_group,
            session_type=SessionType.AFTER_MARKET,
            start_ms=transition,
            end_ms=now_ms + 86_400_000,
        ),
    )
    case = _with_market(
        case,
        BTC.key,
        lambda market: market.model_copy(
            update={"sessions": sessions, "sessions_as_of_utc_ns": case[1].now_utc_ns}
        ),
    )
    answer = _approved(case)
    expected_quantity = Fraction(1, 2) if offset_ms <= 0 else Fraction(1)
    assert answer.verdict.approved_quantity is not None
    assert Fraction(answer.verdict.approved_quantity) == expected_quantity
    assert answer.verdict.max_loss_fraction is not None
    assert Fraction(answer.verdict.max_loss_fraction) == expected_quantity / 10_000
    if offset_ms <= 0:
        # A far-transition approval for one unit must not pass the independent near brake.
        far_transition = now_ms + direction * 3_600_001
        far_sessions = (
            sessions[0].model_copy(update={"end_ms": far_transition}),
            sessions[1].model_copy(update={"start_ms": far_transition}),
        )
        far = _with_market(
            case,
            BTC.key,
            lambda market: market.model_copy(update={"sessions": far_sessions}),
        )
        unbraked = _approved(far)
        assert unbraked.verdict.approved_quantity == D(1)
        assert not verify_approval(*case, _resealed(unbraked, case))


def test_the_delivery_date_is_judged_on_the_owned_exchange_clock_not_the_host_clock() -> None:
    """The repository's owned clock reads a host clock almost three years behind the exchange
    (ManualClock at 2023-11-14) and is corrected by its probe to the exchange's time: the
    decision moment is the corrected one (never the host's, and none before a probe). A quarterly
    whose delivery is ``min_time_to_delivery_s`` after that moment (or less) is
    RISK.DELIVERY_TOO_CLOSE although by the host clock it is years away; one millisecond later
    it is approved."""
    case = family_case(family_spec("BTC", ContractFamily.QUARTERLY_DELIVERY), price=D(100))
    repository = MemoryRiskRepository(
        states=(case[3],),
        ledgers=(empty_ledger(case[3].book),),
        clock_config=_clock_config(OWNED_MS),
    )
    clock = RepositoryClock(repository)
    assert clock.now_utc_ns() is None  # no exchange evidence yet: no decision moment at all
    asyncio.run(repository.clock_source().probe_once())
    now = clock.now_utc_ns()
    assert now is not None
    host = 1_700_000_000_000_000_000
    assert now - host > 2 * 365 * 86_400 * 1_000_000_000
    assert abs(now - OWNED_MS * 1_000_000) < 1_000_000_000
    spec = case[1].instruments[0]
    minimum = case[2].min_time_to_delivery_s * 1_000_000_000
    for delivery_ms, allowed in (
        ((now + minimum) // 1_000_000 - 1, False),
        ((now + minimum) // 1_000_000, False),
        ((now + minimum) // 1_000_000 + 1, True),
    ):
        assert delivery_ms * 1_000_000 - host > minimum  # far away by the host clock
        dated = spec.model_copy(update={"delivery_ms": delivery_ms})
        attacked = _with(case, instruments=(dated,), now_utc_ns=now)
        answer = evaluate(*attacked)
        if allowed:
            assert answer.verdict.decision in APPROVED, answer.verdict.reason_codes
            assert verify_approval(*attacked, answer)
        else:
            assert answer.verdict.decision is VerdictDecision.REJECTED
            assert answer.verdict.reason_codes == (RiskCode.DELIVERY_TOO_CLOSE,)
            assert answer.approval is None


# --- the inverse: every reduction is approved under every failure ------------------------------


def _all_failures(inputs: RiskInputs) -> RiskInputs:
    """Every M§55 failure above at once: global UNKNOWN, the symbol UNKNOWN with its book
    unjudged and no depth, no mark, a stale unreconciled account, no instrument, bracket or fee,
    every operating fact failing or unknown, an unusable clock, the held symbol's position state
    unknown, a stale venue row."""
    old = inputs.now_utc_ns - 3_600_000_000_000
    markets = tuple(
        market.model_copy(
            update={
                "mark": None,
                "quality": market.quality.model_copy(
                    update={
                        "state": DataState.UNKNOWN,
                        "book_judged": False,
                        "excluded": True,
                        "provisional": True,
                        "ntc_codes": tuple(NoTradeCode),
                        "as_of_utc_ns": old,
                    }
                ),
                "liquidity": market.liquidity.model_copy(update={"depth": None, "top": None}),
                "series": None,
                "sessions": None,
                "sessions_as_of_utc_ns": None,
            }
        )
        for market in inputs.markets
    )
    accounts = tuple(
        account.model_copy(update={"as_of_utc_ns": old, "reconciled": False})
        for account in inputs.accounts
    )
    rows = tuple(
        row.model_copy(
            update={
                "as_of_utc_ns": old,
                "network_down": None,
                "exchange_degraded": True,
                "exchange_inconsistent": True,
                "reconciliation": ReconciliationStatus.FAILED,
                "unknown_position_symbols": tuple(
                    {p.symbol for a in inputs.accounts for p in a.positions}
                ),
                "clock_usable": False,
            }
        )
        for row in inputs.venue_operating
    )
    return inputs.model_copy(
        update={
            "markets": markets,
            "accounts": accounts,
            "venue_operating": rows,
            "operating": make_operating(
                as_of_utc_ns=old,
                ai_available=None,
                db_ok=None,
                audit_ok=None,
                malformed_ai_response=None,
            ),
            "global_quality": inputs.global_quality.model_copy(
                update={"state": GlobalState.UNKNOWN, "ntc_codes": (), "as_of_utc_ns": old}
            ),
            "instruments": (),
            "brackets": (),
            "fees": (),
            "coin_mappings": (),
        }
    )


FAILURES: Final[dict[str, Callable[[RiskInputs], RiskInputs]]] = {
    "every-failure": _all_failures,
    "global-unknown": lambda i: i.model_copy(
        update={
            "global_quality": i.global_quality.model_copy(update={"state": GlobalState.UNKNOWN})
        }
    ),
    "symbol-unknown-unjudged": lambda i: i.model_copy(
        update={
            "markets": tuple(
                m.model_copy(
                    update={
                        "quality": m.quality.model_copy(
                            update={"state": DataState.UNKNOWN, "book_judged": False}
                        ),
                        "liquidity": m.liquidity.model_copy(update={"depth": None}),
                    }
                )
                for m in i.markets
            )
        }
    ),
    "no-market": lambda i: i.model_copy(update={"markets": ()}),
    "stale-account": lambda i: i.model_copy(
        update={
            "accounts": tuple(
                a.model_copy(update={"as_of_utc_ns": 0, "reconciled": False}) for a in i.accounts
            )
        }
    ),
    "unusable-clock": lambda i: i.model_copy(
        update={
            "venue_operating": tuple(
                r.model_copy(update={"clock_usable": None}) for r in i.venue_operating
            )
        }
    ),
    "no-instrument-fee-bracket": lambda i: i.model_copy(
        update={"instruments": (), "fees": (), "brackets": ()}
    ),
}


def _reduction_case(action: str) -> FamilyCase:
    """``action`` on the held BTC long of the entry fixture (stop 81,000) with a resting BTC
    entry the account holds: CLOSE, REDUCE half, CANCEL_ENTRY of that entry, or a protective
    stop move up to 81,518.60 (risk-reducing: it tightens the held stop)."""
    world_ = _close_world(action=action)
    account = world_.inputs.accounts[0]
    working = make_working_entry(symbol="BTCUSDT", client_order_id=CLIENT_ORDER_ID)
    inputs = world_.inputs.model_copy(
        update={"accounts": (account.model_copy(update={"working_entries": (working,)}),)}
    )
    return (world_.intents[0], inputs, world_.limits, world_.state, world_.derived, world_.policy)


@pytest.mark.parametrize("action", REDUCTIONS)
@pytest.mark.parametrize("failure", list(FAILURES))
def test_every_reduction_is_approved_under_every_failure(action: str, failure: str) -> None:
    """INV-20 (P4:268): a valid reduction reads the position alone. Under each failure that
    refuses an entry it is APPROVED with no code, with the entry operands and without them
    (limits, state, statistics and policy unknown), and the entry on the same facts is refused."""
    intent, inputs, limits, state, derived, policy = _reduction_case(action)
    assert intent.trade_ref == TRADE_ID
    failed = FAILURES[failure](inputs)
    for answer in (
        evaluate(intent, failed, limits, state, derived, policy),
        evaluate(intent, failed, None, None, None, None),
    ):
        assert answer.verdict.effect is IntentEffect.RISK_REDUCING
        assert answer.verdict.decision is VerdictDecision.APPROVED, answer.verdict.reason_codes
        assert answer.verdict.reason_codes == ()
        assert answer.approval is None
    entry = _close_world().intents[1]
    refused = evaluate(entry, failed, limits, state, derived, policy)
    assert refused.verdict.decision is VerdictDecision.REJECTED
    assert refused.approval is None


@pytest.mark.parametrize("action", REDUCTIONS)
def test_the_engine_commits_a_reduction_under_every_failure_and_refuses_the_entry(
    action: str,
) -> None:
    """Through the RiskEngine: with every failure at once in the collected facts, the reduction
    is APPROVED and committed (its record is in the store), and the entry on the same facts is
    REJECTED with no payload and no reservation."""
    intent, inputs, limits, state, derived, policy = _reduction_case(action)
    entry = _close_world().intents[1]
    failing = World((intent, entry), _all_failures(inputs), limits, state, derived, policy, {})
    rig = _rig(failing)
    answer = asyncio.run(rig.engine.evaluate(intent))
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert answer.verdict.decision is VerdictDecision.APPROVED, answer.verdict.reason_codes
    assert _committed(rig.repository, intent) == answer
    refused = asyncio.run(rig.engine.evaluate(entry))
    assert refused.verdict.decision is VerdictDecision.REJECTED
    assert refused.approval is None
    assert refused.verdict.reservation_id is None
    assert _committed(rig.repository, entry) == refused


# --- multi-venue: a venue in UNKNOWN state, stale AGGREGATE facts -------------------------------


@pytest.mark.parametrize("flaw", ["unknown", "missing", "aged", "future"])
@pytest.mark.parametrize("scoped", [False, True], ids=["venue-layer", "aggregate"])
def test_a_live_venue_in_unknown_state_refuses_its_own_entries(flaw: str, *, scoped: bool) -> None:
    """LIVE: the paying venue's activation state UNKNOWN, missing, older than the operating age
    or from the future is NTC.VENUE_STATE_UNKNOWN, on the venue layer alone and under the
    AGGREGATE scope, in L0 and in the verifier."""
    case = live_world("ETH", VenueStateName.ACTIVE)
    context = scope(case) if scoped else None
    answer = _approved(case, context)
    settings = case[5].gate_policy
    assert settings is not None
    now = case[1].now_utc_ns
    rows = tuple(row for row in case[1].venue_activations if row.venue_id is not BINANCE)
    if flaw != "missing":
        rows = (
            *rows,
            VenueActivationFacts(
                venue_id=BINANCE,
                state=VenueStateName.UNKNOWN if flaw == "unknown" else VenueStateName.ACTIVE,
                as_of_utc_ns={
                    "aged": now - _age(settings.operating_max_age_ns) - 1,
                    "future": now + 1,
                }.get(flaw, now),
            ),
        )
    attacked = _with(case, venue_activations=rows)
    _refused_twice(case, answer, attacked, RiskCode.VENUE_STATE_UNKNOWN, aggregate=context)


@pytest.mark.parametrize("bybit_as_of", [NOW_UTC_NS, STALE_UTC_NS], ids=["fresh", "stale"])
@pytest.mark.parametrize("scoped", [False, True], ids=["venue-layer", "aggregate"])
def test_a_held_symbol_of_another_venue_in_unknown_closes_entries(
    bybit_as_of: int, *, scoped: bool
) -> None:
    """D-16 judges every held symbol, on every venue: Bybit holds BTC (its account fresh, or
    stale: rule MV-0 still counts what it holds) and its BTC verdict is UNKNOWN (the flag forged
    open): an ETH entry on Binance is refused, in L0 and in the verifier."""
    case = world("ETH", held=(btc_long(D(1)),), bybit_as_of=bybit_as_of)
    context = scope(case) if scoped else None
    answer = _approved(case, context)
    key = InstrumentKey(LINEAR, "BTCUSDT")
    attacked = _with_quality(case, key, state=DataState.UNKNOWN, gate_open=True, ntc_codes=())
    _refused_twice(case, answer, attacked, RiskCode.CALC_FAILURE, aggregate=context)


@pytest.mark.parametrize("flaw", ["row-missing", "row-aged", "row-future", "permission-unknown"])
def test_stale_aggregate_facts_of_another_venue_pause_entries(flaw: str) -> None:
    """Rule C26 under the AGGREGATE scope: another venue's operating row missing, older than
    the operating age or from the future leaves its withdraw permission unknown
    (NTC.VENUE_STATE_UNKNOWN); a permission not known to be OFF pauses as
    WITHDRAWAL_PERMISSION_DETECTED. In L0 and in the verifier."""
    case = world("ETH")
    context = scope(case)
    answer = _approved(case, context)
    settings = case[5].gate_policy
    assert settings is not None
    now = case[1].now_utc_ns
    own = tuple(row for row in case[1].venue_operating if row.venue_id is BINANCE)
    other = make_venue_operating(venue_id=BYBIT)
    rows, code = {
        "row-missing": (own, RiskCode.VENUE_STATE_UNKNOWN),
        "row-aged": (
            (
                *own,
                other.model_copy(
                    update={"as_of_utc_ns": now - _age(settings.operating_max_age_ns) - 1}
                ),
            ),
            RiskCode.VENUE_STATE_UNKNOWN,
        ),
        "row-future": (
            (*own, other.model_copy(update={"as_of_utc_ns": now + 1})),
            RiskCode.VENUE_STATE_UNKNOWN,
        ),
        "permission-unknown": (
            (*own, other.model_copy(update={"withdrawal_permission_detected": None})),
            RiskCode.WITHDRAWAL_PERMISSION_DETECTED,
        ),
    }[flaw]
    attacked = _with(case, venue_operating=rows)
    _refused_twice(case, answer, attacked, code, aggregate=context)


def test_an_unread_connected_venue_and_a_stale_slot_refuse_under_the_scope() -> None:
    """A connected OKX without an account read (what it holds is unknown) is
    NTC.VENUE_STATE_UNKNOWN; the AGGREGATE slot not restored is STATE_NOT_RESTORED."""
    case = world("ETH")
    context = scope(case)
    answer = _approved(case, context)
    unread = scope(case, venues=(BINANCE, BYBIT, OKX))
    unread = unread.with_states((*unread.states, slot(case, OKX, D(1_000))))
    refused = decide(*case, aggregate=unread)
    assert refused.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.VENUE_STATE_UNKNOWN in refused.verdict.reason_codes
    assert not verify_approval(*case, _resealed(answer, case, unread), aggregate=unread)
    whole = next(item for item in context.states if item.scope.venue is None)
    unrestored = with_slot(context, whole.model_copy(update={"status": StateStatus.UNRESTORED}))
    refused = decide(*case, aggregate=unrestored)
    assert refused.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.STATE_NOT_RESTORED in refused.verdict.reason_codes
    assert not verify_approval(*case, _resealed(answer, case, unrestored), aggregate=unrestored)


@pytest.mark.parametrize("action", ["CLOSE", "REDUCE", "MOVE_PROTECTION"])
def test_a_reduction_is_approved_under_every_aggregate_failure(action: str) -> None:
    """INV-20 across venues: a reduction of the held Binance BTC long under a scope with a LIVE
    venue in UNKNOWN state, every switch OFF, an unread connected venue, another venue's
    operating row missing and a HUMAN-only stop, with every M§55 failure in the facts, is
    APPROVED exactly as without the scope."""
    held = make_position(stop_price=D(81000))
    case = world("BTC", own=(held,))
    intent = protective(action, book=case[0].book.value)
    stop = evaluate_trips(
        slot(case, BYBIT, D(1_000)),
        RiskObservation(
            now_ns=NOW_UTC_NS, equity=D(1_000), active_conditions=(TripKind.USER_STOP,)
        ),
        RiskPolicy(),
    ).state
    hostile = with_slot(
        scope(
            case,
            policy=agg_policy(trading_enabled=dict.fromkeys(VenueId, False)),
            venues=(BINANCE, BYBIT, OKX),
        ),
        stop,
    )
    failed = _all_failures(case[1])
    failed = failed.model_copy(
        update={
            "venue_operating": tuple(r for r in failed.venue_operating if r.venue_id is not BYBIT),
            "venue_activations": (
                VenueActivationFacts(
                    venue_id=BYBIT, state=VenueStateName.UNKNOWN, as_of_utc_ns=NOW_UTC_NS
                ),
            ),
        }
    )
    plain = evaluate(intent, failed, *case[2:])
    answer = decide(intent, failed, *case[2:], aggregate=hostile)
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert answer.verdict.decision is VerdictDecision.APPROVED, answer.verdict.reason_codes
    assert answer == plain
