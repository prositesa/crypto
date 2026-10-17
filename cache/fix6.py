from pathlib import Path

p = Path("src/trader/admin/ctl/market.py")
s = p.read_text(encoding="utf-8")


def sub(old: str, new: str, count: int = 1) -> None:
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


start = s.index("async def collect_universe_facts(")
end = s.index("def universe_report(")
new_block = '''@dataclass(frozen=True, slots=True)
class UniverseRun:
    """What ``market universe`` read: the facts the listing checks judge, and the reads that failed.

    ``failures`` holds one ``(what, sentence)`` pair for every read that did not give an answer
    (the sentence starts with the fault, for example ``UNREACHABLE: ...``, or says that the read was
    not made after the exchange limited this IP address).
    """

    facts: MarketFacts
    failures: tuple[tuple[str, str], ...]


async def collect_universe_facts(runtime: MarketRuntime, clock: Clock) -> UniverseRun:
    """Read the two listings, the exchange time and the two books; the hub is NOT started.

    A read that fails (or is not made after a 429 or a 418) is a ``RestRead`` with the sentence of
    the failure, so the checks say UNKNOWN for it. The pictures of the hub (health, diagnostics) are
    those of a hub that never ran; they hold zeros, which the listing checks do not look at.
    """
    reader = RestReader()
    rest = runtime.rest
    listings: dict[ContractVenue, RestRead[Listing]] = {}
    for venue in _VENUES:
        listings[venue] = await reader.read(partial(rest.fetch_listing, venue))
    server_time = await reader.read(rest.fetch_server_time)
    books: dict[ContractVenue, RestRead[BookTopBatch]] = {}
    for venue in _VENUES:
        books[venue] = await reader.read(partial(rest.fetch_book_tickers, venue))
    reads: list[tuple[str, RestRead[Any]]] = [
        *((f"{venue.value} listing", listings[venue]) for venue in _VENUES),
        ("exchange time", server_time),
        *((f"{venue.value} bookTicker", books[venue]) for venue in _VENUES),
    ]
    hub = runtime.hub
    facts = MarketFacts(
        observed_s=0.0,
        created_utc_ns=clock.now_utc_ns(),
        exchange_ms=server_time.value,
        first_message_deadline_ms=runtime.policy.first_msg_deadline_ms,
        ready=False,
        ready_missing=(),
        watch=WatchFacts(requested=(), watched=()),
        clock=None,
        usdm_listing=listings[ContractVenue.USD_M].value,
        coinm_listing=listings[ContractVenue.COIN_M].value,
        usdm_book=books[ContractVenue.USD_M],
        coinm_book=books[ContractVenue.COIN_M],
        connections=(),
        verdicts=(),
        global_verdict=hub.view.global_verdict(),
        health=hub.health(),
        diagnostics=hub.diagnostics(),
    )
    return UniverseRun(
        facts=facts,
        failures=tuple((what, read.failure) for what, read in reads if read.value is None),
    )


'''
s = s[:start] + new_block + s[end:]
sub(
    """            facts = await collect_universe_facts(runtime, ctx.clock)
        report = universe_report(facts)
        for line in universe_report_lines(facts, report, families=arguments.families):""",
    """            run = await collect_universe_facts(runtime, ctx.clock)
        report = universe_report(run.facts)
        for line in universe_report_lines(
            run.facts, report, families=arguments.families, failures=run.failures
        ):""",
)
sub("from typing import TYPE_CHECKING, Final\n", "from typing import TYPE_CHECKING, Any, Final\n")
p.write_text(s, encoding="utf-8", newline="\n")

p = Path("src/trader/admin/ctl/market_render.py")
s = p.read_text(encoding="utf-8")
old_start = s.index("def hold_off_lines(")
old_end = s.index("def verdict_block(")
new_hold = '''def hold_off_lines(facts: MarketFacts, reads: Sequence[str] = ()) -> list[str]:
    """Tell the person how long to hold off when the exchange limited or banned this IP (SAFE-03).

    A new run starts with no memory of a ban, so the only protection is this notice. It appears when
    a read of the command (``reads`` are the sentences of its failed reads) or of the hub was
    answered 429 or 418, when a read was not made because of that, or when the shared pool says it
    is throttled or banned.
    """
    sentences = [
        *reads,
        facts.usdm_book.failure,
        facts.coinm_book.failure,
        *facts.diagnostics.universe.failures,
        *facts.diagnostics.reconcile.failures,
    ]
    pool = facts.health.rest_pool
    banned = bool(pool and pool.banned) or any(
        text.startswith(MarketRestFault.BANNED.value) for text in sentences
    )
    throttled = bool(pool and pool.throttled) or any(
        text.startswith(MarketRestFault.THROTTLED.value) for text in sentences
    )
    skipped = any(text.startswith(NOT_ATTEMPTED) for text in sentences)
    if not (banned or throttled or skipped):
        return []
    if banned:
        what, status = "banned", f"HTTP {HTTP_BANNED}"
    elif throttled:
        what, status = "limited", f"HTTP {HTTP_THROTTLED}"
    else:
        what, status = "limited or banned", f"HTTP {HTTP_THROTTLED} or {HTTP_BANNED}"
    window = throttled and not banned
    minimum = THROTTLE_DEFAULT_S if window else BAN_MINIMUM_S
    reason = (
        "the request-weight window is 60 s, BX-RL-01"
        if window
        else "a ban lasts from 2 minutes to 3 days, BX-RL-03"
    )
    lines = ["", "WAIT BEFORE RUNNING AGAIN"]
    lines += wrapped(
        f"The exchange {what} this IP address ({status}). Do not run any command that contacts "
        f"the exchange again for at least {minimum} s ({reason}). If the next run is refused too, "
        "wait longer."
    )
    lines += wrapped(
        "This program does not remember the wait between runs: a new run starts with no ban in "
        "memory and would send requests into it."
    )
    return lines


'''
s = s[:old_start] + new_hold + s[old_end:]
s = s.replace(
    "_LIMITING_FAULTS: Final = (MarketRestFault.THROTTLED.value, MarketRestFault.BANNED.value)\n", ""
)
s = s.replace(
    "from trader.sys.marketcheck.facts import ConnectionFacts, MarketFacts, RestRead\n",
    "from trader.sys.marketcheck.facts import ConnectionFacts, MarketFacts, RestRead\n"
    "from trader.sys.marketcheck.runner import NOT_ATTEMPTED\n",
)
old_start = s.index("def notes_block(")
old_end = s.index("def universe_report_lines(")
new_notes = '''def notes_block(facts: MarketFacts, failures: Sequence[tuple[str, str]] = ()) -> list[str]:
    """Rows that are not what they seem, and every read that failed with the reason."""
    notes = [f"{what} {NOT_READ}: {sentence}" for what, sentence in failures]
    for venue in _VENUES:
        listing, book = facts.listing_of(venue), facts.book_of(venue)
        if listing is not None and listing.skipped_symbols:
            notes.append(
                f"{venue.value}: {len(listing.skipped_symbols)} symbols are listed but cannot be "
                f"read: {_names(listing.skipped_symbols)}"
            )
        notes += _book_notes(venue, listing, book, facts.exchange_ms)
    if facts.exchange_ms is None:
        notes.append("expired delivery rows cannot be told apart from unknown ones")
    if not notes:
        return []
    lines = ["NOTES"]
    for note in notes:
        lines += wrapped(f"- {note}", hanging=INDENT + "  ")
    return lines


'''
s = s[:old_start] + new_notes + s[old_end:]
s = s.replace(
    """def universe_report_lines(
    facts: MarketFacts, report: PreflightReport, *, families: frozenset[ContractFamily]
) -> list[str]:""",
    """def universe_report_lines(
    facts: MarketFacts,
    report: PreflightReport,
    *,
    families: frozenset[ContractFamily],
    failures: Sequence[tuple[str, str]] = (),
) -> list[str]:""",
)
s = s.replace("        notes_block(facts),\n", "        notes_block(facts, failures),\n")
# the universe report: hold-off with the sentences of the failed reads
tail = s.index("def universe_report_lines(")
head, rest = s[:tail], s[tail:]
rest = rest.replace(
    "    lines += hold_off_lines(facts)\n",
    "    lines += hold_off_lines(facts, [sentence for _, sentence in failures])\n",
)
s = head + rest
p.write_text(s, encoding="utf-8", newline="\n")
