"""Close source/static cache proof only; never import or collect product tests."""
import ast
import collections
import copy
import difflib
import hashlib
import json
import shutil
from pathlib import Path

here = Path(__file__).resolve().parent
source = here / "source"
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
load = lambda path: json.loads(path.read_bytes())
dump = lambda node: ast.dump(node, include_attributes=False)
grant = here.parent / "atomic-writer-cache2-root-grant-01a16039-v1.json"
assert sha(grant) == "1339eeef2c630cd328ea2594ac561f37a5e27d34c9773be14169451f39eeb0c7"
file = "src/trader_safebox/vault/filevault.py"
test = "tests/safebox/vault/test_atomic_file_replace.py"
base = load(here / "base20-pins.json")
pins = {path.relative_to(source).as_posix(): sha(path) for path in sorted(source.rglob("*")) if path.is_file()}
assert len(base) == 20 and len(pins) == 21 and set(pins) == set(base) | {test}
assert [name for name in base if base[name] != pins[name]] == [file]
assert pins[file] == "ecaa37a9387399d533733e5d88c644c36144858f0f87b45c146f5adc9874cca1"
assert pins[test] == "ddadc7db2e8c1fb412204946e1d7dc11c9d301c17047cb8924760fa798e6ad88"
old_raw = (here / "preimages/filevault.py").read_bytes()
assert hashlib.sha256(old_raw).hexdigest() == base[file] == "6f565b048f1b230664037a5da646942ec02ceefb5a970b60236b0486229302de"
old, new = ast.parse(old_raw), ast.parse((source / file).read_bytes())
old_body = [node for node in old.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
new_body = [node for node in new.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
assert [dump(n) for n in old_body] == [dump(n) for n in new_body[:len(old_body)]]
old_functions = [n.name for n in old.body if isinstance(n, ast.FunctionDef)]
assert len(old_functions) == 15
def imports(tree):
    return collections.Counter((n.module, a.name, a.asname) for n in tree.body if isinstance(n, ast.ImportFrom) for a in n.names)
before, after = imports(old), imports(new)
assert not before-after
assert after-before == {("dataclasses", "dataclass", None):1, ("dataclasses", "field", None):1,
                        ("typing", "Literal", None):1, ("typing", "NamedTuple", None):1}

# Independent author reconstruction of the reviewed b811 epoch. Only the
# outer control guard and two equivalent lint changes are reversed.
restored = copy.deepcopy(new)
restored.body = [n for n in restored.body if not (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "_TEMP_TOKEN_HEX_CHARS" for t in n.targets))]
class Width(ast.NodeTransformer):
    def visit_Name(self, node):
        return ast.copy_location(ast.Constant(16), node) if node.id == "_TEMP_TOKEN_HEX_CHARS" else node
restored = Width().visit(restored)
reason = next(n for n in restored.body if isinstance(n, ast.FunctionDef) and n.name == "_write_os_reason")
reason.body[1].handlers[0].body = [ast.Pass()]
replace = next(n for n in restored.body if isinstance(n, ast.FunctionDef) and n.name == "_replace_complete_at")
outer = replace.body[3]
assert isinstance(outer, ast.Try) and len(outer.body) == 1 and isinstance(outer.body[0], ast.Try)
inner = outer.body[0]
inner.handlers += outer.handlers
inner.finalbody = outer.finalbody
replace.body[3] = inner
b811 = ast.parse((here / "history/source-epoch0001/filevault.py").read_bytes())
assert dump(restored) == dump(b811)

# Final test strengthening retains every assertion from the peer-read3987
# epoch. Only three function signatures gain the test spy dependency.
prior_test = ast.parse((here / "history/test-epoch0006-before-precreation-spies/test_atomic_file_replace.py").read_bytes())
assert sha(here / "history/test-epoch0006-before-precreation-spies/test_atomic_file_replace.py") == "3987a256ea456939dee3119700d3454bdc5be8c45270ee85fa0c4ced5c76e37e"
final_test = ast.parse((source / test).read_bytes())
prior_functions = {n.name:n for n in prior_test.body if isinstance(n, ast.FunctionDef)}
final_functions = {n.name:n for n in final_test.body if isinstance(n, ast.FunctionDef)}
for name, before in prior_functions.items():
    old_asserts = [dump(n) for n in ast.walk(before) if isinstance(n, ast.Assert)]
    new_asserts = [dump(n) for n in ast.walk(final_functions[name]) if isinstance(n, ast.Assert)]
    # Each old assertion remains in original order; the three new calls==[]
    # assertions only strengthen the early-refusal oracle.
    remaining = iter(new_asserts)
    assert all(any(wanted == present for present in remaining) for wanted in old_asserts), name
families = []
for node in final_test.body:
    if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
        continue
    cases = 1
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
            assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
            cases *= len(decorator.args[1].elts)
    families.append({"family":node.name,"forecast_cases":cases})
assert len(families) == 22 and sum(row["forecast_cases"] for row in families) == 53
proof = {"base20_pins":base,"source21_pins":pins,"only_two_deltas":[file,test],
         "other19_raw_exact_including_errors_and_old70_tests":True,
         "old_reader_whole_nonimport_prefix_AST_exact":True,"old15_functions_and_constants_AST_exact":True,
         "added_stdlib_imports_only":["dataclasses.dataclass","dataclasses.field","typing.Literal","typing.NamedTuple"],
         "final_source_inverse_to_b811_whole_AST_exact_after_only_outer_control_guard_and_two_lint_changes":True,
         "peer_read3987_assertions_all_retained":True,"test_families_forecast_only":families,
         "forecast_not_collected":53,"product_imports_collection_tests":0}
proof_path = here / "reuse-source-test-proof-01a16039.json"
assert not proof_path.exists()
proof_path.write_bytes((json.dumps(proof,indent=2)+"\n").encode("utf-8"))
patch = "".join(difflib.unified_diff(old_raw.decode("utf-8").splitlines(keepends=True),
                                   (source/file).read_bytes().decode("utf-8").splitlines(keepends=True),
                                   fromfile="accepted-reader6f565/filevault.py",tofile="atomic-writer/source/filevault.py"))
(here / "filevault-source.diff").write_bytes(patch.encode("utf-8"))
for run in sorted((here / "statics").iterdir()):
    receipt = load(run / "receipt.json")
    assert sha(run / "stdout.txt") == receipt["stdout_sha256"] and sha(run / "stderr.txt") == receipt["stderr_sha256"]
    assert receipt["source_before_after_exact"] and receipt["product_imports_tests_collection_or_runtime"] is False
    assert receipt["proof"]["functional_tests_or_collection"] == 0
    assert receipt["proof"]["original_HYG_scope_findings"] == []
    assert all(sha(run/"source"/name) == digest for name,digest in receipt["source21_pins"].items())
last = here / "statics/run0007/receipt.json"
static = load(last)
assert static["exit"] == 0 and [row["exit"] for row in static["proof"]["tools"]] == [0,0,0]
assert static["source21_pins"] == pins
snapshot = here / "frozen-source21"
assert not snapshot.exists()
shutil.copytree(source,snapshot)
assert all(sha(snapshot/name)==digest for name,digest in pins.items())
plan = {
    "status":"PROPOSED_FRESH_RUNTIME_AND_CAUSAL_ONLY_NOT_GRANTED_OR_EXECUTED",
    "baseline":"Only new test_atomic_file_replace module,53 static forecast/22 families. First focused fixture/positive+two-fault+stage controls, then final exact module A/Bx64+ARM if root grants. Never donate old70/133 runtime.",
    "isolation":"Existing immutable Python3.14.8 b04f AMD/6be338 ARM images only, networknone/user1000/defaultHOME/read-onlysource/privatecopy and private /vault-test tmpfs0700uid1000. No root repo/account/key/env mounts or external services.",
    "small_fresh_causal_proposals":[
        ["AW01-nofollow-entry","Follow the current primary symlink in _write_named_file; same-old-inode symlink + no-open spy must refuse before creation."],
        ["AW02-write-all","Skip remaining positive short writes; complete new bytes/old previous oracle must fail."],
        ["AW03-file-barrier-close","Omit new-file fsync or close-before-link; exact real event order must fail."],
        ["AW04-previous-barrier","Omit previous-directory fsync before primary; stage/order oracles must fail."],
        ["AW05-primary-attempt-fact","Record attempted only after returned replace; primary-completed-then-raised must remain UNKNOWN."],
        ["AW06-collision-ownership","Infer cleanup ownership after raised EEXIST/link using matching old inode; foreign matching hardlink must survive."],
        ["AW07-commit-facts-cleanup","Erase primary/barrier facts on final cleanup failure; new primary and returned barrier must remain recorded."],
        ["AW08-control-handler-regression","Restore only b811 handler/outer-control structure; original errnoKC must survive distinct cleanupSystemExit."],
        ["AW09-owned-identity-cleanup","Unlink a replaced temporary name without identity check; foreign substitution must survive."],
        ["AW10-registration-close","Omit close of unregistered returned FD on appendfailure; held real FD must be EBADF after one close."]
    ],
    "credit":"Each control needs its own final-source mutant hash, focused unchanged baseline PASS and functional FAIL (not import/collection errors). No mutant or baseline has run yet. Do not expand automatically or claim exhaustive mutation coverage.",
    "deferred":"No full owner lock5s/no-lost-update/generation/time/nonce authority, two-writer/kill9-200/powerloss/backup/rotation/restore/currentness/antirollback/serviceOPEN/mail/actualSI3 proof."
}
plan_path = here / "fresh-verification-plan-01a16039.json"
assert not plan_path.exists()
plan_path.write_bytes((json.dumps(plan,indent=2)+"\n").encode("utf-8"))
external = [grant, here.parent / "atomic-writer-next-scope-linux-01a16039-v1.json",
            here.parent / "atomic-writer-independent-kernel-scope-review-worker-01a16039-v1.json",
            here.parent / "authenticated-reader-v1/packet.json",here.parent / "authenticated-reader-v1/root-review-01a16039.json",
            here / "early-source-peer-b811-r11-v1.json",here / "ecaa-source-delta-independent-peer-r11-v1.json"]
external_pins = {path.relative_to(here.parent).as_posix():sha(path) for path in external}
evidence = {}
for path in sorted(here.rglob("*")):
    if not path.is_file() or "__pycache__" in path.parts:
        continue
    relative = path.relative_to(here).as_posix()
    if "peer" in path.name or path.name.startswith("root-"):
        continue  # Independent closed peer reports are pinned separately above.
    evidence[relative] = {"sha256":sha(path),"bytes":path.stat().st_size}
evidence_path = here / "static-preparation-evidence-pins-01a16039.json"
assert not evidence_path.exists()
evidence_path.write_bytes((json.dumps(evidence,indent=2)+"\n").encode("utf-8"))
packet = {
    "status":"PRIVATE_CACHE2_SOURCE_STATIC_PREPARATION_COMPLETE_NO_RUNTIME_OR_ACTUAL_ACCEPTANCE",
    "grant_sha256":sha(grant),"source21_pins":pins,"base20_pins":base,
    "source_delta":file,"NEW_test_delta":test,"frozen_snapshot":"frozen-source21",
    "proof":{"path":proof_path.name,"sha256":sha(proof_path)},
    "evidence":{"path":evidence_path.name,"sha256":sha(evidence_path),"entries":len(evidence)},
    "external_closed_evidence_pins":external_pins,
    "final_statics":{"path":"statics/run0007/receipt.json","sha256":sha(last),"check_format_strict_exits":[0,0,0],
                     "original_HYG_scope_findings":[],"new_waivers_or_grants":[],"seconds":static["seconds"],
                     "python":static["proof"]["python"],"uid":1000,"HOME":"/home/tester","network":"none",
                     "image":static["image"],"product_imports_pytest_collection_or_execution":0},
    "private_outcome_design_delta":"Original five closed tuple fields primary/previous/barrier/cleanup_failed/reason plus root-approved possible_orphan native bool from mandatory AW-C01. NamedTuple immutable; it carries no authentication/readiness authority.",
    "possible_orphan_semantics":"True conservatively for an exclusive open/link attempt whose ownership was not positively returned+recorded (including EEXIST) or a tracked-name identity mismatch. It never grants cleanup ownership. False does NOT prove no leftover: ordinary cleanup stat/unlink/close errors can leave artifacts/resources and are independently cleanup_failed. No unconditional noleak/foreign-name protection against sameUID/root check-unlink races.",
    "borrowed_owner_premises":"Future trusted internal owner authenticates complete old/prepared frames under same held graph, holds separate original cooperative flock and forbids close/reuse/in-place/name mutation until return. Kernel neither authenticates, seals, generates/time/orders, locks/unlocks/closes borrowed descriptors nor validates a user capability token.",
    "publication_semantics":"Set attempted BEFORE each replace, keep returned previous/primary/barrier facts independently of reason/cleanup failure. Previous barrier precedes primary attempt. No rollback/retry, sweep, primary creation or fallback. Returned fsync is syscall-level only, not media/power-loss or antirollback proof.",
    "test_fixture":"Synthetic public AESGCM keys and authenticated empty indexes40/41/42; fixture authenticates held old FD + new frame and holds real separate flock in future privateLinux /vault-test. No entry plaintext/Secret/keyintake/service or real credentials. Fakes explicitly perform controlled OS faults, not native powerloss/differentuid/device guarantees.",
    "static_forecast":{"families":22,"cases":53,"collected_or_executed":0},
    "history":[
        "b811 draft preserved; independent source peer found control from errno handler could be masked by distinct cleanup control. No old runtime repro authorized/executed.",
        "ecaa wraps operation plus ordinary handlers in outer BaseException protection; independent author+peer wholeAST inverse to b811 exact after guard plus named16hex-width/equivalent except-return metadata changes only. Old reader15 unchanged.",
        "Staticsrun1 RED Ruff55/mypy2; run2 RED three test-only lint; run3 allGREEN historical3d114; run4 RED one test Path style; run5/6/7 allGREEN exact source/test of their epoch only. All raw streams/snapshots retained.",
        "Test syntax/type repairs preserve conjunction leaves and source assertions; final3987 assertions all retained. Added three precreation open spies and same-old-inode symlink fixture make guard oracles causal without removing assertions. No runtime results transferred between test epochs."
    ],
    "fresh_runtime_causal_plan":{"path":plan_path.name,"sha256":sha(plan_path),"executed":False},
    "next":"Root and independent source/test/static packet review; only separate written root grant can authorize new focused Linux runtime/causal checks. No product/whole/SI3 completion or actual adoption.",
    "actual_source_docs_HF_SAME2_git_sync_router_network_model_accounts_modified":False
}
target = here / "source-static-preparation-packet-01a16039.json"
assert not target.exists()
target.write_bytes((json.dumps(packet,indent=2)+"\n").encode("utf-8"))
assert all(sha(source/name)==digest for name,digest in pins.items())
print(json.dumps({"packet":str(target),"sha256":sha(target),"source_sha256":pins[file],"test_sha256":pins[test],
                  "proof_sha256":sha(proof_path),"evidence_entries":len(evidence),"evidence_sha256":sha(evidence_path),
                  "plan_sha256":sha(plan_path),"statics_sha256":sha(last),"forecast_only":53},sort_keys=True))
