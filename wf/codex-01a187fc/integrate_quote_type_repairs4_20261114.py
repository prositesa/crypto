"""Integrate exact independently read source fixes; preserve failed qualification."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
C = R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1"
ext = lambda path: Path("\\\\?\\" + str(path))
sha = lambda value: hashlib.sha256(value).hexdigest()
D = ext(C / "genuine-quote-statistics-producer-r14-v1/default-native-consumer-v1/source-r14-v1")
N = D / "actual-safe-pg6-red35-remedy-v1"
P = ext(C / "first-unit-real-guard-account-producer-r17-v1/source9-quote-metadata-typing-r3-v1/no-helper-class-refinement-r5-v1")
S = ext(C / "genuine-native-paper-default-factory-r17-v1/source9-service-none-typing-remedy-v1")
freezes = {
    N / "SOURCE_FREEZE_OWNED_NATIVE_TEST_REMEDY_STATIC_R1.json": "0cad75dc2eaa3f0420a2626cfb7b2f21dde5ee8391e36cfebfa5abfc59d1d672",
    P / "SOURCE_FREEZE_R5.json": "907011d0c1142023bc8b5230d37794107d91f3a9dae183a6355c52cf692b6cb8",
    S / "SOURCE_FREEZE_SERVICE_NONE_REPAIR_R2.json": "5d4378a9aef658c81bb7f42ef5af06c897d80a075df0b2818c3ec1b8f35fe31b",
}
for path, expected in freezes.items():
    assert sha(path.read_bytes()) == expected
specs = [
    ("src/trader/risk/native_paper.py", N / "delivery-static-r1/src/trader/risk/native_paper.py", "4f4630bc76277b7d71e5c811347949bd260fb4382aad160f52222881ce8fbd9e", "4b1a45426825c84e5daa1d355edd7602d221e7d54552957f217aca53fc6f160c"),
    ("tests/unit/service/test_runtime_inputs.py", N / "delivery-static-r1/tests/unit/service/test_runtime_inputs.py", "7a0bb3889ac8743d6067b516faeba3ab8202e2455af1ce0d8fea5f8eed94ecd7", "cba8821069886c2e2f2c0d32d256f864523c3d9d6b9d0519fefe3a5655b0f366"),
    ("src/trader/sys/service/paper_financial_source.py", P / "TYPED_BASE_PFS.py", "bb96289abb33357656f9ecec70d70e577bcec24c59b7db5c8e5c7fa297db2be9", "bca726645edd0e0dae234333b53f4fd99d3969880944c581f75442e8723eb492"),
    ("src/trader/sys/service/paper_service.py", S / "paper_service.candidate.py.txt", "58a2b8e828d56d2de2242437bfc7e67dc8957994d1a750dd6d084a5b4788e625", "2b76491095c51a53d5abb197325e6767a3fad2e55eba83d0a8679147b34b7511"),
]
new_bytes = {}
for name, source, before, after in specs:
    assert sha((W / name).read_bytes()) == before
    raw = source.read_bytes()
    assert sha(raw) == after
    new_bytes[name] = raw
assert sha((W / "src/trader/risk/engine.py").read_bytes()) == "afa52b13059dd8652072616dbcf4117d758a7ab3a3202b0f22f1ad437eb06da3"
at = datetime.now(timezone.utc).isoformat()
evidence = {
    "at": at,
    "reviewer": "Root01a1d35d independent of all three source authors",
    "status": "DELTA_SOURCE_REVIEW_CLOSED0_TYPE_RUNTIME_PENDING",
    "full_diffs_read": True,
    "scope": "Native seven native-class refinements after same held exact-kind guards and original six-field local role annotation; PFS two new-expression refinements only; Service real None refusal; tests real Native cut conservation, actual underlying clock and symbol None guard. No old financial math/oracles/body/Root/role ABI widening.",
    "files": [{"logical": name, "before_sha256": before, "after_sha256": after} for name, source, before, after in specs],
    "original_RED": "93decafa actual35 errors4files Source6/all2591meta2590RAWheld; Native1 full14/9372 diagnostic retained",
    "rejected_PFS_variant": "R4 newhelper late-global primitive surface rejected; final907011 has NOnewhelper/default/EOFdelta",
    "prior_Service_proof": "320c CRLF/raw claim withdrawn/unqualified; exact binary2b764 used",
    "next": "One actual current canonical SafePG6 base866c/760; prior wholePG failed and Native/PFS/Service metadata dependency inputs changed for both direct consumer targets. No preliminary duplicate type4 job or skip overrides; no originalRED relabelled.",
    "derivative_preservation": "R17 producer derivative a0aed011 retains new financial observation/recovery/controls; factory Service candidate carries same actual None refusal.",
}
review = N / "ROOT_FOUR_FIXES_DELTA_SOURCE_REVIEW.json"
assert not review.exists()
review_bytes = json.dumps(evidence, indent=2).encode("utf-8") + b"\n"
updates = []
for root in (W, R):
    path = root / "docs/HANDOFF.md"
    before = path.read_bytes()
    lines = before.decode("utf-8").splitlines()
    i = next(i for i, line in enumerate(lines) if line.startswith("ANSWER ") and "Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji." in line)
    old = "Fourownedminimalrepairsready/review: Native4b1+testcba8(recovery), PFSbca7+R17a0ae(post), Service2b76+factorycarry(factoryowner). Fullcurrentqualificationnext;"
    assert old in lines[i]
    new = "FourownedminimalrepairsNOWINTEGRATEDWIP: Native4b1+testcba8, PFSbca7+R17a0ae preserved, Service2b76+factorycarry. Rootfull-diff SOURCEdeltaCLOSED0" + sha(review_bytes) + "; realnative-kind-first narrowing/native6fieldrow unchanged, no newcallback/helper/Any/cast/ignore/waiver; NEWtestcorrectNativecut+actualClock interfaces, same physical/noWorks assertions. NextONEcanonicalcurrentSafePG6base866c/760 sincewholepriorPGRED andNative/PFS/Servicemetadata inputs affectdirectconsumer targets; no extra type4 duplicate/no original35RED upgrade. "
    lines[i] = lines[i].replace(old, new, 1)
    rows = {
        "| P5 Native-owned PAPER quote consumer |": "| P5 Native-owned PAPER quote consumer | RootCodex01a1d35d / three disjoint source owners delivered / win-naji; PR181 | OriginalPG6RED35errors4files93de preserved; Native1full14/9372 held. Minimalfour source fixes4b1/cba8/bca7/2b76 integratedWIP/RootdeltaSOURCEclosed0. Next currentcanonicalstrict6/publicchecks+14newcontrols/affectedarchitecture+hardening/runtime. R17producer/defaultfactory/oldorigin debts OPEN. |",
        "| P5 first-flat native financial observation |": "| P5 first-flat native financial observation | RootCodex01a1d35d / postcommit_controls FROZEN / win-naji; PR181 | Actual4source producer+restart+4newcontrols frozen5a322, typed-base derivativea0ae preservesScope. Realpre-admission MARKET/WriterpairedFULL, oldflatrefusal/limits/oracles/ABIs fixed. Source/static only; independentwhole4review/currenttype/runtime/defaultfactory/fullacceptance OPEN. |",
    }
    for prefix, value in rows.items():
        indexes = [j for j, line in enumerate(lines) if line.startswith(prefix)]
        assert len(indexes) == 1
        lines[indexes[0]] = value
    updates.append((path, before, ("\n".join(lines) + "\n").encode("utf-8")))
    path = root / "docs/evidence/phase-5/report.md"
    before = path.read_bytes()
    text = before.decode("utf-8")
    marker = "Currentstrict6/2110SafePG base866c/760,14newcomponentcases, affectedarchitecture/hardening/runtime remain next."
    assert marker in text
    replacement = "Actual Source6 currentSafePG stopped RED35 errors in4files on e4d (93decafa; all source held); runtime14 and affected architecture/hardening were not released. Native full14-error diagnostic9372 and all prior failures are preserved. The four minimal source corrections4b1/cba8/bca7/2b76 are now integrated WIP with independent Root delta source review, pending one current canonical strict6/public qualification and runtime14. Test corrections use the actual Native financial cut and underlying clock; no invented API, timestamps or favorable defaults. Financial producer/restart4 is source-frozen with4 new controls and preserved typed-base derivative; its actual types/runtime remain open."
    updates.append((path, before, text.replace(marker, replacement, 1).encode("utf-8")))
for path, before, after in updates:
    assert path.read_bytes() == before
for name, source, before, after in specs:
    assert sha((W / name).read_bytes()) == before
review.write_bytes(review_bytes)
for name, raw in new_bytes.items():
    (W / name).write_bytes(raw)
for path, before, after in updates:
    path.write_bytes(after)
environment = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
for root in (W, R):
    paths = ["docs/HANDOFF.md", "docs/evidence/phase-5/report.md"] + (list(new_bytes) if root == W else [])
    subprocess.run(["git", "-c", "core.fsmonitor=false", "add", "--", *paths], cwd=root, env=environment, check=True)
    message = "fix: preserve native quote metadata typing and genuine test interfaces" if root == W else "docs: preserve quote typing failure and reviewed source corrections"
    subprocess.run(["git", "-c", "core.fsmonitor=false", "commit", "-m", message], cwd=root, env=environment, check=True)
    print("COMMIT", root, subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(), subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=root, text=True).strip())
print("ROOT_REVIEW", sha(review_bytes))
