"""Build reviewed source candidates; application requires separate --apply."""
import hashlib
import json
import sys
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
out = root/'.cache/p4-impl/R11/resume-20261019/mapped-economics-v1'
out.mkdir(exist_ok=True)
claim = json.loads((out.parent/'mapped-economics-claim-01a15df5.json').read_text())
changes = {}

def change(path, transform):
    raw = (root/path).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == claim[path], path
    text = raw.decode('utf-8').replace('\r\n', '\n')
    after = transform(text)
    assert after != text
    candidate = out/Path(path).name
    candidate.write_text(after, encoding='utf-8', newline='\n')
    changes[path] = {'before': claim[path], 'candidate': str(candidate),
                     'after': hashlib.sha256(candidate.read_bytes()).hexdigest()}

def sub(text, old, new, count=1):
    assert text.count(old) == count, (old, text.count(old), count)
    return text.replace(old, new)

def book(text):
    text = sub(text, '    AccountState,\n', '    AccountState,\n    CoinMatch,\n')
    marker = 'def coin_prices(inputs: RiskInputs) -> Mapping[str, CoinPrice]:\n'
    helper = '''def _instrument_identity(inputs: RiskInputs, spec: InstrumentRiskSpec) -> tuple[str, Decimal]:
    if not inputs.coin_mappings:
        # Preserve the original standalone R7 API; entry gates require a map.
        return _coin_of(spec.base_asset), Decimal(1)
    mapping = inputs.coin_mapping(spec.key)
    if (
        mapping is None
        or mapping.match is not CoinMatch.MATCHED
        or mapping.coin is None
        or mapping.reference_symbol is None
        or mapping.multiplier not in {Decimal(10**power) for power in range(7)}
    ):
        raise _failure(f"no confirmed coin identity for {spec.key}")
    multiplier = mapping.multiplier
    if multiplier is None:
        raise _failure(f"no confirmed unit multiplier for {spec.key}")
    if spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE and multiplier != 1:
        raise _failure("inverse settlement has no confirmed margin-coin unit translation")
    return _coin_of(mapping.coin), multiplier


def instrument_coin(inputs: RiskInputs, spec: InstrumentRiskSpec) -> str:
    """Resolve a consumed instrument's confirmed CoinKey without changing native units.

    A present mapping set never falls back to a raw base-asset name. Empty maps
    retain the standalone book API; they cannot pass the entry mapping gates.
    """
    return _instrument_identity(inputs, spec)[0]


'''
    text = sub(text, marker, helper+marker)
    text = sub(text, '''    each instrument whose base asset is the coin and whose quote is USD or a stable USD asset. The
    freshest sample wins; at the same moment the lower price (a coin is never valued high).''', '''    each confirmed instrument, divided by its original price-unit multiplier, whose quote is USD
    or a stable USD asset. Unconfirmed unused sources are ignored; a demanded asset still needs
    its own canonical price. The freshest sample wins, then the lower per-coin price.''')
    text = sub(text, '        price = CoinPrice(spec.base_asset, market.mark.index_price, market.mark.as_of_utc_ns)', '''        try:
            coin, multiplier = _instrument_identity(inputs, spec)
        except BookError:
            continue
        index = market.mark.index_price.scaleb(-multiplier.adjusted(), context=_EXACT)
        price = CoinPrice(coin, index, market.mark.as_of_utc_ns)''')
    text = sub(text, '    found: dict[str, CoinPrice] = {}', '    found: dict[str, tuple[CoinPrice, InstrumentKey]] = {}')
    text = sub(text, '        held = found.get(price.coin)', '        selected = found.get(price.coin)\n        held = None if selected is None else selected[0]')
    text = sub(text, '            found[price.coin] = price', '            found[price.coin] = (price, spec.key)')
    text = sub(text, 'def coin_prices(inputs: RiskInputs) -> Mapping[str, CoinPrice]:', 'def _coin_price_rows(inputs: RiskInputs) -> Mapping[str, tuple[CoinPrice, InstrumentKey]]:')
    marker = '\n\n@dataclass(frozen=True, slots=True, kw_only=True)\nclass BookTerms:'
    text = sub(text, marker, '''

def coin_prices(inputs: RiskInputs) -> Mapping[str, CoinPrice]:
    """Selected canonical per-coin prices, retaining original mark timestamps."""
    return MappingProxyType({coin: row[0] for coin, row in _coin_price_rows(inputs).items()})


def coin_price_sources(inputs: RiskInputs) -> Mapping[str, InstrumentKey]:
    """Exact sources selected by coin_prices; reading does not refresh their maps."""
    return MappingProxyType({coin: row[1] for coin, row in _coin_price_rows(inputs).items()})
'''+marker)
    text = sub(text, '    coin = _coin_of(spec.base_asset)', '    coin = instrument_coin(inputs, spec)', 2)
    return text

def evaluate(text):
    text = sub(text, '    cap_headroom,\n', '    cap_headroom,\n    coin_price_sources,\n    coin_prices,\n    instrument_coin,\n')
    text = sub(text, '''    def mappings(self) -> None:
        for key in sorted(self.keys):''', '''    def mappings(self) -> None:
        keys = self.keys | {row.key for row in self.inputs.reservations} | {
            row.key for account in self.inputs.accounts for row in account.working_entries
        }
        assets = {pool.asset for account in self.inputs.accounts for pool in account.pools}
        prices = coin_price_sources(self.inputs)
        keys.update(prices[asset] for asset in assets - {"USDT", "USDC", "USD1", "U"} if asset in prices)
        for key in sorted(keys):''')
    start = '''        rows = [
            (row.mark.as_of_utc_ns, row.mark.index_price)
            for row in self.inputs.markets
            if row.mark is not None
            and (spec := self.inputs.instrument(row.key)) is not None
            and spec.base_asset == asset
        ]
        _require(bool(rows))
        at, index = min(rows, key=lambda row: (-row[0], row[1]))
        _require(0 <= self.inputs.now_utc_ns - at <= self.policy.book_terms.max_price_age_ns)
        return Fraction(amount) * Fraction(index)'''
    after = '''        price = _present(coin_prices(self.inputs).get(asset))
        _require(
            0 <= self.inputs.now_utc_ns - price.as_of_utc_ns
            <= self.policy.book_terms.max_price_age_ns
        )
        return Fraction(amount) * Fraction(price.index_price)'''
    text = sub(text, start, after)
    text = sub(text, 'row.underlying == self.spec.base_asset', 'row.underlying == instrument_coin(self.inputs, self.spec)')
    text = sub(text, 'coin=self.spec.base_asset,', 'coin=instrument_coin(self.inputs, self.spec),')
    return text

def verify(text):
    marker = '        return account\n\n    def _fresh(self, at: int, age: int | None) -> bool:\n'
    helper = '''    def _identity(self, spec: InstrumentRiskSpec) -> tuple[str, Fraction]:
        # Independent of the evaluator/book helpers: original mapping only.
        mapping = _known(self.inputs.coin_mapping(spec.key))
        _require(mapping.match is CoinMatch.MATCHED)
        coin = _known(mapping.coin)
        _require(mapping.reference_symbol is not None)
        multiplier = _f(mapping.multiplier)
        _require(multiplier in {Fraction(10**power) for power in range(7)})
        _require(spec.quantity_unit is not QuantityUnit.CONTRACT_INVERSE or multiplier == 1)
        return coin, multiplier

    def _coin(self, spec: InstrumentRiskSpec) -> str:
        return self._identity(spec)[0]

'''
    text = sub(text, marker, '        return account\n\n'+helper+'    def _fresh(self, at: int, age: int | None) -> bool:\n')
    marker = '    def _quality(self) -> None:\n'
    mapping_checks = '''    def _extra_mappings(self) -> None:
        # Mapping-only dependencies must not become entry quality/depth gates.
        keys = {row.key for row in self.inputs.reservations}
        keys.update(row.key for account in self.inputs.accounts for row in account.working_entries)
        assets = {pool.asset for account in self.inputs.accounts for pool in account.pools} - _STABLE
        selected: dict[str, tuple[int, Fraction, InstrumentKey]] = {}
        for market in self.inputs.markets:
            spec = self.inputs.instrument(market.key)
            mapping = self.inputs.coin_mapping(market.key)
            if (
                spec is None or market.mark is None or spec.quote_asset not in _STABLE | {"USD"}
                or mapping is None or mapping.match is not CoinMatch.MATCHED
                or mapping.coin is None or mapping.reference_symbol is None
                or mapping.multiplier not in {Decimal(10**power) for power in range(7)}
                or (spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE and mapping.multiplier != 1)
            ):
                continue
            coin = mapping.coin
            at = market.mark.as_of_utc_ns
            price = _f(market.mark.index_price) / _f(mapping.multiplier)
            old = selected.get(coin)
            if old is None or at > old[0] or (at == old[0] and price < old[1]):
                selected[coin] = (at, price, market.key)
        keys.update(selected[asset][2] for asset in assets if asset in selected)
        for key in keys:
            self._mapping(key)

'''
    text = sub(text, marker, mapping_checks+marker)
    text = sub(text, '        self._operating()\n        self._quality()', '        self._operating()\n        self._extra_mappings()\n        self._quality()')
    text = sub(text, '''            at = market.mark.as_of_utc_ns
            price = _f(market.mark.index_price)
            old = self.indexes.get(spec.base_asset)
            if old is None or at > old[0] or (at == old[0] and price < old[1]):
                self.indexes[spec.base_asset] = (at, price)''', '''            try:
                coin, multiplier = self._identity(spec)
            except (ValueError, TypeError, ArithmeticError):
                continue
            at = market.mark.as_of_utc_ns
            price = _f(market.mark.index_price) / multiplier
            old = self.indexes.get(coin)
            if old is None or at > old[0] or (at == old[0] and price < old[1]):
                self.indexes[coin] = (at, price)''')
    text = sub(text, 'self.spec.base_asset', 'self._coin(self.spec)', 7)
    text = sub(text, 'spec.base_asset', 'self._coin(spec)', 3)
    return text

change('src/trader_domain/risk_book.py', book)
change('src/trader_domain/risk_evaluate.py', evaluate)
change('src/trader_domain/risk_verify.py', verify)
(out/'source-candidates.json').write_text(json.dumps(changes, indent=2)+'\n')
if '--apply' in sys.argv:
    for path, row in changes.items():
        assert hashlib.sha256((root/path).read_bytes()).hexdigest() == row['before']
        (root/path).write_bytes(Path(row['candidate']).read_bytes())
print(json.dumps(changes, indent=2))
