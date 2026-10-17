from pathlib import Path

p = Path("src/trader/admin/ctl/market_render.py")
s = p.read_text(encoding="utf-8")


def sub(old: str, new: str, count: int = 1) -> None:
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


start = s.index("def _symbol_row(")
end = s.index("def symbol_rows(")
s = (
    s[:start]
    + '''def _symbol_row(verdict: SymbolVerdict, facts: MarketFacts, *, watched: bool) -> list[str]:
    """One row of the symbol table; a note that does not fit goes on a line of its own."""
    silent = _seconds(_evidence(verdict, InputKind.BOOK_TOP, "silence_ms"))
    mark = _seconds(_evidence(verdict, InputKind.MARK, "age_ms"))
    row = _fit(
        f"{INDENT}{safe_text(verdict.symbol):<{SYMBOL_WIDTH}}"
        f" {_FAMILY_SHORT[verdict.family]:<{FAMILY_WIDTH}}"
        f" {verdict.state.value:<{STATE_WIDTH}} {silent:>{AGE_WIDTH}} {mark:>{AGE_WIDTH}}"
        f" {_deviation_text(verdict):>{DEVIATION_WIDTH}}"
        f" {_book_text(verdict, facts.diagnostics):<{BOOK_WIDTH}}"
        f" {_input_state(verdict, InputKind.CANDLES):<{CANDLE_WIDTH}}"
    ).rstrip()
    note = _note(verdict, watched=watched)
    if not note:
        return [row]
    if len(row) + 1 + len(note) <= LINE_WIDTH:
        return [f"{row} {note}"]
    return [row, *wrapped(note, indent=INDENT * 3)]


'''
    + s[end:]
)
sub(
    "    lines += [_symbol_row(item, facts, watched=item.symbol in watched) for item in shown]\n",
    "    for item in shown:\n        lines += _symbol_row(item, facts, watched=item.symbol in watched)\n",
)
sub("AGE_WIDTH: Final = 10\n", "AGE_WIDTH: Final = 8\n")
sub("BOOK_WIDTH: Final = 9\n", "BOOK_WIDTH: Final = 14\n")
sub("{'TOP-SILENT':>{AGE_WIDTH}}", "{'SILENT':>{AGE_WIDTH}}")
sub("f\"  {'last frame':<{AGE_WIDTH}} canary\"", "f\"  {'last frame':<{FRAME_AGE_WIDTH}} canary\"")
sub("_seconds(item.last_frame_age_ms):<{AGE_WIDTH}}", "_seconds(item.last_frame_age_ms):<{FRAME_AGE_WIDTH}}")
sub("PHASE_WIDTH: Final = 12\n", "PHASE_WIDTH: Final = 12\nFRAME_AGE_WIDTH: Final = 10\n")
p.write_text(s, encoding="utf-8", newline="\n")
