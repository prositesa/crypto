"""Preserve source6 and add the two independent guard oracles in test epoch7."""
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
target = HERE / 'candidates-v7'
assert not target.exists()
shutil.copytree(HERE / 'candidates-v6', target)
path = target / 'tests/unit/ctl/test_native_quality_producer.py'
extra = '''


def test_wildcard_refusal_precedes_raw_and_clock_without_burning_last_winner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    before = _native(world)
    world.source._controller._close(
        world.source, _SourceFamily.QUALITY, ("*",), MarketControlKind.QUALITY_CLOSED,
    )
    called = []

    def forbidden(_owner: object) -> Any:
        called.append(True)
        pytest.fail("wildcard refusal followed raw or clock work")

    monkeypatch.setattr(bridge, "_NQ_CAPTURE", forbidden)
    monkeypatch.setattr(bridge, "_READ_BRACKET", forbidden)
    with pytest.raises(NativeQualityUnavailableError, match="wildcard is closed"):
        world.source.produce_native_quality()
    assert called == []
    assert _native(world).last_winner is before.last_winner
    assert _native(world).continuation is before.continuation


def test_native_controller_independently_refuses_wildcard_before_copy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    before = _native(world)
    world.source._controller._close(
        world.source, _SourceFamily.QUALITY, ("*",), MarketControlKind.QUALITY_CLOSED,
    )
    copied = []

    def forbidden(_value: object) -> Any:
        copied.append(True)
        pytest.fail("native wildcard update copied before independent controller guard")

    # Isolate the later guard only. All actual original producer/time/slot work
    # remains intact; no synthetic DTO or root is supplied to installation.
    monkeypatch.setattr(bridge, "_market_blocked", lambda *_args: False)
    monkeypatch.setattr(controller, "copy_native_quality_pass", forbidden)
    assert world.source.produce_native_quality() is None
    assert copied == []
    assert _native(world).last_winner is before.last_winner
    assert _native(world).continuation is before.continuation
    owned = world.repository._capture_root().market
    assert _market_blocked(owned, _SourceFamily.QUALITY, ("NATIVE_PASS",))
    assert _market_blocked(owned, _SourceFamily.QUALITY, ("PASS",))
'''
path.write_bytes(path.read_bytes() + extra.encode())
