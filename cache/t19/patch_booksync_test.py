from pathlib import Path

p = Path("tests/unit/marketdata/test_book_sync_core.py")
s = p.read_text(encoding="utf-8")
old = "def test_restart_books_builds_everything_again_without_charging_the_allowance() -> None:"
new = '''@pytest.mark.parametrize("kind", ["depth", "book_top"])
def test_a_sink_failure_withdraws_the_book_of_that_symbol_and_no_other(kind: str) -> None:
    """Concurrency review F6: a bug in the sink path rebuilds the book and keeps the link."""
    world = synced_pair()
    world.advance(10)
    other = next(symbol for symbol in world.sync.symbols() if symbol != BTC)
    world.sync.on_sink_failure(kind, BTC)
    assert state_of(world) is BookState.DESYNC
    assert world.sync.counters.desyncs == {"INVALID": 1}
    assert state_of(world, other) is BookState.SYNCED


def test_a_sink_failure_for_a_symbol_without_a_book_is_harmless() -> None:
    world = synced()
    world.sync.on_sink_failure("depth", "SOLUSDT")  # not watched here: nothing happens
    assert state_of(world) is BookState.SYNCED
    assert world.sync.counters.desyncs == {}


def test_restart_books_builds_everything_again_without_charging_the_allowance() -> None:'''
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
