"""Smoke check of the proposed F1 patch: load the PATCHED copy of test_layout.py from scratch and
run its three .gitignore tests against the real tree, without editing the tree."""

import importlib.util
import sys
import tempfile
from pathlib import Path

ROOT = Path(sys.argv[1])
PATCHED = Path(sys.argv[2])
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location("patched_layout", PATCHED)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
for name in (
    "test_git_ignores_no_file_that_the_tree_holds_except_generated_ones",
    "test_git_ignores_every_secret_key_and_runtime_file_name",
    "test_git_does_not_ignore_source_files_with_a_secret_like_name",
    "test_the_secret_name_check_can_fail",
):
    with tempfile.TemporaryDirectory() as scratch:
        getattr(module, name)(Path(scratch))
    print("PASS", name)
# The exception is exact: any OTHER ignored file present in the tree still fails the walk test.
with tempfile.TemporaryDirectory() as scratch:
    ignored = module._ignored_by_git(Path(scratch), [".claude/settings.local.json", ".claude/settings.json", "secrets.json"])
print("ignored of three probes:", sorted(ignored))
