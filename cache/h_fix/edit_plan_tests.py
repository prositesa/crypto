import pathlib


def sub(path: str, old: str, new: str, count: int = 1) -> None:
    p = pathlib.Path(path)
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == count, (path, old[:70], s.count(old))
    s = s.replace(old, new)
    p.write_bytes(s.encode("utf-8"))


P = "tests/unit/ctl/test_market_plan.py"
sub(
    P,
    """PAGES_PER_SYMBOL = 14
\"\"\"The watch tier: 1m, 3m, 5m, 30m and 1d one page each, 15m six pages, 1h two, 4h one.\"\"\"
""",
    """PAGES_PER_SYMBOL = 14
\"\"\"The watch tier: 1m, 3m, 5m, 30m and 1d one page each, 15m six pages, 1h two, 4h one.\"\"\"
EARLY_SPACING_S = 10
\"\"\"The reconciler may read a host this often when a silent real-time top asks for an early proof
(hardening finding H4-F1); the plan counts it, an upper estimate.\"\"\"
VERIFY_INTERVAL_S = 60


def passes(seconds: int, interval_s: int) -> int:
    \"\"\"Runs at the start and every ``interval_s`` in a window of ``seconds``.\"\"\"
    return 1 + (seconds - 1) // interval_s


def unused_early_reads(seconds: int) -> int:
    \"\"\"The book reads of both hosts the plan counts for early proofs beyond the regular ones.\"\"\"
    return 2 * (passes(seconds, EARLY_SPACING_S) - passes(seconds, VERIFY_INTERVAL_S))
""",
)
sub(
    P,
    """        "This command makes about 106 REST requests (weight 324) and opens 4 read-only public "
        "WebSocket connections for 60 seconds. No key. No order.\"""",
    """        "This command makes about 116 REST requests (weight 374) and opens 4 read-only public "
        "WebSocket connections for 60 seconds. No key. No order.\"""",
)
sub(
    P,
    """    listings = 2 * 1
    books = 2 * 5 + 2 * 5  # the check reads both books once, the reconciler once more at the start
    time = 1 + 8  # the check's own read and one round of eight probes
    schedule = 1 * 5
    snapshots = watched * 20
    history = watched * PAGES_PER_SYMBOL * 2
    assert plan.weight == listings + books + time + schedule + snapshots + history == 324
    requests = 2 + 4 + time + 1 + watched * (1 + PAGES_PER_SYMBOL)
    assert plan.requests == requests == 106""",
    """    listings = 2 * 1
    # the check reads both books once; the reconciler at the start and, for early proofs, up to
    # every 10 s: six passes in 60 s
    books = 2 * 5 + 2 * 6 * 5
    time = 1 + 8  # the check's own read and one round of eight probes
    schedule = 1 * 5
    snapshots = watched * 20
    history = watched * PAGES_PER_SYMBOL * 2
    assert plan.weight == listings + books + time + schedule + snapshots + history == 374
    requests = 2 + 2 * (1 + 6) + time + 1 + watched * (1 + PAGES_PER_SYMBOL)
    assert plan.requests == requests == 116""",
)
sub(
    P,
    """    one = check_plan(config(), seconds=1)
    sixty = check_plan(config(), seconds=60)
    assert one.requests == sixty.requests  # the reconciler's second pass is at 61 s
    assert check_plan(config(), seconds=61).requests == sixty.requests + 2 + 1  # + books, 1 probe""",
    """    one = check_plan(config(), seconds=1)
    ten = check_plan(config(), seconds=10)
    sixty = check_plan(config(), seconds=60)
    assert one.requests == ten.requests  # an early proof comes 10 s after a read at the soonest
    assert check_plan(config(), seconds=11).requests == ten.requests + 2  # both books once more
    assert check_plan(config(), seconds=61).requests == sixty.requests + 2 + 1  # + books, 1 probe""",
)
sub(
    P,
    """    calls = collections.Counter(call.name for call in wiring.rig.rest.calls)
    assert sum(calls.values()) == plan.requests
    assert wiring.exchange is not None
    weight = (
        calls["listing"] * 1
        + calls["time"] * 1
        + calls["schedule"] * 5
        + calls["book_tickers"] * 5
        + calls["depth"] * 20
        + sum(call.weight for call in wiring.exchange.calls)
    )
    assert weight == plan.weight""",
    """    calls = collections.Counter(call.name for call in wiring.rig.rest.calls)
    # the quiet fake never asks for an early proof: the plan counts them as an upper estimate
    assert sum(calls.values()) == plan.requests - unused_early_reads(seconds)
    assert wiring.exchange is not None
    weight = (
        calls["listing"] * 1
        + calls["time"] * 1
        + calls["schedule"] * 5
        + calls["book_tickers"] * 5
        + calls["depth"] * 20
        + sum(call.weight for call in wiring.exchange.calls)
    )
    assert weight == plan.weight - 5 * unused_early_reads(seconds)""",
)
sub(
    P,
    """    actual = len(wiring.rig.rest.calls)
    assert plan.requests <= actual <= plan.requests + 5  # the fake sends no kline frames: re-reads""",
    """    actual = len(wiring.rig.rest.calls)
    regular = plan.requests - unused_early_reads(90)  # no early proof was asked on the quiet fake
    assert regular <= actual <= regular + 5  # the fake sends no kline frames: re-reads""",
)
print("ok")
