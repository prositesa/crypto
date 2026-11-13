"""Preserve independently closed declaration guards and measured Pair fixture repair lease."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
H = R / ".claude/worktrees/p6-portal-request-admission"
P = R / ".claude/worktrees/p6-portal-pairing"
B = R / ".cache/p6-full-closure/early-portal-20261113"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
review_path = B / "http-admission-review-v1/architecture-repair-delta-v1/DELTA_V2.json"
assert sha(review_path.read_bytes()) == "7a46f7ab3b93034d87fe3f8375a1adab84c60b6c02cbf14cf195a6512162095d"
frozen_path = B / "http-architecture-preflight-v1/ROOT_REPAIR_FROZEN_V6.json"
frozen = json.loads(frozen_path.read_bytes())
assert frozen["files"] == {name: sha((H / name).read_bytes()) for name in frozen["files"]}
assert frozen["proof_sha256"] == "9f854037233c92e4b70317b95b70bc1c62e6af7d53626749bc4ac981749bfd69"
assert frozen["static_sha256"] == "7e65cc87cf5ee7b03db54923b4b2928ec70f04576166e55a9445d1ff30708c40"
actual_path = B / "PRE-P6-PAIR-A/ROOT_ACTUAL_RESULT.json"
assert sha(actual_path.read_bytes()) == "34227937c7e7b50f02db3a201fd593da6a24f7e166a7290619ba0066654d9f08"
actual = json.loads(actual_path.read_bytes())
assert actual["outcomes"] == {"failed": 1, "passed": 3224}
assert actual["identity"] == "PROVEN_CLEAN_AND_UNCHANGED" and actual["included_RAW_and_all_metadata_before_after_exact"]
assert actual["deselected"] == 0 and actual["exit"] == 1
absence = actual_path.parent / "EXACT_LABEL_ABSENCE.json"
assert not absence.exists()
absence.write_text(json.dumps({"label_filter": "label=trader.linux-gate.label=PRE-P6-PAIR-A",
    "chunk": "4c0092", "exit": 0, "stdout": "", "scope": "Exact label absence only; no removal"},
    indent=2) + "\n", encoding="utf-8", newline="\n")
wire_test = "tests/unit/domain/test_portal_pairing_wire.py"
lease_path = B / "pairing-author-v1/PAIR_FLOAT_FIXTURE_REPAIR_LEASE.json"
assert not lease_path.exists()
lease_path.write_text(json.dumps({
    "owner": "same Pair author /root/p6_acceptance_audit / Codex01a1d35d-6f16 / win-naji",
    "branch": "codex/p6-portal-pairing", "exact_file": wire_test,
    "source_before": sha((P / wire_test).read_bytes()),
    "actual_failed_result_sha256": sha(actual_path.read_bytes()),
    "failed_selector": actual["failures"][0]["id"],
    "diagnosis": "Original _frame canonical_bytes rejects native float v=1.0 before decode_request; actual decoder PairingWireError/message/redaction oracle unreached",
    "repair": "Only exact nativefloat-v malformed fixture uses independent deterministic stdlibJSON allow_nan=False; allotherfields retain originalcanonical_bytes. Constructframe BEFORE expected PairingWireError scope so decoderalone supplies rejection.",
    "fixed": "Same12paramfields/order/signature/fields9 ID/payload/assertions and allotherpassedcases; productwire/canonical andallotherfiles BYTEFIXED",
    "next": "One-file source/static/inverse/freeze then exact failedfields9 ONLY via original845 with literal parameter preflight; original3224passes reused",
    "no_runtime_cure_claim": True
}, indent=2) + "\n", encoding="utf-8", newline="\n")
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
now = (
    f"ANSWER {stamp} TO ROOT / CODEX-P5: Phase6 OPEN, sameCodex01a1d35d-6f16/win-naji. "
    "HTTP strict4 source9d473/91c2/3765 original10held; independent0f009 closed HTTP4-01/02SOURCEONLY. Rootdeclguard2 finalV6 test62ae/scope76fc/proof9f854/static2PASS7e65, nonauthor7a46CLOSED0 closes completeclassheader+exactlevel0/importaliases/noSTAR; c83e/0f originalOPEN artifacts retained. "
    "SevenownedDATAidentities/nineexactpolicyoccurrences/scanner/restrictedgrants held, alloldotherfunctions+prefixinverse exact. Old8mutanttest blockbyteexacta957 restored, sixdeclmutants separated,15Root+76HTTP=91ALLUNRUN. "
    "Originala957PG8GREEN STATIC pertainsolderguard only; correctedfinalsourcepreservedTHISCOMMIT, currentPG+healthyfirst+actualscopeNEXT. No private-stream/HTTPsend/nativepermission/waiver. "
    "Pair187 originalformal8 sourcef5d81 TERMINAL3224PASS1FAIL/CLEAN/all2503held actual34227937c7e7b50f02db3a201fd593da6a24f7e166a7290619ba0066654d9f08,2285.1s. "
    "Solefields9test fixture canonical_bytes refuses actualfloatv1.0 beforedecoder; decoderoracleUNREACHED, not productparser defect. Sameauthor RELEASED exacttest_portal_pairing_wire.py ONLY under PAIR_FLOAT_FIXTURE_REPAIR_LEASE.json: floatonly independentstdlibJSON, framebeforeexpectedscope, unchanged12payloads/order/fields9ID/assertions, allprod/otherfiles held. "
    "Source/static/inverse/freeze then literalfailedONEonly;3224passes reused. Originale62b2P2F and repaired3PASSb861 remainunchanged. "
    "NativeverdictPR189 source56f originalformal4PASS7675/CLEAN/all2498held17969e30; Auto7634/Core7699/Device3162 reused. "
    "Timers8 WIP9b3/ef083 PUBLISHED with initialstatic6RED391253, exact8repairACTIVE (genuineadminfixture/lastactivityhash/sourceeligibility/static/inverse/freezeNEXT), no runtime. "
    "CurrentSTATUSdata6 sourcefinala7d28/static95d320/132ALLUNRUN HOLD beforeRootpreservation/review/PG; priorWIPa268/239cRED kept, purefamilyUNHOOKED. CS01mixedreceiptguard/CS02singleeventstartup-versionclassifier/full22vertical remainOPEN. "
    "P5 app/IMAGE/.3maintenance leasesheld. ActualHTTP/operator/nativeUID1002-1003/Core/TLS/SSE/default/reader-release/currentdependencies/finaltrain/integratedacceptance/verifiedmerge/deploy/full6OPEN. OriginalsyncLOCK_HELD/ignoredmirrorUNCONFIRMED; no lockbreak/deletionwaiver."
)
def handoff(root, pointer=""):
    path = root / "docs/HANDOFF.md"
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=root).strip()
    raw = path.read_bytes()
    text = raw.decode("utf-8").replace("\r\n", "\n")
    parts = [p for p in text.split("\n\n") if not (p.startswith("ANSWER 2026-11-13") and "TO ROOT / CODEX-P5:" in p)]
    text = "\n\n".join(parts).replace("## Now (current entries only)\n",
        "## Now (current entries only)\n\n" + now + pointer + "\n", 1)
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("| P6 current-device HTTP admission consumer |"):
            cells = line.split("|")
            cells[3] = " Strict4IR0fC0 +nonauthorRoot2IR7a46C0; currentV6proof9f854/static7e65,15Root+76HTTPALL91UNRUN. Actualcookie+OLDCSRF/currentNEWstoredhash, lostrawgenuineoneuse re-pair. SevenDATAidentities/nineexactcontexts/scannerunchanged. Correctedsource/currentPG/healthyfirst/new+affectedNEXT; nativeHTTP/Core/TLS/SSE/default/full6OPEN. " + pointer
            lines[i] = "|".join(cells)
        elif line.startswith("| P6 portal operator pairing Unix transport |"):
            cells = line.split("|")
            cells[3] = " Sourcef5d81 originalformal8actual3224PASS1FAIL/CLEAN/all2503held342279; fields9fixturefloatserializationfailsBEFOREdecoderoracle. SameauthorLEASED exactwiretest1 FLOATONLYindependentJSON/framebeforeexpectedscope, same12payloads/ID/assertions/productfixed. Static/inverse/freeze+failedONEonlyNEXT,3224passedreused. Native/operator/default/full6OPEN. "
            lines[i] = "|".join(cells)
    text = "\n".join(lines) + "\n"
    text = text.replace("## ملخص للمستخدم (Arabic summary for the user)\n",
        "## ملخص للمستخدم (Arabic summary for the user)\n\n- اجتاز سجل نتيجة المزوّد٧٦٧٥ اختبارًا. انتهى نطاق الاقتران بـ٣٢٢٤ نجاحًا وإخفاق تجهيز حالة واحدة قبل المفكّك؛ حُجز تصحيحها والتحقق منها وحدها. تصحيح حماية الطلبات اجتاز مراجعة المصدر وفحصه الثابت، واختباراته٩١ باقية. الربط والتشغيل على الراوتر والقبول الكامل للمرحلة٦ باقية.\n", 1)
    tmp = path.with_name(".HANDOFF.http-decl-pair-float.tmp")
    assert not tmp.exists()
    tmp.write_text(text, encoding="utf-8", newline="\n")
    assert path.read_bytes() == raw
    os.replace(tmp, path)

assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=H).strip()
handoff(H)
rules = H / "AGENTS.md"
raw = rules.read_bytes()
rules.write_text(raw.decode("utf-8").replace("\r\n", "\n") +
    "\n- A pinned closed declaration includes its complete class header and the actual defining import: decorators, keywords and type parameters stay empty, import level/module/name/alias are exact, and wildcard or duplicate binders refuse. Independent binder controls remain separate when needed to satisfy existing complexity limits; no lint/scanner waiver.\n",
    encoding="utf-8", newline="\n")
ledger = H / "docs/spec/mistakes-ledger.md"
raw = ledger.read_bytes()
ledger.write_text(raw.decode("utf-8").replace("\r\n", "\n") + """

### 2026-11-13 Root / Phase6: complete declaration and import identity for exact HTTP DATA grants

Independent0f009 found missing WriteMethod ClassDef decorators/keywords/type_params and duplicate foreign aliases. Root's finite declaration guard fixes those while retaining the original valid StrEnum imports in both policy modules; a host positive refusal caught the security module's legitimate AdmissionReason import before tests, retained binders-context-refusal-v2. Independentc83e then identified relative-import level and ignored wildcard aliases as the same defining-binder gap. Final V6 pins level0/module/name/asname and refuses wildcard imports, plus complete class headers/named rebinding. Seven row identities/nine actual policy contexts and original scanner/restricted grants are unchanged. The original eight mutation controls are whole-byte exact to a957 and six new declaration controls are separate, meeting original complexity rules. All old other function ASTs and complete original module prefix inverses remain exact. Ruff complexity/Mypy annotation/preparation quoting refusals are retained static-v2/v3/v5/HOST_PROOF_V5_ORCHESTRATION; no source gate/test/deploy readiness followed those failures. Final Root proof9f854/static7e65 pass SOURCEONLY; nonauthor7a46 closes the delta, reusing independent0f strict4 acceptance. All91 HTTP+architecture cases remain runtimeUNRUN; actual native peers/HTTP/Core/TLS/SSE/default/final acceptance remainOPEN.
""", encoding="utf-8", newline="\n")
assert frozen["files"] == {name: sha((H / name).read_bytes()) for name in frozen["files"]}
subprocess.run(["git", "add", "--", *frozen["files"], "AGENTS.md", "docs/spec/mistakes-ledger.md", "docs/HANDOFF.md"], cwd=H, check=True)
subprocess.run(["git", "commit", "-m", "Pin complete HTTP vocabulary declarations and defining imports"], cwd=H, check=True)
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=H, text=True).strip()
tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=H, text=True).strip()
subprocess.run(["git", "push", "origin", "codex/p6-portal-request-admission"], cwd=H, check=True)
(B / "http-architecture-preflight-v1/ROOT_DECL_REPAIR_SOURCE_COMMIT.json").write_text(json.dumps({
    "head": head, "tree": tree, "git_metadata_count": 2503,
    "source": frozen["files"], "review_sha256": sha(review_path.read_bytes())
}, indent=2) + "\n", encoding="utf-8", newline="\n")
for root, branch in [(P, "codex/p6-portal-pairing"), (R, "main")]:
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    handoff(root, " HTTPsourcehead" + head + ". ")
    subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "Record closed HTTP source review and measured Pair fixture repair"], cwd=root, check=True)
    subprocess.run(["git", "push", "origin", branch], cwd=root, check=True)
print("HTTP_DECL_REPAIR_AND_PAIR_FLOAT_LEASE_PUBLISHED", head, tree, flush=True)
