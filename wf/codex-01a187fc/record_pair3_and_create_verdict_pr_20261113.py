"""Record actual repaired Pair cases and publish bounded draft review metadata."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/early-portal-20261113"
V = R / ".cache/p6-full-closure/canary-verdict-20261113"
GH = "C:/Program Files/GitHub CLI/gh.exe"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
actual_path = B / "DIAG-P6-PAIR-REPAIRED3-A/ROOT_ACTUAL_RESULT.json"
assert sha(actual_path.read_bytes()) == "b8610e33740b6a6aff9f5e7c6860eb83b7928ff8fae758b65a6a910b4f9ba51e"
actual = json.loads(actual_path.read_bytes())
assert actual["head"] == "f5d81f24016137adc6ce349e03ec8f09f93d58f9" and actual["outcomes"] == {"passed": 3}
assert actual["identity"] == "PROVEN_CLEAN_AND_UNCHANGED" and actual["included_RAW_and_all_metadata_before_after_exact"]
assert actual["exit"] == 0 and actual["deselected"] == 0
absence = actual_path.parent / "EXACT_LABEL_ABSENCE.json"
assert not absence.exists()
absence.write_text(json.dumps({"label_filter": "label=trader.linux-gate.label=DIAG-P6-PAIR-REPAIRED3-A",
    "chunk": "c4605d", "exit": 0, "stdout": "", "scope": "Exact label absence only; no removal"},
    indent=2) + "\n", encoding="utf-8", newline="\n")
P = V / "pr-create-v1"
assert not P.exists()
P.mkdir()
body = """The original Runtime now records its actual post-fence canary disposition alongside the original AiCall hash. A strict journal reader joins the request, dispatch and AiCall facts; it exposes historical outcomes without rebuilding current readiness or a fresh provider STATUS.

Source: 56f48ce1d488b1da9b4e7c564792459ff12cb08e. Independent integrated source review is closed with zero findings (8324e5f7...). Current pre-gate is GREEN for four actual affected paths with all 2498 included source entries unchanged.

Validation: 39 distinct new cases passed on Linux x86_64/Python 3.14.8 across first healthy two and remaining 37 receipts (1a154bb5..., 44ab5131...). The original formal complete affected scope is running as PRE-P6-VERDICT-A; there is no terminal result yet.

Draft: installed old-reader/release/rollback compatibility, automatic backoff/startup producers, router qualification, final integrated train, verified merge and required release/deployment remain open. This PR does not complete Phase 6.
"""
body_path = P / "body.md"
body_path.write_text(body, encoding="utf-8", newline="\n")
local = R / ".claude/worktrees/p6-canary-verdict"
expected = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=local, text=True).strip()
created = subprocess.run([GH, "pr", "create", "--repo", "prositesa/crypto", "--base", "main",
    "--head", "codex/p6-canary-verdict", "--draft", "--title",
    "Record actual canary verdicts without restoring readiness", "--body-file", str(body_path)],
    cwd=R, check=True, capture_output=True, encoding="utf-8")
(P / "create.stdout.log").write_text(created.stdout, encoding="utf-8", newline="\n")
(P / "create.stderr.log").write_text(created.stderr, encoding="utf-8", newline="\n")
url = created.stdout.strip()
assert url.startswith("https://github.com/prositesa/crypto/pull/")
query = subprocess.check_output([GH, "pr", "view", url, "--repo", "prositesa/crypto", "--json",
    "number,url,headRefName,headRefOid,baseRefName,isDraft"], cwd=R, encoding="utf-8")
pr = json.loads(query)
assert pr["headRefName"] == "codex/p6-canary-verdict" and pr["headRefOid"] == expected
assert pr["baseRefName"] == "main" and pr["isDraft"]
(P / "VERIFIED_CREATE.json").write_text(json.dumps(pr, indent=2) + "\n", encoding="utf-8", newline="\n")

pair_record = B / "pairing-pr-current-v2"
assert not pair_record.exists()
pair_record.mkdir()
pair_local = R / ".claude/worktrees/p6-portal-pairing"
pair_head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=pair_local, text=True).strip()
before = json.loads(subprocess.check_output([GH, "pr", "view", "187", "--repo", "prositesa/crypto",
    "--json", "headRefOid,headRefName,isDraft"], cwd=R, encoding="utf-8"))
assert before["headRefName"] == "codex/p6-portal-pairing" and before["headRefOid"] == pair_head and before["isDraft"]
pair_body = """Add the fixed portal Unix operator pairing channel. The listener owns its exact endpoint and verifies the native portal identity and real operator peer before reading requests; commands delegate to original device custody.

Current source f5d81f24016137adc6ce349e03ec8f09f93d58f9 repairs cancellation-before-entry accepted-peer cleanup and primary notification when listener cleanup fails. The original two causal failures are preserved. The two repaired cases plus the new parent-directory-descriptor cleanup control passed on Linux x86_64/Python 3.14.8 (b8610e33...), with all 2503 included source entries unchanged. Independent source review of the repair is closed with zero findings (c6896b95...). Current pre-gate is GREEN for all eight affected paths.

The original first baseline was two healthy passes and two causal failures (e62b2ebd...); it remains recorded as that result. The complete current affected scope, native UID1002/peer1003 admission, operator client, IMAGE run-directory/default HTTPS, Core wiring, session revocation/SSE, final gates, verified merge and required release/deployment remain open. Draft; Phase 6 remains open.
"""
pair_body_path = pair_record / "body.md"
pair_body_path.write_text(pair_body, encoding="utf-8", newline="\n")
subprocess.run([GH, "pr", "edit", "187", "--repo", "prositesa/crypto", "--body-file", str(pair_body_path)], cwd=R, check=True)
after = json.loads(subprocess.check_output([GH, "pr", "view", "187", "--repo", "prositesa/crypto",
    "--json", "headRefOid,headRefName,isDraft,url"], cwd=R, encoding="utf-8"))
assert after["headRefOid"] == pair_head and after["headRefName"] == before["headRefName"] and after["isDraft"]
(pair_record / "VERIFIED_UPDATE.json").write_text(json.dumps(after, indent=2) + "\n", encoding="utf-8", newline="\n")

stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
now = (
    f"ANSWER {stamp} TO ROOT / CODEX-P5: Phase6 OPEN, sameCodex01a1d35d-6f16/win-naji. "
    "Pair187 currentf5d81/b483 sourceIRc689CLOSED0/PGGREEN8/2503; originalfailed2+newparentFD1 actual3PASS/CLEAN b8610e33740b6a6aff9f5e7c6860eb83b7928ff8fae758b65a6a910b4f9ba51e, all2503held. "
    "Originale62b2P2F/healthy2 preserved, no replay or full63claim. Currentformal actualaffected8NEXT. PR187 boundedbody/currentdraftheadverified. "
    f"Nativeverdict DRAFT PR{pr['number']} {url}, source56f/735e/IR8324CLOSED0/PGGREEN4/2498; healthy2+remaining37 distinctPASS/CLEAN(1a154+44ab), originalformal currentaffected4 RUNNING39844/PRE-P6-VERDICT-A, no terminalyet. "
    "Installedreader/release/rollback/native/backoff/startup remainOPEN. HTTP4 source5141/0c8fe HISTORICAL_UNQUALIFIED/runtime70UNRUN; integrated3a2bOPEN2 and strict4file/old10fixed sourcelease ACTIVE sameauthor. "
    "Rootformer cookie-only CSRF engineeringexception withdrawn: originalcurrentcookie+OLDvalidCSRF mandatory for rotation, lostraw genuineoneuse re-pair/initialcodeexchange inherentL12only; pin actual_active andretained_first_refusal code/delegates withrealzeroeffect/restoredhealthycontrols. "
    "Source/static/freeze then independentdelta/PG/healthyfirst/actualscope; Root owns exact architecturepolicydata integration withoutwaivers. "
    "Current-accountSTATUS22path proposalbc000495 independentread-onlyreview ACTIVE sameCore reviewer; sourceUNIMPLEMENTED/Rootexecutorheld/P5leasesread-only. "
    "P5 app/IMAGE/.3maintenance leases held; Auto7634/Core7699/Device3162 reused. TLS/Core/SSE/default/finaltrain/native/integratedacceptance/verifiedmerge/deploy/full6OPEN. "
    "Originalsync attempt19058 TERMINALLOCK_HELD; no lockbreak/deletionwaiver, ignoredmirror remainsUNCONFIRMED."
)
for root, branch in [(pair_local, "codex/p6-portal-pairing"), (local, "codex/p6-canary-verdict"), (R, "main")]:
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=root).strip()
    path = root / "docs/HANDOFF.md"
    original = path.read_bytes()
    text = original.decode("utf-8").replace("\r\n", "\n")
    marker = "## Now (current entries only)\n"
    arabic = "## ملخص للمستخدم (Arabic summary for the user)\n"
    assert text.count(marker) == text.count(arabic) == 1
    parts = [part for part in text.split("\n\n")
             if not (part.startswith("ANSWER 2026-11-13") and "TO ROOT / CODEX-P5:" in part)]
    text = "\n\n".join(parts).replace(marker, marker + "\n" + now + "\n", 1)
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("| P6 portal operator pairing Unix transport |"):
            cells = line.split("|")
            cells[3] = " Sourcef5d81/b483/IRc689CLOSED0/PGGREEN8/2503; actualrepaired2+newparent1 PASS3/CLEANb861/all2503held. Originale62b2P2F preserved. Formalcurrentaffected8NEXT; native1002-1003/operatorclient/default/full6OPEN. DRAFT PR187 body/currentheadverified. "
            lines[i] = "|".join(cells)
        elif line.startswith("| P6 native durable canary verdict |"):
            cells = line.split("|")
            cells[2] = f" Codex01a1d35d-6f16 / canaryauthor / Rootreviewer / win-naji; DRAFT PR{pr['number']} "
            cells[3] = " Source56f/735e/IR8324CLOSED0/PGGREEN4/2498. Healthy2+remaining37 DISTINCTPASS/CLEAN(1a154/44ab); formalcurrentaffected4RUNNING39844/PRE-P6-VERDICT-A. Installedreader/release/rollback/native/backoff/startup/default/full6OPEN. "
            lines[i] = "|".join(cells)
    text = ("\n".join(lines) + "\n").replace(arabic, arabic + "\n- نجحت حالات إصلاح الاقتران الثلاث مع ثبات المصدر، وحُفظ الإخفاقان الأصليان. نُشر سجل نتيجة الفحص كطلب مراجعة مسودة، وفحص نطاقه الكامل جارٍ. ربط البوابة والتأهيل على الراوتر والقبول الكامل باقية.\n", 1)
    tmp = path.with_name(".HANDOFF.pair3-verdict-pr.tmp")
    assert not tmp.exists()
    tmp.write_text(text, encoding="utf-8", newline="\n")
    assert path.read_bytes() == original
    os.replace(tmp, path)
    subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "Record repaired pairing cases and native verdict draft review"], cwd=root, check=True)
    subprocess.run(["git", "push", "origin", branch], cwd=root, check=True)
print("PAIR3_AND_VERDICT_DRAFT_RECORDED", url, flush=True)
