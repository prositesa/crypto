from tests.architecture.rules.scope import PHASE_2_GRANTS, PHASE_3_GRANTS, apply_grants, scan_scope_law
from tests.architecture.rules.sources import python_files, scan_files

findings = scan_files(scan_scope_law, python_files("src"))
rest = apply_grants(findings, PHASE_2_GRANTS + PHASE_3_GRANTS)
print(len(findings), "findings,", len(rest), "left after grants")
for f in rest:
    print(f.render())
