"""Prepare tracked-only981 test snapshot and guarded runtime metadata; execute none."""
import ast
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
read=lambda path:json.loads(path.read_bytes())


def write(path,value):
    assert not path.exists(),path
    path.write_bytes((json.dumps(value,indent=2)+"\n").encode("utf-8"))


def git(*arguments):
    result=subprocess.run(["git",*arguments],cwd=ROOT,capture_output=True,check=True)
    assert not result.stderr,result.stderr.decode("utf-8",errors="backslashreplace")
    return result.stdout


commit=git("rev-parse","ab154").decode("ascii").strip()
assert commit=="ab15454a1b8ee8cf7cf2718aa0108f1792333c20"
assert git("rev-parse","HEAD").decode("ascii").strip()==commit
assert not git("diff","--name-only",commit,"--")
tree=git("ls-tree","-rz","--full-tree",commit)
entries=[]
for raw in tree.split(b"\0"):
    if not raw:continue
    record,path=raw.split(b"\t",1)
    mode,kind,blob=record.decode("ascii").split()
    label=path.decode("utf-8")
    assert mode in ("100644","100755") and kind=="blob"
    assert not Path(label).is_absolute() and ".." not in Path(label).parts
    assert label == ".claude/settings.json" or Path(label).parts[0] not in (".cache","_wf",".venv",".claude",".codex")
    assert Path(label).name not in (".env",".env.local",".env.production")
    entries.append({"path":label,"git_mode":mode,"git_blob":blob})
assert len(entries)==len({r["path"] for r in entries})==980
all_entries=entries
excluded=[row for row in all_entries if row["path"]==".claude/settings.json"]
assert len(excluded)==1
entries=[row for row in all_entries if row["path"]!=".claude/settings.json"]
assert len(entries)==979
candidate=read(HERE/"candidate-pins.json")
assert sha(HERE/"packet.json")=="bc92858b08f5de583d13a4747d1884fc216118a564d0baa673a255e0d9b6065d"
assert sha(HERE/"source-static-completed-root-review-v1.json")=="3845e8d6d232e8b0faa2ab3bf70e618b608521769b292028048e75bdd541d24d"
assert sha(HERE/"source-static-completed-independent-peer-r11-v1.json")=="2c554ad58809acc97a81c426d52353c2c166b9c9b18fa6407b6b63a86b703631"
assert all(sha(HERE/"candidate"/p)==value for p,value in candidate.items())
assert all(sha(HERE/"frozen-candidate6"/p)==value for p,value in candidate.items())
preimages=read(HERE/"preimage-pins.json")
assert len(candidate)==6 and len(preimages)==4
assert all(sha(ROOT/p)==value for p,value in preimages.items())
new_paths=set(candidate)-set(preimages)
assert new_paths=={"src/trader_safebox/_duration.py","tests/safebox/test_duration.py"}
assert not new_paths & {row["path"] for row in entries}
snapshot=HERE/"runtime-source"
assert not snapshot.exists()
snapshot.mkdir()
base={}
for row in entries:
    relative=row["path"]
    original=ROOT/relative
    assert original.is_file() and not original.is_symlink()
    raw=original.read_bytes()
    base[relative]=hashlib.sha256(raw).hexdigest()
    dest=snapshot/relative
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(raw)
    assert sha(dest)==base[relative]
for relative,value in candidate.items():
    dest=snapshot/relative
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(HERE/"candidate"/relative,dest)
    assert sha(dest)==value
actual={p.relative_to(snapshot).as_posix():sha(p) for p in sorted(snapshot.rglob("*")) if p.is_file()}
expected=base|candidate
assert len(actual)==len(expected)==981 and actual==expected
unaffected={p:value for p,value in base.items() if p not in preimages}
assert len(unaffected)==975 and all(actual[p]==value for p,value in unaffected.items())
assert all(sha(ROOT/p)==value for p,value in base.items())
assert not git("diff","--name-only",commit,"--")
assert (snapshot/"tests/conftest.py").read_bytes()==(ROOT/"tests/conftest.py").read_bytes()
for name in ("runtime_inner_linux_01a16039.py","runtime_host_guarded_linux_01a16039.py"):
    ast.parse((HERE/name).read_bytes(),filename=name)
write(HERE/"runtime-base979-pins.json",base)
write(HERE/"runtime-source981-pins.json",expected)
write(HERE/"runtime-original975-pins.json",unaffected)
write(HERE/"runtime-tracked980-git-inventory.json",all_entries)
policy="tests/unit/boundary/test_clock_rule.py"
trip="tests/architecture/test_tripwires.py"
module="tests/safebox/test_duration.py"
policy_names=["test_the_duration_policy_discharges_only_the_actual_native_file",
    "test_native_shape_changes_cannot_spend_the_duration_exception",
    "test_other_clock_routes_still_fail_inside_the_exact_duration_path",
    "test_missing_native_reader_is_a_stale_allowance_failure"]
trip_names=["test_the_native_safebox_duration_exception_is_present_and_nonvacuous",
    "test_no_host_clock_read_outside_the_clock_module",
    "test_no_import_time_side_effect_and_no_mutable_global_in_src",
    "test_step_1b_scope_law_holds_in_src",
    "test_no_code_rule_is_silenced_with_noqa_in_src"]
selectors=[module,*[policy+"::"+name for name in policy_names],*[trip+"::"+name for name in trip_names]]
families=[]
case_forecasts={}
for path,names in ((module,None),(policy,policy_names),(trip,trip_names)):
    functions=[n for n in ast.parse((snapshot/path).read_bytes()).body if isinstance(n,ast.FunctionDef)
               and n.name.startswith("test_") and (names is None or n.name in names)]
    if names is not None:assert {n.name for n in functions}==set(names)
    count=0
    for function in functions:
        cases=1
        for decorator in function.decorator_list:
            if isinstance(decorator,ast.Call) and isinstance(decorator.func,ast.Attribute) and decorator.func.attr=="parametrize":
                assert isinstance(decorator.args[1],(ast.List,ast.Tuple))
                cases*=len(decorator.args[1].elts)
        count+=cases
        families.append(path+"::"+function.name)
    case_forecasts[path]=count
assert case_forecasts=={module:16,policy:26,trip:5}
assert len(families)==15 and sum(case_forecasts.values())==47
old37=[policy+"::"+n.name for n in ast.parse((HERE/"preimages"/policy).read_bytes()).body
       if isinstance(n,ast.FunctionDef) and n.name.startswith("test_")]
assert len(old37)==3 and not set(old37)&set(families)
plan={
    "status":"PREPARED_ONLY_NO_RUNTIME_OR_COLLECTION_ROOT_RELEASE_REQUIRED",
    "snapshot":"runtime-source","snapshot_kind":"Filtered tracked-files cache test snapshot: omit exact tracked .claude/settings.json without reading/copying/stubbing it. Also no ignored .claude/settings.local.json/env/cache/Git/account files. Not activecheckout/worktree/branch.",
    "base_commit":commit,"base_tracked_files":979,"actual_commit_tracked_inventory":980,"excluded_tracked_config_metadata":excluded,"candidate6_existing4_new2":candidate,
    "candidate6_pins":candidate,"runtime_files":981,"other_original_tracked_raw_exact":975,
    "base979_pins_sha256":sha(HERE/"runtime-base979-pins.json"),
    "source981_pins_sha256":sha(HERE/"runtime-source981-pins.json"),
    "other975_pins_sha256":sha(HERE/"runtime-original975-pins.json"),
    "tracked_inventory_sha256":sha(HERE/"runtime-tracked980-git-inventory.json"),
    "raw_copy_semantics":"Copy979 actual tracked raw files at clean published ab154 after root explicitly excludes the one tracked Claude app config; Git attributes keep batchfiles CRLF while most files LF. Inventory records commit blobs but no claim all working-byte hashes equal Git blob canonical content. Every other975 raw file exactly matches frozen original working source; all6 overlay pins exact.",
    "original_full_conftest":{"path":"tests/conftest.py","sha256":expected["tests/conftest.py"],"stub":False,"PROJECT_ROOT_when_run":"/tmp/source","hypothesis_profile":"gate","examples":500,"property_examples_credit":False},
    "selectors":selectors,"expected_families":sorted(families),"old37_unselected_families":old37,
    "static_case_forecast":47,"module_static_forecasts":case_forecasts,
    "observed_cases_passed_skipped_deselected_or_collected":0,
    "untouched_suites":"No old37 rawClock cases, reader70, kernel53, composition133, frame52 or broad/unaffected tripwire/frozenMANIFEST suites.",
    "original_config":"Candidate pyproject only exact proposedperfile Ruff change; original pytest config/defaultstrict flags/importmode/markers/-mnotprobesandnotsoak retained. No added broad modefilter. Explicit selectors should observe0skip/0deselect; actual values must be reported.",
    "images":{"amd64":"sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba","arm64":"sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e"},
    "leg_order":["amd64-A","amd64-B","arm64-A","arm64-B"],
    "isolation":"Four fresh containers sequential MAXONE cachefunctional total; networknone/pullnever/read-onlyroot/user1000/defaultHOMEtester/capdropall/no-new-privileges/512MiB/private writable/tmp/source copied from immutable981ROsnapshot. Mount only snapshot and controls, never wholeproject/accounts/environment/ignoredpaths. Full originalconftest may create private generated.cache/Hypothesis files; they are not copied from host.",
    "environment":{"A":{"LC_ALL":"C","PYTHONUTF8":"0","HYPOTHESIS_PROFILE":"gate"},"B":{"LC_ALL":"C.UTF-8","LANG":"C.UTF-8","PYTHONUTF8":"1","TZ":"UTC","HYPOTHESIS_PROFILE":"gate"}},
    "host_runner":{"path":"runtime_host_guarded_linux_01a16039.py","sha256":sha(HERE/"runtime_host_guarded_linux_01a16039.py")},
    "inner_runner":{"path":"runtime_inner_linux_01a16039.py","sha256":sha(HERE/"runtime_inner_linux_01a16039.py")},
    "source_static_packet_sha256":sha(HERE/"packet.json"),
    "root_source_static_review_sha256":sha(HERE/"source-static-completed-root-review-v1.json"),
    "independent_source_static_review_sha256":sha(HERE/"source-static-completed-independent-peer-r11-v1.json"),
    "release_guard":"Host requires explicit--execute --root-release PATH; statusROOT_RELEASE_DURATION_FOCUSED_RUNTIME_FOUR_LEGS and exact host_runner_sha256/inner_runner_sha256/runtime_plan_sha256/runtime_source981_pins_sha256/source_static_packet_sha256/root_source_static_review_sha256/independent_source_static_review_sha256. No present preparation command executes host or child.",
    "evidence_after_later_release":"Raw subprocessstdout/stderr/XMLbytes+hashes, actual-vv/hook IDs/phases/modulecounts/0skipdeselecterrors, loaded originalconftest configROOT/sha, Python/platform/locale/HOME/network/mounts/security, exactsource981beforeafter. Stop remaininglegs atfirstRED/drift; preserveepochbeforefix.",
    "private981_not_whole_gate981":"Private snapshot=tracked979+NEW2, excludingtrackedClaudeconfig andallignoredconfigs; root whole2snapshot981=actual980+ignoredlocal1, a different inventory.",
    "not_accepted":"Current CLKexception/policy adoption/MANIFEST/fullowner/5slock acquisition/cadence/clockprovenance or actualSI3 remain unaccepted; prep/runselectedtests cannot confer them.",
    "actual_source_docs_HF_SAME2_memory_git_sync_router_accounts_models_network_modified":False,
}
plan_path=HERE/"runtime-plan-linux-01a16039-v1.json"
write(plan_path,plan)
preparation={"status":"PREPARED_ONLY_AWAITING_ROOT_HARNESS_REVIEW_AND_SEPARATE_RUNTIME_RELEASE",
    "runtime_plan_sha256":sha(plan_path),"host_sha256":sha(HERE/"runtime_host_guarded_linux_01a16039.py"),
    "inner_sha256":sha(HERE/"runtime_inner_linux_01a16039.py"),"source981_pins_sha256":sha(HERE/"runtime-source981-pins.json"),
    "base_commit":commit,"base979":979,"actual_commit_tracked980":980,"excluded_tracked_config_metadata":excluded,"source981":981,"unaffected_original975":975,
    "candidate6_exact":True,"original_full_conftest_exact":True,"git_worktree_clean_before_after":True,
    "selected_static_case_forecast_not_actual":47,"selected_families":15,
    "ignored_files_copied":0,"product_imports_pytest_collection_containers_or_tests_executed":0,
    "source_static_packet141_unchanged":True,"private981_not_whole_gate981":"Private=tracked979+new2/noClaudeconfigs; whole2gate981=actual980+ignoredlocal1. Counts coincide only, source inventories are distinct."}
write(HERE/"runtime-harness-preparation-linux-01a16039-v1.json",preparation)
print(json.dumps(preparation))
