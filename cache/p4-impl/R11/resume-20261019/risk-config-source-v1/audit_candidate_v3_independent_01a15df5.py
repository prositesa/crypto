"""Independent frozen reader v3 AST/hash review, never imports product/tests."""

import ast
import copy
import hashlib
import json
from pathlib import Path


ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
OUT = HERE / "independent-source-review-01a15df5-v3.json"
EXPECTED = {
    "trader/risk/paper_config.py": ("216e886dc2d2f8dcfa1c9324e9f296869b7f70a43a9ce3feb5c7a517d22720a9", "fae25a644cef441c57561c1aecdace00f945b90941eba3c54b9936edf2525f95"),
    "trader/admin/ctl/virtual_account.py": ("0537228eebd88143ab0e1ead58fa3ee7c955b4245b2cb383dfbabd6a4ceaf3c3", "0a62fb9016956d16fd309556ff5e905ee95d546d6c43936a4261e3cb57e55b8c"),
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def dump(node):
    return ast.dump(node, include_attributes=False)


def definitions(tree, prefix=""):
    result = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            result.update(definitions(node, prefix + node.name + "."))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result[prefix + node.name] = node
    return result


def assignment(tree, name):
    return next(n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in n.targets))


def symbols(tree):
    result = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            result.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            result.update(a.asname or a.name.split(".")[0] for a in node.names)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                result.update(n.id for n in ast.walk(target) if isinstance(n, ast.Name))
    return result


def module_rows(tree):
    return {row.elts[0].value.id: row.elts[1] for row in assignment(tree, "_NATIVE_GLOBAL_NAMES").value.elts
            if isinstance(row.elts[0], ast.Attribute) and isinstance(row.elts[0].value, ast.Name)}


def method_rows(tree, name):
    node = assignment(tree, name).value
    if isinstance(node, ast.Dict):
        return {ast.unparse(key): value for key, value in zip(node.keys, node.values, strict=True)}
    return {ast.unparse(row.elts[0]): row.elts[1] for row in node.elts if isinstance(row, ast.Tuple)}


assert not OUT.exists()
trees, originals, pins, def_proofs = {}, {}, {}, {}
for name, (candidate_sha, actual_sha) in EXPECTED.items():
    candidate = (HERE / "candidates-v3/src" / name).read_bytes()
    actual = (ROOT / "src" / name).read_bytes()
    assert sha(candidate) == candidate_sha and sha(actual) == actual_sha
    trees[name], originals[name] = ast.parse(candidate), ast.parse(actual)
    old, new = definitions(originals[name]), definitions(trees[name])
    changed = [key for key in old if key not in new or dump(old[key]) != dump(new[key])]
    added = sorted(set(new) - set(old))
    assert changed == (["_capture_core_guards"] if "risk/paper_config" in name else [])
    def_proofs[name] = {"changed_old_definitions": changed, "added_definitions": added, "all_other_old_method_and_function_AST_exact": True}
    pins[name] = {"candidate_sha256": candidate_sha, "actual_preimage_sha256": actual_sha}
config = trees["trader/risk/paper_config.py"]
admin = trees["trader/admin/ctl/virtual_account.py"]
old_admin = originals["trader/admin/ctl/virtual_account.py"]
old_rows, new_rows = module_rows(old_admin), module_rows(admin)
assert set(old_rows) == set(new_rows)
assert [name for name in old_rows if dump(old_rows[name]) != dump(new_rows[name])] == ["_paper_config_module"]
new_names = set(ast.literal_eval(new_rows["_paper_config_module"])) - set(ast.literal_eval(old_rows["_paper_config_module"]))
assert len(new_names) == 21 and len(ast.literal_eval(new_rows["_paper_config_module"])) == 53
assert all(name in symbols(config) for name in ast.literal_eval(new_rows["_paper_config_module"]))
old_methods, new_methods = method_rows(old_admin, "_NATIVE_METHOD_NAMES"), method_rows(admin, "_NATIVE_METHOD_NAMES")
assert set(old_methods) == set(new_methods)
assert [name for name in old_methods if dump(old_methods[name]) != dump(new_methods[name])] == ["PaperConfigurationOwner"]
added_methods = set(ast.literal_eval(new_methods["PaperConfigurationOwner"])) - set(ast.literal_eval(old_methods["PaperConfigurationOwner"]))
assert added_methods == {"risk_selection", "_read_risk_selection"}
assert all("PaperConfigurationOwner." + name in definitions(config) for name in added_methods)
assert dump(assignment(admin, "_GUARD_METHOD_NAMES")) == dump(assignment(old_admin, "_GUARD_METHOD_NAMES"))
normalized = copy.deepcopy(admin)
normalized_rows = module_rows(normalized)
normalized_rows["_paper_config_module"].elts = [n for n in normalized_rows["_paper_config_module"].elts if n.value not in new_names]
normalized_methods = method_rows(normalized, "_NATIVE_METHOD_NAMES")
normalized_methods["PaperConfigurationOwner"].elts = [n for n in normalized_methods["PaperConfigurationOwner"].elts if n.value not in added_methods]
assert dump(normalized) == dump(old_admin)
new_defs = definitions(config)
assert set(def_proofs["trader/risk/paper_config.py"]["added_definitions"]) == {
    "PaperConfigurationOwner._read_risk_selection", "PaperConfigurationOwner.risk_selection",
    "_risk_read_slots", "_risk_read_model_storage", "_risk_read_model_guards", "_risk_read_models_current",
}
read = new_defs["PaperConfigurationOwner._read_risk_selection"]
public = new_defs["PaperConfigurationOwner.risk_selection"]
assert any(isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "source_current" for t in n.targets)
           and dump(n.value) == dump(ast.parse("PaperConfigurationOwner._fee_current", mode="eval").body) for n in read.body)
assert any(isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "read_selection" for t in n.targets)
           and dump(n.value) == dump(ast.parse("PaperConfigurationOwner._read_risk_selection", mode="eval").body) for n in public.body)
for method, call_name in ((read, "source_current"), (public, "read_selection")):
    calls = [n for n in ast.walk(method) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == call_name]
    assert calls and all(isinstance(n.args[0], ast.Name) and n.args[0].id == "self" for n in calls)
assert not any(isinstance(n, ast.With) for n in ast.walk(read))
read_text = ast.unparse(read)
assert "_risk_read_slots(selected)" in read_text and "_risk_read_slots(registered)" in read_text
assert "_risk_read_model_guards(selected)" in read_text and "_risk_read_model_guards(registered)" in read_text
assert read_text.count("models_current(storages, links)") == 2
assert read_text.count("source_current(self, root, active, slots)") == 2
assert read_text.count("self._binding is not binding") == 2
storage_text = ast.unparse(new_defs["_risk_read_model_storage"])
assert storage_text.index("any((type(name) is not str for name in raw))") < storage_text.index("set(raw)")
assert "fee_rates" not in read_text and "_estimate" not in read_text and "now_utc_ns" not in read_text
core_text = ast.unparse(new_defs["_capture_core_guards"])
assert "'PaperConfigurationOwner'" in core_text
review = {
    "schema": "same-r11-independent-risk-selection-reader-v3-source-review-v1", "reviewer": "/root/r11_next_review",
    "status": "CLEAR bounded CACHE source only; not adopted or runtime accepted",
    "scope": "Source/hash/AST only; no product imports, tests, clock/network, tracked edits or fullgate rerun.",
    "candidate_pins": pins, "definition_proofs": def_proofs,
    "admin_guard_proof": {"only_method_row": "_NATIVE_METHOD_NAMES[PaperConfigurationOwner]", "added_methods": sorted(added_methods),
        "only_module_row": "_paper_config_module.__dict__", "new_module_names": sorted(new_names), "all53_exports_statically_declared": True,
        "paper_guard_method_and_global_rows_unchanged": True, "entire_old_admin_AST_restored_after_removing_only_approved_literals": True},
    "v1_v2_findings_closed": ["Both active and original native risk graphs now have getter-only history-row Cslot and model-storage/scalar/metadata guards before and after copying.",
        "Exact native str-key scan precedes set/hash comparison and retained binding lookups on both graphs.",
        "Read/source operations are retained from original class and called with explicit self; instance shadows cannot donate internal callbacks. Owner module class alias is pinned."],
    "semantics": "Existing no-argument owner returns detached existing PaperRiskSelection only from its actual fixed same-root ACTIVE native association. Full original copy/equality stays off-lock; root/source closure, native model/history mutation or changed operation refuses. No fee numeric-usability, WorkingLimits, loader/validator/clock reads, public source token or publication path added.",
    "limits": "This is historical configured operand evidence, not effective limits, full policy/18P/69/native ENTRY. No synchronized proof against arbitrary coordinated private-memory A-B-A writes or interception of public lookup before original body. Existing fee final publication cutset and private-history limitation are unchanged; new full history traversal is getter-only/off-lock.",
    "remaining": "Root exact scope claim/sync, reviewed getter35 tests, actual adoption/static/focused/full Linux verification. Current fee fullgate RED remains unaccepted."
}
OUT.write_text(json.dumps(review, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(OUT), "sha256": sha(OUT.read_bytes()), "conclusion": review["status"]}))
