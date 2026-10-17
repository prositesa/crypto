import pathlib
from collections import Counter
from tests.architecture.rules.sources import python_files, scan_files
from tests.architecture.rules.scope import scan_scope_law, package_content_findings, names_phase_one
from tests.architecture.rules.clock import scan_host_clock
from tests.architecture.rules.encoding import scan_encodings
from tests.architecture.rules.hygiene import scan_import_time_state, scan_suppressions
from tests.architecture.rules.money import scan_money_floats
from tests.architecture.rules.sources import label_of, SRC_ROOT
mine_src = [p for p in python_files("src") if "adapters/base/transport" in p.as_posix()]
mine_tests = [p for p in python_files("tests") if "/transport/" in p.as_posix()]
print("files", len(mine_src), len(mine_tests))
for name, scanner, files in [
    ("scope(src)", scan_scope_law, mine_src),
    ("clock(all)", scan_host_clock, mine_src + mine_tests),
    ("encoding(all)", scan_encodings, mine_src + mine_tests),
    ("hygiene(src)", scan_import_time_state, mine_src),
    ("money(src)", scan_money_floats, mine_src),
]:
    findings = scan_files(scanner, files)
    print(name, len(findings), dict(Counter(f.rule for f in findings)))
    if name != "scope(src)":
        for f in findings[:10]: print("   ", f.render())
sup = []
for p in mine_src:
    sup += scan_suppressions(p.read_text(encoding="utf-8"), label_of(p))
print("suppressions", [f.render() for f in sup])
scope = scan_files(scan_scope_law, mine_src)
by_file = Counter((f.path.split("/")[-1], f.rule) for f in scope)
for k, v in sorted(by_file.items()): print("  ", k, v)
d = SRC_ROOT / "trader/adapters/base/transport"
print("package_content", [f.render() for f in package_content_findings(d, SRC_ROOT)])
print("names_phase_one", names_phase_one((d / "__init__.py").read_text(encoding="utf-8")))
