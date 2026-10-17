"""MV1 scratch: tests/unit/risk/test_intent_schema.py for the v2 id, the segment and the reference
symbol (exact replacements, LF kept)."""

from pathlib import Path

p = Path("tests/unit/risk/test_intent_schema.py")
s = p.read_bytes().decode("utf-8")
reps = [
    (
        """fixed. The id is the golden vector of GLOSSARY 2.13, checked against an independent encoder (the
RFC 4648 base32 of the standard library, re-lettered to the Crockford alphabet).
\"\"\"""",
        """fixed. The id is the golden vector of GLOSSARY 2.13, checked against an independent encoder (the
RFC 4648 base32 of the standard library, re-lettered to the Crockford alphabet). Since the
multi-venue task MV1 the id is version 2: the canonical object holds ``venue`` (the listing
segment); the version 1 vector of the same intent was ``ti_NYXJT73P47Z0ZTAMGW56VMAGS2`` (recorded in
.cache/mv-impl/MV1/note.txt). The brains' scope is asked with the reference symbol.
\"\"\"""",
    ),
    (
        """from trader_domain.contract_family import ContractFamily
""",
        """from trader_domain.contract_family import ContractFamily, ContractVenue
""",
    ),
    (
        """from trader_domain.risk_records import plain_object

GOLDEN_KEY_TEXT: Final = (
    '{"action":"ENTER_LONG","book":"PAPER","leg":0,"strategy_version_id":"brk_vol@v1.2#9f3a1c22",'
    '"symbol":"BTCUSDT","target_ref":"NONE","trade_ref":"NEW",'
    '"trigger_ref":"opp_01JC0000000000000000000000","v":1}'
)
GOLDEN_ID: Final = "ti_NYXJT73P47Z0ZTAMGW56VMAGS2"
""",
        """from trader_domain.risk_records import plain_object
from trader_domain.venues import InstrumentKey

GOLDEN_KEY_TEXT: Final = (
    '{"action":"ENTER_LONG","book":"PAPER","leg":0,"strategy_version_id":"brk_vol@v1.2#9f3a1c22",'
    '"symbol":"BTCUSDT","target_ref":"NONE","trade_ref":"NEW",'
    '"trigger_ref":"opp_01JC0000000000000000000000","v":2,"venue":"USD_M"}'
)
GOLDEN_ID: Final = "ti_J02WC314PP7HE3S7PNVZS58E0F"
\"\"\"Version 2 (multi-venue task MV1), re-pinned once; version 1 was ti_NYXJT73P47Z0ZTAMGW56VMAGS2.\"\"\"
RETIRED_V1_ID: Final = "ti_NYXJT73P47Z0ZTAMGW56VMAGS2"
""",
    ),
    (
        """    text = json.dumps({"v": 1, **key}, sort_keys=True, separators=(",", ":"))
    rfc = base64.b32encode""",
        """    text = json.dumps({"v": 2, **key}, sort_keys=True, separators=(",", ":"))
    rfc = base64.b32encode""",
    ),
    (
        """        ("symbol", "btcusdt"),
        ("strategy_version_id", "brk_vol@v1.2"),""",
        """        ("symbol", "btcusdt"),
        ("venue", "SPOT"),
        ("venue", None),
        ("reference_symbol", "BTC-USDT"),
        ("reference_symbol", "btcusdt"),
        ("reference_symbol", None),
        ("strategy_version_id", "brk_vol@v1.2"),""",
    ),
    (
        """def test_the_golden_intent_id() -> None:
    key = _key_fields(make_intent())
    text = json.dumps({"v": 1, **key}, sort_keys=True, separators=(",", ":"))
    assert text == GOLDEN_KEY_TEXT
    assert _oracle_id(key) == GOLDEN_ID
    assert make_intent().intent_id == GOLDEN_ID
    assert trade_intent_id(make_intent().intent_key) == GOLDEN_ID""",
        """def test_the_golden_intent_id() -> None:
    key = _key_fields(make_intent())
    text = json.dumps({"v": 2, **key}, sort_keys=True, separators=(",", ":"))
    assert text == GOLDEN_KEY_TEXT
    assert _oracle_id(key) == GOLDEN_ID
    assert make_intent().intent_id == GOLDEN_ID
    assert trade_intent_id(make_intent().intent_key) == GOLDEN_ID
    assert GOLDEN_ID != RETIRED_V1_ID


def test_the_retired_version_1_vector_is_the_old_object_without_the_venue() -> None:
    \"\"\"The re-pin changed the id only by the version and the venue (GLOSSARY 2.13).\"\"\"
    key = {name: value for name, value in _key_fields(make_intent()).items() if name != "venue"}
    text = json.dumps({"v": 1, **key}, sort_keys=True, separators=(",", ":"))
    rfc = base64.b32encode(hashlib.sha256(text.encode("ascii")).digest()).decode("ascii")
    v1 = "ti_" + rfc.rstrip("=").translate(str.maketrans(RFC_4648, CROCKFORD))[:26]
    assert v1 == RETIRED_V1_ID
    assert set(IntentKey.model_fields) - set(key) == {"venue"}""",
    ),
    (
        """        ("symbol", "ETHUSDT"),
        ("action", "ENTER_SHORT"),
        ("trigger_ref", "evt_01JC0000000000000000000000"),
    ],
)
def test_every_key_field_changes_the_id(name: str, value: str) -> None:""",
        """        ("symbol", "ETHUSDT"),
        ("venue", "BYBIT_LINEAR"),
        ("venue", "COIN_M"),
        ("action", "ENTER_SHORT"),
        ("trigger_ref", "evt_01JC0000000000000000000000"),
    ],
)
def test_every_key_field_changes_the_id(name: str, value: str) -> None:""",
    ),
    (
        """def test_size_prices_decision_and_time_do_not_change_the_id() -> None:
    other = make_intent(
        entry_price="80000.0",
        sizing={"basis": "NOTIONAL_FRACTION", "value": "0.1"},
        decision_id=f"dec_{'1' * 26}",
        created_utc_ns=1,
        raw_confidence="0.9",
    )
    assert other.intent_id == GOLDEN_ID""",
        """def test_size_prices_decision_and_time_do_not_change_the_id() -> None:
    other = make_intent(
        entry_price="80000.0",
        sizing={"basis": "NOTIONAL_FRACTION", "value": "0.1"},
        decision_id=f"dec_{'1' * 26}",
        created_utc_ns=1,
        raw_confidence="0.9",
        reference_symbol="XBTUSDT",
    )
    assert other.intent_id == GOLDEN_ID


def test_the_same_decision_on_two_segments_is_two_intents() -> None:
    \"\"\"BTCUSDT on USD-M and on Bybit linear (multi-venue task MV1): two ids, two instruments.\"\"\"
    usd_m = make_intent()
    bybit = make_intent(venue="BYBIT_LINEAR")
    okx = make_intent(venue="OKX_SWAP", symbol="BTC-USDT-SWAP")
    assert len({usd_m.intent_id, bybit.intent_id, okx.intent_id}) == 3
    assert usd_m.instrument_key == InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
    assert bybit.instrument_key == InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT")
    assert okx.instrument_key == InstrumentKey(ContractVenue.OKX_SWAP, "BTC-USDT-SWAP")
    assert {usd_m.reference_symbol, bybit.reference_symbol, okx.reference_symbol} == {"BTCUSDT"}
    assert okx.intent_id == _oracle_id(_key_fields(okx))""",
    ),
    (
        """def test_a_non_ascii_symbol_is_hashed_escaped() -> None:
    intent = make_intent(symbol="币安人生USDT")""",
        """def test_a_non_ascii_symbol_is_hashed_escaped() -> None:
    intent = make_intent(symbol="币安人生USDT", reference_symbol="币安人生USDT")
    assert intent.reference_symbol == "币安人生USDT\"""",
    ),
]
for old, new in reps:
    assert s.count(old) == 1, old[:80]
    s = s.replace(old, new)
p.write_bytes(s.encode("utf-8"))
print("ok")

ADDED = '''

def _scoped(**scope: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "symbols": [],
        "clusters": [],
        "families": [],
        "excluded_symbols": [],
        "sides": ["LONG"],
    }
    return {**base, **scope}


def test_the_scope_is_asked_with_the_reference_symbol_never_the_venue_symbol() -> None:
    """Multi-venue task MV1 (mutation M1-2): the brains write reference symbols, so an intent
    routed to OKX BTC-USDT-SWAP or to Bybit SHIB1000USDT is covered by a scope of BTCUSDT or
    1000SHIBUSDT, and never by a scope that names the venue symbol."""
    long, short = PositionDirection.LONG, PositionDirection.SHORT
    crypto = ContractFamily.CRYPTO_PERPETUAL
    okx = make_intent(venue="OKX_SWAP", symbol="BTC-USDT-SWAP")
    assert okx.authority_covers(crypto, long)
    assert not okx.authority_covers(crypto, short)
    by_venue_symbol = make_intent(
        venue="OKX_SWAP",
        symbol="BTC-USDT-SWAP",
        authority_scope=_scoped(symbols=["BTC-USDT-SWAP"]),
    )
    assert not by_venue_symbol.authority_covers(crypto, long)
    bybit = make_intent(
        venue="BYBIT_LINEAR",
        symbol="SHIB1000USDT",
        reference_symbol="1000SHIBUSDT",
        authority_scope=_scoped(symbols=["1000SHIBUSDT"]),
    )
    assert bybit.authority_covers(crypto, long)
    bybit_by_venue_symbol = make_intent(
        venue="BYBIT_LINEAR",
        symbol="SHIB1000USDT",
        reference_symbol="1000SHIBUSDT",
        authority_scope=_scoped(symbols=["SHIB1000USDT"]),
    )
    assert not bybit_by_venue_symbol.authority_covers(crypto, long)
    excluded = make_intent(
        venue="OKX_SWAP",
        symbol="BTC-USDT-SWAP",
        authority_scope=_scoped(families=["CRYPTO_PERPETUAL"], excluded_symbols=["BTCUSDT"]),
    )
    assert not excluded.authority_covers(crypto, long)
    manual = make_intent(
        origin="MANUAL",
        decision_id=None,
        authority_ref=None,
        authority_kind=None,
        authority_valid_until_utc_ns=None,
        authority_scope=None,
    )
    assert not manual.authority_covers(crypto, long)
'''
s = p.read_bytes().decode("utf-8")
s = s.rstrip("\n") + "\n" + ADDED
p.write_bytes(s.encode("utf-8"))
print("appended")
