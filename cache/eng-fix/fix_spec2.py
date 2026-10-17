from pathlib import Path

t = Path(".cache/eng-fix/spec_scope.py").read_text(encoding="utf-8")
ns = {}
exec(t, ns)
keep = [m for m in ns["MUTANTS"] if m[0].startswith(("S30", "S33", "S28"))]
out = "FILE = %r\nTESTS = %r\nMUTANTS = %r\n" % (ns["FILE"], ns["TESTS"], keep)
Path(".cache/eng-fix/spec_scope2.py").write_text(out, encoding="utf-8")
