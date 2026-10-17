"""Scratch patch for T8 (not part of the product)."""

from pathlib import Path

root = Path("C:/Users/NSDAA/CRYPTO/src/trader/adapters/binance")

# ---- market_client.py ----
p = root / "market_client.py"
s = p.read_text(encoding="utf-8")


def rep(old: str, new: str) -> None:
    global s
    assert old in s, old[:60]
    s = s.replace(old, new, 1)


rep(
    """(binance.md fact 9, LIVE: one counter across hosts). The composition root builds the budgets once
(``adapter.default_budgets``) and hands the SAME objects to ``BinanceAdapter`` and to the
``ReadClient`` of this client, so that an admission on one lowers the headroom of the other and a 429
or a ban seen by one is seen by both. A call that FAILED is still charged and is never refunded: a
keyless ``historicalTrades`` cost 200 weight although it answered 401, and a 400 costs 1. The only
refund that exists is the one of the read pipeline for a request that never left the machine (a
CONNECT fault, a local refusal).
""",
    """(binance.md fact 9, LIVE: one counter across hosts). The composition root builds the budgets once
(``adapter.default_budgets``) and hands the SAME objects to ``BinanceAdapter`` and to the
``ReadClient`` of this client, so that an admission on one lowers the headroom of the other and a
429 or a ban seen by one is seen by both. A call that FAILED is still charged and is never
refunded: a keyless ``historicalTrades`` cost 200 weight although it answered 401, and a 400 costs
1. The only refund that exists is the one of the read pipeline for a request that never left the
machine (a CONNECT fault, a local refusal).
""",
)
rep(
    """Failures (``MarketRestFault``): HTTP 418 is ``BANNED`` and HTTP 429 or 403 (the WAF limit, which the
pipeline treats like a 429) is ``THROTTLED``, both with ``retry_after_ns`` read from the budget that
the pipeline told (a 429 without ``Retry-After`` still has the default wait); a refusal by the budget
is ``BANNED``, ``THROTTLED`` or ``BUDGET_REFUSED`` with the budget's own wait and nothing was sent;
""",
    """Failures (``MarketRestFault``): HTTP 418 is ``BANNED`` and HTTP 429 or 403 (the WAF limit, which
the pipeline treats like a 429) is ``THROTTLED``, both with ``retry_after_ns`` read from the budget
that the pipeline told (a 429 without ``Retry-After`` still has the default wait); a refusal by the
budget is ``BANNED``, ``THROTTLED`` or ``BUDGET_REFUSED`` with the budget's own wait, and nothing
was sent;
""",
)
rep(
    """uncertainty of that estimate. The exchange time comes from an injected source (``ExchangeNowSource``;
``exchange_now_from_estimator`` builds one from the clock estimator). A source that cannot tell makes
the call fail BEFORE anything is sent (``BUDGET_REFUSED``, the closest word of the vocabulary:
nothing was sent, retry later).
""",
    """uncertainty of that estimate. The exchange time comes from an injected source
(``ExchangeNowSource``; ``exchange_now_from_estimator`` builds one from the clock estimator). A
source that cannot tell makes the call fail BEFORE anything is sent (``BUDGET_REFUSED``, the closest
word of the vocabulary: nothing was sent, retry later).
""",
)
rep(
    '''"""Engineering bound, no document id: the wait suggested when the exchange clock cannot be told. The
estimator needs a measuring round (``/fapi/v1/time``); one second is a lower bound, not a promise."""''',
    '''"""Engineering bound, no document id: the wait suggested when the exchange clock cannot be told.
The estimator needs a measuring round (``/fapi/v1/time``); one second is a lower bound."""''',
)
rep(
    """def _venue(venue: object) -> ContractVenue:
    if not isinstance(venue, ContractVenue):
        raise ValueError("venue is not a contract venue")
    return venue""",
    """def _venue(venue: object) -> ContractVenue:
    if not isinstance(venue, ContractVenue):
        raise TypeError("venue is not a contract venue")
    return venue""",
)
rep(
    '''def _fault_of(outcome_class: OutcomeClass, rule: str, http_status: int | None) -> MarketRestFault:
    """The fault vocabulary of the port for a classified outcome of the read pipeline."""
    if rule == _RULE_BAN or http_status == HTTP_TEAPOT_BAN:
        return MarketRestFault.BANNED
    if rule == _RULE_THROTTLE or http_status == HTTP_WAF_LIMIT:
        return MarketRestFault.THROTTLED
    if rule == _RULE_CAP:
        return MarketRestFault.BUDGET_REFUSED
    if outcome_class is OutcomeClass.RATE_LIMITED:
        return MarketRestFault.THROTTLED
    if rule.startswith(_TRANSPORT_PREFIX):
        return _transport_fault(rule)
    if outcome_class is OutcomeClass.RETRYABLE_FAILURE:
        return MarketRestFault.SERVER_ERROR
    if outcome_class in {
        OutcomeClass.REJECTED,
        OutcomeClass.AUTH_OR_CLOCK,
        OutcomeClass.STATE_CONFLICT,
    }:
        return MarketRestFault.REJECTED
    if http_status is not None and http_status >= HTTP_SERVER_ERROR_FIRST:
        return MarketRestFault.SERVER_ERROR
    return MarketRestFault.UNREADABLE
''',
    '''def _budget_fault(rule: str, http_status: int | None) -> MarketRestFault | None:
    """The fault of a ban, a throttle or a cap, from the rule or the HTTP status; else None."""
    if rule == _RULE_BAN or http_status == HTTP_TEAPOT_BAN:
        return MarketRestFault.BANNED
    if rule == _RULE_THROTTLE or http_status == HTTP_WAF_LIMIT:
        return MarketRestFault.THROTTLED
    if rule == _RULE_CAP:
        return MarketRestFault.BUDGET_REFUSED
    return None


def _fault_of(outcome_class: OutcomeClass, rule: str, http_status: int | None) -> MarketRestFault:
    """The fault vocabulary of the port for a classified outcome of the read pipeline."""
    budget_fault = _budget_fault(rule, http_status)
    if budget_fault is not None:
        return budget_fault
    if outcome_class is OutcomeClass.RATE_LIMITED:
        return MarketRestFault.THROTTLED
    if rule.startswith(_TRANSPORT_PREFIX):
        return _transport_fault(rule)
    by_class = _FAULT_BY_CLASS.get(outcome_class)
    if by_class is not None:
        return by_class
    if http_status is not None and http_status >= HTTP_SERVER_ERROR_FIRST:
        return MarketRestFault.SERVER_ERROR
    return MarketRestFault.UNREADABLE
''',
)
rep(
    '''_WAITING_FAULTS: Final = frozenset(''',
    '''_FAULT_BY_CLASS: Final = MappingProxyType(
    {
        OutcomeClass.RETRYABLE_FAILURE: MarketRestFault.SERVER_ERROR,
        OutcomeClass.REJECTED: MarketRestFault.REJECTED,
        OutcomeClass.AUTH_OR_CLOCK: MarketRestFault.REJECTED,
        OutcomeClass.STATE_CONFLICT: MarketRestFault.REJECTED,
    }
)
"""The fault of a class that decides it alone (the rest depends on the status or the rule)."""
_WAITING_FAULTS: Final = frozenset(''',
)
rep(
    '''        """``tradingSchedule``: the sessions of the six TradFi market groups (weight 5, ``fapi``)."""''',
    '''        """``tradingSchedule``: the sessions of the six TradFi market groups (weight 5)."""''',
)
rep("    def _fail(  # noqa: PLR0913 - the parts of one error\n", "    def _fail(\n")
rep(
    """        try:
            return check()
        except ValueError as error:
            raise self._fail(""",
    """        try:
            return check()
        except (ValueError, TypeError) as error:
            raise self._fail(""",
)
rep(
    """        \"\"\"``check()``, or a REJECTED error when it raises ``ValueError``: nothing was sent.""",
    """        \"\"\"``check()``, or a REJECTED error when it raises ``ValueError`` or ``TypeError``.

        Nothing was sent and nothing is charged.""",
)
p.write_text(s, encoding="utf-8")

# ---- parse_market.py docstring reflow ----
p = root / "parse_market.py"
s = p.read_text(encoding="utf-8")
old = """  Phase 3 market parsers require it, ``parse_market_rest``). Fields the parser does not know are
  ignored. A row that cannot be parsed (not an object, a bad symbol, a
  missing or malformed number, a second row of a symbol already seen) is LEFT OUT and named in
  ``skipped``, never a crash and never a guess; the listing is cross-checked against the rows that
  did parse. An answer that is not an array, or that has no usable row, is a ``ParseFailure``.
"""
new = """  Phase 3 market parsers require it, ``parse_market_rest``). Fields the parser does not know are
  ignored. A row that cannot be parsed (not an object, a bad symbol, a missing or malformed
  number, a second row of a symbol already seen) is LEFT OUT and named in ``skipped``, never a
  crash and never a guess; the listing is cross-checked against the rows that did parse. An answer
  that is not an array, or that has no usable row, is a ``ParseFailure``.
"""
assert old in s
s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8")
print("ok")
