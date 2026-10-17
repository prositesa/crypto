def edit(path, pairs):
    s = open(path, encoding="utf-8", newline="").read()
    for old, new in pairs:
        assert old in s, (path, old[:70])
        s = s.replace(old, new, 1)
    open(path, "w", encoding="utf-8", newline="").write(s)


edit(
    "src/trader/marketdata/book_sync.py",
    [
        (
            '"""Create the entry of ``target`` in ``generation``: nothing serves, nothing is built yet."""',
            '"""Create the entry of ``target`` in ``generation``: nothing serves or is built yet."""',
        ),
    ],
)
edit(
    "tests/unit/marketdata/bookkit.py",
    [
        (
            "as the ingest path would, moves the clock, asks ``poll`` what is due and answers the requests itself,\nso every decision is visible and no task runs.",
            "as the ingest path would, moves the clock, asks ``poll`` what is due and answers the requests\nitself, so every decision is visible and no task runs.",
        ),
        (
            "    def feed(\n        self,\n        symbol: str,",
            "    def feed(  # noqa: PLR0913 - mirrors the fields of a depth event plus its connection\n        self,\n        symbol: str,",
        ),
        (
            '"""Move the clock in small steps until a request for ``symbol`` is due; (request, seconds)."""',
            '"""Move the clock in small steps until a request for ``symbol`` is due: (request, seconds)."""'.replace("small steps until a request for ``symbol`` is due: (request, seconds)", "steps until a request for ``symbol`` is due: (request, seconds)"),
        ),
        (
            '"""Bring the books of several symbols to SYNCED (one straddling event, one snapshot each)."""',
            '"""Bring several books to SYNCED (one straddling event and one snapshot each)."""',
        ),
    ],
)
edit(
    "tests/unit/marketdata/bookrig.py",
    [
        (
            "the make-before-break hook; a ``SnapshotScheduler`` serves the snapshot requests from a scripted REST\nport; a book that is withdrawn together with most others asks the supervisor to restart the link.",
            "the make-before-break hook; a ``SnapshotScheduler`` serves the snapshot requests from a scripted\nREST port; a book that is withdrawn together with most others asks the supervisor to restart the\nlink.",
        ),
        (
            "def depth_frame(\n    symbol: str,",
            "def depth_frame(  # noqa: PLR0913 - mirrors the fields of a depth frame\n    symbol: str,",
        ),
    ],
)
edit(
    "tests/unit/marketdata/test_book_sync_core.py",
    [
        (
            "Everything runs on a manual clock with no task: a test feeds depth events and book tops as the ingest\npath would, asks ``poll`` what is due and answers the snapshot requests itself. The rules checked are\nthe ones of the plan: the snapshot is requested only when the link is live AND an event is buffered\n(or after five quiet seconds), events that arrive before the response stay buffered, a snapshot older\nthan the buffer is fetched again, a break withdraws the book and the policy rations the rebuild.",
            "Everything runs on a manual clock with no task: a test feeds depth events and book tops as the\ningest path would, asks ``poll`` what is due and answers the snapshot requests itself. The rules\nchecked are the ones of the plan: the snapshot is requested only when the link is live AND an event\nis buffered (or after five quiet seconds), events that arrive before the response stay buffered, a\nsnapshot older than the buffer is fetched again, a break withdraws the book and the policy rations\nthe rebuild.",
        ),
        (
            "    assert view.complete_bid and view.complete_ask  # 5 levels < the 1000 asked for: known entirely",
            "    # 5 levels < the 1000 asked for: both sides are known entirely\n    assert view.complete_bid\n    assert view.complete_ask",
        ),
        ('match="book.max_symbols"', 'match=r"book\\.max_symbols"'),
        (
            'def _failure():  # type: ignore[no-untyped-def]\n    from trader.marketdata.link import LinkFailure, LinkFailureKind\n\n    return LinkFailure(LinkFailureKind.NETWORK, "test")',
            'def _failure() -> LinkFailure:\n    return LinkFailure(LinkFailureKind.NETWORK, "test")',
        ),
        (
            "from trader.marketdata.book_sync import (",
            "from trader.marketdata.link import LinkFailure, LinkFailureKind\nfrom trader.marketdata.book_sync import (",
        ),
    ],
)
edit(
    "tests/unit/marketdata/test_book_sync_generations.py",
    [
        ("from trader_domain.market_quality import BookFacts\n", ""),
        (
            "    facts: BookFacts | None = world.sync.facts(symbol, world.now)\n    assert facts is not None",
            "    facts = world.sync.facts(symbol, world.now)\n    assert facts is not None",
        ),
        (
            'def _failure():  # type: ignore[no-untyped-def]\n    from trader.marketdata.link import LinkFailure, LinkFailureKind\n\n    return LinkFailure(LinkFailureKind.NETWORK, "test")',
            'def _failure() -> LinkFailure:\n    return LinkFailure(LinkFailureKind.NETWORK, "test")',
        ),
        (
            "def test_events_of_a_replacement_connection_are_built_in_parallel_and_the_store_switches_on_commit() -> (\n    None\n):",
            "def test_a_replacement_builds_in_parallel_and_the_store_switches_on_commit() -> None:",
        ),
        (
            '    def broken(link: str, generation: int, symbols: tuple[str, ...]) -> None:\n        raise RuntimeError("bug in the sink")',
            '    def broken(link: str, generation: int, symbols: tuple[str, ...]) -> None:\n        del link, generation, symbols\n        raise RuntimeError("bug in the sink")',
        ),
        (
            "from trader.marketdata.book_sync import (",
            "from trader.marketdata.link import LinkFailure, LinkFailureKind\nfrom trader.marketdata.book_sync import (",
        ),
    ],
)
p = "tests/unit/marketdata/test_book_sync_generations.py"
s = open(p, encoding="utf-8", newline="").read()
s = s.replace("    from tests.unit.marketdata.bookkit import MANY\n\n", "")
s = s.replace("from tests.unit.marketdata.bookkit import (\n", "from tests.unit.marketdata.bookkit import (\n    MANY,\n", 1)
open(p, "w", encoding="utf-8", newline="").write(s)
edit(
    "tests/unit/marketdata/test_book_sync_replay.py",
    [
        ("    from dataclasses import replace\n\n", ""),
        (
            "    assert facts is not None and facts.state is BookState.DESYNC  # withdrawn, rebuild under way",
            "    assert facts is not None\n    assert facts.state is BookState.DESYNC  # withdrawn, rebuild under way",
        ),
        ("import pytest\n", "from dataclasses import replace\n\nimport pytest\n"),
    ],
)
edit(
    "tests/unit/marketdata/test_resync.py",
    [
        (
            "Never a retry loop and never a silent book: the seventh rebuild in an hour is refused and the refusal\nsays until when;",
            "Never a retry loop and never a silent book: the seventh rebuild in an hour is refused and the\nrefusal says until when;",
        ),
        (
            "def ask(policy: ResyncPolicy, symbol: str, now: int, books: int = 25):  # type: ignore[no-untyped-def]",
            "def ask(policy: ResyncPolicy, symbol: str, now: int, books: int = 25) -> ResyncDecision:",
        ),
        ("    ResyncPolicy,\n    ResyncSettings,", "    ResyncDecision,\n    ResyncPolicy,\n    ResyncSettings,"),
    ],
)
edit(
    "tests/unit/marketdata/test_settings.py",
    [
        (
            '"""Chunk A hand-off H2-F5: limit 5 with 10 levels can never join, limit 10 turns THIN at once."""',
            '"""Chunk A hand-off H2-F5: limit 5 with 10 levels never joins, limit 10 turns THIN at once."""',
        ),
    ],
)
edit(
    "tests/unit/marketdata/test_snapshots.py",
    [
        (
            "most, a refusal of the shared budget holds every request until the budget says so (and nobody loops),",
            "most, a refusal of the shared budget holds every request until the budget says so (and nobody\nloops),",
        ),
    ],
)
print("patched")
