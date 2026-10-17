from pathlib import Path

p = Path("tests/unit/marketdata/test_book_sync_core.py")
s = p.read_text(encoding="utf-8")
old = '''    world = synced_pair()
    world.advance(10)
    other = next(symbol for symbol in world.sync.symbols() if symbol != BTC)
    world.sync.on_sink_failure(kind, BTC)
    assert state_of(world) is BookState.DESYNC
    assert world.sync.counters.desyncs == {"INVALID": 1}
    assert state_of(world, other) is BookState.SYNCED
'''
new = '''    world = synced_pair()
    world.advance(10)
    other_before = state_of(world, ETH)
    world.sync.on_sink_failure(kind, BTC)
    assert state_of(world) is BookState.DESYNC
    assert world.sync.counters.desyncs == {"INVALID": 1}
    assert state_of(world, ETH) is other_before  # the other book is left alone
'''
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
