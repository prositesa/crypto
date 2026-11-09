import hashlib
import json
import re
import subprocess
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p5-native-paper-system-settings"
Q = Path(__file__).parent / "merge-c16-v1"
OURS = "6434a6e7c4bb7a6c594a11447ed780fda451e9a6"
THEIRS = "c16ff94e85dad44f578ac34f81017b009770f823"


def command(*args):
    return subprocess.run(args, cwd=W, check=True, capture_output=True).stdout


def version(ref, path):
    return command("git", "show", f"{ref}:{path}")


assert command("git", "rev-parse", "HEAD").decode().strip() == OURS
assert command("git", "rev-parse", "MERGE_HEAD").decode().strip() == THEIRS
assert (Q / "THREE_PARENTS.json").is_file()
p = W / "docs/HANDOFF.md"
text = p.read_text(encoding="utf-8")
conflicts = re.compile(r"<<<<<<< HEAD\n(.*?)=======\n(.*?)>>>>>>> " + THEIRS + r"\n", re.S)
count = 0


def resolve(match):
    global count
    count += 1
    ours, theirs = match.group(1), match.group(2)
    if ours.startswith("- E11:"):
        return ours.splitlines()[0] + "\n" + theirs
    if ours.startswith("E11 NATIVE PAPER SYSTEM SOURCE WIP:"):
        return ours + "\nUID c16 SOURCE HANDOVER DETAILS (historical supplier preparation, now E11 product ownership; UID NEW tests only):\n" + theirs
    assert ours.startswith("| P5 native PAPER SYSTEM setting producer |")
    assert theirs.startswith("| P5 native raw1m contract-price publication |")
    return ours + theirs


text = conflicts.sub(resolve, text)
assert count == 3, count
assert not re.search(r"^(<<<<<<<|=======|>>>>>>>)", text, re.M)
text = text.replace(
    "NEXT ordinarymergeexactc16 preservingallconflictstages/ownEOF+newmodule, then actual",
    "Ordinary development mergec16 completed preservingallthreeparents/ownEOF+newmodule; incoming source identities qualified, no acceptance upgrade. NEXT actual",
)
text = text.replace(
    "NEXT ordinarymergec16/conflictpreservation thenactual",
    "Ordinaryc16 integrated/all3parents preserved. NEXT actual",
)
text = text.replace(
    "- E11 supplier734: مصدر raw1m مؤهل للتطوير بمراجعة مغلقة وفحص171 ناجح؛ الحالات الثماني native لم تعمل بعد، ولا قبول لسعر تشغيلي مستنتج.",
    "- مورد السعر734 مؤهل للتطوير؛ Root يملك الإصلاح الحالي لاختبار القارئ غير الصادر بعد اجتيازGR1 والوصول إلى السعر الحقيقي. لا تعديل لمصدر السعر في فرعSYSTEM ولا قبول تشغيلي مستنتج من الدمج.",
)
oldprice = next(line for line in text.splitlines() if line.startswith("| P5 native raw1m contract-price publication |"))
text = text.replace(oldprice,
    "| P5 native raw1m contract-price publication | E11 source/SAME reviewer; Root current failed1/native | Supplier734 source same-review closed/development only, included ordinaryc16. Current Root genuine GR1/forming+closed+history path reached unissued-reader missing-origin refusal; Root owns narrow price fix/newnegative, no SYSTEM edits to this file. Old8ALLUNRUN wording historical supplier checkpoint; actual failed1/remaining7/native/fullacceptance unresolved. |", 1)
p.write_text(text, encoding="utf-8", newline="\n")

# No source conflict resolution: incoming modules are exact supplier bytes.
proof = {"grade": "ORDINARY_DEVELOPMENT_UNION_SOURCE_QUALIFIED_NO_NATIVE_UPGRADE",
         "parents": [OURS, THEIRS], "three_parents_archive": str(Q / "THREE_PARENTS.json"),
         "incoming_exact": {}, "own_exact": {}, "native": 0}
incoming = command("git", "diff", "--name-only", "0f4bf8edc6a152f63126503cc9c3c6f4c97f7763", THEIRS).decode().splitlines()
for path in incoming:
    if path in {"AGENTS.md", "docs/HANDOFF.md"}:
        continue
    actual = (W / path).read_bytes()
    assert actual == version(THEIRS, path), path
    proof["incoming_exact"][path] = hashlib.sha256(actual).hexdigest()
for path in ["src/trader_domain/exec_plan.py", "src/trader_domain/risk_evaluate.py",
             "src/trader/execution/settings_writes.py", "src/trader/sys/service/paper_settings.py",
             "tests/unit/service/test_native_paper_system_settings.py"]:
    actual = (W / path).read_bytes()
    assert actual == version(OURS, path), path
    proof["own_exact"][path] = hashlib.sha256(actual).hexdigest()
agents = (W / "AGENTS.md").read_text(encoding="utf-8")
assert "Native PAPER settings preparation binds" in agents
assert "field-held source declaration" in agents
command("git", "add", "docs/HANDOFF.md", "AGENTS.md")
command("git", "diff", "--check")
command("git", "commit", "-m", "Merge frozen primary economic supplier into native SYSTEM setting work")
head = command("git", "rev-parse", "HEAD").decode().strip()
command("git", "push", "origin", "codex/p5-native-paper-system-settings")
proof["head"] = head
output = (json.dumps(proof, indent=2) + "\n").encode("utf-8")
(Q / "ORDINARY_UNION_PROOF.json").write_bytes(output)
print(json.dumps({"head": head, "incoming_exact": len(proof["incoming_exact"]),
                  "own_exact": len(proof["own_exact"]), "proof_sha256": hashlib.sha256(output).hexdigest()}, indent=2))
