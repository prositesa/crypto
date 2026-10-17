from pathlib import Path

p = Path("src/trader_domain/stream_seam.py")
s = p.read_text(encoding="utf-8")
old = """        There is no deadline inside: the caller bounds the call with a timeout of its own and treats a
        call that timed out or was cancelled as INDETERMINATE (the frame may have been delivered
        in full): it aborts the session or repeats the request idempotently."""
new = """        There is no deadline inside: the caller bounds the call with a timeout of its own and
        treats a call that timed out or was cancelled as INDETERMINATE (the frame may have been
        delivered in full): it aborts the session or repeats the request idempotently."""
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
