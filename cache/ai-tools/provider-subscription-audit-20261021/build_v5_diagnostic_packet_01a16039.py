"""Package literal local raws/pins without importing or executing candidate code."""
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
out = root / "v5-diagnostic-candidate-packet-01a16039.json"
assert not out.exists()
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda name: json.loads((root / name).read_text(encoding="utf-8"))
pins = read("frozen-v5-diagnostic-pins.json")
candidate = root / "candidates-v5-diagnostic"
assert all(sha(candidate / name) == expected for name, expected in pins.items())
receipts = {}
for mode in ("linux-tests", "windows-tests", "missing", "full"):
    name = "installer-v5-diagnostic-" + mode + "-receipt.json"
    receipt = read(name)
    assert receipt["exit"] == 0 and receipt["candidate_pins"] == pins
    assert all(sha(root / raw) == expected for raw, expected in receipt["raw_sha256"].items())
    receipts[mode] = {"path": name, "sha256": sha(root / name), **receipt}
linux_text = (root / receipts["linux-tests"]["stderr"]).read_text()
windows_text = (root / receipts["windows-tests"]["stderr"]).read_text()
assert "Ran 76 tests" in linux_text and linux_text.rstrip().endswith("OK")
assert "skipped" not in linux_text
assert "Ran 76 tests" in windows_text and windows_text.rstrip().endswith("OK (skipped=36)")
cli = {}
for mode in ("missing", "full"):
    lines = (root / receipts[mode]["stdout"]).read_text().splitlines()
    rows = [json.loads(line) for line in lines if line.strip()]
    result = rows[-1]
    assert result["status"] == "passed" and result["real_CLI"] is True
    assert result["old_records_and_source_unchanged"] and result["duplicate_start_no_relaunch"]
    assert result["HOME_unchanged"] and result["source_or_identity_or_downloader_injection"] is False
    assert result["synthetic_historical_v1_fixture"]
    terminal = result["terminal"]
    assert terminal["source_sha256"] == pins["install_verified_dsh.py"]
    assert terminal["install_budget_seconds"] == 900 and terminal["verification_budget_seconds"] == 90
    canonical_size = len((json.dumps(terminal, sort_keys=True, allow_nan=False)+"\n").encode())
    assert canonical_size <= 32768
    item = {"status": terminal["status"], "job_id": terminal["job_id"], "terminal_canonical_bytes": canonical_size,
            "old_records_and_source_unchanged": True, "duplicate_start_no_relaunch": True,
            "HOME_unchanged": True, "source_or_identity_or_downloader_injection": False,
            "synthetic_historical_v1_fixture": True, "terminal_sha256": hashlib.sha256((json.dumps(terminal, sort_keys=True)+"\n").encode()).hexdigest()}
    if mode == "missing":
        assert terminal["status"] == "JOB_FAILED" and terminal["error"] == "FileNotFoundError" and terminal["phase"] == "wheel-acquire"
        assert terminal["install"] is None and terminal["verification"] is None
        item.update(error=terminal["error"], phase=terminal["phase"], prefix_and_launcher_absent=True)
    else:
        assert terminal["status"] == "JOB_SUCCEEDED"
        item["operations"] = {}
        for operation in ("install", "verification"):
            value = terminal[operation]
            probes = value["probe_diagnostics"]
            assert [p["check"] for p in probes] == ["version", "help"]
            assert [p["cap_seconds"] for p in probes] == [15, 20]
            assert all(p["status"] == "passed" and p["resources_before"]["available"] and p["resources_after"]["available"] for p in probes)
            assert value["account_files_read"] is False and value["model_calls"] == 0
            item["operations"][operation] = {"status": value["status"], "elapsed_seconds": value["elapsed_seconds"],
                "phases": value["phases"], "probes": [{k:p[k] for k in ("check", "cap_seconds", "effective_timeout_seconds", "elapsed_seconds", "status", "exit", "stdout_bytes", "stderr_bytes", "stdout_sha256", "stderr_sha256")} for p in probes]}
        item["host"] = terminal["verification"]["host"]
    cli[mode] = item
assert sha(root / "install_verified_dsh.py") == "fe6ef143bb4bc8df9f7eab175fa9b013b73e90b40caa0b6a2440bc0d5420bedf"
preservation = read("v5-diagnostic-ast-preservation-01a16039.json")
assert preservation["status"] == "PASS_AST_SCOPE_AND_ORIGINAL_ASSERTIONS_PRESERVED"
evidence_names = [
    "frozen-v5-diagnostic-pins.json", "v5-diagnostic-ast-preservation-01a16039.json",
    "v5-diagnostic-recovery-design-peer-01a16039.json", "v5-diagnostic-recovery-preconditions-verified-01a16039.json",
    "router-v1-terminal-identity-01a16039.json", "router-v4f-post-terminal-resources-01a16039.json",
    "run_v5_diagnostic_validation_01a16039.py", "offline_v5_diagnostic_real_job_cli_01a16039.py",
    "build_v5_diagnostic_proof_01a16039.py", "build_v5_diagnostic_packet_01a16039.py", "prepare_v5_diagnostic_01a16039.py",
]
packet = {
    "status": "CACHE_ONLY_CANDIDATE_LOCAL_PROOFS_PASS_PENDING_INDEPENDENT_REVIEW",
    "candidate": str(candidate.relative_to(root)), "candidate_pins": pins,
    "generic_actual_v4f_unchanged_sha256": sha(root / "install_verified_dsh.py"),
    "no_actual_adoption_arm_deploy_or_router_commands_by_builder": True,
    "scope": "One explicit diagnosis recovery trial for the exact already-FAILED v1; not a claimed cause, correction or router-readiness proof.",
    "exact_previous_pins": read("candidates-v5-diagnostic/previous-v1-records.json"),
    "changes": [
        "New v5 diagnostic worker/job/owner namespace; fixed runtime/wheel/prefix/member pins unchanged.",
        "Before new-job allocation and again inside install900 budget, require exact known v1 source and job/worker/result bytes, exact modes/current UID, no pending/foreign old contents, free old lock, no actual prefix/launcher. Preserve old records/source. No old PID signaling or retry.",
        "Existing v5 job returns historical status before recovery preconditions; exclusive mkdir and original source/worker/lock identity protocols stay in force. Busy old lock yields UNKNOWN before allocation.",
        "Version/help probes retain 15/20 seconds, original acceptance guards, 16KiB+overflow per stream, owned process-group cleanup and wait2. Fixed metadata distinguishes spawn/drain/wait/cleanup failure, including primary and cleanup error classes; captures counts/hash and reaped state without raw output/arguments/error text.",
        "Fixed local getrusage counters before/after each probe are best effort with explicit DeadlineExpired propagation. No env, account/profile, resource file or log-content inspection.",
        "Disable direct install/install-staged CLI bypass. No automatic retry/relaunch or oldjob takeover. Existing900/90/2/5/32KiB limits unchanged.",
    ],
    "test_preservation": {"original58_test_method_AST_exact": True, "original_assertions_AST_exact": preservation["original_assertion_calls_and_assert_statements_AST_exact"],
        "required_fixture_change": "ONE seed_previous_v1(self.home) call added to old AsyncJobTests.setUp; helper seeds exact PUBLIC observed records/source inside disposable local fixture. All other original whole-test AST exact after explicitly removing this call and new helper/classes.",
        "new_controls": preservation["new18_test_methods"]},
    "validation": {"linux_ARM64": "76 PASS / 0 skip", "windows": "40 PASS / 36 POSIX skip", "actual_CLI": cli, "receipts": receipts},
    "static_scope": "Candidate2 Ruff formatter applied. Isolated E9/F basic syntax/undefined checks passed; this is not a claim of the repository strict style/type gate for this stand-alone stdlib helper. An initial inherited project Ruff run reported760 findings, predominantly existing standalone untyped/unit-test style and project bans; it was not marked GREEN, and no repository lint rules changed.",
    "evidence_pins": {name: sha(root/name) for name in evidence_names},
    "provenance_and_limits": [
        "Historical v1 fixture is synthetic local seeding of exact independently hash-verified public router records. It does not itself establish live router authority; root's pure-read terminal identity receipt supplies that provenance.",
        "Local actual worker CLI was exact copied candidate with no source/identity/downloader injection, no accounts, networknone, readonly filesystem except fixed tmpfs, default HOME unchanged, immutable ARM64 image6be338.",
        "Injected runners/resource mocks/Popen wait mocks occur only in named diagnostic unit controls. They prove failure labeling/privacy and are not actual-router or successful-vendor evidence.",
        "All oldv4f/failedrouter artifacts and originalgenericv4f remain preserved. Independent full-source/harness/raw review is still required before any adoption/arm/deploy; root owns those steps.",
    ],
}
out.write_text(json.dumps(packet, indent=2)+"\n", encoding="utf-8")
print(json.dumps({"packet": str(out), "sha256": sha(out), "CLI": cli}, indent=2))
