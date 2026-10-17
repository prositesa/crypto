from pathlib import Path

p = Path("src/trader/admin/ctl/market_render.py")
s = p.read_text(encoding="utf-8")


def sub(old: str, new: str, count: int = 1) -> None:
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


sub("from trader.sys.marketcheck.runner import NOT_ATTEMPTED\n", "")
sub(
    "def hold_off_lines(facts: MarketFacts, reads: Sequence[str] = ()) -> list[str]:",
    "def hold_off_lines(\n    facts: MarketFacts, reads: Sequence[str] = (), *, limited: bool = False\n) -> list[str]:",
)
sub(
    """    answered 429 or 418, when a read was not made because of that, or when the shared pool says it
    is throttled or banned.
    \"\"\"""",
    """    answered 429 or 418, when a read was not made because of that (``limited``, or a book that was
    not attempted), or when the shared pool says it is throttled or banned.
    \"\"\"""",
)
sub(
    "    skipped = any(text.startswith(NOT_ATTEMPTED) for text in sentences)\n",
    "    skipped = limited or not (facts.usdm_book.attempted and facts.coinm_book.attempted)\n",
)
sub(
    """    failures: Sequence[tuple[str, str]] = (),
) -> list[str]:""",
    """    failures: Sequence[tuple[str, str]] = (),
    limited: bool = False,
) -> list[str]:""",
)
sub(
    "    lines += hold_off_lines(facts, [sentence for _, sentence in failures])\n",
    "    lines += hold_off_lines(facts, [sentence for _, sentence in failures], limited=limited)\n",
)
p.write_text(s, encoding="utf-8", newline="\n")

p = Path("src/trader/admin/ctl/market.py")
s = p.read_text(encoding="utf-8")
sub(
    """    facts: MarketFacts
    failures: tuple[tuple[str, str], ...]
""",
    """    facts: MarketFacts
    failures: tuple[tuple[str, str], ...]
    limited: bool
""",
)
sub(
    """    (the sentence starts with the fault, for example ``UNREACHABLE: ...``, or says that the read was
    not made after the exchange limited this IP address).
    \"\"\"""",
    """    (the sentence starts with the fault, for example ``UNREACHABLE: ...``, or says that the read was
    not made after the exchange limited this IP address); ``limited`` is True when it did.
    \"\"\"""",
)
sub(
    "        failures=tuple((what, read.failure) for what, read in reads if read.value is None),\n    )",
    "        failures=tuple((what, read.failure) for what, read in reads if read.value is None),\n"
    "        limited=reader.limited,\n    )",
)
sub(
    "            run.facts, report, families=arguments.families, failures=run.failures\n",
    "            run.facts,\n            report,\n            families=arguments.families,\n            failures=run.failures,\n            limited=run.limited,\n",
)
p.write_text(s, encoding="utf-8", newline="\n")
