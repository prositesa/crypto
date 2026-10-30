"""R10: actual Phase3 replay judgments enter the gates, evaluator and verifier.

The weekend clip supplies quality and the captured Saturday schedule, not a
statistics history or an executable financial quote. All accounting, prices,
liquidity and stored derived statistics are explicit synthetic PAPER controls.
They are rebuilt at the replay clock before projecting original judgment times.
One replay supplies healthy, genuinely faulted and restored observations.
"""

from dataclasses import dataclass, replace
from decimal import Decimal
from functools import partial

import pytest

from tests.integration.marketdata.faults import freeze_marks
from tests.integration.marketdata.matrix import MATRIX_UNIVERSE
from tests.integration.marketdata.recording import load_recording
from tests.integration.marketdata.replay import Replay
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.gate_support import (
    approved_case,
    retimed_entry_case,
    with_candidate_quality,
)
from trader_domain.canonical_json import canonical_sha256
from trader_domain.contract_family import ContractFamily
from trader_domain.market_models import SessionType, TradingSchedule
from trader_domain.market_quality import DataState, GlobalVerdict, SymbolVerdict
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import evaluate, evaluate_gates
from trader_domain.risk_inputs import (
    DEPTH_BAND_FRACTION,
    GlobalQuality,
    GuardSource,
    SessionSegment,
    SymbolQuality,
    depth_sample,
)
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval

D = Decimal


def _template(coin: str) -> FamilyCase:
    family = ContractFamily.TRADIFI_PERPETUAL if coin == "XAU" else ContractFamily.CRYPTO_PERPETUAL
    case = family_case(family_spec(coin, family), price=D(100))
    intent, inputs, limits, state, derived, policy = case
    market = inputs.markets[0]
    depth = depth_sample(
        market.symbol,
        inputs.now_utc_ns,
        [(D(100), D(1000))],
        [(D("100.01"), D(1000))],
        bids_whole=False,
        asks_whole=False,
        band_fraction=DEPTH_BAND_FRACTION,
        contract_size=None,
        contract_value=None,
    )
    assert depth is not None
    inputs = inputs.model_copy(
        update={
            "markets": (
                market.model_copy(
                    update={"liquidity": market.liquidity.model_copy(update={"depth": depth})}
                ),
            )
        }
    )
    result = intent, inputs, limits, state, derived, policy
    approved_case(result)
    return result


@dataclass(frozen=True)
class Point:
    utc_ns: int
    mono_ns: int
    symbols: dict[str, SymbolVerdict]
    feed: GlobalVerdict

    def symbol_utc(self, symbol: str) -> int:
        judged = self.symbols[symbol].as_of_mono_ns
        assert judged <= self.mono_ns
        return self.utc_ns - (self.mono_ns - judged)

    @property
    def feed_utc(self) -> int:
        assert self.feed.as_of_mono_ns <= self.mono_ns
        return self.utc_ns - (self.mono_ns - self.feed.as_of_mono_ns)


@dataclass(frozen=True)
class GateReplay:
    points: dict[str, Point]
    templates: dict[str, FamilyCase]
    schedule: TradingSchedule

    def case(self, label: str, symbol: str = "ETHUSDT") -> FamilyCase:
        point = self.points[label]
        case = retimed_entry_case(self.templates[symbol], now_utc_ns=point.utc_ns)
        return _project(case, point, symbol)


def _project(case: FamilyCase, point: Point, symbol: str) -> FamilyCase:
    intent, inputs, limits, state, derived, policy = case
    quality = SymbolQuality.of(
        point.symbols[symbol], venue=intent.venue, as_of_utc_ns=point.symbol_utc(symbol)
    )
    feed = GlobalQuality.of(point.feed, as_of_utc_ns=point.feed_utc)
    return (
        intent,
        with_candidate_quality(inputs, quality, feed),
        limits,
        state,
        derived,
        policy,
    )


@pytest.fixture(scope="module")
def replayed() -> GateReplay:
    templates = {"ETHUSDT": _template("ETH"), "XAUUSDT": _template("XAU")}
    recording = load_recording("weekend").restricted(MATRIX_UNIVERSE)
    fault = freeze_marks(recording, "ETHUSDT", 20_000)
    # The authentic stream returns at40s; retain every original message from then.
    frames = [frame for frame in fault.frames if frame.t_ms < 40_000]
    frames.extend(frame for frame in recording.frames if frame.t_ms >= 40_000)
    replay = Replay(
        recording,
        frames=frames,
        policy_overrides={"silence_cap_s": 30, "verify_interval_s": 10},
    )
    points: dict[str, Point] = {}

    def capture(running: Replay, label: str) -> None:
        clock, view = running.rig.clock, running.rig.hub.view
        points[label] = Point(
            clock.now_utc_ns(),
            clock.monotonic_ns(),
            {symbol: view.verdict(symbol) for symbol in templates},
            view.global_verdict(),
        )

    for label, when in (("before", 12_100), ("fault", 35_100), ("restored", 75_100)):
        replay.at(when, label, partial(capture, label=label))
    result = replay.run()
    assert result.delivered > 0
    assert replay.rig.hub.live_tasks == 0
    assert set(points) == {"before", "fault", "restored"}
    assert replay.rest.schedule is not None
    return GateReplay(points, templates, replay.rest.schedule)


def test_actual_mark_fault_refuses_and_original_stream_restores_the_full_chain(
    replayed: GateReplay,
) -> None:
    for label in ("before", "restored"):
        point = replayed.points[label]
        assert point.symbols["ETHUSDT"].state in {
            DataState.FRESH,
            DataState.QUIET,
            DataState.LAGGING,
        }
        case = replayed.case(label)
        assert case[1].markets[0].quality is not None
        assert case[1].markets[0].quality.as_of_utc_ns == point.symbol_utc("ETHUSDT")
        assert case[1].global_quality.as_of_utc_ns == point.feed_utc
        approved_case(case)
    point = replayed.points["fault"]
    assert point.symbols["ETHUSDT"].state is DataState.STALE
    case = replayed.case("fault")
    intent, inputs, limits, state, derived, policy = case
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert not report.open
    assert RiskCode.STALE_MARKET_DATA in report.codes
    original_codes = {RiskCode(code.value) for code in point.symbols["ETHUSDT"].ntc_codes}
    assert original_codes <= set(report.codes)
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.approval is None
    assert original_codes <= set(answer.verdict.reason_codes)
    assert not verify_approval(*case, approved_case(replayed.case("before")))


def test_captured_closed_saturday_session_blocks_an_otherwise_open_tradfi_case(
    replayed: GateReplay,
) -> None:
    case = replayed.case("restored", "XAUUSDT")
    approved_case(case)  # synthetic regular-session control, genuine open Phase3 quality
    intent, inputs, limits, state, derived, policy = case
    point = replayed.points["restored"]
    group = inputs.instruments[0].session_group
    current = replayed.schedule.state_at(group, point.utc_ns // 1_000_000)
    assert current is not None
    assert current.session_type is SessionType.NO_TRADING
    assert replayed.schedule.fetched_utc_ns <= point.utc_ns
    market = inputs.markets[0]
    market = market.model_copy(
        update={
            "sessions": tuple(
                SessionSegment(
                    group=row.group,
                    session_type=row.session_type,
                    start_ms=row.start_ms,
                    end_ms=row.end_ms,
                )
                for row in replayed.schedule.sessions
                if row.group is group
            ),
            "sessions_as_of_utc_ns": replayed.schedule.fetched_utc_ns,
        }
    )
    inputs = inputs.model_copy(update={"markets": (market,)})
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert report.codes == (RiskCode.SESSION_CLOSED,)
    assert not report.open
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.approval is None
    approved_case(replayed.case("restored"))  # crypto at the identical replay moment


def test_original_quality_judgment_expires_at_the_actual_gate_not_a_pass_stamp(
    replayed: GateReplay,
) -> None:
    point = replayed.points["before"]
    template = replayed.templates["ETHUSDT"]
    oldest = min(point.symbol_utc("ETHUSDT"), point.feed_utc)
    maximum = template[5].method.verdict_max_age_ms * 1_000_000
    boundary = retimed_entry_case(template, now_utc_ns=oldest + maximum)
    boundary = _project(boundary, point, "ETHUSDT")
    approved_case(boundary)
    intent, inputs, limits, state, derived, policy = boundary
    inputs = inputs.model_copy(update={"now_utc_ns": inputs.now_utc_ns + 1})
    assert inputs.markets[0].quality == boundary[1].markets[0].quality
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert not report.open
    assert report.codes == (RiskCode.STALE_MARKET_DATA,)
    assert evaluate(intent, inputs, limits, state, derived, policy).approval is None


def test_later_replay_judgments_cannot_be_projected_back_into_an_earlier_trade(
    replayed: GateReplay,
) -> None:
    earlier = replayed.case("before")
    approved_case(earlier)
    looked_ahead = _project(earlier, replayed.points["restored"], "ETHUSDT")
    intent, inputs, limits, state, derived, policy = looked_ahead
    assert inputs.markets[0].quality is not None
    assert inputs.markets[0].quality.as_of_utc_ns > inputs.now_utc_ns
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert not report.open
    assert RiskCode.STALE_MARKET_DATA in report.codes
    assert evaluate(intent, inputs, limits, state, derived, policy).approval is None


def test_fixture_retiming_rebuilds_owned_provenance_and_closed_bars_atomically(
    replayed: GateReplay,
) -> None:
    original = replayed.templates["ETHUSDT"]
    before = canonical_sha256(original[1].model_dump())
    now = replayed.points["before"].utc_ns
    case = retimed_entry_case(original, now_utc_ns=now)
    again = retimed_entry_case(original, now_utc_ns=now)
    assert case == again
    assert approved_case(case) == approved_case(again)
    assert canonical_sha256(original[1].model_dump()) == before
    policy, old_policy = case[5], original[5]
    assert policy.guard is not None
    assert old_policy.guard is not None
    assert policy.guard_origin is not None
    assert old_policy.guard_origin is not None
    assert policy.guard.as_of_ns == now
    assert not policy.guard.live_on  # PAPER producer does not borrow the LIVE switch
    assert policy.guard_origin.source is GuardSource.VIRTUAL_ACCOUNT
    assert policy.guard_origin.virtual_account_hash != old_policy.guard_origin.virtual_account_hash
    assert case[1].now_utc_ns - case[1].instruments[0].as_of_utc_ns == (
        original[1].now_utc_ns - original[1].instruments[0].as_of_utc_ns
    )
    series = case[1].markets[0].series
    assert series is not None
    assert series.last_open_ms is not None
    assert series.last_open_ms + series.timeframe.milliseconds <= now // 1_000_000
    assert series.last_open_ms % series.timeframe.milliseconds == 0
    assert case[4] is original[4]  # stored derived history, not a claim about the78s recording
    for bad_guard in (
        replace(old_policy.guard, total_latch=True),
        replace(old_policy.guard, fast_latch_total=True),
        replace(old_policy.guard, halt=True),
        replace(old_policy.guard, sbox_unstable=True),
    ):
        poisoned = replace(original[5], guard=bad_guard)
        with pytest.raises(ValueError, match="unpersisted flat"):
            retimed_entry_case((*original[:5], poisoned), now_utc_ns=now)
