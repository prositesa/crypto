"""BT21e: the PaperGate (PAPER-forward evidence status) of one PAPER lineage.

Boundary goldens for every item (just below, at and just above its threshold), the exact
e-process and slippage arithmetic, the e-LOND threshold floor, HYPOTHETICAL rows that never count,
books that are never pooled, and the verdict invariants. The consistency fixtures come from the
real ``live_ladder.backtest_consistency`` and the evidence from the real
``paper_evidence.build_episodes``.

Lesson 81: every control is killed by a named mutant. The mutant tests at the end rewrite the REAL
source of one function of ``trader_domain.paper_gate`` in memory with exact anchors (the
``tests/unit/execution/two_leg_support.py`` install_mutant pattern: a missing or ambiguous anchor
is ``MutantNotAppliedError``, never an AssertionError) and put it in place with monkeypatch;
nothing on disk changes. Each one first runs its scenario on the real kernel (it passes), then on
the mutant, where one of the scenario's own assertions must fail. A mutant in
``NODE_SELECTED_MUTANTS`` selects a whole node: its selector, normalised through ``ast.unparse``,
names exactly one expression node of its function (``nodes_named``).
"""

import ast
import inspect
import math
import re
import textwrap
from collections.abc import Callable
from dataclasses import MISSING, FrozenInstanceError, fields, replace
from decimal import ROUND_DOWN, ROUND_HALF_EVEN, ROUND_UP, Decimal, localcontext
from fractions import Fraction
from functools import partial
from pathlib import Path
from types import FunctionType
from typing import Any, cast

import pytest

from trader_domain import paper_gate
from trader_domain.live_ladder import (
    ConsistencyAction,
    ConsistencyReason,
    ConsistencyResult,
    ConsistencyThresholds,
    ConsistencyVerdict,
    SampleSummary,
    backtest_consistency,
)
from trader_domain.paper_evidence import (
    EPISODE_BUCKET_MS,
    PaperEvidence,
    PaperOutcomeKind,
    PaperTrade,
    build_episodes,
    paper_days_between,
)
from trader_domain.paper_gate import (
    ELOND_MIN_THRESHOLD_TIMES_ALPHA,
    PAPER_GATE_ITEMS,
    PaperGateError,
    PaperGateFacts,
    PaperGateItem,
    PaperGateItemResult,
    PaperGateReason,
    PaperGateThresholds,
    PaperGateVerdict,
)
from trader_domain.paper_readiness import EXCHANGE_DAY_MS, ReadinessStatus
from trader_domain.risk_intent import RiskBook

HOUR = EPISODE_BUCKET_MS
DAY = EXCHANGE_DAY_MS
T0 = 1_700_000_000_000 // HOUR * HOUR  # the start of an exchange hour
PAPER = RiskBook.PAPER
PT, HYP = PaperOutcomeKind.PAPER_TRADE, PaperOutcomeKind.HYPOTHETICAL
PASS, FAIL, UNKNOWN = ReadinessStatus.PASS, ReadinessStatus.FAIL, ReadinessStatus.UNKNOWN
ITEM = PaperGateItem
R = PaperGateReason
ALPHA = Decimal("0.05")

THRESHOLDS = PaperGateThresholds(
    min_trades=100,
    min_n_eff=Decimal(80),
    min_days=14,
    min_regimes=2,
    eprocess_alpha=ALPHA,
    elond=True,
    slip_ratio_max=Decimal("1.5"),
)
"""The plan's values (BT21 Keys), passed explicitly: the module has no default."""
ABSOLUTE = replace(THRESHOLDS, elond=False)

_Z = ConsistencyThresholds(z_min=-2.33, min_n_eff=100)


def consistency(forward_mean: float, n_eff: float) -> ConsistencyResult:
    """The real producer: the forward sample against a backtest mean of 0.4 (s 1, n 100)."""
    return backtest_consistency(
        _Z,
        SampleSummary(mean=forward_mean, deviation=1.0, count=100),
        SampleSummary(mean=0.4, deviation=1.0, count=100),
        n_eff,
    )


CONSISTENT = consistency(0.5, 100.0)
INCONSISTENT = consistency(-0.5, 100.0)
UNDECIDED = consistency(-0.5, 50.0)
CONSISTENT_BELOW_ZERO = consistency(0.1, 100.0)  # z about -0.89: at or above z_min, below 0


def _without_z(forward: SampleSummary) -> ConsistencyResult:
    """The real producer on a forward sample that gives no z, against the backtest of
    ``consistency``."""
    backtest = SampleSummary(mean=0.4, deviation=1.0, count=100)
    return backtest_consistency(_Z, forward, backtest, 100.0)


TOO_SMALL = _without_z(SampleSummary(mean=0.5, deviation=1.0, count=1))
FLAT = backtest_consistency(
    _Z,
    SampleSummary(mean=0.5, deviation=0.0, count=100),
    SampleSummary(mean=0.4, deviation=0.0, count=100),
    100.0,
)
OVERFLOW = _without_z(SampleSummary(mean=0.5, deviation=1e200, count=100))  # s_f^2 is inf

PRODUCER_RESULTS: dict[str, tuple[ConsistencyResult, ConsistencyReason]] = {
    "consistent": (CONSISTENT, ConsistencyReason.Z_AT_OR_ABOVE_MIN),
    "consistent below zero": (CONSISTENT_BELOW_ZERO, ConsistencyReason.Z_AT_OR_ABOVE_MIN),
    "inconsistent": (INCONSISTENT, ConsistencyReason.Z_BELOW_MIN),
    "n_eff below min": (UNDECIDED, ConsistencyReason.N_EFF_BELOW_MIN),
    "sample too small": (TOO_SMALL, ConsistencyReason.SAMPLE_TOO_SMALL),
    "zero variance": (FLAT, ConsistencyReason.ZERO_VARIANCE),
    "not finite": (OVERFLOW, ConsistencyReason.NOT_FINITE),
}
"""What the real ``live_ladder.backtest_consistency`` gives, one result per reason."""

E_1E88 = Decimal((0, (1, *([0] * 100)), -12))
"""An e-value of 1e88 quantized at 1E-12 (the LE1 output form): 101 digits."""

LIMIT = paper_gate.DECIMAL_EXPONENT_LIMIT
E_AT_LIMIT = Decimal(f"1E+{LIMIT}")
"""Adjusted exponent LIMIT: the e-process takes its exact path."""
THRESHOLD_AT_LIMIT = Decimal(f"2E+{LIMIT}")
E_ABOVE = Decimal(f"1E+{LIMIT + 1}")
"""Adjusted exponent LIMIT + 1, the smallest e-value above the magnitude bound."""
E_ABOVE_LE1 = Decimal((0, (1, *([0] * (LIMIT + 13))), -12))
"""The same value in the LE1 output form (quantized to 1E-12)."""
E_GIGANTIC = Decimal("1E+999999999")
"""Above the bound by far: a Fraction of it would be an integer of a billion digits."""
LARGEST_THRESHOLD = Decimal((0, (9,) * (2 * LIMIT + 1), -LIMIT))
"""The largest e-LOND threshold the bounds admit: adjusted exponent LIMIT, the finest quantum."""
SMALLEST_ALPHA = Decimal(f"1E-{LIMIT}")
"""The smallest positive ``eprocess_alpha`` the quantum bound admits."""

# Exactness goldens: under a 28-digit context the products round onto the wrong side.
E_JUST_BELOW_20 = Decimal("19.99999999999999999999999999999")  # x 0.05 = 0.99...95 < 1
THRESHOLD_JUST_BELOW_40 = Decimal("39.99999999999999999999999999999")  # x 0.05 < 2
MODEL_JUST_ABOVE_2 = Decimal("2.000000000000000000000000000001")
PAPER_JUST_ABOVE_3 = Decimal("3.000000000000000000000000000001")  # < 1.5 x MODEL_JUST_ABOVE_2


def rows(
    count: int,
    *,
    last_ms: int = T0 + 14 * DAY,
    lineage: str = "lin-a",
    book: RiskBook = PAPER,
    kind: PaperOutcomeKind = PT,
) -> list[PaperTrade]:
    """``count`` rows of one lineage: ``count - 1`` in the first exchange hour, 1 at ``last_ms``."""
    stamps = [*(T0 + index for index in range(count - 1)), last_ms]
    return [
        PaperTrade(
            lineage_ref=lineage,
            source="rule-1",
            book=book,
            cluster_ref="cl-btc",
            symbol="BTCUSDT",
            trigger_exchange_ms=stamp,
            net_r=Decimal(1),
            kind=kind,
        )
        for stamp in stamps
    ]


def evidence(count: int = 100, *, last_ms: int = T0 + 14 * DAY) -> PaperEvidence:
    """PAPER evidence of ``lin-a`` through the real ``build_episodes``."""
    return build_episodes(rows(count, last_ms=last_ms), PAPER)


def facts(**changes: Any) -> PaperGateFacts:
    """Every input of ``lin-a`` exactly at its threshold under ``THRESHOLDS``; no champion."""
    base: dict[str, Any] = {
        "lineage_ref": "lin-a",
        "n_eff": Decimal(80),
        "distinct_regimes": 2,
        "e_value": Decimal(40),
        "elond_threshold": Decimal(40),
        "champion_ref": None,
        "vetoes_hold": None,
        "paired_lcb_r": None,
        "paper_slippage_bps": Decimal(3),
        "model_slippage_bps": Decimal(2),
        "protection_incidents": 0,
        "consistency": CONSISTENT,
    }
    base.update(changes)
    return PaperGateFacts(**base)


def judge(
    gate_facts: PaperGateFacts | None = None,
    *,
    book_evidence: PaperEvidence | None = None,
    thresholds: PaperGateThresholds = THRESHOLDS,
    lineage: str = "lin-a",
) -> PaperGateVerdict:
    """The kernel through its module attribute, so an installed mutant is the one called. The
    default facts are those of the judged lineage."""
    return paper_gate.evaluate_paper_gate(
        evidence() if book_evidence is None else book_evidence,
        lineage,
        facts(lineage_ref=lineage) if gate_facts is None else gate_facts,
        thresholds,
    )


def outcome(verdict: PaperGateVerdict, item: PaperGateItem) -> tuple[ReadinessStatus, R]:
    (result,) = [entry for entry in verdict.items if entry.item is item]
    return result.status, result.reason


# --- the fixtures are what the real producers give ---------------------------------------------


def test_the_fixtures_come_from_the_real_producers() -> None:
    assert (CONSISTENT.verdict, CONSISTENT.action) == (
        ConsistencyVerdict.CONSISTENT,
        ConsistencyAction.NONE,
    )
    assert (INCONSISTENT.verdict, INCONSISTENT.action) == (
        ConsistencyVerdict.BACKTEST_INCONSISTENT,
        ConsistencyAction.THROTTLE,
    )
    assert (UNDECIDED.verdict, UNDECIDED.reason) == (
        ConsistencyVerdict.UNKNOWN,
        ConsistencyReason.N_EFF_BELOW_MIN,
    )
    (lineage,) = evidence().lineages
    assert (lineage.trade_count, lineage.episode_count, lineage.paper_days) == (100, 2, 14)
    assert [episode.trade_count for episode in lineage.episodes] == [99, 1]
    assert CONSISTENT_BELOW_ZERO.z is not None
    assert CONSISTENT_BELOW_ZERO.z < 0


@pytest.mark.parametrize("name", sorted(PRODUCER_RESULTS))
def test_every_result_the_producer_gives_is_accepted(name: str) -> None:
    result, reason = PRODUCER_RESULTS[name]
    assert result.reason is reason
    assert (result.z is None) is (reason in paper_gate._NO_Z_REASONS)
    assert facts(consistency=result).consistency is result


def test_the_producer_results_cover_every_reason() -> None:
    reasons = {reason for _result, reason in PRODUCER_RESULTS.values()}
    assert reasons == set(ConsistencyReason)
    without_z = {reason for result, reason in PRODUCER_RESULTS.values() if result.z is None}
    assert (
        without_z
        == paper_gate._NO_Z_REASONS
        == {
            ConsistencyReason.SAMPLE_TOO_SMALL,
            ConsistencyReason.ZERO_VARIANCE,
            ConsistencyReason.NOT_FINITE,
        }
    )


# --- the whole gate, its order and its shape ---------------------------------------------------


def test_every_item_passes_exactly_at_its_threshold() -> None:
    verdict = judge()
    assert tuple(entry.item for entry in verdict.items) == PAPER_GATE_ITEMS
    assert [outcome(verdict, item) for item in PAPER_GATE_ITEMS] == (
        [(PASS, R.MET)] * 5 + [(PASS, R.NOT_REQUIRED)] + [(PASS, R.MET)] * 3
    )
    assert verdict.overall is PASS
    assert verdict.throttle is False
    assert verdict.lineage_ref == "lin-a"


def test_the_item_order_is_fixed() -> None:
    assert [item.value for item in PAPER_GATE_ITEMS] == [
        "TRADES",
        "N_EFF",
        "PAPER_DAYS",
        "REGIMES",
        "E_PROCESS",
        "CHAMPION",
        "SLIPPAGE",
        "PROTECTION_INCIDENTS",
        "BACKTEST_CONSISTENCY",
    ]


def test_the_verdict_is_data_with_no_lock_field() -> None:
    assert [field.name for field in fields(PaperGateVerdict)] == [
        "lineage_ref",
        "items",
        "overall",
        "throttle",
    ]


# --- boundary goldens, one item at a time ------------------------------------------------------


@pytest.mark.parametrize(("count", "status"), [(99, FAIL), (100, PASS), (101, PASS)])
def test_trades_boundary(count: int, status: ReadinessStatus) -> None:
    verdict = judge(book_evidence=evidence(count))
    assert outcome(verdict, ITEM.TRADES)[0] is status
    assert verdict.overall is status


@pytest.mark.parametrize(
    ("last_ms", "days", "status"),
    [(T0 + 14 * DAY - 1, 13, FAIL), (T0 + 14 * DAY, 14, PASS), (T0 + 15 * DAY, 15, PASS)],
)
def test_paper_days_boundary_on_the_exchange_clock(
    last_ms: int, days: int, status: ReadinessStatus
) -> None:
    book = evidence(last_ms=last_ms)
    assert book.lineages[0].paper_days == days
    verdict = judge(book_evidence=book)
    assert outcome(verdict, ITEM.PAPER_DAYS)[0] is status
    assert verdict.overall is status


@pytest.mark.parametrize(
    ("n_eff", "status"), [("79.999999999999", FAIL), ("80", PASS), ("80.000000000001", PASS)]
)
def test_n_eff_boundary(n_eff: str, status: ReadinessStatus) -> None:
    verdict = judge(facts(n_eff=Decimal(n_eff)))
    assert outcome(verdict, ITEM.N_EFF)[0] is status
    assert verdict.overall is status


@pytest.mark.parametrize(("regimes", "status"), [(1, FAIL), (2, PASS), (3, PASS)])
def test_regimes_boundary(regimes: int, status: ReadinessStatus) -> None:
    verdict = judge(facts(distinct_regimes=regimes))
    assert outcome(verdict, ITEM.REGIMES)[0] is status
    assert verdict.overall is status


@pytest.mark.parametrize(
    ("e_value", "status"),
    [("19.99", FAIL), ("20", PASS), ("20.01", PASS), (str(E_JUST_BELOW_20), FAIL)],
)
def test_absolute_e_process_boundary_is_exact(e_value: str, status: ReadinessStatus) -> None:
    verdict = judge(facts(e_value=Decimal(e_value), elond_threshold=None), thresholds=ABSOLUTE)
    assert outcome(verdict, ITEM.E_PROCESS)[0] is status
    assert verdict.overall is status


@pytest.mark.parametrize(
    ("e_value", "threshold", "status"),
    [
        ("39.99", "40", FAIL),
        ("40", "40", PASS),
        ("40.01", "40", PASS),
        ("119.99", "120", FAIL),
        ("120", "120", PASS),
        ("120.01", "120", PASS),
    ],
)
def test_elond_e_process_boundary(e_value: str, threshold: str, status: ReadinessStatus) -> None:
    verdict = judge(facts(e_value=Decimal(e_value), elond_threshold=Decimal(threshold)))
    assert outcome(verdict, ITEM.E_PROCESS)[0] is status
    assert verdict.overall is status


def test_elond_without_its_threshold_is_unknown_unless_the_absolute_test_fails() -> None:
    unmeasured = judge(facts(e_value=Decimal(50), elond_threshold=None))
    assert outcome(unmeasured, ITEM.E_PROCESS) == (UNKNOWN, R.NOT_MEASURED)
    failed = judge(facts(e_value=Decimal(19), elond_threshold=None))
    assert outcome(failed, ITEM.E_PROCESS) == (FAIL, R.NOT_MET)


@pytest.mark.parametrize(
    ("champion", "vetoes", "lcb", "expected"),
    [
        (None, None, None, (PASS, R.NOT_REQUIRED)),
        ("champ-1", True, "0.000001", (PASS, R.MET)),
        ("champ-1", True, "0", (FAIL, R.NOT_MET)),
        ("champ-1", True, "-0.000001", (FAIL, R.NOT_MET)),
        ("champ-1", False, "1", (FAIL, R.NOT_MET)),
        ("champ-1", False, None, (FAIL, R.NOT_MET)),
        ("champ-1", None, "-1", (FAIL, R.NOT_MET)),
        ("champ-1", None, "1", (UNKNOWN, R.NOT_MEASURED)),
        ("champ-1", True, None, (UNKNOWN, R.NOT_MEASURED)),
        ("champ-1", None, None, (UNKNOWN, R.NOT_MEASURED)),
    ],
)
def test_champion_item(
    champion: str | None,
    vetoes: bool | None,
    lcb: str | None,
    expected: tuple[ReadinessStatus, R],
) -> None:
    gate_facts = facts(
        champion_ref=champion,
        vetoes_hold=vetoes,
        paired_lcb_r=None if lcb is None else Decimal(lcb),
    )
    verdict = judge(gate_facts)
    assert outcome(verdict, ITEM.CHAMPION) == expected
    assert verdict.overall is expected[0]


@pytest.mark.parametrize(
    ("paper_bps", "model_bps", "status"),
    [
        ("2.999999999999", "2", PASS),
        ("3", "2", PASS),
        ("3.000000000001", "2", FAIL),
        ("-1", "2", PASS),
        ("0.000001", "0", FAIL),
        (str(PAPER_JUST_ABOVE_3), str(MODEL_JUST_ABOVE_2), PASS),
    ],
)
def test_slippage_boundary_is_exact(
    paper_bps: str, model_bps: str, status: ReadinessStatus
) -> None:
    gate_facts = facts(paper_slippage_bps=Decimal(paper_bps), model_slippage_bps=Decimal(model_bps))
    verdict = judge(gate_facts)
    assert outcome(verdict, ITEM.SLIPPAGE)[0] is status
    assert verdict.overall is status


@pytest.mark.parametrize(
    ("incidents", "expected"),
    [(0, (PASS, R.MET)), (1, (FAIL, R.NOT_MET)), (None, (UNKNOWN, R.NOT_MEASURED))],
)
def test_protection_incidents_item(
    incidents: int | None, expected: tuple[ReadinessStatus, R]
) -> None:
    verdict = judge(facts(protection_incidents=incidents))
    assert outcome(verdict, ITEM.PROTECTION_INCIDENTS) == expected
    assert verdict.overall is expected[0]


@pytest.mark.parametrize(
    ("result", "expected", "throttle"),
    [
        (CONSISTENT, (PASS, R.MET), False),
        (INCONSISTENT, (FAIL, R.BACKTEST_INCONSISTENT), True),
        (UNDECIDED, (UNKNOWN, R.INCONCLUSIVE), False),
        (None, (UNKNOWN, R.NOT_MEASURED), False),
    ],
)
def test_backtest_consistency_item_and_throttle(
    result: ConsistencyResult | None, expected: tuple[ReadinessStatus, R], throttle: bool
) -> None:
    verdict = judge(facts(consistency=result))
    assert outcome(verdict, ITEM.BACKTEST_CONSISTENCY) == expected
    assert verdict.throttle is throttle
    assert verdict.overall is expected[0]


# --- UNKNOWN never passes; FAIL wins over UNKNOWN ----------------------------------------------


@pytest.mark.parametrize(
    ("change", "item"),
    [
        ({"n_eff": None}, ITEM.N_EFF),
        ({"distinct_regimes": None}, ITEM.REGIMES),
        ({"e_value": None}, ITEM.E_PROCESS),
        ({"elond_threshold": None, "e_value": Decimal(50)}, ITEM.E_PROCESS),
        ({"champion_ref": "champ-1", "paired_lcb_r": Decimal(1)}, ITEM.CHAMPION),
        ({"paper_slippage_bps": None}, ITEM.SLIPPAGE),
        ({"model_slippage_bps": None}, ITEM.SLIPPAGE),
        ({"protection_incidents": None}, ITEM.PROTECTION_INCIDENTS),
        ({"consistency": None}, ITEM.BACKTEST_CONSISTENCY),
    ],
)
def test_a_value_not_measured_is_unknown_and_never_passes(
    change: dict[str, Any], item: PaperGateItem
) -> None:
    verdict = judge(facts(**change))
    assert outcome(verdict, item) == (UNKNOWN, R.NOT_MEASURED)
    assert [entry.item for entry in verdict.items if entry.status is not PASS] == [item]
    assert verdict.overall is UNKNOWN


def test_a_failed_item_wins_over_an_unknown_one() -> None:
    verdict = judge(facts(n_eff=None, protection_incidents=1))
    assert outcome(verdict, ITEM.N_EFF)[0] is UNKNOWN
    assert verdict.overall is FAIL


# --- HYPOTHETICAL rows and episodes never count as paper trades --------------------------------


def test_a_hypothetical_row_never_counts_toward_trades() -> None:
    shadow = rows(1, kind=HYP)
    short = build_episodes([*rows(99), *shadow], PAPER)
    assert short.excluded_hypothetical == 1
    assert short.lineages[0].trade_count == 99
    assert outcome(judge(book_evidence=short), ITEM.TRADES) == (FAIL, R.NOT_MET)
    full = build_episodes([*rows(100), *shadow], PAPER)
    assert outcome(judge(book_evidence=full), ITEM.TRADES) == (PASS, R.MET)


def test_a_hypothetical_row_never_extends_the_paper_days() -> None:
    late_shadow = rows(1, last_ms=T0 + 30 * DAY, kind=HYP)
    book = build_episodes([*rows(100, last_ms=T0 + 13 * DAY), *late_shadow], PAPER)
    assert book.lineages[0].paper_days == 13
    assert outcome(judge(book_evidence=book), ITEM.PAPER_DAYS) == (FAIL, R.NOT_MET)


def test_trades_count_trades_not_episodes() -> None:
    book = evidence(100)
    lineage = book.lineages[0]
    assert (lineage.trade_count, lineage.episode_count) == (100, 2)
    assert outcome(judge(book_evidence=book), ITEM.TRADES) == (PASS, R.MET)


# --- books are never pooled; one lineage at a time ---------------------------------------------


@pytest.mark.parametrize("book", [RiskBook.LIVE, RiskBook.BACKTEST, RiskBook.SIMULATION])
def test_evidence_of_another_book_is_refused_not_filtered(book: RiskBook) -> None:
    other = build_episodes(rows(100, book=book), book)
    gate_facts = facts()
    with pytest.raises(PaperGateError, match=r"books are never pooled"):
        paper_gate.evaluate_paper_gate(other, "lin-a", gate_facts, THRESHOLDS)


def test_an_unknown_lineage_is_refused() -> None:
    book = evidence()
    gate_facts = facts()
    with pytest.raises(PaperGateError, match=r"unknown lineage_ref"):
        paper_gate.evaluate_paper_gate(book, "lin-z", gate_facts, THRESHOLDS)


def test_each_lineage_is_judged_on_its_own_counts() -> None:
    book = build_episodes([*rows(100), *rows(50, lineage="lin-b")], PAPER)
    assert outcome(judge(book_evidence=book, lineage="lin-a"), ITEM.TRADES)[0] is PASS
    other = judge(book_evidence=book, lineage="lin-b")
    assert outcome(other, ITEM.TRADES)[0] is FAIL
    assert other.lineage_ref == "lin-b"


def test_facts_of_another_lineage_are_refused() -> None:
    book = build_episodes([*rows(100), *rows(100, lineage="lin-b")], PAPER)
    foreign = facts(lineage_ref="lin-b")
    with pytest.raises(PaperGateError, match=r"another lineage"):
        paper_gate.evaluate_paper_gate(book, "lin-a", foreign, THRESHOLDS)
    # Controls: the same facts judge their own lineage, and lin-a's own facts judge lin-a.
    assert paper_gate.evaluate_paper_gate(book, "lin-b", foreign, THRESHOLDS).overall is PASS
    own = facts()
    assert paper_gate.evaluate_paper_gate(book, "lin-a", own, THRESHOLDS).overall is PASS


def _forged(base: PaperEvidence | None = None, **changes: Any) -> PaperEvidence:
    """The one lineage of ``base`` (``evidence()`` by default) with ``changes`` written AFTER its
    constructor (``object.__setattr__``): ``LineageEvidence`` refuses them in its own
    constructor, so here only the gate's boundary check can see them."""
    (lineage,) = (evidence() if base is None else base).lineages
    copy = replace(lineage)
    for name, value in changes.items():
        object.__setattr__(copy, name, value)
    return PaperEvidence(book=PAPER, lineages=(copy,), excluded_hypothetical=0)


def _foreign_episode() -> PaperEvidence:
    (lineage,) = evidence().lineages
    first, *others = lineage.episodes
    return _forged(episodes=(replace(first, lineage_ref="lin-b"), *others))


def _negative_episode_count() -> PaperEvidence:
    """Episode counts (150, -50) in place of (99, 1): their sum is still the 100 trades."""
    (lineage,) = evidence().lineages
    episodes = tuple(replace(episode) for episode in lineage.episodes)
    for episode, count in zip(episodes, (150, -50), strict=True):
        object.__setattr__(episode, "trade_count", count)
    return _forged(episodes=episodes)


def test_the_new_forgeries_pass_the_old_count_and_day_checks() -> None:
    """The two r3a findings: each forgery agrees with every check the gate had before."""
    (stretched,) = cast("PaperEvidence", EVIDENCE_FORGERIES["a stretched span"]()).lineages
    assert stretched.paper_days == paper_days_between(
        stretched.first_exchange_ms, stretched.last_exchange_ms
    )
    assert stretched.paper_days == 30
    (negative,) = _negative_episode_count().lineages
    assert negative.trade_count == sum(episode.trade_count for episode in negative.episodes)
    assert negative.episode_count == len(negative.episodes)


def _after(record: PaperEvidence, /, **changes: Any) -> PaperEvidence:
    """``record`` with ``changes`` written AFTER its constructor (``object.__setattr__``):
    ``PaperEvidence`` refuses them in its own constructor, so here only the gate's boundary
    checks can see them."""
    for name, value in changes.items():
        object.__setattr__(record, name, value)
    return record


def _two_lineages() -> PaperEvidence:
    """lin-a and lin-b, 100 trades each, through the real ``build_episodes``."""
    return build_episodes([*rows(100), *rows(100, lineage="lin-b")], PAPER)


def _twice() -> PaperEvidence:
    book = evidence()
    return _after(book, lineages=book.lineages * 2)


def _listed() -> PaperEvidence:
    book = evidence()
    return _after(book, lineages=list(book.lineages))


def _out_of_order() -> PaperEvidence:
    book = _two_lineages()
    return _after(book, lineages=book.lineages[::-1])


def _unhashable_ref() -> PaperEvidence:
    """lin-b's ref forged to a list after every constructor: not text, and unhashable."""
    book = _two_lineages()
    object.__setattr__(book.lineages[1], "lineage_ref", ["lin-b"])
    return book


EVIDENCE_FORGERIES: dict[str, Callable[[], object]] = {
    "paper days off the span": lambda: _forged(paper_days=30),
    "paper days as a bool": lambda: _forged(evidence(last_ms=T0 + DAY), paper_days=True),
    "a stretched span": lambda: _forged(last_exchange_ms=T0 + 30 * DAY, paper_days=30),
    "a negative episode count": _negative_episode_count,
    "no episodes": lambda: _forged(
        episodes=(), trade_count=0, episode_count=0, episode_values=(), episode_clusters=()
    ),
    "trades off the episodes": lambda: _forged(trade_count=500),
    "episode count off the episodes": lambda: _forged(episode_count=1),
    "an episode of another lineage": _foreign_episode,
    "a reversed span": lambda: _forged(first_exchange_ms=T0 + 20 * DAY),
    "a lineage twice": _twice,
    "a list of lineages": _listed,
    "the book as text": lambda: _after(evidence(), book="PAPER"),
    "a lineage, not evidence": lambda: evidence().lineages[0],
    "lineages out of order": _out_of_order,
    "a negative excluded count": lambda: _after(evidence(), excluded_hypothetical=-1),
    "an excluded count as a bool": lambda: _after(evidence(), excluded_hypothetical=True),
    "an unhashable lineage ref": _unhashable_ref,
}


@pytest.mark.parametrize("name", sorted(EVIDENCE_FORGERIES))
def test_forged_evidence_is_refused(name: str) -> None:
    gate_facts = facts()
    accepted = paper_gate.evaluate_paper_gate(_forged(), "lin-a", gate_facts, THRESHOLDS)
    assert accepted.overall is PASS  # the unforged copy passes: the refusal is the forgery's
    forged = cast("Any", EVIDENCE_FORGERIES[name]())
    with pytest.raises(PaperGateError):
        paper_gate.evaluate_paper_gate(forged, "lin-a", gate_facts, THRESHOLDS)


def test_the_evidence_forgeries_pass_their_own_constructors_first() -> None:
    """Each PaperEvidence forgery is written after a genuine record was constructed: the same
    values handed to the constructor are refused there already."""
    book = _two_lineages()
    assert [lineage.lineage_ref for lineage in book.lineages] == ["lin-a", "lin-b"]
    with pytest.raises(ValueError, match=r"ordered by lineage_ref"):
        replace(book, lineages=book.lineages[::-1])
    with pytest.raises(ValueError, match=r"excluded_hypothetical must be"):
        replace(book, excluded_hypothetical=-1)
    with pytest.raises(ValueError, match=r"tuple of LineageEvidence"):
        replace(book, lineages=cast("Any", list(book.lineages)))


def test_a_forged_unhashable_evidence_ref_is_a_gate_error_not_a_type_error() -> None:
    gate_facts = facts()
    with pytest.raises(PaperGateError, match=r"evidence lineage_ref must be"):
        paper_gate.evaluate_paper_gate(_unhashable_ref(), "lin-a", gate_facts, THRESHOLDS)
    # Control: the same evidence before the forgery judges lin-a.
    healthy = paper_gate.evaluate_paper_gate(_two_lineages(), "lin-a", gate_facts, THRESHOLDS)
    assert healthy.overall is PASS


@pytest.mark.parametrize("lineage", [None, "", "lin a", 7])
def test_the_lineage_ref_argument_is_text(lineage: object) -> None:
    book, gate_facts = evidence(), facts()
    with pytest.raises(PaperGateError):
        paper_gate.evaluate_paper_gate(book, cast("Any", lineage), gate_facts, THRESHOLDS)


# --- e-LOND thresholds -------------------------------------------------------------------------


def test_every_elond_threshold_is_at_least_two_over_alpha() -> None:
    alpha = Fraction(ALPHA)
    computed = [1 / (alpha * Fraction(1, j * (j + 1))) for j in range(1, 5)]
    assert computed == [40, 120, 240, 400]  # C14 thresholds at alpha 0.05, no discovery
    for j in range(1, 60):
        for discoveries in range(j):
            alpha_j = alpha * Fraction(1, j * (j + 1)) * (discoveries + 1)
            assert (1 / alpha_j) * alpha >= ELOND_MIN_THRESHOLD_TIMES_ALPHA


@pytest.mark.parametrize("threshold", ["40", "120", "240", "400"])
def test_the_c14_elond_thresholds_are_accepted(threshold: str) -> None:
    bound = Decimal(threshold)
    at = judge(facts(e_value=bound, elond_threshold=bound))
    below = judge(facts(e_value=bound - Decimal("0.01"), elond_threshold=bound))
    assert outcome(at, ITEM.E_PROCESS) == (PASS, R.MET)
    assert outcome(below, ITEM.E_PROCESS) == (FAIL, R.NOT_MET)


@pytest.mark.parametrize("threshold", ["39.99", str(THRESHOLD_JUST_BELOW_40), "20", "1"])
def test_an_elond_threshold_below_two_over_alpha_is_refused(threshold: str) -> None:
    book, gate_facts = evidence(), facts(elond_threshold=Decimal(threshold))
    with pytest.raises(PaperGateError, match=r"2/alpha"):
        paper_gate.evaluate_paper_gate(book, "lin-a", gate_facts, THRESHOLDS)


def test_an_elond_threshold_without_elond_is_refused() -> None:
    book, gate_facts = evidence(), facts(elond_threshold=Decimal(40))
    with pytest.raises(PaperGateError, match=r"promo\.paper\.elond is false"):
        paper_gate.evaluate_paper_gate(book, "lin-a", gate_facts, ABSOLUTE)


# --- the verdict cannot be forged --------------------------------------------------------------


def _swap(
    verdict: PaperGateVerdict, item: PaperGateItem, status: ReadinessStatus, reason: R
) -> tuple[PaperGateItemResult, ...]:
    return tuple(
        PaperGateItemResult(item, status, reason) if entry.item is item else entry
        for entry in verdict.items
    )


VERDICT_FORGERIES: dict[str, Callable[[PaperGateVerdict], dict[str, Any]]] = {
    "reordered": lambda good: {"items": tuple(reversed(good.items))},
    "an item omitted": lambda good: {"items": good.items[:-1]},
    "an item twice": lambda good: {"items": (*good.items, good.items[0])},
    "a list of items": lambda good: {"items": list(good.items)},
    "overall FAIL over passing items": lambda _good: {"overall": FAIL},
    "overall as text": lambda _good: {"overall": "PASS"},
    "throttle without inconsistency": lambda _good: {"throttle": True},
    "throttle as an int": lambda _good: {"throttle": 0},
    "NOT_REQUIRED on TRADES": lambda good: {
        "items": _swap(good, ITEM.TRADES, PASS, R.NOT_REQUIRED)
    },
    "BACKTEST_INCONSISTENT on SLIPPAGE": lambda good: {
        "items": _swap(good, ITEM.SLIPPAGE, FAIL, R.BACKTEST_INCONSISTENT),
        "overall": FAIL,
    },
    "INCONCLUSIVE on N_EFF": lambda good: {
        "items": _swap(good, ITEM.N_EFF, UNKNOWN, R.INCONCLUSIVE),
        "overall": UNKNOWN,
    },
    "a reason of another status": lambda good: {"items": _swap(good, ITEM.N_EFF, PASS, R.NOT_MET)},
    "consistency failed without throttle": lambda good: {
        "items": _swap(good, ITEM.BACKTEST_CONSISTENCY, FAIL, R.BACKTEST_INCONSISTENT),
        "overall": FAIL,
    },
    "a lineage ref with a space": lambda _good: {"lineage_ref": "lin a"},
}


@pytest.mark.parametrize("name", sorted(VERDICT_FORGERIES))
def test_a_verdict_cannot_be_forged(name: str) -> None:
    good = judge()
    assert replace(good) == good  # the genuine record is accepted as it is
    changes = VERDICT_FORGERIES[name](good)
    with pytest.raises(PaperGateError):
        replace(good, **changes)


def test_a_genuine_throttled_verdict_is_accepted_as_it_is() -> None:
    throttled = judge(facts(consistency=INCONSISTENT))
    assert replace(throttled) == throttled
    assert throttled.throttle is True


@pytest.mark.parametrize("field", ["item", "status", "reason"])
def test_an_item_result_carries_its_own_enums(field: str) -> None:
    genuine = PaperGateItemResult(ITEM.TRADES, PASS, R.MET)
    plain_text: Any = {"item": "TRADES", "status": "PASS", "reason": "MET"}[field]
    with pytest.raises(PaperGateError):
        replace(genuine, **{field: plain_text})


# --- input records -----------------------------------------------------------------------------


def test_thresholds_have_no_default_and_name_their_keys() -> None:
    assert all(
        field.default is MISSING and field.default_factory is MISSING
        for field in fields(PaperGateThresholds)
    )
    assert [field.name for field in fields(PaperGateThresholds)] == [
        "min_trades",
        "min_n_eff",
        "min_days",
        "min_regimes",
        "eprocess_alpha",
        "elond",
        "slip_ratio_max",
    ]


def test_zero_thresholds_are_accepted() -> None:
    lowest = replace(
        THRESHOLDS, min_trades=0, min_n_eff=Decimal(0), min_days=0, min_regimes=0, elond=False
    )
    verdict = judge(
        facts(n_eff=Decimal(0), distinct_regimes=0, elond_threshold=None), thresholds=lowest
    )
    assert verdict.overall is PASS


@pytest.mark.parametrize(
    "changes",
    [
        {"min_trades": -1},
        {"min_trades": True},
        {"min_trades": 100.0},
        {"min_days": None},
        {"min_regimes": 10**13},
        {"min_n_eff": 80},
        {"min_n_eff": Decimal(-1)},
        {"min_n_eff": Decimal("NaN")},
        {"eprocess_alpha": Decimal(0)},
        {"eprocess_alpha": Decimal(1)},
        {"eprocess_alpha": Decimal("-0.05")},
        {"eprocess_alpha": 0.05},
        {"eprocess_alpha": None},
        {"elond": "true"},
        {"elond": 1},
        {"elond": None},
        {"slip_ratio_max": Decimal(0)},
        {"slip_ratio_max": Decimal("-1.5")},
        {"slip_ratio_max": Decimal("Infinity")},
        {"slip_ratio_max": Decimal("1E+1001")},
    ],
)
def test_invalid_thresholds_are_refused(changes: dict[str, Any]) -> None:
    with pytest.raises(PaperGateError):
        replace(THRESHOLDS, **changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"n_eff": Decimal(-1)},
        {"n_eff": 80},
        {"n_eff": Decimal("sNaN")},
        {"n_eff": Decimal("1E+1001")},
        {"n_eff": Decimal((0, (1, 1, 1), -1001))},
        {"lineage_ref": ""},
        {"lineage_ref": "lin a"},
        {"lineage_ref": None},
        {"lineage_ref": 7},
        {"distinct_regimes": -1},
        {"distinct_regimes": True},
        {"e_value": Decimal(-1)},
        {"e_value": 40.0},
        {"e_value": Decimal(1).scaleb(-1001)},
        {"elond_threshold": Decimal(0)},
        {"elond_threshold": Decimal(-40)},
        {"champion_ref": ""},
        {"champion_ref": "champ 1"},
        {"champion_ref": 7},
        {"vetoes_hold": True},
        {"paired_lcb_r": Decimal(1)},
        {"champion_ref": "champ-1", "vetoes_hold": "yes"},
        {"champion_ref": "champ-1", "paired_lcb_r": 0.5},
        {"paper_slippage_bps": 3.0},
        {"model_slippage_bps": Decimal(-1)},
        {"protection_incidents": -1},
        {"protection_incidents": False},
        {"consistency": "CONSISTENT"},
    ],
)
def test_invalid_facts_are_refused(changes: dict[str, Any]) -> None:
    with pytest.raises(PaperGateError):
        facts(**changes)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("n_eff", Decimal("1E+1001"), r"magnitude bound"),
        ("n_eff", Decimal("0E+1001"), r"magnitude bound"),
        ("elond_threshold", Decimal("1E+1001"), r"magnitude bound"),
        ("paper_slippage_bps", Decimal("1E+1001"), r"magnitude bound"),
        # A zero above the bound is not large: the one exception is a POSITIVE e-value.
        ("e_value", Decimal("0E+1001"), r"magnitude bound"),
        ("e_value", Decimal("-1E+1001"), r"at least 0"),
        ("e_value", Decimal((0, (1,) * 2003, -1001)), r"quantum bound"),  # above, but too fine
        ("e_value", Decimal("Infinity"), r"finite Decimal"),
        ("e_value", Decimal("1E-1001"), r"quantum bound"),
        ("e_value", Decimal("0E-1001"), r"quantum bound"),
        ("e_value", Decimal((0, (1, 1, 1), -1001)), r"quantum bound"),
    ],
)
def test_a_decimal_outside_the_bounds_is_refused(field: str, value: Decimal, message: str) -> None:
    changes: dict[str, Any] = {field: value}
    with pytest.raises(PaperGateError, match=message):
        facts(**changes)


@pytest.mark.parametrize(
    "value",
    [
        Decimal("1E+1000"),
        Decimal("1E-1000"),
        E_1E88,
        Decimal("1" * 101),
        Decimal((0, (9,) * 2001, -1000)),  # the most digits the two bounds allow
    ],
)
def test_a_large_well_formed_decimal_is_accepted(value: Decimal) -> None:
    assert facts(n_eff=value, e_value=value).e_value == value


@pytest.mark.parametrize(
    ("e_value", "threshold", "status"),
    [
        (E_AT_LIMIT, THRESHOLD_AT_LIMIT, FAIL),  # adjusted LIMIT: the exact path, below it
        (THRESHOLD_AT_LIMIT, THRESHOLD_AT_LIMIT, PASS),
        (E_ABOVE, LARGEST_THRESHOLD, PASS),  # adjusted LIMIT + 1: judged PASS, not refused
        (E_ABOVE_LE1, LARGEST_THRESHOLD, PASS),
    ],
)
def test_the_e_value_boundary_at_the_magnitude_bound(
    e_value: Decimal, threshold: Decimal, status: ReadinessStatus
) -> None:
    assert E_AT_LIMIT.adjusted() == THRESHOLD_AT_LIMIT.adjusted() == LIMIT
    assert E_ABOVE.adjusted() == E_ABOVE_LE1.adjusted() == LIMIT + 1
    assert E_ABOVE_LE1.as_tuple().exponent == -12
    verdict = judge(facts(e_value=e_value, elond_threshold=threshold))
    assert outcome(verdict, ITEM.E_PROCESS)[0] is status
    assert verdict.overall is status


def test_the_above_bound_derivation_holds_at_the_extreme_bounds() -> None:
    """The bounds the derivation reads, at their extremes: the smallest alpha and the largest
    e-LOND threshold the gate admits (one step past each is refused), and the smallest e-value
    above the bound meets both tests against them exactly."""
    assert SMALLEST_ALPHA.as_tuple().exponent == -LIMIT
    assert LARGEST_THRESHOLD.adjusted() == LIMIT
    assert replace(ABSOLUTE, eprocess_alpha=SMALLEST_ALPHA).eprocess_alpha == SMALLEST_ALPHA
    with pytest.raises(PaperGateError, match=r"quantum bound"):
        replace(ABSOLUTE, eprocess_alpha=Decimal(f"9E-{LIMIT + 1}"))
    assert facts(elond_threshold=LARGEST_THRESHOLD).elond_threshold == LARGEST_THRESHOLD
    with pytest.raises(PaperGateError, match=r"magnitude bound"):
        facts(elond_threshold=Decimal(f"1E+{LIMIT + 1}"))
    smallest_above = Fraction(E_ABOVE)
    assert smallest_above == 10 ** (LIMIT + 1)
    assert smallest_above * Fraction(SMALLEST_ALPHA) >= 1
    assert smallest_above > Fraction(LARGEST_THRESHOLD)


def test_an_e_value_above_the_bound_is_judged_pass_without_a_fraction() -> None:
    scenario_an_e_value_above_the_bound_is_judged_without_a_fraction()


def test_an_e_value_above_the_bound_without_its_elond_threshold_is_unknown() -> None:
    verdict = judge(facts(e_value=E_ABOVE, elond_threshold=None))
    assert outcome(verdict, ITEM.E_PROCESS) == (UNKNOWN, R.NOT_MEASURED)
    assert verdict.overall is UNKNOWN


def test_a_large_well_formed_e_value_is_judged_not_refused() -> None:
    assert len(E_1E88.as_tuple().digits) == 101  # one past the old 100-digit limit
    assert Decimal("1E+88") == E_1E88
    elond = judge(facts(e_value=E_1E88, elond_threshold=Decimal(400)))
    assert outcome(elond, ITEM.E_PROCESS) == (PASS, R.MET)
    absolute = judge(facts(e_value=E_1E88, elond_threshold=None), thresholds=ABSOLUTE)
    assert outcome(absolute, ITEM.E_PROCESS) == (PASS, R.MET)


_UNKNOWN_SHAPE: dict[str, Any] = {
    "verdict": ConsistencyVerdict.UNKNOWN,
    "action": ConsistencyAction.NONE,
}

FORGED_CONSISTENCY: dict[str, dict[str, Any]] = {
    "inconsistent without THROTTLE": {"action": ConsistencyAction.NONE},
    "inconsistent with a foreign reason": {"reason": ConsistencyReason.Z_AT_OR_ABOVE_MIN},
    "inconsistent without z": {"z": None},
    "a NaN z": {"z": math.nan},
    "an int z": {"z": -3},
    "the verdict as text": {"verdict": "BACKTEST_INCONSISTENT"},
    "consistent with THROTTLE": {
        "verdict": ConsistencyVerdict.CONSISTENT,
        "reason": ConsistencyReason.Z_AT_OR_ABOVE_MIN,
    },
    "unknown with THROTTLE": {
        "verdict": ConsistencyVerdict.UNKNOWN,
        "reason": ConsistencyReason.N_EFF_BELOW_MIN,
    },
    "too small a sample with a z": {
        **_UNKNOWN_SHAPE,
        "reason": ConsistencyReason.SAMPLE_TOO_SMALL,
        "z": -3.0,
    },
    "zero variance with a z": {
        **_UNKNOWN_SHAPE,
        "reason": ConsistencyReason.ZERO_VARIANCE,
        "z": 0.0,
    },
    "not finite with a z": {**_UNKNOWN_SHAPE, "reason": ConsistencyReason.NOT_FINITE, "z": -3.0},
    "n_eff below min without z": {
        **_UNKNOWN_SHAPE,
        "reason": ConsistencyReason.N_EFF_BELOW_MIN,
        "z": None,
    },
    "consistent without z": {
        "verdict": ConsistencyVerdict.CONSISTENT,
        "action": ConsistencyAction.NONE,
        "reason": ConsistencyReason.Z_AT_OR_ABOVE_MIN,
        "z": None,
    },
    "inconsistent with z at 0": {"z": 0.0},
    "inconsistent with z at negative 0": {"z": -0.0},
    "inconsistent with a positive z": {"z": 1.5},
}


@pytest.mark.parametrize("name", sorted(FORGED_CONSISTENCY))
def test_a_consistency_result_the_producer_cannot_give_is_refused(name: str) -> None:
    forged = replace(INCONSISTENT, **FORGED_CONSISTENCY[name])
    with pytest.raises(PaperGateError):
        facts(consistency=forged)


def test_a_record_forged_after_construction_is_refused_at_the_boundary() -> None:
    book = evidence()
    gate_facts = facts()
    object.__setattr__(gate_facts, "n_eff", Decimal(-1))
    with pytest.raises(PaperGateError):
        paper_gate.evaluate_paper_gate(book, "lin-a", gate_facts, THRESHOLDS)
    rebound = facts()
    object.__setattr__(rebound, "lineage_ref", "lin-b")
    with pytest.raises(PaperGateError, match=r"another lineage"):
        paper_gate.evaluate_paper_gate(book, "lin-a", rebound, THRESHOLDS)
    limits = replace(THRESHOLDS)
    object.__setattr__(limits, "eprocess_alpha", Decimal(2))
    healthy = facts()
    with pytest.raises(PaperGateError):
        paper_gate.evaluate_paper_gate(book, "lin-a", healthy, limits)


@pytest.mark.parametrize("which", ["facts", "thresholds"])
def test_records_of_another_type_are_refused(which: str) -> None:
    book = evidence()
    gate_facts: Any = None if which == "facts" else facts()
    limits: Any = None if which == "thresholds" else THRESHOLDS
    with pytest.raises(PaperGateError):
        paper_gate.evaluate_paper_gate(book, "lin-a", gate_facts, limits)


def test_records_are_frozen() -> None:
    verdict = judge()
    with pytest.raises(FrozenInstanceError):
        verdict.throttle = True  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        THRESHOLDS.elond = False  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        facts().n_eff = None  # type: ignore[misc]


# --- no clock, no money, no ambient context ----------------------------------------------------


def test_no_host_clock_and_no_now_parameter() -> None:
    assert list(inspect.signature(paper_gate.evaluate_paper_gate).parameters) == [
        "evidence",
        "lineage_ref",
        "facts",
        "thresholds",
    ]
    tree = ast.parse(inspect.getsource(paper_gate))
    imported = {
        alias.name.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    } | {
        node.module.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }
    assert imported.isdisjoint({"time", "datetime", "calendar"})
    assert "trader_domain" in imported


@pytest.mark.parametrize("record", [PaperGateThresholds, PaperGateFacts, PaperGateVerdict])
def test_no_money_field(record: type) -> None:
    names = [field.name.lower() for field in fields(record)]
    for banned in ("usd", "equity", "pnl", "notional", "balance"):
        assert not any(banned in name for name in names)


def test_the_verdict_does_not_depend_on_the_ambient_decimal_context() -> None:
    book = evidence()
    cases = [
        (facts(e_value=E_JUST_BELOW_20, elond_threshold=None), ABSOLUTE),
        (
            facts(paper_slippage_bps=PAPER_JUST_ABOVE_3, model_slippage_bps=MODEL_JUST_ABOVE_2),
            THRESHOLDS,
        ),
        (
            facts(champion_ref="champ-1", vetoes_hold=True, paired_lcb_r=Decimal("1E-30")),
            THRESHOLDS,
        ),
        (facts(), THRESHOLDS),
    ]
    expected = [
        paper_gate.evaluate_paper_gate(book, "lin-a", gate_facts, limits)
        for gate_facts, limits in cases
    ]
    assert outcome(expected[0], ITEM.E_PROCESS)[0] is FAIL
    assert outcome(expected[1], ITEM.SLIPPAGE)[0] is PASS
    assert outcome(expected[2], ITEM.CHAMPION)[0] is PASS
    for precision, rounding in ((3, ROUND_UP), (5, ROUND_DOWN), (40, ROUND_HALF_EVEN)):
        with localcontext() as context:
            context.prec = precision
            context.rounding = rounding
            again = [
                paper_gate.evaluate_paper_gate(book, "lin-a", gate_facts, limits)
                for gate_facts, limits in cases
            ]
        assert again == expected


# --- lesson 81: each control has a mutant that turns it RED ------------------------------------


class MutantNotAppliedError(LookupError):
    """A mutation anchor is missing or ambiguous: never an AssertionError, so a broken mutant
    cannot pass for a guard that bites."""


def _definition(text: str, qualname: str) -> ast.FunctionDef:
    """The undecorated function ``qualname`` (``name`` or ``Class.name``) of the module text."""
    body: list[ast.stmt] = ast.parse(text).body
    found: ast.stmt | None = None
    for part in qualname.split("."):
        found = next(
            (
                node
                for node in body
                if isinstance(node, ast.ClassDef | ast.FunctionDef) and node.name == part
            ),
            None,
        )
        if found is None:
            raise MutantNotAppliedError(qualname)
        body = found.body if isinstance(found, ast.ClassDef) else []
    if not isinstance(found, ast.FunctionDef) or found.decorator_list:
        raise MutantNotAppliedError(qualname)
    return found


def nodes_named(qualname: str, selector: str) -> int:
    """How many expression nodes of the real ``paper_gate.<qualname>`` the selector names, both
    sides normalised through ``ast.unparse`` (quotes, spacing and indentation do not count).

    A text fragment can parse as another expression (``Fraction(paper) <= Fraction``) and name
    no node at all; a whole node named once counts 1."""
    text = Path(inspect.getfile(paper_gate)).read_bytes().decode("utf-8")
    wanted = ast.unparse(ast.parse(selector.strip(), mode="eval").body)
    definition = _definition(text, qualname)
    return sum(
        1
        for node in ast.walk(definition)
        if isinstance(node, ast.expr) and ast.unparse(node) == wanted
    )


def install_mutant(
    monkeypatch: pytest.MonkeyPatch, qualname: str, edits: list[tuple[str, str]]
) -> None:
    """The REAL source of ``paper_gate.<qualname>`` with ``edits`` (each anchor exactly once),
    compiled, bound to the module's own live globals (so a module name a scenario patches, such
    as ``Fraction``, is the one the mutant reads) and put in place with monkeypatch; nothing on
    disk changes.
    """
    path = Path(inspect.getfile(paper_gate))
    text = path.read_bytes().decode("utf-8")
    owner_name, _, name = qualname.rpartition(".")
    found = _definition(text, qualname)
    segment = ast.get_source_segment(text, found, padded=True)
    if segment is None:
        raise MutantNotAppliedError(qualname)
    source = original = textwrap.dedent(segment)
    for old, new in edits:
        if source.count(old) != 1:
            raise MutantNotAppliedError(old)
        source = source.replace(old, new)
    if source == original:
        raise MutantNotAppliedError(qualname)
    namespace: dict[str, object] = dict(vars(paper_gate))
    exec(compile(source, str(path), "exec"), namespace)  # noqa: S102 - the in-memory mutant
    compiled = namespace[name]
    if type(compiled) is not FunctionType:
        raise MutantNotAppliedError(qualname)
    mutant = FunctionType(
        compiled.__code__, vars(paper_gate), name, compiled.__defaults__, compiled.__closure__
    )
    mutant.__kwdefaults__ = compiled.__kwdefaults__
    owner: object = getattr(paper_gate, owner_name) if owner_name else paper_gate
    monkeypatch.setattr(owner, name, mutant)


def assert_bites(scenario: Callable[[], object]) -> None:
    """Run a killing scenario on the mutant: one of its own assertions must fail."""
    try:
        scenario()
    except AssertionError:
        return
    pytest.fail("the scenario passed on the mutant: this guard does not bite")


def assert_refused(call: Callable[[], object], message: str | None = None) -> None:
    """The call is refused with PaperGateError; a returned value fails the scenario. With
    ``message``, the refusal text must match it (the text of the intended guard): a refusal by
    another guard fails the scenario too."""
    try:
        call()
    except PaperGateError as error:
        if message is not None and re.search(message, str(error)) is None:
            raise AssertionError(f"refused by another guard: {error}") from error
        return
    raise AssertionError("the call was not refused")


def scenario_every_boundary_passes() -> None:
    verdict = judge()
    for item in (ITEM.TRADES, ITEM.N_EFF, ITEM.PAPER_DAYS, ITEM.REGIMES):
        assert outcome(verdict, item) == (PASS, R.MET)


def scenario_the_elond_threshold_binds() -> None:
    verdict = judge(facts(e_value=Decimal(39), elond_threshold=Decimal(40)))
    assert outcome(verdict, ITEM.E_PROCESS) == (FAIL, R.NOT_MET)


def scenario_a_champion_is_never_waived() -> None:
    verdict = judge(facts(champion_ref="champ-1", vetoes_hold=False))
    assert outcome(verdict, ITEM.CHAMPION) == (FAIL, R.NOT_MET)


def scenario_unknown_never_passes() -> None:
    assert judge(facts(n_eff=None)).overall is UNKNOWN


def scenario_trades_are_counted_not_episodes() -> None:
    assert outcome(judge(book_evidence=evidence(100)), ITEM.TRADES) == (PASS, R.MET)


def scenario_live_evidence_is_refused() -> None:
    live = build_episodes(rows(100, book=RiskBook.LIVE), RiskBook.LIVE)
    gate_facts = facts()
    assert_refused(lambda: paper_gate.evaluate_paper_gate(live, "lin-a", gate_facts, THRESHOLDS))


def scenario_inconsistency_throttles() -> None:
    verdict = judge(facts(consistency=INCONSISTENT))
    assert verdict.throttle is True
    assert outcome(verdict, ITEM.BACKTEST_CONSISTENCY) == (FAIL, R.BACKTEST_INCONSISTENT)


def scenario_hypothetical_rows_never_count() -> None:
    book = build_episodes([*rows(99), *rows(1, kind=HYP)], PAPER)
    assert outcome(judge(book_evidence=book), ITEM.TRADES) == (FAIL, R.NOT_MET)


def scenario_the_elond_floor_refuses() -> None:
    book, gate_facts = evidence(), facts(elond_threshold=Decimal("39.99"))
    assert_refused(lambda: paper_gate.evaluate_paper_gate(book, "lin-a", gate_facts, THRESHOLDS))


def scenario_a_threshold_without_elond_is_refused() -> None:
    book, gate_facts = evidence(), facts(elond_threshold=Decimal(40))
    assert_refused(lambda: paper_gate.evaluate_paper_gate(book, "lin-a", gate_facts, ABSOLUTE))


def scenario_the_e_process_is_exact() -> None:
    with localcontext() as context:
        context.prec = 28
        context.rounding = ROUND_HALF_EVEN
        verdict = judge(facts(e_value=E_JUST_BELOW_20, elond_threshold=None), thresholds=ABSOLUTE)
    assert outcome(verdict, ITEM.E_PROCESS) == (FAIL, R.NOT_MET)


def scenario_the_slippage_boundary_is_exact() -> None:
    at = judge(facts(paper_slippage_bps=Decimal(3), model_slippage_bps=Decimal(2)))
    assert outcome(at, ITEM.SLIPPAGE) == (PASS, R.MET)
    with localcontext() as context:
        context.prec = 28
        context.rounding = ROUND_HALF_EVEN
        exact = judge(
            facts(paper_slippage_bps=PAPER_JUST_ABOVE_3, model_slippage_bps=MODEL_JUST_ABOVE_2)
        )
    assert outcome(exact, ITEM.SLIPPAGE) == (PASS, R.MET)


def scenario_one_incident_fails() -> None:
    verdict = judge(facts(protection_incidents=1))
    assert outcome(verdict, ITEM.PROTECTION_INCIDENTS) == (FAIL, R.NOT_MET)


def scenario_a_zero_paired_lcb_fails() -> None:
    verdict = judge(facts(champion_ref="champ-1", vetoes_hold=True, paired_lcb_r=Decimal(0)))
    assert outcome(verdict, ITEM.CHAMPION) == (FAIL, R.NOT_MET)


def scenario_a_forged_consistency_is_refused() -> None:
    forged = replace(INCONSISTENT, action=ConsistencyAction.NONE)
    assert_refused(lambda: facts(consistency=forged))


def scenario_a_forged_throttle_is_refused() -> None:
    good = judge()
    assert_refused(lambda: replace(good, throttle=True))
    throttled = judge(facts(consistency=INCONSISTENT))
    assert_refused(lambda: replace(throttled, throttle=False))


def scenario_the_item_order_is_enforced() -> None:
    good = judge()
    assert_refused(lambda: replace(good, items=tuple(reversed(good.items))))


def _judge_forged(name: str) -> PaperGateVerdict:
    forged = cast("Any", EVIDENCE_FORGERIES[name]())
    return paper_gate.evaluate_paper_gate(forged, "lin-a", facts(), THRESHOLDS)


def scenario_forged_lineages_are_refused_at_the_boundary() -> None:
    assert_refused(partial(_judge_forged, "a stretched span"), r"last episode hour")
    assert_refused(partial(_judge_forged, "a negative episode count"), r"from 1 to")
    assert_refused(partial(_judge_forged, "paper days off the span"), r"paper_days must be")


def scenario_an_unknown_lineage_is_refused() -> None:
    # The facts name lin-z as well, so only the evidence lookup can refuse it.
    book, gate_facts = evidence(), facts(lineage_ref="lin-z")
    assert_refused(
        lambda: paper_gate.evaluate_paper_gate(book, "lin-z", gate_facts, THRESHOLDS),
        r"unknown lineage_ref",
    )


def scenario_facts_of_another_lineage_are_refused() -> None:
    book = build_episodes([*rows(100), *rows(100, lineage="lin-b")], PAPER)
    foreign = facts(lineage_ref="lin-b")
    assert_refused(
        lambda: paper_gate.evaluate_paper_gate(book, "lin-a", foreign, THRESHOLDS),
        r"another lineage",
    )


def scenario_the_facts_lineage_ref_is_text() -> None:
    assert_refused(lambda: facts(lineage_ref="lin a"), r"lineage_ref must be")


def scenario_every_producer_result_is_accepted() -> None:
    for result, reason in PRODUCER_RESULTS.values():
        try:
            facts(consistency=result)
        except PaperGateError as error:
            raise AssertionError(f"a genuine {reason} result was refused") from error


def scenario_a_no_z_reason_never_carries_a_z() -> None:
    for result in (TOO_SMALL, FLAT, OVERFLOW):
        assert_refused(partial(facts, consistency=replace(result, z=-3.0)), r"carries no z")


def scenario_a_decided_z_is_never_missing() -> None:
    # UNDECIDED first: it is the case only this guard refuses (an UNKNOWN verdict has no sign
    # check after it).
    for result in (UNDECIDED, CONSISTENT, INCONSISTENT):
        assert_refused(partial(facts, consistency=replace(result, z=None)), r"finite float")


def scenario_an_inconsistent_z_is_below_zero() -> None:
    for z in (0.0, -0.0, 1.5):
        assert_refused(partial(facts, consistency=replace(INCONSISTENT, z=z)), r"below 0")


def scenario_a_magnitude_past_the_bound_is_refused() -> None:
    assert_refused(lambda: facts(n_eff=Decimal("1E+1001")), r"magnitude bound")


def scenario_an_elond_threshold_above_the_bound_is_refused() -> None:
    """Only the e-value is judged above the bound: an e-value above it meets the e-LOND test
    because every threshold is below ``10**(LIMIT + 1)``, so a threshold there is refused."""
    assert_refused(lambda: facts(elond_threshold=Decimal(f"1E+{LIMIT + 1}")), r"magnitude bound")


def _fraction_below_the_bound(value: Decimal | int) -> Fraction:
    """``Fraction`` for the gate that fails the scenario on a Decimal above the bound."""
    if isinstance(value, Decimal) and value.adjusted() > LIMIT:
        raise AssertionError(f"a Fraction of a value of adjusted exponent {value.adjusted()}")
    return Fraction(value)


def scenario_an_e_value_above_the_bound_is_judged_without_a_fraction() -> None:
    """Judged PASS on both tests, against the largest threshold and the smallest alpha, and no
    Fraction of the huge value is ever built (the gate's ``Fraction`` is a spy here)."""
    smallest_alpha = replace(ABSOLUTE, eprocess_alpha=SMALLEST_ALPHA)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(paper_gate, "Fraction", _fraction_below_the_bound)
        for e_value in (E_ABOVE, E_ABOVE_LE1, E_GIGANTIC):
            try:
                elond = judge(facts(e_value=e_value, elond_threshold=LARGEST_THRESHOLD))
                absolute = judge(
                    facts(e_value=e_value, elond_threshold=None), thresholds=smallest_alpha
                )
            except PaperGateError as error:
                raise AssertionError(f"an e-value above the bound was refused: {error}") from error
            assert outcome(elond, ITEM.E_PROCESS) == (PASS, R.MET)
            assert outcome(absolute, ITEM.E_PROCESS) == (PASS, R.MET)


def scenario_a_zero_above_the_bound_is_refused() -> None:
    assert_refused(lambda: facts(e_value=Decimal(f"0E+{LIMIT + 1}")), r"magnitude bound")


def scenario_an_e_value_at_the_bound_takes_the_exact_path() -> None:
    below = judge(facts(e_value=E_AT_LIMIT, elond_threshold=THRESHOLD_AT_LIMIT))
    assert outcome(below, ITEM.E_PROCESS) == (FAIL, R.NOT_MET)
    at = judge(facts(e_value=THRESHOLD_AT_LIMIT, elond_threshold=THRESHOLD_AT_LIMIT))
    assert outcome(at, ITEM.E_PROCESS) == (PASS, R.MET)


def scenario_an_above_bound_e_value_still_needs_its_threshold() -> None:
    verdict = judge(facts(e_value=E_ABOVE, elond_threshold=None))
    assert outcome(verdict, ITEM.E_PROCESS) == (UNKNOWN, R.NOT_MEASURED)


def scenario_an_unhashable_evidence_ref_is_a_gate_error() -> None:
    book, gate_facts = _unhashable_ref(), facts()
    call = partial(paper_gate.evaluate_paper_gate, book, "lin-a", gate_facts, THRESHOLDS)
    try:
        assert_refused(call, r"evidence lineage_ref must be")
    except TypeError as error:
        raise AssertionError(
            f"a TypeError escaped the gate, not a PaperGateError: {error}"
        ) from error


def scenario_the_evidence_is_checked_again_at_the_boundary() -> None:
    assert_refused(partial(_judge_forged, "lineages out of order"), r"paper evidence is malformed")
    assert_refused(
        partial(_judge_forged, "a negative excluded count"), r"paper evidence is malformed"
    )
    # A lineage held twice: the evidence check's strict ref order is the one refusal of it.
    assert_refused(partial(_judge_forged, "a lineage twice"), r"each lineage once")


def scenario_a_quantum_past_the_bound_is_refused() -> None:
    assert_refused(lambda: facts(e_value=Decimal("1E-1001")), r"quantum bound")


def scenario_a_large_e_value_is_judged() -> None:
    try:
        verdict = judge(facts(e_value=E_1E88, elond_threshold=Decimal(400)))
    except PaperGateError as error:
        raise AssertionError("a well-formed e-value of 1e88 was refused") from error
    assert outcome(verdict, ITEM.E_PROCESS) == (PASS, R.MET)


def scenario_the_elond_threshold_is_met_at_equality() -> None:
    verdict = judge(facts(e_value=Decimal(40), elond_threshold=Decimal(40)))
    assert outcome(verdict, ITEM.E_PROCESS) == (PASS, R.MET)


def scenario_a_reason_of_another_item_is_refused() -> None:
    good = judge()
    assert_refused(lambda: replace(good, items=_swap(good, ITEM.TRADES, PASS, R.NOT_REQUIRED)))


_THROTTLE_CHECK = "if self.throttle is not (self.items[-1].status is ReadinessStatus.FAIL):"
_ABOVE = "above = e_value.adjusted() > DECIMAL_EXPONENT_LIMIT"
_THRESHOLD_CHECK = '_decimal(self.elond_threshold, "elond_threshold", positive=True)'
_THRESHOLD_JUDGED = (
    '_decimal(self.elond_threshold, "elond_threshold", positive=True, judged_above_bound=True)'
)
_EVIDENCE_CHECK = "    _check_evidence(evidence)"
_REFS_HASHED_FIRST = (
    "    refs = {lineage.lineage_ref for lineage in evidence.lineages}\n"
    "    if len(refs) != len(evidence.lineages):\n"
    '        raise PaperGateError("a lineage appears twice in the evidence")\n'
)
"""The set check the gate dropped, put back BEFORE the evidence check: it hashes every ref."""

MUTANTS: dict[str, tuple[str, list[tuple[str, str]], Callable[[], None]]] = {
    ">= changed to >": (
        "_at_least",
        [(">= Fraction(minimum)", "> Fraction(minimum)")],
        scenario_every_boundary_passes,
    ),
    "elond ignored": (
        "_e_process",
        [("if not thresholds.elond:", "if True:")],
        scenario_the_elond_threshold_binds,
    ),
    "NOT_REQUIRED given with a champion present": (
        "_champion",
        [("if facts.champion_ref is None:", "if facts.paired_lcb_r is None:")],
        scenario_a_champion_is_never_waived,
    ),
    "UNKNOWN treated as PASS": (
        "overall_gate_status",
        [
            (
                "all(status is ReadinessStatus.PASS for status in statuses)",
                "all(status is not ReadinessStatus.FAIL for status in statuses)",
            )
        ],
        scenario_unknown_never_passes,
    ),
    "episode_count used for TRADES": (
        "evaluate_paper_gate",
        [
            (
                "_at_least(lineage.trade_count, thresholds.min_trades)",
                "_at_least(lineage.episode_count, thresholds.min_trades)",
            )
        ],
        scenario_trades_are_counted_not_episodes,
    ),
    "LIVE book accepted": (
        "_paper_lineage",
        [("if evidence.book is not RiskBook.PAPER:", "if type(evidence.book) is not RiskBook:")],
        scenario_live_evidence_is_refused,
    ),
    "HYPOTHETICAL rows counted": (
        "evaluate_paper_gate",
        [
            (
                "_at_least(lineage.trade_count, thresholds.min_trades)",
                (
                    "_at_least(lineage.trade_count + evidence.excluded_hypothetical,"
                    " thresholds.min_trades)"
                ),
            )
        ],
        scenario_hypothetical_rows_never_count,
    ),
    "e-LOND floor lowered to 1/alpha": (
        "_check_elond_threshold",
        [("< ELOND_MIN_THRESHOLD_TIMES_ALPHA:", "< 1:")],
        scenario_the_elond_floor_refuses,
    ),
    "threshold without elond ignored": (
        "_check_elond_threshold",
        [("if not thresholds.elond:", "if False:")],
        scenario_a_threshold_without_elond_is_refused,
    ),
    "e-process in the ambient context": (
        "_e_process",
        [
            (
                "Fraction(e_value) * Fraction(thresholds.eprocess_alpha) < 1",
                "e_value * thresholds.eprocess_alpha < 1",
            )
        ],
        scenario_the_e_process_is_exact,
    ),
    "slippage <= changed to <": (
        "_slippage",
        [("Fraction(paper) <= Fraction", "Fraction(paper) < Fraction")],
        scenario_the_slippage_boundary_is_exact,
    ),
    "slippage in the ambient context": (
        "_slippage",
        [
            (
                "Fraction(paper) <= Fraction(thresholds.slip_ratio_max) * Fraction(model)",
                "paper <= thresholds.slip_ratio_max * model",
            )
        ],
        scenario_the_slippage_boundary_is_exact,
    ),
    "one incident tolerated": (
        "_incidents",
        [("facts.protection_incidents == 0", "facts.protection_incidents <= 1")],
        scenario_one_incident_fails,
    ),
    "a zero paired LCB passes": (
        "_champion",
        [("lcb <= 0", "lcb < 0")],
        scenario_a_zero_paired_lcb_fails,
    ),
    "consistency action not checked": (
        "_check_consistency",
        [
            (
                "if result.action is not action or result.reason not in reasons:",
                "if result.reason not in reasons:",
            )
        ],
        scenario_a_forged_consistency_is_refused,
    ),
    "verdict throttle invariant dropped": (
        "PaperGateVerdict.__post_init__",
        [(_THROTTLE_CHECK, "if False:")],
        scenario_a_forged_throttle_is_refused,
    ),
    "verdict item order not checked": (
        "PaperGateVerdict.__post_init__",
        [("if tuple(result.item for result in self.items) != PAPER_GATE_ITEMS:", "if False:")],
        scenario_the_item_order_is_enforced,
    ),
    "lineage invariants not checked again at the boundary": (
        "_check_lineage",
        [("LineageEvidence.__post_init__(lineage)", "None")],
        scenario_forged_lineages_are_refused_at_the_boundary,
    ),
    "an unknown lineage falls back to the first": (
        "_paper_lineage",
        [
            (
                "found = [lineage for lineage in lineages if lineage.lineage_ref == lineage_ref]",
                "found = list(lineages)",
            )
        ],
        scenario_an_unknown_lineage_is_refused,
    ),
    "facts of another lineage judged": (
        "evaluate_paper_gate",
        [("if facts.lineage_ref != lineage_ref:", "if False:")],
        scenario_facts_of_another_lineage_are_refused,
    ),
    "facts lineage_ref not validated": (
        "PaperGateFacts.__post_init__",
        [('_text(self.lineage_ref, "lineage_ref")', "None")],
        scenario_the_facts_lineage_ref_is_text,
    ),
    "a no-z reason narrowed to one": (
        "_check_consistency",
        [
            (
                "if result.reason in _NO_Z_REASONS:",
                "if result.reason is ConsistencyReason.SAMPLE_TOO_SMALL:",
            )
        ],
        scenario_every_producer_result_is_accepted,
    ),
    "a z on a no-z reason accepted": (
        "_check_consistency",
        [("if z is not None:", "if False:")],
        scenario_a_no_z_reason_never_carries_a_z,
    ),
    "a missing z accepted on a decided reason": (
        "_check_consistency",
        [
            (
                "if type(z) is not float or not math.isfinite(z):",
                "if z is not None and (type(z) is not float or not math.isfinite(z)):",
            )
        ],
        scenario_a_decided_z_is_never_missing,
    ),
    "an inconsistent z at or above 0 accepted": (
        "_check_consistency",
        [("and not z < 0:", "and False:")],
        scenario_an_inconsistent_z_is_below_zero,
    ),
    "Decimal magnitude bound dropped": (
        "_decimal",
        [("above = value.adjusted() > DECIMAL_EXPONENT_LIMIT", "above = False")],
        scenario_a_magnitude_past_the_bound_is_refused,
    ),
    "an e-LOND threshold judged above the bound": (
        "PaperGateFacts.__post_init__",
        [(_THRESHOLD_CHECK, _THRESHOLD_JUDGED)],
        scenario_an_elond_threshold_above_the_bound_is_refused,
    ),
    "every nonzero input judged above the bound": (
        "_decimal",
        [("not judged_above_bound or value.is_zero()", "value.is_zero()")],
        scenario_a_magnitude_past_the_bound_is_refused,
    ),
    "Decimal quantum bound dropped": (
        "_decimal",
        [("or exponent < -DECIMAL_EXPONENT_LIMIT", "or False")],
        scenario_a_quantum_past_the_bound_is_refused,
    ),
    "a 100-digit limit restored": (
        "_decimal",
        [
            (
                "    exponent = value.as_tuple().exponent",
                (
                    "    if len(value.as_tuple().digits) > 100:\n"
                    "        raise PaperGateError('more than 100 digits')\n"
                    "    exponent = value.as_tuple().exponent"
                ),
            )
        ],
        scenario_a_large_e_value_is_judged,
    ),
    "an e-value above the bound refused": (
        "_decimal",
        [("(not judged_above_bound or value.is_zero())", "True")],
        scenario_an_e_value_above_the_bound_is_judged_without_a_fraction,
    ),
    "a zero e-value above the bound accepted": (
        "_decimal",
        [(" or value.is_zero()", "")],
        scenario_a_zero_above_the_bound_is_refused,
    ),
    "the e-value bound taken at the limit": (
        "_e_process",
        [(_ABOVE, "above = e_value.adjusted() >= DECIMAL_EXPONENT_LIMIT")],
        scenario_an_e_value_at_the_bound_takes_the_exact_path,
    ),
    "an e-value above the bound judged by a Fraction": (
        "_e_process",
        [(_ABOVE, "above = False")],
        scenario_an_e_value_above_the_bound_is_judged_without_a_fraction,
    ),
    "an above-bound e-value passes without its threshold": (
        "_e_process",
        [("if threshold is None:", "if threshold is None and not above:")],
        scenario_an_above_bound_e_value_still_needs_its_threshold,
    ),
    "refs hashed before the evidence is checked": (
        "_paper_lineage",
        [(_EVIDENCE_CHECK, _REFS_HASHED_FIRST + _EVIDENCE_CHECK)],
        scenario_an_unhashable_evidence_ref_is_a_gate_error,
    ),
    "evidence invariants not checked again at the boundary": (
        "_check_evidence",
        [("PaperEvidence.__post_init__(evidence)", "None")],
        scenario_the_evidence_is_checked_again_at_the_boundary,
    ),
    "e-LOND >= changed to >": (
        "_e_process",
        [(">= Fraction(threshold)", "> Fraction(threshold)")],
        scenario_the_elond_threshold_is_met_at_equality,
    ),
    "item status pairing not checked": (
        "PaperGateVerdict.__post_init__",
        [("if (result.status, result.reason) not in _ALLOWED[result.item]:", "if False:")],
        scenario_a_reason_of_another_item_is_refused,
    ),
}


@pytest.mark.parametrize("name", list(MUTANTS))
def test_each_control_has_a_mutant_that_turns_it_red(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    qualname, edits, scenario = MUTANTS[name]
    scenario()  # GREEN on the real kernel
    install_mutant(monkeypatch, qualname, edits)
    assert_bites(scenario)  # RED on the mutant


def test_throttle_dropped_is_refused_by_the_verdict_and_bites_without_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The mutant "throttle dropped": alone it is refused by the verdict's own invariant; with
    that invariant removed as well, the dropped flag reaches the caller and the control bites."""
    scenario_inconsistency_throttles()
    install_mutant(
        monkeypatch, "evaluate_paper_gate", [("throttle=_throttle(facts),", "throttle=False,")]
    )
    book, gate_facts = evidence(), facts(consistency=INCONSISTENT)
    with pytest.raises(PaperGateError, match=r"throttle is set exactly"):
        paper_gate.evaluate_paper_gate(book, "lin-a", gate_facts, THRESHOLDS)
    install_mutant(monkeypatch, "PaperGateVerdict.__post_init__", [(_THROTTLE_CHECK, "if False:")])
    assert_bites(scenario_inconsistency_throttles)


def test_a_missing_mutant_anchor_is_not_an_assertion(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(MutantNotAppliedError):
        install_mutant(monkeypatch, "_e_process", [("no such anchor", "x")])
    with pytest.raises(MutantNotAppliedError):
        install_mutant(monkeypatch, "no_such_function", [("a", "b")])


NODE_SELECTED_MUTANTS = (
    "an e-LOND threshold judged above the bound",
    "every nonzero input judged above the bound",
    "refs hashed before the evidence is checked",
)
"""The mutants whose every selector is a whole node, not a text fragment."""


@pytest.mark.parametrize("name", NODE_SELECTED_MUTANTS)
def test_a_node_selector_names_exactly_one_node(name: str) -> None:
    qualname, edits, _scenario = MUTANTS[name]
    for old, _new in edits:
        assert nodes_named(qualname, old) == 1, old


def test_the_node_count_tells_one_node_from_none_and_from_many() -> None:
    """Control of ``nodes_named`` (lesson 81): a whole node named once counts 1, a name read
    several times counts more, and a text fragment of the source that parses as another
    expression counts 0."""
    assert nodes_named("_decimal", "value.is_zero()") == 1
    assert nodes_named("_decimal", "value") > 1
    assert "Fraction(paper) <= Fraction" in inspect.getsource(paper_gate._slippage)
    assert nodes_named("_slippage", "Fraction(paper) <= Fraction") == 0
