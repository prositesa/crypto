"""Record the terminal original full affected native-verdict run and draft review."""
from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-canary-verdict"
E = R / ".cache/p6-full-closure/canary-verdict-20261113/PRE-P6-VERDICT-A"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
path = E / "ROOT_ACTUAL_RESULT.json"
assert sha(path.read_bytes()) == "17969e30b86904340c985b91d362e337cf989fb8a29efa99467608fdf7d9fe4c"
a = json.loads(path.read_bytes())
assert a["head"] == "56f48ce1d488b1da9b4e7c564792459ff12cb08e" and a["outcomes"] == {"passed": 7675}
assert a["identity"] == "PROVEN_CLEAN_AND_UNCHANGED" and a["included_RAW_and_all_metadata_before_after_exact"]
assert a["deselected"] == a["exit"] == 0 and a["seconds"] == 1124.3
absence = E / "EXACT_LABEL_ABSENCE.json"
assert not absence.exists()
absence.write_text(json.dumps({"label_filter": "label=trader.linux-gate.label=PRE-P6-VERDICT-A",
    "chunk": "7d0a7a", "exit": 0, "stdout": "", "scope": "Exact label absence only; no removal"},
    indent=2) + "\n", encoding="utf-8", newline="\n")
result = "TERMINAL7675PASS/CLEAN/all2498held actual17969e30b86904340c985b91d362e337cf989fb8a29efa99467608fdf7d9fe4c/PRE-P6-VERDICT-A"
for root, branch in [(W, "codex/p6-canary-verdict"), (R, "main")]:
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=root).strip()
    handoff = root / "docs/HANDOFF.md"
    before = handoff.read_bytes()
    text = before.decode("utf-8").replace("\r\n", "\n")
    assert text.count("RUNNING39844/PRE-P6-VERDICT-A") >= 1
    text = text.replace("RUNNING39844/PRE-P6-VERDICT-A", result)
    text = text.replace(", no terminalyet", "")
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("| P6 native durable canary verdict |"):
            cells = line.split("|")
            cells[2] = " Codex01a1d35d-6f16 / canaryauthor / Core+Rootreview / win-naji; DRAFT PR189 "
            cells[3] = " Source56f/735e/IR8324CLOSED0/PGGREEN4/2498; originalformalFULL4actualaffected7675PASS/CLEAN/all2498held17969e30, 1124.3s. Earlierhealthy2+37 reused. Installedreader/release/rollback/native/backoff/startup/default/finaltrain/full6OPEN. "
            lines[i] = "|".join(cells)
    arabic = "## ملخص للمستخدم (Arabic summary for the user)\n"
    text = ("\n".join(lines) + "\n").replace(arabic, arabic + "\n- اجتاز سجل نتيجة الفحص نطاقه المتأثر كاملًا علىLinux في٧٦٧٥ اختبارًا، والمصدر ثابت. النشر وتوافق الإصدار والتأهيل على الراوتر ومحفزات المزوّدين وربط البوابة والقبول الكامل باقية؛ لا إغلاق للمرحلة٦ بعد.\n", 1)
    tmp = handoff.with_name(".HANDOFF.native-verdict-full.tmp")
    assert not tmp.exists()
    tmp.write_text(text, encoding="utf-8", newline="\n")
    assert handoff.read_bytes() == before
    os.replace(tmp, handoff)
    subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "Record complete affected canary verdict scope with 7675 Linux passes"], cwd=root, check=True)
    subprocess.run(["git", "push", "origin", branch], cwd=root, check=True)
P = E.parent / "current-pr-validation-v2"
assert not P.exists()
P.mkdir()
body_path = P / "body.md"
body_path.write_text("""The original Runtime records its actual post-fence canary disposition alongside the original AiCall hash. A strict journal reader joins native request, dispatch and AiCall facts and exposes historical outcomes without rebuilding current readiness or a fresh provider STATUS.

Source 56f48ce1d488b1da9b4e7c564792459ff12cb08e. Independent integrated source review is closed with zero findings (8324e5f7...). Current pre-gate is GREEN for four actual affected paths. Original complete affected Linux x86_64/Python3.14.8 leg passed 7675 with CLEAN receipt, zero other outcomes and all2498 included source entries unchanged (17969e30...). Earlier39 distinct new controls across two diagnostic receipts remain preserved.

Draft: installed old-reader/release/rollback compatibility, automatic backoff/startup producers, router qualification, final integrated train, verified merge and required release/deployment remain open. This bounded component does not complete Phase6.
""", encoding="utf-8", newline="\n")
gh = "C:/Program Files/GitHub CLI/gh.exe"
expected = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W, text=True).strip()
args = [gh, "pr", "view", "189", "--repo", "prositesa/crypto", "--json", "headRefOid,headRefName,isDraft,url"]
before = json.loads(subprocess.check_output(args, cwd=R, encoding="utf-8"))
assert before["headRefOid"] == expected and before["headRefName"] == "codex/p6-canary-verdict" and before["isDraft"]
subprocess.run([gh, "pr", "edit", "189", "--repo", "prositesa/crypto", "--body-file", str(body_path)], cwd=R, check=True)
after = json.loads(subprocess.check_output(args, cwd=R, encoding="utf-8"))
assert after == before
(P / "VERIFIED_UPDATE.json").write_text(json.dumps(after, indent=2) + "\n", encoding="utf-8", newline="\n")
print("NATIVE_VERDICT_FULL_AFFECTED_7675_AND_DRAFT_RECORDED")
