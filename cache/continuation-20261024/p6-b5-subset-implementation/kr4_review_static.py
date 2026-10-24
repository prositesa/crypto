"""Cache-only independent B5 source review: parse bytes, never import project code."""
from __future__ import annotations

import ast
import copy
import hashlib
import json
from pathlib import Path
import tomllib

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
WT = ROOT / ".claude/worktrees/kimi-p6-chatgpt"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def assigned(node: ast.AST) -> str | None:
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        return node.targets[0].id
    return None


def definitions(module: ast.Module) -> dict[str, str]:
    return {
        node.name: dump(node)
        for node in module.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }


def main() -> None:
    ready_path = HERE / "source-ready.json"
    ready = json.loads(ready_path.read_text(encoding="utf-8"))
    pins: dict[str, dict[str, str]] = {}
    changes = {}
    for rel, expected in ready["owned_pins"].items():
        current = WT / rel
        before = HERE / "preimage" / rel
        frozen = HERE / "frozen" / rel
        assert sha(current) == expected == sha(frozen), rel
        assert sha(before) == ready["before_pins"][rel], rel
        pins[rel] = {"before": sha(before), "current": sha(current), "frozen": sha(frozen)}
        old_defs, new_defs = definitions(tree(before)), definitions(tree(current))
        changes[rel] = {
            "unchanged_definitions": sorted(k for k in old_defs.keys() & new_defs.keys() if old_defs[k] == new_defs[k]),
            "changed_definitions": sorted(k for k in old_defs.keys() & new_defs.keys() if old_defs[k] != new_defs[k]),
            "removed_or_renamed": sorted(old_defs.keys() - new_defs.keys()),
            "added_or_renamed": sorted(new_defs.keys() - old_defs.keys()),
        }
    for rel, expected in ready["preserved_dependency_pins"].items():
        assert sha(WT / rel) == expected, rel

    rel = "src/trader_domain/brain_specs.py"
    old, new = tree(HERE / "preimage" / rel), tree(WT / rel)
    assert definitions(old) == definitions(new)
    revised = copy.deepcopy(new)
    revised.body[0] = copy.deepcopy(old.body[0])
    clean = []
    remove_following_doc = False
    for node in revised.body:
        if remove_following_doc:
            assert isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
            remove_following_doc = False
            continue
        if assigned(node) in {"DECIDERS_PROFILE_SHA256", "DECIDERS_SUBSET_SHA256"}:
            remove_following_doc = True
            continue
        clean.append(node)
    revised.body = clean
    old_i = next(i for i, n in enumerate(old.body) if assigned(n) == "CODEX_ARGV")
    new_i = next(i for i, n in enumerate(revised.body) if assigned(n) == "CODEX_ARGV")
    revised.body[new_i:new_i + 2] = copy.deepcopy(old.body[old_i:old_i + 2])
    assert dump(revised) == dump(old)
    old_argv = ast.literal_eval(old.body[old_i].value)
    new_argv = ast.literal_eval(new.body[next(i for i, n in enumerate(new.body) if assigned(n) == "CODEX_ARGV")].value)
    assert old_argv == new_argv + ("-o", "{last_file}")

    profile_path = WT / "src/trader_safebox/attestd/data/deciders.toml"
    profile = tomllib.loads(profile_path.read_text(encoding="utf-8"))
    fields = ("binary", "version", "tree_sha256", "argv", "env", "prompt_via", "system_via", "model_pattern")
    projection = {"format": 1, "profiles": {}}
    for row in profile["profiles"]:
        selected = {key: row[key] for key in fields}
        selected["tree_sha256"] = selected["tree_sha256"] or None
        projection["profiles"][row["provider"]] = selected
    subset_bytes = (json.dumps(projection, sort_keys=True, ensure_ascii=True, separators=(",", ":")) + "\n").encode("ascii")
    subset_sha = hashlib.sha256(subset_bytes).hexdigest()
    assert subset_sha == ready["subset_sha256"]
    assert all(row["tree_sha256"] is None for row in projection["profiles"].values())
    assert sha(profile_path) == ready["profile_sha256"]

    manifest_path = WT / "src/trader_safebox/data/MANIFEST.toml"
    manifest_text = manifest_path.read_text(encoding="utf-8")
    manifest_has_new_test_pin = ready["owned_pins"]["tests/safebox/attestd/test_spawn_profile.py"] in manifest_text
    receipt = {
        "status": "INDEPENDENT_SOURCE_REVIEW_CLOSED",
        "issues": [],
        "scope": "Frozen four-path B5 execution subset only; no tests/imports/Git/provider calls or tracked edits.",
        "source_ready": {"path": str(ready_path), "sha256": sha(ready_path)},
        "owned_pins": pins,
        "preserved_dependencies": ready["preserved_dependency_pins"],
        "ast": {"definition_changes": changes, "production_all_19_definitions_exact": len(definitions(old)) == 19,
                "production_module_exact_after_reversing_only_declared_docs_two_pins_and_codex_pair": dump(revised) == dump(old)},
        "static_profile": {"profile_sha256": sha(profile_path), "canonical_eight_field_subset_sha256": subset_sha,
                           "provider_count": len(projection["profiles"]), "all_tree_pins_unknown_held": True},
        "review_findings": [
            "CODEX_ARGV removes exactly the final -o/{last_file}; sandbox read-only, model/schema flags, -c overrides, env, parser/output-kind and provider ABIs are unchanged.",
            "Three independent boundary controls compare literal whole-profile bytes, actual eight-field projection equality and separately literal canonical projection SHA. Direct SI8 equality replaces the temporary Codex stripping exception.",
            "Codex render test now rejects the retired last_file argument as an unused override; pipe/JSONL assertion pins the intended no-provider-writable-file contract.",
            "Static SHA constants convey provenance only. L0 neither imports nor opens SAFE_BOX; all prior unknown tree facts remain None/HELD. This grants no authenticated release, runtime execution or custody authority.",
            "All other 19 production definitions, existing provider/parser/prep/B6/SI8 dependencies and unchanged test definitions are preserved; native eight-node proof is ROOT/author responsibility."
        ],
        "manifest": {"path": str(manifest_path), "sha256": sha(manifest_path), "contains_updated_existing_test_file_sha": manifest_has_new_test_pin,
                     "obligation": "ROOT maintains the existing MANIFEST test FILE row before native evidence."},
        "checks_executed": {"project_imports": 0, "pytest": 0, "native": 0, "providers": 0},
        "not_claimed": ["Native eight changed nodes green", "Full B6 or SI6A acceptance", "Accepted CLI tree pins or attested provider execution"]
    }
    out = HERE / "kr4-source-review.json"
    out.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": receipt["status"], "receipt": str(out), "sha256": sha(out), "definitions": len(definitions(old)), "manifest_new_pin": manifest_has_new_test_pin}, indent=2))


if __name__ == "__main__":
    main()
