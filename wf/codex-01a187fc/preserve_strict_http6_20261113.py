"""Preserve corrected strict HTTP source and its exact architecture delta together."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-portal-request-admission"
B = R / ".cache/p6-full-closure/early-portal-20261113"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
author_path = B / "http-admission-author-v1/strict-repair-checkpoint-002-final/CHECKPOINT.json"
assert sha(author_path.read_bytes()) == "9d473d5f8ac5adab4396f7b0cad694fe5b13e0fb12c5c32bf1b0a91f690f3772"
author = json.loads(author_path.read_bytes())
four = {name: sha((W / name).read_bytes()) for name in author["files"]}
assert four == {name: row["sha256"] for name, row in author["files"].items()}
proof_path = B / "http-architecture-preflight-v1/ROOT_SOURCE_PROOF.json"
assert sha(proof_path.read_bytes()) == "cc08399ebef3180f974cc695cc689f68fc467118d9b4eeebb5b1f13ac8e661fb"
proof = json.loads(proof_path.read_bytes())
two = {name: sha((W / name).read_bytes()) for name in proof["current"]}
assert two == proof["current"]
static_path = B / "http-architecture-preflight-v1/static-v1/RESULT.json"
assert sha(static_path.read_bytes()) == "eb881ecab9b49e0f6e497ba421275eedfac9a55587ab74588e0c6f56a58360f4"
assert all(row["exit"] == 0 for row in json.loads(static_path.read_bytes())["results"])
E = B / "http-admission-current6-v1"
assert not E.exists()
E.mkdir()
frozen = {
    "utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "branch": "codex/p6-portal-request-admission",
    "source": four | two, "author_checkpoint_sha256": sha(author_path.read_bytes()),
    "architecture_proof_sha256": sha(proof_path.read_bytes()),
    "architecture_static_sha256": sha(static_path.read_bytes()),
    "distinct_grants": 7, "actual_occurrences": 9,
    "qualification": "SOURCE_STATIC_ONLY_76_AUTHOR_PLUS9_ARCHITECTURE_CASES_UNRUN",
    "historical_policy_source": "51415181/0c8fe HISTORICAL_UNQUALIFIED; unsafe old test explicitly corrected, no executed old baseline",
    "old_ten_fixed": True, "scanner_helpers_fixed": proof["scanner_helpers_unchanged"],
    "no_gate_waiver": True,
}
(E / "FROZEN.json").write_text(json.dumps(frozen, indent=2) + "\n", encoding="utf-8", newline="\n")
stamp = frozen["utc"]
base_now = (
    f"ANSWER {stamp} TO ROOT / CODEX-P5: Phase6 OPEN, sameCodex01a1d35d-6f16/win-naji. "
    "HTTP corrected source6 FROZEN http-admission-current6-v1/FROZEN.json; author4checkpoint9d473d5f/proof1981/static4PASSc26b, Rootarchitecture2proofcc083/staticPASSeb881. "
    "Actualoriginalcurrentcookie+OLDvalidCSRF mandatory before rotation, completion rechecksmetadata+NEWactualstoredhash/currentness; lostraw uses genuineoperatoroneuse re-pair, initialcodeexchange inherentL12only. "
    "Finiteactual_active/statushelper andretainedrequesthelper/code/constructor guards beforeforeigncalls, realrevokedstoredrow/sameoriginalcode/zeroeffect/restoredhealthy controls; no allheap/native claim. "
    "Old10BYTEFIXED, fiveoldtestblocks intentionallycorrected forwrongpolicy/fixture namespace restoration and fullymappedinverse; allotheroldAST held. "
    "Prior5141/0c8fe+unsafeoldtest HISTORICAL_UNQUALIFIED, original3a2bOPEN2 retained; source6 independentintegrateddelta/currentPG/healthyfirst thennecessarynew+affectedNEXT. "
    "Root exact7identityowned browsermethodDATA rows at9actualoccurrences: closedenum6 plus_initial_metadataPOST1+rotate_csrf original_ordinaryPOST1/metadataPOST1. "
    "Historical0c8 AST had7occurrences; mandatoryhostguard refused correctedsource beforestatic/tests0681, preservedcorrected-source-context-refusal; actual3calls386dcc qualified, no scanner/gate waiver. "
    "Twoexistingrawstreamidentitytests integrate sameownedrows+mandatorycontext; allotherold121? actualfunctioncount incc083/allotheroldAST/wholeprefixinverse held, actualscanner/restrictedgrants unchanged; positive+8mutant HOST_AST only. "
    "76HTTP+9architecture cases ALLUNRUN, no oldruntimeRED/cure invented. "
    "Pair187 repaired3PASSb861/IRc689/PG8; originalformalactualaffected8 RUNNING11980/PRE-P6-PAIR-A. NativeverdictPR189 healthy2+37PASS1a154/44ab/IR8324/PG4; formalactualaffected4 RUNNING39844/PRE-P6-VERDICT-A. "
    "Startup22proposal independent4c98OPEN2(CS01mixedreceiptconsumer andCS02singleattempt/startup-versionclassifier), sourceUNIMPLEMENTED. Backoff8proposal04900 pendingexactclaim/release, no sourcecredit. "
    "P5 app/IMAGE/.3maintenance leasesheld; Auto7634/Core7699/Device3162 reused. ActualHTTP/native1002-1003/Core/TLS/SSE/default/reader-release/finaltrain/integratedacceptance/verifiedmerge/deploy/full6OPEN."
).replace("allotherold121? actualfunctioncount incc083", f"allotherold{proof['old_functions'] - 2}functions")

def edit_handoff(root, branch, now, source_pointer=""):
    path = root / "docs/HANDOFF.md"
    original = path.read_bytes()
    text = original.decode("utf-8").replace("\r\n", "\n")
    marker = "## Now (current entries only)\n"
    arabic = "## ملخص للمستخدم (Arabic summary for the user)\n"
    assert text.count(marker) == text.count(arabic) == 1
    paragraphs = [p for p in text.split("\n\n") if not (p.startswith("ANSWER 2026-11-13") and "TO ROOT / CODEX-P5:" in p)]
    text = "\n\n".join(paragraphs).replace(marker, marker + "\n" + now + source_pointer + "\n", 1)
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("| P6 current-device HTTP admission consumer |"):
            cells = line.split("|")
            cells[2] = " Codex01a1d35d-6f16 / sameHTTPauthor4 + Rootarchitecture2 / win-naji; codex/p6-portal-request-admission "
            cells[3] = " Corrected6FROZEN: HTTP9d473/proof1981/staticc26b +Root2proofcc083/staticeb881. Original10fixed; actualcookie+OLDCSRF rotation/currentNEWstoredhash completion, lostraw genuineoneuse re-pair. Finiteactual_active+requestdelegatecode guards; 7DATAidentities/9strictsourceoccurrences/unchangedscanner. Old5141 HISTORICAL_UNQUALIFIED; 76+9casesALLUNRUN. Integrateddelta/currentPG/healthyfirst/new+affectedNEXT; nativeHTTP/Core/TLS/SSE/default/full6OPEN. " + source_pointer
            lines[i] = "|".join(cells)
        elif line.startswith("| P6 portal operator pairing Unix transport |"):
            cells = line.split("|")
            cells[3] = " Sourcef5d81/b483/IRc689CLOSED0/PGGREEN8/2503; actualrepaired2+newparent1 PASS3/CLEANb861. Originale62b2P2F preserved. Formalcurrentaffected8RUNNING11980/PRE-P6-PAIR-A; native1002-1003/operatorclient/default/full6OPEN. "
            lines[i] = "|".join(cells)
    text = ("\n".join(lines) + "\n").replace(arabic, arabic + "\n- حُفظ تصحيح حماية الطلبات وضوابطه المعمارية بنسخة ثابتة؛ الفحوص الثابتة ناجحة. المراجعة المستقلة وتشغيل٨٥ حالة جديدة أو متأثرة باقيان، وفحصا نطاق الاقتران وسجل المزوّدين جاريان. ربط التشغيل والراوتر والقبول الكامل باقية.\n", 1)
    tmp = path.with_name(".HANDOFF.strict-http6.tmp")
    assert not tmp.exists()
    tmp.write_text(text, encoding="utf-8", newline="\n")
    assert path.read_bytes() == original
    os.replace(tmp, path)

assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=W).strip()
assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md", "AGENTS.md", "docs/spec/mistakes-ledger.md"], cwd=W).strip()
edit_handoff(W, "codex/p6-portal-request-admission", base_now)
rules = W / "AGENTS.md"
raw = rules.read_bytes()
text = raw.decode("utf-8").replace("\r\n", "\n")
text += "\n- Before granting exact architecture vocabulary, derive occurrence counts and owning AST contexts from the FINAL corrected frozen source. A historical snapshot's count does not qualify added current-policy calls; retain its refusal, exact row identities, scanner semantics and context-expansion controls.\n"
rules.write_text(text, encoding="utf-8", newline="\n")
ledger = W / "docs/spec/mistakes-ledger.md"
raw = ledger.read_bytes()
text = raw.decode("utf-8").replace("\r\n", "\n")
old = "A partial HTTP metadata prelude grants nothing. Ordinary writes consume the original current cookie and stored CSRF hash, then recheck currentness before private completion; initial pairing and token-only bootstrap remain explicit narrow routes, with one redacted refusal event and no replay after an uncertain committed response."
assert text.count(old) == 1
text = text.replace(old, "HISTORICAL_UNQUALIFIED proposal: " + old + " Independent review3a2b found the cookie-only lost-raw rotation conflicts with unamendedFN2. Root withdrew that engineering exception; it was never runtime-qualified or deployed.", 1)
text += """

### 2026-11-13 Root / Phase6: strict original CSRF and actual authority delegate definitions

Independent integrated source review3a2b identified unpinned actual DeviceCustody._active and the same retained _first_refusal helper code, and no higher-precedence cookie-only lost-raw CSRF exception. Corrected author checkpoint9d473/proof1981/staticc26b pins the finite actual definition/delegate/constructor chain and rejects instance method shadows before foreign calls. Genuine current cookie plus OLD valid stored-hash CSRF is mandatory for rotation; completion validates the actual newly committed hash/currentness. Lost raw uses real operator one-use re-pairing. The original10 source/tests remain exact. Five old test blocks deliberately correct historical wrong-policy inputs/API and raw namespace fixture restoration; full byte inverses and all other old test ASTs are retained. Author76 cases remain UNRUN at this source commit; no executed prior RED or runtime cure is invented.

Root's exact architecture delta has seven identity-owned browser-method DATA rows at nine actual corrected-source occurrences, mandatory exact enum/policy-call context counts, and copied/foreign/additional-use controls. The original historical0c8 source had seven occurrences; the host AST guard correctly refused three current strict-policy POST calls before any test/gate, output0681 and diagnosis386dcc preserved in http-architecture-preflight-v1/corrected-source-context-refusal. Exact corrected calls are one initial metadata argument and ordinary+metadata rotation arguments. Scanner/restricted grants remain unchanged; only two existing raw-stream enforcement tests integrate these owned DATA rows with the mandatory context guard, all other old functions and original module prefix inverse held. Root proofcc083/staticeb881 are source-only, positive+8 mutant host AST checks supply no native acceptance. The initial patch-context refusal after Ruff is preserved as a host preparation event; re-read formatted text before the exact patch. All85 author+architecture cases, current pre-gate, independent integrated6 review, actual HTTP/native peers/TLS/Core/SSE/default and full Phase6 acceptance remain open.
"""
ledger.write_text(text, encoding="utf-8", newline="\n")
assert frozen["source"] == {name: sha((W / name).read_bytes()) for name in frozen["source"]}
names = [*frozen["source"], "AGENTS.md", "docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"]
subprocess.run(["git", "add", "--", *names], cwd=W, check=True)
subprocess.run(["git", "commit", "-m", "Require original CSRF rotation and pin native HTTP authority delegates"], cwd=W, check=True)
source_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W, text=True).strip()
source_tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=W, text=True).strip()
count = len(subprocess.check_output(["git", "ls-tree", "-r", "--name-only", "HEAD"], cwd=W).splitlines())
assert count == 2503
subprocess.run(["git", "push", "origin", "codex/p6-portal-request-admission"], cwd=W, check=True)
(E / "SOURCE_COMMIT.json").write_text(json.dumps({"head": source_commit, "tree": source_tree, "git_metadata_count": count,
    "frozen_sha256": sha((E / "FROZEN.json").read_bytes()), "source": frozen["source"]}, indent=2) + "\n", encoding="utf-8", newline="\n")
assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=R).strip()
assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=R).strip()
edit_handoff(R, "main", base_now, " Sourcehead" + source_commit + ". ")
subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=R, check=True)
subprocess.run(["git", "commit", "-m", "Record strict HTTP source and current Phase 6 verification"], cwd=R, check=True)
subprocess.run(["git", "push", "origin", "main"], cwd=R, check=True)
print("STRICT_HTTP6_SOURCE_PRESERVED", source_commit, source_tree, count, flush=True)
