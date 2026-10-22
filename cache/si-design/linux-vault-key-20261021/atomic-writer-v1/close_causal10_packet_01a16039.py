"""Read completed finite10 raw evidence and classify exact reviewed first oracles."""
import ast
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN = HERE / "causal10-runtime/epoch-1792646555087151100"
FILE = "src/trader_safebox/vault/filevault.py"
TEST = "tests/safebox/vault/test_atomic_file_replace.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def pins(root):
    return {p.relative_to(root).as_posix(): sha(p) for p in sorted(root.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts}


def write(path, value):
    assert not path.exists(), path
    path.write_bytes((json.dumps(value, indent=2) + "\n").encode("utf-8"))


external = {
    "causal10-runtime-root-release-01a16039-v1.json": "18da1db2d719997a101e1e18ba2747bad9342bba290f0ac8ec8f0cfbfe7023bd",
    "causal10-finite-metadata-01a16039.json": "9a0bc6377b385456978c1c4ab21f68d09203dc1d9869b265aec26c2d4ae1eda1",
    "fresh-runtime-union-packet-01a16039.json": "fa3583e9e79cf95bade7095ee7271f8dbf7f524958fc7d1e59b0423bf16cbe12",
    "runtime53-four-union-completed-root-audit.json": "d13a3fbd6945e12c524cad10ed6c68fadf5b33f8962d396f8487aca8925dcd0a",
    "completed-runtime-packet-independent-peer-r11-v1.json": "d01503ad20ccf4fa5c85aeefaf238a3b1c0faf6fba1e43b1db2528f410267835",
    "causal10-metadata-completed-root-review.json": "f6847516eecfebc9b2548c20cb18ea11381043efa94e183ac7726d2773f342e5",
}
for path, expected in external.items():
    assert sha(HERE / path) == expected
recipes = read(HERE / "causal10-finite-metadata-01a16039.json")["mutants"]
union = read(HERE / "fresh-runtime-union-packet-01a16039.json")
baseline_pins = union["source21_pins"]
assert pins(HERE / "source") == pins(HERE / "frozen-source21") == baseline_pins
assert read(RUN / "baseline-source21-pins.json") == baseline_pins
baseline = (HERE / "source" / FILE).read_bytes().decode("utf-8")
tree = ast.parse(baseline)
functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
terminal = read(RUN / "terminal.json")
assert terminal["status"] == "EXACT_FINITE10_TERMINAL_AWAITING_ORACLE_AUDIT"
assert len(terminal["results"]) == len(recipes) == 10
assert terminal["baseline_reruns"] == 0 and terminal["source21_baseline_unchanged"]
assert sha(HERE / "run_causal10_01a16039.py") == sha(RUN / "host_runner.py") == "e8563533755ab1fedf4f51c5b5974a7cd84b543d4838a7f98d374a56fa2b6e73"
parent_inner = HERE / "fresh-runtime/epoch-1792645891559586200/control/run_inner.py"
environment_prefix = parent_inner.read_bytes().split(b"import pytest\n", 1)[0]
baseline_nodeids = read(HERE / "fresh-runtime-union-nodeids-01a16039.json")["unique_ids_each_leg"]
baseline_b = HERE / "fresh-runtime/epoch-1792645891559586200/amd64-B"
baseline_b_proof = read(baseline_b / "proof.json")
assert baseline_b_proof["collected_unique_nodeids"] == baseline_nodeids
oracles = {
    "AW01-nofollow-entry": ("AssertionError", ['assert outcome.reason == "PERMISSIONS"', "'STORAGE' == 'PERMISSIONS'"],
        "The no-follow guard regression reaches temporary-open spy and returns STORAGE rather than original PERMISSIONS; original first outcome assertion detects it.",
        "Later called==[] and other post-failure test assertions were not reached in mutant run."),
    "AW02-write-all": ("AssertionError", ["assert len(counts) > 1", "len([7])"],
        "The short-write loop exits after one native7-byte write; original count>1 assertion detects it.",
        "Later total-count/complete-byte/previous assertions were not reached in mutant run; baseline reached and passed them."),
    "AW03-file-barrier": ("AssertionError", ["assert trace.events == [", "'close:new' != 'file-sync'"],
        "Original real event-order assertion detects missing new-file fsync before close and link.",
        "Assertions after event order were not reached in mutant run."),
    "AW04-previous-barrier": ("AssertionError", ["assert trace.events == [", "'replace:primary' != 'previous-sync'"],
        "Original event-order assertion detects primary replacement before the required previous-directory barrier.",
        "Assertions after event order were not reached in mutant run."),
    "AW05-primary-attempt-fact": ("AssertionError", ['assert outcome.primary == "ATTEMPTED_UNKNOWN"', "'NOT_ATTEMPTED' == 'ATTEMPTED_UNKNOWN'"],
        "Completed-then-raised actual primary replacement leaves NOT_ATTEMPTED if the pre-call fact is omitted; original unknown-state assertion detects it.",
        "Later previous/barrier/byte and no-replay assertions were not reached in this mutant branch."),
    "AW06-collision-ownership": ("FileNotFoundError", ["assert path.stat().st_ino == identity", "No such file or directory", ".prev.tmp'"],
        "A failed exclusive link falsely claims the pre-existing matching-old hardlink; owned-cleanup removes it. Original collision inode-preservation assertion raises FileNotFoundError at that exact path, a reviewed functional oracle rather than missing setup/import infrastructure.",
        "Later collision-byte/primary/previous assertions were not reached after missing expected collision path."),
    "AW07-commit-facts-cleanup": ("AssertionError", ["assert (outcome.primary, outcome.previous, outcome.barrier) == (primary, previous, barrier)", "('NOT_ATTEMPTED', 'REPLACE_RETURNED', 'NONE')"],
        "After returned publication and final barrier, a cleanup close fault must retain returned facts; original tuple assertion detects their reset.",
        "Later reason/byte/cleanup and final-barrier assertions were not reached in mutant run."),
    "AW08-control-handler-regression": ("SystemExit", ["KeyboardInterrupt: original-errno-control", 'raise SystemExit("different-cleanup-control")', "SystemExit: different-cleanup-control"],
        "Exact historical wrapper allows cleanup SystemExit to mask an already active errno-getter KeyboardInterrupt; the original pytest.raises(KeyboardInterrupt) refuses the wrong outward control. This is the reviewed two-fault behavior, not an accidental process exit or infrastructure error.",
        "Assertions after the raises context were not reached in mutant run; the baseline reached exact-object and cleanup-order assertions."),
    "AW09-owned-identity-cleanup": ("AssertionError", ["assert outcome.cleanup_failed", "cleanup_failed=False"],
        "Skipping tracked-name identity check fails to mark controlled foreign substitution; original cleanup_failed assertion detects it.",
        "Later possible_orphan/foreign-payload-preservation assertions were not reached in mutant run; no direct runtime credit is assigned to those later assertions."),
    "AW10-registration-close": ("AssertionError", ["assert closed == registered", "E   assert [] == ["],
        "Actual returned fd followed by append MemoryError receives no close if registration cleanup is removed; original closed-list identity assertion detects zero close attempts.",
        "Later EBADF/orphan/data assertions were not reached in mutant run; no mutant-run EBADF claim is made."),
}
results, inner_hashes, container_names = [], [], []
for recipe, terminal_row in zip(recipes, terminal["results"], strict=True):
    out = RUN / recipe["id"]
    receipt, proof = read(out / "receipt.json"), read(out / "proof.json")
    assert receipt["proof"] == proof
    assert receipt["id"] == terminal_row["id"] == recipe["id"]
    assert sha(out / "receipt.json") == terminal_row["receipt_sha256"]
    assert receipt["host_exit"] == terminal_row["host_exit"] == 0
    assert proof["pytest_exit"] == terminal_row["pytest_exit"] == 1
    assert receipt["classification"] == "OBSERVED_CALL_FUNCTIONAL_FAILURE_PENDING_ORACLE_REVIEW"
    assert not proof["infrastructure_or_unreviewed_failure"]
    assert proof["single_call_failed"] and not proof["single_call_survived"]
    assert proof["collection_errors"] == proof["unexpected_product_or_old_test_modules"] == []
    assert proof["collected_unique_nodeids"] == [recipe["unchanged_final_test_nodeid"]]
    reports = proof["reports"]
    assert [r["nodeid"] for r in reports] == [recipe["unchanged_final_test_nodeid"]] * 3
    assert [r["when"] for r in reports] == ["setup", "call", "teardown"]
    assert [r["outcome"] for r in reports] == ["passed", "failed", "passed"]
    name, expected_text, conclusion, unexecuted = oracles[recipe["id"]]
    assert reports[1]["exception"] == {"module":"builtins", "name":name}
    failure = reports[1]["longrepr"]
    assert all(piece in failure for piece in expected_text)
    assert all(forbidden not in failure for forbidden in ("NameError:", "ImportError:", "ModuleNotFoundError:", "SyntaxError:"))
    assert reports[0]["exception"] is reports[2]["exception"] is None
    assert sha(out / "stdout.txt") == receipt["stdout_sha256"]
    assert sha(out / "stderr.txt") == receipt["stderr_sha256"]
    assert not (out / "stderr.txt").read_bytes()
    assert sha(out / "report.xml") == proof["junit_raw_sha256"]
    stdout = (out / "stdout.txt").read_bytes()
    vv = [m.group(1).decode("utf-8") for m in re.finditer(
        rb"^(tests/safebox/vault/test_atomic_file_replace\.py::\S+) FAILED", stdout, re.MULTILINE)]
    assert vv == [recipe["unchanged_final_test_nodeid"]]
    suites = ET.fromstring((out / "report.xml").read_bytes()).findall("testsuite")
    assert len(suites) == 1
    suite = suites[0]
    assert {key:suite.attrib[key] for key in ("tests", "failures", "errors", "skipped")} == {
        "tests":"1", "failures":"1", "errors":"0", "skipped":"0"}
    cases = suite.findall("testcase")
    assert len(cases) == 1 and cases[0].attrib["name"] == recipe["unchanged_final_test_nodeid"].split("::",1)[1]
    assert len(cases[0]) == 1 and cases[0][0].tag == "failure"
    assert all(piece in cases[0][0].text for piece in expected_text)
    expected = baseline_pins | {FILE:recipe["mutant_reconstructed_raw_sha256"]}
    assert pins(out / "source") == expected == receipt["source21_pins"]
    assert receipt["source_baseline_frozen_and_mutant_before_after_exact"]
    assert read(out / "control/pins.json") == expected
    assert read(out / "control/recipe.json") == recipe
    node = functions[recipe["only_function"]]
    assert node.end_lineno is not None
    segment = "".join(baseline.splitlines(keepends=True)[node.lineno-1:node.end_lineno])
    assert segment.count(recipe["old_segment"]) == 1
    mutant = baseline.replace(segment,segment.replace(recipe["old_segment"],recipe["new_segment"],1),1)
    assert (out / "source" / FILE).read_bytes() == mutant.encode("utf-8")
    before = {n.name:ast.dump(n,include_attributes=False) for n in tree.body if isinstance(n,ast.FunctionDef)}
    after = {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(mutant).body if isinstance(n,ast.FunctionDef)}
    assert [key for key in before if before[key]!=after[key]] == [recipe["only_function"]]
    inner = (out / "control/run_inner.py").read_bytes()
    assert inner.split(b"import pytest\n",1)[0] == environment_prefix
    inner_hashes.append(sha(out / "control/run_inner.py"))
    assert (out / "control/pytest.ini").read_bytes() == b"[pytest]\naddopts = --strict-markers\n"
    assert proof["uid"] == proof["gid"] == 1000 and proof["HOME"] == "/home/tester"
    assert proof["python"].startswith("3.14.8 ") and proof["machine"] == "x86_64"
    assert proof["LC_ALL"] == "C.UTF-8" and proof["PYTHONUTF8"] == "1" and proof["utf8_mode"] == 1 and proof["TZ"] == "UTC"
    assert proof["network_interfaces"] == ["lo"]
    assert proof["security_status"] == {"CapEff":"0000000000000000", "NoNewPrivs":"1"}
    assert proof["vault_test_mode"] == "0o700" and proof["source21_before_after_exact"]
    command = receipt["command"]
    for flag, value in (("--network","none"),("--user","1000:1000"),("--memory","512m"),
                        ("--cap-drop","ALL"),("--security-opt","no-new-privileges"),("--platform","linux/amd64")):
        assert command[command.index(flag)+1] == value
    assert "--pull=never" in command and "--read-only" in command
    assert sum(arg == "--mount" for arg in command) == 2
    assert "/vault-test:rw,noexec,mode=0700,uid=1000,gid=1000,size=16777216" in command
    container_names.append(command[command.index("--name")+1])
    assert "--rootdir=/tmp/source" in proof["pytest_command"]
    assert proof["pytest_command"][-1] == recipe["unchanged_final_test_nodeid"]
    assert receipt["baseline_reuse"] == recipe["existing_baseline"]
    assert not receipt["baseline_rerun"] and not receipt["old_suites_executed"]
    baseline_matches = [r for r in baseline_b_proof["reports"] if r["nodeid"] == recipe["unchanged_final_test_nodeid"]]
    assert len(baseline_matches) == 3 and all(r["outcome"] == "passed" for r in baseline_matches)
    assert sha(baseline_b / "receipt.json") == recipe["existing_baseline"][1]["receipt_sha256"]
    assert sha(baseline_b / "proof.json") == recipe["existing_baseline"][1]["proof_sha256"]
    results.append({"id":recipe["id"],"classification":"AUTHOR_VERIFIED_REVIEWED_FUNCTIONAL_KILL_AWAITING_ROOT_PEER",
        "target":recipe["unchanged_final_test_nodeid"],"single_helper":recipe["only_function"],
        "mutant_sha256":recipe["mutant_reconstructed_raw_sha256"],"unchanged_test_sha256":baseline_pins[TEST],
        "receipt_sha256":sha(out / "receipt.json"),"proof_sha256":sha(out / "proof.json"),
        "stdout_sha256":sha(out / "stdout.txt"),"stderr_sha256":sha(out / "stderr.txt"),
        "junit_raw_sha256":sha(out / "report.xml"),"selected_collected":1,"call_failed":1,
        "setup_teardown":"PASS/PASS","pytest_exit":1,"harness_exit":0,"seconds":receipt["seconds"],
        "actual_exception":name,"actual_first_failure":failure,"causal_conclusion":conclusion,
        "unexecuted_assertions_limit":unexecuted,"baseline_reuse":recipe["existing_baseline"],"baseline_reruns":0})
assert len(set(inner_hashes)) == 1 and len(set(container_names)) == 10
assert pins(HERE / "source") == pins(HERE / "frozen-source21") == baseline_pins
evidence = {p.relative_to(HERE).as_posix():sha(p) for p in sorted(RUN.rglob("*")) if p.is_file()}
for path in (*external, "run_causal10_01a16039.py", "close_causal10_packet_01a16039.py"):
    evidence[path] = sha(HERE / path)
evidence_path = HERE / "causal10-completed-evidence-pins-01a16039.json"
write(evidence_path,evidence)
packet = {
    "status":"COMPLETED_EXACT_FINITE10_AUTHOR_ORACLE_CLASSIFIED_AWAITING_ROOT_INDEPENDENT_AUDITS",
    "runtime_epoch":RUN.relative_to(HERE).as_posix(),"terminal_sha256":sha(RUN / "terminal.json"),
    "release_sha256":external["causal10-runtime-root-release-01a16039-v1.json"],
    "baseline_source21_pins":baseline_pins,"external_closed_pins":external,
    "evidence":{"path":evidence_path.name,"sha256":sha(evidence_path),"entries":len(evidence)},
    "observed_reviewed_functional_kills":10,"survived_or_equivalent":0,"infrastructure_or_unreviewed_no_credit":0,
    "new_mutant_case_executions":10,"baseline_reruns":0,"old53_70_133_or_other_suites_executed":False,
    "results":results,"host_runner_sha256":sha(RUN / "host_runner.py"),"common_inner_sha256":inner_hashes[0],
    "baseline_witness":"Exact selected unchanged IDs already PASS in closed final-source53x4. This run executes only mutants, never fabricates or reruns baseline PASS. AMD-A old RED92 mapping remains unchanged.",
    "failure_credit":"Selected target only; setup/teardown PASS and CALL FAIL, exact raw-vv/hook/JUnit identity. AW06 FileNotFoundError is lost pre-existing collision at original inode assertion; AW08 SystemExit is reviewed cleanup masking original KeyboardInterrupt. Later assertions after each first failure receive no mutant-run credit.",
    "AST_scope":"Every isolated21file copy changes only exact declared new helper function; all accepted reader15functions/otherAST/test20remaining files original byte/AST exact. Original source/frozen snapshots unchanged.",
    "isolation":"Ten fresh immutable AMD64-B b04f containers sequential MAXONE,512MiB,networknone,readonlyroot,uidgid1000/defaultHOMEtester/capdrop/no-new-privileges,privatecopy/0700vault-test tmpfs/scratch. Same original environment prefix and explicit rootdir/strictmarkers.",
    "raw_hash_semantics":"Actual subprocess stdout/stderr and JUnit bytes, write_bytes/SHA256 without newline or encoding normalization.",
    "limits":"Ten bounded controls only, not exhaustive mutation score, publicwriter/fullowner/5s/lostupdate/generation/nonce/time/backup/restore/service/powerloss/antirollback/actualSI3/fullR11 acceptance. Conditional borrowed-FD/cooperative premises remain.",
    "actual_source_docs_HF_SAME2_memory_git_sync_router_accounts_models_network_modified":False,
    "next":"Root and independent completed audits; preserve all original runtime/static RED epochs. No additional runtime granted by this packet.",
}
path = HERE / "causal10-completed-packet-01a16039.json"
write(path,packet)
print(json.dumps({"packet":str(path),"sha256":sha(path),"entries":len(evidence),
    "functional_kills":10,"infrastructure_credit":0,"baseline_reruns":0}))
