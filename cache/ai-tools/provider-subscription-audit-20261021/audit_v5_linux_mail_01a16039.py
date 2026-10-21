"""Independent, read-only candidate review; no candidate import or execution."""
import ast
import copy
import hashlib
import json
from pathlib import Path
import re

root = Path(__file__).resolve().parent
out = root / "v5-diagnostic-peer-review-linux-mail-01a16039.json"
assert not out.exists()
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)
parse = lambda path: ast.parse(path.read_text(encoding="utf-8"))
packet_path = root / "v5-diagnostic-candidate-packet-01a16039.json"
assert sha(packet_path) == "bb574f58bd7a73341db425408fd7677e388af9be594f637d5d7aa5374a5e5413"
packet = json.loads(packet_path.read_bytes())
candidate = root / packet["candidate"]
baseline = root / "candidates-v4f"
for name, pin in packet["candidate_pins"].items():
    assert sha(candidate / name) == pin, name
for name, pin in packet["evidence_pins"].items():
    assert sha(root / name) == pin, name

oldsrc, newsrc = (parse(path / "install_verified_dsh.py") for path in (baseline, candidate))
oldtest, newtest = (parse(path / "test_install_verified_dsh.py") for path in (baseline, candidate))
defs = lambda tree: {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
olddefs, newdefs = defs(oldsrc), defs(newsrc)
changed = sorted(k for k in olddefs if dump(olddefs[k]) != dump(newdefs[k]))
added = sorted(set(newdefs) - set(olddefs))
assert changed == ["Deadline", "child_run", "main", "run_staged_job", "smoke", "start_staged_job"]
assert added == ["attach_child_diagnostic", "diagnostic_usage", "previous_regular_bytes", "recovery_preconditions", "safe_child_diagnostic", "safe_error_class"]
normsrc = copy.deepcopy(newsrc)
oldassign = {n.targets[0].id: n for n in oldsrc.body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)}
oldnames = {"OLD_WORKER_NAME", "OLD_JOB_NAME", "OLD_JOB_ID", "OLD_SOURCE_SHA", "OLD_SOURCE_SIZE", "OLD_RECORDS"}
newbody = []
for n in normsrc.body:
    if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
        if n.name in added:
            continue
        if n.name in changed:
            n = copy.deepcopy(olddefs[n.name])
    if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name):
        key = n.targets[0].id
        if key in oldnames:
            continue
        if key in {"WORKER_NAME", "JOB_NAME", "JOB_OWNER"}:
            n = copy.deepcopy(oldassign[key])
    newbody.append(n)
normsrc.body = newbody
assert dump(normsrc) == dump(oldsrc)
normtest = copy.deepcopy(newtest)
normtest.body = [n for n in normtest.body if not (isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in {"seed_previous_v1", "RecoveryDiagnosticTests", "ProbeDiagnosticTests"})]
setup = next(n for n in defs(normtest)["AsyncJobTests"].body if isinstance(n, ast.FunctionDef) and n.name == "setUp")
expected_seed = ast.parse("seed_previous_v1(self.home)").body[0]
seeds = [n for n in setup.body if dump(n) == dump(expected_seed)]
assert len(seeds) == 1
setup.body.remove(seeds[0])
assert dump(normtest) == dump(oldtest)
methods = lambda tree: {f"{cls.name}.{fn.name}": fn for cls in tree.body if isinstance(cls, ast.ClassDef) for fn in cls.body if isinstance(fn, ast.FunctionDef) and fn.name.startswith("test_")}
oldmethods, newmethods = methods(oldtest), methods(newtest)
assert len(oldmethods) == 58 and len(newmethods) == 76
assert all(dump(n) == dump(newmethods[k]) for k, n in oldmethods.items())
assertions = lambda tree: [dump(n) for n in ast.walk(tree) if isinstance(n, ast.Assert) or (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr.startswith("assert"))]
assert assertions(oldtest) == assertions(normtest) and len(assertions(oldtest)) == 226

proofs = {}
raw_pins = {}
for name, info in packet["validation"]["receipts"].items():
    path = root / info["path"]
    assert sha(path) == info["sha256"], path.name
    rec = json.loads(path.read_bytes())
    assert rec["candidate_pins"] == packet["candidate_pins"]
    assert rec["exit"] == 0 and rec["network"] == "none" and not rec["account_mounts"] and not rec["HOME_override"] and rec["router_commands"] == 0
    for raw, pin in rec["raw_sha256"].items():
        assert sha(root / raw) == pin, raw
        raw_pins[raw] = pin
    if name.endswith("tests"):
        raw = (root / rec["stderr"]).read_text(encoding="utf-8")
        rows = re.findall(r"^test_\S+ \(__main__\.(\w+\.test_\w+)\) \.\.\. (.+)$", raw, re.M)
        assert len(rows) == 76 and {n for n, _ in rows} == set(newmethods)
        passed = sum(state == "ok" for _, state in rows)
        skipped = sum(state.startswith("skipped ") for _, state in rows)
        assert (passed, skipped) == ((76, 0) if name == "linux-tests" else (40, 36))
        assert re.search(r"Ran 76 tests in [0-9.]+s\n\nOK", raw)
        proofs[name] = {"passed": passed, "skipped": skipped}
    else:
        events = [json.loads(line) for line in (root / rec["stdout"]).read_text(encoding="utf-8").splitlines() if line]
        final = events[-1]
        assert final["status"] == "passed" and final["real_CLI"] is True
        for flag in ("old_records_and_source_unchanged", "duplicate_start_no_relaunch", "HOME_unchanged", "synthetic_historical_v1_fixture"):
            assert final[flag] is True
        assert not final["source_or_identity_or_downloader_injection"] and final["model_calls"] == 0
        terminal = final["terminal"]
        raw = (json.dumps(terminal, sort_keys=True, allow_nan=False) + "\n").encode()
        declared = packet["validation"]["actual_CLI"][name]
        assert len(raw) == declared["terminal_canonical_bytes"] and hashlib.sha256(raw).hexdigest() == declared["terminal_sha256"]
        assert terminal["source_sha256"] == packet["candidate_pins"]["install_verified_dsh.py"]
        assert terminal["job_id"] == events[0]["result"]["job_id"]
        assert terminal["status"] == declared["status"]
        if name == "full":
            assert terminal["install"]["status"] == "installed" and terminal["verification"]["status"] == "verified"
            for op in ("install", "verification"):
                probes = terminal[op]["probe_diagnostics"]
                assert [p["check"] for p in probes] == ["version", "help"]
                assert [p["cap_seconds"] for p in probes] == [15, 20]
                assert all(p["status"] == "passed" and p["exit"] == 0 and p["stdout_bytes"] <= 16384 and p["stderr_bytes"] <= 16384 for p in probes)
        else:
            assert terminal["error"] == "FileNotFoundError" and terminal["phase"] == "wheel-acquire"
            assert terminal["install"] is None and terminal["verification"] is None
        proofs[name] = {"status": terminal["status"], "terminal_canonical_bytes": len(raw), "terminal_sha256": hashlib.sha256(raw).hexdigest()}

fixture = json.loads((candidate / "previous-v1-records.json").read_bytes())
observed = json.loads((root / "router-v1-terminal-identity-01a16039.json").read_bytes())["result"]
assert fixture == observed["records"] == packet["exact_previous_pins"]
assert observed["old_lock_free"] and observed["launcher_absent"] and observed["prefix_absent"]
for name, info in fixture.items():
    raw = (json.dumps(info["value"], sort_keys=True, allow_nan=False) + "\n").encode()
    assert len(raw) == info["size"] and hashlib.sha256(raw).hexdigest() == info["sha256"]
assert sha(baseline / "install_verified_dsh.py") == packet["generic_actual_v4f_unchanged_sha256"]

result = {
    "status": "CLEAR_INDEPENDENT_V5_LOCAL_SOURCE_LIFECYCLE_AND_EVIDENCE_REVIEW",
    "reviewer": "linux_mail_review",
    "scope": "CACHE only independent reading, hashing and AST analysis; no candidate import/execution, test rerun, router/account action, tracked edits, MANIFEST or deploy.",
    "packet_sha256": sha(packet_path),
    "candidate_pins": packet["candidate_pins"],
    "baseline_source_sha256": sha(baseline / "install_verified_dsh.py"),
    "baseline_test_sha256": sha(baseline / "test_install_verified_dsh.py"),
    "original58_test_methods_AST_exact": True,
    "original226_assertions_AST_exact": True,
    "whole_original_tests_AST_exact_after_one_explicit_fixture_call_and_new_defs_removed": True,
    "source_AST_exact_outside_documented_six_changed_definitions_six_helpers_and_constants": True,
    "independent_raw_receipt_hashes_exact": True,
    "raw_pins": raw_pins,
    "reviewed_runtime_evidence_not_rerun": proofs,
    "prior_router_record_fixture_exact_and_canonical_hashes_verified": True,
    "reviewed_safety": [
        "Fixed old FAILED v1 source plus three exact records, expected UID/modes, no pending/foreign entries and empty nonblocking free lock; no old PID signaling or old-record writes.",
        "Existing v5 history returned before recovery absence guards. New job requires recovery before exclusive mkdir; owned worker rechecks first inside install900. Concurrent starters remain single allocation; no reset or automatic retry.",
        "Recovery refuses either existing prefix/launcher by lstat including links; original atomic no-replace publication, conditional identity-bound rollback and final readback unchanged.",
        "Direct install/install-staged CLI refuse. Only fixed version/headless-help execute under sterile caches/cwd; original HOME preserved. No account/model operation.",
        "Child_run retains live per-stream16KiB+one overflow byte, fixed process-group cleanup and wait2. Added metadata records closed spawn/drain/wait/cleanup and class/count/hash/reaped data without child text/argv.",
        "Best-effort fixed getrusage snapshots have explicit DeadlineExpired propagation, no proc/environment/account/log-content reads. Original install900/check90/probe15/20/own-lock5/metadata32KiB limits remain.",
        "All18 new tests reviewed: real drain/wait timeout, explicit synthetic cleanup-timeout injection, previous-byte/source/link/pending/lock/publication refusal, worker recheck, history preservation, diagnostic privacy and direct-CLI barrier.",
        "Offline actual CLI harness copies exact reviewed source unchanged, seeds explicitly synthetic public v1 history, no injected identity/downloader/source, uses immutable ARM64 image, networknone/defaultHOME/no accounts, retains old bytes and proves repeated start equality."
    ],
    "findings": [],
    "limits": [
        "Local sterile Linux evidence does not establish the cause of prior actual-router timeout or a correction of it.",
        "Strict repository style/type gate is not GREEN for this standalone helper; packet accurately preserves the earlier inherited lint RED and narrow syntax checks.",
        "Source acceptance, inactive proposal/MANIFEST review and one explicit ordinary deploy remain root-owned. This review neither arms nor performs router installation.",
        "General safety beyond the documented fixed trusted same-UID source/job paths and original unchanged installer is not newly asserted."
    ],
    "audit_script_sha256": sha(Path(__file__)),
}
out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"review": str(out), "sha256": sha(out), "status": result["status"], "proofs": proofs}, indent=2))
