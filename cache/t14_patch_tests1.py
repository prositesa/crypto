import pathlib

p = pathlib.Path("tests/unit/marketdata/test_candle_store_repair.py")
t = p.read_text(encoding="utf-8")


def rep(old: str, new: str) -> None:
    global t
    assert old in t, old[:100]
    t = t.replace(old, new, 1)


# (a) the hole is filled; the coarse frames of the test have history that did not aggregate
rep(
    """    assert facts_of(rig, Timeframe.M1).hole_since_mono_ns is None
    assert rig.polled() == ()
    filled = rig.store.closed(SYMBOL, Timeframe.M1)[10]""",
    """    assert facts_of(rig, Timeframe.M1).hole_since_mono_ns is None
    assert [t for t in rig.polled() if t.kind is TaskKind.GAP] == []
    filled = rig.store.closed(SYMBOL, Timeframe.M1)[10]""",
)

# (b) an unmendable hole in a decision frame
start = t.index("def test_an_unmendable_hole_is_a_gap_for_the_model_after_the_deadline")
end = t.index("def test_the_coarser_frames_are_read_themselves_when_the_minutes_cannot_be_mended")
t = (
    t[:start]
    + '''def test_an_unmendable_hole_is_a_gap_for_the_model_after_the_deadline() -> None:
    rig = make_rig(start_ms=Q + 1_000)
    rig.history(Timeframe.M1, Q - 30 * MINUTE, 30)
    rig.history(Timeframe.H1, Q - 11 * HOUR, 11)
    rig.history(Timeframe.H4, Q - 11 * 4 * HOUR, 11)
    rig.history(Timeframe.M15, Q - 11 * QUARTER, 9)  # up to Q - 3 bars
    rig.history(Timeframe.M15, Q - QUARTER, 1)  # and the bar before Q: one bar is missing
    rig.exchange.hidden.add((Timeframe.M15, Q - 2 * QUARTER))
    assert facts_of(rig, Timeframe.M15).hole_since_mono_ns is not None
    task = only(rig.polled(), TaskKind.GAP)
    assert (task.timeframe, task.target_ms) == (Timeframe.M15, Q - 2 * QUARTER)
    rig.store.complete(task, rig.exchange.page_for(task))  # the exchange has no such bar
    assert rig.store.counters.absent_gaps == 1
    deadline = make_policy().backfill_deadline_s
    early = verdict_of(rig)
    assert (early.state, Reason.BACKFILL_PENDING in early.reasons) == (DataState.LAGGING, True)
    late = verdict_of(rig, extra_ns=(deadline + 1) * S)
    assert (late.state, Reason.SERIES_INCOMPLETE in late.reasons) == (DataState.GAP, True)


'''
    + t[end:]
)

# (c) the backoff series: nothing but the holes may be read while time passes
rep(
    """def test_the_wait_after_failures_stops_growing_at_thirty_seconds() -> None:
    rig = two_blocks(5)
""",
    """def test_the_wait_after_failures_stops_growing_at_thirty_seconds() -> None:
    rig = two_blocks(5)
    rig.usable = False  # time passes: no exchange time, so no overdue bars to look up
""",
)
# (d)
rep(
    """def test_a_read_that_never_comes_back_is_written_off_after_two_minutes() -> None:
    rig = two_blocks(5)
""",
    """def test_a_read_that_never_comes_back_is_written_off_after_two_minutes() -> None:
    rig = two_blocks(5)
    rig.usable = False  # time passes: no exchange time, so no overdue bars to look up
""",
)
# (e)
rep(
    """    assert (verdict.state, Reason.BAR_MISSING in verdict.reasons) == (DataState.STALE, True)
    rig.advance(60_000)
    assert rig.polled() == ()
""",
    """    assert (verdict.state, Reason.BAR_MISSING in verdict.reasons) == (DataState.STALE, True)
    rig.advance(60_000)
    assert [t for t in rig.polled() if t.timeframe is Timeframe.M15] == []
""",
)
# (f)
rep(
    """    rig = make_rig(start_ms=Q)
    rig.run_minutes(Q, minutes)
    assert rig.polled() == ()  # just closed: not yet due
    rig.go_to(Q + minutes * MINUTE - 1 + GRACE_MS - 1)
    assert rig.polled() == ()
    rig.advance(1)
    task = only(rig.polled(), TaskKind.VERIFY)
    assert (task.timeframe, task.target_ms, task.limit) == (timeframe, Q, 2)""",
    """    rig = make_rig(start_ms=Q)
    rig.run_minutes(Q, minutes)

    def of_frame() -> list[FetchTask]:
        return [t for t in rig.polled() if t.kind is TaskKind.VERIFY and t.timeframe is timeframe]

    assert of_frame() == []  # just closed: not yet due
    rig.go_to(Q + minutes * MINUTE - 1 + GRACE_MS - 1)
    assert of_frame() == []
    rig.advance(1)
    (task,) = of_frame()
    assert (task.timeframe, task.target_ms, task.limit) == (timeframe, Q, 2)""",
)
rep(
    """    assert not facts_of(rig, timeframe).rest_mismatch
    assert rig.polled() == ()  # once
""",
    """    assert not facts_of(rig, timeframe).rest_mismatch
    assert of_frame() == []  # once
""",
)
# (g)
rep(
    """    rig.store.fail(again, error(MarketRestFault.REJECTED))
    rig.advance(60_000)
    assert rig.polled() == ()


# --- after a reconnect""",
    """    rig.store.fail(again, error(MarketRestFault.REJECTED))
    rig.advance(60_000)
    assert [t for t in rig.polled() if t.kind is TaskKind.VERIFY] == []


# --- after a reconnect""",
)
rep(
    """    task = only(rig.polled(), TaskKind.VERIFY)
    rig.store.fail(task, error(MarketRestFault.SERVER_ERROR))
    assert rig.polled() == ()
    rig.advance(2_000)
    again = only(rig.polled(), TaskKind.VERIFY)""",
    """    task = only(rig.polled(), TaskKind.VERIFY)
    rig.store.fail(task, error(MarketRestFault.SERVER_ERROR))
    assert [t for t in rig.polled() if t.kind is TaskKind.VERIFY] == []
    rig.advance(2_000)
    again = only(rig.polled(), TaskKind.VERIFY)""",
)
p.write_text(t, encoding="utf-8", newline="\n")
print("ok")
