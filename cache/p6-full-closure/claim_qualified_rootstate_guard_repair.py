from pathlib import Path
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure"
out = base / "installed-projection-v1/helper-generation-source-v1/root-state-native-driver-244/P6-ROOT-STATE-BASELINE-244"
bridge = out / "external-cleanup-causal-qualification.json"
assert hashlib.sha256(bridge.read_bytes()).hexdigest() == "d251c55b6bde4c76bdbb97de0a08d6a36cca4409c7f66964fe40e040c13a5e2f"
proof = json.loads(bridge.read_text(encoding="utf-8"))
assert proof["causal_baseline_proof_qualified"] and proof["verdict"] == "RED" and proof["native_replays"] == 0
assert proof["actual_root_controls"] == 4 and proof["native_desired_failures"] == ["brain", "brain-ssh"]
assert proof["native_denial_passes"] == ["vps", "core"]
raw_pin = proof["original_files_unchanged"][str(out / "raw.log")]
claim = {
    "owner": "ROOT01a187fc / p6_helper_runtime / win-naji",
    "claim_before_guard_edit": True, "source_lease": "Existing production3/newtest1 helper-generation barrier",
    "source_guard_preimage": "supervisor9e17 serve AST bb193c69 requires global CoreUID1001; IMAGE93155 actual brain state nativeRoot0",
    "actual_cause": "244/2018/ZIP5ef actualRoot0/defaultcaps/nativeDirs+controlSocket: desiredbrain+brainSSH HELD beforetick; vps/CoreRoot0 correctlyHELD; actualCoreheartbeat1001; owned/reaped4children and FD/source/fixture cleanup held.",
    "raw_sha256": raw_pin, "external_cleanup_bridge_sha256": hashlib.sha256(bridge.read_bytes()).hexdigest(),
    "original_wrapper": "UNQUAL/removedfalse unchanged; exact ownrm0+recognizedlowercaseabsence externally closes parser uncertainty only",
    "scope": "Only derive expected native state owner from exact existing IMAGE brain table: fixed Deploy-only SSH, optional complete brain-helper+attestd prefix then only unique fixed runner identities, no heartbeat/poll. Root0 for that closed graph incl exact SSH-only HELD fallback; CoreUID1001 for ordinary VPS/Core/portal. Reject malformed/partial/unknown role graph, wronguid/groups/descriptor shapes and callerflag/uid-only proof. Keep native SafeDirectory ownership/mode/ancestry/FD/path checks.",
    "exclusions": "No blanket Root state, allow_root bool, fakeUID/custody/mount bypass, Core/VPS relaxation, grants/publicprotocol/cap/budget/model/HUMAN change. Existing Root4 authored helpers/signatures/assertions remain exact.",
    "next": "Worker sourceguard repair+KERNEL_SHA refresh within source3; static and actual postrepairRoot4 + newbarrier controls and affected ordinary scopes; independent samebatch review and all later gates remain.",
}
(base / "installed-projection-v1/helper-generation-source-v1/rootstate-guard-repair-ownership.json").write_text(json.dumps(claim, indent=2) + "\n", encoding="utf-8", newline="\n")
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
for prefix in ("- **P6 integrated startup CURRENT CLAIM", "| P6 IMAGE helper generation readiness barrier |"):
    at = next(i for i, line in enumerate(lines) if line.startswith(prefix))
    lines[at] += (
        " IR16MAJOROPEN actualRoot244/2018/ZIP5ef native4=2desiredbrain/brainSSHFAIL+2VPS/CoreRootdenyPASS, "
        f"raw{raw_pin[:8]}; allactual0/defaultcaps/UID1001heartbeat/source/FD/reap/fixtureheld. "
        "Originalwrappere148cleanupUNQUAL/removedfalse retained(case-sensitiveNoSuchparser), own69d9rm0+"
        "exactlowercaseabsence externallyqualifiedd251/independentreviewerconfirmsCAUSALREDonly/no replay. "
        "RELEASErootstate-guard-repair-ownership insideexistingSOURCE3: exactfixedIMAGEbrain-rolegraph/SSH-only "
        "Root0state nativecustody; defaultCore/VPS1001 andRoot0negativeguards held/no callerflag/"
        "blanketRootUIDacceptance. Root4test3386helpers/asserts remainheld; no Rootpositive/P0/fullphaseacceptance."
    )
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[at] += " أثبت شاهدRoot رفض مجلد مشرف العقول بسبب اشتراط مالكCore؛ أُطلق إصلاح حارس محدد بعد تأهيل الدليل، مع بقاء رفض مجلدRoot لـCoreوالخادم."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): preserve native Root custody failure and release exact brain role repair"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
