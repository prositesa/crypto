from pathlib import Path
import json
import runpy
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/p5-native-order-machine"
Q = ROOT / ".cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2"
source = "20fae264acf74ff00e8753855fb254310f04258f"
def git(*args):
    return subprocess.check_output(["git", *args], cwd=WORK, encoding="utf-8").strip()
assert git("rev-parse", "HEAD") == source and not git("status", "--porcelain")
main = git("rev-parse", "origin/main")
ready = json.loads((Q / "SOURCE_READY.json").read_text(encoding="utf-8"))
claim = {
    "owner": "Root01a187fc successor to stopped E11 / win-naji",
    "branch": "codex/p5-native-order-machine", "source_before": source,
    "current_main": main, "status": "ACTIVE_SOURCE_INPUT_QUALIFICATION_BEFORE_NATIVE_NOT_CLAUDE_TRAIN",
    "original_source_lease": list(ready["lease24"]),
    "rules": "Preserve frozen V2 and all evidence. Ordinary current-main dependency merge on this unfinished active source branch only; this is not a whole-gate integration train or MAIN merge. Claude owns those later trains. Do not change feature paths concurrently with another author. Save conflict stages; resolve HANDOFF only unless an exact extra conflict extension is separately claimed. Preserve all24 code/test pins and qualify changed package/grant/doc/config inputs before native adoption.",
    "next": "Inspect merge-tree; merge only if source is conflict-free. Record dependency input changes and unchanged Core producer pins. Run affected architecture and first V2 ordinary controls. Separately freeze/review the fixed Root peer driver before native5.",
}
(Q / "ROOT_CURRENT_INPUT_QUALIFICATION_CLAIM.json").write_text(json.dumps(claim, indent=2) + "\n", encoding="utf-8")
text = (
    "Root resumes this same active branch after E11 froze and stopped20fae264a. "
    "Integrated production review e5ccc84b and Root peer source review are closed. "
    "Before any V2 native adoption, Root claims ordinary current-main dependency/input qualification. "
    "This is active source preparation, not Claude's later integration train or a MAIN merge. "
    "All24 V2 source/test pins must remain exact; only HANDOFF conflict resolution is released without an additional claim. "
    "Next: inspect current-main merge-tree, preserve stages, merge if source-conflict-free, record changed package/grant inputs and run affected architecture plus first V2 controls. "
    "The five-case Root peer still needs its reviewed closed driver. No new V2 native results exist yet. "
    "Evidence: source-ready-v2/ROOT_CURRENT_INPUT_QUALIFICATION_CLAIM.json under the canonical order-machine cache."
)
helper = runpy.run_path(str(ROOT / ".cache/continuation-20261024/record_terminal_20261105.py"), run_name="helper")
head = helper["update"](
    WORK, source, "docs: claim same E2 current-input qualification after frozen review",
    [
        ("- **P5 native E2 persisted order machine CURRENT", "- **P5 native E2 persisted order machine CURRENT (Root01a187fc successor / E11 stopped / win-naji; PR134 DRAFT):** " + text),
        ("| P5 native E2 persisted order machine |", "| P5 native E2 persisted order machine | Root01a187fc successor / win-naji; PR134 DRAFT | V2 source frozen and reviewed. Current-main input qualification now claimed before native adoption; no whole-gate train or merge ACK. See current Now. |"),
    ],
    "- ROOT إصلاح حفظ الأوامر محفوظ ومراجع. كوديكس يجمع له تغييرات main الحالية ويتحقق من الاعتماديات قبل أول فحص للنسخة الجديدة؛ دمج الدفعات النهائية يبقى عند كلاودي بعد إصلاح قاعدة البيانات.",
    cleanup_root_summaries=True,
)
(Q / "ROOT_CURRENT_INPUT_CLAIM_COMMIT.json").write_text(json.dumps({"head": head, "main": main}, indent=2) + "\n", encoding="utf-8")
done = subprocess.run(["git", "merge-tree", "--write-tree", "--name-only", head, main],
    cwd=WORK, capture_output=True, encoding="utf-8")
(Q / "CURRENT_MAIN_MERGE_TREE.json").write_text(json.dumps({
    "head": head, "main": main, "exit": done.returncode, "stdout": done.stdout, "stderr": done.stderr,
}, indent=2) + "\n", encoding="utf-8")
print(done.stdout, flush=True)
assert done.returncode in (0, 1)
