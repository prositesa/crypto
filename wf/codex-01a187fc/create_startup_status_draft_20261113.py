from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
E = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/draft-pr-v1"
G = "C:/Program Files/GitHub CLI/gh.exe"
branch = "codex/p6-current-status-startup"
assert not E.exists()
assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=W).strip()
existing = json.loads(subprocess.check_output([G, "pr", "list", "--repo", "prositesa/crypto", "--state", "open",
    "--head", branch, "--json", "number,url,isDraft,headRefOid"], cwd=R))
assert not existing
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W).decode().strip()
assert subprocess.check_output(["git", "ls-remote", "origin", "refs/heads/" + branch], cwd=W).decode().split()[0] == head
E.mkdir()
body = """يربط فحص الحساب الحالي عند الإقلاع بمسار Core والمشغّل والخزنة وRoot الأصلي، باستخدام STATUS version2 دون إنشاء جلسة دخول صورية. يشارك مسارات السعة والديون والإنهاء القائمة، ولا يمنح جاهزية أو يطلق طلب مزوّد مدفوع.

**المسودة قيد الإكمال.** تُستكمل إشارات الرفض الموثقة، وحالات الانشغال والتعافي وعمر إثباتات المصدر. تغييرات Core الجارية لم تُقبل بعد، والفحوص الفعلية والربط الافتراضي والتأهيل الأصلي والمراجعة المتكاملة والإصدار باقية.

- يحفظ الرأس الحالي نسخة Core9 الثابتة: Ruff والتنسيق وMypy ناجحة؛ 60 حالة غير مشغّلة. هذه نسخة محفوظة، وليست تأهيلًا للتعديلات الجارية.
- مصدر الخزنة12 محفوظ مع 100 حالة غير مشغّلة؛ فحوصه الساكنة ناجحة على مدخلاتها المسجلة، ويحتاج تأهيل المدخلات المشتركة الأخيرة.
- MANIFEST يبقي 321 صفًا وأنواع PIN/INVARIANT وملفات القفل؛ تحديث البصمات لا يمنح قبول تشغيل.
- الأدلة والخطوات والمالكون في docs/HANDOFF.md و.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/.

يعتمد هذا الفرع على العمل المحفوظ في #185 و#189 و#191 و#192؛ تُحسم تبعياته والمراجعة والبوابات على المصدر النهائي قبل الدمج. نجاح نطاق التوقيت المستقل في 7755 اختبارًا يخص مصدره الأصلي، ولا يرقّي هذا المسار أو المرحلة6 إلى مكتملة.
"""
body_path = E / "PR_BODY.md"
body_path.write_text(body, encoding="utf-8", newline="\n")
created = subprocess.check_output([G, "pr", "create", "--repo", "prositesa/crypto", "--base", "main", "--head", branch,
    "--draft", "--title", "ربط فحص حساب المزوّد عند الإقلاع بمساره الأصلي", "--body-file", str(body_path)], cwd=R).decode().strip()
view = json.loads(subprocess.check_output([G, "pr", "view", created, "--repo", "prositesa/crypto",
    "--json", "number,url,state,isDraft,headRefOid,baseRefName,autoMergeRequest"], cwd=R))
assert view["state"] == "OPEN" and view["isDraft"] and view["headRefOid"] == head
assert view["baseRefName"] == "main" and view["autoMergeRequest"] is None
hf = W / "docs/HANDOFF.md"
old = hf.read_bytes()
t = old.decode("utf-8")
parts = t.split("\n\n")
current = [i for i, p in enumerate(parts) if p.startswith("ANSWER ") and "CURRENTSTARTUP" in p]
assert len(current) == 1
parts[current[0]] += f" DraftPR{view['number']} CREATED+verifiedOPEN/DRAFT/{head}, noautoMerge: {view['url']}. Current source scope incomplete; liveCore edits unstaged bytheir owner. Existing sharedfeedback_errors memory updatedINPLACE SHA392e659a withnative ownership/continuity lessons; mirrorUNCONFIRMED underoriginalsyncLOCK_HELD."
t = "\n\n".join(parts)
lines = t.splitlines()
rows = [i for i, line in enumerate(lines) if line.startswith("| P6 genuine current-account STARTUP STATUS vertical |")]
assert len(rows) == 1 and lines[rows[0]].endswith(" |")
lines[rows[0]] = lines[rows[0]][:-2] + f" Draft[#{view['number']}]({view['url']}) OPEN/DRAFT/noautoMerge/incomplete; sharedmemory392e updatedsamepath/mirrorunconfirmed. |"
summaries = [i for i, line in enumerate(lines) if line.startswith("- حُفظ تنفيذSTATUS عند الإقلاع")]
assert len(summaries) == 1
lines[summaries[0]] += f" جُمعت الخطوات في طلب مراجعة مسودة#{view['number']}، دون اعتماد الدمج أو إغلاق المرحلة."
assert hf.read_bytes() == old
tmp = hf.with_name(hf.name + ".root-cas-tmp")
assert not tmp.exists()
tmp.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
assert hf.read_bytes() == old
os.replace(tmp, hf)
subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=W, check=True)
assert subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=W).strip() == b"docs/HANDOFF.md"
subprocess.run(["git", "commit", "-m", "docs: attach the incomplete startup STATUS draft and shared lessons"], cwd=W, check=True)
subprocess.run(["git", "push", "origin", "HEAD:refs/heads/" + branch], cwd=W, check=True)
new_head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W).decode().strip()
after = json.loads(subprocess.check_output([G, "pr", "view", str(view["number"]), "--repo", "prositesa/crypto",
    "--json", "number,url,state,isDraft,headRefOid,autoMergeRequest"], cwd=R))
assert after["headRefOid"] == new_head and after["state"] == "OPEN" and after["isDraft"] and after["autoMergeRequest"] is None
result = {"created_at_source_head": head, "docs_head": new_head, "pr": after,
    "body_sha256": hashlib.sha256(body_path.read_bytes()).hexdigest(), "source_unchanged_by_docs_commit": True,
    "current_live_source_edits_not_staged": True}
(E / "VERIFIED.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"pr": after["url"], "number": after["number"], "head": new_head, "draft": after["isDraft"]}))
