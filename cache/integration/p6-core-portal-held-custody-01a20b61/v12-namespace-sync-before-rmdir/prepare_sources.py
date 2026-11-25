"""Prepare a disjoint CACHE candidate; never import or run the Linux subject."""

import ast
import hashlib
import json
from pathlib import Path

AREA = Path(__file__).resolve().parent
OLD = AREA.parent / "v9-batched-namespace/namespace_mechanics.py"
BASELINE = AREA.parent / "v11-namespace-cost-current-geometry"
before = OLD.read_text(encoding="utf-8")
assert hashlib.sha256(OLD.read_bytes()).hexdigest() == "91fe33760a78b36754f558f4b5f21259924eba0657d59a3ecdfb6ff004ebdd13"
after = before.replace(
    "only batch its sync boundary.", "sync each directory immediately before its guarded removal."
).replace(
    '    observed = progress if progress is not None else NamespaceProgress()\n',
    '    observed = progress if progress is not None else NamespaceProgress()\n'
    '    root_identity = identity(os.fstat(directory))[:5]\n'
    '    # A prior partial attempt may leave empty but unsynced directories.\n'
    '    # Every still-present directory, including the root, carries that debt.\n'
    '    observed.dirty_parents.update(\n'
    '        {"", *(name for name, meta in expected.items() if stat.S_ISDIR(meta[2]))}\n'
    '    )\n',
).replace(
    '                observed.in_flight = "RMDIR"\n'
    '                os.rmdir(parts[-1], dir_fd=parent)\n',
    '                child = os.open(parts[-1], DIRECTORY, dir_fd=parent)\n'
    '                opened.append(child)\n'
    '                require(\n'
    '                    identity(os.fstat(child))[:5] == now[:5], "NAMESPACE_FD_CHANGED"\n'
    '                )\n'
    '                parent_name = relative\n'
    '                observed.in_flight = "DIRECTORY_FSYNC"\n'
    '                os.fsync(child)\n'
    '                observed.confirmed_directory_syncs += 1\n'
    '                observed.dirty_parents.discard(relative)\n'
    '                observed.in_flight = "NONE"\n'
    '                # A blocking sync cannot turn stale pre-sync checks into authority.\n'
    '                active()\n'
    '                for outer, name, held, old_parent in edges:\n'
    '                    require(\n'
    '                        identity(os.fstat(held))[:5]\n'
    '                        == old_parent[:5]\n'
    '                        == identity(os.stat(name, dir_fd=outer, follow_symlinks=False))[:5],\n'
    '                        "NAMESPACE_PARENT_NAMED_CHANGED",\n'
    '                    )\n'
    '                require(\n'
    '                    identity(os.fstat(child))[:5]\n'
    '                    == old[:5]\n'
    '                    == identity(os.stat(parts[-1], dir_fd=parent, follow_symlinks=False))[:5],\n'
    '                    "NAMESPACE_DIRECTORY_CHANGED",\n'
    '                )\n'
    '                observed.in_flight = "RMDIR"\n'
    '                os.rmdir(parts[-1], dir_fd=parent)\n',
).replace(
    '                observed.in_flight = "DIRECTORY_FSYNC"\n'
    '                os.fsync(parent)\n'
    '                observed.confirmed_directory_syncs += 1\n'
    '                observed.dirty_parents.remove(parent_name)\n'
    '                observed.in_flight = "NONE"\n',
    '                # Keep the original last-child active/edge checks. The parent\n'
    '                # is synced at its own guarded rmdir boundary (or root return).\n',
).replace(
    '    require(os.listdir(directory) == [marker], "NAMESPACE_UNEXPECTED_FINAL_ENTRIES")\n',
    '    active()\n'
    '    require(identity(os.fstat(directory))[:5] == root_identity, "NAMESPACE_ROOT_CHANGED")\n'
    '    parent_name = ""\n'
    '    observed.in_flight = "DIRECTORY_FSYNC"\n'
    '    os.fsync(directory)\n'
    '    observed.confirmed_directory_syncs += 1\n'
    '    observed.dirty_parents.discard("")\n'
    '    observed.in_flight = "NONE"\n'
    '    active()\n'
    '    require(identity(os.fstat(directory))[:5] == root_identity, "NAMESPACE_ROOT_CHANGED")\n'
    '    require(os.listdir(directory) == [marker], "NAMESPACE_UNEXPECTED_FINAL_ENTRIES")\n',
)
old_ast, new_ast = ast.parse(before), ast.parse(after)
old_defs = {n.name: ast.dump(n, include_attributes=False) for n in old_ast.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
new_defs = {n.name: ast.dump(n, include_attributes=False) for n in new_ast.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
assert old_defs.keys() == new_defs.keys()
assert [name for name in old_defs if old_defs[name] != new_defs[name]] == ["remove_entries"]
(AREA / "namespace_mechanics.py").write_text(after, encoding="utf-8", newline="\n")
subject_sha = hashlib.sha256((AREA / "namespace_mechanics.py").read_bytes()).hexdigest()
diagnostic = (BASELINE / "namespace_cost_diagnostic.py").read_text(encoding="utf-8")
diagnostic = diagnostic.replace("One profiled baseline of unmodified namespace91", "One profiled candidate with sync-before-rmdir")
diagnostic = diagnostic.replace('SUBJECT_SHA = "91fe33760a78b36754f558f4b5f21259924eba0657d59a3ecdfb6ff004ebdd13"', f'SUBJECT_SHA = "{subject_sha}"')
diagnostic = diagnostic.replace('        owner.active()\n        progress = subject.NamespaceProgress()', '        progress = subject.NamespaceProgress()')
diagnostic = diagnostic.replace('        os.timerfd_settime_ns(owner.timer, initial=NAMESPACE_NS, interval=0)', '        owner.active()\n        os.timerfd_settime_ns(owner.timer, initial=NAMESPACE_NS, interval=0)')
diagnostic = diagnostic.replace('"OWN_UID_X86_BASELINE_MEASUREMENT_NOT_NATIVE_ROOT_OR_PHASE"', '"OWN_UID_X86_CANDIDATE_MEASUREMENT_NOT_NATIVE_ROOT_OR_PHASE"')
diagnostic = diagnostic.replace('"prior_native_pending_durability_settled": False,', '"prior_native_pending_durability_settled": False,\n            "own_all_remaining_directory_syncs_confirmed": progress.complete,')
diagnostic = diagnostic.replace('print("NAMESPACE-BASELINE "', 'print("NAMESPACE-CANDIDATE "')
(AREA / "namespace_cost_diagnostic.py").write_text(diagnostic, encoding="utf-8", newline="\n")
for name in ("ANON-GEOMETRY.json", "ORIGINAL-FAST.json"):
    (AREA / name).write_bytes((BASELINE / name).read_bytes())
(AREA / "SOURCE-DELTA.json").write_text(json.dumps({
    "baseline_subject_sha256": hashlib.sha256(OLD.read_bytes()).hexdigest(),
    "candidate_subject_sha256": subject_sha,
    "changed_original_definition_only": "remove_entries",
    "all_other_original_definition_AST_held": True,
    "original_capture_order_active_calls_edge_leaf_checks_preserved": True,
    "new_directory_sync_after_nofollow_open_held_named_identity_before_rmdir": True,
    "post_blocking_fsync_active_edges_and_child_rechecked": True,
    "all_remaining_directories_including_initially_empty_and_root_have_sync_debt": True,
    "root_synced_before_marker_retained_helper_return": True,
    "control_freshness_gap_fix": "Move same owner.active() to immediately before 30s-to-2s timer rearm; v11 unchanged",
    "runtime": "UNRUN",
    "native_cost": "UNKNOWN",
}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"subject_sha256": subject_sha, "changed_original_definition": "remove_entries", "runtime": "UNRUN"}))
