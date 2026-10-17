from pathlib import Path

p = Path("src/trader_domain/market_quality.py")
s = p.read_text(encoding="utf-8")


def rep(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:80])
    s = s.replace(old, new, 1)


rep(
    """    symbols too (fail closed; judging each family on its own host is a Phase 4 decision, T9 review
    F8). A host the hub no longer uses is dropped with ``RestRttWindow.forget``.
    \"\"\"""",
    """    symbols too (fail closed; judging each family on its own host is a Phase 4 decision, T9 review
    F8). A host the hub no longer uses is dropped with ``RestRttWindow.forget``. The only regular
    SMALL read is the ``/fapi/v1/time`` probe: if only that read fails while the other reads work,
    this input still turns UNKNOWN within ``data.verify_max_age_s`` and the gate closes (chunk B
    concurrency review F8). That is the intended fail-closed reading of "the REST path is not
    proven"; Phase 4 may feed the window from more reads.
    \"\"\"""",
)
rep(
    """    The key is (subject, kind): a subject is a symbol, or a name such as ``global``. ``forget``
    drops a subject that left the universe. Not thread safe.
    \"\"\"""",
    """    The key is (subject, kind): a subject is a symbol, or a name such as ``global``. ``forget``
    drops a subject that left the universe. Not thread safe.

    Known property of MD-54 as written (T9 review F11): a statistical FAIL is shown only after its
    hold of CONTINUOUS raw FAIL, and a single raw sample in the WARN band restarts the timer. A
    signal that alternates around the FAIL line (a lag p95 of 3001 and 2999 ms, one second each)
    is therefore shown as LAGGING for ever and never as FAIL, and LAGGING keeps the gate open. A
    real fault does not look like that (a dead link, a crossed book and every other structural
    condition enter at once), and the entries it lets through still meet the spread and depth
    gates of Phase 4; the rule is kept as MD-54 words it.
    \"\"\"""",
)
p.write_text(s, encoding="utf-8", newline="\n")
