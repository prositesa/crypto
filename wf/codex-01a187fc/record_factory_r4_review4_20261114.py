"""Record the independent integrated factory review without promoting unqualified source."""
from pathlib import Path
import hashlib
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
C = R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1/genuine-native-paper-default-factory-r17-v1"
review = Path("\\\\?\\" + str(C / "independent-integrated-factory-review-v1/INDEPENDENT_FACTORY_R4_SOURCE_REVIEW_OPEN4.json"))
assert hashlib.sha256(review.read_bytes()).hexdigest() == "9e63970025df23da443b3e3a53938b72877920520168a4e3b157857fc93a5cd8"
updates = []
for root in (W, R):
    p = root / "docs/HANDOFF.md"
    before = p.read_bytes()
    lines = before.decode("utf-8").splitlines()
    idx = next(i for i, line in enumerate(lines) if line.startswith("ANSWER ") and "Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji." in line)
    line = lines[idx]
    start = line.index("FactoryR4 cache88cc SOURCEUNQUAL")
    end = line.index("All17exits", start)
    line = line[:start] + (
        "Factory R4 cache freeze88cc is UNQUALIFIED: independent FULL4 review9e639700 OPEN4. F01 wrapper/callee custody and first post-await core callback; F02 parts/getter before native-kind authentication; F03 genuine funding/ports/collection-ledger ownership before use and drain; F04 prior genuine Core owner before favorable health. "
        "Author native_quote_integrated_review fixes R5 within existing4 lease4e53, no physical factory integration; original lower inputs/Source5/Native tables stay RAW/ABI fixed. Postcontrols reads only the minimum original candle-observation producer scope for a future lease proposal; no new source edits/claim yet. "
    ) + line[end:]
    line = line.replace("metadataRootrecovery, notRUNNINGyet.", "Root56428 orchestration RUNNING with system host, result pending.", 1)
    lines[idx] = line
    for i, value in enumerate(lines):
        if value.startswith("| P5 genuine native PAPER input factory |"):
            lines[i] = "| P5 genuine native PAPER input factory | RootCodex01a1d35d / native_quote_integrated_review author / win-naji; PR181 | R4 freeze88cc UNQUALIFIED, independent whole4 review9e639700 OPEN4: wrapper/post-await callback custody, parts/getter kind order, funding/ledger ownership, prior Core identity. R5 cache repair active under4e53; no physical integration/type/runtime. Existing lower RAW/Source5/Native ABIs fixed. Multi-key positive/default CoreOMS/admin/candle observation/full phase acceptance OPEN. |"
    updates.append((p, before, ("\n".join(lines) + "\n").encode("utf-8")))
    p = root / "docs/evidence/phase-5/report.md"
    before = p.read_bytes()
    text = before.decode("utf-8")
    old = "مراجعة وصلة البيانات الافتراضيةR4 كشفت خلل حفظ دالة العملية وتبديل المصنف أثناء انتظار الالتقاط؛ R5 تصححه مع بقاءCLOSE مستقلا عن بياناتENTRY."
    assert old in text
    new = "المراجعة المستقلة الكاملة لوصلة البيانات R4 انتهت OPEN4 (9e639700): حفظ أصل الاستدعاءات حول الانتظار، والتحقق من نوع parts قبل getters، وحفظ ملكية التمويل وسجل التصفية، وإثبات مالك Core السابق قبل إعلان الصحة. R4 غير مؤهلة؛ R5 تصلحها داخل النطاق نفسه مع استقلال CLOSE عن بيانات ENTRY، ولم تدمج أو تختبر بعد."
    updates.append((p, before, text.replace(old, new, 1).encode("utf-8")))
for p, before, after in updates:
    assert p.read_bytes() == before
for p, before, after in updates:
    p.write_bytes(after)
environment = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
for root in (W, R):
    subprocess.run(["git", "-c", "core.fsmonitor=false", "commit", "--only", "-m", "docs: preserve four integrated native input factory findings", "--", "docs/HANDOFF.md", "docs/evidence/phase-5/report.md"], cwd=root, env=environment, check=True)
    print("COMMIT", root, subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip())
