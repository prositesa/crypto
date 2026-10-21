"""Independent AST/hash-only review of frozen retained-model v4; no imports/tests."""

import ast
import copy
import hashlib
import json
from pathlib import Path


ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
DIRECTORY = HERE / "retained-model-binding-v4"
OUT = DIRECTORY / "independent-review-01a15df5.json"
HELPER = "_retained_model_links_current"
PINS = {
    "src/trader/risk/paper_config.py": ("candidate-paper_config.py", "fae25a644cef441c57561c1aecdace00f945b90941eba3c54b9936edf2525f95", "cd5df47482da22f09f555a77e3c3574cefeb44e29bef68e2f12eb1629f5e5639"),
    "src/trader/admin/ctl/virtual_account.py": ("candidate-virtual_account.py", "0a62fb9016956d16fd309556ff5e905ee95d546d6c43936a4261e3cb57e55b8c", "df25a0d0d6625d0fd29a98534a75c37242e52adb1571ca11c8a4c7742111bd35"),
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def dumped(node):
    return ast.dump(node, include_attributes=False)


def function(tree, name):
    return next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)


def symbols(tree):
    names = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update(alias.asname or alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                names.update(n.id for n in ast.walk(target) if isinstance(n, ast.Name))
    return names


class StripHelper(ast.NodeTransformer):
    removed = 0

    def visit_Tuple(self, node):
        node = self.generic_visit(node)
        original = len(node.elts)
        node.elts = [n for n in node.elts if not (isinstance(n, ast.Constant) and n.value == HELPER)]
        self.removed += original - len(node.elts)
        return node


assert not OUT.exists()
trees, originals, evidence = {}, {}, {}
for actual_name, (candidate_name, candidate_sha, original_sha) in PINS.items():
    candidate = (DIRECTORY / candidate_name).read_bytes()
    original = (ROOT / actual_name).read_bytes()
    assert sha(candidate) == candidate_sha and sha(original) == original_sha
    trees[actual_name] = ast.parse(candidate.decode("utf-8"))
    originals[actual_name] = ast.parse(original.decode("utf-8"))
    evidence[actual_name] = {"candidate_sha256": candidate_sha, "actual_before_sha256": original_sha}
config_name, admin_name = PINS
config, old_config = trees[config_name], originals[config_name]
admin, old_admin = trees[admin_name], originals[admin_name]
inventory = next(n for n in admin.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "_NATIVE_GLOBAL_NAMES" for t in n.targets)).value
rows = {row.elts[0].value.id: row.elts[1] for row in inventory.elts
        if isinstance(row, ast.Tuple) and isinstance(row.elts[0], ast.Attribute)
        and isinstance(row.elts[0].value, ast.Name) and row.elts[0].attr == "__dict__"}
config_row = rows["_paper_config_module"]
config_literals = ast.literal_eval(config_row)
assert config_literals.count(HELPER) == 1
assert HELPER not in ast.literal_eval(rows["_paper_guard_module"])
assert all(name in symbols(config) for name in config_literals)
assert len(config_literals) == 32
admin_strip = StripHelper()
assert dumped(admin_strip.visit(copy.deepcopy(admin))) == dumped(old_admin)
assert admin_strip.removed == 1

old_binding, binding = function(old_config, "_binding_current"), function(config, "_binding_current")
assert [dumped(n) for n in old_binding.body[1:-2]] == [dumped(n) for n in binding.body[1:-2]]
branch = binding.body[-2]
assert isinstance(branch, ast.If) and dumped(branch.test) == dumped(ast.parse("not retained_model", mode="eval").body)
assert len(branch.body) == 1 and not branch.orelse
assert dumped(branch.body[0]) == dumped(old_binding.body[-2])
tail = binding.body[-1].value
assert isinstance(tail, ast.IfExp) and isinstance(tail.orelse, ast.Constant) and tail.orelse.value is True
assert dumped(tail) == dumped(ast.parse("_retained_model_links_current(binding, producer_storage) if retained_model else True", mode="eval").body)
assert len(binding.args.kwonlyargs) == 1 and binding.args.kwonlyargs[0].arg == "retained_model"
assert isinstance(binding.args.kw_defaults[0], ast.Constant) and binding.args.kw_defaults[0].value is False
retained_calls = [n for n in ast.walk(config) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_binding_current" and n.keywords]
assert len(retained_calls) == 1 and len(retained_calls[0].keywords) == 1
assert retained_calls[0].keywords[0].arg == "retained_model" and retained_calls[0].keywords[0].value.value is True
owner = next(n for n in config.body if isinstance(n, ast.ClassDef) and n.name == "PaperConfigurationOwner")
fee_current = function(owner, "_fee_current")
assert any(n is retained_calls[0] for n in ast.walk(fee_current))
capture = function(config, "_capture_core_guards")
assert any(isinstance(n, ast.If) and isinstance(n.test, ast.Name) and n.test.id == "positive"
           and any(isinstance(child, ast.AugAssign) and isinstance(child.target, ast.Name) and child.target.id == "helper_names"
                   and any(isinstance(value, ast.Constant) and value.value == HELPER for value in child.value.elts)
                   for child in n.body) for n in ast.walk(capture))
capture_strip = StripHelper()
assert dumped(capture_strip.visit(copy.deepcopy(capture))) == dumped(function(old_config, "_capture_core_guards"))
assert capture_strip.removed == 1

# Everything outside the explicitly reviewed additions/call/docstrings is exact.
normal = copy.deepcopy(config)
normal.body[0] = copy.deepcopy(old_config.body[0])
normal.body = [n for n in normal.body if not isinstance(n, ast.FunctionDef) or n.name != HELPER]
for index, node in enumerate(normal.body):
    if isinstance(node, ast.FunctionDef) and node.name == "_binding_current":
        normal.body[index] = copy.deepcopy(old_binding)
    elif isinstance(node, ast.FunctionDef) and node.name == "_capture_core_guards":
        normal.body[index] = copy.deepcopy(function(old_config, "_capture_core_guards"))
    elif isinstance(node, ast.ClassDef) and node.name == "PaperConfigurationOwner":
        old_owner = next(n for n in old_config.body if isinstance(n, ast.ClassDef) and n.name == node.name)
        method = function(node, "fee_rates")
        method.body[0] = copy.deepcopy(function(old_owner, "fee_rates").body[0])
        for call in ast.walk(function(node, "_fee_current")):
            if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "_binding_current":
                call.keywords = []
assert dumped(normal) == dumped(old_config)
assert HELPER in symbols(config)
assert HELPER not in symbols(ast.parse((ROOT / "src/trader/risk/paper_guard.py").read_text(encoding="utf-8")))
freeze_bytes = (HERE / "focused-repair-before.json").read_bytes()
assert sha(freeze_bytes) == "07e443f6fd6fa401c4b4cd7be2d8c10dce25386b7d9f2aff3e6344d1f55791ab"
pins = json.loads(freeze_bytes)["pins"]
assert len(pins) == 965 and all(sha((ROOT / name).read_bytes()) == value for name, value in pins.items())
review = {
    "schema": "same-r11-independent-retained-model-v4-source-review-v1", "reviewer": "/root/r11_next_review",
    "scope": "Source/AST/hash only; no product imports, runtime, tests or tracked edits.",
    "candidate_pins": evidence, "actual965_before_adoption_still_exact": True,
    "default_initial_common_prefix_and_link_loop_AST_exact": True,
    "default_return_literal_True_and_retained_default_False": True,
    "only_retained_caller": "PaperConfigurationOwner._fee_current",
    "admin_helper_association": {"module": "_paper_config_module.__dict__", "line": config_row.lineno, "literal_count": 32, "all_literal_exports_AST_declared": True,
        "helper_absent_paper_guard_table_and_module": True, "remove_sole_new_literal_restores_actual_admin_AST": True},
    "owner_positive_core_helper_pin_present": True,
    "all_other_config_AST_exact_after_explicit_change_normalization": True,
    "conclusion": "CLEAR for bounded adoption: retained mode recognizes exactly one original producer-storage alive True-to-False and stage exact-str COMPLETE-to-ENDED pair. Every link wrapper and other storage/identity remains strict; same-root ACTIVE actual owner/association checks remain unchanged.",
    "limits": "Source review only. Recognizing final lifecycle state plus held installed-finalizer identity does not prove finalizer execution against arbitrary private-memory writing. Native positive/hostile controls and full Linux gate remain required; no full R11/ENTRY completion."
}
OUT.write_text(json.dumps(review, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(OUT), "sha256": sha(OUT.read_bytes()), "source_pins": evidence, "conclusion": "CLEAR source only; actual965 still exact"}))
