

@pytest.mark.parametrize("closed", ["NOT_SENT", "OUTCOME"])
def test_closed_dispatch_row_is_never_handed_to_the_face(tmp_path: Path, closed: str) -> None:
    """A row closed by the OMS outcome (O2 NOT_SENT, or OUTCOME after a terminal answer) is
    no SENT context: the face can never compile or re-send it."""
    with context_rig(tmp_path) as current:
        current.journal.reserve(current.record)
        if closed == "OUTCOME":
            current.journal.mark_sent(current.record.key)

        def close(writer: WriterConnection) -> None:
            with writer.transaction():
                current.journal.close_pending(
                    writer,
                    current.record.key,
                    state=closed,
                    outcome_class="NOT_SENT" if closed == "NOT_SENT" else "REJECTED",
                    exchange_id=None,
                )

        current.journal.owner.call(close)
        assert context(current) is None
