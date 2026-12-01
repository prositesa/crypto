"""Cited fidelity scenarios. BX ids refer to retained docs/research/binance.md.

RV rows check explicit counterfactual fixture choices, not verified vendor facts.
Synthetic balances/prices and failure timing never become product defaults.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class FidelityCase:
    label: str
    value: str
    expected: int
    citation: str


_SPEC: dict[str, tuple[str, tuple[tuple[str, str, int], ...]]] = {
    "cid_bad": (
        "BX-ORD-03",
        (
            ("empty", "", -1118),
            ("long", "x" * 37, -4015),
            ("space", "a b", -1100),
            ("unicode", "\u03b1", -1100),
            ("backslash", "a\\b", -1100),
            ("query", "a?b", -1100),
            ("fragment", "a#b", -1100),
            ("newline", "a\nb", -1100),
        ),
    ),
    "cid_good": (
        "BX-ORD-03",
        tuple(
            (f"valid-{i}", value, 200)
            for i, value in enumerate(("A", "x" * 36, "a:b", "a/b", "a.b_c-d", "0123456789"))
        ),
    ),
    "decimal_bad": (
        "BX-FLT / BX-ORD-06",
        (
            ("exponent", "1e-2", -1100),
            ("nan", "NaN", -1100),
            ("infinity", "Infinity", -1100),
            ("plus", "+1", -1100),
            ("space", " 1", -1100),
            ("comma", "1,0", -1100),
            ("leading-zero", "01", -1100),
            ("unicode", "\u0661", -1100),
            ("negative", "-1", -4003),
            ("zero", "0", -4003),
        ),
    ),
    "filter": (
        "BX-FLT; captured exchangeInfo SHA pinned in fixtures.py",
        (
            ("lot-step", "quantity:0.0101", -1013),
            ("lot-min", "quantity:0.0001", -1013),
            ("lot-max", "quantity:100000000", -1013),
            ("tick", "price:59900.01", -1013),
            ("price-min", "price:0.01", -1013),
            ("price-max", "price:1000000000", -1013),
            ("notional", "price:1000", -4164),
            ("gtx-cross", "timeInForce:GTX", -5022),
        ),
    ),
    "missing": (
        "BX-ORD-01",
        tuple(
            (field, field, -1102)
            for field in ("symbol", "side", "type", "quantity", "price", "timeInForce")
        ),
    ),
    "conditional": (
        "BX-ALG-01 / COINM_CONDITIONAL_ROUTE RV=ALGO",
        tuple(
            (segment + "-" + kind, segment + ":" + kind, -4120)
            for segment in ("fapi", "dapi")
            for kind in (
                "STOP",
                "STOP_MARKET",
                "TAKE_PROFIT",
                "TAKE_PROFIT_MARKET",
                "TRAILING_STOP_MARKET",
            )
        ),
    ),
    "fault": (
        "BX-ERR-01..05 / BX-DC-01; deterministic fault injection",
        (
            ("drop", "DROP_RESPONSE", 1),
            ("unknown", "HTTP_503_UNKNOWN", 1),
            ("timeout", "HTTP_408", 1),
            ("unknown-1006", "ERROR_1006", 1),
            ("unknown-1007", "ERROR_1007", 1),
            ("unavailable", "REFUSE_503", 0),
            ("throttle", "REFUSE_1008", 0),
            ("disconnected", "REFUSE_1001", 0),
            ("connect", "CONNECT_FAIL", 0),
        ),
    ),
    "stp": (
        "BX-ORD-08",
        tuple(
            (value, value, count)
            for value, count in (
                ("NONE", 0),
                ("EXPIRE_TAKER", 1),
                ("EXPIRE_MAKER", 1),
                ("EXPIRE_BOTH", 2),
            )
        ),
    ),
    "leverage": (
        "BX-ACC; synthetic max leverage 125, not a current account fact",
        tuple(
            (str(i), value, -4028)
            for i, value in enumerate(("0", "126", "-1", "1.5", "NaN", "01x", "", "\u0661"))
        ),
    ),
    "route": (
        "E6 closed test inventory / BX-ENV",
        tuple(
            (str(i), value, -1100)
            for i, value in enumerate(
                (
                    "/fapi/v99/order",
                    "/dapi/v4/time",
                    "/fapi/v2/order",
                    "/fapi/v1/extra/order",
                    "/fapi/v1/not-an-endpoint",
                    "/api/v1/order",
                    "/fapi/v1/",
                    "/dapi/v3/listenKey",
                )
            )
        ),
    ),
    "state_fault": (
        "BX-ERR / BX-SEC / BX-TIME / BX-RL; explicit E6 fault injection",
        (
            ("symbol-restrict", "SYMBOL_RESTRICT", -5024),
            ("permission-flip", "PERMISSION_FLIP", -2015),
            ("clock-skew", "CLOCK_SKEW", -1021),
            ("rate-429", "RATE_429", -1003),
            ("ban-418", "BAN_418", -1003),
        ),
    ),
    "price_protect": (
        (
            "BX-ALG; SafeBox allow-list BN-UM/CM-ALGO-NEW priceProtect enum TRUE|FALSE "
            "(src/trader_safebox/data/allowlist/binance.json, pinned by "
            "tests/safebox/frozen/test_allowlist_pins_binance.py)"
        ),
        (
            ("upper-false", "FALSE", 200),
            ("upper-true", "TRUE", 200),
            ("lower-false", "false", -1100),
            ("lower-true", "true", -1100),
            ("title-false", "False", -1100),
            ("empty", "", -1100),
        ),
    ),
    "algo_filter": (
        "BX-FLT at algoOrder placement; captured exchangeInfo SHA pinned in fixtures.py",
        (
            ("trigger-tick", "STOP_MARKET:triggerPrice:59000.01", -1013),
            ("trigger-min", "STOP_MARKET:triggerPrice:500", -1013),
            ("quantity-step", "STOP_MARKET:quantity:0.0101", -1013),
            ("quantity-min", "STOP_MARKET:quantity:0.0001", -1013),
            ("market-lot-max", "STOP_MARKET:quantity:121", -1013),
            ("limit-tick", "STOP:price:58999.99", -1013),
            ("limit-lot-max", "STOP:quantity:1001", -1013),
            ("activate-tick", "TRAILING_STOP_MARKET:activatePrice:60000.05", -1013),
            ("on-grid", "STOP_MARKET:triggerPrice:59000.1", 200),
        ),
    ),
    "sapi": (
        (
            "PLAN E6 / AMENDMENT 5 section 4: /sapi writes, transfer and withdraw answer 405; "
            "GET apiRestrictions is the gate's permission read (si-design 4.5, PLAN 4.5)"
        ),
        (
            ("get-api-restrictions", "GET /sapi/v1/account/apiRestrictions", 200),
            ("post-api-restrictions", "POST /sapi/v1/account/apiRestrictions", 405),
            ("delete-api-restrictions", "DELETE /sapi/v1/account/apiRestrictions", 405),
            ("get-withdraw-history", "GET /sapi/v1/capital/withdraw/history", 405),
            ("get-transfer", "GET /sapi/v1/asset/transfer", 405),
            ("get-unknown-sapi", "GET /sapi/v1/account/status", -1100),
        ),
    ),
    "trigger": (
        "BX-ALG-04; explicit immediate trigger code RV",
        tuple(
            (kind + "-" + side, kind + ":" + side + ":" + trigger, 200)
            for kind, side, trigger in (
                ("STOP_MARKET", "SELL", "59000"),
                ("STOP_MARKET", "BUY", "61000"),
                ("TAKE_PROFIT_MARKET", "SELL", "61000"),
                ("TAKE_PROFIT_MARKET", "BUY", "59000"),
                ("STOP", "SELL", "59000"),
                ("STOP", "BUY", "61000"),
                ("TAKE_PROFIT", "SELL", "61000"),
                ("TAKE_PROFIT", "BUY", "59000"),
            )
        ),
    ),
}


def cases(group: str) -> tuple[FidelityCase, ...]:
    citation, values = _SPEC[group]
    return tuple(
        FidelityCase(label, value, expected, citation) for label, value, expected in values
    )


def all_cases() -> tuple[FidelityCase, ...]:
    return tuple(case for group in _SPEC for case in cases(group))
