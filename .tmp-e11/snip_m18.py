

def test_stale_signing_window_refuses_before_the_stored_request_is_decoded(
    tmp_path: Path,
) -> None:
    """Past horizon - recvWindow the row is refused as stale first; its request is never
    decoded or compared (mutation M18)."""
    with context_rig(tmp_path, wrong_gate_hash=True) as current:
        current.journal.reserve(current.record)
        current.journal.mark_sent(current.record.key)
        window = current.record.recv_window_ms * 1_000_000
        current.clock.advance_ns(current.record.horizon_local_ns - window)
        with pytest.raises(DispatchContextError, match="DISPATCH_CONTEXT_STALE_TX2"):
            context(current, deadline_ns=current.record.horizon_local_ns)
