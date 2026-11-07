"""Independent immutable source inspection, never a product/test execution."""

import ast
import copy
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
Q = ROOT / ".cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-active-configuration-v1/executable-association-checkpoint"
HEAD = "6bbd6e684448c1f6e95983d56b5c40046b8be745"
BASE = "f1d34c0b6e1a7f74a5f9023a36fa4939ed4d618e"
ready = json.loads((Q / "INTEGRATED_SOURCE_REVIEW_READY.json").read_text(encoding="utf-8"))


def raw(ref, path):
    return subprocess.check_output(["git", "show", f"{ref}:{path}"], cwd=ROOT, stderr=subprocess.DEVNULL)


def parsed(ref, path):
    return ast.parse(raw(ref, path).decode("utf-8"))


def nodes(tree):
    found = {}
    def visit(body, prefix=""):
        for node in body:
            if isinstance(node, ast.ClassDef):
                found[prefix + node.name] = node
                visit(node.body, prefix + node.name + ".")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found[prefix + node.name] = node
    visit(tree.body)
    return found


def dump(node):
    return ast.dump(node, include_attributes=False)


def methods(tree):
    return {k: v for k, v in nodes(tree).items() if isinstance(v, (ast.FunctionDef, ast.AsyncFunctionDef))}


files = {}
for path, expected in ready["source_sha256"].items():
    data = raw(HEAD, path)
    assert hashlib.sha256(data).hexdigest() == expected, path
    try:
        old = nodes(parsed(BASE, path))
    except subprocess.CalledProcessError:
        old = {}
    new = nodes(ast.parse(data.decode("utf-8")))
    assert old.keys() <= new.keys(), (path, old.keys() - new.keys())
    files[path] = {
        "sha256": expected,
        "old_nodes": len(old),
        "old_exact_nodes": sum(dump(n) == dump(new[k]) for k, n in old.items()),
        "changed_original_nodes": [k for k, n in old.items() if dump(n) != dump(new[k])],
        "added_nodes": sorted(new.keys() - old.keys()),
    }

assert len(files) == 14
assert len([p for p in files if p.startswith("src/")]) == 10
inverses = {}
for path in ("src/trader_domain/paper_config.py", "src/trader/risk/paper_config.py"):
    a, b = nodes(parsed(BASE, path)), nodes(parsed(HEAD, path))
    assert all(dump(n) == dump(b[k]) for k, n in a.items()), path
    inverses[path] = {"all_original_functions_classes_exact": len(a)}

path = "src/trader/store/repos/paper_risk.py"
a, b = methods(parsed(BASE, path)), methods(parsed(HEAD, path))
assert all(dump(n) == dump(b[k]) for k, n in a.items())
old_event = nodes(parsed(BASE, path))["PaperRiskEvent"]
assert dump(old_event) == dump(nodes(parsed(HEAD, path))["PaperRiskEvent"])
inverses[path] = {"all_original_methods_exact": len(a), "original_risk_event_class_fields_validators_exact": True}

path = "src/trader/risk/memory_store.py"
a, b = methods(parsed(BASE, path)), methods(parsed(HEAD, path))
except_annotations = {"NativeRiskRepository._paper_configurations", "NativeRiskRepository.paper_configuration"}
for name, old in a.items():
    new = copy.deepcopy(b[name])
    if name in except_annotations:
        new.args = copy.deepcopy(old.args)
        new.returns = copy.deepcopy(old.returns)
    assert dump(old) == dump(new), (path, name)
inverses[path] = {"all_original_methods_exact_after_only_protocol_annotation_inverse": len(a)}

path = "src/trader/risk/inputs.py"
a, b = methods(parsed(BASE, path)), methods(parsed(HEAD, path))
for name, old in a.items():
    new = copy.deepcopy(b[name])
    if name == "RiskCollector._fee_model":
        branch = next(n for n in new.body if isinstance(n, ast.If) and "NativePaperConfigurationOwner" in ast.unparse(n.test))
        new.body.remove(branch)
    assert dump(old) == dump(new), (path, name)
inverses[path] = {"all_original_methods_exact_after_native_fee_branch_inverse": len(a)}

path = "src/trader/admin/ctl/market_source.py"
a, b = methods(parsed(BASE, path)), methods(parsed(HEAD, path))
for name, old in a.items():
    new = copy.deepcopy(b[name])
    if name == "_make_configuration_reader":
        inner = next(n for n in new.body if isinstance(n, ast.FunctionDef) and n.name == "configuration")
        branch = next(n for n in inner.body if isinstance(n, ast.If) and "NativePaperRiskRepository" in ast.unparse(n.test))
        inner.body.remove(branch)
    assert dump(old) == dump(new), (path, name)
inverses[path] = {"all_original_methods_exact_after_native_reader_branch_inverse": len(a)}

class RemoveExecutable(ast.NodeTransformer):
    def visit_If(self, node):
        if isinstance(node.test, ast.Name) and node.test.id == "executable":
            return None
        return self.generic_visit(node)


path = "src/trader/store/repos/paper.py"
a, b = methods(parsed(BASE, path)), methods(parsed(HEAD, path))
old = a["PaperRepository._publish_native_decision"]
new = copy.deepcopy(b["PaperRepository._publish_native_decision"])
new.args, new.returns = copy.deepcopy(old.args), copy.deepcopy(old.returns)
assert isinstance(new.body[1], ast.If) and "NativePaperConfigurationWork" in ast.unparse(new.body[1].test)
new.body.pop(1)
new.body = [n for n in new.body if not (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in {"configured", "executable"} for t in n.targets))]
new.body = [n for n in new.body if not (isinstance(n, ast.If) and "NativePaperWorkKind.DECISION" in ast.unparse(n.test))]
new = RemoveExecutable().visit(new)
assert dump(old) == dump(new), "original decision/FULL algorithm inverse"
old = a["PaperRepository._capture_native_work"]
new = copy.deepcopy(b["PaperRepository._capture_native_work"])
new.body = [n for n in new.body if not (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in {"configured", "cfg_scope", "deadline"} for t in n.targets))]
new.body = [n for n in new.body if not (isinstance(n, ast.If) and ("NativePaperConfigurationOwner" in ast.unparse(n.test) or "cfg_scope" in ast.unparse(n.test)))]
assert dump(old) == dump(new), "original financial Source2 algorithm inverse"
inverses[path] = {"whole_original_decision_FULL_algorithm_exact_after_added_cfg_checks_inverse": True, "whole_original_financial_Source2_body_exact_after_optional_cfg_observation_inverse": True}

native = methods(parsed(HEAD, "src/trader/risk/native_paper.py"))
store = methods(parsed(HEAD, path))
issuer = native["_make_native_paper_issuer"]
name_tuple = next(n.value for n in ast.walk(issuer) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "names" for t in n.targets))
names = tuple(ast.literal_eval(name_tuple))
binding = store["PaperRepository.native_binding"]
binding_tuples = {}
for key in ("methods", "originals"):
    value = next(n.value for n in ast.walk(binding) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == key for t in n.targets))
    binding_tuples[key] = tuple(n.attr for n in value.elts)
assert binding_tuples["methods"] == names == binding_tuples["originals"]
ctor = native["NativePaperBackend.__init__"]
unpack = next(n.targets[0] for n in ast.walk(ctor) if isinstance(n, ast.Assign) and isinstance(n.value, ast.Name) and n.value.id == "operations" and isinstance(n.targets[0], ast.Tuple))
metadata = native["NativePaperBackend.check_metadata"]
zip_call = next(n for n in ast.walk(metadata) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "zip")
fields = tuple(n.attr for n in zip_call.args[0].elts)
assert len(names) == len(unpack.elts) == len(fields) == 10
assert tuple("_" + n.id for n in unpack.elts) == fields
assert names[-1] == "_configuration_read_observation" and fields[-1] == "_configuration_read"

for path in ("tests/unit/risk/test_paper_native_issuer.py", "tests/unit/store/test_e4_paper.py"):
    assert raw(BASE, path) == raw(HEAD, path), path
old_runtime = methods(parsed(BASE, "tests/unit/service/test_paper_runtime.py"))
new_runtime = methods(parsed(HEAD, "tests/unit/service/test_paper_runtime.py"))
assert all(dump(n) == dump(new_runtime[k]) for k, n in old_runtime.items())
clock = "src/trader/sys/service/paper_clock.py"
assert raw("21121649c", clock) == raw(HEAD, clock)

anchors = {}
for path in files:
    for name, n in methods(parsed(HEAD, path)).items():
        if name in {
            "NativePaperConfiguration.close", "NativePaperConfiguration.check_capture",
            "NativePaperConfigurationOwner.observe_native_read", "NativePaperConfigurationOwner._current",
            "NativePaperConfigurationOwner.activate_initial_async", "NativePaperConfigurationOwner._account_physical",
            "NativePaperRiskRepository.capture_source_async", "NativePaperBackend.publish", "NativePaperPublisher.check",
            "PaperRepository._publish_native_configuration", "PaperRepository._verify_configuration_commit",
            "PaperRepository._publish_native_decision", "PaperRepository._capture_native_work",
            "NativePaperRuntime._publish_configuration", "NativePaperRuntime.require_current_metadata",
            "test_native_configuration_full_activation_and_same_task_source_read", "_existing_financial_store",
        }:
            anchors[path + "::" + name] = {"line": n.lineno, "end_line": n.end_lineno, "ast_sha256": hashlib.sha256(dump(n).encode("utf-8")).hexdigest()}

findings = [
    {
        "id": "NP-CFG-OPTIONAL-READ-01",
        "severity": "HIGH",
        "status": "OPEN_SOURCE_CONTRACT_FINDING_NATIVE_CAUSE_UNRUN",
        "title": "A local optional configuration-source close converts a truthful financial Source2 read into repository withdrawal",
        "trace": [
            "NativePaperConfiguration.close only sets its local _closed field; Runtime/repository/backend remain alive.",
            "PaperRepository._capture_native_work optional cfg check_generation catches PaperConfigurationUnavailable before/after original actual SQL read and records no cfg scope, while storing the genuine financial return.",
            "NativePaperRiskRepository.capture_source_async1605 unconditionally calls configured.observe_native_read after the genuine return/current-work checks.",
            "observe_native_read2578 calls self._current BEFORE record/proofNone absence checks; closed original config source fails check_capture through that call.",
            "capture_source_async1610 catches that optional-cfg exception as BaseException, sets repository._closed=True and does not return the already truthful financial Source2.",
        ],
        "contract": "Root confirmed optional READ must remain financially truthful; only explicit initial activation keeps the original fatal policy. Missing optional cfg proof must not grant ACTIVE, nor destroy valid financial read.",
        "next": "Root relayed TEST-ONLY actual closed configuration source +fresh native financial read causal control; run alongside UNRUN actual positive. No product remedy before actual original native cause.",
    },
    {
        "id": "NP-CFG-FOREIGN-WORK-02",
        "severity": "HIGH",
        "status": "OPEN_CONDITIONAL_SOURCE_CUSTODY_FINDING_NATIVE_CAUSE_UNRUN",
        "title": "The new CFG backend/Store entry authenticates both sides but does not join issued work to this backend/root before FULL",
        "trace": [
            "NativePaperBackend.publish838-849 checks work.current and this backend metadata independently, then dispatches original bound Store entry without work._backend is self.",
            "The original NativePaperWork Store branch has work._owner is self._native_owner rejection; the new NativePaperConfigurationWork branch returns directly into _publish_native_configuration before that old guard.",
            "_publish_native_configuration588-684 validates work's own configuration and this physical Store but only compares semantic risk digest626; no work._owner/self._native_owner or work._backend/self._native_backend identity join is present.",
            "For two genuine native owners with equal semantic risk root/digest and compatible original selected models, direct real BackendB.publish(actual issued/armed workA) can reach B's FULL under these source predicates.",
            "The physical receipt is registered in B after FULL667-671, then A's configured accounting calls work._backend(A).verify_physical; original receipt-writer/registry checks can finally refuse AFTER B's configuration event committed, leaving cross-owner accounting debt.",
        ],
        "correction": "Normal activate_initial_async runtime-backend substitution is blocked by original NativePaperPublisher.check937-938. That normal-entry swap theory is withdrawn. This finding is limited to the backend/Store wrong-genuine-work entry; keep RuntimeA/PubA intact.",
        "next": "If Root confirms this private/backend API custody contract, author actual two genuine Store/Runtime roots with equal real native digest, obtain actual A issued+armed work during retained activation pause, call B original backend and assert no configuration event/audit/outbox or unaccounted effect on B. Same-owner positive required. No fabricated issued registry/receipt/native READY, and no product fix before measurement.",
        "limits": "No native acceptance/effect has been observed. Equal-digest fixture prerequisite must be genuinely established; early distinct-digest refusal does not prove this boundary. Existing direct NativeWork contract is used, not a reopened f1d issuer review.",
    },
    {
        "id": "NP-CFG-POSITIVE-AUDIT-03",
        "severity": "HIGH preparation blocker",
        "status": "OPEN_SOURCE_PREPARATION_DEFECT_BEFORE_NATIVE",
        "title": "Positive fixture assumes empty Core audit despite actual startup-grade publications",
        "trace": [
            "test_native_configuration_full_activation_and_same_task_source_read1419 asserts activation.origins.configuration_audit_sequence == 0.",
            "Its actual _existing_financial_store opens Core via original open_writer1192 and reopens1220 at the same physical path; original ExecutionStoreRuntime.open_writer317-324 appends SQLITE_STARTUP_GRADE on each open.",
            "The original config source correctly captures AuditLog.verify head even when actual config rows are empty. Zero configured rows is not zero audit sequence.",
        ],
        "next": "Rule16: capture the actual original NativePaperConfiguration._origin.audit_head before activation and assert exact retained origin/head. Never hardcode a guessed2, erase startup rows or relax provenance. Root relays narrow preparation correction; code6bbd remains immutable review base.",
    },
]

out = {
    "status": "INDEPENDENT_INTEGRATED_NATIVE_ACTIVE_CONFIGURATION_SOURCE_REVIEW_OPEN3",
    "reviewer": "/root/e11_takeover / Root01a187fc / win-naji",
    "head": HEAD,
    "prior_issuer_review_reused": BASE + " sourceCLOSED0; prior physical/backend origin/tombstone review retained",
    "prior_clock_review_reused": "paper_clock blob byte-exact21121649c; original Clock211/161 API retained, no replay",
    "ready_packet_sha256": hashlib.sha256((Q / "INTEGRATED_SOURCE_REVIEW_READY.json").read_bytes()).hexdigest(),
    "actual14_input_pins_verified": files,
    "independent_legacy_math_inverses": inverses,
    "fixed_original_callback_matrix": {"source_operations": names, "source_binding": binding_tuples, "backend_fields": fields, "constructor_count": len(unpack.elts), "strict_current_guard_count": len(fields), "all_name_and_order_parity": True},
    "old_test_inputs": {"native_issuer_whole_bytes_exact": True, "e4_paper_whole_bytes_exact": True, "all_original_runtime_test_helpers_AST_exact": len(old_runtime)},
    "source_anchors": anchors,
    "qualified_edges": [
        "Actual paired Store open result is registered only after original public constructor return; weak origin registry rejects copied Runtime/source. Actual Core owner/Clock/generation/audit/config rows and original compiler once are retained; no donated Settings/history/constructor authority, no second Memory account/virtual genesis.",
        "Compiler runs on the original Runtime retained worker through original startup_call with no event-loop Writer wait/new pool; repository.capture invokes original WriterThread.call inline on its real owning thread. Core generation double-read/source2 pre/post observation is off-loop and bounded by the original work deadline; historical prefix uses original same-owner startup loan.",
        "Closed current source capsule/class/functions/actual constructor registry and strict same-name/order ten callback matrix independently checked. Original nine callbacks remain, additive configuration read callback is included across source/issuer/constructor/metadata guard; no generic registration latch or callback factory donation.",
        "Source/Owner construction and observation data preserve exact actual root/epoch/task and immutable record/deadline; weak Task value contains no Task/Work/Runtime/Source field. Real native GC/current/foreign/expiry/config-change controls authored but UNRUN; no production GC assertion from source shape alone.",
        "Distinct original paper.db FULL configuration activation/outbox record binds original risk/economic genesis/publication/cut/policy and Core history coordinate. Exact selected fee matches all native financial instruments; original risk event fields and math/Domain encodings preserved, current configured risk selection persists original finite inputs rather than derived EWMA float.",
        "Actual post-FULL registry receipt and historical accounting precede optional current-generation postcheck; physical truth survives original observer cancellation/expiry/close. No across-Core/paper.db atomicity claim. Original explicit initial activation failure stays fatal and retains unconfirmed work debt.",
        "Actual nonduplicate risk-increasing executable preconditions add original anchored V3 selected risk controls/method/limits/funding and complete fee model checks before effect, with original generation checks before and after FULL. Inverting only added native CFG checks yields exact original decision/FULL algorithm and original financial Source2 method; duplicate/reduction/protection/nonexecutable algorithm remains original within changed input qualification/native debt.",
        "Generic optional cfg-generation uncertainty normally returns valid financial Source2 without ACTIVE association; local source-close path contradicts that at observe_native_read and is OPEN1. New wrong-genuine-CFG-work backend join is conditional OPEN2; original normal publisher swap fence is explicitly retained.",
    ],
    "meaningful_controls_read": [
        "Whole new service codec/loader DATA scope: original compiler/selection/clock/origins roundtrip and extra/foreign/coercion guards; no DATA activation permission",
        "Real Store public-open/one-startup, copied Runtime/source refusal, direct legacy cannot donate Store, actual held Writer cancellation and physical reap",
        "Real SystemClock/full native cfg activation/financial source return, same task and foreign task, fresh read renewal, GC, expiry, unrelated audit growth vsactual cfg DML, fee/StageA binding",
        "Actual native FULL already committed then original cancellation/expiry/clock restriction, historical activation/accounting retained independently, original owned resources reaped",
        "Actual pre-GENESIS deliberately different declared fee derived by original financial algorithm, exact fee mismatch rollback and original fatal initial activation/error identity/debt retained",
        "Original whole native issuer77/previous loader20/new4 declared counts ALL_UNRUN; unchanged AST/bytes do not count as unchanged dependency behavior or runtime acceptance",
    ],
    "findings": findings,
    "native": "ALL_UNRUN / Docker0 / router0 / no product or test imports/edits",
    "remaining": [
        "Actual original native causal controls and necessary baseline before product remedies",
        "Source-only fixes/review do not establish current input/mutation/whole x86/ARM gates",
        "Fresh genuine economic PAPER GENESIS, S9/guard/complete Collector/StageA/prepare/default/factory remain OPEN",
        "No RISK_INCREASING executable/full default/phase5/6/native deployment acceptance inferred",
        "Root owns canonical HANDOFF publication, source lease/release and native orchestration; keep sealed6bbd review reusable while author test-only amendments proceed",
    ],
}
target = Q / "INDEPENDENT_ACTIVE_CONFIG_REVIEW_E11_OPEN3.json"
assert not target.exists()
target.write_bytes((json.dumps(out, indent=2) + "\n").encode("utf-8"))
print("SOURCE_REVIEW_OPEN3", hashlib.sha256(target.read_bytes()).hexdigest())
print("inputs", len(files), "original Runtime nodes exact", len(old_runtime), "callback parity", len(names))
