import re
from pathlib import Path


def replace_function(text: str, name: str, new_source: str) -> str:
    start = text.index(f"def {name}(")
    match = re.search(r"\n\n\n(?=def |# ---|class |@)", text[start:])
    end = start + match.start() if match else len(text)
    return text[:start] + new_source.rstrip("\n") + text[end:]


# ---- test_market_real_wiring.py ------------------------------------------------------------------
p = Path("tests/unit/ctl/test_market_real_wiring.py")
s = p.read_text(encoding="utf-8")

s = replace_function(
    s,
    "test_both_transports_are_closed_when_the_block_ends_and_even_when_it_fails",
    '''def test_both_transports_are_closed_when_the_block_ends_and_even_when_it_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: dict[str, Any] = {}
    real_http, real_streams = wiring_module.create_transport, wiring_module.create_stream_transport

    def http_factory(*args: Any, **kwargs: Any) -> Any:
        created["http"] = real_http(*args, **kwargs)
        return created["http"]

    def stream_factory(*args: Any, **kwargs: Any) -> Any:
        created["streams"] = real_streams(*args, **kwargs)
        return created["streams"]

    monkeypatch.setattr(wiring_module, "create_transport", http_factory)
    monkeypatch.setattr(wiring_module, "create_stream_transport", stream_factory)

    async def main() -> None:
        with loopback_rig() as rig:
            with pytest.raises(RuntimeError, match="boom"):
                async with loopback_wiring(rig).runtime(SystemClock()):
                    raise RuntimeError("boom")
            target = StreamTarget(NEVER_CONNECTED[StreamHost.FSTREAM], StreamRoute.PUBLIC)
            with pytest.raises(StreamClosedError):
                await created["streams"].connect(target, None)
            assert created["http"] is not None

    asyncio.run(main())
    gc.collect()
''',
)
s = replace_function(
    s,
    "test_the_stream_transport_may_name_the_two_stream_hosts_and_nothing_else",
    '''def test_the_stream_transport_may_name_the_two_stream_hosts_and_nothing_else(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: list[StreamSettings] = []
    real = wiring_module.create_stream_transport

    def spy(settings: StreamSettings, *args: Any, **kwargs: Any) -> Any:
        created.append(settings)
        return real(settings, *args, **kwargs)

    monkeypatch.setattr(wiring_module, "create_stream_transport", spy)

    async def main() -> None:
        async with BinanceMarketWiring.production().runtime(SystemClock()) as runtime:
            assert not runtime.hub.running

    asyncio.run(main())
    gc.collect()
    assert len(created) == 1
    assert created[0].allowed_origins == {
        PRODUCTION_FUTURES_STREAM_ORIGIN,
        PRODUCTION_COIN_M_STREAM_ORIGIN,
    }
    assert created[0].allow_plaintext_loopback is False
    assert created[0].compression is True
    assert created[0].trust_anchor_file is None
''',
)
s = replace_function(
    s,
    "test_the_http_transport_may_name_the_two_futures_hosts_and_nothing_else",
    '''def test_the_http_transport_may_name_the_two_futures_hosts_and_nothing_else(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[Any] = []
    real = wiring_module.create_transport

    def spy(kind: Any, settings: Any, *args: Any, **kwargs: Any) -> Any:
        seen.append((kind, settings))
        return real(kind, settings, *args, **kwargs)

    monkeypatch.setattr(wiring_module, "create_transport", spy)

    async def main() -> None:
        async with BinanceMarketWiring.production().runtime(SystemClock()):
            pass

    asyncio.run(main())
    gc.collect()
    ((kind, settings),) = seen
    assert kind is TransportKind.HTTPX2
    assert set(settings.allowed_origins) == {PRODUCTION_FUTURES_ORIGIN, PRODUCTION_COIN_M_ORIGIN}
    assert settings.allow_plaintext_loopback is False
''',
)
s = s.replace(
    "    assert all(isinstance(value, float) and 0.0 <= value < 1.0 for value in draws)\n",
    "    assert all(0.0 <= value < 1.0 for value in draws)\n",
)
s = s.replace(
    "            fake.route(path, lambda _request, body=body: Reply(body=body))\n",
    "            fake.route(path, fixed(body))\n",
)
s = s.replace(
    "def serve_the_captured_bodies(rig: LoopbackRig) -> None:",
    '''def fixed(body: bytes) -> Route:
    """A route that answers HTTP 200 with ``body``."""
    return lambda _request: Reply(body=body)


def serve_the_captured_bodies(rig: LoopbackRig) -> None:''',
)
s = s.replace(
    "from tests.unit.binance_read.fake_exchange import Reply\n",
    "from tests.unit.binance_read.fake_exchange import Reply, Route\n",
)
p.write_text(s, encoding="utf-8", newline="\n")

# ---- test_market_render.py -----------------------------------------------------------------------
p = Path("tests/unit/ctl/test_market_render.py")
s = p.read_text(encoding="utf-8")
old = "        diagnostics=make_diagnostics(clock_estimate=None) if False else facts.diagnostics,\n"
assert s.count(old) == 1
s = s.replace(old, "")
s = s.replace("    make_diagnostics,\n", "")
p.write_text(s, encoding="utf-8", newline="\n")

# ---- test_market_entry.py ------------------------------------------------------------------------
p = Path("tests/unit/ctl/test_market_entry.py")
s = p.read_text(encoding="utf-8")
s = s.replace(
    '    monkeypatch.setattr(entry.CommandContext, "create", forbidden)\n',
    '    monkeypatch.setattr(CommandContext, "create", forbidden)\n',
)
s = s.replace(
    "from trader.admin.ctl.market_plan import universe_plan\n",
    "from trader.admin.ctl.market_plan import universe_plan\nfrom trader.admin.vault.commands import CommandContext\n",
)
p.write_text(s, encoding="utf-8", newline="\n")

# ---- test_market_commands.py ---------------------------------------------------------------------
p = Path("tests/unit/ctl/test_market_commands.py")
s = p.read_text(encoding="utf-8")
s = replace_function(
    s,
    "test_an_error_inside_the_run_closes_the_hub_and_the_transports",
    '''def test_an_error_inside_the_run_closes_the_hub_and_the_transports(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class BoomError(Exception):
        pass

    async def explode(runtime: object, plan: object, seconds: object) -> MarketFacts:
        del runtime, plan, seconds
        raise BoomError

    monkeypatch.setattr(market, "collect_market_facts", explode)
    wiring = make_wiring()
    result = run_market_ctl(CHECK, wiring)
    assert result.code == EXIT_NOT_RUN
    assert "unexpected BoomError" in result.stderr
    assert wiring.events[-1] == "closed"
    assert not wiring.rig.hub.running
''',
)
p.write_text(s, encoding="utf-8", newline="\n")
