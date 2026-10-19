"""MV2 scratch: separate TradFi underlyings from coin names in coin_map.py (one-off edit)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
PATH = ROOT / "src" / "trader_domain" / "coin_map.py"
s = PATH.read_text(encoding="utf-8")


def rep(a: str, b: str) -> None:
    global s
    assert s.count(a) == 1, (s.count(a), a[:120])
    s = s.replace(a, b)


rep(
    '''    tag, ``alias_of`` the Binance coin an ALIAS_SUSPECT entry may be (None when no price was there
    to compare).

    Raises (on construction):
        ValueError: the fields disagree with each other or with the grammar.
    """

    key: InstrumentKey
    coin: str | None
    multiplier: Decimal
    match: MatchState
    as_of_ms: int
    reason: MatchReason
    special_treatment: bool
    alias_of: str | None
''',
    '''    tag, ``tradfi`` whether the underlying is a TradFi asset and not a coin (TradFi names live
    apart from coin names: LIVE 2026-10-15, Binance ``1000CATUSDT`` is the CAT token and ``CATUSDT``
    is Caterpillar), ``alias_of`` the Binance coin an ALIAS_SUSPECT entry may be (None when no price
    was there to compare).

    Raises (on construction):
        ValueError: the fields disagree with each other or with the grammar.
    """

    key: InstrumentKey
    coin: str | None
    multiplier: Decimal
    match: MatchState
    as_of_ms: int
    reason: MatchReason
    special_treatment: bool
    tradfi: bool
    alias_of: str | None
''',
)
rep(
    '''        if not isinstance(self.special_treatment, bool):
            raise TypeError("special treatment is a boolean")
''',
    '''        if not isinstance(self.special_treatment, bool) or not isinstance(self.tradfi, bool):
            raise TypeError("special treatment and TradFi are booleans")
''',
)
start = s.index("    Built by ``build_coin_map``. ``references`` names")
end = s.index("            raise ValueError(\"the coin has no MATCHED reference instrument\")")
s = (
    s[:start]
    + '''    Built by ``build_coin_map``. ``references`` names the reference instrument of each coin that
    has exactly one (whatever its state), ``tradfi_references`` the same for each TradFi underlying;
    ``reference_of`` answers only for a MATCHED one.

    Raises (on construction):
        ValueError: an entry is filed under another key, or a reference is not the REFERENCE entry
            of its own coin (of its own class).
    """

    as_of_ms: int
    entries: Mapping[InstrumentKey, CoinEntry]
    references: Mapping[str, InstrumentKey]
    tradfi_references: Mapping[str, InstrumentKey]

    def __post_init__(self) -> None:
        """Freeze the tables and refuse a map that disagrees with itself."""
        _check_time(self.as_of_ms, "the moment of a map")
        entries = dict(self.entries)
        if any(entry.key != key for key, entry in entries.items()):
            raise ValueError("an entry is filed under its own key")
        for name, tradfi in (("references", False), ("tradfi_references", True)):
            table: dict[str, InstrumentKey] = dict(getattr(self, name))
            for coin, key in table.items():
                entry = entries.get(key)
                if (
                    entry is None
                    or entry.coin != coin
                    or entry.tradfi is not tradfi
                    or entry.reason not in _REFERENCE_REASONS
                ):
                    raise ValueError("a reference is an entry of its own coin")
            object.__setattr__(self, name, MappingProxyType(table))
        object.__setattr__(self, "entries", MappingProxyType(entries))

    def entry(self, key: InstrumentKey) -> CoinEntry | None:
        """The entry of ``key``, or None when the instrument was not listed."""
        return self.entries.get(key)

    def entries_of(self, coin: str, *, tradfi: bool = False) -> tuple[CoinEntry, ...]:
        """Every entry that names ``coin`` (a TradFi underlying with ``tradfi``), in key order."""
        return tuple(
            sorted(
                (
                    entry
                    for entry in self.entries.values()
                    if entry.coin == coin and entry.tradfi is tradfi
                ),
                key=lambda entry: entry.key,
            )
        )

    def reference_of(self, coin: str, *, tradfi: bool = False) -> CoinEntry | None:
        """The reference entry of ``coin`` (a TradFi underlying with ``tradfi``) when it is
        MATCHED; None otherwise (no reference, an ambiguous one, or a coin under alias suspicion
        has none to speak of)."""
        key = (self.tradfi_references if tradfi else self.references).get(coin)
        entry = None if key is None else self.entries.get(key)
        return entry if entry is not None and entry.match is MatchState.MATCHED else None

    def reference_symbol(self, coin: str, *, tradfi: bool = False) -> str | None:
        """The symbol the brains, plans, armings and authority scopes know ``coin`` by (plan 4.1):
        the venue's own symbol of a Binance or Bybit reference, ``<COIN>USDT`` for an OKX one;
        None when the coin has no MATCHED reference."""
        entry = self.reference_of(coin, tradfi=tradfi)
        if entry is None or entry.coin is None:
            return None
        return _reference_symbol(entry.key, entry.coin)

    def _matched(self, key: InstrumentKey) -> tuple[CoinEntry, CoinEntry]:
        entry = self.entries.get(key)
        if entry is None or entry.match is not MatchState.MATCHED or entry.coin is None:
            raise ValueError("only a MATCHED instrument translates: its multiplier is confirmed")
        reference = self.reference_of(entry.coin, tradfi=entry.tradfi)
        if reference is None:
'''
    + s[end:]
)
rep(
    "_ALIAS_ANCHOR: Final = VenueId.BINANCE",
    '''_TRADFI_FAMILIES: Final = frozenset({ContractFamily.TRADIFI_PERPETUAL})
"""The families whose underlying is a TradFi asset, not a coin: grouped apart from coin names."""

_ALIAS_ANCHOR: Final = VenueId.BINANCE''',
)
rep(
    """    coin: str
    members: tuple[CoinListing, ...]
""",
    """    coin: str
    tradfi: bool
    members: tuple[CoinListing, ...]
""",
)
rep(
    '''def _groups(
    listings: Mapping[InstrumentKey, CoinListing], names: Mapping[InstrumentKey, CoinName | None]
) -> dict[str, _Group]:
    members: dict[str, list[CoinListing]] = {}
    for key in sorted(listings):
        listing, name = listings[key], names[key]
        if name is None or not listing.family.is_known:
            continue
        members.setdefault(name.coin, []).append(listing)
    groups: dict[str, _Group] = {}
    for coin, rows in members.items():
        candidates = [row for row in rows if _is_reference_candidate(row, coin)]
        best = min((_rank(row) for row in candidates), default=None)
        top = [row for row in candidates if _rank(row) == best]
        groups[coin] = _Group(
            coin=coin,
            members=tuple(rows),
''',
    '''def _groups(
    listings: Mapping[InstrumentKey, CoinListing], names: Mapping[InstrumentKey, CoinName | None]
) -> dict[tuple[str, bool], _Group]:
    """The classified listings by (coin, TradFi underlying): a coin and a TradFi asset of the same
    name are never one group."""
    members: dict[tuple[str, bool], list[CoinListing]] = {}
    for key in sorted(listings):
        listing, name = listings[key], names[key]
        if name is None or not listing.family.is_known:
            continue
        members.setdefault((name.coin, listing.family in _TRADFI_FAMILIES), []).append(listing)
    groups: dict[tuple[str, bool], _Group] = {}
    for (coin, tradfi), rows in members.items():
        candidates = [row for row in rows if _is_reference_candidate(row, coin)]
        best = min((_rank(row) for row in candidates), default=None)
        top = [row for row in candidates if _rank(row) == best]
        groups[coin, tradfi] = _Group(
            coin=coin,
            tradfi=tradfi,
            members=tuple(rows),
''',
)
rep(
    """def _survey(
    groups: Mapping[str, _Group],""",
    """def _survey(
    groups: Mapping[tuple[str, bool], _Group],""",
)
assert s.count("sorted(groups.values(), key=lambda group: group.coin)") == 2
s = s.replace(
    "sorted(groups.values(), key=lambda group: group.coin)",
    "sorted(groups.values(), key=lambda group: (group.coin, group.tradfi))",
)
rep(
    """    references: dict[str, InstrumentKey] = {}
    for group in groups.values():
        reasons.update(_group_reasons(group, table, names, ordered, policy))
        if group.reference is None:
            continue
        references[group.coin] = group.reference
""",
    """    references: dict[bool, dict[str, InstrumentKey]] = {False: {}, True: {}}
    for group in groups.values():
        reasons.update(_group_reasons(group, table, names, ordered, policy))
        if group.reference is None:
            continue
        references[group.tradfi][group.coin] = group.reference
""",
)
rep(
    """    return CoinMap(as_of_ms=as_of_ms, entries=entries, references=references)
""",
    """    return CoinMap(
        as_of_ms=as_of_ms,
        entries=entries,
        references=references[False],
        tradfi_references=references[True],
    )
""",
)
rep(
    """        special_treatment=listing.special_treatment,
        alias_of=alias_of,
    )
""",
    """        special_treatment=listing.special_treatment,
        tradfi=listing.family in _TRADFI_FAMILIES,
        alias_of=alias_of,
    )
""",
)
PATH.write_text(s, encoding="utf-8", newline="\n")
print("patched")
