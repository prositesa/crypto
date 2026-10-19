"""MV2 scratch: make the whole-capture test aware of the TradFi namespace."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
PATH = ROOT / "tests" / "unit" / "venues" / "test_coin_map.py"
s = PATH.read_text(encoding="utf-8")
start = s.index("def test_without_price_reads_a_name_never_matches_across_venues() -> None:")
end = s.index("def test_the_binance_same_venue_rows_match_by_the_exchanges_own_field() -> None:")
new = '''def test_without_price_reads_a_name_never_matches_across_venues() -> None:
    cmap = build(live_listings())
    entries = list(cmap.entries.values())
    reference_venue = {
        **{(coin, False): venue_of(k.segment) for coin, k in cmap.references.items()},
        **{(coin, True): venue_of(k.segment) for coin, k in cmap.tradfi_references.items()},
    }
    anchored = {
        (e.coin, e.tradfi)
        for e in entries
        if venue_of(e.key.segment) is VenueId.BINANCE and e.reason is not MatchReason.NOT_CLASSIFIED
    }
    for entry in entries:
        group = (entry.coin, entry.tradfi)
        assert entry.reason is not MatchReason.PRICE_CONFIRMED
        if entry.match is MatchState.MATCHED and entry.reason is not MatchReason.REFERENCE:
            assert entry.reason is MatchReason.SAME_VENUE_FIELD
            assert venue_of(entry.key.segment) is reference_venue[group]
        if entry.reason is MatchReason.NOT_CLASSIFIED:
            continue
        if group not in anchored:
            assert (entry.match, entry.reason) == (
                MatchState.ALIAS_SUSPECT,
                MatchReason.ALIAS_UNCHECKED,
            )
        elif group in reference_venue and (
            venue_of(entry.key.segment) is not reference_venue[group]
        ):
            assert (entry.match, entry.reason) == (
                MatchState.UNMAPPED,
                MatchReason.AWAITING_CONFIRMATION,
            )
    reasons = Counter((venue_of(e.key.segment), e.reason) for e in entries)
    assert reasons == LIVE_REASONS_WITHOUT_READS
    assert sum(e.tradfi for e in entries) == LIVE_TRADFI_ENTRIES
    assert cmap.reference_symbol("BTC") == "BTCUSDT"
    assert cmap.reference_symbol("SHIB") == "1000SHIBUSDT"
    assert cmap.reference_symbol("币安人生") == "币安人生USDT"
    assert cmap.reference_symbol("MNT") is None  # off Binance and not cleared without a price


'''
s = s[:start] + new + s[end:]
a = '''LIVE_REASONS_WITHOUT_READS: Final[Counter[tuple[VenueId, MatchReason]]] = Counter()
"""Every LIVE entry's venue and reason when the map is built without a single price read."""
'''
b = '''LIVE_REASONS_WITHOUT_READS: Final[Counter[tuple[VenueId, MatchReason]]] = Counter()
"""Every LIVE entry's venue and reason when the map is built without a single price read."""
LIVE_TRADFI_ENTRIES: Final = -1
"""The LIVE entries whose underlying is a TradFi asset (Binance TradFi perpetuals)."""
'''
assert s.count(a) == 1
s = s.replace(a, b)
PATH.write_text(s, encoding="utf-8", newline="\n")
print("patched")
