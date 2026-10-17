"""Print the findings of test_every_import_respects_the_process_boundaries for the tree at cwd."""
import sys

sys.path.insert(0, ".")
from tests.architecture.rules.imports import (  # noqa: E402
    LOCK_GROUP_OF, installed_distributions, lock_closure, owner_package, scan_process_boundary,
)
from tests.architecture.rules.sources import label_of, parse_source, python_files  # noqa: E402

distributions = installed_distributions()
closures = {p: lock_closure(g) for p, g in LOCK_GROUP_OF.items()}
for path in python_files("src"):
    label = label_of(path)
    tree = parse_source(path.read_bytes(), label)
    for finding in scan_process_boundary(tree, label, owner_package(path), closures[owner_package(path)], distributions):
        print(finding.render())
