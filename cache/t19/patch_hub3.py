from pathlib import Path

p = Path("src/trader/marketdata/supervisor.py")
s = p.read_text(encoding="utf-8")
old = """        # Wake ``_serve`` at once: it still waits on the OLD connection, and until that ends (after
        # the close deadline) a failure of the NEW one would go unnoticed (T9 concurrency review F4).
"""
new = """        # Wake ``_serve`` at once: it still waits on the OLD connection, and until that ends (after
        # the close deadline) a failure of the NEW one would go unnoticed (concurrency review F4).
"""
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
