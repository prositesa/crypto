"""Record source/context progress with original archived boundaries intact."""
import hashlib
import json
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-phase-join-01a20b61"
A = C / ".cache/integration/p6-phase-join-01a20b61"
head = "c7c1ca418cb48260afd7052e2ec0f19489d58fee"
assert subprocess.check_output(["git", "-C", str(R), "rev-parse", "HEAD"]).decode().strip() == head
assert not subprocess.check_output(["git", "-C", str(R), "status", "--porcelain"])
stdout = (A / "union-static-c7c/stdout.txt").read_bytes()
text = stdout.decode("utf-8")
assert "PREGATE GREEN (static)" in text and "net_new=0 files_red=0 shim=0" in text
scope = lambda prefix: json.loads(next(line[len(prefix):] for line in text.splitlines() if line.startswith(prefix)))
B, leg_A = scope("PREGATE-AFFECTED "), scope("PREGATE-LEG-A ")
assert len(B) == 87 and len(leg_A) == 5
state = {"status": "CURRENT_SOURCE_STATIC_AND_COMPONENT_PROGRESS_NOT_PHASE_ACCEPTANCE",
         "head": head, "static_exit": 0, "base": "4c2399027f0b965601146b8a547e6bbeddbb40fd",
         "changed_files": 33, "python_files": 29, "fence_net_new": 0,
         "stdout_sha256": hashlib.sha256(stdout).hexdigest(), "selected_B": B, "required_A": leg_A,
         "cycle_29_archive": "473c2812c46004dd1e2e6adacd53ada6a51feb9e62fe2dc936347d1a58fbd2da",
         "boundary_56_archive": "7919543064d825767bc4ee7339d9b758714b8e110a53f539be217291b206e2a8",
         "old_4c_whole_B": "RED90_PASSED5455_SKIP1_a7d_UNCHANGED",
         "B6_actual_return": "e191dd12a31089c465ce56c54016e378a58c9b56 source returned, same review pending, no runtime",
         "HYG": "7oldfindings unchangedbycycle; owner/CACHE repair pending, no replay/waiver",
         "exit_registration": "11+common3 proposal4c75 CACHEonly; protectedkeys owner release pending",
         "full_B_A_native_default_PAPER_installed_IMAGE_train_release_deploy": "OPEN"}
raw = (json.dumps(state, indent=2, sort_keys=True) + "\n").encode()
destination = A / "CURRENT-C7C-PROGRESS.json"
assert not destination.exists()
destination.write_bytes(raw)
report = R / "docs/evidence/phase-6/report.md"
t = report.read_text(encoding="utf-8")
old = "Current source carrier is clean/pushed `8fc49877567ebf9f05362be66a931586be0b91ba`, branch `codex/p6-phase-join-01a20b61`. Three ordinary returned-component joins add exactly20 code/test paths to4c; every other product/test byte is held."
new = "Current source carrier is clean/pushed `c7c1ca418cb48260afd7052e2ec0f19489d58fee`, branch `codex/p6-phase-join-01a20b61`. It retains the exact20-path8fc repair union and ordinarily adds the reviewed10-path P5 dependency migration (including one byte-exact107-line rename); every unrelated product/test byte is held."
assert t.count(old) == 1
t = t.replace(old, new)
anchor = "| Current slice | Actual evidence | Remaining boundary |"
addition = """The current post-cycle combined pre-gate on exactc7c/base4c is static GREEN:33changedfiles/29Python/fence0, tool-selected B87/A5. It is not a qualifying runtime pass. Exact Root-context cycle controls are29PASS43.3s, archive473c2812c46004dd1e2e6adacd53ada6a51feb9e62fe2dc936347d1a58fbd2da (original complete import contracts,23metadata readers,4runtime-config controls and healthy actual configuration activation/read lifecycle). Additional changed-rule importer/H3 write-confinement mutations are56PASS78s on exactc7c, archive7919543064d825767bc4ee7339d9b758714b8e110a53f539be217291b206e2a8. All are DIAG only, source clean/unchanged and owned containers absent.

Actual B6 seven-path sourcee191 is returned from P7 after contextual Role22 adoption and an additional real partial-FD-acquisition repair; it awaits the SAME privileged/source-tool-input review and original affected Linux controls. It covers only the declared S01/S09 link, not full B6/vendor/account/phase acceptance. The concrete Phase6 exit-name registration proposal is11 existing effective rows plus unchanged common3, CACHE4c75 only pending protected-key owner release; no result/approval/default or LIVE19 change. Seven untouched HYG findings remain owner-bound; their CACHE repairs preserve real clock/Task/loan lifetimes rather than waive the guard.

"""
assert t.count(anchor) == 1
report.write_text(t.replace(anchor, addition + anchor), encoding="utf-8", newline="\n")
hf = R / "docs/HANDOFF.md"
row = "- **P6-CURRENT-C7C-STATIC0-ACTUAL29-AND56-20261125:** Exactc7c/CODE20+cycle10 reviewed source nowfullstatic0/33files29py/fence0/toolB87A5. Root-contextcycle29GREEN43.3s/473c2812 andadditionalchangedimport/H3guards56GREEN78s/79195430, originalarchives byteverified/sourceheld/noownedcontainers. CurrentprogressJSON" + hashlib.sha256(raw).hexdigest() + ". No wholeB/A/native/phasepass. P7actualB6e191ALL7RETURN afterFDfix/actualstatic7 awaits SAMEreview; HYG7 CACHE repairs andexit11+common3 registration4c75 ownerrelease remainexplicit. All old4c90RED/5455/1/a7d and other failures preserved.\n\n"
hf.write_bytes(row.encode() + hf.read_bytes())
print(json.dumps({"progress_sha256": hashlib.sha256(raw).hexdigest(), "docs_only": True, "B": len(B), "A": len(leg_A)}))
