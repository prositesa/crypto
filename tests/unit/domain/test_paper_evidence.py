"""BT21c: PAPER evidence episodes per lineage; books never pooled, HYPOTHETICAL never counted.

Lesson 81: every guard is killed by a named mutant. The mutant tests at the end rewrite the REAL
source of one function of ``trader_domain.paper_evidence`` in memory with exact anchors (a
missing or ambiguous anchor is ``MutantNotAppliedError``, never an AssertionError), bind it to the
module's own live globals and put it in place with monkeypatch; nothing on disk changes. Each one
first runs its scenario on the real kernel (it passes), then on the mutant, where one of the
scenario's own assertions must fail. A refusal scenario names the message of ITS guard, so a
refusal by another guard does not count as this guard biting. A mutant in
``NODE_SELECTED_MUTANTS`` selects a whole node: its selector, normalised through ``ast.unparse``,
names exactly one expression node of its function (``nodes_named``).
"""

import ast
import inspect
import itertools
import re
import textwrap
from collections.abc import Callable, Iterator
from dataclasses import FrozenInstanceError, fields, replace
from decimal import ROUND_DOWN, ROUND_FLOOR, ROUND_HALF_EVEN, ROUND_UP, Decimal, localcontext
from pathlib import Path
from types import FunctionType, SimpleNamespace
from typing import Any, Final

import pytest

from trader_domain import exchange_models, paper_evidence, paper_readiness
from trader_domain.paper_evidence import (
    EPISODE_BUCKET_MS,
    EPISODE_EXPONENT,
    EPISODE_QUANTUM,
    EPISODE_ROUNDING,
    MAX_ABS_NET_R,
    MAX_HOUR_BUCKET,
    MAX_TRADES,
    LineageEvidence,
    PaperEpisode,
    PaperEvidence,
    PaperOutcomeKind,
    PaperTrade,
    build_episodes,
    episode_hour_bucket,
    paper_days_between,
)
from trader_domain.paper_readiness import EXCHANGE_DAY_MS, MAX_EXCHANGE_MS
from trader_domain.risk_intent import RiskBook

HOUR = EPISODE_BUCKET_MS
DAY = EXCHANGE_DAY_MS
T0 = 1_700_000_000_000 // HOUR * HOUR  # the start of an hour bucket
PAPER = RiskBook.PAPER
PT, HYP = PaperOutcomeKind.PAPER_TRADE, PaperOutcomeKind.HYPOTHETICAL


def trade(**changes: Any) -> PaperTrade:
    base: dict[str, Any] = {
        "lineage_ref": "lin-a",
        "source": "rule-1",
        "book": PAPER,
        "cluster_ref": "cl-btc",
        "symbol": "BTCUSDT",
        "trigger_exchange_ms": T0,
        "net_r": Decimal(1),
        "kind": PT,
    }
    base.update(changes)
    return PaperTrade(**base)


def only(evidence: PaperEvidence) -> LineageEvidence:
    assert len(evidence.lineages) == 1
    return evidence.lineages[0]


# --- pinned conventions -----------------------------------------------------------------------


def test_conventions_are_pinned_and_days_reuse_paper_readiness() -> None:
    assert EPISODE_BUCKET_MS == 3_600_000
    assert Decimal("1E-12") == EPISODE_QUANTUM
    assert EPISODE_QUANTUM.as_tuple().exponent == EPISODE_EXPONENT == -12
    assert EPISODE_ROUNDING == ROUND_HALF_EVEN
    # The day convention is paper_readiness' own constant, imported, not a copy.
    assert vars(paper_evidence)["EXCHANGE_DAY_MS"] is paper_readiness.EXCHANGE_DAY_MS
    assert vars(paper_evidence)["MAX_EXCHANGE_MS"] is paper_readiness.MAX_EXCHANGE_MS
    assert EXCHANGE_DAY_MS == 86_400_000


# --- the hour boundary and the four key fields ------------------------------------------------


def test_hour_boundary_splits_on_the_exchange_hour() -> None:
    edge = T0 + 5 * HOUR
    split = only(
        build_episodes(
            [trade(trigger_exchange_ms=edge - 1), trade(trigger_exchange_ms=edge)], PAPER
        )
    )
    assert split.episode_count == 2
    assert [episode.hour_bucket for episode in split.episodes] == [edge // HOUR - 1, edge // HOUR]
    same = only(
        build_episodes(
            [trade(trigger_exchange_ms=edge), trade(trigger_exchange_ms=edge + HOUR - 1)], PAPER
        )
    )
    assert same.episode_count == 1
    assert same.episodes[0].trade_count == 2
    assert episode_hour_bucket(edge) == edge // 3_600_000


@pytest.mark.parametrize(
    ("field", "other"),
    [
        ("lineage_ref", "lin-b"),
        ("source", "rule-2"),
        ("cluster_ref", "cl-eth"),
        ("trigger_exchange_ms", T0 + HOUR),
    ],
)
def test_each_key_field_separates_episodes(field: str, other: object) -> None:
    first = trade(net_r=Decimal(1))
    second = trade(net_r=Decimal(3), **{field: other})
    evidence = build_episodes([first, second], PAPER)
    episodes = [episode for lineage in evidence.lineages for episode in lineage.episodes]
    assert len(episodes) == 2
    assert sorted(episode.mean_net_r for episode in episodes) == [Decimal(1), Decimal(3)]
    # Control: the same two trades without the differing field form ONE episode with mean 2.
    merged = only(build_episodes([first, replace(second, **{field: getattr(first, field)})], PAPER))
    assert merged.episode_count == 1
    assert merged.episodes[0].mean_net_r == Decimal(2)


def test_symbol_is_not_a_key_field() -> None:
    lineage = only(build_episodes([trade(), trade(symbol="BTCUSDC")], PAPER))
    assert lineage.episode_count == 1
    assert lineage.trade_count == 2


def test_episodes_are_ordered_by_hour_source_cluster() -> None:
    rows = [
        trade(trigger_exchange_ms=T0 + HOUR, source="a"),
        trade(source="b", cluster_ref="z"),
        trade(source="b", cluster_ref="a"),
        trade(source="a"),
    ]
    lineage = only(build_episodes(rows, PAPER))
    keys = [
        (episode.hour_bucket, episode.source, episode.cluster_ref) for episode in lineage.episodes
    ]
    assert keys == [
        (T0 // HOUR, "a", "cl-btc"),
        (T0 // HOUR, "b", "a"),
        (T0 // HOUR, "b", "z"),
        (T0 // HOUR + 1, "a", "cl-btc"),
    ]


# --- books are never pooled -------------------------------------------------------------------


@pytest.mark.parametrize("foreign", [RiskBook.SIMULATION, RiskBook.LIVE, RiskBook.BACKTEST])
@pytest.mark.parametrize("kind", [PT, HYP])
def test_a_trade_of_another_book_is_refused_not_filtered(
    foreign: RiskBook, kind: PaperOutcomeKind
) -> None:
    rows = [trade(), trade(book=foreign, kind=kind)]
    with pytest.raises(ValueError, match="books are never pooled"):
        build_episodes(rows, PAPER)
    # Control: the same rows in one book are accepted.
    accepted = build_episodes([trade(), trade(kind=kind)], PAPER)
    assert accepted.book is PAPER


def test_the_requested_book_is_any_single_book() -> None:
    evidence = build_episodes([trade(book=RiskBook.LIVE)], RiskBook.LIVE)
    assert evidence.book is RiskBook.LIVE
    assert only(evidence).trade_count == 1


# --- HYPOTHETICAL rows are never counted (M13-06) ---------------------------------------------


def test_hypothetical_rows_are_excluded_and_counted_apart() -> None:
    rows = [
        trade(net_r=Decimal(2), trigger_exchange_ms=T0 + 10),
        trade(net_r=Decimal(4), trigger_exchange_ms=T0 + 20),
        trade(net_r=Decimal(100), kind=HYP, trigger_exchange_ms=T0 - 9 * DAY),
        trade(net_r=Decimal(100), kind=HYP, trigger_exchange_ms=T0 + 30),
        trade(net_r=Decimal(-50), kind=HYP, trigger_exchange_ms=T0 + 9 * DAY, cluster_ref="cl-x"),
        trade(lineage_ref="lin-shadow-only", kind=HYP),
    ]
    evidence = build_episodes(rows, PAPER)
    assert evidence.excluded_hypothetical == 4
    lineage = only(evidence)
    assert lineage.lineage_ref == "lin-a"
    assert lineage.trade_count == 2
    assert lineage.episode_count == 1
    assert lineage.episodes[0].trade_count == 2
    assert lineage.episodes[0].mean_net_r == Decimal(3)
    assert (lineage.first_exchange_ms, lineage.last_exchange_ms) == (T0 + 10, T0 + 20)
    assert lineage.paper_days == 0


def test_only_hypothetical_rows_give_no_lineage() -> None:
    evidence = build_episodes([trade(kind=HYP), trade(kind=HYP)], PAPER)
    assert evidence.lineages == ()
    assert evidence.excluded_hypothetical == 2
    assert build_episodes([], PAPER) == PaperEvidence(
        book=PAPER, lineages=(), excluded_hypothetical=0
    )


# --- the exact mean ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("values", "mean"),
    [
        (["1", "0", "0"], "0.333333333333"),
        (["2", "0", "0"], "0.666666666667"),
        (["1E-12", "0"], "0E-12"),  # exactly half: to even (0)
        (["3E-12", "0"], "2E-12"),  # exactly half: to even (2)
        (["1E-12", "2E-12"], "2E-12"),  # 1.5 -> 2
        (["-1E-12", "0"], "0E-12"),  # -0.5 -> 0, and never negative zero
        (["-3E-12", "0"], "-2E-12"),
        (["0.1", "0.2"], "0.150000000000"),
        (["-1.25", "0.5", "-0.75"], "-0.500000000000"),
        (["1E-30", "-1E-30"], "0E-12"),  # the smallest adjusted exponent net_r accepts
    ],
)
def test_the_episode_mean_is_exact_then_rounded_once(values: list[str], mean: str) -> None:
    rows = [trade(net_r=Decimal(value)) for value in values]
    got = only(build_episodes(rows, PAPER)).episodes[0].mean_net_r
    assert got == Decimal(mean)
    assert str(got) == str(Decimal(mean).quantize(EPISODE_QUANTUM))
    assert got.as_tuple().exponent == EPISODE_EXPONENT
    assert not got.is_signed() or got != 0


def test_a_long_mean_is_not_double_rounded() -> None:
    # 7 trades: the exact mean 0.1428571428571428... rounds once to ...143 (half-even, above half).
    rows = [trade(net_r=Decimal(1))] + [trade(net_r=Decimal(0)) for _ in range(6)]
    assert only(build_episodes(rows, PAPER)).episodes[0].mean_net_r == Decimal("0.142857142857")


_CONTEXT_MEAN_CASES = [
    (["123.456789", "0"], "61.728394500000"),  # exactly half at 1E-12: to even (...500000)
    (["123.4567890000015", "0"], "61.728394500001"),  # above half
    (["1", "0", "0"], "0.333333333333"),
    (["2", "0", "0"], "0.666666666667"),
    (["-999999.999999999999", "0"], "-500000.000000000000"),  # half, 18 digits: to even
    (["3E-12", "0"], "2E-12"),
    (["1E-12", "0"], "0E-12"),
]


@pytest.mark.parametrize("rounding", [ROUND_HALF_EVEN, ROUND_DOWN, ROUND_UP, ROUND_FLOOR])
@pytest.mark.parametrize("precision", [1, 3, 6, 28])
def test_the_mean_does_not_depend_on_the_ambient_decimal_context(
    precision: int, rounding: str
) -> None:
    for values, mean in _CONTEXT_MEAN_CASES:
        rows = [trade(net_r=Decimal(value)) for value in values]
        with localcontext() as context:
            context.prec = precision
            context.rounding = rounding
            got = only(build_episodes(rows, PAPER)).episodes[0].mean_net_r
        assert str(got) == str(Decimal(mean).quantize(EPISODE_QUANTUM))
        assert got.as_tuple().exponent == EPISODE_EXPONENT


def test_the_net_r_bound_does_not_depend_on_the_ambient_decimal_context() -> None:
    # Built before entering the low-precision context: arithmetic there would round them too.
    values = (MAX_ABS_NET_R + Decimal("0.4"), -MAX_ABS_NET_R - Decimal("0.4"))
    with localcontext() as context:
        context.prec = 6
        for value in values:
            with pytest.raises(ValueError, match="net_r magnitude"):
                trade(net_r=value)
        assert trade(net_r=-MAX_ABS_NET_R).net_r == -MAX_ABS_NET_R


# --- order independence -----------------------------------------------------------------------


def test_the_result_is_permutation_invariant() -> None:
    rows = [
        trade(net_r=Decimal("1.1")),
        trade(net_r=Decimal("-0.3"), trigger_exchange_ms=T0 + 2 * DAY),
        trade(net_r=Decimal(2), source="rule-2"),
        trade(net_r=Decimal("0.7"), lineage_ref="lin-b", cluster_ref="cl-eth"),
        trade(net_r=Decimal(5), kind=HYP),
        trade(net_r=Decimal("1E-13"), lineage_ref="lin-b", cluster_ref="cl-eth"),
    ]
    expected = build_episodes(rows, PAPER)
    assert [lineage.lineage_ref for lineage in expected.lineages] == ["lin-a", "lin-b"]
    for order in itertools.permutations(rows):
        assert build_episodes(order, PAPER) == expected
    assert build_episodes(iter(reversed(rows)), PAPER) == expected


# --- paper days from exchange ms only (M13-08) ------------------------------------------------


def test_paper_days_come_from_exchange_ms() -> None:
    lineage = only(
        build_episodes(
            [trade(trigger_exchange_ms=T0), trade(trigger_exchange_ms=T0 + 3 * DAY - 1)], PAPER
        )
    )
    assert lineage.paper_days == 2
    assert (lineage.first_exchange_ms, lineage.last_exchange_ms) == (T0, T0 + 3 * DAY - 1)
    # 1970 exchange times: a host-clock reading would give tens of thousands of days.
    old = only(
        build_episodes([trade(trigger_exchange_ms=0), trade(trigger_exchange_ms=5 * DAY)], PAPER)
    )
    assert old.paper_days == 5
    assert paper_days_between(10, 10 + DAY) == 1
    assert paper_days_between(10, 9 + DAY) == 0


def test_no_host_clock_and_no_now_parameter() -> None:
    assert list(inspect.signature(build_episodes).parameters) == ["trades", "book"]
    tree = ast.parse(inspect.getsource(paper_evidence))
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


# --- design_effect inputs, no n_eff and no money field ----------------------------------------


def test_cluster_labels_match_episode_values_for_design_effect() -> None:
    rows = [
        trade(net_r=Decimal(1), cluster_ref="cl-eth"),
        trade(net_r=Decimal(2), cluster_ref="cl-btc"),
        trade(net_r=Decimal(4), cluster_ref="cl-btc", trigger_exchange_ms=T0 + HOUR),
    ]
    lineage = only(build_episodes(rows, PAPER))
    assert lineage.episode_values == tuple(episode.mean_net_r for episode in lineage.episodes)
    assert lineage.episode_clusters == tuple(episode.cluster_ref for episode in lineage.episodes)
    assert list(zip(lineage.episode_clusters, lineage.episode_values, strict=True)) == [
        ("cl-btc", Decimal(2)),
        ("cl-eth", Decimal(1)),
        ("cl-btc", Decimal(4)),
    ]
    assert lineage.episode_count == len(lineage.episodes) == 3


@pytest.mark.parametrize("record", [PaperTrade, PaperEpisode, LineageEvidence, PaperEvidence])
def test_no_money_and_no_n_eff_field(record: type) -> None:
    names = [field.name.lower() for field in fields(record)]
    for banned in ("usd", "equity", "n_eff", "neff", "pnl"):
        assert not any(banned in name for name in names)


def test_records_are_frozen() -> None:
    evidence = build_episodes([trade()], PAPER)
    with pytest.raises(FrozenInstanceError):
        evidence.excluded_hypothetical = 1  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        trade().net_r = Decimal(0)  # type: ignore[misc]


# --- input refusals ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "changes",
    [
        {"trigger_exchange_ms": True},
        {"trigger_exchange_ms": MAX_EXCHANGE_MS + 1},
        {"trigger_exchange_ms": -1},
        {"trigger_exchange_ms": float(T0)},
        {"net_r": 1.0},
        {"net_r": 1},
        {"net_r": Decimal("NaN")},
        {"net_r": Decimal("Infinity")},
        {"net_r": MAX_ABS_NET_R + 1},
        {"net_r": -MAX_ABS_NET_R - 1},
        {"book": "PAPER"},
        {"kind": "PAPER_TRADE"},
        {"symbol": "btcusdt"},
        {"symbol": ""},
        {"symbol": b"BTCUSDT"},
        {"lineage_ref": ""},
        {"source": "rule 1"},
        {"cluster_ref": 7},
        {"lineage_ref": "x" * 201},
    ],
)
def test_invalid_trades_are_refused(changes: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"must|symbol"):
        trade(**changes)


def test_the_bounds_themselves_are_accepted() -> None:
    assert trade(trigger_exchange_ms=MAX_EXCHANGE_MS).trigger_exchange_ms == MAX_EXCHANGE_MS
    assert trade(net_r=-MAX_ABS_NET_R).net_r == -MAX_ABS_NET_R
    assert trade(lineage_ref="x" * 200).lineage_ref == "x" * 200


@pytest.mark.parametrize("book", ["PAPER", None])
def test_build_refuses_a_book_that_is_not_a_risk_book(book: object) -> None:
    with pytest.raises(ValueError, match="book must be a RiskBook"):
        build_episodes([trade()], book)  # type: ignore[arg-type]


@pytest.mark.parametrize("rows", [[object()], [trade(), "row"], b"rows", "rows"])
def test_build_refuses_rows_that_are_not_paper_trades(rows: object) -> None:
    with pytest.raises(ValueError, match="PaperTrade"):
        build_episodes(rows, PAPER)  # type: ignore[arg-type]


@pytest.mark.parametrize("value", [True, MAX_EXCHANGE_MS + 1, -1])
def test_helpers_refuse_bool_and_out_of_bound_ms(value: object) -> None:
    with pytest.raises(ValueError, match="exchange milliseconds"):
        episode_hour_bucket(value)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="exchange milliseconds"):
        paper_days_between(0, value)  # type: ignore[arg-type]


def test_days_refuse_a_reversed_span() -> None:
    with pytest.raises(ValueError, match="before the first"):
        paper_days_between(DAY, 0)


# --- net R inside the exchange_models number bounds -------------------------------------------


def test_the_net_r_number_bounds_are_imported_from_exchange_models() -> None:
    tree = ast.parse(inspect.getsource(paper_evidence))
    imported = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "trader_domain.exchange_models"
        for alias in node.names
    }
    assert {"DECIMAL_MAX_DIGITS", "DECIMAL_MAX_EXPONENT"} <= imported
    assert vars(paper_evidence)["DECIMAL_MAX_DIGITS"] == exchange_models.DECIMAL_MAX_DIGITS == 40
    assert vars(paper_evidence)["DECIMAL_MAX_EXPONENT"] == exchange_models.DECIMAL_MAX_EXPONENT
    assert exchange_models.DECIMAL_MAX_EXPONENT == 30


NET_R_REFUSALS: dict[str, tuple[str, str]] = {
    "an adjusted exponent of -31": ("1E-31", r"adjusted exponent"),
    "the value the reviewer measured at 1.76 s": ("1E-3000000", r"adjusted exponent"),
    "the CPU and memory DoS value": ("1E-999999999", r"adjusted exponent"),
    "a zero far below the bound": ("0E-31", r"adjusted exponent"),
    "an adjusted exponent of +31": ("1E+31", r"adjusted exponent"),
    "41 digits": ("0." + "1" * 41, r"at most 40 digits"),
    "41 digits below the magnitude bound": ("999999." + "9" * 35, r"at most 40 digits"),
}


@pytest.mark.parametrize("name", sorted(NET_R_REFUSALS))
def test_net_r_outside_the_number_bounds_is_refused(name: str) -> None:
    text, message = NET_R_REFUSALS[name]
    value = Decimal(text)
    with pytest.raises(ValueError, match=message):
        trade(net_r=value)


@pytest.mark.parametrize(
    "text", ["1E-30", "-1E-30", "0E-30", "0E-12", "0." + "1" * 40, "-999999." + "9" * 34, "1E+6"]
)
def test_net_r_at_the_number_bounds_is_accepted(text: str) -> None:
    value = Decimal(text)
    assert trade(net_r=value).net_r == value


def test_a_zero_net_r_is_bounded_like_exchange_models_to_decimal() -> None:
    """A zero of a fine exponent is refused, as the domain-wide ``to_decimal`` refuses it; the
    zero of the episode quantum is accepted by both (the deliberate difference from
    ``fill_calibration._decimal``, which exempts zero: the module docstring)."""
    fine, quantum = Decimal("0E-31"), Decimal("0E-12")
    assert fine == quantum == 0  # equal numbers: only the exponent bound tells them apart
    with pytest.raises(ValueError, match=r"adjusted exponent"):
        trade(net_r=fine)
    with pytest.raises(ValueError, match=r"number out of range"):
        exchange_models.to_decimal(fine)
    assert trade(net_r=quantum).net_r.as_tuple() == quantum.as_tuple()
    assert exchange_models.to_decimal(quantum).as_tuple() == quantum.as_tuple()


def test_a_mean_of_bounded_values_is_exact() -> None:
    rows = [trade(net_r=Decimal("0." + "1" * 40)), trade(net_r=Decimal("1E-30"))]
    mean = only(build_episodes(rows, PAPER)).episodes[0].mean_net_r
    assert mean == Decimal("0.055555555556")  # 0.0555...5556 rounds up past half
    assert mean.as_tuple().exponent == EPISODE_EXPONENT


# --- the trade limit is enforced while the iterable is consumed --------------------------------


def _counted_stream(total: int, pulled: list[int]) -> Iterator[PaperTrade]:
    """``total`` valid trades; every row the consumer pulls is recorded in ``pulled``."""
    for index in range(total):
        pulled.append(index)
        yield trade(trigger_exchange_ms=T0 + index)


def test_the_trade_limit_is_enforced_while_consuming(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(paper_evidence, "MAX_TRADES", 3)
    pulled: list[int] = []
    stream = _counted_stream(50, pulled)
    with pytest.raises(ValueError, match=r"at most 3 trades"):
        paper_evidence.build_episodes(stream, PAPER)
    assert len(pulled) == 4  # MAX_TRADES + 1 rows, never the other 46
    exact: list[int] = []
    assert only(paper_evidence.build_episodes(_counted_stream(3, exact), PAPER)).trade_count == 3
    assert len(exact) == 3


def test_the_trade_limit_is_the_pinned_constant() -> None:
    assert MAX_TRADES == 10_000_000
    assert MAX_HOUR_BUCKET == MAX_EXCHANGE_MS // EPISODE_BUCKET_MS


# --- one pass per lineage gives the same episodes ----------------------------------------------


def test_each_lineage_gets_exactly_its_own_episodes_in_key_order() -> None:
    rows = [
        trade(lineage_ref=lineage, source=source, trigger_exchange_ms=T0 + hour * HOUR)
        for lineage in ("lin-c", "lin-a", "lin-b")
        for hour in (2, 0, 1)
        for source in ("rule-2", "rule-1")
    ]
    evidence = build_episodes(rows, PAPER)
    assert [lineage.lineage_ref for lineage in evidence.lineages] == ["lin-a", "lin-b", "lin-c"]
    sources = ("rule-1", "rule-2")
    expected = [(T0 // HOUR + hour, source) for hour in range(3) for source in sources]
    for lineage in evidence.lineages:
        assert {episode.lineage_ref for episode in lineage.episodes} == {lineage.lineage_ref}
        keys = [(episode.hour_bucket, episode.source) for episode in lineage.episodes]
        assert keys == expected
        assert lineage.trade_count == lineage.episode_count == 6


# --- PaperEpisode carries its own invariants ---------------------------------------------------


def _episode() -> PaperEpisode:
    return only(build_episodes([trade()], PAPER)).episodes[0]


EPISODE_REFUSALS: dict[str, tuple[dict[str, Any], str]] = {
    "an empty lineage ref": ({"lineage_ref": ""}, r"lineage_ref must be"),
    "a source with a space": ({"source": "rule 1"}, r"source must be"),
    "a cluster as an int": ({"cluster_ref": 7}, r"cluster_ref must be"),
    "a negative hour": ({"hour_bucket": -1}, r"hour_bucket must be"),
    "an hour past the last": ({"hour_bucket": MAX_HOUR_BUCKET + 1}, r"hour_bucket must be"),
    "an hour as a bool": ({"hour_bucket": True}, r"hour_bucket must be"),
    "no trade": ({"trade_count": 0}, r"from 1 to"),
    "a negative count": ({"trade_count": -50}, r"from 1 to"),
    "a count past the limit": ({"trade_count": MAX_TRADES + 1}, r"from 1 to"),
    "a count as a bool": ({"trade_count": True}, r"from 1 to"),
    "a mean of another exponent": ({"mean_net_r": Decimal(2)}, r"mean_net_r must be"),
    "a mean as a float": ({"mean_net_r": 2.0}, r"mean_net_r must be"),
    "a NaN mean": ({"mean_net_r": Decimal("NaN")}, r"mean_net_r must be"),
    "a mean past the bound": ({"mean_net_r": Decimal("1000000.000000000001")}, r"mean_net_r"),
}


@pytest.mark.parametrize("name", sorted(EPISODE_REFUSALS))
def test_an_invalid_episode_cannot_be_constructed(name: str) -> None:
    good = _episode()
    assert replace(good) == good
    changes, message = EPISODE_REFUSALS[name]
    with pytest.raises(ValueError, match=message):
        replace(good, **changes)


def test_the_episode_bounds_themselves_are_accepted() -> None:
    good = _episode()
    edge = Decimal("1000000.000000000000")
    assert replace(good, hour_bucket=MAX_HOUR_BUCKET).hour_bucket == MAX_HOUR_BUCKET
    assert replace(good, hour_bucket=0).hour_bucket == 0
    assert replace(good, trade_count=MAX_TRADES).trade_count == MAX_TRADES
    assert replace(good, mean_net_r=-edge).mean_net_r == -edge


# --- LineageEvidence carries its own invariants ------------------------------------------------


def lineage_of(*rows: PaperTrade) -> LineageEvidence:
    return only(build_episodes(rows, PAPER))


def genuine() -> LineageEvidence:
    """Two episodes: hour T0 (cl-btc, 2 trades, mean 2) and hour T0 + 14 d (cl-eth, 1 trade)."""
    return lineage_of(
        trade(trigger_exchange_ms=T0 + 10, net_r=Decimal(1)),
        trade(trigger_exchange_ms=T0 + 20, net_r=Decimal(3)),
        trade(trigger_exchange_ms=T0 + 14 * DAY, cluster_ref="cl-eth"),
    )


def one_day() -> LineageEvidence:
    return lineage_of(trade(trigger_exchange_ms=T0), trade(trigger_exchange_ms=T0 + DAY))


def one_hour() -> LineageEvidence:
    """One episode: two trades inside the exchange hour that starts at T0."""
    return lineage_of(trade(trigger_exchange_ms=T0 + 10), trade(trigger_exchange_ms=T0 + 20))


class _Text(str):
    """A str subclass: equal to its text, but not exactly a ``str``."""

    __slots__ = ()


def _floats(good: LineageEvidence) -> tuple[object, ...]:
    """The episode means as floats: each compares equal to its Decimal mean."""
    return tuple(float(value) for value in good.episode_values)


def _subclass_cluster(good: LineageEvidence) -> tuple[object, ...]:
    """The episode clusters with the first one as a str subclass of the same text."""
    first, *others = good.episode_clusters
    return (_Text(first), *others)


_REVERSED_IN_ONE_HOUR: Final = {
    "first_exchange_ms": T0 + 20,
    "last_exchange_ms": T0 + 10,
    "paper_days": (T0 + 10 - (T0 + 20)) // DAY,  # the raw negative quotient, -1
}


def _counts(*counts: int) -> tuple[PaperEpisode, ...]:
    """The genuine episodes with their trade counts written AFTER their constructor."""
    episodes = tuple(replace(episode) for episode in genuine().episodes)
    for episode, count in zip(episodes, counts, strict=True):
        object.__setattr__(episode, "trade_count", count)
    return episodes


def _look_alike(episode: PaperEpisode) -> object:
    """An object with every field of the episode, but not a PaperEpisode."""
    return SimpleNamespace(**{item.name: getattr(episode, item.name) for item in fields(episode)})


def _twice(good: LineageEvidence) -> dict[str, Any]:
    """The first episode twice, with counts, span and lists that agree with that."""
    first = good.episodes[0]
    return {
        "episodes": (first, first),
        "trade_count": 2 * first.trade_count,
        "episode_count": 2,
        "last_exchange_ms": T0 + 20,
        "paper_days": 0,
        "episode_values": (first.mean_net_r,) * 2,
        "episode_clusters": (first.cluster_ref,) * 2,
    }


_Forgery = tuple[Callable[[], LineageEvidence], Callable[[LineageEvidence], dict[str, Any]], str]

LINEAGE_FORGERIES: dict[str, _Forgery] = {
    "a lineage ref with a space": (genuine, lambda _g: {"lineage_ref": "lin a"}, r"lineage_ref"),
    "no episodes": (
        genuine,
        lambda _g: {
            "episodes": (),
            "trade_count": 0,
            "episode_count": 0,
            "episode_values": (),
            "episode_clusters": (),
        },
        r"non-empty tuple",
    ),
    "a list of episodes": (genuine, lambda g: {"episodes": list(g.episodes)}, r"non-empty tuple"),
    "a row that is not an episode": (
        genuine,
        lambda g: {"episodes": (g.episodes[0], object())},
        r"must be a PaperEpisode",
    ),
    "an episode look-alike": (
        genuine,
        lambda g: {"episodes": (_look_alike(g.episodes[0]), g.episodes[1])},
        r"must be a PaperEpisode",
    ),
    "a negative episode count": (genuine, lambda _g: {"episodes": _counts(4, -1)}, r"from 1 to"),
    "a zero episode count": (genuine, lambda _g: {"episodes": _counts(3, 0)}, r"from 1 to"),
    "an episode of another lineage": (
        genuine,
        lambda g: {"episodes": (replace(g.episodes[0], lineage_ref="lin-b"), g.episodes[1])},
        r"another lineage",
    ),
    "an episode twice": (genuine, _twice, r"each key once"),
    "episodes out of order": (
        genuine,
        lambda g: {
            "episodes": g.episodes[::-1],
            "episode_values": g.episode_values[::-1],
            "episode_clusters": g.episode_clusters[::-1],
        },
        r"each key once",
    ),
    "trades off the episodes": (genuine, lambda _g: {"trade_count": 4}, r"sum of the episode"),
    "episode count off the episodes": (
        genuine,
        lambda _g: {"episode_count": 1},
        r"number of episodes",
    ),
    "a reversed span": (genuine, lambda _g: {"first_exchange_ms": T0 + 20 * DAY}, r"before the"),
    "a reversed span inside one hour": (
        one_hour,
        lambda _g: dict(_REVERSED_IN_ONE_HOUR),
        r"before the first",
    ),
    "an exchange ms below 0": (genuine, lambda _g: {"last_exchange_ms": -1}, r"exchange milli"),
    "a span started early with matching days": (
        genuine,
        lambda _g: {
            "first_exchange_ms": T0 - HOUR,
            "paper_days": paper_days_between(T0 - HOUR, T0 + 14 * DAY),
        },
        r"start in the first episode hour",
    ),
    "a span stretched with matching days": (
        genuine,
        lambda _g: {
            "last_exchange_ms": T0 + 30 * DAY,
            "paper_days": paper_days_between(T0 + 10, T0 + 30 * DAY),
        },
        r"end in the last episode hour",
    ),
    "paper days off the span": (genuine, lambda _g: {"paper_days": 30}, r"paper_days must be"),
    "paper days as a bool": (one_day, lambda _g: {"paper_days": True}, r"paper_days must be"),
    "values off the episodes": (
        genuine,
        lambda g: {"episode_values": g.episode_values[::-1]},
        r"episode_values must be",
    ),
    "clusters off the episodes": (
        genuine,
        lambda g: {"episode_clusters": g.episode_clusters[::-1]},
        r"episode_clusters must be",
    ),
    "values as floats": (
        genuine,
        lambda g: {"episode_values": _floats(g)},
        r"episode_values must be",
    ),
    "values of another exponent": (
        genuine,
        lambda _g: {"episode_values": (Decimal(2), Decimal(1))},
        r"episode_values must be",
    ),
    "values as a list": (
        genuine,
        lambda g: {"episode_values": list(g.episode_values)},
        r"episode_values must be",
    ),
    "values one short": (
        genuine,
        lambda g: {"episode_values": g.episode_values[:-1]},
        r"episode_values must be",
    ),
    "cluster as a str subclass": (
        genuine,
        lambda g: {"episode_clusters": _subclass_cluster(g)},
        r"episode_clusters must be",
    ),
    "clusters as a list": (
        genuine,
        lambda g: {"episode_clusters": list(g.episode_clusters)},
        r"episode_clusters must be",
    ),
    "clusters one short": (
        genuine,
        lambda g: {"episode_clusters": g.episode_clusters[:-1]},
        r"episode_clusters must be",
    ),
}


def test_the_genuine_lineages_are_what_the_forgeries_assume() -> None:
    good = genuine()
    assert [episode.trade_count for episode in good.episodes] == [2, 1]
    assert [episode.hour_bucket for episode in good.episodes] == [T0 // HOUR, T0 // HOUR + 336]
    assert (good.first_exchange_ms, good.last_exchange_ms, good.paper_days) == (
        T0 + 10,
        T0 + 14 * DAY,
        13,
    )
    assert good.first_exchange_ms // HOUR == min(e.hour_bucket for e in good.episodes)
    assert good.last_exchange_ms // HOUR == max(e.hour_bucket for e in good.episodes)
    assert one_day().paper_days == 1
    # Each representation forgery is EQUAL to the genuine tuple, so the old tuple comparison
    # accepted it (lesson 58); only the per-item type and as_tuple checks refuse it.
    assert _floats(good) == good.episode_values
    assert (Decimal(2), Decimal(1)) == good.episode_values
    assert [value.as_tuple().exponent for value in good.episode_values] == [-12, -12]
    assert _subclass_cluster(good) == good.episode_clusters
    assert type(_subclass_cluster(good)[0]) is not str
    # The reversed span inside one hour: one episode, first and last in the same hour bucket.
    short = one_hour()
    assert (short.episode_count, short.paper_days) == (1, 0)
    assert T0 // HOUR == (T0 + 10) // HOUR == (T0 + 20) // HOUR == short.episodes[0].hour_bucket
    assert _REVERSED_IN_ONE_HOUR["paper_days"] == -1
    # Each count forgery keeps the sum, so only the per-episode bound can see it.
    assert sum(episode.trade_count for episode in _counts(4, -1)) == good.trade_count
    assert sum(episode.trade_count for episode in _counts(3, 0)) == good.trade_count


@pytest.mark.parametrize("name", sorted(LINEAGE_FORGERIES))
def test_a_lineage_that_breaks_an_invariant_cannot_be_constructed(name: str) -> None:
    base, changes, message = LINEAGE_FORGERIES[name]
    good = base()
    assert replace(good) == good  # the genuine record is accepted as it is
    forged = changes(good)
    with pytest.raises(ValueError, match=message):
        replace(good, **forged)


@pytest.mark.parametrize("name", sorted(LINEAGE_FORGERIES))
def test_a_lineage_changed_after_its_constructor_fails_its_own_check(name: str) -> None:
    base, changes, message = LINEAGE_FORGERIES[name]
    copy = replace(base())
    for field_name, value in changes(copy).items():
        object.__setattr__(copy, field_name, value)
    with pytest.raises(ValueError, match=message):
        LineageEvidence.__post_init__(copy)


# --- PaperEvidence carries its own invariants --------------------------------------------------


def two_lineages() -> PaperEvidence:
    """lin-a and lin-b, one trade each, and one HYPOTHETICAL row excluded."""
    return build_episodes([trade(), trade(lineage_ref="lin-b"), trade(kind=HYP)], PAPER)


def _ref_forged(evidence: PaperEvidence, ref: object) -> tuple[LineageEvidence, ...]:
    """The lineages of ``evidence`` with the first one's ref written AFTER its constructor."""
    first = replace(evidence.lineages[0])
    object.__setattr__(first, "lineage_ref", ref)
    return (first, *evidence.lineages[1:])


def _lineage_look_alike(lineage: LineageEvidence) -> object:
    """An object with every field of the lineage, but not a LineageEvidence."""
    return SimpleNamespace(**{item.name: getattr(lineage, item.name) for item in fields(lineage)})


_EvidenceForgery = tuple[Callable[[PaperEvidence], dict[str, Any]], str]
_EXCLUDED: Final = r"excluded_hypothetical must be"

EVIDENCE_FORGERIES: dict[str, _EvidenceForgery] = {
    "the book as text": (lambda _g: {"book": "PAPER"}, r"book must be a RiskBook"),
    "lineages as a list": (
        lambda g: {"lineages": list(g.lineages)},
        r"tuple of LineageEvidence",
    ),
    "a lineage look-alike": (
        lambda g: {"lineages": (_lineage_look_alike(g.lineages[0]), g.lineages[1])},
        r"tuple of LineageEvidence",
    ),
    "a lineage ref with a space": (
        lambda g: {"lineages": _ref_forged(g, "lin a")},
        r"evidence lineage_ref must be",
    ),
    "an unhashable lineage ref": (
        lambda g: {"lineages": _ref_forged(g, ["lin-a"])},
        r"evidence lineage_ref must be",
    ),
    "lineages out of order": (
        lambda g: {"lineages": g.lineages[::-1]},
        r"ordered by lineage_ref",
    ),
    "a lineage twice": (
        lambda g: {"lineages": (g.lineages[0], g.lineages[0])},
        r"ordered by lineage_ref",
    ),
    "a negative excluded count": (lambda _g: {"excluded_hypothetical": -1}, _EXCLUDED),
    "an excluded count as a bool": (lambda _g: {"excluded_hypothetical": True}, _EXCLUDED),
    "an excluded count as a float": (lambda _g: {"excluded_hypothetical": 1.0}, _EXCLUDED),
    "an excluded count past the limit": (
        lambda _g: {"excluded_hypothetical": MAX_TRADES + 1},
        _EXCLUDED,
    ),
}


def test_the_genuine_evidence_is_what_the_forgeries_assume() -> None:
    good = two_lineages()
    assert [lineage.lineage_ref for lineage in good.lineages] == ["lin-a", "lin-b"]
    assert good.excluded_hypothetical == 1
    # The spaced ref keeps the order, so only the ref check can refuse it.
    spaced = [lineage.lineage_ref for lineage in _ref_forged(good, "lin a")]
    assert spaced == sorted(spaced) == ["lin a", "lin-b"]
    PaperEvidence.__post_init__(good)


@pytest.mark.parametrize("name", sorted(EVIDENCE_FORGERIES))
def test_evidence_that_breaks_an_invariant_cannot_be_constructed(name: str) -> None:
    changes, message = EVIDENCE_FORGERIES[name]
    good = two_lineages()
    assert replace(good) == good  # the genuine record is accepted as it is
    forged = changes(good)
    with pytest.raises(ValueError, match=message):
        replace(good, **forged)


@pytest.mark.parametrize("name", sorted(EVIDENCE_FORGERIES))
def test_evidence_changed_after_its_constructor_fails_its_own_check(name: str) -> None:
    changes, message = EVIDENCE_FORGERIES[name]
    copy = replace(two_lineages())
    for field_name, value in changes(copy).items():
        object.__setattr__(copy, field_name, value)
    with pytest.raises(ValueError, match=message):
        PaperEvidence.__post_init__(copy)


def test_build_episodes_gives_the_evidence_its_own_check_accepts() -> None:
    """``build_episodes`` sorts the lineages by ref, each once, and counts the excluded rows."""
    rows = [trade(lineage_ref=ref) for ref in ("lin-c", "lin-a", "lin-b", "lin-a")]
    evidence = build_episodes([*rows, trade(kind=HYP), trade(kind=HYP)], PAPER)
    assert [lineage.lineage_ref for lineage in evidence.lineages] == ["lin-a", "lin-b", "lin-c"]
    assert type(evidence.lineages) is tuple
    assert evidence.excluded_hypothetical == 2
    PaperEvidence.__post_init__(evidence)
    assert replace(evidence) == evidence


def test_the_evidence_bounds_themselves_are_accepted() -> None:
    good = two_lineages()
    assert replace(good, excluded_hypothetical=0).excluded_hypothetical == 0
    assert replace(good, excluded_hypothetical=MAX_TRADES).excluded_hypothetical == MAX_TRADES
    assert replace(good, lineages=()).lineages == ()
    assert replace(good, lineages=good.lineages[1:]).lineages == good.lineages[1:]


# --- lesson 81: each guard has a mutant that turns it RED --------------------------------------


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
    """How many expression nodes of the real ``paper_evidence.<qualname>`` the selector names,
    both sides normalised through ``ast.unparse`` (quotes, spacing and indentation do not count).

    A text fragment can parse as another expression (``not tuple or not episodes``) and name no
    node at all; a whole node named once counts 1."""
    text = Path(inspect.getfile(paper_evidence)).read_bytes().decode("utf-8")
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
    """The REAL source of ``paper_evidence.<qualname>`` with ``edits`` (each anchor exactly once),
    compiled, bound to the module's own live globals (so a module constant a scenario patches is
    the one the mutant reads) and put in place with monkeypatch; nothing on disk changes.
    """
    path = Path(inspect.getfile(paper_evidence))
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
    namespace: dict[str, object] = dict(vars(paper_evidence))
    exec(compile(source, str(path), "exec"), namespace)  # noqa: S102 - the in-memory mutant
    compiled = namespace[name]
    if type(compiled) is not FunctionType:
        raise MutantNotAppliedError(qualname)
    mutant = FunctionType(
        compiled.__code__, vars(paper_evidence), name, compiled.__defaults__, compiled.__closure__
    )
    mutant.__kwdefaults__ = compiled.__kwdefaults__
    owner: object = getattr(paper_evidence, owner_name) if owner_name else paper_evidence
    monkeypatch.setattr(owner, name, mutant)


def assert_bites(scenario: Callable[[], object]) -> None:
    """Run a killing scenario on the mutant: one of its own assertions must fail."""
    try:
        scenario()
    except AssertionError:
        return
    pytest.fail("the scenario passed on the mutant: this guard does not bite")


def assert_refused(call: Callable[[], object], message: str) -> None:
    """The call is refused with a ValueError whose text matches ``message``, the text of the
    intended guard. A returned value, or a refusal by another guard, fails the scenario."""
    try:
        call()
    except ValueError as error:
        if re.search(message, str(error)) is None:
            raise AssertionError(f"refused by another guard: {error}") from error
        return
    raise AssertionError("the call was not refused")


def refused_forgery(name: str) -> None:
    base, changes, message = LINEAGE_FORGERIES[name]
    good = base()
    forged = changes(good)
    assert_refused(lambda: replace(good, **forged), message)


def refused_evidence(name: str) -> None:
    changes, message = EVIDENCE_FORGERIES[name]
    good = two_lineages()
    forged = changes(good)
    assert_refused(lambda: replace(good, **forged), message)


def scenario_a_fine_zero_is_refused() -> None:
    assert_refused(lambda: trade(net_r=Decimal("0E-31")), r"adjusted exponent")
    assert trade(net_r=Decimal("0E-12")).net_r == 0


def scenario_a_tiny_exponent_is_refused() -> None:
    assert_refused(lambda: trade(net_r=Decimal("1E-31")), r"adjusted exponent")
    assert_refused(lambda: trade(net_r=Decimal("1E-999999999")), r"adjusted exponent")


def scenario_too_many_digits_are_refused() -> None:
    assert_refused(lambda: trade(net_r=Decimal("0." + "1" * 41)), r"at most 40 digits")


def scenario_the_trade_limit_stops_the_iteration() -> None:
    pulled: list[int] = []
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(paper_evidence, "MAX_TRADES", 3)
        stream = _counted_stream(50, pulled)
        assert_refused(lambda: paper_evidence.build_episodes(stream, PAPER), r"at most 3 trades")
    assert len(pulled) == 4


def scenario_an_episode_source_is_checked() -> None:
    good = _episode()
    assert_refused(lambda: replace(good, source="rule 1"), r"source must be")


def scenario_an_episode_hour_is_bounded() -> None:
    good = _episode()
    assert_refused(lambda: replace(good, hour_bucket=-1), r"hour_bucket must be")
    assert_refused(lambda: replace(good, hour_bucket=MAX_HOUR_BUCKET + 1), r"hour_bucket must be")


def scenario_an_episode_holds_at_least_one_trade() -> None:
    good = _episode()
    assert_refused(lambda: replace(good, trade_count=0), r"from 1 to")
    refused_forgery("a negative episode count")


def scenario_an_episode_mean_has_its_form() -> None:
    good = _episode()
    assert_refused(lambda: replace(good, mean_net_r=Decimal(2)), r"mean_net_r must be")


def scenario_episodes_are_ordered_each_once() -> None:
    refused_forgery("an episode twice")
    refused_forgery("episodes out of order")


def scenario_an_empty_lineage_is_refused() -> None:
    """The empty-lineage guard of ``_check_episodes`` observed on its own: called directly, with
    no ``_check_span`` after it, it refuses an empty tuple, so on the mutant it RETURNS and the
    kill does not rest on a refusal text. Through the constructor (the path the PaperGate
    re-runs) the empty lineage goes on to ``_check_span``, whose ``min(hours)`` is the second
    fence: there the kill is the message pin of ``refused_forgery`` only
    (``test_an_empty_lineage_meets_min_as_its_second_fence``)."""
    assert_refused(lambda: paper_evidence._check_episodes("lin-a", ()), r"non-empty tuple")
    refused_forgery("no episodes")


_SPAN_DAYS = "days = paper_days_between(first_exchange_ms, last_exchange_ms)"
_VALUE_CHECK = "type(value) is not Decimal or value.as_tuple() != episode.mean_net_r.as_tuple()"
_CLUSTER_CHECK = "type(cluster) is not str or cluster != episode.cluster_ref"

MUTANTS: dict[str, tuple[str, list[tuple[str, str]], Callable[[], None]]] = {
    "net_r adjusted exponent unbounded": (
        "_check_net_r",
        [("if abs(value.adjusted()) > DECIMAL_MAX_EXPONENT:", "if False:")],
        scenario_a_tiny_exponent_is_refused,
    ),
    "zero exempt from the exponent bound": (
        "_check_net_r",
        [
            (
                "if abs(value.adjusted()) > DECIMAL_MAX_EXPONENT:",
                "if value and abs(value.adjusted()) > DECIMAL_MAX_EXPONENT:",
            )
        ],
        scenario_a_fine_zero_is_refused,
    ),
    "net_r digits unbounded": (
        "_check_net_r",
        [("if len(value.as_tuple().digits) > DECIMAL_MAX_DIGITS:", "if False:")],
        scenario_too_many_digits_are_refused,
    ),
    "trade limit dropped": (
        "build_episodes",
        [("if index >= MAX_TRADES:", "if False:")],
        scenario_the_trade_limit_stops_the_iteration,
    ),
    "trades materialised before the limit": (
        "build_episodes",
        [("enumerate(trades)", "enumerate(tuple(trades))")],
        scenario_the_trade_limit_stops_the_iteration,
    ),
    "episode refs not checked": (
        "PaperEpisode.__post_init__",
        [('_ref(self.source, "source")', "None")],
        scenario_an_episode_source_is_checked,
    ),
    "episode hour unbounded": (
        "PaperEpisode.__post_init__",
        [("not 0 <= self.hour_bucket <= MAX_HOUR_BUCKET", "False")],
        scenario_an_episode_hour_is_bounded,
    ),
    "an episode of no trade accepted": (
        "PaperEpisode.__post_init__",
        [("not 1 <= self.trade_count", "not -MAX_TRADES <= self.trade_count")],
        scenario_an_episode_holds_at_least_one_trade,
    ),
    "episode mean form not checked": (
        "PaperEpisode.__post_init__",
        [('raise ValueError("mean_net_r must be', '_ = ValueError("mean_net_r must be')],
        scenario_an_episode_mean_has_its_form,
    ),
    "an empty lineage accepted": (
        "_check_episodes",
        [("type(episodes) is not tuple or not episodes", "type(episodes) is not tuple")],
        scenario_an_empty_lineage_is_refused,
    ),
    "episode type not checked": (
        "_check_episodes",
        [("if type(episode) is not PaperEpisode:", "if False:")],
        lambda: refused_forgery("an episode look-alike"),
    ),
    "episodes not checked again in the lineage": (
        "_check_episodes",
        [("PaperEpisode.__post_init__(episode)", "None")],
        lambda: refused_forgery("a negative episode count"),
    ),
    "another lineage's episode accepted": (
        "_check_episodes",
        [("if episode.lineage_ref != lineage_ref:", "if False:")],
        lambda: refused_forgery("an episode of another lineage"),
    ),
    "episode order not checked": (
        "_check_episodes",
        [("if any(earlier >= later for earlier, later in pairwise(keys)):", "if False:")],
        scenario_episodes_are_ordered_each_once,
    ),
    "lineage ref not checked": (
        "LineageEvidence.__post_init__",
        [('_ref(self.lineage_ref, "lineage_ref")', "None")],
        lambda: refused_forgery("a lineage ref with a space"),
    ),
    "trade count not checked": (
        "LineageEvidence.__post_init__",
        [("if type(self.trade_count) is not int or self.trade_count != trades:", "if False:")],
        lambda: refused_forgery("trades off the episodes"),
    ),
    "episode count not checked": (
        "LineageEvidence.__post_init__",
        [
            (
                "if type(self.episode_count) is not int or self.episode_count != len(episodes):",
                "if False:",
            )
        ],
        lambda: refused_forgery("episode count off the episodes"),
    ),
    "values not checked": (
        "LineageEvidence.__post_init__",
        [(f"if {_VALUE_CHECK}:", "if False:")],
        lambda: refused_forgery("values off the episodes"),
    ),
    "values compared by number only": (
        "LineageEvidence.__post_init__",
        [(_VALUE_CHECK, "value != episode.mean_net_r")],
        lambda: refused_forgery("values as floats"),
    ),
    "values compared without their exponent": (
        "LineageEvidence.__post_init__",
        [("value.as_tuple() != episode.mean_net_r.as_tuple()", "value != episode.mean_net_r")],
        lambda: refused_forgery("values of another exponent"),
    ),
    "values container not checked": (
        "LineageEvidence.__post_init__",
        [("if type(values) is not tuple or len(values)", "if len(values)")],
        lambda: refused_forgery("values as a list"),
    ),
    "values length not checked": (
        "LineageEvidence.__post_init__",
        [(" or len(values) != len(episodes)", "")],
        lambda: refused_forgery("values one short"),
    ),
    "clusters not checked": (
        "LineageEvidence.__post_init__",
        [(f"if {_CLUSTER_CHECK}:", "if False:")],
        lambda: refused_forgery("clusters off the episodes"),
    ),
    "clusters compared without their type": (
        "LineageEvidence.__post_init__",
        [("type(cluster) is not str or ", "")],
        lambda: refused_forgery("cluster as a str subclass"),
    ),
    "clusters container not checked": (
        "LineageEvidence.__post_init__",
        [("if type(clusters) is not tuple or len(clusters)", "if len(clusters)")],
        lambda: refused_forgery("clusters as a list"),
    ),
    "clusters length not checked": (
        "LineageEvidence.__post_init__",
        [(" or len(clusters) != len(episodes)", "")],
        lambda: refused_forgery("clusters one short"),
    ),
    "span bounds not validated": (
        "_check_span",
        [(_SPAN_DAYS, "days = (last_exchange_ms - first_exchange_ms) // EXCHANGE_DAY_MS")],
        lambda: refused_forgery("a reversed span inside one hour"),
    ),
    "span start not checked": (
        "_check_span",
        [("if first_exchange_ms // EPISODE_BUCKET_MS != min(hours):", "if False:")],
        lambda: refused_forgery("a span started early with matching days"),
    ),
    "span end not checked": (
        "_check_span",
        [("if last_exchange_ms // EPISODE_BUCKET_MS != max(hours):", "if False:")],
        lambda: refused_forgery("a span stretched with matching days"),
    ),
    "paper days not checked against the span": (
        "_check_span",
        [(" or paper_days != days", "")],
        lambda: refused_forgery("paper days off the span"),
    ),
    "paper days type not checked": (
        "_check_span",
        [("type(paper_days) is not int or ", "")],
        lambda: refused_forgery("paper days as a bool"),
    ),
    "evidence book not checked": (
        "PaperEvidence.__post_init__",
        [("if type(self.book) is not RiskBook:", "if False:")],
        lambda: refused_evidence("the book as text"),
    ),
    "evidence lineages container not checked": (
        "PaperEvidence.__post_init__",
        [("if type(lineages) is not tuple or any(", "if any(")],
        lambda: refused_evidence("lineages as a list"),
    ),
    "evidence lineage type not checked": (
        "PaperEvidence.__post_init__",
        [
            (
                "type(lineage) is not LineageEvidence for lineage in lineages",
                "False for lineage in lineages",
            )
        ],
        lambda: refused_evidence("a lineage look-alike"),
    ),
    "evidence lineage refs not checked": (
        "PaperEvidence.__post_init__",
        [('_ref(lineage.lineage_ref, "evidence lineage_ref")', "None")],
        lambda: refused_evidence("a lineage ref with a space"),
    ),
    "evidence lineage order not checked": (
        "PaperEvidence.__post_init__",
        [("if any(earlier >= later for earlier, later in pairwise(refs)):", "if False:")],
        lambda: refused_evidence("lineages out of order"),
    ),
    "a lineage twice in the evidence accepted": (
        "PaperEvidence.__post_init__",
        [("earlier >= later", "earlier > later")],
        lambda: refused_evidence("a lineage twice"),
    ),
    "excluded count type not checked": (
        "PaperEvidence.__post_init__",
        [("type(excluded) is not int or ", "")],
        lambda: refused_evidence("an excluded count as a bool"),
    ),
    "excluded count not bounded below": (
        "PaperEvidence.__post_init__",
        [("not 0 <= excluded <= MAX_TRADES", "not excluded <= MAX_TRADES")],
        lambda: refused_evidence("a negative excluded count"),
    ),
    "excluded count not bounded above": (
        "PaperEvidence.__post_init__",
        [("0 <= excluded <= MAX_TRADES", "0 <= excluded")],
        lambda: refused_evidence("an excluded count past the limit"),
    ),
}


@pytest.mark.parametrize("name", list(MUTANTS))
def test_each_guard_has_a_mutant_that_turns_it_red(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    qualname, edits, scenario = MUTANTS[name]
    scenario()  # GREEN on the real kernel
    install_mutant(monkeypatch, qualname, edits)
    assert_bites(scenario)  # RED on the mutant


def test_a_missing_mutant_anchor_is_not_an_assertion(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(MutantNotAppliedError):
        install_mutant(monkeypatch, "_check_net_r", [("no such anchor", "x")])
    with pytest.raises(MutantNotAppliedError):
        install_mutant(monkeypatch, "no_such_function", [("a", "b")])


def test_an_empty_lineage_meets_min_as_its_second_fence(monkeypatch: pytest.MonkeyPatch) -> None:
    """With the empty-lineage guard removed, the constructor still refuses an empty lineage:
    ``_check_span``'s ``min(hours)`` raises its own ValueError, the second fence. So through the
    constructor the mutant 'an empty lineage accepted' is told apart by the refusal text alone (a
    message pin); the direct call of ``_check_episodes`` is the kill that does not rest on it."""
    qualname, edits, _scenario = MUTANTS["an empty lineage accepted"]
    base, changes, message = LINEAGE_FORGERIES["no episodes"]
    good = base()
    forged = changes(good)
    install_mutant(monkeypatch, qualname, edits)
    assert paper_evidence._check_episodes("lin-a", ()) == ()
    with pytest.raises(ValueError, match=r"^min\(\)") as refused:
        replace(good, **forged)
    assert re.search(message, str(refused.value)) is None


NODE_SELECTED_MUTANTS = ("an empty lineage accepted",)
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
    assert nodes_named("_check_span", "min(hours)") == 1
    assert nodes_named("_check_span", "hours") > 1
    assert "not tuple or not episodes" in inspect.getsource(paper_evidence._check_episodes)
    assert nodes_named("_check_episodes", "not tuple or not episodes") == 0
