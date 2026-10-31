from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5/native-census-diagnostic-source"
name = "tests/unit/deploy/test_brain_native_census_diagnostic.py"
path = repo / name
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(path) == "ab493f45eb211667b3d9ac5b91080c427817debf18d66bb1a9966b51263ab3a0"
assert not subprocess.check_output(["git", "diff", "--name-only"], cwd=repo, text=True).strip()
assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=repo, text=True).strip()
for check in ("ruff", "format", "mypy"):
    item = json.loads((base / (check + "-final.json")).read_text(encoding="utf-8"))
    assert item["exit"] == 0 and item["source_sha256"] == sha(path)
tree = ast.parse(path.read_text(encoding="utf-8"))
assert len([n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]) == 1
compile(tree, name, "exec", dont_inherit=True)
ready = {
    "state": "NATIVE_CENSUS_DIAGNOSTIC_TEST1_STATIC_READY_UNRUN",
    "source_sha256": sha(path), "selector": name + "::test_native_owned_child_census_reports_the_actual_interface",
    "claim_sha256": "8c682649d26ccbbdf9ac05ea48390d4a76fb4d0141d2381820ee539b2452c984",
    "static": "Ruff/format/strictmypy/AST/UTF8 LF GREEN", "production_and_old_tests_unchanged": True,
    "scope": "Only actual own-self record/census GET facts. If first census succeeds, a separate actual private fork+setsid helper primitive tests birth/bind/terminal/capture with this diagnostic as sole waiter, never a Supervisor waiter bypass. Native own-child signals/wait in finally, no authority/admission claim or dumpable/fsuid/credential setter. Error stage/class/errno/whitelisted function+line only, no raw proc/message/local payloads.",
    "first_static_stop": "Intended native print T201; corrected with one narrow explanatory T201 annotation, no blanket suppression or semantic change. Safe logger also preserves original error if own proc stat unavailable.",
    "native_cases": 1, "qualified_or_phase_ready": False,
}
ready_path = base / "READY.json"
assert not ready_path.exists()
ready_path.write_text(json.dumps(ready, indent=2) + "\n", encoding="utf-8", newline="\n")
ready_sha = sha(ready_path)
handoff = repo / "docs/HANDOFF.md"
before = handoff.read_bytes()
lines = before.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[at] += f" Diagnostic1 sourceab493f45 READY{ready_sha[:8]} STATIC GREEN adopted THIScommit/newtestonly: actual own proc view/nativechildren GET first, optional isolated nativegroup child only if interface succeeds, this diagnosticsolewaiter/no Supervisor bypass. All oldtests/prod remain4963 byteexact; no root/dumpable/fsuid/credential setter. ExplicitT201 nativefact output is bounded/no messages/locals/rawproc. NEXT clean validation exact diagnostic commit and official router diagnostic1 -s once; preserve firstARM53callPASS7FAIL38ERROR and Source metadata limits."
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 CLOCK ephemeral observer lifetime |"))
lines[at] = lines[at].rstrip()[:-1] + f" New diagnostic1 sourceab493f45/READY{ready_sha[:8]} staticGREEN THIScommit, onlynewtest/prod+oldtests held; official native1 once next. |"
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي"))
lines[at] = "- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): السادسة مفتوحة. فحص الراوتر محفوظ RED بسبب أخطاء إنهاء مجموعة الخدمة، رغم نجاح x86 وشاهد Root المحدد. حُفظ اختبار تشخيص واحد وفحوصه الساكنة سليمة؛ سيحدد العملية الأصلية ورقم خطئها على الراوتر، دون تغيير أي حراسة أو كود إنتاج. اعتمادات الميثاق وSI9 من الخامسة والربط التشغيلي والقبول والنشر ما زالت متبقية."
assert handoff.read_bytes() == before
handoff.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for command in (
    ["git", "add", name, "docs/HANDOFF.md"],
    ["git", "commit", "-m", "test(p6): diagnose actual native owner census without changing production"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(command, cwd=repo, check=True)
print(json.dumps({"READY_sha256": ready_sha, "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()}))
