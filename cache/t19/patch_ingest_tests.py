from pathlib import Path

p = Path("tests/unit/marketdata/test_ingest.py")
s = p.read_text(encoding="utf-8")
head, sep, tail = s.partition("# --- a bug in a sink must not end the link")
tail = tail.replace("depth_frame(", "sink_depth_frame(").replace("class Boom(Exception)", "class SinkBugError(Exception)")
tail = tail.replace("raise Boom(", "raise SinkBugError(")
tail = tail.replace("    import asyncio\n\n", "")
s = head + sep + tail
assert "import asyncio" not in head
s = s.replace("import json\nfrom typing import Any\n", "import asyncio\nimport json\nfrom typing import Any\n", 1)
p.write_text(s, encoding="utf-8", newline="\n")
