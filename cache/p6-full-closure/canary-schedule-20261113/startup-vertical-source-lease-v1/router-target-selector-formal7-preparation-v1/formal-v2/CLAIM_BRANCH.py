from pathlib import Path
import datetime
import hashlib
import re
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
P = Path(__file__).parent
W = R / ".claude/worktrees/c85-targets-standalone"
def git(*args):
    return subprocess.check_output(["git", "-c", "core.fsmonitor=false", "-C", str(W), *args])

assert git("rev-parse", "HEAD").decode().strip() == "c481c593c4f065ee9457fc6a00ed01fbb0fa6c44"
assert git("symbolic-ref", "--short", "HEAD").decode().strip() == "claude/p6-router-targets-standalone"
path = W / "docs/HANDOFF.md"
raw = path.read_bytes()
(P / "HANDOFF.before-claim.bin").write_bytes(raw)
text = raw.decode("utf-8")
newline = "\r\n" if "\r\n" in text else "\n"
now = datetime.datetime.now(datetime.UTC).isoformat()
paragraph = (
    f"ANSWER {now} TO ROOT / CODEX-P5: PR206 FORMAL INTEGRATION CLAIM. "
    "Root Codex 01a1d35d-6f16 / helper p6_formal206_executor / win-naji takes the existing "
    "claude/p6-router-targets-standalone branch and its HANDOFF exclusively. Original three "
    "runner/test sources and independent source review 713731c2 are retained unchanged. "
    "PR203 is actually merged at ca17c2cd193bcecc2613697f897cb3c145985f14; Root-P5 confirmed "
    "canonical adoption and released that lease. Branch source is still c481c593, before the "
    "ordinary dependency join. The nine prior tiny native cases remain diagnostic-only; "
    "three-heavy-job capacity and full phase acceptance remain unproven. New formal-v2 cache "
    "preparation closes reviewed orchestration gaps only and has not executed any project PG, "
    "Docker or router job. NEXT: join the current published main documentation once Root "
    "releases that exact head; preserve source3, qualify actual readers/default PG and its "
    "affected set, then original x86 A/B and native test2 A/test3 B under the released queue. "
    "P5 keeps the first full-path native turn and target test. Canonical main/HANDOFF/memory "
    "are held by Root; no sync is invoked from this branch while that shared write lease is active."
)
anchor = "## Now (current entries only)" + newline
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + newline + paragraph + newline, 1)
row = (
    "| P56 standalone router target selector | Root Codex 01a1d35d-6f16 / "
    "p6_formal206_executor / win-naji; PR206 | CLAIMED for formal integration after verified "
    "PR203 ca17c2cd and canonical adoption. Existing c481c593 source3 is unchanged; source "
    "review 713731c2 and diagnostic9 result22e115a3/audit1dbf24c1 retained. New formal-v2 "
    "preparation is unexecuted. NEXT ordinary published-main join, new source cut/current "
    "reader proof/default PG/full affected x86 A/B and native test2 A/test3 B, integrated "
    "review and Root-P5 verified merge. Three-heavy capacity/full5/6 remain OPEN. |"
)
text, count = re.subn(r"^\| P56 standalone router target selector \|[^\r\n]*", row, text, flags=re.M)
assert count == 1
summary = "- دُمج متطلب٢٠٣ وثبت في النسخة الأصلية. استلم كوديكس فرع٢٠٦ لاستكمال فحوصه الرسمية؛ التجارب التسع السابقة محفوظة، ولا تعني قبول المرحلة أو ثلاث مهام ثقيلة متزامنة."
anchor = "## ملخص للمستخدم (Arabic summary for the user)" + newline
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + newline + summary + newline, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode("utf-8"))
git("add", "--", "docs/HANDOFF.md")
git("commit", "-m", "Claim PR206 formal dependency integration and required checks")
print(git("rev-parse", "HEAD").decode().strip())
