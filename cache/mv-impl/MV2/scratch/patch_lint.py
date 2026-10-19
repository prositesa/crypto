"""MV2 scratch: the ruff and mypy findings of the first tool run, fixed one by one."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


def patch(relative: str, pairs: list[tuple[str, str]]) -> None:
    path = ROOT / relative
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        assert text.count(old) == 1, (relative, text.count(old), old[:100])
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8", newline="\n")


# --- src/trader/config/keys.py: a docstring line of 101 characters
patch(
    "src/trader/config/keys.py",
    [
        (
            "    their documented defaults. The multi-venue task MV2 (2026-10-16) added ``MV_KEYS``: the four\n"
            "    class C ``map.*`` keys of the coin map (AI reach NEVER). A later phase adds the keys it owns here\n",
            "    their documented defaults. The multi-venue task MV2 (2026-10-16) added ``MV_KEYS``: the\n"
            "    four class C ``map.*`` keys of the coin map (AI reach NEVER). A later phase adds the keys it\n"
            "    owns here\n",
        )
    ],
)

# --- src/trader_domain/coin_map.py: runtime type checks through object-typed values
patch(
    "src/trader_domain/coin_map.py",
    [
        (
            '''    def __post_init__(self) -> None:
        """Refuse a listing of the wrong types."""
        if not isinstance(self.key, InstrumentKey) or not isinstance(self.family, ContractFamily):
            raise TypeError("a listing has an instrument key and a contract family")
        if not isinstance(self.coin_text, str) or not isinstance(self.quote, str):
            raise TypeError("a listing's coin field and quote are text")
        if not isinstance(self.trading, bool) or not isinstance(self.special_treatment, bool):
            raise TypeError("a listing's trading and special-treatment flags are booleans")
''',
            '''    def __post_init__(self) -> None:
        """Refuse a listing of the wrong types."""
        _require(self.key, InstrumentKey, "a listing has an instrument key")
        _require(self.family, ContractFamily, "a listing has a contract family")
        _require(self.coin_text, str, "a listing's coin field is text")
        _require(self.quote, str, "a listing's quote is text")
        _require(self.trading, bool, "a listing's trading flag is a boolean")
        _require(self.special_treatment, bool, "a listing's special-treatment flag is a boolean")
''',
        ),
        (
            '''        for value, least in ((self.confirm_reads, _MIN_CONFIRM_READS), (self.confirm_gap_s, 1)):
            if not isinstance(value, int) or isinstance(value, bool) or value < least:
                raise ValueError("a confirmation needs two reads and a gap of a second at least")
''',
            '''        for given, least in ((self.confirm_reads, _MIN_CONFIRM_READS), (self.confirm_gap_s, 1)):
            value: object = given
            if not isinstance(value, int) or isinstance(value, bool) or value < least:
                raise ValueError("a confirmation needs two reads and a gap of a second at least")
''',
        ),
        (
            '''        if not isinstance(self.key, InstrumentKey) or not isinstance(self.reason, MatchReason):
            raise TypeError("an entry has an instrument key and a reason")
''',
            '''        _require(self.key, InstrumentKey, "an entry has an instrument key")
        _require(self.reason, MatchReason, "an entry has a reason")
''',
        ),
        (
            '''        if (
            not isinstance(self.multiplier, Decimal)
            or not self.multiplier.is_finite()
            or self.multiplier != self.multiplier.to_integral_value()
            or int(self.multiplier) not in _MULTIPLIERS
        ):
            raise ValueError("a multiplier is 1 or a power of ten of the grammar")
''',
            '''        multiplier: object = self.multiplier
        if (
            not isinstance(multiplier, Decimal)
            or not multiplier.is_finite()
            or multiplier != multiplier.to_integral_value()
            or int(multiplier) not in _MULTIPLIERS
        ):
            raise ValueError("a multiplier is 1 or a power of ten of the grammar")
''',
        ),
        (
            '''        if not isinstance(self.special_treatment, bool) or not isinstance(self.tradfi, bool):
            raise TypeError("special treatment and TradFi are booleans")
''',
            '''        _require(self.special_treatment, bool, "special treatment is a boolean")
        _require(self.tradfi, bool, "TradFi is a boolean")
''',
        ),
        (
            '''        for other_coin, other_reference in comparators:
            if other_reference is None:
                continue
            other_mark''',
            '''        for other_coin, other_reference in comparators:
            other_mark''',
        ),
        (
            '''def _check_time(value: object, what: str) -> int:''',
            '''def _require(value: object, kind: type, message: str) -> None:
    """Raise ``TypeError(message)`` unless ``value`` is a ``kind`` (a bool is no int here)."""
    if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
        raise TypeError(message)


def _check_time(value: object, what: str) -> int:''',
        ),
    ],
)

# --- src/trader_domain/venue_keys.py
patch(
    "src/trader_domain/venue_keys.py",
    [
        (
            '    PASS = "PASS"\n',
            '    PASS = "PASS"  # noqa: S105 - a verdict name, not a credential\n',
        ),
        (
            "def _bybit_rights(\n    facts: BybitKeyFacts, read_only: bool | None, found: list[KeyFinding]\n)",
            "def _bybit_rights(\n    facts: BybitKeyFacts, found: list[KeyFinding], *, read_only: bool | None\n)",
        ),
        (
            "    rights, others = _bybit_rights(facts, read_only, found)\n",
            "    rights, others = _bybit_rights(facts, found, read_only=read_only)\n",
        ),
    ],
)
venue_keys = (ROOT / "src/trader_domain/venue_keys.py").read_text(encoding="utf-8")
for number, line in enumerate(venue_keys.splitlines(), 1):
    if len(line) > 100:
        print("venue_keys long line", number, line)

# --- src/trader_domain/binance_keys.py
patch(
    "src/trader_domain/binance_keys.py",
    [
        (
            "def _flag_finding(flag: _Flag, value: bool | None, stance: _Stance) -> KeyFinding | None:",
            "def _flag_finding(flag: _Flag, stance: _Stance, *, value: bool | None) -> KeyFinding | None:",
        ),
        (
            "if (item := _flag_finding(flag, flag.read(restrictions), stances[flag])) is not None",
            "if (item := _flag_finding(flag, stances[flag], value=flag.read(restrictions)))\n        is not None",
        ),
    ],
)

# --- tests/unit/venues/coin_support.py: the pseudo-random walks
patch(
    "tests/unit/venues/coin_support.py",
    [
        (
            "    rng = random.Random(seed)\n    price = Decimal(start)\n",
            "    rng = random.Random(seed)  # noqa: S311 - a reproducible test series, not a secret\n"
            "    price = Decimal(start)\n",
        ),
        (
            "    rng = random.Random(seed)\n    factor = Decimal(ratio)\n",
            "    rng = random.Random(seed)  # noqa: S311 - a reproducible test series, not a secret\n"
            "    factor = Decimal(ratio)\n",
        ),
    ],
)

# --- tests/unit/venues/test_coin_map.py
coin_tests = ROOT / "tests/unit/venues/test_coin_map.py"
text = coin_tests.read_text(encoding="utf-8")
text = text.replace(
    'assert near_power_of_ten(Decimal("102"), Decimal(1), dev) == 2',
    "assert near_power_of_ten(Decimal(102), Decimal(1), dev) == 2",
)
text = text.replace('with pytest.raises(ValueError, match="0.5"):', 'with pytest.raises(ValueError, match=r"0\\.5"):')
text = text.replace(
    "[Fraction(b) / Fraction(a) - 1 for a, b in zip(first, first[1:], strict=False)]",
    "[Fraction(b) / Fraction(a) - 1 for a, b in pairwise(first)]",
)
text = text.replace(
    "[Fraction(b) / Fraction(a) - 1 for a, b in zip(second, second[1:], strict=False)]",
    "[Fraction(b) / Fraction(a) - 1 for a, b in pairwise(second)]",
)
text = text.replace(
    'CoinListing(row.key, "AAA", "USDT", ContractFamily.CRYPTO_PERPETUAL, 1, False)  # type: ignore[arg-type]',
    "CoinListing(\n"
    "            key=row.key,\n"
    '            coin_text="AAA",\n'
    '            quote="USDT",\n'
    "            family=ContractFamily.CRYPTO_PERPETUAL,\n"
    "            trading=1,  # type: ignore[arg-type]\n"
    "            special_treatment=False,\n"
    "        )",
)
text = text.replace(
    """def test_a_policy_outside_its_ranges_is_refused(change: dict[str, object]) -> None:
    with pytest.raises(ValueError):
""",
    """def test_a_policy_outside_its_ranges_is_refused(change: dict[str, object]) -> None:
    with pytest.raises(ValueError, match=r"lies in|a confirmation needs|above zero"):
""",
)
text = text.replace(
    "from collections import Counter\n",
    "from collections import Counter\nfrom itertools import pairwise\n",
)
text = text.replace(
    """def record(segment: ContractVenue, symbol: str, base: str, **sizes: Decimal) -> ContractRecord:
""",
    """def record(
    segment: ContractVenue,
    symbol: str,
    base: str,
    *,
    contract_size: Decimal | None = None,
    contract_value: Decimal | None = None,
) -> ContractRecord:
""",
)
text = text.replace(
    """        max_price=Decimal(0),
        **sizes,
    )
""",
    """        max_price=Decimal(0),
        contract_size=contract_size,
        contract_value=contract_value,
    )
""",
)
text = text.replace(
    "    reference_venue = {\n",
    "    reference_venue: dict[tuple[str | None, bool], VenueId] = {\n",
)
coin_tests.write_text(text, encoding="utf-8", newline="\n")

# --- tests/unit/venues/test_venue_keys.py
key_tests = ROOT / "tests/unit/venues/test_venue_keys.py"
text = key_tests.read_text(encoding="utf-8")
text = text.replace(
    '''def binance_expected(values: dict[str, bool | None], model: ExchangeKeyModel) -> set[Row]:
    """The Binance table, written out from SECURITY SC-D03 and the answer of 2026-10-10."""
    full = model is FULL
    out: set[Row] = set()

    def unsaid(field: str, scope: FindingScope) -> None:
        out.add((KeyReason.NOT_REPORTED, UNKNOWN, scope, NAME[field]))

    for field, scope, reason in (''',
    '''def unsaid(field: str, scope: FindingScope) -> Row:
    return (KeyReason.NOT_REPORTED, UNKNOWN, scope, NAME[field])


def binance_expected(values: dict[str, bool | None], model: ExchangeKeyModel) -> set[Row]:
    """The Binance table, written out from SECURITY SC-D03 and the answer of 2026-10-10."""
    full = model is FULL
    out = binance_funds_expected(values, full=full)
    out |= binance_trading_expected(values, model)
    if model.is_single_key:
        out.add((KeyReason.SINGLE_KEY_MODEL, WARN, KEY, model.value))
    return out


def binance_funds_expected(values: dict[str, bool | None], *, full: bool) -> set[Row]:
    """Withdrawals, the two transfers and portfolio margin."""
    out: set[Row] = set()
    for field, scope, reason in (''',
)
text = text.replace(
    '''        if values[field] is None:
            unsaid(field, scope)
        elif values[field]:
            out.add((reason, FAIL, scope, NAME[field]))
    universal = values["permits_universal_transfer"]
    if universal is None:
        unsaid("permits_universal_transfer", FUNDS)
    elif universal:''',
    '''        if values[field] is None:
            out.add(unsaid(field, scope))
        elif values[field]:
            out.add((reason, FAIL, scope, NAME[field]))
    universal = values["permits_universal_transfer"]
    if universal is None:
        out.add(unsaid("permits_universal_transfer", FUNDS))
    elif universal:''',
)
text = text.replace(
    '''            else (KeyReason.TRANSFER_ENABLED, FAIL, FUNDS, NAME["permits_universal_transfer"])
        )
    for field in ("enable_spot_and_margin_trading", "enable_margin"):
        if values[field] is None:
            unsaid(field, KEY)''',
    '''            else (KeyReason.TRANSFER_ENABLED, FAIL, FUNDS, NAME["permits_universal_transfer"])
        )
    return out


def binance_trading_expected(values: dict[str, bool | None], model: ExchangeKeyModel) -> set[Row]:
    """Spot and margin, margin, futures, options and FIX."""
    full = model is FULL
    out: set[Row] = set()
    for field in ("enable_spot_and_margin_trading", "enable_margin"):
        if values[field] is None:
            out.add(unsaid(field, KEY))''',
)
text = text.replace(
    '''    futures = values["enable_futures"]
    if futures is None:
        unsaid("enable_futures", KEY)''',
    '''    futures = values["enable_futures"]
    if futures is None:
        out.add(unsaid("enable_futures", KEY))''',
)
text = text.replace(
    '''                else (KeyReason.PERMISSION_NOT_ALLOWED, FAIL, KEY, NAME[field])
            )
    if model.is_single_key:
        out.add((KeyReason.SINGLE_KEY_MODEL, WARN, KEY, model.value))
    return out
''',
    '''                else (KeyReason.PERMISSION_NOT_ALLOWED, FAIL, KEY, NAME[field])
            )
    return out
''',
)
# the full-product Bybit property: one drawn case instead of eight arguments
text = text.replace(
    '''@settings(max_examples=300, deadline=None)
@given(
    read_only=st.sampled_from((0, 1, 2, None)),
    groups=st.sampled_from(list(TRADE_GROUPS)),
    wallet=st.sampled_from(wallets()),
    other=st.sampled_from(list(OTHER_GROUPS)),
    fix=st.sampled_from(TRI),
    uta=st.sampled_from((1, 0, None)),
    ips=st.sampled_from(list(IPS)),
    expiry=st.sampled_from(list(EXPIRY)),
)
def test_the_bybit_halves_compose_over_the_full_product(
    read_only: int | None,
    groups: str,
    wallet: tuple[str, ...],
    other: str,
    fix: bool | None,
    uta: int | None,
    ips: str,
    expiry: str,
) -> None:
''',
    '''BYBIT_CASE: Final = st.tuples(
    st.sampled_from((0, 1, 2, None)),
    st.sampled_from(list(TRADE_GROUPS)),
    st.sampled_from(wallets()),
    st.sampled_from(list(OTHER_GROUPS)),
    st.sampled_from(TRI),
    st.sampled_from((1, 0, None)),
    st.sampled_from(list(IPS)),
    st.sampled_from(list(EXPIRY)),
)


@settings(max_examples=300, deadline=None)
@given(case=BYBIT_CASE)
def test_the_bybit_halves_compose_over_the_full_product(
    case: tuple[int | None, str, tuple[str, ...], str, bool | None, int | None, str, str],
) -> None:
    read_only, groups, wallet, other, fix, uta, ips, expiry = case
''',
)
text = text.replace(
    '''    found: list[str | None] = [None, "", "trade,,read_only", " trade", "Trade", "no_withdraw"]
    for flags in itertools.product((True, False), repeat=len(TOKENS)):
        found.append(",".join(t for t, on in zip(TOKENS, flags, strict=True) if on))
    return found
''',
    '''    found: list[str | None] = [None, "", "trade,,read_only", " trade", "Trade", "no_withdraw"]
    found.extend(
        ",".join(t for t, on in zip(TOKENS, flags, strict=True) if on)
        for flags in itertools.product((True, False), repeat=len(TOKENS))
    )
    return found
''',
)
text = text.replace(
    '''        if not indices or any(i not in {0, 1, 2} for i in indices) and 1 not in indices:
            one_way = None
        elif any(i in {1, 2} for i in indices):
            one_way = False
        else:
            one_way = True
''',
    '''        one_way: bool | None = None
        if indices and any(i in {1, 2} for i in indices):
            one_way = False
        elif indices and all(i == 0 for i in indices):
            one_way = True
''',
)
text = re.sub(r"(\S)  # type: ignore\[arg-type\]\n", r"\1\n", text)
key_tests.write_text(text, encoding="utf-8", newline="\n")
for number, line in enumerate(text.splitlines(), 1):
    if len(line) > 100:
        print("test_venue_keys long line", number, line)
print("patched")
