"""Qualify and record the original default pre-gate; no product imports."""
import hashlib
import json
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
P = B / "portal-http-runtime-next-v1/disable-current-pregate-v1"
raw = (P / "RESULT.json").read_bytes()
pg = json.loads(raw)
assert pg["head"] == "666535529600c3b90718638ba22c14b59cd53d60"
assert pg["tree"] == "b2caec98f996309613076fee7ad20febec41bdb3"
assert pg["exit"] == 0 and pg["included_RAW_and_all_metadata_before_after_exact"]
assert pg["git_metadata_count"] == pg["physical_included_count"] == 2543
assert len(pg["actual_affected_paths"]) == 67
sha = hashlib.sha256(raw).hexdigest()
now = datetime.now(UTC).isoformat()


def run(w, *args):
    return subprocess.run(args, cwd=w, check=True, capture_output=True, encoding="utf-8").stdout.strip()


records = []
for w, branch in ((R / ".claude/worktrees/p6-portal-disable", "codex/p6-portal-disable"), (R, "main")):
    assert run(w, "git", "diff", "--cached", "--name-only") == ""
    head = run(w, "git", "rev-parse", "HEAD")
    path = w / "docs/HANDOFF.md"
    before = path.read_bytes()
    text = before.decode("utf-8")
    pattern = r"CURRENT original3da preGate dispatched [^\r\n]*?source beforeafter qualification pending terminal\."
    replacement = f"CURRENT original3da default preGate TERMINAL GREEN67/all2543 RAW+Git/index metadata beforeafter EXACT onSAME666/Tb2ca, RESULT SHA{sha}; original process18643 exited0. Healthy1 remains UNRUN/next, no runtime/whole67/native acceptance."
    text, count = re.subn(pattern, replacement, text)
    assert count == 1, count
    old = "Original defaultPG RUNNING host18643 onSAME666; actualsource identity pendingterminal."
    assert text.count(old) == 1
    text = text.replace(old, f"Original defaultPG GREEN67 onSAME666/all2543exact, RESULT{sha[:8]}.")
    old_ar = "بدأ فحصه الأصلي على النسخة المحددة قبل تشغيل أول حالة."
    assert text.count(old_ar) == 1
    text = text.replace(old_ar, "نجح فحصه الأصلي وحدّد٦٧ مسارًا متأثرًا؛ تشغيل أول حالة هو التالي.")
    if branch == "main":
        assert text.count("currentoriginaldefaultPG host18643 running") == 1
        text = text.replace("currentoriginaldefaultPG host18643 running", "currentoriginaldefaultPG TERMINAL GREEN67/all2543exact")
        assert text.count("currentPG18643") == 1
        text = text.replace("currentPG18643", "currentPG67GREEN/all2543exact")
    after = text.encode("utf-8")
    assert run(w, "git", "rev-parse", "HEAD") == head and path.read_bytes() == before
    path.write_bytes(after)
    run(w, "git", "diff", "--check", "--", "docs/HANDOFF.md")
    run(w, "git", "add", "--", "docs/HANDOFF.md")
    assert run(w, "git", "diff", "--cached", "--name-only") == "docs/HANDOFF.md"
    run(w, "git", "commit", "-m", "docs: record exact green disable pre-gate before healthy execution")
    run(w, "git", "push", "origin", branch)
    records.append({"branch": branch, "head": run(w, "git", "rev-parse", "HEAD")})
out = P / "ROOT_QUALIFIED_RESULT.json"
assert not out.exists()
out.write_text(json.dumps({"at": now, "status": "GREEN67_STATIC_ONLY_RUNTIME_UNRUN", "source": pg["head"], "tree": pg["tree"], "all_RAW_and_metadata_count": 2543, "actual_affected_count": 67, "actual_result_sha256": sha, "records": records}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"result_sha256": sha, "records": records}))
