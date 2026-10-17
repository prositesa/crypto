from tests.architecture.rules.scope import scan_scope_law, package_content_findings
from tests.architecture.rules.sources import SRC_ROOT, python_files, scan_files
f = scan_files(scan_scope_law, python_files("src"))
print(len(f))
for v in f:
    print(v.render())
