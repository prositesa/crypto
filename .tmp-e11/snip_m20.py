

def test_a_sequence_gap_is_never_delivered_or_acknowledged(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing outbox row (a read that skips after+1) stops delivery before any consumer
    call or cursor move (mutation M20)."""
    events = runtime.outbox.read(after=0, limit=10)
    assert len(events) == 2
    original = runtime.outbox.read

    def gapped(*, after: int, limit: int) -> tuple[OutboxEvent, ...]:
        rows = original(after=after, limit=limit)
        return tuple(event for event in rows if event.sequence != after + 1)

    monkeypatch.setattr(runtime.outbox, "read", gapped)
    seen: list[OutboxEvent] = []
    with pytest.raises(RepositoryConflictError, match="OUTBOX_DELIVERY_SEQUENCE_GAP"):
        Bus(runtime.outbox, "gap").deliver(seen.append, limit=10)
    assert seen == []
    assert runtime.outbox.cursor("gap") is None
