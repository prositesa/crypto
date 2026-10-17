from pathlib import Path

p = Path("tests/contract/stream/loopback_kit.py")
s = p.read_text(encoding="utf-8")
old = "def run[T](coroutine: Awaitable[T]) -> T:"
new = '''QUIET_POLLS = 3
QUIET_GUARD_S = 10.0


async def settled_value(read: Callable[[], int], poll_s: float = 0.1) -> int:
    """The value of ``read()`` once it has not changed for ``QUIET_POLLS`` polls in a row.

    A count that grows while something is being buffered has no fixed time at which it stops: a
    slow machine takes longer. The tests that bound a buffer wait for the count to settle instead
    of sleeping for a guessed time (review finding F3: a 0.3 s sleep failed 6 of 6 runs under
    ``python -X dev -X tracemalloc=10``). A count that never settles within ``QUIET_GUARD_S`` is a
    failure.
    """
    previous = read()
    steady = 0
    for _ in range(round(QUIET_GUARD_S / poll_s)):
        await asyncio.sleep(poll_s)
        current = read()
        steady = steady + 1 if current == previous else 0
        previous = current
        if steady >= QUIET_POLLS:
            return current
    raise AssertionError("the count never settled")


def run[T](coroutine: Awaitable[T]) -> T:'''
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")

p = Path("tests/contract/stream/test_ws_transport_live.py")
s = p.read_text(encoding="utf-8")
old = '''            blaster = asyncio.create_task(blast())
            await asyncio.sleep(FLOW_CONTROL_WAIT_S)  # nobody reads: the library stops reading
            assert not blaster.done()  # the server is held back by flow control, not buffered
            assert sent * SIXTEEN_KIB < TWO_MIB
            blocked_at = sent
            await asyncio.sleep(0.05)
            assert sent == blocked_at  # and it stays held back
'''
new = '''            blaster = asyncio.create_task(blast())
            blocked_at = await settled_value(lambda: sent)  # nobody reads: the count stops growing
            assert not blaster.done()  # the server is held back by flow control, not buffered
            assert blocked_at * SIXTEEN_KIB < TWO_MIB
            await asyncio.sleep(FLOW_CONTROL_WAIT_S)
            assert sent == blocked_at  # and it stays held back
'''
assert s.count(old) == 1
s = s.replace(old, new, 1)
old = "    run,\n    settings_for,\n    subscribe,\n    transport_closing,\n)"
new = "    run,\n    settings_for,\n    settled_value,\n    subscribe,\n    transport_closing,\n)"
assert s.count(old) == 1
s = s.replace(old, new, 1)
old = "FLOW_CONTROL_WAIT_S = 0.3\n"
new = "FLOW_CONTROL_WAIT_S = 0.1\n"
assert s.count(old) == 1
s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8", newline="\n")
