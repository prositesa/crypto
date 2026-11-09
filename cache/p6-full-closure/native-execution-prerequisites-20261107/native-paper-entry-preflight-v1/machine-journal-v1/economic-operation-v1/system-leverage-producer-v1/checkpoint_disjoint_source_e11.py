import ast
import hashlib
import json
import os
import subprocess
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p5-native-paper-system-settings"
Q = Path(__file__).parent
BASE = "0f4bf8edc6a152f63126503cc9c3c6f4c97f7763"
paths = [
    "src/trader_domain/exec_plan.py", "src/trader_domain/risk_evaluate.py",
    "src/trader/execution/settings_writes.py", "src/trader/sys/service/paper_settings.py",
    "tests/unit/service/test_native_paper_system_settings.py",
]


def run(args, *, env=None):
    return subprocess.run(args, cwd=W, env=env, check=True, capture_output=True).stdout.decode("utf-8")


proof = {"grade": "DISJOINT_SOURCE_WIP_NOT_OPERATIONAL", "base": BASE,
         "conditional_shared9": "NO_EDITS_YET; UID now handed back c16 for next ordinary merge",
         "native": "NEW6_UNRUN; no factory/SYSTEM/default/phase acceptance", "files": {}, "statics": []}
for relative in paths:
    data = (W / relative).read_bytes()
    item = {"sha256": hashlib.sha256(data).hexdigest()}
    if relative in paths[:3]:
        old = subprocess.run(["git", "show", f"{BASE}:{relative}"], cwd=R, check=True, capture_output=True).stdout
        before, after = ast.parse(old.decode("utf-8")), ast.parse(data.decode("utf-8"))
        assert data.startswith(old), relative
        assert [ast.dump(n, include_attributes=False) for n in before.body] == [
            ast.dump(n, include_attributes=False) for n in after.body[:len(before.body)]
        ], relative
        item.update(old_prefix_byte_exact=True, old_top_level_nodes=len(before.body), old_ast_exact=True)
    proof["files"][relative] = item
env = dict(os.environ, MYPYPATH=str(W / "src"))
ruff = str(R / ".venv/Scripts/ruff.exe")
for label, command in [
    ("ruff_check", [ruff, "check", *paths]),
    ("ruff_format", [ruff, "format", "--check", *paths]),
    ("mypy", [str(R / ".venv/Scripts/mypy.exe"), *paths, "--follow-imports=silent"]),
]:
    output = run(command, env=env)
    log = Q / f"DISJOINT_{label}.log"
    log.write_text(output, encoding="utf-8")
    proof["statics"].append({"command": command, "exit": 0, "log": str(log),
                             "sha256": hashlib.sha256(log.read_bytes()).hexdigest()})

handoff = W / "docs/HANDOFF.md"
text = handoff.read_text(encoding="utf-8")
old = next(line for line in text.splitlines() if line.startswith("E11 NATIVE PAPER SYSTEM SOURCE CLAIM:"))
new = (
    "E11 NATIVE PAPER SYSTEM SOURCE WIP: /root/e11_takeover / Root01a187fc / win-naji; "
    "claimed a9dadb481 from UID0f4, actual disjoint4source +NEW6definition controls authored. "
    "3EOF completions retain everyoldbyte/AST; newpaper_settings joins original issued Plans/actor/Runtime metadata "
    "without send permission; defining class/method/property Code/globals before binding, weakregistry value doesnotrootowner. "
    "Ruff/format/mypy5 currentGREEN; initial preparation formatting/typing refusals retained WIP1/WIP2, no nativeRED or readyclaim. "
    "Actual settings read/ledger/FULL/outcome/coordinatorprepare notyetimplemented, new6UNRUN, no default/phase acceptance. "
    "UID now explicit sevenproducthandback clean c16ff94e85dad44f578ac34f81017b009770f823, Root conditional shared9 effective. "
    "NEXT ordinarymergeexactc16 preservingallconflictstages/ownEOF+newmodule, then actual Plans latestP4+H5 packet/read context "
    "SYSTEM noOrder TX1/TX2/O2/actualOUTCOME+leverageFULL/readback/audit; no committedH1 assumption/PRIMARYalias/fakeACK/budgetchange. "
    "SourceQ system-leverage-producer-v1/DISJOINT_SOURCE_WIP_PROOF.json; no authornative/Docker."
)
text = text.replace(old, new, 1)
oldrow = next(line for line in text.splitlines() if line.startswith("| P5 native PAPER SYSTEM setting producer |"))
newrow = "| P5 native PAPER SYSTEM setting producer | E11 /root/e11_takeover / win-naji; Root review/native; UID tests-only afterc16 | SOURCE WIP4+NEW6 controls; 3EOFoldbytes/ASTexact, constructor authenticactualPlans/actor/Runtime joins only, no SYSTEM permission. Current Ruff/format/mypy5GREEN; sixnativeUNRUN/functionalprepare+FULL/outcome OPEN. UIDc16 sharedsourcehandback explicit; Root shared9 effective. NEXT ordinarymergec16/conflictpreservation thenactual native setting read/TX1/TX2/O2/OUTCOME/leverage/readback/audit. No committedH1 assumption/PRIMARYalias/fakeOrder/ACK/budget waiver. Q DISJOINT_SOURCE_WIP_PROOF. |"
text = text.replace(oldrow, newrow, 1)
oldsummary = next(line for line in text.splitlines() if line.startswith("- E11 يبدأ منتجSYSTEM"))
text = text.replace(oldsummary, "- E11: كود الربط الأولي ومراجع التعريف الأصلية محفوظة، والفحوصات الساكنة ناجحة؛ لا يزال الحفظ والإرسال الفعليان قيد التنفيذ. UID سلّم الملفات المشتركة الآن، والتالي دمجها ثم بناء سجلSYSTEM وقراءة الإعدادات والنتيجة الحقيقية دون فرض رافعة أوACK.", 1)
handoff.write_text(text, encoding="utf-8", newline="\n")
agents = W / "AGENTS.md"
lesson = (
    "\nNative PAPER settings preparation binds the actual original latest/prepared P4\n"
    "answer/provenance supported by intake; it must not invent an already committed\n"
    "H1 reservation for a pre-ENTRY preview. Keep setting READ DATA separate from\n"
    "SYSTEM send custody. Only the actual original setting FULL/result/read-back\n"
    "and committed audit can close a SENT setting outcome; equality to a target\n"
    "or an operational metadata capsule is neither an ACK nor physical completion.\n"
)
current = agents.read_text(encoding="utf-8")
assert "Native PAPER settings preparation binds" not in current
agents.write_text(current + lesson, encoding="utf-8", newline="\n")
run(["git", "add", *paths, "docs/HANDOFF.md", "AGENTS.md"])
run(["git", "commit", "-m", "WIP bind native PAPER settings defining owners"])
head = run(["git", "rev-parse", "HEAD"]).strip()
proof["head"] = head
run(["git", "push", "origin", "codex/p5-native-paper-system-settings"])
(Q / "DISJOINT_SOURCE_WIP_PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"head": head, "proof_sha256": hashlib.sha256((Q / "DISJOINT_SOURCE_WIP_PROOF.json").read_bytes()).hexdigest(),
                  "old_node_counts": {p: i.get("old_top_level_nodes") for p, i in proof["files"].items()},
                  "statics": [c["exit"] for c in proof["statics"]], "native": 0}, indent=2))
