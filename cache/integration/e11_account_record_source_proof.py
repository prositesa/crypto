"""Source-only freeze/inverse/oracle qualification of the claimed test repair."""

import ast
import copy
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-train7-account-record-repair")
CANONICAL = Path("C:/Users/NSDAA/CRYPTO")
Q = CANONICAL / ".cache/p6-full-closure/train7-pr142-inherited-repair-v1/account-record-fixtures-e11"
BASE = "b816e7822afe5e25ff0113178ca92c379f742cd6"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def tree(path, old=False):
    raw = git("show", f"{BASE}:{path}") if old else (ROOT / path).read_bytes()
    return ast.parse(raw.decode("utf-8"))


def dump(node):
    return ast.dump(node, include_attributes=False)


def function(module, name):
    return next(n for n in module.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)


def del_keyword_parameter(node, name):
    index = next(i for i, arg in enumerate(node.args.kwonlyargs) if arg.arg == name)
    del node.args.kwonlyargs[index]
    del node.args.kw_defaults[index]


files = git("diff", "--name-only", "--", "tests").decode("utf-8").splitlines()
assert len(files) == 10, files
assert not git("diff", BASE, "--", "src", "deploy", "scripts")
inputs = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in files}
maps = {}
for path in files:
    old = {n.name: n for n in tree(path, True).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    new = {n.name: n for n in tree(path).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    assert old.keys() <= new.keys(), (path, old.keys() - new.keys())
    maps[path] = {
        "old_nodes": len(old),
        "old_nodes_exact": sum(dump(node) == dump(new[name]) for name, node in old.items()),
        "changed_old_nodes": [name for name, node in old.items() if dump(node) != dump(new[name])],
        "added_nodes": sorted(new.keys() - old.keys()),
    }

# Exact original shared default connect after removing only the released opt-in.
status_path = "tests/unit/service/brain_status_fixture.py"
old_class = next(n for n in tree(status_path, True).body if isinstance(n, ast.ClassDef) and n.name == "StatusOwnerData")
new_class = next(n for n in tree(status_path).body if isinstance(n, ast.ClassDef) and n.name == "StatusOwnerData")
old_connect = function(old_class, "connect")
new_connect = copy.deepcopy(function(new_class, "connect"))
del_keyword_parameter(new_connect, "account")
conditional = next(n for n in new_connect.body if isinstance(n, ast.If) and dump(n.test) == dump(ast.parse("account is None", mode="eval").body))
index = new_connect.body.index(conditional)
new_connect.body[index:index + 1] = conditional.body
assert dump(old_connect) == dump(new_connect)
for old_method in old_class.body:
    if isinstance(old_method, (ast.FunctionDef, ast.AsyncFunctionDef)) and old_method.name != "connect":
        assert dump(old_method) == dump(function(new_class, old_method.name))

# Exact original owners default after removing only explicit operation opt-in.
admin_path = "tests/unit/brain/test_admin.py"
old_owners = function(tree(admin_path, True), "owners")
new_owners = copy.deepcopy(function(tree(admin_path), "owners"))
del_keyword_parameter(new_owners, "account_operations")
subject = next(n for n in ast.walk(new_owners) if isinstance(n, ast.Try) and n.body and isinstance(n.body[0], ast.With))
wrapped = subject.body[0]
assert len(wrapped.body) == 3
assert isinstance(wrapped.body[1], ast.If)
subject.body = [wrapped.body[0], wrapped.body[2]]
assert dump(old_owners) == dump(new_owners)

# Original STATUS unit rig default paths preserved under the opt-in branch.
service_path = "tests/unit/service/test_brain_account_status.py"
old_rig = function(tree(service_path, True), "rig")
new_rig = copy.deepcopy(function(tree(service_path), "rig"))
del_keyword_parameter(new_rig, "physical")
assert isinstance(new_rig.body[0], ast.If)
new_rig.body.pop(0)
with_node = new_rig.body[0]
assert isinstance(with_node, ast.With)
call = with_node.items[0].context_expr
assert isinstance(call, ast.Call)
assert len(call.keywords) == 1 and call.keywords[0].arg == "account_operations"
call.keywords = []
branch = with_node.body[0]
assert isinstance(branch, ast.If)
with_node.body[0:1] = branch.orelse
assert dump(old_rig) == dump(new_rig)

# Original pure sample bodies/order were also evaluated by the Domain DATA probe.
builders_path = "tests/unit/brain/record_builders.py"
old_samples = function(tree(builders_path, True), "sample_records")
new_samples = copy.deepcopy(function(tree(builders_path), "sample_records"))
added = [n for n in new_samples.body if isinstance(n, ast.Expr) and any(isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == "AccountOperationRecordV1" for x in ast.walk(n))]
assert len(added) == 1
new_samples.body.remove(added[0])
assert dump(old_samples) == dump(new_samples)

negatives = {
    "tests/unit/brain/test_admin_account_rules.py": [
        "test_a_removed_account_cannot_be_activated_even_when_blocked",
        "test_a_removed_account_cannot_start_a_sign_in",
        "test_signout_without_a_runner_is_refused_before_the_journal",
        "test_the_account_in_effect_cannot_be_removed",
    ],
    "tests/unit/brain/test_admin_accounts.py": [
        "test_a_code_for_a_removed_account_is_refused_before_the_journal",
        "test_a_canary_of_a_removed_or_unknown_account_is_refused",
        "test_failed_durable_record_leaves_no_account_state_relay_or_setting",
    ],
    service_path: [
        "test_real_journal_signout_defeats_old_signin_lineage",
        "test_actual_lifecycle_retires_only_its_pending_status_intent",
    ],
}
negative_oracles = {}
for path, names in negatives.items():
    for name in names:
        old = function(tree(path, True), name)
        new = function(tree(path), name)
        old_asserts = [dump(n) for n in ast.walk(old) if isinstance(n, ast.Assert)]
        new_asserts = [dump(n) for n in ast.walk(new) if isinstance(n, ast.Assert)]
        assert old_asserts == new_asserts, name
        # Exact old refusal/raises expressions remain among new source calls.
        old_refusals = [dump(n) for n in ast.walk(old) if isinstance(n, ast.Call) and ((isinstance(n.func, ast.Name) and n.func.id == "refused") or (isinstance(n.func, ast.Attribute) and n.func.attr == "raises"))]
        new_calls = [dump(n) for n in ast.walk(new) if isinstance(n, ast.Call)]
        assert all(n in new_calls for n in old_refusals), name
        negative_oracles[name] = {"asserts_exact": len(old_asserts), "refusal_calls_exact": len(old_refusals)}

failures = json.loads((CANONICAL / ".cache/claude-85437152/train7-20261107/h142-cc4451e7e-arm-failures.json").read_text(encoding="utf-8"))["failures"]
own_failures = [row for row in failures if row["id"].split("::")[0] in files]
assert len(own_failures) == 32, len(own_failures)
for row in own_failures:
    path, name = row["id"].split("::", 1)
    function(tree(path), name.split("[")[0])

for path in files:
    for node in ast.walk(tree(path)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize" and node.args:
            literal = ast.literal_eval(node.args[0])
            names = [x.strip() for x in literal.split(",")] if isinstance(literal, str) else list(literal)
            assert "request" not in names, (path, names)

plan_paths = (".cache/p5-design/PLAN.md", ".cache/brain-design/PLAN.md")
plans = {p: hashlib.sha256((CANONICAL / p).read_bytes()).hexdigest() for p in plan_paths}
assert plans[plan_paths[1]] == "48baab48764f4f101d03f1ee117dc73eba6a8c836b23b77389d095cf5a0ac56e"
for name in ("ACCOUNT_STATICS.json", "ACCOUNT_CATALOG_STATICS.json", "RECORD_INITIAL_STATICS.json"):
    value = json.loads((Q / name).read_text(encoding="utf-8"))
    if "inputs" in value:
        for path, digest in value["inputs"].items():
            if name == "ACCOUNT_STATICS.json" and path.endswith("test_admin_accounts.py"):
                continue  # Later exact source-catalog-only change has its own3 GREEN checks.
            assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest

out = {
    "status": "SOURCE_PREPARATION_AND_STATICS_GREEN_NATIVE_UNRUN",
    "base": BASE,
    "inputs": inputs,
    "maps": maps,
    "default_inverse_exact": {"StatusOwnerData.connect": True, "owners": True, "status rig": True},
    "original_sample_ast_inverse_exact": True,
    "original20_sample_order_and_body_bytes": "Exact actual pure Domain DATA probe dadd0f26; current21 INTENT validates seal/read",
    "original_negative_oracles_exact": negative_oracles,
    "all_original32_failed_function_names_still_exist": True,
    "all_literal_parametrize_names_no_reserved_request": True,
    "product_scripts_deploy_bytes_exact_base": True,
    "phase_plan_inputs": plans,
    "effective_scope": "Phase5/6 closure priority; P5 AM5 and current brain external-reference amendment retained. Test fixture-only current protocol prerequisites, no new product/CLI/tool/native permission.",
    "semantic_dispositions": {
        "activation_catalog": "Actual AST sole writer remains exactly BrainAdmin._activate; native context/operation provenance read catalogs extended only after measured source trace",
        "VERIFYING": "Original valid URL-free VERIFYING first; malformed foreignURL is explicit earlier STATUS_SESSION_REFUSED/no journal/outbox/view exposure. Other valid-phase original URL-filter assertions unchanged.",
        "physical_publication": "Actual original HUMAN -> INTENT -> PUBLISHED, DEFERRED/no effective time/no completion, actual original SIGNOUT/AccountOperationRequestV1 fields tied to original returned hashes/current files/session",
        "tombstone_negatives": "Actual original Journal/AccountBook reducer metadata DATA only; original refusal/no-write oracles retained, not physical completion",
        "terms": "Two independent real physical verb admissions replace an impossible sequential pending operation. All old verb chip coverage retained across two literal parametrize cases; no invented terminal.",
        "crash_and_order": "Current original first local effect revoke_account_controls replaces obsolete unused legacy signout callback. HUMAN-before-current revocation/relay and actual staged lineage checked; no guessed product patch.",
        "original_signedout_completion_goal": "OPEN: old canary assertion SIGN_IN_NEEDED cannot be established by PUBLISHED alone; current actual local state stays OK after canary/intent revocation. Real authenticated original completion/CLI acceptance not exercised or fabricated.",
        "loopback": "Original frame reader enforces same raw size/deadline first, bounded5s DATA delivery barrier waits for actual current STATUS and exact AiDispatchRecord. Same kernel Session and unchanged bytes/native _serve/auth/decode/application. Event always released in finally; original UID/result/stray/no-extra-write oracles retained with actual generated account.",
        "helper_correction": "Earlier message incorrectly claimed applied() asserted APPLIED. Exact original helper85-87 only asserts AdminActionStateV2 type; never weakened. All physical states checked explicitly as DEFERRED now.",
    },
    "limits": [
        "No native/Docker/router/pytest execution after repair; original official ARM32/83 failures preserved",
        "No whole/integration/phase/CLI/Root/SO_PEERCRED STATUS/mount proof from unit DATA",
        "Parent owns one ordinary integration into SAME142 plus current union pregate/full affected native scope; no inherited predictably RED prebase pregate replay",
        "Independent integrated review and actual native affected/full acceptance OPEN",
        "Shared synchronizer status/sync returned LOCK_HELD; no override or sync-success assertion",
    ],
    "draft_preflight_failures_preserved": [
        "Original claim CRLF doubling corrected ordinary bb1, final net HF baseline5 lines only",
        "Initial Ruff import/format/shadow/unused preflight failures saved ACCOUNT_DRAFT_RUFF.log and ACCOUNT_SECOND_RUFF.log, fixed before source checkpoint",
        "Builder helper AST-write guard caught a missing parameter comma before writing account source; fixed in preparation helper",
        "Narrow temporary variable replacement briefly changed one test name; corrected before all literal32 AST validation",
        "Native Server source preflight found required exact brain.sock basename; fixture fixed before any native run",
        "Pure DATA probe first used base Python without Pydantic, then existing canonical venv succeeded; no package install/native test",
        "Pregate wrong guessed path and non-argparse --help refused before actual pregate; parent explicitly directs no inherited RED run on supersededbase",
    ],
}
path = Q / "SOURCE_INVERSE_ORACLE_PROOF.json"
assert not path.exists()
path.write_bytes((json.dumps(out, indent=2) + "\n").encode("utf-8"))
print("SOURCE PROOF", hashlib.sha256(path.read_bytes()).hexdigest())
print("10 owned test/helper paths; 32 literal original failures; default inverses and9 negative oracles exact")
for p, item in maps.items():
    print(p, "changed", item["changed_old_nodes"], "added", item["added_nodes"])
