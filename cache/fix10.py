from pathlib import Path

p = Path("src/trader/admin/ctl/market_render.py")
s = p.read_text(encoding="utf-8")


def sub(old: str, new: str, count: int = 1) -> None:
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


sub(
    '''def _names(names: Sequence[str], limit: int = NAMES_SHOWN) -> str:
    """Comma-joined names, at most ``limit``, then "and N more"; "none" for no name."""
    if not names:
        return "none"
    text = ", ".join(names[:limit])''',
    '''def _names(names: Sequence[str], limit: int = NAMES_SHOWN) -> str:
    """Comma-joined names as ASCII, at most ``limit``, then "and N more"; "none" for no name.

    The escapes are made HERE, before a line is wrapped or cut, so that the width of a line is the
    width it is printed with.
    """
    if not names:
        return "none"
    text = ", ".join(safe_text(name) for name in names[:limit])''',
)
sub(
    "    finish,\n    not_verified_lines,\n)",
    "    finish,\n    not_verified_lines,\n    safe_text,\n)",
)
sub(
    "        f\"{INDENT}{verdict.symbol:<{SYMBOL_WIDTH}} {_FAMILY_SHORT[verdict.family]:<{FAMILY_WIDTH}}\"",
    "        f\"{INDENT}{safe_text(verdict.symbol):<{SYMBOL_WIDTH}}\"\n        f\" {_FAMILY_SHORT[verdict.family]:<{FAMILY_WIDTH}}\"",
)
sub(
    "    lines += [f\"{INDENT}{item.symbol:<{SYMBOL_WIDTH + 4}} {_expiry_text(item)}\" for item in shown]",
    "    lines += [\n        f\"{INDENT}{safe_text(item.symbol):<{SYMBOL_WIDTH + 4}} {_expiry_text(item)}\"\n        for item in shown\n    ]",
)
sub(
    "        f\"{INDENT}{item.symbol:<{SYMBOL_WIDTH + 4}} {item.status_raw:<10}\"",
    "        f\"{INDENT}{safe_text(item.symbol):<{SYMBOL_WIDTH + 4}} {item.status_raw:<10}\"",
)
p.write_text(s, encoding="utf-8", newline="\n")
