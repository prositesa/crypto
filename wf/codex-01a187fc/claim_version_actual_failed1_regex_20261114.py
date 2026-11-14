"""Claim only the confirmed assertion-text mismatch; product and payload fixed."""
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-version-durable-status"
V = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/version-runtime-next-v1"
E = V / "actual-failed1-regex-claim-v1"
E.mkdir(parents=True, exist_ok=True)


def run(w, *args):
    return subprocess.run(args, cwd=w, check=True, capture_output=True, encoding="utf-8").stdout.strip()


assert run(W, "git", "rev-parse", "HEAD") == "5c403e880542ce0b817eadb3b097f59eb0cfe6ca"
assert not run(W, "git", "status", "--porcelain", "--untracked-files=no")
proposal = V / "remaining153-affected-preparation-v1/FAILED1_SOURCE_FRAGMENT_AND_PROPOSAL.json"
assert hashlib.sha256(proposal.read_bytes()).hexdigest() == "144dfb3388a806922d023c2b570a87c56cd379e392e6c2b4e3a41fe90326906a"
test = "tests/unit/domain/test_brain_records_installation.py"
pin = hashlib.sha256((W / test).read_bytes()).hexdigest()
assert pin == "8181b629bcc0854b5c88d20673e753ecc5c8055a93156c3c88af379606eebc83"
now = datetime.now(UTC).isoformat()
claim = {
    "at": now, "owner": "RootCodex01a1d35d-6f16/win-naji +transport author", "scope": "SAME196/source29 one test-file regex only",
    "before_head": "5c403e880542ce0b817eadb3b097f59eb0cfe6ca", "original_source": "3d0c2fac8a08bac672aa61fac272b682c0cc98ac",
    "allowed_file": test, "before_sha256": pin,
    "actual_new153_result_sha256": "e7f468d028465d5156a70f5a7f57b1873e616a046768f9b1b88d6ce3be2cab54",
    "actual_outcomes": {"passed": 152, "failed": 1, "clean": True},
    "failed_selector": test + "::test_retained_source_rechecks_strict_native_structure_and_relations[row-measured_mono_ns-1001]",
    "cause": "Original parser correctly rejects future historical measurement with ValueError('historical observation publication relation differs'); only generic match='installation' is wrong for this one fault.",
    "allowed_delta": "Only the existing pytest.raises match operand becomes exact historical publication message for literal(section,field,value)==('row','measured_mono_ns',1001); otherwise original installation regex. ValueError type, all16payloads/order/decoratorASTb9045e42 and all assertions/product28 files fixed.",
    "fixed": ["All product code/messages/limits/record grammar/caps", "Other153 already-qualified control bodies/oracles and original Core/reader/root/native scope", "Old NEW153 remains RED, prior healthy1 receipt6f remains source3d", "No all16/old152 or firsthealthy replay; only actualfailed parameter after newsource/currentPG/AST bracket qualification"],
    "release": "PENDING pushed task+main beforeeditclaim, originalsyncinvoked, thenRootrelease",
    "runtime_gates_native_main_edits_by_author": False,
}
out = E / "CLAIM.json"
if out.exists():
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["before_head"] == claim["before_head"] and saved["before_sha256"] == pin
    assert saved["actual_new153_result_sha256"] == claim["actual_new153_result_sha256"]
else:
    out.write_text(json.dumps(claim, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
sha = hashlib.sha256(out.read_bytes()).hexdigest()
value = f"ANSWER {now} TO ROOT / CODEX-P5: VERSIONDURABLE29 ACTUALFAILED1 TEST_REGEX CLAIM; source3d0c/Ta31e/all2546/currentPG68e827/integratedsourceC06217 and actualfirsthealthy1PASS6f retained. FirstuncollectedNEW153 actualRED1FAIL152PASS/CLEAN25.68s/step27.6/root e7f468d028465d5156a70f5a7f57b1873e616a046768f9b1b88d6ce3be2cab54/no skips-deselect/labelabsent. Exactfailure records_installation::test_retained_source_rechecks_strict_native_structure_and_relations[row-measured_mono_ns-1001]; originalparserCORRECTLYrefusesfuturemeasurement, onlyexpectedregexinstallation mismatchesactualhistoricalpublication error. Rootsource-onlydiag d63dd052/proposal144dfb; beforeeditONEtestfileCLAIM SHA{sha} atV/actual-failed1-regex-claim-v1 exact8181 beforepin. Conditionalmatch onlyforactualtuple uses exactexistingpublicerror; other15 keeporiginalpattern, nativeValueError/payloads/decorator/order/assertions/product28/limits/ABI/nativeMF/reader8 unchanged. SourceNOTSTARTED pendingclaims/originalsync/Rootrelease; authoronlyonefile+ownVersionGitHF, Rootmain/review. NEXT source1proof/static/freeze/publish thenoriginalcurrentPG andspecificactualfailed1ASTqualifiedadapter; no bracketbypass/all16/old152/healthyreplay. No syntheticwhole154/old153GREEN: 1healthy+152derivedsource-specificdistinctpasses andonependingfailure. Native8/cohort/installer/rollback/default/remainingoldscope/requiredwholegates/finalphaseIR/verifiedmerge/release/deploy/full6 OPEN; realaccountsBLOCKEDP7P8/P5E2ErouterPAPERdependency+appIMAGE.3held/no paidLIVErouteract. Source9Disable40c static9PASS949/independentC02e75 currentPG/first3 releasedseparately/no postmergepassyet; oldHTTP8PASS988/wholeREDf8 preserved."
row = "| P6 productive VERSION observation and durable admission | RootCodex01a1d35d-6f16 / transport regex-only1 repair +ownTaskGitHF / win-naji; [Draft196](https://github.com/prositesa/crypto/pull/196) | Source3d/2546/PG68e827/C06217; actualhealthy1PASS6f +NEW153 RED152P1F/e7/CLEAN. Correctparserrefusal; actualtuple expected-regex-only testfile claim beforeedit, allproduct/payload16 unchanged. NEXT specificfailed1 after sourceproof/currentPG/ASTguard, no old152/all16replay. Oldaffected/Core60/native8/requiredgates/merge/full6 OPEN. |"
records = []
for w, branch in ((W, "codex/p6-version-durable-status"), (R, "main")):
    assert run(w, "git", "diff", "--cached", "--name-only") == ""
    head = run(w, "git", "rev-parse", "HEAD")
    hf = w / "docs/HANDOFF.md"
    before = hf.read_bytes()
    lines = before.decode("utf-8").splitlines(keepends=True)
    nl = "\r\n" if b"\r\n" in before else "\n"
    def replace(predicate, text):
        found = [i for i, line in enumerate(lines) if predicate(line)]
        assert len(found) == 1, found
        lines[found[0]] = text + nl
    replace(lambda s: s.startswith("ANSWER ") and "VERSIONDURABLE29 " in s, value)
    replace(lambda s: s.startswith("| P6 productive VERSION observation and durable admission |"), row)
    # The branch owns one current first-phase6 summary; identify its actual current task text.
    summary_prefixes = ("- أصلح مصدرHTTP إخفاقي المراجعة", "- نجحت حالاتHTTP الثماني", "- نجحت الرجلA لربط البوابة", "- نجح أول اختبار VERSION", "- اجتاز", "- انتهت")
    candidates = [i for i, line in enumerate(lines[:100]) if line.startswith("- أصلح مصدرHTTP إخفاقي المراجعة") or line.startswith("- نجحت حالاتHTTP الثماني المحددة بعد الإصلاح")]
    assert len(candidates) == 1, candidates
    lines[candidates[0]] = "- نجحت أول حالة VERSION، ثم نجحت١٥٢ من الحالات المتبقية وفشل توقع نص رسالة الرفض في حالة واحدة؛ المنتج رفض العينة كما يجب. أُسند تصحيح التوقع فقط مع ثبات البيانات والشروط، وإعادة الحالة الفاشلة وحدها. مصدر التعطيل المدمج اجتاز فحص ملفاته التسعة ومراجعته، ويليه فحصه الحالي وأول٣ حالات. القبول على الراوتر ومسارPAPER المشترك وبقية المتطلبات والمرحلة٦ كاملة ما زالت مفتوحة." + nl
    after = "".join(lines).encode("utf-8")
    assert run(w, "git", "rev-parse", "HEAD") == head and hf.read_bytes() == before
    hf.write_bytes(after)
    run(w, "git", "diff", "--check", "--", "docs/HANDOFF.md")
    run(w, "git", "add", "--", "docs/HANDOFF.md")
    assert run(w, "git", "diff", "--cached", "--name-only") == "docs/HANDOFF.md"
    run(w, "git", "commit", "-m", "docs: claim exact VERSION refusal-message expectation repair")
    run(w, "git", "push", "origin", branch)
    records.append({"branch": branch, "head": run(w, "git", "rev-parse", "HEAD")})
(E / "PUSHED_CLAIMS.json").write_text(json.dumps({"claim_sha256": sha, "records": records}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"claim_sha256": sha, "records": records}))
