"""The shared pieces of the checks (Phase 3, task T15): how findings become one verdict.

The rule under test: the worst finding decides, in the order FAIL, UNKNOWN, WARN, PASS, and UNKNOWN
is never PASS (an unproven fact outranks a warning; a check that looked at nothing proves nothing).
"""

from itertools import permutations
from typing import Final

import pytest

from trader.sys.marketcheck.common import (
    ELLIPSIS,
    NO_REASON_TEXT,
    Finding,
    ascii_text,
    check_status_of,
    clip,
    conclude,
    counts_text,
    fail,
    finding_of_input,
    input_of,
    name_list,
    passed,
    plural,
    seconds_text,
    unknown,
    warn,
    worst,
)
from trader.sys.preflight.model import MAX_TEXT_CHARS, CheckStatus
from trader_domain.market_quality import (
    DataState,
    InputKind,
    InputVerdict,
    Reason,
    VerdictStatus,
    status_of,
)

PASS: Final = CheckStatus.PASS
WARN: Final = CheckStatus.WARN
FAIL: Final = CheckStatus.FAIL
UNKNOWN: Final = CheckStatus.UNKNOWN


def make(check_status: CheckStatus, text: str = "") -> Finding:
    return Finding(check_status, text)


# --- worst and the verdict mapping ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("statuses", "expected"),
    [
        ((), PASS),
        ((PASS,), PASS),
        ((PASS, PASS), PASS),
        ((WARN, PASS), WARN),
        ((UNKNOWN, PASS), UNKNOWN),
        ((UNKNOWN, WARN), UNKNOWN),
        ((FAIL, UNKNOWN), FAIL),
        ((FAIL, WARN, PASS), FAIL),
        ((UNKNOWN, WARN, PASS, UNKNOWN), UNKNOWN),
    ],
)
def test_the_worst_status_decides_whatever_the_order(
    statuses: tuple[CheckStatus, ...], expected: CheckStatus
) -> None:
    for order in set(permutations(statuses)):
        assert worst(order) is expected


def test_unknown_is_never_pass_in_the_mapping_of_verdict_statuses() -> None:
    assert check_status_of(VerdictStatus.UNKNOWN) is UNKNOWN
    assert {check_status_of(status).value for status in VerdictStatus} == {
        status.value for status in VerdictStatus
    }


def test_only_fresh_and_quiet_states_map_to_a_passing_check_status() -> None:
    passing = {state for state in DataState if check_status_of(status_of(state)) is PASS}
    assert passing == {DataState.FRESH, DataState.QUIET}
    assert check_status_of(status_of(DataState.UNKNOWN)) is UNKNOWN
    assert check_status_of(status_of(DataState.LAGGING)) is WARN
    for state in (DataState.STALE, DataState.GAP, DataState.DESYNC, DataState.CROSSED):
        assert check_status_of(status_of(state)) is FAIL


# --- conclude -------------------------------------------------------------------------------------


def concluded(findings: list[Finding], check_id: str = "MD.test") -> object:
    return conclude(
        check_id=check_id,
        title="A test check",
        required="something",
        observed="something seen",
        findings=findings,
    )


def test_a_check_with_only_passing_findings_passes_and_keeps_their_notes() -> None:
    result = conclude(
        check_id="MD.test",
        title="t",
        required="r",
        observed="o",
        findings=[passed(), passed("note one."), passed("note two.")],
    )
    assert result.status is PASS
    assert result.detail == "note one. note two."


def test_the_sentences_of_the_findings_that_are_not_pass_come_first() -> None:
    result = conclude(
        check_id="MD.test",
        title="t",
        required="r",
        observed="o",
        findings=[passed("a note."), warn("careful."), fail("broken."), unknown("not proven.")],
    )
    assert result.status is FAIL
    assert result.detail == "careful. broken. not proven. a note."


def test_a_check_that_looked_at_nothing_is_unknown_never_pass() -> None:
    result = conclude(check_id="MD.test", title="t", required="r", observed="o", findings=[])
    assert result.status is UNKNOWN
    assert "nothing is proven" in result.detail


@pytest.mark.parametrize("status", [WARN, UNKNOWN, FAIL])
def test_a_finding_that_is_not_pass_and_says_nothing_gets_a_fail_closed_sentence(
    status: CheckStatus,
) -> None:
    result = conclude(
        check_id="MD.test",
        title="t",
        required="r",
        observed="o",
        findings=[make(status), passed("kept.")],
    )
    assert result.status is status
    assert result.detail == f"{NO_REASON_TEXT} kept."


def test_a_text_longer_than_the_model_allows_is_cut_with_an_ellipsis() -> None:
    result = conclude(
        check_id="MD.test",
        title="t",
        required="r",
        observed="o" * 2_000,
        findings=[fail("x" * 2_000)],
    )
    assert len(result.observed) == MAX_TEXT_CHARS
    assert result.observed.endswith(ELLIPSIS)
    assert len(result.detail) == MAX_TEXT_CHARS


def test_the_text_of_a_check_is_ascii_even_for_a_chinese_symbol() -> None:
    result = conclude(
        check_id="MD.test",
        title="t",
        required="r",
        observed="币安人生USDT",
        findings=[fail("symbol 币安人生USDT broke.")],
    )
    assert result.observed.isascii()
    assert result.detail.isascii()
    assert "\\u5e01" in result.observed


def test_a_check_id_that_the_model_refuses_is_refused_loudly() -> None:
    with pytest.raises(ValueError, match="check_id"):
        conclude(check_id="MD.币安", title="t", required="r", observed="o", findings=[passed()])
    with pytest.raises(ValueError, match="check_id"):
        conclude(check_id="a", title="t", required="r", observed="o", findings=[passed()])


# --- texts ----------------------------------------------------------------------------------------


def test_ascii_text_escapes_what_a_console_cannot_show_and_hides_control_characters() -> None:
    assert ascii_text("BTCUSDT") == "BTCUSDT"
    assert ascii_text("币") == "\\u5e01"
    assert ascii_text("a\x00b\nc") == "a?b?c"


def test_clip_cuts_at_the_limit_and_not_before() -> None:
    assert clip("x" * 600) == "x" * 600
    cut = clip("x" * 601)
    assert len(cut) == 600
    assert cut.endswith(ELLIPSIS)
    assert clip("abcdef", 6) == "abcdef"
    assert clip("abcdefg", 6) == "abc..."


def test_name_list_shows_at_most_five_names_and_counts_the_rest() -> None:
    assert name_list([]) == "none"
    assert name_list(["A"]) == "A"
    assert name_list(["A", "B", "C", "D", "E"]) == "A, B, C, D, E"
    assert name_list(["A", "B", "C", "D", "E", "F"]) == "A, B, C, D, E and 1 more"
    assert name_list(list("ABCDEFGH"), limit=2) == "A, B and 6 more"
    assert name_list(["币安"]) == "\\u5e01\\u5b89"


def test_counts_text_leaves_zero_counts_out_unless_asked() -> None:
    assert counts_text({"FRESH": 3, "STALE": 0, "GAP": 1}) == "FRESH 3, GAP 1"
    assert counts_text({"FRESH": 0}) == "none"
    assert counts_text({"FRESH": 0}, skip_zero=False) == "FRESH 0"


@pytest.mark.parametrize(
    ("milliseconds", "text"),
    [
        (None, "not seen"),
        (0, "0.0 s"),
        (99, "0.0 s"),
        (100, "0.1 s"),
        (1_999, "1.9 s"),
        (61_000, "61.0 s"),
        (-5, "0.0 s"),
    ],
)
def test_seconds_text_rounds_down_to_a_tenth(milliseconds: int | None, text: str) -> None:
    assert seconds_text(milliseconds) == text


def test_plural_adds_the_s_after_one() -> None:
    assert plural(1, "symbol") == "1 symbol"
    assert plural(0, "symbol") == "0 symbols"
    assert plural(2, "symbol") == "2 symbols"


# --- verdicts of the hub --------------------------------------------------------------------------


def verdict_of(
    state: DataState, reasons: tuple[Reason, ...], evidence: tuple[tuple[str, int], ...]
) -> InputVerdict:
    return InputVerdict(
        kind=InputKind.LATENCY,
        state=state,
        status=status_of(state),
        reasons=reasons,
        evidence=evidence,
    )


def test_a_passing_input_verdict_is_a_finding_without_a_sentence() -> None:
    finding = finding_of_input(verdict_of(DataState.FRESH, (), ()), "the lag")
    assert finding == Finding(PASS, "")


def test_a_failing_input_verdict_says_what_it_is_the_rules_and_the_numbers() -> None:
    finding = finding_of_input(
        verdict_of(
            DataState.STALE,
            (Reason.LAG_ABOVE_MAX, Reason.LAG_EXCESS_FAIL),
            (("samples", 300), ("lag_p95_ms", 3_400)),
        ),
        "the stream lag",
    )
    assert finding.status is FAIL
    assert finding.text == (
        "the stream lag is STALE: MD-05.LAG_ABOVE_MAX, MD-06.LAG_EXCESS_FAIL "
        "(samples=300, lag_p95_ms=3400)."
    )


def test_an_unknown_input_verdict_is_an_unknown_finding() -> None:
    finding = finding_of_input(
        verdict_of(DataState.UNKNOWN, (Reason.CLOCK_UNUSABLE,), ()), "the stream lag"
    )
    assert finding.status is UNKNOWN
    assert finding.text == "the stream lag is UNKNOWN: MD-05.CLOCK_UNUSABLE."


def test_input_of_finds_a_kind_or_nothing() -> None:
    latency = verdict_of(DataState.FRESH, (), ())
    assert input_of([latency], InputKind.LATENCY) is latency
    assert input_of([latency], InputKind.MARK) is None
    assert input_of([], InputKind.LATENCY) is None
