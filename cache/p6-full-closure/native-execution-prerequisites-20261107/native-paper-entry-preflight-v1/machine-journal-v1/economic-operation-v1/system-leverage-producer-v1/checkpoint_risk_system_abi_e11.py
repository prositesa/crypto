import ast
import hashlib
import json
import os
import subprocess
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p5-native-paper-system-settings"
Q = Path(__file__).parent
BASE = "34a1c162cb94215496edb2d7ab85cde328bef5ba"
REL = "src/trader/risk/native_paper.py"


def run(args, env=None):
    return subprocess.run(args, cwd=W, env=env, capture_output=True, check=True).stdout


def methods(raw):
    tree = ast.parse(raw.decode("utf-8"))
    lines = raw.decode("utf-8").splitlines(keepends=True)
    values = {}

    def walk(nodes, path=""):
        for node in nodes:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = path + node.name
                if not isinstance(node, ast.ClassDef):
                    values[name] = (ast.dump(node, include_attributes=False),
                                    "".join(lines[node.lineno - 1:node.end_lineno]))
                walk(node.body, name + ".")
    walk(tree.body)
    return values


old = run(["git", "show", f"{BASE}:{REL}"])
current = (W / REL).read_bytes()
before, after = methods(old), methods(current)
changed = [name for name in before if before[name] != after[name]]
declared = {
    "NativePaperBackend.verify_physical", "NativePaperWork.__init__", "NativePaperWork._issued",
    "NativePaperWork.check", "NativePaperRiskRepository._account_journal_physical",
    "NativePaperRiskRepository._retire_journal_physical", "NativePaperRiskRepository._retire_accounted_work",
}
assert set(changed) <= declared, set(changed) - declared
proof = {"status": "CONCRETE_RISK_SYSTEM_ABI_SOURCE_WIP_NOT_READY", "base": BASE,
         "source_sha256": hashlib.sha256(current).hexdigest(), "declared_changed_old": changed,
         "unchanged_old_functions": len(before) - len(changed),
         "new_functions": sorted(set(after) - set(before)), "statics": [],
         "open": ["H5/rawrole counterfeit HOST donor1 remedy", "Actualactor capture/current/finish callbacks",
                  "coordinator.prepare/settings READ +Source operation", "actualSystem observer/commit integration",
                  "genuineSystem FULL/OUTCOME/positive/focusednative/currentPG/review/finaltrain"], "native": 0}
env = dict(os.environ, MYPYPATH=str(W / "src"))
for label, argv in [
    ("ruff_check", [str(R / ".venv/Scripts/ruff.exe"), "check", REL]),
    ("ruff_format", [str(R / ".venv/Scripts/ruff.exe"), "format", "--check", REL]),
    ("mypy", [str(R / ".venv/Scripts/mypy.exe"), REL, "--follow-imports=silent"]),
]:
    out = run(argv, env)
    log = Q / f"RISK_ABI_{label}.log"
    log.write_bytes(out)
    proof["statics"].append({"argv": argv, "exit": 0, "log": str(log),
                             "sha256": hashlib.sha256(out).hexdigest()})
p = W / "docs/HANDOFF.md"
text = p.read_text(encoding="utf-8")
line = next(l for l in text.splitlines() if l.startswith("E11 NATIVE PAPER SYSTEM SOURCE WIP:"))
new = (
    "E11 NATIVE PAPER SYSTEM SOURCE WIP: /root/e11_takeover / Root01a187fc / win-naji; clean34a currentDATA/Plans checkpoint preserved. "
    "Actual Risk ABI now authored: NativePaperWorkKind.SYSTEM/capture.system, distinct input/phase/noOrder calculation, "
    "SystemCommitReceipt/check/getters/issue/account/retire; original physical machine installer reused with exact distinct receipt/seal guard, "
    "no copied reducer/financial math/oldPRIMARY behavior changes. Current standalone Ruff/format/mypy1GREEN; downstream/actualSYSTEMnative UNRUN, no-ready. "
    "UID explicitlyowns2Storefiles+NEWsystem_journal wholefile from34a (E11 untouched), currentStore86f first3phases/decode/OUTCOME work incoming later ordinarymerge. "
    "H5 defining getter+rawrole counterfeit HOSTdonor1 detectedbyUID: preserved H5_ROLE_HOST_SELF_AUDIT; all3analogous EOF completions/coordinator require closed issued original remedy, honestSOURCE_UNREADY. "
    "NEXT sendactualRiskexports toUID immediately, fix definingcapsules whilecoordinator/actor/Source actualcapture/commit/READ/outcome integration continues; actualP4/latestonly,no inventedH1/ACK. "
    "ONE-FINAL-TRAIN-20261109 read: focused checks/pregate only untilALLready; no intermediatewholegate/no READY FOR FINAL TRAIN claim. "
    "Q RISK_SYSTEM_ABI_SOURCE_WIP_PROOF.json/SYSTEM_LEDGER_ABI_E11.json."
)
text = text.replace(line, new, 1)
row = next(l for l in text.splitlines() if l.startswith("| P5 native PAPER SYSTEM setting producer |"))
text = text.replace(row,
    "| P5 native PAPER SYSTEM setting producer | E11 Runtime/coordinator/actor/Source/Risk/Plans; UID2Store+NEWledger test; Rootreview/native | ActualSystem RiskABI/source WIP (types/work/physicalreceipt/account), ownstatic1GREEN; noSystempositive. PriorcurrentDATAread/Plans old70+22 funcs exact/new10UNRUN retained. UID ledger parallel (2Store untouched34a). H5/rawrole HOSTdonor1 OPEN, all3EOFclosures fixnext. Actualcoordinator/READ/actor/FULL/outcome/default remainOPEN; onlyfocusedchecks/pregate thenONEfinaltrain, noReady. |", 1)
summary = next(l for l in text.splitlines() if l.startswith("- E11:"))
text = text.replace(summary,
    "- E11 وUID تقاسما التنفيذ: أنواع العمل وإيصال الحفظ والحساب الفعلي مكتوبة فيRisk، وUID يبني الحفظ وسجل النتيجة فيStore. بقي ربط المنسق والممثل والمصدر واختبار المسار الحقيقي؛ عيب تعريفH5 مكتشف ومفتوح للإصلاح قبل القبول، ولا دفعة جاهزة للنشر بعد.", 1)
p.write_text(text, encoding="utf-8", newline="\n")
agents = W / "AGENTS.md"
lesson = ("\nA matching getter plus a caller-replaced role tuple is not a defining origin.\n"
          "Authenticate the actual issued defining completion before reading its fields\n"
          "or executing its getter, including a replacement before first consumer import.\n"
          "Preserve the measured counterfeit and keep source unready until donor-zero\n"
          "and genuine restoration qualify; typed JSON alone never proves a FULL.\n")
agents.write_text(agents.read_text(encoding="utf-8") + lesson, encoding="utf-8", newline="\n")
run(["git", "add", REL, "docs/HANDOFF.md", "AGENTS.md"])
run(["git", "commit", "-m", "WIP publish concrete native PAPER SYSTEM risk ABI"])
head = run(["git", "rev-parse", "HEAD"]).decode().strip()
run(["git", "push", "origin", "codex/p5-native-paper-system-settings"])
proof["head"] = head
out = (json.dumps(proof, indent=2) + "\n").encode("utf-8")
(Q / "RISK_SYSTEM_ABI_SOURCE_WIP_PROOF.json").write_bytes(out)
assert not run(["git", "status", "--porcelain"])
print(json.dumps({"head": head, "proof_sha256": hashlib.sha256(out).hexdigest(),
                  "declared_changed_old": changed, "unchanged_old_functions": proof["unchanged_old_functions"]}, indent=2))
