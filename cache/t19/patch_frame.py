from pathlib import Path

p = Path("src/trader/adapters/base/transport/stream_model.py")
s = p.read_text(encoding="utf-8")
old = '''DEFAULT_MAX_FRAME_BYTES: Final = 4 * 1024 * 1024
"""Engineering bound, no document id: the largest message the transport accepts, after
decompression (LIVE 2026-10-10: the largest frame seen was 125,331 bytes, an array of
``!markPrice@arr@1s``). A larger message ends the session with FRAME_TOO_LARGE."""

MAX_FRAME_BYTES_CEILING: Final = 64 * 1024 * 1024
"""Engineering bound, no document id: the configuration cannot raise ``max_frame_bytes`` above
this, so a mistake cannot switch the size cap off."""
'''
new = '''DEFAULT_MAX_FRAME_BYTES: Final = 1024 * 1024
"""Engineering bound, no document id: the largest message the transport accepts, after
decompression (LIVE 2026-10-10: the largest frame seen was 125,333 bytes, an array of
``!markPrice@arr@1s``, so the cap is 8 times the largest frame). A larger message ends the session
with FRAME_TOO_LARGE. The cap counts payload bytes, not frames: a fragmented message is held as a
list of fragments until it is complete, and 1-byte continuation frames cost about 175 bytes of
client memory per payload byte (tracemalloc, review of 2026-10-10), that is about 65 times the cap
per session at the worst, and at most ``MAX_SESSIONS_CEILING`` sessions exist."""

MAX_FRAME_BYTES_CEILING: Final = 8 * 1024 * 1024
"""Engineering bound, no document id: the configuration cannot raise ``max_frame_bytes`` above
this, so a mistake cannot switch the size cap off."""
'''
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")

p = Path("tests/unit/transport/test_stream_policy.py")
s = p.read_text(encoding="utf-8")
old = "    assert default.max_frame_bytes == DEFAULT_MAX_FRAME_BYTES == 4 * 1024 * 1024\n"
new = ("    assert default.max_frame_bytes == DEFAULT_MAX_FRAME_BYTES == 1024 * 1024\n"
       "    assert MAX_FRAME_BYTES_CEILING == 8 * 1024 * 1024\n")
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
