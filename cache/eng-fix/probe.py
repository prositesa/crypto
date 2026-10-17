import sys, re
sys.path.insert(0, ".")
src = open(".cache/review/G-scope-teeth/probe_scanner.py", encoding="utf-8").read()
ns = {}
# take only the CASES list
start = src.index("CASES = [")
end = src.index("\n]\n", start) + 3
exec(src[start:end], ns)
from tests.architecture.rules.scope import scan_scope_law
from tests.architecture.rules.sources import scan_text, rules_of
for name, code in ns["CASES"]:
    try:
        rules = sorted(rules_of(scan_text(scan_scope_law, code)))
    except SyntaxError as exc:
        rules = ["SYNTAX"]
    print(f"{'  ' if rules else '!!'} {name:55s} {rules}")
