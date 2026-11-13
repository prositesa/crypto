"""Record exact new verdict results, Pair preflight, and strict HTTP repair lease."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/early-portal-20261113"
V = R / ".cache/p6-full-closure/canary-verdict-20261113"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
review = B / "http-admission-review-v1/INDEPENDENT_HTTP4_SOURCE_REVIEW_V1.json"
assert sha(review.read_bytes()) == "3a2bbfc23260db53dbf46945b345c5ba8a37f8b647b28eaa3dfdba8e41260f55"
v37_path = V / "DIAG-P6-VERDICT-NEW37-A/ROOT_ACTUAL_RESULT.json"
v37 = json.loads(v37_path.read_bytes())
assert v37["head"] == "56f48ce1d488b1da9b4e7c564792459ff12cb08e"
assert v37["outcomes"] == {"passed": 37} and v37["exit"] == 0 and v37["deselected"] == 0
assert v37["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
assert v37["included_RAW_and_all_metadata_before_after_exact"]
v37_sha = sha(v37_path.read_bytes())
pg_path = B / "pair01-02-repair-pregate/RESULT.json"
pg = json.loads(pg_path.read_bytes())
assert pg["head"] == "f5d81f24016137adc6ce349e03ec8f09f93d58f9"
assert pg["exit"] == 0 and len(pg["actual_affected_paths"]) == 8
assert pg["included_RAW_and_all_metadata_before_after_exact"] and pg["git_metadata_count"] == 2503
pair_review = B / "pairing-review-v1/pair01-02-repair-v1/INDEPENDENT_SOURCE_REVIEW.json"
assert sha(pair_review.read_bytes()) == "c6896b9526c26c1f76ac537f42f8e8b957c08bf3084f4bf8fbeb213aa01a4458"
absence = v37_path.parent / "EXACT_LABEL_ABSENCE.json"
assert not absence.exists()
absence.write_text(json.dumps({
    "label_filter": "label=trader.linux-gate.label=DIAG-P6-VERDICT-NEW37-A",
    "chunk": "f26f2d", "exit": 0, "stdout": "", "scope": "Exact label absence only; no removal"
}, indent=2) + "\n", encoding="utf-8", newline="\n")
lease_path = B / "http-admission-review-v1/ROOT_STRICT_REPAIR_LEASE.json"
assert not lease_path.exists()
lease = {
    "utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "owner": "Codex01a1d35d-6f16 / same HTTP author /root/p6_acceptance_audit / win-naji",
    "branch": "codex/p6-portal-request-admission",
    "source_before": "0c8fe2b8d7433f820b4f48f3f1bb004495199514",
    "integrated_review_sha256": sha(review.read_bytes()),
    "scope": [
        "src/trader_domain/portal_http_prelude.py", "src/trader_dash/security.py",
        "tests/unit/domain/test_portal_http_prelude.py", "tests/unit/dash/test_security.py"
    ],
    "original_ten_fixed": True,
    "repair": [
        "Revalidate actual original DeviceCustody._active defining method/code/namespace and reject instance shadow before foreign calls.",
        "Revalidate the retained original _first_refusal defining code/namespace and actual authority-producing delegate chain, not only outer function identity.",
        "Withdraw Root's cookie-only lost-raw CSRF rotation proposal: ordinary rotation requires actual current cookie AND old valid CSRF through the original write checks.",
        "Lost raw CSRF uses the existing genuine operator-issued one-use re-pairing path. Initial code exchange stays the inherent L12 bootstrap.",
        "Preserve original metadata order; no fabricated expected token, READ-for-WRITE, GET mutation, kernel changes or general bypass.",
        "Meaningful controls: actual paired then revoked stored row and observed shadow/effect calls; same-object original helper code substitution; healthy restoration; absent/wrong token zero mutation and valid-token rotation/re-pair.",
    ],
    "prior_policy_source_status": "51415181 source and its unsafe lost-raw test HISTORICAL_UNQUALIFIED; all70 remain runtime UNRUN, no old failing runtime claimed.",
    "root_scanner_integration": "Root owns later exact architecture policy-data integration without scanner/gate waivers.",
    "next": "Source/static/inverse/freeze then one independent integrated delta, source preflight, healthy-first and actual affected checks.",
    "no_phase_acceptance": True,
}
lease_path.write_text(json.dumps(lease, indent=2) + "\n", encoding="utf-8", newline="\n")
now = (
    f"ANSWER {lease['utc']} TO ROOT / CODEX-P5: Phase6 OPEN, sameCodex01a1d35d-6f16/win-naji. "
    f"Nativeverdict56f sourceIR8324CLOSED0/PGGREEN4/all2498: healthy2PASS1a154 plus remaining37PASS/CLEAN actual{v37_sha}; 39 DISTINCT cases across two receipts, not a freshwhole39. "
    "Originalformal currentaffected4NEXT; originalreader/release/rollback/native/backoff/startup remainOPEN. "
    "Pair187 repairf5d81/b483 sourceIRc689CLOSED0/currentPGGREEN8/all2503; originalfailed2+newparentFD1NEXT only, healthy2 reused/originale62b2P2F preserved. "
    "HTTP4 integratedsource3a2bOPEN2: actual_active delegate/instance shadow and same-original_first_refusal code are unpinned; broadFN2/retainedCSRF rule has no lost-raw-cookie-only exception. "
    "Root WITHDRAWS its former engineering exception; source5141/0c8fe+unsafeoldtest HISTORICAL_UNQUALIFIED, never runtime/native/deploy acceptance. "
    "SameHTTPauthor RELEASED exact4 original10fixed under ROOT_STRICT_REPAIR_LEASE.json: direct authority delegate guards plus strict actualcurrentcookie+oldvalidCSRF for rotation; missingraw uses genuineoneuse re-pair, initialcodeexchange only inherentbootstrap. "
    "No new user decision or permission question; comply with existingFN2. New real-source/zeroeffect/restoredhealthy controls, oldwrongpolicytest corrected explicitly; all70 originally UNRUN. "
    "Source/static/freeze then independentdelta/preflight/healthyfirst/actualscope. Root owns exact necessary architecture policy-data delta, no scanner/gate waiver. "
    "Read-only current-accountSTATUS22path proposalbc000495 independentcontractreview assigned existingCore reviewer; no newsource/leases yet, Rootexecutorheld. "
    "P5 app/IMAGE/.3maintenance leases held; Auto7634/Core7699/Device3162 reused; TLS/Core/SSE/default/finaltrain/native/integratedacceptance/verifiedmerge/deploy/full6OPEN."
)
targets = [
    (R / ".claude/worktrees/p6-portal-pairing", "codex/p6-portal-pairing"),
    (R / ".claude/worktrees/p6-canary-verdict", "codex/p6-canary-verdict"),
    (R / ".claude/worktrees/p6-portal-request-admission", "codex/p6-portal-request-admission"),
    (R, "main"),
]
for root, branch in targets:
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md", "AGENTS.md"], cwd=root).strip()
    path = root / "docs/HANDOFF.md"
    before = path.read_bytes()
    text = before.decode("utf-8").replace("\r\n", "\n")
    marker = "## Now (current entries only)\n"
    arabic = "## ملخص للمستخدم (Arabic summary for the user)\n"
    assert text.count(marker) == text.count(arabic) == 1
    # These are this same P6 coordinator's superseded current paragraphs, not P5's active status.
    parts = [part for part in text.split("\n\n")
             if not (part.startswith("ANSWER 2026-11-13") and "TO ROOT / CODEX-P5:" in part)]
    text = "\n\n".join(parts).replace(marker, marker + "\n" + now + "\n", 1)
    lines = text.splitlines()
    found = set()
    for i, line in enumerate(lines):
        updates = {
            "P6 portal operator pairing Unix transport": " Sourcef5d81/b483/IRc689CLOSED0/currentPGGREEN8/2503. Olde62b2P2F retained; failed2+newparentFD1NEXT only, healthy2 reused. Actualaffected8/native1002-1003/default/full6OPEN. ",
            "P6 native durable canary verdict": f" Source56f/735e/IR8324CLOSED0/PGGREEN4/2498. Healthy2+remaining37 DISTINCT PASS/CLEAN; 37actual{v37_sha}. Formalcurrentaffected4NEXT; actualreader-release/rollback/native/backoff/startup/default/full6OPEN. ",
            "P6 current-device HTTP admission consumer": " Original5141/0c8fe HISTORICAL_UNQUALIFIED, runtime70UNRUN. IR3a2bOPEN2; sameauthorLEASED exact4/old10fixed: pin_active and_first_refusal code+delegates; rotation requires currentcookie+OLDvalidCSRF; lostraw genuineoneuse re-pair. Freeze/delta/PG/healthyfirst/actualscopeNEXT; nativeHTTP/TLS/Core/SSE/default/full6OPEN. ",
        }
        for key, value in updates.items():
            if line.startswith("| " + key + " |"):
                assert key not in found
                found.add(key)
                cells = line.split("|")
                cells[3] = value
                lines[i] = "|".join(cells)
    own_key = {"codex/p6-portal-pairing": "P6 portal operator pairing Unix transport",
               "codex/p6-canary-verdict": "P6 native durable canary verdict",
               "codex/p6-portal-request-admission": "P6 current-device HTTP admission consumer"}
    if branch in own_key:
        assert own_key[branch] in found
    text = "\n".join(lines) + "\n"
    text = text.replace(arabic, arabic + "\n- نجحت حالات سجل نتيجة الفحص الجديدة٣٩ عبر تشغيلين موثقين؛ فحص نطاقه الكامل باقٍ. إصلاح الاقتران اجتاز المراجعة والفحص السابق. سُحب اقتراح تدويرCSRF دون الرمز القديم ليلتزم بالشرط الأصلي، وأُسند التصحيح إلى صاحبه؛ لا قبول تشغيلي للمصدر السابق. الربط والتشغيل الأصلي والقبول الكامل باقية.\n", 1)
    temporary = path.with_name("." + path.name + ".strict-http-verdict37.tmp")
    assert not temporary.exists()
    temporary.write_text(text, encoding="utf-8", newline="\n")
    assert path.read_bytes() == before
    os.replace(temporary, path)
    names = ["docs/HANDOFF.md"]
    if branch == "codex/p6-portal-request-admission":
        rules = root / "AGENTS.md"
        old = rules.read_bytes()
        old_rule = "- A partial HTTP metadata prelude grants nothing. Ordinary writes consume the original current cookie and stored CSRF hash, then recheck currentness before private completion; initial pairing and token-only bootstrap remain explicit narrow routes, with one redacted refusal event and no replay after an uncertain committed response."
        new_rule = "- A partial HTTP metadata prelude grants nothing. Ordinary writes AND CSRF rotation require the original actual current cookie and old valid stored-hash CSRF, then recheck currentness before private completion. Lost raw CSRF uses genuine one-use operator re-pairing; only the required initial code exchange is bootstrap. Pin the actual authority-bearing method/helper definitions and code, reject instance delegate shadows before foreign calls, and keep one redacted refusal event with no replay after an uncertain committed response."
        rule_text = old.decode("utf-8").replace("\r\n", "\n")
        assert rule_text.count(old_rule) == 1
        rule_text = rule_text.replace(old_rule, new_rule, 1)
        tmp = rules.with_name(".AGENTS.strict-http.tmp")
        assert not tmp.exists()
        tmp.write_text(rule_text, encoding="utf-8", newline="\n")
        assert rules.read_bytes() == old
        os.replace(tmp, rules)
        names.append("AGENTS.md")
    subprocess.run(["git", "add", "--", *names], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "Record verdict controls and strict original-CSRF repair contract"], cwd=root, check=True)
    subprocess.run(["git", "push", "origin", branch], cwd=root, check=True)
print("P6_HTTP_REPAIR_RELEASED_VERDICT37_AND_PAIR_PREFLIGHT_RECORDED", v37_sha)
