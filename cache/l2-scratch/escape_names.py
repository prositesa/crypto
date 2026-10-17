import unicodedata
from pathlib import Path

BACKSLASH_N = chr(92) + "N{"
for name in ("tests/unit/store/test_database_aliases.py", "tests/unit/store/test_database_names.py"):
    p = Path(name)
    t = p.read_text(encoding="utf-8")
    out = "".join(c if ord(c) < 128 else BACKSLASH_N + unicodedata.name(c) + "}" for c in t)
    p.write_bytes(out.encode("ascii"))
