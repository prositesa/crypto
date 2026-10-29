from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
p = ROOT / "src/trader/store/journal_db.py"
s = p.read_text(encoding="utf-8")
old = '''    def _replace_pending(
        self, writer: WriterConnection, row: DispatchRow, previous: DispatchRow, action: str
    ) -> None:
'''
new = '''    def _replace_pending(
        self,
        writer: WriterConnection,
        row: DispatchRow,
        previous: DispatchRow,
        action: str,
        *,
        announce: bool = True,
    ) -> None:
'''
assert s.count(old) == 1
s = s.replace(old, new)
old = '''        if result.rowcount != 1:
            raise JournalConflictError("DB_DISPATCH_CAS_LOST")
        outbox_pending(writer, self.clock, context, "ORDER_SUBMITTED", payload, audit.sequence)
'''
new = '''        if result.rowcount != 1:
            raise JournalConflictError("DB_DISPATCH_CAS_LOST")
        if announce:
            outbox_pending(writer, self.clock, context, "ORDER_SUBMITTED", payload, audit.sequence)
'''
assert s.count(old) == 1
s = s.replace(old, new)
anchor = "    def mark_sent(self, key: DispatchKey) -> None:\n"
add = '''    def close_pending(
        self,
        writer: WriterConnection,
        key: DispatchKey,
        *,
        state: str,
        outcome_class: str | None,
        exchange_id: str | None,
    ) -> None:
        """Close the dispatch row inside the caller's OMS outcome transaction.

        NOT_SENT closes a CREATED row that never reached tx2 (O2). OUTCOME closes a SENT row
        whose order reached a terminal state. A row already in that closed state is kept as
        first written; every other state is refused. No send or exchange fact is created.
        """
        allowed = {"NOT_SENT": "CREATED", "OUTCOME": "SENT"}
        if state not in allowed:
            raise JournalConflictError("DB_DISPATCH_CLOSE_STATE_REFUSED")
        text = key_text(key)
        old = load_row(writer, DispatchRow, (text,), self.clock)
        if old is None:
            raise JournalConflictError("DB_UNRESERVED_KEY")
        if old.state == state:
            return
        if old.state != allowed[state]:
            raise JournalConflictError("DB_DISPATCH_CLOSE_FROM_STATE_REFUSED")
        row = DispatchRow.model_validate(
            {
                **vars(old),
                "state": state,
                "outcome_class": outcome_class,
                "exchange_id": exchange_id,
                "revision": old.revision + 1,
                "ts_utc_ns": now(self.clock),
            },
            strict=True,
        )
        action = "DISPATCH_NOT_SENT" if state == "NOT_SENT" else "DISPATCH_OUTCOME"
        self._replace_pending(writer, row, old, action, announce=False)

'''
assert s.count(anchor) == 1
s = s.replace(anchor, add + anchor)
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
