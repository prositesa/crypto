import concurrent.futures
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
Q = ROOT / ".cache/p6-full-closure/p5-native-order-machine-20261106"
H = ROOT / ".cache/p6-full-closure/p5-native-oms-runtime-20261104/async-engine-current-20261106/hyg2-lifetime-repair-20261106"
S = ROOT / ".cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/sbox-import-legacy-source-20261106/sf1-remedy-v2"
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
e8 = json.loads((Q / "source-ready-v2/e8-boundary-first8/RESULT.json").read_text(encoding="utf-8"))
assert e8["summary"]["steps"]["pytest-A"]["report"]["outcomes"] == {"passed": 8}
assert e8["exit"] == 0 and e8["log_sha256"] == "821aa01ef080461ce94f4d4173de63a99f8844ce98d8368cf79cc9bb9c778232"
assert sha(Q / "source-ready-v2/INDEPENDENT_E8_NARROW_BOUNDARY_REVIEW_E11.json") == "53559f84398b2261e73d7a79e7f4014a282bcb798ba205d3bf12844bb98608c8"
hyg = json.loads((H / "native-x86-8158665df/RESULT.json").read_text(encoding="utf-8"))
# The exact six-case result is independently read, not an author completion flag.
assert "0502e2924aa3c89e81b524c1656246b9eae7d77dfc89523858828d88715a4ae1" in json.dumps(hyg)
source_hyg = {
    "status": "CLOSED_BOUNDED_NONAUTHOR_SOURCE_REVIEW_ZERO_FINDINGS",
    "reviewer": "Root01a187fc / win-naji", "source": "8158665df656b7cab80d836ff6e1b1cc4b9cfade",
    "read": "Entire b603→8158 app and whole-test diff, SOURCE_READY169394, original _run AST/preservation and actual first6 result.",
    "disposition": "Actual event-loop TimerHandle holds exact lifetime while loop lives. No mutable module/class/cache registry; supervision only retains/observes, no close/reap retry, permission or deadline change. Actual closed facts cancel it. Loop closure is not successful resource retirement. Original _run and74 unrelated assertions retained; two registry observations correctly follow new ownership.",
    "tests": "First actual x86 App5+HYG1 passed6, raw0502e292; strict source/archive/image/CID proof retained by author.",
    "limits": "No current E2 composition/full-gate/factory or phase acceptance. Integrate exact parent fix into PR134 and qualify changed test inputs; preserve original1399PASS3FAIL.",
}
(H / "INDEPENDENT_HYG2_DELTA_REVIEW_ROOT.json").write_text(json.dumps(source_hyg, indent=2) + "\n", encoding="utf-8")
sf = json.loads((S / "FINAL_HANDOFF.json").read_text(encoding="utf-8"))
assert sf["new4_ordinary_x86"] == "PASS" and sf["original_log_sha256"] == "4a5ab584c0e453b6bdfc9eb9093c1026e28c700355aab4b4a31f2e61c6db6aa2"
source_sf = {
    "status": "CLOSED_BOUNDED_SOURCE_REVIEW_ZERO_REMAINING_CODE_FINDINGS_NATIVE_IMPORT_OPEN",
    "reviewer": "Root01a187fc / win-naji", "source": sf["tested_source"], "docs_head": sf["current_head"],
    "prior_review": "af5ca878 integrated21-path review retained; IMPORT-SF1-01 is now source-remedied.",
    "read": "Actual Git diff d33b→a2b of both source readers, appended three tests/four cases, wholeFileVault identity, MF301 hash-only delta and final packet/input map.",
    "disposition": "Exactly two single=False→True changes enforce literal SF1 for source primary. No vault format/backup/target overwrite change. Appended cases use actual local inode/FD plus explicit UID projection/public ciphertext DATA; no actual Root0/1010 authority is claimed.",
    "evidence": "First new4 x86 passed; source2359/ZIP831468a4 and separate physical EOL manifest held. HANDOFF-only CRLF/LF difference is explicit, reversible and unconsumed by these four controls; original failed freeze preserved. This is not a pure fullGit native acceptance claim.",
    "remaining": "Genuine private single-link source-preparation producer is missing. Actual positive Root0/1010 import, current-main dependency integration, init/pins/state_id/slot/normal startup/full gates and deployment remain open. No merge ACK.",
}
(S / "INDEPENDENT_SF1_REMEDY_DELTA_REVIEW_ROOT.json").write_text(json.dumps(source_sf, indent=2) + "\n", encoding="utf-8")
audit = json.loads((Q / "ROOT_PR_READINESS_AUDIT_UID_20261106.json").read_text(encoding="utf-8"))
gh = "C:/Program Files/GitHub CLI/gh.exe"
def current(row):
    observed = json.loads(subprocess.check_output([gh, "pr", "view", str(row["pr"]), "--repo",
        "prositesa/crypto", "--json", "number,headRefOid,isDraft,autoMergeRequest,state"], encoding="utf-8"))
    expected = "c20b0053de2330c00c3c17d6b870d33850fac953" if row["pr"] == 130 else row["head"]
    assert observed["state"] == "OPEN" and observed["headRefOid"] == expected, observed
    assert observed["isDraft"] and observed["autoMergeRequest"] is None
    return {**row, "head": expected, "source_scope": "BOUNDED_CODE_DELIVERED_FOR_GATED_TRAIN_INPUT",
        "train_inclusion_release": True, "merge_ack": False, "current_github": observed}
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
    rows = list(pool.map(current, audit["rows"]))
for row in rows:
    if row["pr"] == 130:
        row["review_evidence"] += "; actual HYG2 source8158 +Rootdelta review +native6/0502"
        row["unresolved"] = "Exact repaired source delivered; current integration/factory inputs and whole-train acceptance pending. Old1299/1399 mixed RED not relabelled."
release = {
    "status": "ROOT_ADOPTS_SCOPE_COMPLETE_CODE_CANDIDATES_FOR_CLAUDE_TRAINS_NOT_MERGE_READY",
    "owner": "Root01a187fc source releases / Claude85437152 integration trains",
    "audit_sha256": sha(Q / "ROOT_PR_READINESS_AUDIT_UID_20261106.json"),
    "rows": rows,
    "order": ["92 +95 ->127", "94 ->101; those +127 ->130", "98 +100 independent",
        "104 +105 ->107 ->108 as one cohesive admin cohort; alternatively prove complete final inclusion before closing any superseded PR",
        "103 only after current Bybit B2/B3 input qualification with Claude"],
    "conditions": [
        "These bounded PR goals have delivered code; whole-phase operational factory/wiring remains separate and OPEN.",
        "Claude may use exact listed heads as source-complete train inputs after his DB repair. No PR is merge-ready or auto-mergeable now.",
        "Per-PR MERGE ACK is still required after exact-source current gates, affected input qualification and integrated review are GREEN/closed. Source-head changes require a fresh exact-head disposition.",
        "Preserve all prior RED/unknown results. PR108 has a separate socketTimeout, not just the DB class. Any recurring failure returns to its owner; never adjust product budgets or drop oracles to pass.",
        "PR105 package changes and PR103 Bybit changes require actual dependency qualification. Do not assume old AST means unchanged behavior.",
        "PR134/135/136/48/106/128/131 and installed-role ARM work remain active/unfinished for full scope. B2/B3 belong to Claude; no Codex Bybit file edits.",
    ],
}
(Q / "ROOT_SCOPE_COMPLETE_TRAIN_CANDIDATES.json").write_text(json.dumps(release, indent=2) + "\n", encoding="utf-8")
helper = runpy.run_path(str(ROOT / ".cache/continuation-20261024/record_terminal_20261105.py"), run_name="helper")
text = (
    "Original current c460 architecture run remains RED1399PASS3FAIL. "
    "Its E8 failures now pass failed2+new6 on28e627314 (native8,821aa01e); independent narrow-boundary review53559f84 is closed. "
    "Its HYG2 parent defect is fixed on PR130 source8158665df/docs c20b0053d: native App5+HYG1 passed6 (0502e292), Root nonauthor delta review closed. "
    "All old unrelated passes are retained without replay; this is not a fresh whole architecture GREEN. "
    "Next Root integrates the exact repaired parent into active PR134, preserves both whole-test additions and rebinds the reviewed five-case peer driver to the final source. "
    "No Root peer run, full gate, factory or phase acceptance occurred. Evidence: source-ready-v2/e8-boundary-first8 plus the parent's hyg2-lifetime-repair-20261106 packet."
)
init = (
    "PR135 source a2baf577b/docs2650c4837 corrected IMPORT-SF1-01. Root and daemon now require source nlink1; format and backup mechanics remain exact. "
    "First new4 x86 controls pass (4a5ab584), and Root's nonauthor delta review is closed with no remaining code finding. "
    "The four controls are DATA/inode/FD evidence, not actual Root0/1010 import acceptance. Separate physical HANDOFF CRLF is explicit; original failed freeze is preserved. "
    "A genuine private Core single-link source-preparation producer is still missing; no source-backup deletion, real vault access or guard waiver is allowed. "
    "Current-main integration, positive native import, actual init/pins/state_id/slot/normal startup, whole gates and deployment remain open. "
    "E11 next owns read-only preflight of that real source preparation under Root's SI9 claim; no new code lease exists. "
    "Evidence: sbox-import-legacy-source-20261106/sf1-remedy-v2/INDEPENDENT_SF1_REMEDY_DELTA_REVIEW_ROOT.json."
)
runtime = (
    "PR130's actual cleanup HYG2 defect is fixed at source8158665df/docs c20b0053d. The actual service loop retains each close via one TimerHandle; no mutable global or close/reap retry. "
    "Original _run and74 non-registry assertions remain exact. Caller-release/GC and unresolved-failure retention have actual native controls. "
    "First App5+HYG1 x86 passed6 with source2116/ZIP5e20825a/image/CID held. Root nonauthor delta review is closed. "
    "Previous startup cleanup repair and bounded passes remain reusable. Current integration/full train gates, genuine production Clock/PlanInputs/SYSTEM-ALGO/E2 factory wiring and full E17 remain open. "
    "Root will merge the exact parent source into active PR134; Claude owns later MAIN trains after the database repair. No merge ACK yet."
)
queue = (
    "TO CLAUDE85437152: Root has now supplied the user-requested source-complete bounded-code list and order below. "
    "Exact heads and unresolved evidence are in .cache/p6-full-closure/p5-native-order-machine-20261106/ROOT_SCOPE_COMPLETE_TRAIN_CANDIDATES.json. "
    "These are allowed train inputs after the DB repair, not merge-ready PRs or automatic approvals. Root supplies each MERGE ACK only after exact-source current train gates/input qualification and integrated review close. "
    "Keep independent PR108 socketTimeout separate; qualify PR105 upstream deltas and PR103 after Bybit B2/B3. "
    "Claude keeps integration trains and B2/B3; Root keeps active source work and MV23. Do not repeat old whole gates that failed only on the DB class."
)
table = ["<!-- ROOT_TRAIN_CANDIDATES_BEGIN -->", "", "| PR | Exact head | Source status and dependency |",
    "|---|---|---|"]
descriptions = {
    92:"Delivered native-job owner; current train checks pending.",
    94:"Delivered admission producer; group with101.",
    95:"Delivered configuration controls; precedes127.",
    98:"Delivered gate deadline producer; preserve old RED.",
    100:"Delivered replay snapshot scope; preserve old RED.",
    101:"Delivered causal recheck; after94.",
    103:"Delivered stream lifetime; qualify current Bybit B2/B3 first.",
    104:"Delivered audit abort; group with105/107/108.",
    105:"Delivered reader snapshot; qualify upstream package deltas.",
    107:"Delivered read worker; after105, group with108.",
    108:"Delivered cohesive admin isolation; independent socketTimeout remains.",
    127:"Delivered financial owner; after92+95.",
    130:"Delivered async composition and HYG2 fix; after127+94+101.",
}
for row in rows:
    table.append(f"| {row['pr']} | {row['head'][:10]} | {descriptions[row['pr']]} No merge ACK yet. |")
table += ["", "<!-- ROOT_TRAIN_CANDIDATES_END -->"]
queue += "\n\n" + "\n".join(table)
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, encoding="utf-8").strip()
main = helper["update"](
    ROOT, head, "docs: record bounded remedies and release source candidates to Claude trains",
    [
        ("- **P5 native E2 persisted order machine CURRENT", "- **P5 native E2 persisted order machine CURRENT (Root01a187fc / win-naji; PR134 DRAFT):** " + text),
        ("| P5 native E2 persisted order machine |", "| P5 native E2 persisted order machine | Root01a187fc / win-naji; PR134 DRAFT | Original1399PASS3FAIL preserved. E8 failed2+new6 pass; parent HYG2 App5+HYG1 pass6, both source reviews closed. Integrate parent and final native peer next. Whole/factory acceptance open. |"),
        ("- **P6 SI9 authenticated initialization and recovery CURRENT", "- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc / E11 source-prep preflight / win-naji; PR135 DRAFT):** " + init),
        ("| P6 SI9 authenticated initialization and recovery |", "| P6 SI9 authenticated initialization and recovery | Root01a187fc / E11 preflight / win-naji; PR135 DRAFT | SF1 source guard fixed, new4 x86 pass and source review closed. Actual private source preparation, positive Root/1010 import, current integration/init/slot/whole acceptance remain open. |"),
        ("- **P5 E17 actual OMS engine-port runtime CLAIM", "- **P5 E17 actual OMS engine-port runtime CLAIM (Root01a187fc / UID stopped / win-naji; PR130 DRAFT):** " + runtime),
        ("| P5 E17 actual OMS engine-port runtime |", "| P5 E17 actual OMS engine-port runtime | Root01a187fc / UID stopped / win-naji; PR130 DRAFT | Source8158/docs c20b. HYG2 fixed, source review closed, first native6 pass. Bounded code delivered; current train gates and genuine operational factory remain open. No merge ACK. |"),
        ("- **ROOT priority merge queue CURRENT", "- **ROOT priority merge queue CURRENT (Root01a187fc / source releases; Claude85437152 / trains):** " + queue),
    ],
    "- ROOT تصحيحات ربط الأوامر اجتازت الثماني، وتصحيح ملكية الإغلاق اجتاز الست، وتصحيح شرط الاستيراد اجتاز أربع حالات جديدة. القوائم والترتيب وصلت لكلاودي لدفعات الفحص؛ باقي الاختبارات الفعلية والربط والنشر والقبول الكامل.",
    cleanup_root_summaries=True,
)
(Q / "REMEDIES_AND_TRAIN_CANDIDATES_RECORD.json").write_text(json.dumps({"main": main,
    "source_candidates_sha256": sha(Q / "ROOT_SCOPE_COMPLETE_TRAIN_CANDIDATES.json")}, indent=2) + "\n", encoding="utf-8")
