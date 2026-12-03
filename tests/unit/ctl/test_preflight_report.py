"""The report model and the builders: what a report must say and what it must never claim.

The model refuses a verdict without a reason, a report without a check and duplicate ids. The
builders list what the run could not establish, and the probe answers say only what was observed.
"""

from collections.abc import Mapping

import pytest
from pydantic import ValidationError

from tests.unit.ctl.leak_support import STEP_1B_NS
from tests.unit.ctl.support import clean_facts, read_failure, sqlite_record
from tests.unit.exchange_core.support import make_position, restrictions_fields
from trader.admin.ctl.exit_codes import EXIT_CHECK_FAILED, EXIT_UNVERIFIED, exit_code_for
from trader.store.grade import SqliteGrade
from trader.sys.preflight import StatusOptions
from trader.sys.preflight.facts import REFUSAL_HINTS, PublicFacts, ReadFailure
from trader.sys.preflight.model import (
    PASSING_STATUSES,
    CheckResult,
    CheckStatus,
    NotVerified,
    PreflightReport,
    ProbeResult,
)
from trader.sys.preflight.report import (
    PROBE_ED25519,
    PROBE_PERMISSIONS,
    PROBE_STREAM,
    evaluate_exchange_status,
    evaluate_public_probe,
    not_verified_items,
    probe_answers,
    public_not_verified_items,
)
from trader_domain.exchange_models import ApiRestrictions
from trader_domain.key_model import ExchangeKeyModel
from trader_domain.outcomes import classify_read_outcome

NOW_NS = STEP_1B_NS
UNREAD = "AUTH_OR_CLOCK (code:-2015), HTTP 401, code -2015"


def _check(check_id: str, status: CheckStatus, detail: str = "") -> CheckResult:
    return CheckResult(
        check_id=check_id,
        title="t",
        status=status,
        observed="o",
        required="r",
        detail=detail,
    )


def _report(*checks: CheckResult) -> PreflightReport:
    return PreflightReport(subject="s", created_utc_ns=NOW_NS, checks=checks)


# --- the model -----------------------------------------------------------------------------------


@pytest.mark.parametrize("status", [CheckStatus.WARN, CheckStatus.FAIL, CheckStatus.UNKNOWN])
def test_a_verdict_other_than_pass_must_carry_a_reason(status: CheckStatus) -> None:
    with pytest.raises(ValidationError):
        _check("X.one", status, detail="")
    with pytest.raises(ValidationError):
        _check("X.one", status, detail="   ")
    assert _check("X.one", status, detail="because").detail == "because"


def test_a_pass_needs_no_reason() -> None:
    assert _check("X.one", CheckStatus.PASS).status is CheckStatus.PASS


def test_a_report_without_a_check_is_refused() -> None:
    with pytest.raises(ValidationError):
        PreflightReport(subject="s", created_utc_ns=NOW_NS, checks=())


def test_duplicate_ids_are_refused() -> None:
    with pytest.raises(ValidationError, match="duplicate check id"):
        _report(_check("X.one", CheckStatus.PASS), _check("X.one", CheckStatus.PASS))
    note = NotVerified(item_id="NV-1", statement="s", reason="r", to_close="c")
    with pytest.raises(ValidationError, match="duplicate not-verified item id"):
        PreflightReport(
            subject="s",
            created_utc_ns=NOW_NS,
            checks=(_check("X.one", CheckStatus.PASS),),
            not_verified=(note, note),
        )


def test_a_check_id_must_look_like_an_identifier() -> None:
    with pytest.raises(ValidationError):
        _check("bad id", CheckStatus.PASS)


def test_only_pass_and_warn_count_as_passed() -> None:
    assert {CheckStatus.PASS, CheckStatus.WARN} == PASSING_STATUSES
    assert _report(_check("A.1", CheckStatus.PASS), _check("A.2", CheckStatus.WARN, "w")).passed
    assert not _report(_check("A.1", CheckStatus.PASS), _check("A.2", CheckStatus.FAIL, "f")).passed
    assert not _report(
        _check("A.1", CheckStatus.PASS), _check("A.2", CheckStatus.UNKNOWN, "u")
    ).passed


def test_counts_have_all_four_keys_and_the_lists_follow_report_order() -> None:
    report = _report(
        _check("A.1", CheckStatus.PASS),
        _check("A.2", CheckStatus.FAIL, "f"),
        _check("A.3", CheckStatus.UNKNOWN, "u"),
        _check("A.4", CheckStatus.FAIL, "f"),
    )
    assert dict(report.counts()) == {
        CheckStatus.PASS: 1,
        CheckStatus.WARN: 0,
        CheckStatus.FAIL: 2,
        CheckStatus.UNKNOWN: 1,
    }
    assert [c.check_id for c in report.failed] == ["A.2", "A.4"]
    assert [c.check_id for c in report.unknown] == ["A.3"]


def test_a_report_cannot_be_changed_after_it_is_built() -> None:
    report = _report(_check("A.1", CheckStatus.PASS))
    with pytest.raises(ValidationError):
        report.subject = "other"  # type: ignore[misc]


# --- the exchange status report ------------------------------------------------------------------


def _status(
    facts_overrides: Mapping[str, object],
    options: StatusOptions | None = None,
    key_model: ExchangeKeyModel = ExchangeKeyModel.SEPARATE_READ_TRADE,
) -> PreflightReport:
    facts = clean_facts(**facts_overrides)
    return evaluate_exchange_status(
        facts, options or StatusOptions(), sqlite_record(), None, NOW_NS, key_model
    )


GAPS: set[str] = set()
"""Mandatory BX-DC-13 checks that Phase 2 has no read for (F2): none is left. The COIN-M side was
one until its read existed (``BX-DC-13.coinm_flat``, see test_coin_m_check.py)."""
CAP = "BX-DC-13.leverage_cap"


def test_a_clean_account_still_cannot_pass_because_of_the_unreadable_checks() -> None:
    report = _status({}, StatusOptions(symbols=("BTCUSDT", "ETHUSDT")))
    assert {c.check_id for c in report.unknown} == GAPS | {CAP}
    assert not report.failed
    assert dict(report.counts())[CheckStatus.PASS] == len(report.checks) - len(GAPS | {CAP})
    assert not report.passed
    assert exit_code_for(report) == EXIT_UNVERIFIED


def test_the_report_has_the_checks_of_bx_dc_13_and_14_and_the_sqlite_grade() -> None:
    ids = [c.check_id for c in _status({}, StatusOptions(symbols=("BTCUSDT",))).checks]
    assert ids == [
        "DP-HC05",
        "BX-DC-13.position_mode",
        "BX-DC-13.asset_mode",
        "BX-DC-13.can_trade",
        "BX-DC-13.api_trading_status",
        "BX-DC-13.margin_type",
        "BX-DC-13.leverage_cap",
        "RK-07.auto_add_margin",
        "BX-DC-13.foreign_state",
        "BX-DC-13.coinm_flat",
        "BX-DC-14.no_withdrawal_or_transfer",
        "BX-DC-14.trading_scope",
        "BX-DC-14.futures_permission",
        "BX-DC-14.other_trading_permissions",
        "BX-FLT-01.listing_live",
        "DP-HC01",
    ]


def test_the_leverage_check_is_always_there_unknown_without_a_cap_and_judged_with_one() -> None:
    without = _status({})
    with_cap = _status({}, StatusOptions(max_leverage=5))
    assert [c.check_id for c in without.checks] == [c.check_id for c in with_cap.checks]
    assert CAP in {c.check_id for c in without.unknown}
    assert CAP not in {c.check_id for c in with_cap.unknown}
    assert {c.check_id for c in with_cap.with_status(CheckStatus.PASS)} >= {CAP}


def test_one_failure_fails_the_report_and_one_unknown_blocks_it() -> None:
    failed = _status({"positions": (make_position(symbol="BTCUSDT"),)})
    assert not failed.passed
    assert [c.check_id for c in failed.failed] == ["BX-DC-13.foreign_state"]
    unread = _status(
        {"restrictions": None, "failures": {"api_permissions": read_failure("api_permissions")}}
    )
    assert not unread.passed
    assert not unread.failed
    assert {c.check_id for c in unread.unknown} == GAPS | {
        CAP,
        "BX-DC-14.no_withdrawal_or_transfer",
        "BX-DC-14.trading_scope",
        "BX-DC-14.futures_permission",
        "BX-DC-14.other_trading_permissions",
    }


def test_a_blocker_grade_fails_and_a_warn_grade_adds_no_failure() -> None:
    facts = clean_facts()
    blocked = evaluate_exchange_status(
        facts,
        StatusOptions(),
        sqlite_record(SqliteGrade.BLOCKER),
        None,
        NOW_NS,
        ExchangeKeyModel.SEPARATE_READ_TRADE,
    )
    assert [c.check_id for c in blocked.failed] == ["DP-HC01"]
    warned = evaluate_exchange_status(
        facts,
        StatusOptions(symbols=("BTCUSDT",)),
        sqlite_record(SqliteGrade.WARN),
        None,
        NOW_NS,
        ExchangeKeyModel.SEPARATE_READ_TRADE,
    )
    assert not warned.failed
    assert [c.check_id for c in warned.with_status(CheckStatus.WARN)] == ["DP-HC01"]


def test_a_read_key_with_futures_on_fails_the_report() -> None:
    """SAFE-05, F4: not a WARN that passes."""
    report = _status({"restrictions": ApiRestrictions(**restrictions_fields(enable_futures=True))})
    assert [c.check_id for c in report.failed] == ["BX-DC-14.futures_permission"]
    assert not report.with_status(CheckStatus.WARN)
    assert exit_code_for(report) == EXIT_CHECK_FAILED


# --- what the run does not establish -------------------------------------------------------------


def test_the_notes_are_always_listed_with_a_way_to_close_them() -> None:
    items = not_verified_items()
    ids = {item.item_id for item in items}
    assert ids == {"NV-FLAG-MEANING", "NV-STORE-HANDLES", "NV-CLOCK-THRESHOLDS"}
    assert all(item.to_close.strip() and item.reason.strip() for item in items)


def test_no_mandatory_item_of_bx_dc_13_is_only_a_note() -> None:
    """F2: a note does not change the verdict, so a required check must never be one."""
    report = _status({}, StatusOptions(symbols=("BTCUSDT", "ETHUSDT")))
    note_ids = " ".join(item.item_id for item in report.not_verified)
    for needle in ("COINM", "TRADING-STATUS", "LEVERAGE"):
        assert needle not in note_ids
    required = {"BX-DC-13.coinm_flat", "BX-DC-13.api_trading_status", "BX-DC-13.leverage_cap"}
    assert required <= {c.check_id for c in report.checks}


def test_a_status_report_lists_its_notes_and_cannot_pass_with_a_mandatory_check_unread() -> None:
    report = _status({}, StatusOptions(symbols=("BTCUSDT",)))
    assert not report.passed
    assert report.not_verified


def test_the_public_report_says_it_proves_nothing_about_the_key_or_the_account() -> None:
    ids = {item.item_id for item in public_not_verified_items()}
    assert ids == {"NV-PING-KEY", "NV-PING-ACCOUNT"}


def test_the_public_report_sends_the_user_to_the_safebox_not_a_retired_command() -> None:
    # P6R-08: Core holds no key and ``exchange status`` is retired (review finding 3).
    for item in public_not_verified_items():
        assert "SafeBox" in item.to_close
        assert "exchange status" not in item.to_close
        assert "stored API key" not in item.to_close


# --- probe answers -------------------------------------------------------------------------------


def _probe(facts_overrides: Mapping[str, object]) -> dict[str, tuple[ProbeResult, str]]:
    answers = probe_answers(clean_facts(**facts_overrides))
    return {a.probe_id: (a.result, a.detail) for a in answers}


def test_a_signed_read_that_succeeded_answers_probe_14_and_leaves_the_listenkey_half_open() -> None:
    result, detail = _probe({})[PROBE_ED25519]
    assert result is ProbeResult.ANSWERED
    assert "ACCEPTED" in detail
    assert "listenKey half was NOT RUN" in detail


def test_a_refused_signed_read_is_recorded_as_not_accepted_with_the_failure() -> None:
    outcome = classify_read_outcome(http_status=401, exchange_code=-2015)
    refused = read_failure("account_config", UNREAD)
    refused = type(refused)(
        operation="account_config", attempted=True, summary=UNREAD, outcome=outcome
    )
    facts: dict[str, object] = {
        "account_config": None,
        "balances": None,
        "account": None,
        "positions": None,
        "working_orders": None,
        "trading_status": None,
        "failures": {"account_config": refused},
    }
    result, detail = _probe(facts)[PROBE_ED25519]
    assert result is ProbeResult.NOT_ACCEPTED
    assert UNREAD in detail


def test_a_trading_status_answer_alone_answers_probe_14_it_is_a_signed_futures_read() -> None:
    facts: dict[str, object] = {
        "account_config": None,
        "balances": None,
        "account": None,
        "positions": None,
        "working_orders": None,
    }
    assert _probe(facts)[PROBE_ED25519][0] is ProbeResult.ANSWERED
    assert _probe({**facts, "trading_status": None})[PROBE_ED25519][0] is ProbeResult.NOT_RUN


def test_a_refused_trading_status_is_a_refused_signed_read_for_probe_14() -> None:
    outcome = classify_read_outcome(http_status=401, exchange_code=-2015)
    refused = ReadFailure(
        operation="api_trading_status", attempted=True, summary=UNREAD, outcome=outcome
    )
    facts: dict[str, object] = {
        "account_config": None,
        "balances": None,
        "account": None,
        "positions": None,
        "working_orders": None,
        "trading_status": None,
        "failures": {"api_trading_status": refused},
    }
    result, detail = _probe(facts)[PROBE_ED25519]
    assert result is ProbeResult.NOT_ACCEPTED
    assert UNREAD in detail


def test_with_no_signed_answer_at_all_probe_14_is_not_run() -> None:
    facts: dict[str, object] = {
        "account_config": None,
        "balances": None,
        "account": None,
        "positions": None,
        "working_orders": None,
        "trading_status": None,
        "failures": {},
    }
    result, _ = _probe(facts)[PROBE_ED25519]
    assert result is ProbeResult.NOT_RUN


ED25519_QUESTION = "Does fapi REST accept Ed25519 signatures? Can this API key create a listenKey?"
"""The question of BX-PROBE-14, typed in. With one key that reads and trades, the key is not a
"read key" any more, so the question does not call it one (decision G7 of 2026-10-10)."""


def test_probe_14_asks_one_question_in_each_of_its_three_answers() -> None:
    no_signed_read: dict[str, object] = {
        "account_config": None,
        "balances": None,
        "account": None,
        "positions": None,
        "working_orders": None,
        "trading_status": None,
    }
    refusal = ReadFailure(
        operation="account_config",
        attempted=True,
        summary=UNREAD,
        outcome=classify_read_outcome(http_status=401, exchange_code=-2015),
    )
    states = {
        ProbeResult.ANSWERED: {},
        ProbeResult.NOT_ACCEPTED: {**no_signed_read, "failures": {"account_config": refusal}},
        ProbeResult.NOT_RUN: {**no_signed_read, "failures": {}},
    }
    for expected, facts in states.items():
        answers = {a.probe_id: a for a in probe_answers(clean_facts(**facts))}
        answer = answers[PROBE_ED25519]
        assert answer.result is expected
        assert answer.question == ED25519_QUESTION, expected
        assert "read key" not in answer.question


def test_probe_15_is_answered_only_when_the_restrictions_were_read() -> None:
    assert _probe({})[PROBE_PERMISSIONS][0] is ProbeResult.ANSWERED
    unread = _probe(
        {
            "restrictions": None,
            "failures": {"api_permissions": read_failure("api_permissions", UNREAD)},
        }
    )
    assert unread[PROBE_PERMISSIONS][0] is ProbeResult.NOT_ACCEPTED
    never_asked = _probe({"restrictions": None, "failures": {}})
    assert never_asked[PROBE_PERMISSIONS][0] is ProbeResult.NOT_RUN


def test_the_stream_probe_is_never_run_in_phase_2() -> None:
    result, detail = _probe({})[PROBE_STREAM]
    assert result is ProbeResult.NOT_RUN
    assert "No listenKey" in detail


# --- the public report ---------------------------------------------------------------------------


def test_the_public_report_passes_with_a_good_answer_and_is_unknown_without_one() -> None:
    from tests.unit.ctl.support import ok_offset  # noqa: PLC0415
    from tests.unit.exchange_core.support import (  # noqa: PLC0415
        AS_OF_NS,
        make_book,
        make_instrument,
    )
    from trader_domain.exchange_models import ExchangeInfo  # noqa: PLC0415

    info = ExchangeInfo(symbols=(make_instrument(),), as_of_utc_ns=AS_OF_NS)
    good = evaluate_public_probe(
        PublicFacts(1, ok_offset(), info, book_tickers=make_book("BTCUSDT")), NOW_NS
    )
    assert good.passed
    assert good.not_verified
    no_book = evaluate_public_probe(PublicFacts(1, ok_offset(), info), NOW_NS)
    assert not no_book.passed  # the listing is not confirmed without the live read: UNKNOWN
    assert [c.check_id for c in no_book.unknown] == ["PING.exchange_info"]
    nothing = evaluate_public_probe(
        PublicFacts(None, None, None, {"server_time": read_failure("server_time", UNREAD)}),
        NOW_NS,
    )
    assert not nothing.passed
    assert {c.status for c in nothing.checks} == {CheckStatus.UNKNOWN}


def test_restrictions_model_keeps_none_distinct_from_false() -> None:
    saying_nothing = ApiRestrictions()
    assert not saying_nothing.withdrawal_disabled
    assert ApiRestrictions(**restrictions_fields()).withdrawal_disabled


# --- what the refusal codes usually mean ---------------------------------------------------------


def _refused_facts(code: int | None, http_status: int = 401) -> dict[str, object]:
    outcome = classify_read_outcome(http_status=http_status, exchange_code=code)
    failure = ReadFailure(
        operation="account_config", attempted=True, summary="refused", outcome=outcome
    )
    return {
        "account_config": None,
        "balances": None,
        "account": None,
        "positions": None,
        "working_orders": None,
        "trading_status": None,
        "failures": {"account_config": failure},
    }


@pytest.mark.parametrize("code", sorted(REFUSAL_HINTS))
def test_every_documented_refusal_code_gets_its_hint(code: int) -> None:
    detail = _probe(_refused_facts(code))[PROBE_ED25519][1]
    assert f"Usually: {REFUSAL_HINTS[code]}." in detail


def test_the_hints_are_the_documented_key_and_signature_codes_of_bx_sec_07() -> None:
    assert set(REFUSAL_HINTS) == {-1002, -1021, -1022, -2014, -2015, -4056, -4057}


def test_an_unlisted_refusal_code_gets_no_hint_and_a_missing_code_neither() -> None:
    unlisted = _probe(_refused_facts(-1002 - 5000))[PROBE_ED25519]
    assert "Usually" not in unlisted[1]
    assert unlisted[0] is not ProbeResult.ANSWERED
