"""Publish final source RETURN after the original required A1 completes."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).parent
R = C / ".claude/worktrees/p6-default-ca-device-setup-01a20b61"
CODE = "6107d2b44b93f00ba6de5645ad563479ef91a545"
TESTED = "9c518ad47b6450bfe63f4a8f226721d839126caf"
LABEL = "QUAL-P6-DEFAULT-DEVICE-9C51-A-20261125"
packet = json.loads((A / "SOURCE_PACKET.json").read_bytes())
qresult = json.loads((C / ".cache/integration/qualifications" / LABEL / "result.json").read_bytes())
assert qresult["status"] == "GREEN" and qresult["exit"] == 0 and qresult["identity"] == "PROVEN_CLEAN_AND_UNCHANGED" and qresult["worktree_removed"]
assert qresult["head"] == TESTED and qresult["base"] == packet["source_base"] and qresult["leg"] == "A"
assert qresult["required"] == ["tests/unit/service/test_default_ca_device_setup.py"]
receipt = json.loads(Path(qresult["receipt"]).read_bytes())
assert receipt["state"] == "TERMINAL" and receipt["exit"] == 0 and receipt["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
review_path = A / "independent-source-review.json"
review_raw = review_path.read_bytes()
assert hashlib.sha256(review_raw).hexdigest() == "41584d4a3cb944370315a9b5bcb824a72a95f1caa8375eeefd98cb6768b8356b"
review = json.loads(review_raw)
assert review["actual"]["head"] == CODE and not review["findings"]
archives = []
for archive_path, expected in [(qresult["archive"], qresult["archive_sha256"]),
                               (str(C / ".cache/integration/run-logs/DIAG-P6-DEFAULT-DEVICE-6107-B-20261125.zip"), "73dc39b3d6662f4aeec1b707d55c397b025df0ef2e65201b3e387940e72f475c"),
                               (str(C / ".cache/integration/run-logs/PG-P6-DEFAULT-DEVICE-6107-20261125.zip"), "b47dbf8be7bccbd3a83d440c400451ed081f84497450ffaf92983b9a3817e35e")]:
    path = Path(archive_path)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == expected
    with zipfile.ZipFile(path) as saved:
        assert saved.testzip() is None and len(saved.namelist()) == len(set(saved.namelist()))
        for name in saved.namelist():
            saved.read(name)
        if archive_path == qresult["archive"]:
            summaries = [name for name in saved.namelist() if name.startswith("linux-gate/") and name.endswith("summary.json")]
            assert len(summaries) == 1
            summary = json.loads(saved.read(summaries[0]))
            assert summary["head"] == TESTED and summary["verdict"] == "GREEN"
            report = summary["steps"]["pytest-A"]["report"]
            assert report["outcomes"] == {"passed": 1}
            seconds = summary["steps"]["pytest-A"]["seconds"]
        archives.append({"path": str(path), "sha256": expected, "unique_CRC_members": len(saved.namelist())})
assert not Path(qresult["frozen"]).exists()
containers = subprocess.check_output(["docker", "ps", "-a", "--filter", "label=trader.linux-gate.label=" + LABEL, "--format", "{{.ID}}"]).decode().splitlines()
assert not containers
git = lambda *args: subprocess.check_output(["git", "-C", str(R), *args])
assert git("rev-parse", "HEAD").decode().strip() == TESTED and not git("status", "--porcelain")
assert set(git("diff", "--name-only", CODE, TESTED).decode().splitlines()) == {"docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"}
for row in packet["rows"]:
    assert hashlib.sha256((R / row["path"]).read_bytes()).hexdigest() == row["after_sha256"]
note = f"- **P6 DEFAULTCA DEVICE SETUP FINAL EXPLICIT RETURN5, 2026-11-25 / p6_default_ca_failure_repair:** RETURN EXCLUSIVELY to RootP6 all five released paths; no helper source/runtime writer remains. Actual CODE6107d2b44b93f00ba6de5645ad563479ef91a545 is byte-held through docs-only tested9c518ad4 and this return. Same sole review41584d4a ACTUAL_6107_DEFAULT_CA_DEVICE_SETUP_SCOPED_SOURCE_CLOSED0/findings[] binds exact5. Actual real-path AST/Ruff/format/normal strictMypy5 GREEN, original full bounded PG0/Mypy5/fence0/B5A1 archivedb47dbf8b. Ordinary original x86 DIAG6PASS/zeroother/step1.8s archive73dc39b3 remains nonqualifying and proves DeviceCustody lifecycle, not native causal failure. ORIGINAL required A1 on clean detached9c51/base88c13, no manual selectors, fullPG0 then1PASS/zeroother/step{seconds}s; archive{qresult['archive_sha256']}, receiptTERMINAL/PROVEN_CLEAN_AND_UNCHANGED, official frozen+ownedcontainers removed. No whole qualifyingB5 or knownREDarchitecture replay, no old130 replay, native/Root/default/phase acceptance. Actual source wiring proves once-only keyless portal1002 setup before issuer/owner and Graph existing-open; old child cause remains UNKNOWN and targettest/run e694/frozen664 HELD. All source5 pins and every outside5/docs3 Git byte/mode held. Source/helper scope explicitly returned, Root may ordinary-adopt immediately; finish-sync is deferred to Root's already-running202364 natural publication to avoid a duplicate writer. Canonical .cache/integration/p6-default-ca-device-setup-01a20b61/v1/SOURCE_DELIVERY.json holds exact heads/pins/sourceguard/fullstatic/review/archives and distinction between source-wiring, ordinary diagnostic and qualifyingA1 evidence.\n\n"
hf = R / "docs/HANDOFF.md"
hf.write_bytes(note.encode() + hf.read_bytes())
for name in ("docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"):
    path = R / name
    raw = path.read_bytes()
    marker = b"Actual follow-through (2026-11-25): code6107"
    start = raw.index(marker)
    end = raw.index(b"\n\n", start)
    extension = f" Original required A1 then passed1/zeroother on docs-only9c51/base88c13 via the original full qualifier, sourceclean and owned freeze removed, archive{qresult['archive_sha256']}. SAME scoped source review41584d4a closed0/findings[]; source5 now explicitly RETURNED. No wholeB/native/phase or causal native credit follows.".encode()
    path.write_bytes(raw[:end] + extension + raw[end:])
subprocess.run([sys.executable, "-I", str(C / "_wf/codex-01a20b61/checked_commit.py"), "--repo", str(R), "--expected-head", TESTED,
                "--message", "docs: return reviewed device setup with original required A1", "--push", "HEAD:codex/p6-default-ca-device-setup-01a20b61",
                "docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"], check=True, capture_output=True)
head = git("rev-parse", "HEAD").decode().strip()
assert not git("status", "--porcelain")
assert set(git("diff", "--name-only", TESTED, head).decode().splitlines()) == {"docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"}
assert git("ls-remote", "origin", "refs/heads/codex/p6-default-ca-device-setup-01a20b61").decode().split()[0] == head
delivery = {"status": "EXPLICIT_SOURCE5_RETURN_TO_ROOT_P6", "head": head, "tree": git("rev-parse", "HEAD^{tree}").decode().strip(), "code": CODE, "tested_A_head": TESTED,
            "base": packet["source_base"], "branch": "codex/p6-default-ca-device-setup-01a20b61", "worktree": str(R), "source5": packet["rows"],
            "source_guard_sha256": hashlib.sha256((A / "ACTUAL_SOURCE_GUARD.json").read_bytes()).hexdigest(),
            "actual_static_sha256": hashlib.sha256((A / "ACTUAL_STATIC.json").read_bytes()).hexdigest(),
            "same_scoped_review_path": str(review_path), "same_scoped_review_sha256": hashlib.sha256(review_raw).hexdigest(),
            "archives": archives, "ordinary_DIAG_B": {"passed": 6, "seconds": 1.8, "qualifying": False},
            "original_required_A1": {"passed": 1, "seconds": seconds, "selected_paths": qresult["required"], "qualifier_label": LABEL, "receipt_state": receipt["state"], "identity": receipt["identity"], "owned_freeze_removed": True, "owned_containers": containers},
            "source_and_outside5docs3_held": True, "actual_prior_native_child_cause": "UNKNOWN", "native_target_test_and_original_failed_input_held": True,
            "native_or_whole_B_or_phase_acceptance": False, "source_custody": "RETURNED_EXCLUSIVELY_ROOT_P6; no active source/runtime writer", "finish_sync": "DEFERRED_TO_ALREADY_RUNNING_ROOT_202364_NO_DUPLICATE"}
raw = (json.dumps(delivery, indent=2) + "\n").encode()
(A / "SOURCE_DELIVERY.json").write_bytes(raw)
print(json.dumps({"head": head, "code": CODE, "tree": delivery["tree"], "delivery_sha256": hashlib.sha256(raw).hexdigest(), "archives": archives, "RETURN": 5}))
