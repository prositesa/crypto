"""Write a read-only registry audit; no import/CLI/native command is executed."""

import ast
import hashlib
import json
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
S = C / ".claude/worktrees/p6-core-portal-host-import-01a20b61"
A = Path(__file__).resolve().parent
G = S / "scripts/linux_gate.py"
H = S / "scripts/linux_cli_incident_retire.py"
gate = G.read_bytes()
helper = H.read_bytes()
tree = ast.parse(gate)
defs = {n.name: {"path": "scripts/linux_gate.py", "line": n.lineno, "end_line": n.end_lineno} for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
literal_names = []
for n in ast.walk(tree):
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "add_parser" and isinstance(n.func.value, ast.Name) and n.func.value.id == "commands" and n.args and isinstance(n.args[0], ast.Constant):
        literal_names.append({"name": n.args[0].value, "line": n.lineno})
failure_path = C / ".cache/integration/p6-core-portal-host-import-01a20b61/v1/NATIVE-FAILURE-RESULT.json"
failure_raw = failure_path.read_bytes()
failure = json.loads(failure_raw)
assert failure["head"] == "66488808ed24257d6cdec9c03cad1c82d576f023"
assert (failure["native_run_dev"], failure["native_run_ino"]) == (19, 23074372)
assert failure["native_run"].endswith("--role-e694271f3aa3007d33c21f979a0425bc")
report = {
    "status": "READ_ONLY_REGISTERED_ROUTE_AUDIT_NO_APPLICABLE_GENERIC_FAILED_ROLE_DISPOSITION",
    "audit_kind": "Contract/registry read only; not an independent source review or execution approval",
    "audited_source_head": failure["head"],
    "audited_source_path": str(S),
    "source_sha256": {"scripts/linux_gate.py": hashlib.sha256(gate).hexdigest(), "scripts/linux_cli_incident_retire.py": hashlib.sha256(helper).hexdigest()},
    "actual_incident": {"run": failure["native_run"], "target": "test", "path": "/scratch/linux-gate-installed-role/"+failure["native_run"], "dev":19, "ino":23074372, "native_owner_pid":failure["native_owner_pid"], "native_owner_birth":failure["native_owner_birth"], "namespace_and_freeze":"HELD; no additional native facts measured by this audit", "raw_failure_record_sha256":hashlib.sha256(failure_raw).hexdigest(), "raw_archive_sha256":failure["archive_sha256"]},
    "conclusion": {
        "registered_generic_failed_installed_role_census_disposition_available": False,
        "reason": "The audited Gate parser and dispatch register only two standalone census/retire routes; both are exact unrelated incident controllers. The generic ordinary router-clean and the installed-role success cleanup primitives do not supply a fresh failed-namespace census/disposition route.",
        "executable_existing_recovery_command_for_this_P6_incident": None,
        "P7_helper_or_ACK_reuse": "REFUSED_BY_ITS_ORIGINAL_FIXED_RUN_TARGET_CREATION_BINDING; no source adaptation or old ACK reuse is authorized by this audit",
    },
    "audited_registry": {
        "parser_literal_commands":sorted(literal_names, key=lambda v:v["line"]),
        "parser_loop_commands":{"line":12371,"names":["router-inner","router-clean","router-role-inner"]},
        "router_side_dispatch":{"line":12397,"names":["router-inner","router-clean","router-role-inner"]},
        "laptop_unlabelled_dispatch":{"line":12403,"names":["router-role-retire","router-cli-incident-retire"]},
        "dispatch":defs["_dispatch"],
        "no_standalone_precondition_census_or_generic_role_incident_parser_entry":True,
    },
    "registered_routes": [
        {"command_abi":"router-role-retire --phase {census,retire} --run ROOT-SI9-ADV12-D856-R2-ARM-A--role-b9a7bf04603a4c8d4fe0b20efac2b0cb --evidence PATH [--census-sha256 ROOT_ACKED_HEX]", "parser_lines":[12374,12384], "handler":defs["router_role_retire_main"], "target_binding":defs["_retire_link"], "fixed_incident_constants_lines":[6333,6390], "fixed_target":"test/root@172.31.0.3:22", "fixed_creation":{"dev":27,"ino":27399923}, "not_applicable":"The parser choices and handler reject any run other than _RETIRE_RUN; the controller also binds the d856 source/pack/raw-log/eight-row ADV12 layout. Matching target test alone does not make this generic.", "execute_for_current_P6":False},
        {"command_abi":"router-cli-incident-retire --phase {census,retire} --evidence PATH [--root-ack PATH]", "parser_lines":[12386,12392], "handler":defs["router_cli_incident_retire_main"], "helper":"scripts/linux_cli_incident_retire.py", "fixed_bindings_lines":[22,28], "fixed_run":"DIAG-P7-NATIVE55-81DD-TEST2-20261124--role-f6ead8741072da43ee8fa67593c4c2c4", "fixed_target":"test2", "fixed_creation":{"dev":27,"ino":36966953}, "native_fixed_bindings_lines":[226,228], "ack_parser_lines":[148,168], "main_target_validation_lines":[884,926], "not_applicable":"No --run or --target override exists; helper/native literal and ACK bind P7 test2/run/dev/ino/program/source. Current P6 run/test/dev19ino23074372 differ. The old P7 ACK is not a current census or authority.", "execute_for_current_P6":False},
        {"command_abi":"router-clean --run RUN", "parser_lines":[12371,12373], "handler":defs["router_clean_main"], "route_kind":"router-side ordinary pytest run cleanup, not a laptop failed-role census controller", "namespace":"ROUTER_RUNS=/data/test-runs (constant473)", "not_applicable":"CLI does not expose its internal runs/scratch/private kwargs. Calling it for the installed-role /scratch namespace through private overrides would not be the registered command ABI. Its stop_group/rmtree/clean_scratch path is not a record-only installed-role census.", "execute_for_current_P6":False},
        {"command_abi":"router-role-inner --run RUN", "parser_lines":[12371,12373], "handler":defs["router_role_inner_main"], "route_kind":"protected original bootstrap native execution; not census-only or incident recovery", "not_applicable":"Source/work/Root custody and job dispatch at9062+ lead to native control, retirement, result and success census. It must not be replayed to manufacture incident cleanup evidence.", "execute_for_current_P6":False},
    ],
    "existing_non_cli_primitives": [
        {"function":defs["root_role_clean_command"], "ABI":"(run, dev:int, ino:int, census_sha256:str) -> fixed _ROOT_ROLE_CLEAN command text", "native_program_lines":[5580,5810], "host_caller":defs["_root_role_host_cleanup"], "limits":"A success namespace-census hash is required; original program verifies creation, retired owner, absent uncertainty marker and exact census before deletion. No record-only census phase or new incident ACK is exposed. Current actual cleanup already returned ROOT_ROLE_CLEANUP_UNCONFIRMED; invoking it again without changed proven input would be a known-bad retry.", "not_a_registered_generic_incident_route":True},
        {"function":defs["_root_role_namespace_census"], "caller_success_sequence_lines":[9143,9156], "limits":"Only after successful case descendant retirement, rejects uncertainty/still-owned descendants, then captures this process scope and writes census O_EXCL. Not a standalone remote census of an abandoned failed run.", "not_a_registered_generic_incident_route":True},
        {"function":defs["target_census_command"], "ABI":"(purpose='role', target=<closed target>) -> fixed precondition command text", "host_caller":defs["remote_precondition_census"], "record_only_contract_lines":[8244,8259], "field_set_lines":[7593,7625], "placement_lines":[8745,8752], "limits":"S2 container/credentials/prefix/UID/marker precondition view before a NEW mkrun; no failed run/dev/ino/owner argument and no per-namespace failed-role census. RECORD_ONLY is not cleanup acceptance. There is no independent CLI parser for it; an ad-hoc function call is not an existing registered disposition command.", "not_a_registered_generic_incident_route":True},
        {"function":defs["_root_role_precondition_census"], "limits":"S3 in-process under the original lock and before fence; also not a standalone held-namespace disposition route.", "not_a_registered_generic_incident_route":True},
    ],
    "concrete_next_plan_before_any_effect": [
        "Root reads this absence/ABI report and the original owner/retirement predicate audit; preserve current rawarchive0a333, source6648, exact dev19ino23074372, namespace/frozen and all failure records.",
        "A bounded source extension is required for an official exact-P6 failed-role census/disposition route. Root must choose/own/review that actual source change and its registered interface; this report supplies no invented command, schema, target override or grant.",
        "First proposed phase must be read-only facts for this exact existing run/target/creation identity, using the original real FD/path/owner/native-namespace constraints and public metadata only. Existing unrecorded native owner PID/birth are UNKNOWN, not the host receipt PID; a later authorized official producer must measure required fresh facts.",
        "Any deleting phase remains a separate action after Root inspects an actual fresh census and exact source/program bindings. Do not reuse unrelated d856/P7 ACKs, remove uncertainty, broaden ordinary router-clean, invoke internal success cleanup around a refusal, or replay the native case as a census.",
        "No census/SSH/cleanup/retry or any source extension has been executed or granted here. Native/whole phase/default/release acceptance remains OPEN.",
    ],
    "effects":{"product_import":False,"PLAN_or_gate_invocation":False,"SSH_or_router_read":False,"census":False,"cleanup_or_retry":False,"runtime_tests":False,"tracked_source_edit":False,"sync":False,"cache_report_only":True},
}
out=A/"REGISTRY-CONTRACT-AUDIT.json"
out.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
short="""Audited exact source66488808. No registered generic failed-installed-role census/disposition route applies to P6 run --role-e694271f3aa3007d33c21f979a0425bc, targettest, dev19/ino23074372.

Gate parser12371-12411 registers router-role-retire only for d856 ADV12 (_RETIRE_RUN6340; handler7509) and router-cli-incident-retire only for81dd/test2 (handler7535; helper22-25/native226-228/ACK149-168). Neither permits this run/target/creation binding.

router-clean3755 is ordinary /data/test-runs (473), not the installed-role /scratch namespace (1081). root_role_clean_command5812/_root_role_host_cleanup6313 are success-census-dependent cleanup primitives; _root_role_namespace_census8990 runs only after successful retirement9143-9156. S2target_census_command8041/remote_precondition_census8244 is pre-mkrun record-only container/prefix/UID/marker data, not a failed-run census and not a standalone registered CLI.

Root needs a bounded actual source extension/interface before any exact-P6 fresh census/disposition effects. No recovery command, new schema or ACK/grant is invented. Existing namespace/freeze, raw0a333 and unrelated P7/d856 records remain preserved. This audit read local source/metadata only; no import, runtime, SSH, census, cleanup, retry, tracked edit or sync occurred.
"""
(A/"SHORTREFS.md").write_text(short,encoding="utf-8")
print(json.dumps({"audit_sha256":hashlib.sha256(out.read_bytes()).hexdigest(),"shortrefs_sha256":hashlib.sha256((A/"SHORTREFS.md").read_bytes()).hexdigest(),"literal_commands":len(literal_names)}))
