from pathlib import Path
import ast,hashlib,json
p=Path(r'\\?\C:\Users\NSDAA\CRYPTO\.cache\p6-full-closure\native-execution-prerequisites-20261107\native-paper-entry-preflight-v1\nonempty-recovery-v1\s0b-replay-index-v1\work-lifetime-refusal-v1\market-child\expiry-outcome\prewrite-stale-repair-v1\clock-publication-remedy-v1\genuine-quote-statistics-producer-r14-v1')
freeze=json.loads((p/'ADAPTER_SOURCE_FREEZE_R1.json').read_text(encoding='utf-8'))
for row in freeze['files']:
 assert hashlib.sha256(Path(row['immutable_path']).read_bytes()).hexdigest()==row['sha256']
q=p/'adapter-candidate/src/trader/adapters/binance/market_client.py';s=q.read_text(encoding='utf-8');old='''    callbacks = tuple(original for _name, present, original in own if present) + tuple(
        original for _name, _slot, original in slots
    )''';new='''    callbacks = (
        ((value,) if type(value) in (FunctionType, MethodType) else ())
        + tuple(original for _name, present, original in own if present)
        + tuple(original for _name, _slot, original in slots)
    )''';assert s.count(old)==1;s=s.replace(old,new);old='''    venue = ContractVenue.USD_M
    snapshots = (''';new='''    venue = ContractVenue.USD_M
    clock_snapshot = capture(clock, ("monotonic_ns",))
    mono = clock.monotonic_ns
    snapshots = (''';assert s.count(old)==1;s=s.replace(old,new);old='''        capture(clock, ("monotonic_ns",)),
        capture(UsdMQuoteStatistics24h''';new='''        clock_snapshot,
        capture(mono, ("__call__",)),
        capture(UsdMQuoteStatistics24h''';assert s.count(old)==1;s=s.replace(old,new);assert s.count('return verify, clock.monotonic_ns, whole, refusal')==1;s=s.replace('return verify, clock.monotonic_ns, whole, refusal','return verify, mono, whole, refusal');q.write_bytes(s.encode())
q=p/'adapter-candidate/tests/unit/binance_market/test_quote_statistics_24h_observation.py';s=q.read_text(encoding='utf-8');assert s== (p/'adapter-delivery-r1/tests/unit/binance_market/test_quote_statistics_24h_observation.py').read_text(encoding='utf-8');s=s.replace('from decimal import Decimal','from datetime import datetime\nfrom decimal import Decimal').replace('from types import CodeType','from types import CodeType, FunctionType').replace('from trader_domain.clock import NS_PER_S','from trader_domain.clock import NS_PER_S, Clock');s+='''\n\n_PROPERTY_DONOR_CALLS: list[str] = []


class _PropertyClock:
    """Actual injected protocol Clock; its one getter returns original fixed callback DATA."""

    def __init__(self, original: Clock, mode: str) -> None:
        self._original = original
        self.mode = mode
        self.getter_calls = 0
        self.callback_calls = 0

        def read() -> int:
            self.callback_calls += 1
            return self._original.monotonic_ns()

        self._function = read

    @property
    def monotonic_ns(self) -> Callable[[], int]:
        self.getter_calls += 1
        return self._read if self.mode == "method" else self._function

    def _read(self) -> int:
        self.callback_calls += 1
        return self._original.monotonic_ns()

    def now_utc_ns(self) -> int:
        raise AssertionError("observed page must not read UTC")

    def now_utc(self) -> datetime:
        raise AssertionError("observed page must not read UTC")


def _property_client(market: LoopbackMarket, clock: Clock) -> BinanceMarketClient:
    """Use the SAME real original ReadClient/transport and budgets; no source origin is issued."""
    return BinanceMarketClient(
        market.client._client,
        budgets=market.budgets,
        clock=clock,
        exchange_now=market.client._exchange_now,
    )


def _property_method_donor(self: _PropertyClock) -> int:
    _PROPERTY_DONOR_CALLS.append("method")
    return self._original.monotonic_ns()


def _property_getter_donor(self: _PropertyClock) -> Callable[[], int]:
    _PROPERTY_DONOR_CALLS.append("getter")
    return self._read


def _property_function_donor_code(held: _PropertyClock) -> CodeType:
    def read() -> int:
        _PROPERTY_DONOR_CALLS.append("function")
        return held._original.monotonic_ns()

    return read.__code__


def _property_clock_subject(clock: _PropertyClock, mutation: str) -> tuple[FunctionType, CodeType]:
    if mutation == "getter":
        slot = vars(_PropertyClock)["monotonic_ns"]
        assert isinstance(slot, property)
        original = slot.fget
        donor = _property_getter_donor.__code__
    elif mutation == "method":
        original = clock._read.__func__
        donor = _property_method_donor.__code__
    else:
        original = clock._function
        donor = _property_function_donor_code(clock)
    assert isinstance(original, FunctionType)
    assert len(original.__code__.co_freevars) == len(donor.co_freevars)
    return original, donor


@pytest.mark.parametrize("mode", ["method", "function"])
def test_quote_statistics_property_clock_keeps_same_epoch_and_reads_getter_once(mode: str) -> None:
    async def body(market: LoopbackMarket) -> None:
        market.futures.route(PATH, lambda _: Reply(body=BODY))
        clock = _PropertyClock(market.rig.clock, mode)
        client = _property_client(market, clock)
        before = market.rig.clock.monotonic_ns()
        observed = await client.fetch_usdm_quote_statistics_24h_observed(symbol=SYMBOL)
        after = market.rig.clock.monotonic_ns()
        assert clock.getter_calls == 1
        assert clock.callback_calls == 1
        assert before <= observed.body_available_mono_ns <= observed.page_accepted_mono_ns <= after
        assert observed.body_sha256 == sha256(BODY).hexdigest()
        assert observed.statistics.symbol == SYMBOL
        assert len(market.futures.requests) == 1
        assert market.used() == 1
        assert market.coin_m.requests == []

    _scenario(body)


@pytest.mark.parametrize("mutation", ["getter", "method", "function"])
def test_quote_statistics_property_clock_callback_code_donor_is_not_called(
    mutation: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def body(market: LoopbackMarket) -> None:
        market.futures.route(PATH, lambda _: Reply(body=BODY))
        clock = _PropertyClock(market.rig.clock, "function" if mutation == "function" else "method")
        client = _property_client(market, clock)
        original, donor = _property_clock_subject(clock, mutation)
        _PROPERTY_DONOR_CALLS.clear()
        with monkeypatch.context() as patch:
            def replace() -> None:
                patch.setattr(original, "__code__", donor)

            with (
                _on_original_return(BinanceMarketClient._get_observed.__code__, replace) as hits,
                pytest.raises(MarketRestError, match="original callback metadata changed"),
            ):
                await client.fetch_usdm_quote_statistics_24h_observed(symbol=SYMBOL)
        assert hits == [1]
        assert _PROPERTY_DONOR_CALLS == []
        assert clock.getter_calls == 1
        assert clock.callback_calls == 0
        assert len(market.futures.requests) == 1
        restored = await client.fetch_usdm_quote_statistics_24h_observed(symbol=SYMBOL)
        assert clock.getter_calls == 2
        assert clock.callback_calls == 1
        assert restored.statistics.symbol == SYMBOL
        assert restored.page_accepted_mono_ns >= restored.body_available_mono_ns
        assert restored.body_sha256 == sha256(BODY).hexdigest()
        assert len(market.futures.requests) == 2
        assert market.used() == 2
        assert market.coin_m.requests == []

    _scenario(body)
''';q.write_bytes(s.encode());print('narrow CLOCK source+new5cases authored, old49 functions unchanged; no runtime')