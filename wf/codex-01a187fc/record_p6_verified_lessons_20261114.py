"""Update existing shared guidance and canonical current state; docs only."""
import hashlib
import json
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "shared-memory-update-v5"
E.mkdir(parents=True, exist_ok=False)
ag = R / "AGENTS.md"
hf = R / "docs/HANDOFF.md"
memory = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/feedback_errors-become-rules.md")
before_ag, before_hf, before_memory = ag.read_bytes(), hf.read_bytes(), memory.read_bytes()
now = datetime.now(UTC).isoformat()
lesson = "2026-11-14 portal import and declaring-property lessons: Keep package ownership plan literals when replacing __init__ documentation. Module import must not run a validation statement or a policy donor; qualify immutable fallback response bytes against the original declaring policy in the real owner constructor before fields/native effects, retain those original operands after drift, and preserve existing refusal/healthy controls. This records the HTTP72c repair after its original commit, not same-fix-commit credit; original NORMAL66 RED and the failed/new/affected8 receipt remain separate. A consumed property needs the original declaring descriptor, fget object and CodeType checked BEFORE getter execution; the same class or returned Clock identity cannot prove its producer. Clock repair source is currently under independent review; no runtime result is claimed by this rule."
ag_text = before_ag.decode("utf-8")
marker = "## 5. Before you stop (or when a usage limit is near)"
assert ag_text.count(marker) == 1 and lesson not in ag_text
nl_ag = "\r\n" if b"\r\n" in before_ag else "\n"
after_ag = ag_text.replace(marker, lesson + nl_ag + nl_ag + marker, 1).encode("utf-8")
mem_text = before_memory.decode("utf-8")
mem_nl = "\r\n" if b"\r\n" in before_memory else "\n"
mem_text, modified_count = re.subn(r"(?m)^  modified: [^\r\n]+", "  modified: " + now, mem_text)
assert modified_count == 1
memory_lesson = "### Phase6 import purity and property origins, 2026-11-14" + mem_nl + mem_nl + "The actual HTTP normal leg found a lost package-plan declaration and a bare import-time validation call. The repair retains exact immutable fallback response operands and qualifies them through the original declaring-source guards in real owner construction before fields/native effects; it does not hide the import-time call in an assignment. Actual failed2/new3/changed-input3 passed8 on72c; the old12608PASS2FAIL whole receipt stays RED. Repeating the three concretely affected prior passes is legitimate changed-input verification, not a fresh whole-gate pass." + mem_nl + mem_nl + "A same-class property can execute a substituted getter while returning the original Clock. Retain/check the original descriptor, fget and CodeType before the first binding/snapshot getter, and use zero-foreign-call pre/post-bind controls. This is a confirmed source-review lesson; current Clock repair,154 unrun controls and native reader8/rollback/default obligations stay in existing HANDOFF. No runtime/native approval comes from static or review evidence." + mem_nl
assert "### Phase6 import purity and property origins, 2026-11-14" not in mem_text
after_memory = (mem_text.rstrip("\r\n") + mem_nl + mem_nl + memory_lesson).encode("utf-8")
hf_text = before_hf.decode("utf-8")
lines = hf_text.splitlines(keepends=True)
nl_hf = "\r\n" if b"\r\n" in before_hf else "\n"
for i, line in enumerate(lines):
    if line.startswith("ANSWER ") and "PORTALHTTPRUNTIME ACTUAL2 REPAIR CLAIM;" in line:
        lines[i] = f"ANSWER {now} TO ROOT / CODEX-P5: PORTALHTTPRUNTIME ACTUAL2 REPAIRED BOUNDED8PASS; source72c0db43a02c157e10201f62feb9fcc9067ad3f0/Tf85c37b8/count2542, CP379a83/static3PASSd1a/independent sourceC0b9c retained. Original currentPG GREEN66e521/all2542exact, then actual8PASS/CLEAN17.1s ROOT98819bbeefa40616d7bc4525af2097db92e812f9cdf51582db76190b21e27259/raw977613d1/receipt3662c490/no failures-skips-deselect and actualownedlabelabsence saved. Exactly failed2+new3+three priorPASS concretelyaffected bynewconstructor/operands; no blanket12608 rerun. Original NORMAL66-A staysRED12608PASS2FAIL/CLEANf8c61256/BNEVERSTARTED. TerminalHF52fda10bf9f501d35b5f0f4b73ccf8fd48f53662 pushedverified/cleanreleasedtoRoot/source3HOLD. SBox nowclaim-only197upstreamintegration scope9/forecastHF-onlyconflict, no actualmerge/runtime yet. Root ownsHTTPtaskGitHF/maincoord. New AGENTS+existing sharedmemory lessons are post-fixfollowup, not falselysame-fixcommit; mirrorUNCONFIRMED. Native/default/cohort/SSE/assets/earlyconsumers/VERSION/requiredgates/finalphaseIR/verifiedmerges/release/deploy/full6 OPEN; realaccountsBLOCKEDP7P8/P5appIMAGE.3held/no paidLIVErouteract." + nl_hf
    elif line.startswith("| P6 actual browser HTTP pairing and private read |"):
        lines[i] = "| P6 actual browser HTTP pairing and private read | RootCodex01a1d35d-6f16 / source3HOLD +RootTaskGitHF / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | Repairedfailed/new/affected8 actualPASS/CLEAN98819b on72c0/all2542exact/currentPG66GREENe521; terminalHF52fda10b/cleanreleased. Old NORMAL66 RED12608P2F/f8 retained/BSTOP. NEXT qualified197dependencyintegration/actualnewinputscope, no automaticwholeGREEN/merge. Native/default/full6 OPEN. |" + nl_hf
    elif line.startswith("ANSWER ") and "PHASE6 FULL CLOSURE CURRENT OPEN;" in line:
        lines[i] = line.replace("195originalNORMAL66A terminalRED12608P2F/CLEAN/f8c61256/BSTOP, sameHTTP7 actual2repair claimed beforeedit", "195oldNORMAL66A remainsREDf8; actualfailed2-new3-affected3 PASS8/988 on72c0/currentPG66e521/BSTOP, qualified197dependencyintegration next")
    elif line.startswith("- أصلح مصدرHTTP إخفاقي المراجعة المعمارية"):
        lines[i] = "- نجحت حالاتHTTP الثماني المحددة بعد الإصلاح، وتشمل الإخفاقين والثلاث الجديدة والثلاث المتأثرة؛ الفحص الشامل القديم يبقى محفوظًا فاشلًا. يجري تحضير دمج هذا المدخل المصحح في فرع التعطيل قبل بقية فحوصه. إصلاح أصل ساعةVERSION محفوظ وفحصه الحالي جارٍ؛ الحالات١٥٤ غير منفذة والتأهيل الأصلي والقبول الكامل٦ باقية. دروس الخطأ محفوظة في القواعد والذاكرة المشتركة القائمة." + nl_hf
after_hf = "".join(lines).encode("utf-8")
assert after_hf != before_hf


def run(*args):
    return subprocess.run(args, cwd=R, check=True, capture_output=True, encoding="utf-8").stdout.strip()


assert run("git", "diff", "--cached", "--name-only") == ""
head = run("git", "rev-parse", "HEAD")
assert (ag.read_bytes(), hf.read_bytes(), memory.read_bytes()) == (before_ag, before_hf, before_memory)
assert run("git", "rev-parse", "HEAD") == head
(E / "BEFORE.md").write_bytes(before_memory)
ag.write_bytes(after_ag)
hf.write_bytes(after_hf)
memory.write_bytes(after_memory)
(E / "AFTER.md").write_bytes(after_memory)
(E / "RESULT.json").write_text(json.dumps({"at": now, "existing_memory_path": str(memory), "before_memory_sha256": hashlib.sha256(before_memory).hexdigest(), "after_memory_sha256": hashlib.sha256(after_memory).hexdigest(), "before_main": head, "tracked_scope": ["AGENTS.md", "docs/HANDOFF.md"], "source_changed": False, "mirror_credit": "UNCONFIRMED", "same_fix_commit_credit": False}, indent=2) + "\n", encoding="utf-8", newline="\n")
run("git", "diff", "--check", "--", "AGENTS.md", "docs/HANDOFF.md")
run("git", "add", "--", "AGENTS.md", "docs/HANDOFF.md")
assert set(run("git", "diff", "--cached", "--name-only").splitlines()) == {"AGENTS.md", "docs/HANDOFF.md"}
run("git", "commit", "-m", "docs: retain verified portal repair lessons and current Phase 6 evidence")
run("git", "push", "origin", "main")
print(json.dumps({"main": run("git", "rev-parse", "HEAD"), "memory_sha256": hashlib.sha256(after_memory).hexdigest(), "evidence": str(E)}))
