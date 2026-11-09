import hashlib
import json
import subprocess
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p5-native-paper-system-settings"
Q = Path(__file__).parent
BASE = "0f4bf8edc6a152f63126503cc9c3c6f4c97f7763"


def run(*args):
    return subprocess.run(args, cwd=W, check=True, capture_output=True).stdout.decode("utf-8").strip()


assert run("git", "rev-parse", "HEAD") == BASE
assert not run("git", "status", "--porcelain")
p = W / "docs/HANDOFF.md"
text = p.read_text(encoding="utf-8")
assert "E11 NATIVE PAPER SYSTEM SOURCE CLAIM:" not in text
summary = "- E11 يبدأ منتجSYSTEM الحقيقي لاختيار رافعةPAPER قبل الدخول، على فرع معزول من المسودة الاقتصادية0f4. بدأ فقط الوحدة الجديدة وثلاثة مراجع تعريف أصلية؛ الملفات التسعة المشتركة تنتظر تسليمUID. لاحجزH1 مصطنع ولاACK أو رافعة مفروضة، والاختبارات الأصلية والبوابات باقية.\n"
text = text.replace("## ملخص للمستخدم (Arabic summary for the user)\n", "## ملخص للمستخدم (Arabic summary for the user)\n\n" + summary, 1)
now = (
    "E11 NATIVE PAPER SYSTEM SOURCE CLAIM: /root/e11_takeover / Root01a187fc / win-naji, "
    "Root explicit d21+b321 precision source release; claimed temporary codex/p5-native-paper-system-settings "
    "from immutable UID economic0f4bf8edc6a152f63126503cc9c3c6f4c97f7763. "
    "Canonical proposal Q system-leverage-producer-v1/SYSTEM_LEVERAGE_PRODUCER_PROPOSAL_E11.json "
    "d21ee87b plus b321 and precision: actual original latest/prepared P4/provenance, NO preENTRYcommittedH1 assumption; "
    "actual setting-only SENT->OUTCOME from original leverageFULL/result/receipt +same-owner readback/auditFULL required now, no fakeOrder/ACK. "
    "ACTIVE LEASE NOW ONLY NEW paper_settings.py +twoNEWwhole service tests +EOF-only defining originals in "
    "trader_domain/exec_plan.py,risk_evaluate.py,execution/settings_writes.py; every old body/math/Engine/defaultbudget unchanged. "
    "Other9 source paths are CONDITIONAL until UID clean checkpoint/file handback; do not edit them yet. "
    "Original NativePlans current-H5 packet read seam remains an explicit narrow cofactor if authentic preENTRY source lacks it; "
    "no unconditional _prior/_reread requiring nonexistent commit. No actor/PRIMARYalias/Clock/policy grant or new pool. "
    "NEXT afterclaim commit/push/normal sync: implement finite defining originals +actual coordinator construction/ownership skeleton and genuine controls, "
    "then serialized shared source integration after UID handback. All source/native/review/default/phase acceptance OPEN, no authornative/Docker.\n"
)
text = text.replace("## Now (current entries only)\n", "## Now (current entries only)\n\n" + now, 1)
marker = "## Work board (claim before you start; one line per task; open tasks only)\n"
start = text.index(marker) + len(marker)
lines = text[start:].splitlines(keepends=True)
offset = start
for line in lines:
    offset += len(line)
    if line.startswith("|---") or line.startswith("| ---"):
        break
else:
    raise RuntimeError("actual work board separator missing")
row = "| P5 native PAPER SYSTEM setting producer | E11 /root/e11_takeover / win-naji; Root review/native; UID shared-source handback | SOURCE CLAIM from exact0f4 oncodex/p5-native-paper-system-settings. NOW only NEWcoordinator/twoNEWtests +3EOF defining exports; shared9 source CONDITIONAL UIDhandback. Actual latestP4 no invented committedH1; genuine settingTX1/TX2/O2/OUTCOME+leverageFULL/readback/audit required. No PRIMARYalias/fakeOrder/ACK/fixedlever/policy/budget/Engine changes. Q economic-operation-v1/system-leverage-producer-v1 d21+b321+precision. NEXT finiteoriginals/coordinator then sharedsource afterlease; native/review/gates/default/phaseOPEN. |\n"
text = text[:offset] + row + text[offset:]
p.write_text(text, encoding="utf-8", newline="\n")
run("git", "add", "docs/HANDOFF.md")
run("git", "commit", "-m", "Claim genuine native PAPER system setting producer")
head = run("git", "rev-parse", "HEAD")
run("git", "push", "-u", "origin", "codex/p5-native-paper-system-settings")
proof = {"grade": "CLAIMED_BEFORE_SOURCE", "head": head, "base": BASE,
         "worktree": str(W), "owner": "/root/e11_takeover / win-naji",
         "active": "NEWmodule/twoNEWtests/threeEOFexports ONLY",
         "conditional": "shared9 until UID explicit clean file handback",
         "handoff_sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "native": 0}
(Q / "IMPLEMENTATION_CLAIM_E11.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof, indent=2))
