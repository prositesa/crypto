"""Static inverse proof of the B7 CALL_ATTEMPT candidate (cache tool, no product change).

1. Byte-exact inverse: undoing every anchored edit of the two build scripts on the candidates
   (in reverse order) and dropping the appended tails gives the pinned preimages byte for byte.
2. Whole-module AST map: every top-level definition of each preimage is classified against the
   candidate as EXACT (same AST) or as one of the DECLARED changes, with the declared change
   checked to be additive (old import names kept in order, old enum members and registry rows
   kept as a prefix, old assertions of the golden test kept except the declared subscript).

Usage: python -I prove_inverse_static.py <b7-call-attempt-v1 folder> <out.json> [<goldens.json>]
(the goldens file name inside the folder; default goldens-input-v2.json, the v2 pins).
"""

import ast
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def undo(text: str, old: str, new: str, what: str) -> str:
    if text.count(new) != 1:
        raise SystemExit(f"inverse {what}: the new fragment is not there exactly once")
    return text.replace(new, old)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def inverse_records(build: ModuleType, candidate: str) -> str:
    if not candidate.endswith(build.REPLAY_SECTION):
        raise SystemExit("inverse records: the replay section is not the tail")
    text = candidate[: -len(build.REPLAY_SECTION)]
    text = undo(text, build.MODELS_OLD, build.MODELS_NEW, "RECORD_MODELS")
    text = undo(
        text, build.ATTEMPT_ANCHOR, build.ATTEMPT_SECTION + build.ATTEMPT_ANCHOR, "attempts"
    )
    text = undo(text, build.KIND_OLD, build.KIND_NEW, "RecordKind")
    text = undo(text, build.IMPORT_WIRE_OLD, build.IMPORT_WIRE_NEW, "import brain_wire")
    text = undo(text, build.IMPORT_PACK_OLD, build.IMPORT_PACK_NEW, "import brain_pack")
    text = undo(text, build.IMPORT_RE_OLD, build.IMPORT_RE_NEW, "import hashlib")
    text = undo(text, build.DOC_OWNER_OLD, build.DOC_OWNER_NEW, "doc owner")
    text = undo(text, build.DOC_ATTEMPT_OLD, build.DOC_ATTEMPT_NEW, "doc attempts")
    return undo(text, build.DOC_KINDS_OLD, build.DOC_KINDS_NEW, "doc kinds")


def inverse_tests(build: ModuleType, candidate: str, goldens: dict[str, str]) -> str:
    tail = build.NEW_TESTS
    for name in ("GOLDEN_TIP_WITH_ATTEMPT", "GOLDEN_ATTEMPT_TIP"):
        tail = tail.replace(f"@@{name}@@", goldens[name])
    tail = "\n\n" + tail
    if not candidate.endswith(tail):
        raise SystemExit("inverse tests: the new tests are not the tail")
    text = candidate[: -len(tail)]
    text = undo(text, build.GOLDEN_OLD, build.GOLDEN_NEW, "golden test")
    text = undo(text, build.TAIL_IMPORTS_OLD, build.TAIL_IMPORTS_NEW, "tail imports")
    text = undo(text, build.OUTPUTS_OLD, build.OUTPUTS_NEW, "record imports")
    return undo(text, build.IMPORTS_OLD, build.IMPORTS_NEW, "builder imports")


def key_of(node: ast.stmt) -> str:
    if isinstance(node, ast.FunctionDef | ast.ClassDef):
        return node.name
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id
    if isinstance(node, ast.Assign):
        return ",".join(ast.dump(target) for target in node.targets)
    if isinstance(node, ast.ImportFrom):
        return f"from {node.module}"
    if isinstance(node, ast.Import):
        return "import " + ",".join(alias.name for alias in node.names)
    return f"{type(node).__name__}:{ast.dump(node)[:80]}"


def top_level(tree: ast.Module) -> dict[str, ast.stmt]:
    nodes: dict[str, ast.stmt] = {}
    previous = ""
    for index, node in enumerate(tree.body):
        if index == 0 and isinstance(node, ast.Expr):
            nodes["<module docstring>"] = node
            continue
        # An attribute docstring belongs to the node before it.
        name = f"{previous}#doc" if isinstance(node, ast.Expr) else key_of(node)
        previous = name
        if name in nodes:
            raise SystemExit(f"duplicate top-level key {name}")
        nodes[name] = node
    return nodes


def additive_import(old: ast.ImportFrom, new: ast.ImportFrom) -> list[str] | None:
    old_names = [alias.name for alias in old.names]
    new_names = [alias.name for alias in new.names]
    kept = [name for name in new_names if name in old_names]
    if old.module != new.module or kept != old_names:
        return None
    return [name for name in new_names if name not in old_names]


def classify(old_tree: ast.Module, new_tree: ast.Module) -> dict[str, object]:
    old_nodes, new_nodes = top_level(old_tree), top_level(new_tree)
    exact, changed, missing = [], {}, []
    for name, node in old_nodes.items():
        other = new_nodes.get(name)
        if other is None:
            missing.append(name)
        elif ast.dump(node) == ast.dump(other):
            exact.append(name)
        elif isinstance(node, ast.ImportFrom) and isinstance(other, ast.ImportFrom):
            added = additive_import(node, other)
            changed[name] = {"kind": "import names added", "added": added}
        else:
            changed[name] = {"kind": "body changed"}
    added_names = [name for name in new_nodes if name not in old_nodes]
    return {"exact": exact, "changed": changed, "missing": missing, "added": added_names}


def records_detail(old_tree: ast.Module, new_tree: ast.Module) -> dict[str, object]:
    old_nodes, new_nodes = top_level(old_tree), top_level(new_tree)
    old_kind, new_kind = old_nodes["RecordKind"], new_nodes["RecordKind"]
    assert isinstance(old_kind, ast.ClassDef) and isinstance(new_kind, ast.ClassDef)
    kind_prefix = [ast.dump(n) for n in new_kind.body[: len(old_kind.body)]] == [
        ast.dump(n) for n in old_kind.body
    ]
    appended = [ast.unparse(n) for n in new_kind.body[len(old_kind.body) :]]
    old_models, new_models = old_nodes["RECORD_MODELS"], new_nodes["RECORD_MODELS"]
    assert isinstance(old_models, ast.AnnAssign) and isinstance(new_models, ast.AnnAssign)
    old_dict = old_models.value.args[0]  # type: ignore[union-attr]
    new_dict = new_models.value.args[0]  # type: ignore[union-attr]
    rows_prefix = [ast.dump(k) for k in new_dict.keys[: len(old_dict.keys)]] == [
        ast.dump(k) for k in old_dict.keys
    ] and [ast.dump(v) for v in new_dict.values[: len(old_dict.values)]] == [
        ast.dump(v) for v in old_dict.values
    ]
    rows_added = [
        f"{ast.unparse(k)}: {ast.unparse(v)}"
        for k, v in zip(
            new_dict.keys[len(old_dict.keys) :], new_dict.values[len(old_dict.values) :], strict=True
        )
    ]
    other_annotation = ast.dump(old_models.annotation) == ast.dump(new_models.annotation)
    old_doc = old_nodes["<module docstring>"]
    new_doc = new_nodes["<module docstring>"]
    assert isinstance(old_doc, ast.Expr) and isinstance(new_doc, ast.Expr)
    old_lines = str(ast.literal_eval(old_doc.value)).splitlines()
    new_lines = str(ast.literal_eval(new_doc.value)).splitlines()
    not_verbatim = [line for line in old_lines if line not in new_lines]
    extended = all(
        any(other.startswith(line.rstrip(".")) and other != line for other in new_lines)
        for line in not_verbatim
    )
    return {
        "RecordKind_old_members_prefix_exact": kind_prefix,
        "RecordKind_appended": appended,
        "RECORD_MODELS_old_rows_prefix_exact": rows_prefix and other_annotation,
        "RECORD_MODELS_rows_added": rows_added,
        "module_docstring_old_lines_not_verbatim": not_verbatim,
        "module_docstring_those_lines_only_extended": extended,
        "module_docstring_lines_old_new": [len(old_lines), len(new_lines)],
    }


def tests_detail(old_tree: ast.Module, new_tree: ast.Module) -> dict[str, object]:
    old_nodes, new_nodes = top_level(old_tree), top_level(new_tree)
    old_golden, new_golden = (
        old_nodes["test_the_sample_journal_has_a_pinned_tip"],
        new_nodes["test_the_sample_journal_has_a_pinned_tip"],
    )
    assert isinstance(old_golden, ast.FunctionDef) and isinstance(new_golden, ast.FunctionDef)
    return {
        "SAMPLES_before": ast.unparse(old_nodes["SAMPLES"]),
        "SAMPLES_after": ast.unparse(new_nodes["SAMPLES"]),
        "golden_test_before": [ast.unparse(n) for n in old_golden.body],
        "golden_test_after": [ast.unparse(n) for n in new_golden.body],
        "golden_test_signature_exact": ast.dump(old_golden.args) == ast.dump(new_golden.args)
        and old_golden.decorator_list == new_golden.decorator_list == [],
        "GOLDEN_TIP_exact": ast.dump(old_nodes["GOLDEN_TIP"]) == ast.dump(new_nodes["GOLDEN_TIP"]),
    }


def main() -> int:
    root, out = Path(sys.argv[1]), Path(sys.argv[2])
    goldens_name = sys.argv[3] if len(sys.argv) > 3 else "goldens-input-v2.json"
    build_records = load(root / "tools" / "build_candidate_records.py", "build_records")
    build_tests = load(root / "tools" / "build_candidate_tests.py", "build_tests")
    goldens = json.loads((root / goldens_name).read_text(encoding="utf-8"))
    pairs = {
        "src/trader_domain/brain_records.py": build_records.PREIMAGE_SHA256,
        "tests/unit/brain/test_records.py": build_tests.PREIMAGE_SHA256,
    }
    report: dict[str, object] = {}
    for path, pin in pairs.items():
        old_bytes = (root / "preimage" / path).read_bytes()
        new_bytes = (root / "source" / path).read_bytes()
        candidate = new_bytes.decode("utf-8")
        if path.endswith("brain_records.py"):
            inverse = inverse_records(build_records, candidate)
        else:
            inverse = inverse_tests(build_tests, candidate, goldens)
        old_tree, new_tree = ast.parse(old_bytes), ast.parse(new_bytes)
        entry: dict[str, object] = {
            "preimage_sha256": sha(old_bytes),
            "preimage_matches_pin": sha(old_bytes) == pin,
            "candidate_sha256": sha(new_bytes),
            "candidate_bytes": len(new_bytes),
            "byte_exact_inverse": inverse.encode("utf-8") == old_bytes,
            "inverse_sha256": sha(inverse.encode("utf-8")),
            "ast_map": classify(old_tree, new_tree),
        }
        if path.endswith("brain_records.py"):
            entry["declared"] = records_detail(old_tree, new_tree)
        else:
            entry["declared"] = tests_detail(old_tree, new_tree)
        report[path] = entry
    records_map = report["src/trader_domain/brain_records.py"]["ast_map"]  # type: ignore[index]
    tests_map = report["tests/unit/brain/test_records.py"]["ast_map"]  # type: ignore[index]
    expected_records_changed = {
        "<module docstring>",
        "from trader_domain.brain_pack",
        "from trader_domain.brain_wire",
        "RecordKind",
        "RECORD_MODELS",
    }
    expected_tests_changed = {
        "from tests.unit.brain.discussion_builders",
        "from tests.unit.brain.pack_builders",
        "from tests.unit.brain.record_builders",
        "from trader_domain.brain_catalog",
        "from trader_domain.brain_records",
        "from trader_domain.brain_wire",
        "from trader_domain.canonical_json",
        "SAMPLES",
        "test_the_sample_journal_has_a_pinned_tip",
    }
    v1_readers = ("chain", "JournalEntry", "_record_of", "read_entry", "verify_chain", "AiCallRecord")
    report["verdict"] = {
        "byte_exact_inverse_both": all(
            entry["byte_exact_inverse"] and entry["preimage_matches_pin"]  # type: ignore[index]
            for entry in report.values()
            if isinstance(entry, dict)
        ),
        "records_changed_only_declared": set(records_map["changed"]) == expected_records_changed,
        "records_nothing_missing": records_map["missing"] == [],
        "v1_readers_and_ai_call_ast_exact": all(name in records_map["exact"] for name in v1_readers),
        "tests_changed_only_declared": set(tests_map["changed"]) == expected_tests_changed,
        "tests_nothing_missing": tests_map["missing"] == [],
        "imports_only_add_names": all(
            value["kind"] != "import names added" or value["added"] is not None
            for mapping in (records_map["changed"], tests_map["changed"])
            for value in mapping.values()
        ),
    }
    verdict = report["verdict"]
    assert isinstance(verdict, dict)
    verdict["PASS"] = all(verdict.values())
    out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(verdict, indent=1))
    return 0 if verdict["PASS"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
