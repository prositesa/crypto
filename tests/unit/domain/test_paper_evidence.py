"""BT21c: PAPER evidence episodes per lineage; books never pooled, HYPOTHETICAL never counted."""

import ast
import inspect
import itertools
from dataclasses import FrozenInstanceError, fields, replace
from decimal import ROUND_DOWN, ROUND_FLOOR, ROUND_HALF_EVEN, ROUND_UP, Decimal, localcontext
from typing import Any

import pytest

from trader_domain import paper_evidence, paper_readiness
from trader_domain.paper_evidence import (
    EPISODE_BUCKET_MS,
    EPISODE_EXPONENT,
    EPISODE_QUANTUM,
    EPISODE_ROUNDING,
    MAX_ABS_NET_R,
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
        (["1E-40", "-1E-40"], "0E-12"),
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
