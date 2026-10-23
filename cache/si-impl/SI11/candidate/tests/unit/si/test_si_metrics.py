"""The metric vocabulary: ids, the hard-guard list, the v1 catalogue (si-design 4.10.1, SI11)."""

from decimal import Decimal

import pytest

from trader_domain.si_metrics import (
    CATALOGUE_V1,
    GAIN_ALPHA,
    HARD_GUARD_METRICS,
    METRIC_ID_MAX_CHARS,
    GainTest,
    MetricDirection,
    MetricRow,
    catalogue_row,
    in_catalogue,
    is_hard_guard,
    metric_row,
    parse_metric_id,
)


def test_the_closed_lists_are_the_plans_words() -> None:
    assert [test.value for test in GainTest] == [
        "MSPRT",
        "BOOTSTRAP_LCB",
        "HL_CI",
        "BINOMIAL",
        "POISSON_RATIO",
    ]
    assert [direction.value for direction in MetricDirection] == ["INCREASE", "DECREASE"]
    assert Decimal("0.05") == GAIN_ALPHA
    assert (
        frozenset(
            {
                "PROT.UNPROTECTED_SECONDS",
                "RECON.MISMATCH_COUNT",
                "RISK.UNEXPECTED_DECISION_DIFF",
                "GUARD.REFUSALS",
            }
        )
        == HARD_GUARD_METRICS
    )


def test_the_v1_catalogue_holds_the_plans_rows_in_order() -> None:
    assert [row.text for row in CATALOGUE_V1] == [
        "EXEC.ENTRY_SLIPPAGE_BPS",
        "EXEC.FILL_RATIO",
        "EXEC.ORDER_RTT_P99_MS",
        "EXEC.REJECT_RATE",
        "RISK.DECIDE_P99_MS",
        "CORE.LOOP_LAG_P99_MS",
        "CORE.FIRE_TO_WIRE_P99_MS",
        "CORE.EXCEPTIONS_PER_DAY{signature}",
        "CORE.RSS_MB",
        "DATA.STREAM_GAP_S_PER_DAY",
        "BRAIN.SCHEMA_FAIL_RATE",
        "BRAIN.BRIER_SKILL",
        "STRAT.NET_R_PER_TRADE",
        "OPP.CATCH_RATE",
        "OPP.MISSED_RATE{reason}",
        "NOTIFY.DELIVERY_FAIL",
        "PORTAL.SSE_LAG_P95_MS",
        "SYS.CPU_PCT{service}",
        "SYS.DISK_GROWTH_GB_DAY",
        "LAB.TRIALS_PER_DAY",
    ]
    assert not {row.base for row in CATALOGUE_V1} & HARD_GUARD_METRICS


def test_a_metric_id_splits_into_its_base_and_label_value() -> None:
    assert parse_metric_id("SYS.CPU_PCT{core}").base == "SYS.CPU_PCT"
    assert parse_metric_id("SYS.CPU_PCT{core}").label_value == "core"
    assert parse_metric_id("CORE.RSS_MB").label_value is None


@pytest.mark.parametrize(
    "text",
    [
        "",
        "CORE",
        "core.rss_mb",
        "CORE.RSS_MB{}",
        "CORE.RSS_MB{a b}",
        "CORE.RSS_MB{x}{y}",
        ".RSS_MB",
        "CORE.RSS_MB ",
        "CORE." + "X" * METRIC_ID_MAX_CHARS,
    ],
)
def test_a_malformed_metric_id_is_refused(text: str) -> None:
    with pytest.raises(ValueError, match="metric id"):
        parse_metric_id(text)


def test_a_metric_id_is_a_string() -> None:
    with pytest.raises(TypeError):
        parse_metric_id(b"CORE.RSS_MB")  # type: ignore[arg-type]


def test_an_id_refers_to_a_row_only_with_a_label_exactly_when_the_row_has_one() -> None:
    row = catalogue_row("SYS.CPU_PCT{core}")
    assert row is not None
    assert row.text == "SYS.CPU_PCT{service}"
    assert catalogue_row("SYS.CPU_PCT") is None
    assert catalogue_row("CORE.RSS_MB{core}") is None
    assert catalogue_row("CORE.RSS_MB") == metric_row("CORE.RSS_MB")
    assert catalogue_row("CORE.UNKNOWN_MS") is None


def test_the_hard_guard_metrics_are_in_the_catalogue_and_take_no_label() -> None:
    for name in HARD_GUARD_METRICS:
        assert is_hard_guard(name)
        assert in_catalogue(name)
        assert not is_hard_guard(f"{name}{{x}}")
    assert not is_hard_guard("CORE.RSS_MB")
    assert in_catalogue("OPP.MISSED_RATE{STALE_DATA}")
    assert not in_catalogue("OPP.MISSED_RATE")


def test_a_longer_catalogue_is_searched_when_given() -> None:
    rows = (*CATALOGUE_V1, metric_row("EXEC.QUEUE_MS"))
    assert in_catalogue("EXEC.QUEUE_MS", rows)
    assert not in_catalogue("EXEC.QUEUE_MS")


@pytest.mark.parametrize("text", ["sys.cpu", "SYS.CPU_PCT{Service}", "SYS.CPU_PCT{}", "SYS"])
def test_a_malformed_row_is_refused(text: str) -> None:
    with pytest.raises(ValueError, match="catalogue row"):
        metric_row(text)


def test_a_row_checks_its_parts() -> None:
    with pytest.raises(ValueError, match="catalogue row"):
        MetricRow("SYS.CPU_PCT", "Service")
    with pytest.raises(ValueError, match="catalogue row"):
        MetricRow("SYS.CPU_PCT{service}", None)
    with pytest.raises(TypeError):
        MetricRow("SYS.CPU_PCT", 3)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        metric_row(3)  # type: ignore[arg-type]
