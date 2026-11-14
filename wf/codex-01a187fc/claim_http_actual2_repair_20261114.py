"""Claim the two actual HTTP failures before edits, retaining original results."""
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-portal-http-runtime"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "portal-http-runtime-next-v1/actual2-repair-claim-v1"
E.mkdir(parents=True, exist_ok=True)


def git(w, *args):
    return subprocess.check_output(["git", *args], cwd=w).decode("utf-8").strip()


def checked(w, *args):
    return subprocess.run(args, cwd=w, check=True, capture_output=True, encoding="utf-8").stdout.strip()


assert git(W, "rev-parse", "HEAD") == "a7c00f0a7e0e4fe05c484345db8314756dd76493"
assert not git(W, "status", "--porcelain", "--untracked-files=no")
paths = ("src/trader_dash/__init__.py", "src/trader_dash/app.py", "src/trader_dash/security.py", "tests/unit/dash/test_http_reads.py", "tests/unit/dash/test_app.py", "tests/architecture/rules/scope_portal.py", "tests/architecture/test_tripwires.py")
pins = {p: hashlib.sha256((W / p).read_bytes()).hexdigest() for p in paths}
now = datetime.now(UTC).isoformat()
claim = {
    "at": now, "owner": "RootCodex01a1d35d-6f16/win-naji +p6_safebox_failure source author",
    "branch": "codex/p6-portal-http-runtime", "pr": 195,
    "before_head": git(W, "rev-parse", "HEAD"), "before_tree": git(W, "rev-parse", "HEAD^{tree}"),
    "scope": "SAME existing HTTP7; actual original NORMAL66-A RED2 repair only, no new lane/capability",
    "before_source7": pins,
    "actual_result": "f8c61256a8fe2e4430b5cb86ed970f24b54ec51957b2b2ce95183fe9b08692c4",
    "original_outcome": {"passed": 12608, "failed": 2, "clean": True, "source": "eac16910fcc11937737b91b04b05c3be77bc7161"},
    "diagnosis": "575cbbba981979e498fd8d2fcc23daa2a91b99b4995a71f1b42fe831ab0da583",
    "authorized_source": ["Restore both required literal plan paths in __init__ documentation", "Remove import-time bare validation through genuine owner/factory initialization preserving original declaring-source guard and once-retained immutable safe response operands before effects; no fake assignment/HYG waiver"],
    "fixed_or_conditionally_extended": ["All old52 business bodies/assertions/payloads/parameters and safeoperand controls exact", "No scope/grant/hygiene rule change or old test relaxation", "Supporting security origin or appended genuine initialization controls need explicit measured Root amendment before edit", "No other source7 path edit by default"],
    "source_release": "PENDING pushed task/main claims and original sync invocation; author remains readonly until Root release",
    "next": "bounded source correction/proof/static then originalPG and failed2 plus concretely affected safeoperand/healthy controls only; old12608 retained, B not launched",
    "not_acceptance": ["default/native/cohort/TLS", "final integrated review/fullgate", "merge/release/deploy/full6"],
}
path = E / "CLAIM.json"
if path.exists():
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["before_source7"] == pins and saved["before_head"] == claim["before_head"]
    assert saved["actual_result"] == claim["actual_result"]
else:
    path.write_text(json.dumps(claim, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
sha = hashlib.sha256(path.read_bytes()).hexdigest()
row = "| P6 actual browser HTTP pairing and private read | RootCodex01a1d35d-6f16 / SBox ACTUAL2repair +ownTaskGitHF / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | NORMAL66-A RED12608PASS2FAIL/CLEAN/f8c61256 on eac169/all2542 exact; B NOTSTARTED. Two unchanged architecture tests: missing bothplan literals ininitdoc and app bare import-time declaration call. SAMEHTTP7 repairclaim beforeedit, no oldtest/grant/hygwaiver. NEXT preserve original safe operands/guards in genuine initialization, static/currentPG/failed2+actualaffected controls only. Native/default/gates/merge/full6 OPEN. |"
value = f"ANSWER {now} TO ROOT / CODEX-P5: PORTALHTTPRUNTIME ACTUAL2 REPAIR CLAIM; RootCodex01a1d35d-6f16/win-naji +SBox author onSAME195/existingHTTP7. Original firstNORMAL66-A TERMINAL12608PASS2FAIL/CLEAN2870.2s/all2542exact on eac169/T02de, ROOTf8c61256/raw9458e3d8/receipt76e82ea8 retained; B NEVERSTARTED. ExactfailIDs test_the_early_portal_opens_only_its_own_package_and_names_both_plans and test_no_import_time_side_effect_and_no_mutable_global_in_src, diagnosis575cbbba: __init__doc lacks both literalplans; app422 bare http_source_declarations() violates originalHYG1. Gate terminalHFa7c00f0a/Td6fbe202/2542 pushedverified/cleanreleasedtoRoot. BEFOREedit claimSHA{sha} under HTTP/actual2-repair-claim-v1; minimum init/app only, all other5 held pending measured amendment. Restoreplan references and genuine guarded owner initialization preserving originaldeclaring functions/code/globals and immutable safeheaders/body beforeeffects, no latecurrentrecapture/assignmentdisguise/hyggrant/testrelaxation. Old52business/payload/assert/params and safeoperand2 fixed; old12608 not replayed, freshwholeGREEN never inferred. Author SOURCE NOT STARTED until pushedclaims/originalsyncinvoked/Root release; authorowns onlyHTTPtaskGitHF afterrelease, Rootmain/review. Disable197 source666/currentPG67GREEN and firsthealthy1PASS/CLEANfae9308f remain separate retainedsource, Gate records-onlyDisableW lease; no integration/remainingrun yet. VERSION196 controls/static sourceWIP; healthz2e46 readonlypreflight/no claim. Native/default/cohort/earlyconsumers/VERSION/requiredgates/finaltrainIR/verifiedmerge/release/deploy/full6 OPEN; realaccountsBLOCKEDP7P8/P5appIMAGE.3held/no paidLIVErouteract."
records = []
for w, branch in ((W, "codex/p6-portal-http-runtime"), (R, "main")):
    assert git(w, "diff", "--cached", "--name-only") == ""
    h = git(w, "rev-parse", "HEAD")
    hf = w / "docs/HANDOFF.md"
    before = hf.read_bytes()
    lines = before.decode("utf-8").splitlines(keepends=True)
    nl = "\r\n" if b"\r\n" in before else "\n"
    def replace(predicate, text):
        found = [i for i, line in enumerate(lines) if predicate(line)]
        assert len(found) == 1, found
        lines[found[0]] = text + nl
    replace(lambda s: s.startswith("ANSWER ") and "PORTALHTTPRUNTIME " in s, value)
    replace(lambda s: s.startswith("| P6 actual browser HTTP pairing and private read |"), row)
    replace(lambda s: s.startswith("- نجح ربط البوابة في الجزأينA وB") or s.startswith("- نجح فحص ربط البوابة في الجزأينA وB") or s.startswith("- انتهى الجزءA من فحصHTTP"),
        "- انتهى فحصHTTP الأوسع بـ١٢٦٠٨ نجاحات وإخفاقين مع اكتمال التنظيف وثبات المصدر؛ الجزءB لم يبدأ. السببان المثبتان: مراجع الخطط مفقودة من وصف الحزمة، ونداء تحقق عند الاستيراد؛ أُسند إصلاح محدود يحفظ الشروط والاختبارات السابقة. نجحت أول حالة تعطيل فعلية علىLinux بعد فحصه الأصلي؛ باقي حالاته وVERSION والتشغيل الأصلي والقبول الكامل٦ باقية.")
    if w == R:
        for i, line in enumerate(lines):
            if line.startswith("ANSWER ") and "PHASE6 FULL CLOSURE CURRENT OPEN;" in line:
                lines[i] = line.replace("195originalNORMAL66A SAME845 RUNNING/Fobserved/no terminalcause/Bconditional actualGREEN", "195originalNORMAL66A terminalRED12608P2F/CLEAN/f8c61256/BSTOP, sameHTTP7 actual2repair claimed beforeedit")
            if line.startswith("| Phase 6 full closure (then 7, then 8) |"):
                lines[i] = line.replace("HTTP66A sameprocess RUNNING/F/no terminalcause", "HTTP66A RED12608P2F/CLEAN/BSTOP, actual2 source repairclaim")
    after = "".join(lines).encode("utf-8")
    assert git(w, "rev-parse", "HEAD") == h and hf.read_bytes() == before
    hf.write_bytes(after)
    checked(w, "git", "diff", "--check", "--", "docs/HANDOFF.md")
    checked(w, "git", "add", "--", "docs/HANDOFF.md")
    assert git(w, "diff", "--cached", "--name-only") == "docs/HANDOFF.md"
    checked(w, "git", "commit", "-m", "docs: preserve HTTP normal failure and claim its bounded repair")
    checked(w, "git", "push", "origin", branch)
    records.append({"branch": branch, "head": git(w, "rev-parse", "HEAD")})
(E / "PUSHED_CLAIMS.json").write_text(json.dumps({"claim_sha256": sha, "records": records}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"claim_sha256": sha, "records": records}))
