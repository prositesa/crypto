from pathlib import Path

p = Path("src/trader_domain/market_quality.py")
s = p.read_text(encoding="utf-8")


def rep(old: str, new: str) -> None:
    global s
    assert s.count(old) == 1, (s.count(old), old[:90])
    s = s.replace(old, new, 1)


rep(
    """    global_verdict: GlobalVerdict | None,
    now_mono_ns: int,
    *,
    book_judged: bool,
) -> SymbolVerdict:""",
    """    global_verdict: GlobalVerdict | None,
    now_mono_ns: int,
) -> SymbolVerdict:""",
)
rep(
    """        as_of_mono_ns=now_mono_ns,
        book_judged=book_judged,
    )
""",
    """        as_of_mono_ns=now_mono_ns,
    )
""",
)
rep(
    """            global_verdict,
            now_mono_ns,
            book_judged=False,
        )""",
    """            global_verdict,
            now_mono_ns,
        )""",
)
rep(
    """    return _finish_symbol(
        record,
        critical,
        shown,
        reasons,
        _failing_codes(critical),
        global_verdict,
        now_mono_ns,
        book_judged=requirements.book,
    )""",
    """    finished = _finish_symbol(
        record, critical, shown, reasons, _failing_codes(critical), global_verdict, now_mono_ns
    )
    return replace(finished, book_judged=requirements.book)""",
)
p.write_text(s, encoding="utf-8", newline="\n")
