import ast
import hashlib
import json
import os
import subprocess
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p5-native-paper-system-settings"
Q = Path(__file__).parent
BASE = "8bb6f61fea760dd7dd07339bcfde992112697b5b"
paths = ["src/trader/risk/engine.py", "src/trader/sys/service/paper_plans.py",
         "src/trader/sys/service/paper_settings.py", "tests/unit/service/test_native_paper_system_settings.py"]


def run(args, env=None):
    return subprocess.run(args, cwd=W, env=env, check=True, capture_output=True).stdout


def functions(data):
    text = data.decode("utf-8")
    lines = text.splitlines(keepends=True)
    result = {}

    def walk(nodes, parent=""):
        for node in nodes:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = parent + node.name
                if not isinstance(node, ast.ClassDef):
                    result[name] = (
                        ast.dump(node, include_attributes=False),
                        "".join(lines[node.lineno - 1:node.end_lineno]).encode("utf-8"),
                    )
                walk(node.body, name + ".")
    walk(ast.parse(text).body)
    return result


proof = {"grade": "SETTING_CURRENT_DATA_SOURCE_WIP_NO_SYSTEM_ACCEPTANCE", "base": BASE,
         "native": "10 NEW UNRUN", "inverse": {}, "source": {}, "statics": []}
for relative in paths[:2]:
    old = run(["git", "show", f"{BASE}:{relative}"])
    new = (W / relative).read_bytes()
    before, after = functions(old), functions(new)
    for name, value in before.items():
        assert name in after and after[name] == value, (relative, name)
    proof["inverse"][relative] = {"all_old_function_ast_and_bytes_exact": True,
                                  "old_functions": len(before),
                                  "new_functions": sorted(set(after) - set(before))}
for relative in paths:
    proof["source"][relative] = hashlib.sha256((W / relative).read_bytes()).hexdigest()
env = dict(os.environ, MYPYPATH=str(W / "src"))
ruff = str(R / ".venv/Scripts/ruff.exe")
for label, command in [
    ("ruff_check", [ruff, "check", *paths]),
    ("ruff_format", [ruff, "format", "--check", *paths]),
    ("mypy", [str(R / ".venv/Scripts/mypy.exe"), *paths, "--follow-imports=silent"]),
]:
    output = run(command, env)
    log = Q / f"SETTING_INPUTS_{label}.log"
    log.write_bytes(output)
    proof["statics"].append({"command": command, "exit": 0, "log": str(log),
                             "sha256": hashlib.sha256(output).hexdigest()})

p = W / "docs/HANDOFF.md"
text = p.read_text(encoding="utf-8")
current = next(l for l in text.splitlines() if l.startswith("E11 NATIVE PAPER SYSTEM SOURCE WIP:"))
updated = (
    "E11 NATIVE PAPER SYSTEM SOURCE WIP: /root/e11_takeover / Root01a187fc / win-naji; "
    "ordinary UIDc16 union8bb preserved14incoming/5ownexact, all3docparents archived. "
    "Actual newRiskEngine.read_paper_setting_inputs returns detached current original inputs/limits at unchanged stamp/root/source/Task/Clock/originalregistered horizon, "
    "no evaluate/commit/H1/approval; actual NativePlans.setting_inputs binds original _held latest P4 and ACTIVE/config/profile with strict post-await root/parent/deadline checks. "
    "EveryoldRiskEngine/NativePlans function AST+bytes exact; currentRuff/format/mypy4GREEN. New6defining controls +actual DATAread1 +actualalias/code/property3=10UNRUN; "
    "UID UnknownOperating fixtureexplicitDATAonly, no genuineP4/setting/economiccredit. Existing RiskEngine capture tuple returns configuredOwner not CoreLoad; exactoriginalstorage/config association reused, no fieldguess authority. "
    "Runtime/coordinator/actor/Source/nativeRisk integration remains E11-owned; Storepaper/paper_risk bodies are STILLbyteexactc16 and may be released to UID after this cleanfreeze for parallel ledger. "
    "NEXT actual SETTING readcontext/coordinator +SYSTEM noOrder TX1/TX2/O2/realOUTCOME/leverageFULL/readback/audit. prepare/send/physicalSYSTEM/genuinepositive/currentPG/fullgoals OPEN; no authornative. "
    "Q system-leverage-producer-v1/SETTING_INPUTS_SOURCE_WIP_PROOF.json."
)
text = text.replace(current, updated, 1)
row = next(l for l in text.splitlines() if l.startswith("| P5 native PAPER SYSTEM setting producer |"))
text = text.replace(row,
    "| P5 native PAPER SYSTEM setting producer | E11 /root/e11_takeover / win-naji; Root review/native; UID pending parallel ledger only | Source current-H5 DATAread +actual latestP4 NativePlans method authored, oldallfunctions bytes/ASTexact, Ruff/format/mypy4GREEN. Actual new10UNRUN/noP4 orSYSTEMpositive. c16 ordinaryunion8bb preserved; 2Storefiles untouchedc16 candidatehandoff. NEXT coordinator/settingsREAD/actor/Source integration +realSYSTEM FULL/outcome/readback/audit, no H1/alias/fakeACK/default waiver. Q SETTING_INPUTS_SOURCE_WIP_PROOF. |", 1)
summary = next(l for l in text.splitlines() if l.startswith("- E11:"))
text = text.replace(summary,
    "- E11: قراءة H5 الحالية وربطها بموافقةP4 الأصلية مكتوبان، والفحوصات الساكنة ناجحة مع بقاء كل الدوال القديمة كماهي. الاختبارات العشرة الجديدة لم تعمل بعد؛ التالي سياق قراءة الإعدادات وسجلSYSTEM والحفظ والنتيجة الحقيقية. لا قبول للدخول أو التشغيل الكامل مستنتج من هذا التقدم.", 1)
p.write_text(text, encoding="utf-8", newline="\n")
agents = W / "AGENTS.md"
paragraph = ("\nA native capture's configured owner and its Core configuration-load field are distinct\n"
             "objects. Compare against the actual original return contract/retained storage,\n"
             "not a guessed facade identity. A detached settings-input read must check the\n"
             "original source, Task, Clock, root and captured horizon after its validation\n"
             "copies too; its DATA does not create a committed pre-ENTRY reservation.\n")
agents.write_text(agents.read_text(encoding="utf-8") + paragraph, encoding="utf-8", newline="\n")
run(["git", "add", *paths, "docs/HANDOFF.md", "AGENTS.md"])
run(["git", "commit", "-m", "WIP read current native PAPER setting inputs without entry reservation"])
head = run(["git", "rev-parse", "HEAD"]).decode().strip()
run(["git", "push", "origin", "codex/p5-native-paper-system-settings"])
proof["head"] = head
for relative in ["src/trader/store/repos/paper.py", "src/trader/store/repos/paper_risk.py"]:
    current_bytes = (W / relative).read_bytes()
    supplier = run(["git", "show", f"c16ff94e85dad44f578ac34f81017b009770f823:{relative}"])
    assert current_bytes == supplier
    proof["source"][relative] = hashlib.sha256(current_bytes).hexdigest()
output = (json.dumps(proof, indent=2) + "\n").encode("utf-8")
(Q / "SETTING_INPUTS_SOURCE_WIP_PROOF.json").write_bytes(output)
assert not run(["git", "status", "--porcelain"])
print(json.dumps({"head": head, "proof_sha256": hashlib.sha256(output).hexdigest(),
                  "inverse": proof["inverse"], "store_files_unchanged": True, "native": 0}, indent=2))
