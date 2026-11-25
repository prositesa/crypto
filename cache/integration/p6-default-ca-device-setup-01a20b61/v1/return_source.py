"""Return the source after terminal ordinary controls and verified official archives."""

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
LABEL = "DIAG-P6-DEFAULT-DEVICE-6107-B-20261125"
packet = json.loads((A / "SOURCE_PACKET.json").read_bytes())
guard = json.loads((A / "ACTUAL_SOURCE_GUARD.json").read_bytes())
diag = json.loads((C / ".cache/integration/diagnostics" / LABEL / "ROOT-ARCHIVE-INSPECTION.json").read_bytes())
pg = json.loads((A / "ORIGINAL_PREGATE_ARCHIVE.json").read_bytes())
assert diag["head"] == CODE and diag["outcomes"] == {"passed": 6} and not diag["remaining_owned_containers"]
assert pg["head"] == CODE and pg["exit"] == 0
archives = []
for record in (diag, pg):
    path = Path(record["archive"])
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == record["archive_sha256"]
    with zipfile.ZipFile(path) as saved:
        assert saved.testzip() is None and len(saved.namelist()) == len(set(saved.namelist()))
        for name in saved.namelist():
            saved.read(name)
        archives.append({"path": str(path), "sha256": record["archive_sha256"], "unique_CRC_members": len(saved.namelist())})
git = lambda *args: subprocess.check_output(["git", "-C", str(R), *args])
assert git("rev-parse", "HEAD").decode().strip() == CODE and not git("status", "--porcelain")
entry = "- **P6 DEFAULTCA DEVICE SETUP EXPLICIT RETURN5, 2026-11-25 / p6_default_ca_failure_repair:** RETURN EXCLUSIVELY to RootP6 all five released paths in this clean docs-only successor of tested CODE6107d2b44b93f00ba6de5645ad563479ef91a545: default_ca_native_controls.py/c903e076, trade_portal_native_controls.py/70af1795, native_default_ca.py/dd2a66d3, linux_trade_portal_control.py/d0f27ecf fixture pin only, new test_default_ca_device_setup.py/5748e055. No child source writer or runtime remains. Pushedclaimca41 plus terminal normal sync575332 exit1LOCK_HELD preceded exact source adoption. Actual real-path AST/Ruff/format/normal strictMypy5 GREEN/sourceheld; original full bounded preGate vs88c13 GREEN0/Mypy5/fence0/selectB5+requiredA1, fullMypy3 files bytecopied, archiveb47dbf8be7bccbd3a83d440c400451ed081f84497450ffaf92983b9a3817e35e. ONE original Linux x86 DIAG6PASS/zeroother/step1.8s archive73dc39b3d6662f4aeec1b707d55c397b025df0ef2e65201b3e387940e72f475c; sourcecleanunchanged/ownedcontainers absent, attached source retained. New ordinary test validates original durable DeviceCustody lifecycle and can pass independently of fixture wiring; actual source-wiring proof separately establishes old0/new1 initializer before issuer/owner and retained Graph open, not a native causal kill. Same source5 pins/wholeoutsideGitmetadata/all old default ASTs except run_controls/Graphasserts held. Actual prior native child cause remains UNKNOWN; no native/SSH/census/retire/default/wholeB/A/phase/release acceptance, targettest/frozen664/run e694 stay HELD. SAME actual source review is delivered separately by Root, not synthesized here. Canonical .cache/integration/p6-default-ca-device-setup-01a20b61/v1 SOURCE_DELIVERY.json/ACTUAL_STATIC/ACTUAL_SOURCE_GUARD contain all evidence; Root may ordinary-adopt without waiting for another helper ACK.\n\n"
hf = R / "docs/HANDOFF.md"
hf.write_bytes(entry.encode() + hf.read_bytes())
result = "Actual follow-through (2026-11-25): code6107 real-path AST/Ruff/format/normal strictMypy5 passed; original full bounded preGate against88c13 passed0/Mypy5/fence0 with B5/A1 (b47dbf8b). One original Linux ordinary diagnostic passed6/zero other outcomes (73dc39b3), including fresh existing-open refusal, initialize once, restart/Graph retained-state semantics plus original unsafe/partial recovery refusals. This is lifecycle I/O evidence and source wiring, not a measured causal kill of the native TLS failure. Source5 pins remain exact and explicit custody returns to Root; held native target/run is untouched.\n\n"
for name in ("docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"):
    path = R / name
    path.write_bytes(path.read_bytes() + result.encode())
subprocess.run([sys.executable, "-I", str(C / "_wf/codex-01a20b61/checked_commit.py"), "--repo", str(R), "--expected-head", CODE,
                "--message", "docs: return native device setup with actual Linux lifecycle evidence", "--push", "HEAD:codex/p6-default-ca-device-setup-01a20b61",
                "docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"], check=True, capture_output=True)
head = git("rev-parse", "HEAD").decode().strip()
assert not git("status", "--porcelain")
assert set(git("diff", "--name-only", CODE, head).decode().splitlines()) == {"docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"}
assert git("ls-remote", "origin", "refs/heads/codex/p6-default-ca-device-setup-01a20b61").decode().split()[0] == head
for row in packet["rows"]:
    assert hashlib.sha256((R / row["path"]).read_bytes()).hexdigest() == row["after_sha256"]
delivery = {"status": "EXPLICIT_SOURCE5_RETURN_TO_ROOT_P6", "head": head, "code": CODE, "tree": git("rev-parse", "HEAD^{tree}").decode().strip(),
            "base": packet["source_base"], "branch": "codex/p6-default-ca-device-setup-01a20b61", "worktree": str(R),
            "source5": packet["rows"], "source_guard_sha256": hashlib.sha256((A / "ACTUAL_SOURCE_GUARD.json").read_bytes()).hexdigest(),
            "actual_static_sha256": hashlib.sha256((A / "ACTUAL_STATIC.json").read_bytes()).hexdigest(), "archives": archives,
            "Linux_DIAG_passed": 6, "native_causal_or_qualified_or_phase_acceptance": False, "native_target_held": True,
            "unchanged_source5_docs_only_successor": True, "writer": "RETURNED; no active source/runtime", "review": "SAME actual reviewer via Root; no fabricated result", "finish_sync": "separate original one-attempt record follows"}
raw = (json.dumps(delivery, indent=2) + "\n").encode()
(A / "SOURCE_DELIVERY.json").write_bytes(raw)
print(json.dumps({"head": head, "code": CODE, "tree": delivery["tree"], "delivery_sha256": hashlib.sha256(raw).hexdigest(), "archives": archives, "source_returned": 5}))
