"""Claim and adopt only the released five-path source packet."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).parent
R = C / ".claude/worktrees/p6-default-ca-device-setup-01a20b61"
B = "codex/p6-default-ca-device-setup-01a20b61"
BASE = "88c13a262897d2cba4c6f705a97110a28882fa45"
p = argparse.ArgumentParser()
p.add_argument("phase", choices=("claim", "adopt"))
args = p.parse_args()

def run(argv, cwd=C):
    return subprocess.run(argv, cwd=cwd, capture_output=True, check=True)

def git(*argv):
    return run(["git", "-C", str(R), *argv]).stdout

def write_json(name, value):
    (A / name).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")

packet = json.loads((A / "SOURCE_PACKET.json").read_bytes())
assert hashlib.sha256((A / "SOURCE_PACKET.json").read_bytes()).hexdigest() == "6b0313b7f069f238a520c6217f4e6d309c52cb34ac6cc73d1cea2256246e5694"
if args.phase == "claim":
    assert not R.exists()
    run(["git", "worktree", "add", "-b", B, str(R), BASE])
    assert not git("status", "--porcelain")
    row = "- **P6 DEFAULTCA DEVICE SETUP ACTUAL CLAIM, 2026-11-25 / Codex01a20b61 / session01a20b61-2815-7c51-a5d5-1665b95fbec3 / p6_default_ca_failure_repair / win-naji:** Under explicit Root release mainc33fbdbd5a35c5607f0a24b9e814e4841fac225d, claim exclusive WRITE on this NEW isolated branch from clean88c13 for exactly packet6b0313b7 five paths: tests/unit/service/default_ca_native_controls.py; tests/unit/service/trade_portal_native_controls.py; scripts/native_default_ca.py; scripts/linux_trade_portal_control.py fixture pin only; NEW tests/unit/service/test_default_ca_device_setup.py. Original IMAGE device initialization is bypassed by this custom finite Supervisor; source-proven missing setup is distinct from UNKNOWN prior child cause. One original actual1002 ServiceSpec initializer with incoming=None/no keypipe/CSR/FD7, original _fork_exec/OwnedChild/180s, then retained state opens for restart/Graph. No native/SSH/census/retire, Gate/IMAGE/Journal/HYG/Source17/product-device implementation or deadlines lease. Claim commit/push and ONE terminal normal sync attempt precede actual source; preserve LOCK_HELD without breaking another owner's sync. Actual real-path static5/original bounded preGate and SAME actual review follow; Linux ordinary DeviceCustody controls prove lifecycle, not native cause. Explicit clean source5 RETURN required. Canonical .cache/integration/p6-default-ca-device-setup-01a20b61/v1.\n\n"
    hf = R / "docs/HANDOFF.md"
    hf.write_bytes(row.encode() + hf.read_bytes())
    run([sys.executable, "-I", str(C / "_wf/codex-01a20b61/checked_commit.py"), "--repo", str(R), "--expected-head", BASE,
         "--message", "docs: claim native default device setup correction", "--push", "HEAD:" + B, "docs/HANDOFF.md"])
    head = git("rev-parse", "HEAD").decode().strip()
    write_json("ACTUAL_CLAIM.json", {"head": head, "branch": B, "source_base": BASE, "clean": not bool(git("status", "--porcelain"))})
    command = ["C:/Python314/python.exe", "-I", "scripts/sync_state.py", "sync"]
    with (A / "CLAIM-SYNC.stdout.txt").open("xb") as out, (A / "CLAIM-SYNC.stderr.txt").open("xb") as err:
        child = subprocess.Popen(command, cwd=C, stdout=out, stderr=err)
        code = child.wait()
    write_json("CLAIM-SYNC.json", {"terminal": True, "exit": code, "pid": child.pid, "command": command, "claim_head": head,
                                   "stdout": (A / "CLAIM-SYNC.stdout.txt").read_text(encoding="utf-8", errors="replace")[-4000:]})
    print(json.dumps({"claim": head, "sync_terminal": True, "sync_exit": code, "pid": child.pid}))
else:
    claim = json.loads((A / "ACTUAL_CLAIM.json").read_bytes())
    sync = json.loads((A / "CLAIM-SYNC.json").read_bytes())
    assert sync["terminal"] and sync["claim_head"] == claim["head"]
    assert git("rev-parse", "HEAD").decode().strip() == claim["head"] and not git("status", "--porcelain")
    for row in packet["rows"]:
        dest = R / row["path"]
        source = A / "source" / row["path"]
        assert hashlib.sha256(source.read_bytes()).hexdigest() == row["after_sha256"]
        if row["new"]:
            assert not dest.exists()
        else:
            assert hashlib.sha256(dest.read_bytes()).hexdigest() == row["before_sha256"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(source.read_bytes())
    row = "- **P6 DEFAULTCA DEVICE SETUP ACTUAL SOURCE, 2026-11-25 / p6_default_ca_failure_repair:** After pushed claim and terminal normal sync, adopt exact packet6b0313b7 five source paths. The finite custom Supervisor bypasses IMAGE device initialization; one native1002 ServiceSpec initializer now invokes original create_portal_devices/SystemClock once through incoming=None/_fork_exec/OwnedChild.join, before issuer/owner. No keypipe/CSR/FD7 reaches it. TLS restarts and later Graph open the retained original custody; no reset/fallback or native factory/profile waiver. Graph all assertions and whole inverse held; helper fixture pin70af1795 matches actual bytes. Every old default function/class except run_controls remains AST-exact, including _launch/OwnedChild/clocks/TLS/profiles; real deadlines/FD/seals/180s untouched. Source-proven setup correction is NOT proof of prior native child cause, which remains UNKNOWN; targettest/run e694 and frozen664 remain HELD. New ordinary Linux DeviceCustody lifecycle test and existing restart/partial-state controls do not simulate native UID or prove causal native acceptance; source wiring is checked separately before/after. Real-path static5, original full bounded preGate/SAME actual source review and Linux evidence are still pending. No runtime/SSH/native cleanup occurred. Evidence p6-default-ca-device-setup-01a20b61/v1.\n\n"
    hf = R / "docs/HANDOFF.md"
    hf.write_bytes(row.encode() + hf.read_bytes())
    lesson = "- Initialize existing-state consumers before native application startup (2026-11-25): the custom DefaultCA Supervisor directly bypasses IMAGE.run_services/_portal_device_inputs, while its real ASGI lifespan opens existing device custody. Root staging creates only an empty private /data/portal and Graph initialization was later, so source ordering cannot supply the required device files. Use one fixed native1002 ServiceSpec initializer with no incoming key/CSR/leaf FD and the original create_portal_devices/Clock plus _fork_exec/OwnedChild lifetime before the first owner; restart and Graph then open that retained custody. Never reset missing/partial state on restart or duplicate initialization; keep IMAGE/product guards and original deadlines. Ordinary actual-UID DeviceCustody lifecycle controls and explicit source-wiring proof are distinct from actual native cause/acceptance, which requires the original held-target path.\n\n"
    lessons = R / "docs/spec/lessons.md"
    raw = lessons.read_bytes()
    pos = raw.index(b"\n") + 1
    lessons.write_bytes(raw[:pos] + b"\n" + lesson.encode() + raw[pos:])
    ledger = R / "docs/spec/mistakes-ledger.md"
    raw = ledger.read_bytes()
    pos = raw.index(b"\n") + 1
    entry = "\n## 2026-11-25 - Supply original device initialization before existing-only Portal lifespan\n\n" + lesson.split(": ", 1)[1]
    ledger.write_bytes(raw[:pos] + entry.encode() + raw[pos:])
    write_json("ACTUAL_ADOPTION.json", {"claim_head": claim["head"], "terminal_sync": sync, "paths": packet["rows"], "tracked_edits": True,
                                          "runtime": False, "native_child_cause": "UNKNOWN", "source_setup_defect": "PROVEN_BY_CALL_ORDER"})
    print(json.dumps({"adopted": 5, "claim": claim["head"], "runtime": False}))
