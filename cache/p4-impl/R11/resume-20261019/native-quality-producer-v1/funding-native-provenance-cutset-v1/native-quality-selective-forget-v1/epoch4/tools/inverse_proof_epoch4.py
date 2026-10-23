"""Whole-module inverse normalization proof for the epoch-4 selective-forget draft.

Run: C:/Python314/python.exe -I inverse_proof_epoch4.py <epoch4 folder> <git worktree> <main checkout>

Two independent arguments, both over WHOLE modules (not only functions):

1. Byte inverse. The declared hunks (tools/edits_epoch4.py) are undone last-first on the epoch-4
   bytes (each new text must occur exactly once at that moment); the result must equal the
   preimage bytes exactly. Every differing byte is therefore inside a declared hunk.
2. AST normalization, computed without the hunk table. Module docstring, every import, every
   top-level statement, every class-level statement and every original function (with its
   nested functions, decorators, defaults and annotations) are compared after ast.dump without
   positions. The differences found must equal the declared exception lists below exactly.

The same AST comparison is also run on the preserved epoch-3 draft to record what the
function-only epoch-3 proof could not see.
"""

import ast
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

EPOCH4 = Path(sys.argv[1]).resolve()
WORKTREE = Path(sys.argv[2]).resolve()
MAIN = Path(sys.argv[3]).resolve()
BASE = EPOCH4.parent
PREIMAGES = BASE / "preimages"
EPOCH3 = BASE / "frozen-source4-epoch3"
SOURCE = EPOCH4 / "source"

spec = importlib.util.spec_from_file_location("edits_epoch4", EPOCH4 / "tools" / "edits_epoch4.py")
assert spec is not None and spec.loader is not None
edits = importlib.util.module_from_spec(spec)
spec.loader.exec_module(edits)

PATHS = (edits.PUB, edits.ADM, edits.RSK)
EXPECTED_PREIMAGES = {
    edits.PUB: "c71dae3eaee5c3ab659758811c28467aa222652f0851576279f919590fab8369",
    edits.ADM: "e7014c4dffbab170e8f3daad178fd9633badc8910779ec10ade43e08841771db",
    edits.RSK: "1efbf77070e2b1d80aacd2375ced8061f153ba3b6cb6336428628a90ee7272ef",
}

# Declared normalization exceptions for epoch 4 (everything else must be AST-identical).
DECLARED = {
    edits.PUB: {
        "changed_functions": ["VerdictPublisher.__init__", "VerdictPublisher.forget"],
        "new_top_level": [
            "_offer_native_forget",
            "_forget_descriptors_held",
            "_FORGET_INV_OPERATIONS",
            "_FORGET_OPERATION_DICT",
            "_FORGET_PUBLISHER_DICT",
        ],
        "changed_top_level_values": [],
        "new_class_members": [],
        "changed_class_fields": [],
        "added_imports": [["trader_domain.market_source", "_NativeQualityOperations", None]],
        "removed_imports": [],
    },
    edits.ADM: {
        "changed_functions": [
            "BinanceMarketSource._source_begin",
            "BinanceMarketSource._source_abort",
        ],
        "new_top_level": [
            "_NQ_FORGET",
            "_NQ_FORGET_PUBLISH",
            "_NQ_PUBLISHER_DICT",
            "_NQ_FORGET_CANDIDATE",
            "_NQ_FORGET_EXPANDED",
            "_nq_symbol_tuple",
            "_nq_forget_scope",
            "_nq_forget_owned",
            "_nq_forget_header",
            "_nq_forget_candidate",
            "_nq_forget_abort_action",
            "_nq_forget_lease",
            "_nq_forget_attempt",
            "_nq_forget_publish",
            "_make_forget_checked_lease",
        ],
        "changed_top_level_values": ["_NQ_METHODS", "_NQ_LEASE"],
        "new_class_members": ["BinanceMarketSource._complete_native_forget"],
        "changed_class_fields": [],
        "added_imports": [],
        "removed_imports": [],
    },
    edits.RSK: {
        "changed_functions": ["OwnedMarketController._close"],
        "new_top_level": ["_PendingNativeForget", "_closed_native", "_forgotten_history"],
        "changed_top_level_values": [],
        "new_class_members": ["OwnedMarketController._publish_native_forget"],
        "changed_class_fields": ["_NativeQualityState"],
        "added_imports": [],
        "removed_imports": [],
    },
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dump(node: ast.AST) -> str:
    return ast.dump(node, annotate_fields=True, include_attributes=False)


def names_of(node: ast.stmt) -> list[str]:
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        return [node.name]
    if isinstance(node, ast.Assign):
        return [t.id for t in node.targets if isinstance(t, ast.Name)]
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return [node.target.id]
    if isinstance(node, ast.TypeAlias) and isinstance(node.name, ast.Name):
        return [node.name.id]
    return []


def imports(tree: ast.Module) -> set[tuple[str, str, str | None]]:
    found: set[tuple[str, str, str | None]] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                found.add((node.module or "", alias.name, alias.asname))
        elif isinstance(node, ast.Import):
            for alias in node.names:
                found.add(("", alias.name, alias.asname))
    return found


def functions(tree: ast.Module) -> dict[str, ast.AST]:
    found: dict[str, ast.AST] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            found[node.name] = node
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                    found[f"{node.name}.{item.name}"] = item
    return found


def class_fields(tree: ast.Module) -> dict[str, str]:
    """Each class's header and non-function body, as one normalized dump."""
    found: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            rest = [item for item in node.body if not isinstance(item, ast.FunctionDef)]
            header = (node.name, [dump(b) for b in node.bases], [dump(d) for d in node.decorator_list])
            found[node.name] = repr((header, [dump(item) for item in rest]))
    return found


def signature(node: ast.AST) -> dict[str, object]:
    assert isinstance(node, ast.FunctionDef)
    args = node.args
    return {
        "positional": [a.arg for a in (*args.posonlyargs, *args.args)],
        "keyword_only": [a.arg for a in args.kwonlyargs],
        "defaults": len(args.defaults),
        "kw_defaults": sum(1 for d in args.kw_defaults if d is not None),
        "vararg": args.vararg is not None,
        "kwarg": args.kwarg is not None,
    }


def compare(before_text: str, after_text: str) -> dict[str, object]:
    before, after = ast.parse(before_text), ast.parse(after_text)
    old_funcs, new_funcs = functions(before), functions(after)
    changed = sorted(n for n, f in old_funcs.items() if n in new_funcs and dump(f) != dump(new_funcs[n]))
    removed_funcs = sorted(n for n in old_funcs if n not in new_funcs)
    new_members = sorted(n for n in new_funcs if n not in old_funcs and "." in n)
    old_top = {name: node for node in before.body for name in names_of(node)}
    new_top = {name: node for node in after.body for name in names_of(node)}
    new_top_level = [name for node in after.body for name in names_of(node) if name not in old_top]
    removed_top = sorted(n for n in old_top if n not in new_top)
    changed_values = sorted(
        n
        for n, node in old_top.items()
        if n in new_top
        and not isinstance(node, ast.FunctionDef | ast.ClassDef)
        and dump(node) != dump(new_top[n])
    )
    # Imports are compared name by name below; every other unnamed statement must be equal.
    plain = (ast.Import, ast.ImportFrom)
    unnamed_before = [dump(n) for n in before.body if not names_of(n) and not isinstance(n, plain)]
    unnamed_after = [dump(n) for n in after.body if not names_of(n) and not isinstance(n, plain)]
    order_before = [n for node in before.body for n in names_of(node)]
    order_after = [n for node in after.body for n in names_of(node) if n in old_top]
    old_fields, new_fields = class_fields(before), class_fields(after)
    changed_fields = sorted(n for n, v in old_fields.items() if n in new_fields and v != new_fields[n])
    old_imports, new_imports = imports(before), imports(after)
    return {
        "module_docstring_equal": ast.get_docstring(before, clean=False)
        == ast.get_docstring(after, clean=False),
        "original_functions": len(old_funcs),
        "original_functions_exact": len(old_funcs) - len(changed) - len(removed_funcs),
        "changed_functions": changed,
        "removed_functions": removed_funcs,
        "new_class_members": new_members,
        "new_top_level": new_top_level,
        "removed_top_level": removed_top,
        "changed_top_level_values": changed_values,
        "unnamed_top_level_statements_equal": unnamed_before == unnamed_after,
        "original_top_level_order_preserved": order_before == order_after,
        "changed_class_fields": changed_fields,
        "added_imports": sorted([list(i) for i in new_imports - old_imports]),
        "removed_imports": sorted([list(i) for i in old_imports - new_imports]),
        "signatures": {
            n: {"before": signature(old_funcs[n]), "after": signature(new_funcs[n])} for n in changed
        },
    }


def git_blob(root: Path, rev: str, path: str) -> str:
    data = subprocess.run(
        ["git", "-C", str(root), "show", f"{rev}:{path}"], capture_output=True, check=True
    ).stdout
    return sha(data)


report: dict[str, object] = {"files": {}, "byte_inverse": {}, "epoch3_cross_check": {}}
failures: list[str] = []

# 1. Byte inverse.
current = {p: (SOURCE / p).read_bytes().decode("utf-8") for p in PATHS}
hunks = []
for hunk, path, old, new in reversed(edits.EDITS):
    count = current[path].count(new)
    if count != 1:
        failures.append(f"{hunk}: new text occurs {count} times before its inverse")
        continue
    current[path] = current[path].replace(new, old)
    hunks.append({"hunk": hunk, "path": path, "old_sha256": sha(old.encode()), "new_sha256": sha(new.encode()),
                  "old_lines": old.count("\n"), "new_lines": new.count("\n")})
for path in PATHS:
    restored = current[path].encode("utf-8")
    preimage = (PREIMAGES / path).read_bytes()
    ok = restored == preimage
    if not ok:
        failures.append(f"{path}: inverse does not restore the preimage")
    report["byte_inverse"][path] = {
        "restored_sha256": sha(restored),
        "preimage_sha256": sha(preimage),
        "byte_exact": ok,
    }
report["byte_inverse"]["hunks"] = list(reversed(hunks))
report["byte_inverse"]["hunk_count"] = len(hunks)

# 2. AST normalization (independent of the hunk table) plus whole-file hygiene.
for path in PATHS:
    before = (PREIMAGES / path).read_bytes()
    after = (SOURCE / path).read_bytes()
    result = compare(before.decode("utf-8"), after.decode("utf-8"))
    declared = DECLARED[path]
    checks = {
        "module_docstring_equal": result["module_docstring_equal"] is True,
        "no_removed_functions": result["removed_functions"] == [],
        "no_removed_top_level": result["removed_top_level"] == [],
        "unnamed_top_level_statements_equal": result["unnamed_top_level_statements_equal"] is True,
        "original_top_level_order_preserved": result["original_top_level_order_preserved"] is True,
        "changed_functions_declared": sorted(result["changed_functions"])
        == sorted(declared["changed_functions"]),
        "new_top_level_declared": result["new_top_level"] == declared["new_top_level"],
        "changed_top_level_values_declared": result["changed_top_level_values"]
        == sorted(declared["changed_top_level_values"]),
        "new_class_members_declared": result["new_class_members"]
        == sorted(declared["new_class_members"]),
        "changed_class_fields_declared": result["changed_class_fields"]
        == sorted(declared["changed_class_fields"]),
        "imports_declared": result["added_imports"] == declared["added_imports"]
        and result["removed_imports"] == declared["removed_imports"],
        "no_crlf": b"\r\n" not in after,
        "final_newline": after.endswith(b"\n"),
        "non_ascii_bytes_equal_preimage": sum(1 for b in after if b > 127)
        == sum(1 for b in before if b > 127),
    }
    for name, ok in checks.items():
        if not ok:
            failures.append(f"{path}: {name}")
    preimage_sha = sha(before)
    head_sha = git_blob(WORKTREE, "HEAD", path)
    main_head_sha = git_blob(MAIN, "HEAD", path)
    main_file_sha = sha((MAIN / path).read_bytes())
    worktree_file_sha = sha((WORKTREE / path).read_bytes())
    preimage_checks = {
        "preimage_is_expected": preimage_sha == EXPECTED_PREIMAGES[path],
        "worktree_HEAD_blob_equal": head_sha == preimage_sha,
        "worktree_file_equal": worktree_file_sha == preimage_sha,
        "main_checkout_HEAD_blob_equal": main_head_sha == preimage_sha,
        "main_checkout_file_equal": main_file_sha == preimage_sha,
    }
    for name, ok in preimage_checks.items():
        if not ok:
            failures.append(f"{path}: {name}")
    report["files"][path] = {
        "preimage_sha256": preimage_sha,
        "epoch4_sha256": sha(after),
        "epoch4_bytes": len(after),
        "declared": declared,
        "observed": result,
        "checks": checks,
        "preimage_checks": preimage_checks,
    }

# The NEW test is absent at both HEADs (NEW file, not a modification).
for root, label in ((WORKTREE, "worktree_HEAD"), (MAIN, "main_checkout_HEAD")):
    probe = subprocess.run(
        ["git", "-C", str(root), "cat-file", "-e", f"HEAD:{edits.NEW_TEST}"], capture_output=True
    )
    absent = probe.returncode != 0
    report[f"new_test_absent_at_{label}"] = absent
    if not absent:
        failures.append(f"{edits.NEW_TEST} already exists at {label}")
report["new_test_sha256"] = sha((SOURCE / edits.NEW_TEST).read_bytes())

# 3. Epoch-3 cross check (record only; epoch 3 stays preserved and unchanged).
for path in PATHS:
    before = (PREIMAGES / path).read_text(encoding="utf-8")
    third = (EPOCH3 / path).read_text(encoding="utf-8")
    observed = compare(before, third)
    report["epoch3_cross_check"][path] = {
        "module_docstring_equal": observed["module_docstring_equal"],
        "changed_functions": observed["changed_functions"],
        "new_top_level": observed["new_top_level"],
        "changed_top_level_values": observed["changed_top_level_values"],
        "added_imports": observed["added_imports"],
        "non_ascii_bytes": sum(1 for ch in third.encode("utf-8") if ch > 127),
        "preimage_non_ascii_bytes": sum(1 for ch in before.encode("utf-8") if ch > 127),
    }

report["failures"] = failures
report["verdict"] = "INVERSE_EXACT_DECLARED_ONLY" if not failures else "INVERSE_FAILED"
print(json.dumps(report, indent=1, sort_keys=False))
sys.exit(0 if not failures else 1)
