from pathlib import Path

p = Path("src/trader_domain/stream_seam.py")
s = p.read_text(encoding="utf-8")
old = "so the caller wraps it in\n  ``asyncio.timeout`` and treats"
new = "so the caller bounds it with a\n  timeout of its own and treats"
assert s.count(old) == 1, s.count(old)
s = s.replace(old, new, 1)
old = "There is no deadline inside: the caller wraps the call in ``asyncio.timeout`` and treats a\n        call that timed out"
new = "There is no deadline inside: the caller bounds the call with a timeout of its own and treats a\n        call that timed out"
assert s.count(old) == 1, s.count(old)
s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8", newline="\n")
