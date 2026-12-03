"""MV9 Bybit key facts: the no-expiry form of an IP-bound key is never an expiry at time 0."""

import pytest

from trader.adapters.base.read_parse import ReadShapeError
from trader.adapters.bybit.key_reads import key_facts
from trader_domain.venue_keys import KeyReason, judge_bybit

AS_OF_MS = 1_793_000_000_000
TRADE = {"ContractTrade": ["Order", "Position"], "Wallet": [], "Spot": []}


def result(**changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "readOnly": 0,
        "permissions": TRADE,
        "ips": ["203.0.113.7"],
        "isFixApi": False,
        "uta": 1,
        # DOC user/apikey-info Response Example: an IP-bound key never expires.
        "expiredAt": "1970-01-01T00:00:00Z",
        "deadlineDay": -2,
    }
    row.update(changes)
    return row


def reasons(row: dict[str, object]) -> set[KeyReason]:
    verdict = judge_bybit(key_facts(row, as_of_ms=AS_OF_MS))
    return {finding.reason for finding in verdict.reasons}


def test_the_ip_bound_example_key_has_no_expiry_and_is_not_expired() -> None:
    facts = key_facts(result(), as_of_ms=AS_OF_MS)
    assert facts.expired_at_ms is None
    assert facts.deadline_day == -2
    assert KeyReason.KEY_EXPIRED not in reasons(result())


def test_a_real_expiry_date_is_read_and_judged() -> None:
    later = result(ips=["*"], expiredAt="2027-01-01T00:00:00Z", deadlineDay=58)
    facts = key_facts(later, as_of_ms=AS_OF_MS)
    assert facts.expired_at_ms == 1_798_761_600_000
    assert KeyReason.KEY_EXPIRED not in reasons(later)
    past = result(ips=["*"], expiredAt="2026-01-01T00:00:00Z", deadlineDay=0)
    assert KeyReason.KEY_EXPIRED in reasons(past)


@pytest.mark.parametrize("value", ["", None])
def test_an_absent_expiry_is_none(value: object) -> None:
    assert key_facts(result(expiredAt=value), as_of_ms=AS_OF_MS).expired_at_ms is None


@pytest.mark.parametrize("value", ["1970-01-01 00:00:00", 0, "never"])
def test_a_malformed_expiry_is_a_shape_error(value: object) -> None:
    with pytest.raises(ReadShapeError):
        key_facts(result(expiredAt=value), as_of_ms=AS_OF_MS)
