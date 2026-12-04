"""BT22b: the producers of the Phase 13 exit facts.

Every check runs its subject on a concrete input and compares the actual output with a literal
typed in from the plan (BT22: zero non-GET over a paper, shadow and calibration session;
C15: the soak is void; BT18: UNCALIBRATED is a
label). The real venue table (``trader.adapters.binance.trade_endpoints.WRITE_TABLE``), the real
READ table and the real key registry feed them.

The mutation tests at the end recompile ONE real function of the module from its source text with
one textual change (tests/hardening/h2/mutants.py: a missing or ambiguous anchor is
``MutantNotAppliedError``, never a pass) and install it for that test only. Each named check first
passes on the real product, then must fail with an AssertionError on the mutant.
"""

from collections.abc import Callable
from dataclasses import replace
from functools import partial
from typing import Any, Final

import pytest

import trader_domain.phase13_exit_facts as facts_module
from tests.hardening.h2.mutants import MutantNotAppliedError, assert_bites, install, mutant
from trader.adapters.binance.endpoints import READ_ENDPOINTS
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.config.keys import REGISTERED_KEYS
from trader_domain.contract_family import ContractVenue
from trader_domain.fill_calibration import CalibrationLabel
from trader_domain.phase13_exit import ExitKey, ExitReason, Phase13ExitFacts, evaluate_exit
from trader_domain.phase13_exit_facts import (
    OriginCounts,
    OriginCoverage,
    RequestAudit,
    RequestOrigin,
    SpyRequest,
)
from trader_domain.venue_write_binding import WriteOperation, WriteRow

PAPER: Final = RequestOrigin.PAPER
SHADOW: Final = RequestOrigin.SHADOW
CALIBRATION: Final = RequestOrigin.CALIBRATION
LIVE: Final = CalibrationLabel.CALIBRATED_LIVE
PRELIVE: Final = CalibrationLabel.CALIBRATED_PRELIVE
UNCALIBRATED: Final = CalibrationLabel.UNCALIBRATED

_NOTHING_MEASURED: Final = Phase13ExitFacts(*([None] * 9))


def _req(
    origin: RequestOrigin, method: str, path: str, *, policy_allowed: bool | None = None
) -> SpyRequest:
    return SpyRequest(origin=origin, method=method, path=path, policy_allowed=policy_allowed)


def _healthy[T](call: Callable[[], T]) -> T:
    """Run the product on a healthy input: a refusal there is a wrong answer, a failed check."""
    try:
        return call()
    except (TypeError, ValueError) as error:
        raise AssertionError(f"a healthy input was refused: {error}") from error


def _refused(call: Callable[[], object], error: type[Exception], text: str) -> bool:
    try:
        call()
    except error as caught:
        return text in str(caught)
    return False


def _audit(*requests: SpyRequest) -> RequestAudit:
    return _healthy(lambda: facts_module.audit_requests(requests, WRITE_TABLE))


def _counts(audit: RequestAudit, origin: RequestOrigin) -> tuple[int, int, int]:
    counts = audit.for_origin(origin)
    return counts.requests, counts.non_get, counts.order_creating


def _read_session() -> list[SpyRequest]:
    """Explicit unit policy observations for a declared clean three-origin session.

    These True values are input DATA for the counter, not a native allow-list policy,
    a fallback for missing verdicts or a claim that a real source permitted these requests.
    """
    return [
        _req(origin, "GET", endpoint.path, policy_allowed=True)
        for origin in RequestOrigin
        for endpoint in READ_ENDPOINTS.values()
    ]


def _key_names() -> list[str]:
    return [key.name for key in REGISTERED_KEYS]


def _sources(**changes: object) -> dict[str, Any]:
    return {
        "audit": facts_module.audit_requests(_read_session(), WRITE_TABLE),
        "twin_collisions": 0,
        "labels": [UNCALIBRATED, PRELIVE, LIVE],
        "setting_keys": _key_names(),
        "paper_to_account_paths": 0,
        "gap_replay_goldens_green": True,
        **changes,
    }


def _assemble(**changes: object) -> Phase13ExitFacts:
    return facts_module.assemble_exit_facts(**_sources(**changes))


def _statuses(facts: Phase13ExitFacts) -> dict[str, str]:
    return {item.key.value: item.status.value for item in evaluate_exit(facts).items}


def _not_passing(facts: Phase13ExitFacts) -> dict[str, str]:
    return {key: status for key, status in _statuses(facts).items() if status != "PASS"}


def _nothing_measured() -> Phase13ExitFacts:
    return facts_module.assemble_exit_facts(
        audit=None,
        twin_collisions=None,
        labels=None,
        setting_keys=None,
        paper_to_account_paths=None,
        gap_replay_goldens_green=None,
    )


# --- checks (each runs the product on a concrete input; reused by the mutation tests) -----------


def check_test_order_endpoints_are_creating() -> None:
    """The venue's test order endpoints lie under the order path: order-creating by the table."""
    audit = _audit(
        _req(SHADOW, "POST", "/fapi/v1/order/test"),
        _req(SHADOW, "POST", "/dapi/v1/order/test"),
    )
    assert _counts(audit, SHADOW) == (2, 2, 2)


def check_get_is_a_read_and_leverage_is_not_creating() -> None:
    audit = _audit(
        _req(SHADOW, "GET", "/fapi/v1/order"),
        _req(SHADOW, "POST", "/fapi/v1/leverage"),
    )
    assert _counts(audit, SHADOW) == (2, 1, 0)


def check_order_path_boundary_is_a_segment() -> None:
    """A path that only starts with the order path's letters is not under it."""
    audit = _audit(_req(SHADOW, "POST", "/fapi/v1/orderAmendment"))
    assert _counts(audit, SHADOW) == (1, 1, 0)


def check_path_case_is_folded() -> None:
    audit = _audit(
        _req(SHADOW, "POST", "/FAPI/V1/ORDER/TEST"),
        _req(SHADOW, "PUT", "/Dapi/v1/AlgoOrder"),
    )
    assert _counts(audit, SHADOW) == (2, 2, 2)


def check_method_case_is_exact() -> None:
    """HTTP methods are case-sensitive: a lower or mixed case GET is refused, never folded."""
    for method in ("get", "Get", "gET"):
        assert _refused(partial(_req, PAPER, method, "/fapi/v1/time"), ValueError, "method")


def check_calibration_counts_toward_paper_non_get() -> None:
    # Every origin observed (the read session), so only the CALIBRATION write is not passing.
    audit = _audit(*_read_session(), _req(CALIBRATION, "POST", "/fapi/v1/leverage"))
    facts = _healthy(lambda: _assemble(audit=audit))
    assert facts.paper_non_get_requests == 1
    assert facts.shadow_order_creating_requests == 0
    assert _not_passing(facts) == {"paper_non_get_requests": "FAIL"}


def check_every_origin_counts_toward_paper_non_get() -> None:
    audit = _audit(
        _req(PAPER, "POST", "/fapi/v1/leverage"),
        _req(SHADOW, "POST", "/dapi/v1/marginType"),
        _req(CALIBRATION, "PUT", "/fapi/v1/marginType"),
        _req(PAPER, "GET", "/fapi/v1/time"),
    )
    facts = _healthy(lambda: _assemble(audit=audit))
    assert facts.paper_non_get_requests == 3
    assert facts.shadow_order_creating_requests == 0


_NON_GET: Final = "paper_non_get_requests"
_SHADOW_CREATING: Final = "shadow_order_creating_requests"
_SHADOW_POLICY: Final = "shadow_non_allowlisted_requests"


def _request_pair(facts: Phase13ExitFacts) -> tuple[int | None, int | None]:
    return facts.paper_non_get_requests, facts.shadow_order_creating_requests


def check_an_empty_session_is_unknown() -> None:
    """A session that recorded nothing is no evidence of zero writes: UNKNOWN, never a PASS."""
    facts = _healthy(partial(_assemble, audit=_audit()))
    assert _request_pair(facts) == (None, None)
    assert _not_passing(facts) == {
        _NON_GET: "UNKNOWN",
        _SHADOW_CREATING: "UNKNOWN",
        _SHADOW_POLICY: "UNKNOWN",
    }
    verdict = evaluate_exit(facts)
    assert verdict.overall.value == "UNKNOWN"
    reasons = [
        item.reason
        for item in verdict.items
        if item.key.value in {_NON_GET, _SHADOW_CREATING, _SHADOW_POLICY}
    ]
    assert reasons == [ExitReason.NOT_MEASURED, ExitReason.NOT_MEASURED, ExitReason.NOT_MEASURED]


def check_an_unobserved_origin_makes_its_request_keys_unknown() -> None:
    """An origin that recorded no request was not observed (plan BT22: the session is paper,
    shadow AND calibration), so its zero never passes; SHADOW unobserved also leaves its own
    order-creating fact unknown."""
    expected = {
        PAPER: ((None, 0), {_NON_GET: "UNKNOWN"}),
        SHADOW: (
            (None, None),
            {_NON_GET: "UNKNOWN", _SHADOW_CREATING: "UNKNOWN", _SHADOW_POLICY: "UNKNOWN"},
        ),
        CALIBRATION: ((None, 0), {_NON_GET: "UNKNOWN"}),
    }
    for missing, (request_facts, not_passing) in expected.items():
        session = [request for request in _read_session() if request.origin is not missing]
        audit = _audit(*session)
        assert _counts(audit, missing) == (0, 0, 0)
        facts = _healthy(partial(_assemble, audit=audit))
        assert _request_pair(facts) == request_facts
        assert _not_passing(facts) == not_passing
        assert evaluate_exit(facts).overall.value == "UNKNOWN"


def check_an_observed_non_get_fails_beside_an_unobserved_origin() -> None:
    """A recorded write stays a measured FAIL: an origin that recorded nothing cannot undo it."""
    audit = _audit(
        _req(PAPER, "POST", "/fapi/v1/leverage"),
        _req(CALIBRATION, "GET", "/fapi/v1/time"),
    )
    assert _counts(audit, SHADOW) == (0, 0, 0)
    facts = _healthy(partial(_assemble, audit=audit))
    assert _request_pair(facts) == (1, None)
    assert _not_passing(facts) == {
        _NON_GET: "FAIL",
        _SHADOW_CREATING: "UNKNOWN",
        _SHADOW_POLICY: "UNKNOWN",
    }
    assert evaluate_exit(facts).overall.value == "FAIL"


def check_a_batch_order_write_fails_the_non_get_key() -> None:
    """An incomplete order table cannot hide a write from the independent non-GET count."""
    rows = [row for row in WRITE_TABLE if "batchorders" not in row.path.lower()]
    session = [*_read_session(), _req(SHADOW, "POST", "/fapi/v1/batchOrders", policy_allowed=False)]
    audit = _healthy(lambda: facts_module.audit_requests(session, rows))
    assert _counts(audit, SHADOW) == (len(READ_ENDPOINTS) + 1, 1, 0)
    facts = _healthy(partial(_assemble, audit=audit))
    assert _request_pair(facts) == (1, 0)
    assert _not_passing(facts) == {_NON_GET: "FAIL", _SHADOW_POLICY: "FAIL"}
    assert evaluate_exit(facts).overall.value == "FAIL"


def check_none_sources_stay_unknown() -> None:
    """Nothing measured is UNKNOWN everywhere: never 0, never a vacuous absence of the soak."""
    facts = _healthy(_nothing_measured)
    assert facts == _NOTHING_MEASURED
    verdict = evaluate_exit(facts)
    assert verdict.overall.value == "UNKNOWN"
    assert {item.reason for item in verdict.items} == {ExitReason.NOT_MEASURED}


def check_label_census() -> None:
    labels = [LIVE, None, UNCALIBRATED, None, PRELIVE]
    assert _healthy(lambda: facts_module.label_census(labels)) == (5, 2)
    assert _healthy(lambda: facts_module.label_census([None])) == (1, 1)
    # Every label counts as a label, UNCALIBRATED included (plan BT18).
    assert _healthy(lambda: facts_module.label_census([UNCALIBRATED] * 3)) == (3, 0)
    assert _healthy(lambda: facts_module.label_census([])) == (0, 0)


def check_void_soak() -> None:
    names = _key_names()
    assert _healthy(lambda: facts_module.void_soak_absent(names)) is True
    assert _healthy(lambda: facts_module.void_soak_absent([*names, "paper_soak_days"])) is False
    # Case and the old dotted and phase-exit spellings do not restore the removed gate.
    assert _healthy(lambda: facts_module.void_soak_absent(["paper.Soak_Days", *names])) is False
    assert _healthy(lambda: facts_module.void_soak_absent(["PAPER.SOAK.DAYS"])) is False
    phase_key = "phase.13.exit.paper_soak_days"
    assert _healthy(lambda: facts_module.void_soak_absent([phase_key])) is False
    assert _healthy(lambda: facts_module.void_soak_absent(["risk.presoaked"])) is True


def check_unknown_shadow_policy_cannot_be_zero() -> None:
    audit = _audit(
        _req(PAPER, "GET", "/fapi/v1/time", policy_allowed=True),
        _req(CALIBRATION, "GET", "/fapi/v1/time", policy_allowed=True),
        _req(SHADOW, "GET", "/fapi/v1/time", policy_allowed=True),
        _req(SHADOW, "GET", "/fapi/v1/exchangeInfo"),
    )
    assert audit.for_origin(SHADOW).non_allowlisted is None
    facts = _assemble(audit=audit)
    assert facts.shadow_non_allowlisted_requests is None
    assert _not_passing(facts) == {_SHADOW_POLICY: "UNKNOWN"}


def check_denied_shadow_policy_stays_fail_with_unknown_requests() -> None:
    audit = _audit(
        _req(PAPER, "GET", "/fapi/v1/time", policy_allowed=True),
        _req(CALIBRATION, "GET", "/fapi/v1/time", policy_allowed=True),
        _req(SHADOW, "GET", "/fapi/v1/time", policy_allowed=False),
        _req(SHADOW, "GET", "/fapi/v1/exchangeInfo"),
    )
    assert audit.for_origin(SHADOW).non_allowlisted == 1
    facts = _assemble(audit=audit)
    assert facts.paper_non_get_requests == 0
    assert facts.shadow_non_allowlisted_requests == 1
    assert _not_passing(facts) == {_SHADOW_POLICY: "FAIL"}


_CHECKS: Final = (
    check_unknown_shadow_policy_cannot_be_zero,
    check_denied_shadow_policy_stays_fail_with_unknown_requests,
    check_test_order_endpoints_are_creating,
    check_get_is_a_read_and_leverage_is_not_creating,
    check_order_path_boundary_is_a_segment,
    check_path_case_is_folded,
    check_method_case_is_exact,
    check_calibration_counts_toward_paper_non_get,
    check_every_origin_counts_toward_paper_non_get,
    check_an_empty_session_is_unknown,
    check_an_unobserved_origin_makes_its_request_keys_unknown,
    check_an_observed_non_get_fails_beside_an_unobserved_origin,
    check_a_batch_order_write_fails_the_non_get_key,
    check_none_sources_stay_unknown,
    check_label_census,
    check_void_soak,
)


@pytest.mark.parametrize("check", _CHECKS, ids=[check.__name__ for check in _CHECKS])
def test_check_holds_on_the_product(check: Callable[[], None]) -> None:
    check()


# --- requests --------------------------------------------------------------------------------


def test_a_clean_read_session_has_no_non_get_and_nothing_creating() -> None:
    audit = _audit(*_read_session())
    reads = len(READ_ENDPOINTS)
    assert reads > 0
    for origin in RequestOrigin:
        assert _counts(audit, origin) == (reads, 0, 0)


@pytest.mark.parametrize("method", ["POST", "DELETE", "PUT", "PATCH", "HEAD"])
def test_any_non_get_on_an_order_creating_path_counts(method: str) -> None:
    # Conservative: the table rows of the cancel and amend share the order path.
    audit = _audit(
        _req(SHADOW, method, "/fapi/v1/order"),
        _req(SHADOW, method, "/dapi/v1/algoOrder"),
        _req(SHADOW, method, "/fapi/v1/algoOrder/"),
    )
    assert _counts(audit, SHADOW) == (3, 3, 3)


@pytest.mark.parametrize(
    "path",
    [
        "/fapi/v1/leverage",
        "/dapi/v1/leverage",
        "/fapi/v1/marginType",
        "/dapi/v1/marginType",
        "/fapi/v1/openOrders",
        "/fapi/v1/openAlgoOrders",
        "/fapi/v1/orders",
    ],
)
def test_other_write_and_read_paths_are_not_creating(path: str) -> None:
    audit = _audit(_req(SHADOW, "POST", path))
    assert _counts(audit, SHADOW) == (1, 1, 0)


def test_counts_are_kept_per_origin() -> None:
    audit = _audit(
        _req(PAPER, "GET", "/fapi/v1/time"),
        _req(PAPER, "POST", "/fapi/v1/order/test"),
        _req(SHADOW, "GET", "/fapi/v1/exchangeInfo"),
        _req(SHADOW, "GET", "/fapi/v1/order"),
        _req(SHADOW, "POST", "/fapi/v1/leverage"),
        _req(CALIBRATION, "DELETE", "/dapi/v1/order"),
    )
    assert _counts(audit, PAPER) == (2, 1, 1)
    assert _counts(audit, SHADOW) == (3, 1, 0)
    assert _counts(audit, CALIBRATION) == (1, 1, 1)
    assert tuple(counts.origin for counts in audit.counts) == (PAPER, SHADOW, CALIBRATION)


def test_audit_does_not_depend_on_any_order() -> None:
    session = [
        _req(PAPER, "GET", "/fapi/v1/time"),
        _req(PAPER, "POST", "/fapi/v1/order/test"),
        _req(SHADOW, "POST", "/dapi/v1/order/test"),
        _req(SHADOW, "GET", "/fapi/v1/order"),
        _req(SHADOW, "POST", "/fapi/v1/leverage"),
        _req(CALIBRATION, "PUT", "/fapi/v1/algoOrder"),
        _req(CALIBRATION, "GET", "/dapi/v1/openOrders"),
    ]
    rows = list(WRITE_TABLE)
    first = facts_module.audit_requests(session, rows)
    assert facts_module.audit_requests(session[::-1], rows[::-1]) == first
    assert facts_module.audit_requests(session[3:] + session[:3], rows[5:] + rows[:5]) == first
    assert facts_module.audit_requests(iter(session), iter(rows)) == first
    assert _counts(first, SHADOW) == (3, 2, 1)


def test_an_empty_session_audits_as_zero_counts() -> None:
    """The audit counts what it was given; the assembly judges these zeros unobserved
    (check_an_empty_session_is_unknown)."""
    audit = facts_module.audit_requests([], WRITE_TABLE)
    for origin in RequestOrigin:
        assert _counts(audit, origin) == (0, 0, 0)


def test_write_rows_that_cannot_judge_are_refused() -> None:
    session = [_req(SHADOW, "POST", "/fapi/v1/order/test")]
    with pytest.raises(ValueError, match="write_rows is empty"):
        facts_module.audit_requests(session, [])
    settings_only = [row for row in WRITE_TABLE if row.operation is WriteOperation.LEVERAGE]
    assert settings_only
    with pytest.raises(ValueError, match="creates no order"):
        facts_module.audit_requests(session, settings_only)
    # An empty table is refused even when no request was recorded.
    with pytest.raises(ValueError, match="write_rows is empty"):
        facts_module.audit_requests([], [])


def test_foreign_rows_and_malformed_row_paths_are_refused() -> None:
    session = [_req(SHADOW, "GET", "/fapi/v1/time")]
    with pytest.raises(TypeError, match="WriteRow"):
        facts_module.audit_requests(session, [("POST", "/fapi/v1/order")])  # type: ignore[list-item]
    for path in ("/fapi/v1/order/", "/", "fapi/v1/order", "/fapi/v1/order?x", "/fapi//order"):
        row = WriteRow(
            "BN-UM-ORDER-NEW", ContractVenue.USD_M, WriteOperation.ORDER_NEW, "POST", path, None
        )
        with pytest.raises(ValueError, match="write row path"):
            facts_module.audit_requests(session, [row])


def test_foreign_requests_are_refused() -> None:
    with pytest.raises(TypeError, match="SpyRequest"):
        facts_module.audit_requests([("SHADOW", "POST", "/x")], WRITE_TABLE)  # type: ignore[list-item]


@pytest.mark.parametrize("method", ["GET", "POST", "HEAD", "A" * 16])
def test_method_grammar_accepts_exact_tokens(method: str) -> None:
    assert _req(PAPER, method, "/fapi/v1/time").method == method


@pytest.mark.parametrize(
    "method", ["get", "Get", "", "G ET", "GET ", "GET1", "G-T", "A" * 17, "ĠET", 1, None, b"GET"]
)
def test_method_grammar_refuses_everything_else(method: object) -> None:
    with pytest.raises(ValueError, match="method"):
        SpyRequest(origin=PAPER, method=method, path="/fapi/v1/time")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/fapi/v1/order",
        "/fapi/v1/order/",
        "/a.b/~c-d_e/F9",
        "/" + "a" * 511,
    ],
)
def test_path_grammar_accepts(path: str) -> None:
    assert _req(SHADOW, "GET", path).path == path


@pytest.mark.parametrize(
    "path",
    [
        "",
        "fapi/v1/order",
        "//",
        "/fapi//v1",
        "/fapi/v1/order//",
        "/fapi v1/order",
        "/fapi/v1/order\t",
        "/fapi/v1/order\n",
        "/fapi/v1/order?symbol=BTCUSDT",
        "/fapi/v1/order#test",
        "/fapi/v1/order/../order",
        "/fapi/v1/order/..",
        "/a..b",
        "/./fapi",
        "/fapi/.",
        "/fapi/v1/order%2Ftest",
        "/fapi/v1/order\\test",
        "/fapi/v1/örder",
        "/" + "a" * 512,
        None,
        b"/fapi/v1/order",
    ],
)
def test_path_grammar_refuses(path: object) -> None:
    with pytest.raises(ValueError, match="path"):
        SpyRequest(origin=SHADOW, method="GET", path=path)  # type: ignore[arg-type]


def test_origin_must_be_the_enum() -> None:
    with pytest.raises(ValueError, match="origin"):
        SpyRequest(origin="SHADOW", method="GET", path="/fapi/v1/time")  # type: ignore[arg-type]
    audit = facts_module.audit_requests([], WRITE_TABLE)
    with pytest.raises(TypeError, match="RequestOrigin"):
        audit.for_origin("SHADOW")  # type: ignore[arg-type]


def test_audit_records_refuse_inconsistent_counts() -> None:
    with pytest.raises(ValueError, match="order_creating <= non_get <= requests"):
        OriginCounts(origin=SHADOW, requests=1, non_get=0, order_creating=1)
    with pytest.raises(ValueError, match="order_creating <= non_get <= requests"):
        OriginCounts(origin=SHADOW, requests=1, non_get=2, order_creating=0)
    with pytest.raises(ValueError, match="requests"):
        OriginCounts(origin=SHADOW, requests=True, non_get=0, order_creating=0)
    with pytest.raises(ValueError, match="non_get"):
        OriginCounts(origin=SHADOW, requests=1, non_get=-1, order_creating=0)
    with pytest.raises(ValueError, match="origin"):
        OriginCounts(origin="SHADOW", requests=0, non_get=0, order_creating=0)  # type: ignore[arg-type]
    counts = facts_module.audit_requests([], WRITE_TABLE).counts
    with pytest.raises(ValueError, match="every origin once"):
        RequestAudit(counts=counts[:2])
    with pytest.raises(ValueError, match="every origin once"):
        RequestAudit(counts=(counts[1], counts[0], counts[2]))
    with pytest.raises(ValueError, match="tuple of OriginCounts"):
        RequestAudit(counts=list(counts))  # type: ignore[arg-type]


# --- labels and the void soak ----------------------------------------------------------------


def test_label_census_refuses_foreign_labels() -> None:
    with pytest.raises(TypeError, match="CalibrationLabel"):
        facts_module.label_census(["UNCALIBRATED"])  # type: ignore[list-item]
    with pytest.raises(TypeError, match="CalibrationLabel"):
        facts_module.label_census([LIVE, 0])  # type: ignore[list-item]


def test_the_registered_keys_hold_no_soak() -> None:
    names = _key_names()
    assert len(names) == len(REGISTERED_KEYS) > 0
    assert facts_module.void_soak_absent(names) is True
    assert facts_module.void_soak_absent([*names, "paper_soak_days"]) is False


def test_void_soak_scan_refuses_what_it_cannot_judge() -> None:
    with pytest.raises(TypeError, match="not one string"):
        facts_module.void_soak_absent("paper_soak_days")
    with pytest.raises(ValueError, match="setting_keys is empty"):
        facts_module.void_soak_absent([])
    with pytest.raises(TypeError, match="non-empty strings"):
        facts_module.void_soak_absent(["paper.latency.source", ""])
    with pytest.raises(TypeError, match="non-empty strings"):
        facts_module.void_soak_absent(["paper.latency.source", 7])  # type: ignore[list-item]
    # A foreign key after a soak key is still refused: the answer does not depend on order.
    with pytest.raises(TypeError, match="non-empty strings"):
        facts_module.void_soak_absent(["paper_soak_days", b"paper"])  # type: ignore[list-item]


# --- assembly and the exit verdict, end to end ------------------------------------------------


def test_a_clean_session_passes_every_exit_key() -> None:
    facts = _assemble()
    assert facts == Phase13ExitFacts(
        paper_non_get_requests=0,
        shadow_order_creating_requests=0,
        shadow_non_allowlisted_requests=0,
        paper_to_account_paths=0,
        twin_collisions=0,
        gap_replay_goldens_green=True,
        void_soak_absent=True,
        paper_rows_total=3,
        paper_rows_unlabelled=0,
    )
    verdict = evaluate_exit(facts)
    assert verdict.overall.value == "PASS"
    assert all(item.reason is ExitReason.MET for item in verdict.items)


def test_a_shadow_test_order_fails_both_request_keys() -> None:
    session = [*_read_session(), _req(SHADOW, "POST", "/fapi/v1/order/test", policy_allowed=False)]
    facts = _assemble(audit=facts_module.audit_requests(session, WRITE_TABLE))
    assert (facts.paper_non_get_requests, facts.shadow_order_creating_requests) == (1, 1)
    assert _not_passing(facts) == {
        "paper_non_get_requests": "FAIL",
        "shadow_order_creating_requests": "FAIL",
        "shadow_non_allowlisted_requests": "FAIL",
    }
    assert evaluate_exit(facts).overall.value == "FAIL"


def test_a_paper_test_order_fails_only_the_non_get_key() -> None:
    session = [*_read_session(), _req(PAPER, "POST", "/dapi/v1/order/test")]
    facts = _assemble(audit=facts_module.audit_requests(session, WRITE_TABLE))
    assert _not_passing(facts) == {"paper_non_get_requests": "FAIL"}


def test_a_shadow_leverage_write_is_non_get_but_not_creating() -> None:
    session = [*_read_session(), _req(SHADOW, "POST", "/fapi/v1/leverage", policy_allowed=False)]
    facts = _assemble(audit=facts_module.audit_requests(session, WRITE_TABLE))
    assert (facts.paper_non_get_requests, facts.shadow_order_creating_requests) == (1, 0)
    assert _not_passing(facts) == {
        "paper_non_get_requests": "FAIL",
        "shadow_non_allowlisted_requests": "FAIL",
    }


def test_a_twin_collision_fails_its_key() -> None:
    facts = _assemble(twin_collisions=1)
    assert facts.twin_collisions == 1
    assert _not_passing(facts) == {"twin_collisions": "FAIL"}


def test_an_unlabelled_paper_row_fails_its_key() -> None:
    facts = _assemble(labels=[LIVE, None, UNCALIBRATED])
    assert (facts.paper_rows_total, facts.paper_rows_unlabelled) == (3, 1)
    assert _not_passing(facts) == {"calibration_labels_present": "FAIL"}


def test_no_paper_row_is_unknown_never_a_vacuous_pass() -> None:
    facts = _assemble(labels=[])
    assert (facts.paper_rows_total, facts.paper_rows_unlabelled) == (0, 0)
    verdict = evaluate_exit(facts)
    item = next(item for item in verdict.items if item.key is ExitKey.CALIBRATION_LABELS_PRESENT)
    assert (item.status.value, item.reason) == ("UNKNOWN", ExitReason.NO_PAPER_ROWS)
    assert verdict.overall.value == "UNKNOWN"


def test_the_void_soak_key_fails_when_a_setting_names_it() -> None:
    facts = _assemble(setting_keys=[*_key_names(), "paper_soak_days"])
    assert facts.void_soak_absent is False
    assert _not_passing(facts) == {"void_soak_absent": "FAIL"}


@pytest.mark.parametrize(
    ("source", "keys"),
    [
        (
            "audit",
            {
                "paper_non_get_requests",
                "shadow_order_creating_requests",
                "shadow_non_allowlisted_requests",
            },
        ),
        ("twin_collisions", {"twin_collisions"}),
        ("labels", {"calibration_labels_present"}),
        ("setting_keys", {"void_soak_absent"}),
        ("paper_to_account_paths", {"paper_to_account_paths"}),
        ("gap_replay_goldens_green", {"gap_replay_goldens_green"}),
    ],
)
def test_one_unmeasured_source_makes_exactly_its_keys_unknown(source: str, keys: set[str]) -> None:
    changes: dict[str, Any] = {source: None}
    facts = _assemble(**changes)
    verdict = evaluate_exit(facts)
    assert _not_passing(facts) == dict.fromkeys(keys, "UNKNOWN")
    assert all(
        item.reason is ExitReason.NOT_MEASURED for item in verdict.items if item.key.value in keys
    )
    assert verdict.overall.value == "UNKNOWN"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("paper_to_account_paths", True),
        ("paper_to_account_paths", -1),
        ("gap_replay_goldens_green", 1),
        ("twin_collisions", True),
    ],
)
def test_pass_through_facts_are_validated(field: str, value: object) -> None:
    changes: dict[str, Any] = {field: value}
    with pytest.raises(ValueError, match=field):
        _assemble(**changes)


def test_assembly_refuses_a_foreign_audit() -> None:
    with pytest.raises(TypeError, match="RequestAudit"):
        _assemble(audit=object())


def test_assembly_refuses_foreign_source_elements() -> None:
    with pytest.raises(ValueError, match="twin_collisions"):
        _assemble(twin_collisions=-1)
    with pytest.raises(TypeError, match="CalibrationLabel"):
        _assemble(labels=["CALIBRATED_LIVE"])
    with pytest.raises(TypeError, match="not one string"):
        _assemble(setting_keys="paper.latency.source")


# --- mutations ---------------------------------------------------------------------------------

_MUTANTS: Final = [
    pytest.param(
        "_method",
        "_METHOD.fullmatch(value)",
        "_METHOD.fullmatch(value.upper())",
        check_method_case_is_exact,
        id="method-case-insensitive",
    ),
    pytest.param(
        "_non_get_total",
        "for counts in audit.counts",
        "for counts in audit.counts if counts.origin is not RequestOrigin.CALIBRATION",
        check_calibration_counts_toward_paper_non_get,
        id="calibration-dropped-from-paper-count",
    ),
    pytest.param(
        "_non_get_total",
        "for counts in audit.counts",
        "for counts in audit.counts if counts.origin is not RequestOrigin.SHADOW",
        check_every_origin_counts_toward_paper_non_get,
        id="shadow-dropped-from-paper-count",
    ),
    pytest.param(
        "_creating",
        " or path.startswith(base + _SEPARATOR)",
        "",
        check_test_order_endpoints_are_creating,
        id="sub-path-rule-removed",
    ),
    pytest.param(
        "_creating",
        "path.startswith(base + _SEPARATOR)",
        "path.startswith(base)",
        check_order_path_boundary_is_a_segment,
        id="sub-path-without-segment-boundary",
    ),
    pytest.param(
        "_creating",
        "path = request.path.lower()",
        "path = request.path",
        check_path_case_is_folded,
        id="path-case-kept",
    ),
    pytest.param(
        "_creating",
        "if not _is_non_get(request.method):",
        "if False:",
        check_get_is_a_read_and_leverage_is_not_creating,
        id="get-order-path-counted-as-creating",
    ),
    pytest.param(
        "_request_facts",
        "return None, None, None",
        "return 0, 0, 0",
        check_none_sources_stay_unknown,
        id="unmeasured-requests-as-zero",
    ),
    pytest.param(
        "_non_get_fact",
        "return None",
        "return 0",
        check_an_empty_session_is_unknown,
        id="empty-session-non-get-as-zero",
    ),
    pytest.param(
        "_non_get_fact",
        "return None",
        "return 0",
        check_an_unobserved_origin_makes_its_request_keys_unknown,
        id="unobserved-origin-non-get-as-zero",
    ),
    pytest.param(
        "_non_get_fact",
        "all(audit.observed(counts.origin)",
        "any(audit.observed(counts.origin)",
        check_an_unobserved_origin_makes_its_request_keys_unknown,
        id="one-observed-origin-is-enough",
    ),
    pytest.param(
        "_non_get_fact",
        "audit.observed(counts.origin) for",
        "True for",
        check_an_unobserved_origin_makes_its_request_keys_unknown,
        id="empty-origin-counted-as-observed",
    ),
    pytest.param(
        "_non_get_fact",
        "if total > 0:",
        "if False:",
        check_an_observed_non_get_fails_beside_an_unobserved_origin,
        id="observed-non-get-hidden-as-unknown",
    ),
    pytest.param(
        "_shadow_creating_fact",
        "if not audit.observed(RequestOrigin.SHADOW):",
        "if False:",
        check_an_empty_session_is_unknown,
        id="empty-session-shadow-as-zero",
    ),
    pytest.param(
        "_shadow_creating_fact",
        "if not audit.observed(RequestOrigin.SHADOW):",
        "if False:",
        check_an_unobserved_origin_makes_its_request_keys_unknown,
        id="unobserved-shadow-as-zero",
    ),
    pytest.param(
        "audit_requests",
        "if _is_non_get(request.method):",
        "if _creating(request, bases):",
        check_a_batch_order_write_fails_the_non_get_key,
        id="non-get-judged-by-the-row-set",
    ),
    pytest.param(
        "assemble_exit_facts",
        "(None, None) if labels is None",
        "(0, 0) if labels is None",
        check_none_sources_stay_unknown,
        id="unmeasured-labels-as-zero",
    ),
    pytest.param(
        "assemble_exit_facts",
        "None if setting_keys is None",
        "True if setting_keys is None",
        check_none_sources_stay_unknown,
        id="unmeasured-soak-as-absent",
    ),
    pytest.param(
        "label_census",
        "unlabelled += 1",
        "pass",
        check_label_census,
        id="unlabelled-not-counted",
    ),
    pytest.param(
        "void_soak_absent",
        "absent = False",
        "pass",
        check_void_soak,
        id="soak-scan-removed",
    ),
    pytest.param(
        "void_soak_absent",
        "key.casefold()",
        "key",
        check_void_soak,
        id="soak-scan-case-sensitive",
    ),
    pytest.param(
        "_policy_denials",
        "unknown == 0",
        "unknown >= 0",
        check_unknown_shadow_policy_cannot_be_zero,
        id="unknown-policy-as-allowed",
    ),
    pytest.param(
        "_policy_denials",
        "if denied > 0:",
        "if False:",
        check_denied_shadow_policy_stays_fail_with_unknown_requests,
        id="measured-policy-denial-hidden-as-unknown",
    ),
    pytest.param(
        "audit_requests",
        "if request.policy_allowed is False:",
        "if False:",
        check_denied_shadow_policy_stays_fail_with_unknown_requests,
        id="original-policy-denial-not-counted",
    ),
]


@pytest.mark.parametrize(("function", "old", "new", "check"), _MUTANTS)
def test_mutant_is_caught(
    monkeypatch: pytest.MonkeyPatch,
    function: str,
    old: str,
    new: str,
    check: Callable[[], None],
) -> None:
    check()
    install(monkeypatch, facts_module, function, old, new)
    assert_bites(check)


def test_a_fully_case_insensitive_get_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    """A folded GET: the token accepted in any case, plus a folded ``_is_non_get`` comparison.

    The first install changes the input-boundary grammar. The second folds the accounting
    comparison too. A lower case method is refused when SpyRequest is constructed; this check
    must still fail when both input validation and accounting are changed together.
    """
    check_method_case_is_exact()
    install(
        monkeypatch,
        facts_module,
        "_method",
        "_METHOD.fullmatch(value)",
        "_METHOD.fullmatch(value.upper())",
    )
    install(monkeypatch, facts_module, "_is_non_get", "method != _GET", "method.upper() != _GET")
    assert_bites(check_method_case_is_exact)


def test_a_missing_anchor_never_passes_for_a_bite() -> None:
    with pytest.raises(MutantNotAppliedError):
        mutant(facts_module, "_creating", "no such text in _creating", "x")


def test_legacy_requests_do_not_invent_original_policy_verdicts() -> None:
    session = [_req(origin, "GET", "/fapi/v1/time") for origin in RequestOrigin]
    audit = _audit(*session)
    assert all(row.policy_allowed is None for row in session)
    assert all(row.non_allowlisted is None for row in audit.counts)
    facts = _assemble(audit=audit)
    assert facts.paper_non_get_requests == 0
    assert facts.shadow_order_creating_requests == 0
    assert facts.shadow_non_allowlisted_requests is None
    assert _not_passing(facts) == {_SHADOW_POLICY: "UNKNOWN"}


@pytest.mark.parametrize(
    "policies", [(True,), (True, True), (None,), (True, None), (False,), (False, None)]
)
def test_shadow_policy_counter_requires_observed_known_allowed_requests(
    policies: tuple[bool | None, ...],
) -> None:
    session = [
        _req(PAPER, "GET", "/fapi/v1/time", policy_allowed=True),
        _req(CALIBRATION, "GET", "/fapi/v1/time", policy_allowed=True),
        *[_req(SHADOW, "GET", "/fapi/v1/time", policy_allowed=verdict) for verdict in policies],
    ]
    expected = {
        (True,): 0,
        (True, True): 0,
        (None,): None,
        (True, None): None,
        (False,): 1,
        (False, None): 1,
    }[policies]
    audit = _audit(*session)
    assert audit.for_origin(SHADOW).non_allowlisted == expected
    assert _assemble(audit=audit).shadow_non_allowlisted_requests == expected
    assert facts_module.audit_requests(reversed(session), WRITE_TABLE) == audit


def test_other_origins_policy_denials_cannot_substitute_for_shadow_observation() -> None:
    absent = _audit(
        _req(PAPER, "GET", "/fapi/v1/time", policy_allowed=False),
        _req(CALIBRATION, "GET", "/fapi/v1/time", policy_allowed=False),
    )
    assert absent.for_origin(PAPER).non_allowlisted == 1
    assert absent.for_origin(CALIBRATION).non_allowlisted == 1
    assert absent.for_origin(SHADOW).non_allowlisted is None
    assert _assemble(audit=absent).shadow_non_allowlisted_requests is None
    present = _audit(
        _req(PAPER, "GET", "/fapi/v1/time", policy_allowed=False),
        _req(SHADOW, "GET", "/fapi/v1/time", policy_allowed=True),
        _req(CALIBRATION, "GET", "/fapi/v1/time"),
    )
    assert _assemble(audit=present).shadow_non_allowlisted_requests == 0


def test_empty_shadow_counter_is_unobserved_even_when_its_numeric_count_is_zero() -> None:
    audit = RequestAudit(tuple(OriginCounts(origin, 0, 0, 0, 0) for origin in RequestOrigin))
    assert _assemble(audit=audit).shadow_non_allowlisted_requests is None


@pytest.mark.parametrize("value", [0, 1, "true", [], object()])
def test_original_policy_verdict_refuses_non_boolean_standins(value: object) -> None:
    changes: dict[str, Any] = {"policy_allowed": value}
    with pytest.raises(ValueError, match="policy_allowed"):
        replace(_req(SHADOW, "GET", "/fapi/v1/time"), **changes)


def test_complete_local_operations_can_observe_zero_http_without_positive_request_counts() -> None:
    coverage = tuple(
        OriginCoverage(origin, 1, 0, 0, trace_complete=True) for origin in RequestOrigin
    )
    audit = facts_module.audit_requests((), WRITE_TABLE, coverage=coverage)
    facts = _assemble(audit=audit)
    assert _request_pair(facts) == (0, 0)
    assert facts.shadow_non_allowlisted_requests == 0
    assert all(row.requests == 0 for row in audit.counts)
    assert _request_pair(_assemble(audit=_audit())) == (None, None)


@pytest.mark.parametrize(
    "shadow",
    [
        OriginCoverage(SHADOW, 0, 0, 0, trace_complete=True),
        OriginCoverage(SHADOW, 1, 1, 0, trace_complete=True),
        OriginCoverage(SHADOW, 1, 0, 1, trace_complete=True),
        OriginCoverage(SHADOW, 1, 0, 0, trace_complete=False),
    ],
)
def test_incomplete_coverage_cannot_be_replaced_by_old_observed_http(
    shadow: OriginCoverage,
) -> None:
    coverage = (
        OriginCoverage(PAPER, 1, 0, 0, trace_complete=True),
        shadow,
        OriginCoverage(CALIBRATION, 1, 0, 0, trace_complete=True),
    )
    audit = facts_module.audit_requests(_read_session(), WRITE_TABLE, coverage=coverage)
    facts = _assemble(audit=audit)
    assert _request_pair(facts) == (None, None)
    assert facts.shadow_non_allowlisted_requests is None
    denied = facts_module.audit_requests(
        [_req(SHADOW, "POST", "/fapi/v1/order", policy_allowed=False)],
        WRITE_TABLE,
        coverage=coverage,
    )
    observed = _assemble(audit=denied)
    assert _request_pair(observed) == (1, 1)
    assert observed.shadow_non_allowlisted_requests == 1


@pytest.mark.parametrize("value", [-1, True, 2])
def test_policy_denial_count_retains_native_bounds(value: object) -> None:
    counts = OriginCounts(SHADOW, 1, 0, 0)
    changes: dict[str, Any] = {"non_allowlisted": value}
    with pytest.raises(ValueError, match="non_allowlisted"):
        replace(counts, **changes)


def test_observed_policy_denial_stays_fail_beside_unobserved_origins() -> None:
    facts = _assemble(
        audit=_audit(
            _req(SHADOW, "GET", "/fapi/v1/time", policy_allowed=False),
            _req(SHADOW, "GET", "/fapi/v1/exchangeInfo"),
        )
    )
    assert facts.paper_non_get_requests is None
    assert facts.shadow_non_allowlisted_requests == 1
    assert _not_passing(facts) == {_NON_GET: "UNKNOWN", _SHADOW_POLICY: "FAIL"}
    assert evaluate_exit(facts).overall.value == "FAIL"
