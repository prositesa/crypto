"""MON rules flag a float where the field's name says money, and allow floats for ratios."""

import pytest

from tests.architecture.rules.money import is_money_name, name_tokens, scan_money_floats
from tests.architecture.rules.sources import rules_of, scan_text

DECIMAL = "from decimal import Decimal\n"

VIOLATING: list[tuple[str, str, set[str]]] = [
    ("price field", "price: float\n", {"MON-1"}),
    ("quantity in a class", "class Order:\n    quantity: float\n", {"MON-1"}),
    ("quoted annotation", "qty: 'float'\n", {"MON-1"}),
    ("optional float", "balance: float | None = None\n", {"MON-1"}),
    ("list of floats", "prices: list[float]\n", {"MON-1"}),
    (
        "typing.Optional",
        "from typing import Optional\namount: Optional[float]\n",
        {"MON-1"},
    ),
    (
        "Annotated float",
        "from typing import Annotated\nprice: Annotated[float, 'unit']\n",
        {"MON-1"},
    ),
    ("pydantic confloat", "from pydantic import confloat\nfee: confloat(gt=0)\n", {"MON-1"}),
    ("argument", "def f(price: float) -> None: ...\n", {"MON-1"}),
    ("keyword-only argument", "def f(*, notional: float | None = None) -> None: ...\n", {"MON-1"}),
    ("variadic argument", "def f(*prices: float) -> None: ...\n", {"MON-1"}),
    ("async argument", "async def f(equity: float) -> None: ...\n", {"MON-1"}),
    ("return of a money function", "def mid_price() -> float: ...\n", {"MON-1"}),
    ("camel case name", "class P:\n    unitPrice: float\n", {"MON-1"}),
    (
        "attribute target",
        "class P:\n    def __init__(self) -> None:\n        self.equity: float = 0.0\n",
        {"MON-1", "MON-2"},
    ),
    ("float literal", "price = 1.5\n", {"MON-2"}),
    ("Decimal annotation, float default", DECIMAL + "fee: Decimal = 0.1\n", {"MON-2"}),
    ("keyword float literal", "make(price=1.5)\n", {"MON-2"}),
    ("float() of money", "total = float(price)\n", {"MON-3"}),
    ("float() of an attribute", "total = float(order.quantity)\n", {"MON-3"}),
    ("Decimal from float literal", DECIMAL + "x = Decimal(0.1)\n", {"MON-4"}),
    ("Decimal from float()", DECIMAL + "x = Decimal(float(y))\n", {"MON-4"}),
    ("decimal.Decimal from float", "import decimal\nx = decimal.Decimal(1.5)\n", {"MON-4"}),
]

CLEAN: list[tuple[str, str]] = [
    ("decimal price", DECIMAL + "price: Decimal\n"),
    ("decimal default", DECIMAL + "quantity: Decimal = Decimal('0')\n"),
    ("equity fraction", "equity_fraction: float\n"),
    ("risk fraction of equity", "risk_fraction_of_equity: float = 0.01\n"),
    ("fee rate", "fee_rate: float\n"),
    ("pnl in R", "pnl_r: float\n"),
    ("slippage bps", "slippage_bps: float\n"),
    ("margin ratio", "margin_ratio: float\n"),
    ("confidence", "confidence: float\n"),
    ("score", "score: float = 0.5\n"),
    ("probability of a price move", "price_move_probability: float\n"),
    ("a duration", "timeout_s: float\n"),
    ("an integer precision", "price_precision: int\n"),
    ("a timestamp", "ts_utc_ns: int\n"),
    (
        "decimal argument and float weight",
        DECIMAL + "def f(price: Decimal, weight: float) -> Decimal: ...\n",
    ),
    ("Decimal from a string", DECIMAL + "x = Decimal('0.1')\n"),
    ("Decimal from an int", DECIMAL + "x = Decimal(1)\n"),
    ("float of a duration", "x = float(timeout)\n"),
    ("keyword float for a ratio", "make(fee_rate=0.001)\n"),
    ("return of a ratio function", "def hit_ratio() -> float: ...\n"),
]


@pytest.mark.parametrize(
    ("source", "rules"), [case[1:] for case in VIOLATING], ids=[case[0] for case in VIOLATING]
)
def test_violating_snippet_is_flagged(source: str, rules: set[str]) -> None:
    assert rules_of(scan_text(scan_money_floats, source)) == rules


@pytest.mark.parametrize("source", [case[1] for case in CLEAN], ids=[case[0] for case in CLEAN])
def test_clean_snippet_is_not_flagged(source: str) -> None:
    assert scan_text(scan_money_floats, source) == []


@pytest.mark.parametrize(
    ("name", "tokens"),
    [
        ("price", {"price"}),
        ("unit_price", {"unit", "price"}),
        ("unitPrice", {"unit", "price"}),
        ("HTTPPrice", {"http", "price"}),
        ("fee_rate_bps", {"fee", "rate", "bps"}),
    ],
)
def test_name_tokens(name: str, tokens: set[str]) -> None:
    assert name_tokens(name) == tokens


def test_money_name_needs_a_money_token_and_no_ratio_token() -> None:
    assert is_money_name("entry_price")
    assert is_money_name("walletBalance")
    assert not is_money_name("price_ratio")
    assert not is_money_name("leverage")
    assert not is_money_name("")
