"""Independent read/AST/byte review; never imports or executes the candidate."""
from pathlib import Path
import ast
import copy
import hashlib
import json

b = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
pin = lambda p: {"path": p.relative_to(b).as_posix(), "sha256": sha(p), "bytes": p.stat().st_size}
packet_path = b / "v6-v2-local-packet-01a16039.json"
assert sha(packet_path) == "fbe679ac9087e99c1ba1eafb11fc09b25495f8695a34a1a2d6fc207258f1b0d7"
packet = json.loads(packet_path.read_bytes())
frozen = json.loads((b / packet["frozen"]["path"]).read_bytes())
for path, row in frozen["pins"].items():
    assert pin(b / path)["sha256"] == row["sha256"] and (b / path).stat().st_size == row["bytes"]
source = b / "candidates-v6-startup-v2/install_verified_dsh.py"
assert sha(source) == "6c8320e145e48349134ad668d6bce5e6c0f8708010fd55b80fa5c587a3dbce6f"


def key(node):
    if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
        return (type(node).__name__, node.name)
    if isinstance(node, ast.Assign):
        return ("Assign", tuple(ast.dump(t) for t in node.targets))
    return ("literal", ast.dump(node, include_attributes=False))


def whole_ast(oldpath, newpath, allowed):
    old, new = ast.parse(oldpath.read_bytes()), ast.parse(newpath.read_bytes())
    oldkeys = [key(n) for n in old.body]
    oldmap = dict(zip(oldkeys, old.body, strict=True))
    assert len(oldmap) == len(old.body)
    restored = []
    changed = []
    added = []
    for i, node in enumerate(new.body):
        k = key(node)
        if i == 0 and isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            k = oldkeys[0]
        if k not in oldmap:
            added.append(k)
            continue
        if ast.dump(node, include_attributes=False) != ast.dump(oldmap[k], include_attributes=False):
            changed.append(k)
            node = oldmap[k]
        restored.append(node)
    assert set(changed) == set(allowed), changed
    assert ast.dump(ast.Module(body=restored, type_ignores=[]), include_attributes=False) == ast.dump(old, include_attributes=False)
    return {"changed": changed, "added": added, "restored_whole_module_AST": "EXACT"}


c9 = b / "candidates-v6-startup/install_verified_dsh.py"
v5 = b / "candidates-v5-diagnostic/install_verified_dsh.py"
v5allowed = [key(ast.parse(v5.read_bytes()).body[0])]
for name in ["WORKER_NAME", "JOB_NAME", "JOB_OWNER"]:
    v5allowed.append(("Assign", (ast.dump(ast.Name(id=name, ctx=ast.Store())),)))
v5allowed += [("FunctionDef", n) for n in ["recovery_preconditions", "terminal_valid", "start_staged_job", "run_staged_job", "main"]]
v5proof = whole_ast(v5, source, v5allowed)
c9proof = whole_ast(c9, source, [("FunctionDef", n) for n in ["terminal_valid", "start_staged_job", "run_staged_job", "_diagnostic_metadata_valid"]])
defs = lambda p: {n.name: n for n in ast.parse(p.read_bytes()).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
old, new = defs(c9), defs(source)
o = old["_diagnostic_metadata_valid"]
index = next(i for i, n in enumerate(o.body) if isinstance(n, ast.Assign) and ast.unparse(n) == "samples = probe['samples']")
assert ast.dump(ast.Module(body=o.body[index + 1:], type_ignores=[]), include_attributes=False) == ast.dump(ast.Module(body=new["_diagnostic_samples_valid"].body[1:], type_ignores=[]), include_attributes=False)
number = copy.deepcopy(o.body[0])
number.name = "_metadata_number"
assert ast.dump(number, include_attributes=False) == ast.dump(new["_metadata_number"], include_attributes=False)
tests = lambda p: {(c.name, n.name): n for c in ast.parse(p.read_bytes()).body if isinstance(c, ast.ClassDef) for n in c.body if isinstance(n, ast.FunctionDef)}
oldtests = tests(b / "candidates-v6-startup/test_startup_diagnostic.py")
newtests = tests(b / "candidates-v6-startup-v2/test_startup_diagnostic.py")
count = 0
for k, node in oldtests.items():
    if node.name.startswith("test_"):
        assert ast.dump(node, include_attributes=False) == ast.dump(newtests[k], include_attributes=False)
        count += 1
assert count == 36
assert ast.dump(defs(b / "v6-extra-runner-controls-01a16039/harness/test_v6_startup_lifecycle_01a16039.py")["RunnerControls"], include_attributes=False) == ast.dump(defs(b / "candidates-v6-startup-v2/test_runner_controls.py")["RunnerControls"], include_attributes=False)

evidence = [pin(packet_path)]
for name in ["reuse", "frozen", "statics"]:
    row = packet[name]
    assert sha(b / row["path"]) == row["sha256"]
    evidence.append(pin(b / row["path"]))
actual = []
for name, summary in packet["evidence"].items():
    folder = b / name
    receipt = json.loads((folder / "receipt.json").read_bytes())
    assert sha(folder / "receipt.json") == summary["receipt_sha256"]
    assert receipt["exit"] == 0 and receipt["pins"] == receipt["pins_after"]
    for path, digest in receipt["pins"].items():
        assert sha(folder / "source" / path) == digest
    for path, digest in receipt["raw_sha256"].items():
        assert sha(folder / path) == digest
    for path, digest in receipt.get("harness_pins", {}).items():
        assert sha(folder / "harness" / path) == digest
    evidence.extend(pin(p) for p in sorted(folder.rglob("*")) if p.is_file())
    if "actual-cli" in name:
        rows = [json.loads(s) for s in (folder / "stdout.txt").read_text().splitlines()]
        final = rows[-1]
        terminal = final["terminal"]
        raw = (json.dumps(terminal, sort_keys=True, allow_nan=False) + "\n").encode()
        assert len(raw) == final["terminal_bytes"] <= 32768
        assert hashlib.sha256(raw).hexdigest() == final["terminal_raw_sha256"] == final["job_pins"]["result.json"]
        assert rows[1]["result"]["value"] == rows[2]["result"]["value"] == terminal
        assert final["historical_pins_before"] == final["historical_pins_after"]
        assert final["real_terminal_restored_exactly"] and final["local_prefix_and_launcher_absent"]
        assert final["HOME"] == "/home/tester" and final["HOME_unchanged"]
        assert not final["source_import_injection"] and not final["worker_identity_injection"]
        assert terminal["install"] is None and terminal["installed"] is False
        controls = final["actual_cli_owned_result_corruption_controls"]
        assert len(controls) == (5 if "missing" in name else 2)
        assert all(r["status"] == "JOB_UNKNOWN" and r["relaunch"] is False for r in controls)
        actual.append({"run": name, "terminal_status": terminal["status"], "terminal_bytes": len(raw), "canonical_raw_sha256": final["terminal_raw_sha256"], "controls": controls,
                       "version_seconds": terminal["diagnostic"]["probe_diagnostics"][0]["elapsed_seconds"] if terminal["diagnostic"] else None,
                       "samples": len(terminal["diagnostic"]["probe_diagnostics"][0]["samples"]) if terminal["diagnostic"] else 0,
                       "historical_source_record_pins_unchanged": True, "real_terminal_restored_exactly": True})

fixture = json.loads(source.with_name("previous-records.json").read_bytes())
for epoch, name in [("v1", "router-v1-terminal-identity-01a16039.json"), ("v5", "router-v5-terminal-identity-01a16039.json")]:
    path = b / name
    assert sha(path) == packet["fixture_provenance"][epoch]["sha256"]
    actual_records = json.loads(path.read_bytes())["result"]["records"]
    for filename, row in fixture[epoch].items():
        assert all(row[k] == actual_records[filename][k] for k in ["size", "sha256", "value"])
        raw = (json.dumps(row["value"], sort_keys=True, allow_nan=False) + "\n").encode()
        assert len(raw) == row["size"] and hashlib.sha256(raw).hexdigest() == row["sha256"]
        if epoch == "v5":
            assert actual_records[filename]["mode"] == "0o600" and actual_records[filename]["uid"] == 1000
    evidence.append(pin(path))

host = "run_v6_v2_startup_local_01a16039.py"
older = b / "v6-v2-development-linux-unit-01a16039/harness" / host
newer = b / "v6-v2-actual-cli-full-01a16039/harness" / host
assert sha(older) == "ed19196f32ed6cb4401b568d5d43edc8206fa51ef87aa747f7774bbcd46aa306"
assert sha(newer) == "9d5bb1de1cb8e99297679dd344989a3d2e0cefd7b4f1f0ff388192d72c37a6fe"
before = b'timeout=1080 if MODE == "full" else 75'
after = b'timeout=1080 if MODE == "full" else 200 if MODE == "missing" else 75'
assert older.read_bytes().count(before) == 1 and older.read_bytes().replace(before, after) == newer.read_bytes()
addendum = b / "v6-v2-harness-epoch-addendum-01a16039.json"
assert sha(addendum) == "ba9be2a79c59480ae6c8ba58587f1d356672d65c80ee04e461bc6e2f8b5bd8f5"
evidence.append(pin(addendum))
evidence.extend(pin(p) for p in sorted((b / "v6-v2-statics-01a16039").glob("*.txt")))

review = {
    "status": "CLEAR_FOR_EXACT_CACHE_DIAGNOSTIC_SOURCE_AND_LOCAL_EVIDENCE_ROOT_ADOPTION_SEPARATE",
    "reviewer": "linux_mail_review / 01a16039",
    "scope": "Independent read/AST/byte review only; no candidate import/execution, tests rerun, tracked/MANIFEST/docs/memory/git/router/account changes. Exact6c8320e1 v2 only.",
    "source": pin(source), "packet": pin(packet_path), "evidence": evidence,
    "findings": [],
    "resolved_c9_finding": {"id": "FAILED_STATUS_READER_SCHEMA_GAP", "prior_limited_review": pin(b / "v6-startup-peer-review-linux-mail-01a16039-c9-limited.json"),
                            "resolution": "Every terminal status now validates closed top schema and whole32768 cap. Failed started/failed/returned/passed partial probes share unchanged sample16KiB/5slots/4threads/5entries validation, error/phase enums, counters, child fields and no raw text. Invalid producer data becomes revalidated closed InvalidReceipt fallback. Actual status CLI rejects malformed owned failed records and refuses relaunch, then exact original terminal is restored.",
                            "not_claimed": "No same-UID isolation guarantee or real vendor-version failed terminal in the sterile CLI; missing-wheel failure and explicit post-terminal corruption controls are distinguished from genuine samples."},
    "ast_proofs": {"v5_to_v2": v5proof, "c9_to_v2": c9proof, "sample_tail": "EXACT after moving to shared function; number helper exact after declaration rename", "old36_test_functions": "whole AST EXACT", "three_runner_controls_class": "whole AST EXACT", "fixture_helper_change": "diagnostic_stub phase literal only -> closed vendor-version enum, explicitly a unit schema fixture, never a vendor runtime proof"},
    "reviewed_contracts": [
        "Sampling timer absolute min20ms/childend/outerend, main-thread preflight, foreign/periodic unavailability, elapsed-adjusted restoration, DeadlineExpired priority and no child-end renewal; actual delayed-install/stall/alarm/cleanup controls reviewed.",
        "Only fresh owned Popen PID/TIDs and fixed proc paths, UID/session/start/boot anchors before/after; stat8193/wchan65/number-only syscall24; no rawcomm/unknownwchan/argv/env/syscallargs or exception text; observed-thread counts explicitly partial.",
        "Exact pinned failed v1/v5 sources and six fixed records, free locks in fixed order, no publication before allocation and worker recheck; exclusive namespace/historical status means no relaunch. Legacy76 install tests remain historical, not execution acceptance for v2.",
        "Allowed CLI cannot call install/check-installed/help/publisher. Only private ai-setup extraction and exact actual binary --version15. Worker900/check90/cleanup2 and metadata caps unchanged. purpose startup-diagnostic, installedfalse/installnull enforced on terminals.",
    ],
    "runtime_evidence_reviewed_without_rerun": {"Linux_ARM64": "46PASS/0skip", "Windows": "3PASS/43POSIXskip", "actual": actual, "statics": "isolated Ruff E9,F names/syntax plus format0; no strict mypy claim"},
    "harness_epoch": {"old_unit_Windows": sha(older), "actual_missing_full": sha(newer), "full_byte_delta": "One host wrapper timeout expression: missing75->200 only for extra negative CLI controls; unit/Windows75/full1080 branches unchanged. Inner/product timeouts unchanged. Each run owns its snapshot. No current-final host harness unit execution claim."},
    "limits": ["Cache proof only; parent alone owns adoption/proposal/normal deploy", "No router execution, installation, readiness, help/model/account or cause proof", "Local samples and unavailable/partial data do not establish correction of router v1/v5 failures or authorize tuning/retry", "Old c9/RED evidence preserved at its own source/test/harness epoch"],
}
out = b / "v6-v2-peer-review-linux-mail-01a16039.json"
assert not out.exists()
out.write_bytes((json.dumps(review, indent=2, ensure_ascii=False) + "\n").encode())
print(out, sha(out), len(evidence))
