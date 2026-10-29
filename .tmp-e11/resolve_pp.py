from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
p = ROOT / "src/trader/sys/service/production_ports.py"
s = p.read_text(encoding="utf-8")
start = s.index("<<<<<<< HEAD\nfrom trader_domain.clock import NS_PER_MS")
end = s.index(">>>>>>> origin/codex/p5-e2-order-state\n", start) + len(
    ">>>>>>> origin/codex/p5-e2-order-state\n"
)
s = (
    s[:start]
    + "from trader_domain.clock import NS_PER_MS\n"
    + "from trader_domain.exec_journal import DispatchRecord, JournalConflictError\n"
    + s[end:]
)
start = s.index("<<<<<<< HEAD\n            record = _bound_record(row)")
end = s.index(">>>>>>> origin/codex/p5-e2-order-state\n", start) + len(
    ">>>>>>> origin/codex/p5-e2-order-state\n"
)
s = s[:start] + "            return self._bound(_bound_record(row), before)\n" + s[end:]
old = '''    def _bound(self, record: DispatchRecord, before: int) -> tuple[DispatchContext, int]:
        if record.tx2_boot_id != self._boot_id or record.horizon_local_ns <= before:
            raise DispatchContextError("DISPATCH_CONTEXT_STALE_TX2")
'''
new = '''    def _bound(self, record: DispatchRecord, before: int) -> tuple[DispatchContext, int]:
        # The stored horizon is never a signing deadline: a request signed later than
        # horizon - recvWindow could still be accepted after the horizon (P5 6, T3).
        latest_sign = record.horizon_local_ns - record.recv_window_ms * NS_PER_MS
        if record.tx2_boot_id != self._boot_id or latest_sign <= before:
            raise DispatchContextError("DISPATCH_CONTEXT_STALE_TX2")
'''
assert s.count(old) == 1
s = s.replace(old, new)
old = '''                gate_request_sha256=record.gate_request_sha256,
            ),
            record.horizon_local_ns,
        )
'''
new = '''                gate_request_sha256=record.gate_request_sha256,
            ),
            latest_sign,
        )
'''
assert s.count(old) == 1
s = s.replace(old, new)
assert "<<<<<<<" not in s and ">>>>>>>" not in s and "=======" not in s
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
