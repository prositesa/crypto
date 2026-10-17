from pathlib import Path

p = Path("tests/unit/config/test_phase3_keys_used.py")
s = p.read_text(encoding="utf-8")
old = "root hands them the values; the test finds exactly those tuples. The scanner itself is proven to fail\non a docstring-only mention and on a module of the configuration package.\n"
new = "root hands them the values; the test finds exactly those tuples. The scanner itself is proven to\nfail on a docstring-only mention and on a module of the configuration package.\n"
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
