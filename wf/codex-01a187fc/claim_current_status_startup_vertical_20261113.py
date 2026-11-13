"""Claim the required paired STARTUP producer and exact disjoint source ownership."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113"
addendum_path = B / "startup-status-review-v1/STARTUP_ONLY_VERTICAL_LEASE_ADDENDUM_V1.json"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha(addendum_path.read_bytes()) == "c70a61bc14fdc9fbd1c919654ff2da10137a3d6cfd32c91aeaccbb5a2e16039e"
a = json.loads(addendum_path.read_bytes())
for name, expected in a["effective_scope"]["plan_pins"].items():
    assert sha((R / name).read_bytes()) == expected
scope = a["conditional_exact_lease"]
assert len(scope["all20"]) == len(set(scope["all20"])) == 20
branch = "codex/p6-current-status-startup"
W = R / ".claude/worktrees/p6-current-status-startup"
base = "4a85291eb528a9ac8c8a77edcf2fe644fa5b62f7"
assert not W.exists()
assert subprocess.run(["git", "show-ref", "--verify", "--quiet", "refs/heads/" + branch], cwd=R).returncode == 1
subprocess.run(["git", "-c", "core.fsmonitor=false", "worktree", "add", "-b", branch, str(W), base],
    cwd=R, check=True, stdout=subprocess.DEVNULL)
assert not subprocess.check_output(["git", "status", "--porcelain"], cwd=W).strip()
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
E = B / "startup-vertical-source-lease-v1"
assert not E.exists()
E.mkdir()
core_runner = scope["Core5_pre_Homes"] + scope["Runner2_pre_Homes"]
safe_box = scope["SafeBox10_pre_Homes"]
root_paths = scope["final_Core_hooks_default2"] + [scope["future_Homes_parser1"]]
assert not set(core_runner) & set(safe_box)
assert not set(core_runner + safe_box) & set(root_paths)
claim = {
    "utc": stamp, "task": "P6 genuine current-account STARTUP STATUS paired vertical",
    "owner": "Root Codex01a1d35d-6f16 / existing Phase6 continuation / win-naji",
    "branch": branch, "worktree": str(W), "base": base,
    "effective_owner": "Existing Phase6 B6/B7 and AMENDMENT6; current-status prerequisite, not later-phase expansion",
    "plan_pins": a["effective_scope"]["plan_pins"], "selected_contract_sha256": sha(addendum_path.read_bytes()),
    "selected_contract": {
        "component": a["component_contract"],
        "ABI": a["strict_closed_ABI"],
        "STARTUP_attempt": a["CS02_exclusive_STARTUP_attempt"],
        "consumer_census": a["CS01_actual_consumer_audit"],
        "cancel_debt": a["cancel_and_debt"],
        "same_pin_notification": a["same_pin_Timer_coordination"],
    },
    "ownership": {
        "CoreRunner_author": {"agent": "/root/p6_transport_continuation", "production": core_runner,
            "tests": scope["pre_Homes_tests4"][:2]},
        "SafeBox_author": {"agent": "/root/canary_context_author", "production": safe_box,
            "tests": scope["pre_Homes_tests4"][2:]},
        "Root_serialized_final": {"production": root_paths, "tests": [scope["final_Root_test"]]},
        "Root_serialized_metadata": ["src/trader_safebox/data/MANIFEST.toml"],
    },
    "before": {name: sha((W / name).read_bytes()) if (W / name).exists() else None
               for name in scope["all20"] + scope["new_tests5"] + ["src/trader_safebox/data/MANIFEST.toml"]},
    "dependency_integration_before_author_release": {
        "DATA": base,
        "timers": "a4d015b14ac988c4093865fe97a0f0da5c77ed9c",
        "rule": "Ordinary dependency merge, retain both parents/source bytes, resolve only shared docs; no main merge or inherited whole gate",
        "timer_status": "Source delta C030f449; currentPGGREEN4, repaired1 runtime still pending; retained failures do not disappear",
    },
    "fixed": [
        "RootPolicy23f70/spawn5b73 and existing helper_version2 CALL/STATUS selector-only payload, same exact AccountContext",
        "Completed wire/IDs/DATA tests and all original v1+completedv2 codec functions",
        "All app.py/Dockerfile/build_image_context/supervisor_image/.dockerignore, P5 primary/HTTP/IMAGE source outside exact20",
        "All old tests except separately proven required companion changes; no source outside exact20/new5/serializedmetadata without exact claim",
    ],
    "activation_limit": "Pre-Homes17 cannot publish/execute new family until final paired3, real owned directories/mount/default/cohort and authoritative qualification. Source development is authorized, native/paid/deploy/RouterOS is not.",
    "ROOT_existing_ownership": "Continuation of retained Phase6 Root43 lease (HANDOFF helper known-no-start) for server/brain/Homes; P5 active app/IMAGE/native maintenance files remain untouched. Final3 serialized Root-only, no author edits yet.",
    "VERSION": "HELD separate genuine approved old/new classifier/retirement source; initial seed is STARTUP/UNKNOWN only",
    "next": "Publish claim on branch+canonical, ordinary-integrate exact timers dependency, freeze source inputs, then release disjoint CoreRunner7 and SafeBox10 authors",
}
(E / "CLAIM.json").write_text(json.dumps(claim, indent=2) + "\n", encoding="utf-8", newline="\n")
row = "| P6 genuine current-account STARTUP STATUS vertical |"
now = (
    f"ANSWER {stamp} TO ROOT / CODEX-P5: CLAIM BEFORE SOURCE genuineSTARTUPcurrentSTATUS20/new5/serializedMANIFEST1, "
    "RootCodex01a1d35d-6f16/win-naji branchcodex/p6-current-status-startup/baseDATA4a852. "
    "Effectivebrain0b990/P78ec553/SI7298 unchanged; selectedexactcontractc70a61bc/CLAIM.json in startup-vertical-source-lease-v1. "
    "CoreRunner7 transport andSafeBox10 canaryauthor DISJOINT, finalCorehooksserver+brain/Homes3 ROOTSERIALIZED only underexistingRoot43continuation; P5app/IMAGE/.3maintenance held. "
    "No authorrelease untilordinaryTimerdependencya4d015 merge/sourceinputsheld. DATA7originalformal17PASS8907/CLEAN259c reused, newproducerUNIMPLEMENTED. "
    "CS01bothfamilies sharedcapacity/retire/install/stop+typedreceipt/exactprobe-pointer beforepublication; CS02singleactualSTARTUPkeyreservedbeforeawait/no remint, VERSIONHELD. "
    "Protectedclosed16context/RPC2/exactstableinstallationformula selected fromc70; no fakeSID/HUMAN/credentialreader/Ready/model/activation/newbroker/grants. "
    "RootPolicy23f70/spawn5b73/helperpayload/AccountContext fixed; completedDATAcodecsheld exceptadditiveBindingV2/Port. "
    "PreHomes17 unhooked untilpairedfinal3+actualdirs/mount/default/cohort/acceptance; sourceclaim is no native/paid/deploy/RouterOS or full6acceptance."
)
for root, target_branch in [(W, branch), (R, "main")]:
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    p = root / "docs/HANDOFF.md"
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=root).strip()
    original = p.read_bytes()
    text = original.decode("utf-8").replace("\r\n", "\n")
    marker = "## Now (current entries only)\n"
    assert text.count(marker) == 1 and row not in text
    if root == W:
        paragraphs = [part for part in text.split("\n\n") if not (part.startswith("ANSWER 2026-11-13") and "TO ROOT / CODEX-P5:" in part)]
        text = "\n\n".join(paragraphs).replace(marker, marker + "\n" + now + "\n", 1)
    else:
        own = [part for part in text.split("\n\n") if part.startswith("ANSWER 2026-11-13") and "TO ROOT / CODEX-P5:" in part]
        assert len(own) == 1
        text = text.replace(own[0], own[0] + " CLAIMEDgenuineSTARTUP20/new5/MANIFEST1 BEFORE SOURCE oncodex/p6-current-status-startup/base4a852, c70selectedcontract/effectivephase6held. DisjointCoreRunner7/SafeBox10 +Rootserializedfinal3, dependencymergea4dNEXTbeforeauthors. SOURCEUNIMPLEMENTED/pre17UNHOOKED/VERSIONHELD; P5app/IMAGE/.3leasesheld/no nativeorphasegrant.", 1)
    lines = text.splitlines()
    idx = next(i for i, line in enumerate(lines) if line.startswith("| P6 current-account STATUS v2 paired DATA |"))
    lines.insert(idx + 1, row + " RootCodex01a1d35d-6f16 / CoreRunnertransport7 +SafeBoxcanary10 +Rootfinal3 / win-naji; codex/p6-current-status-startup | CLAIMEDexact20/new5/MANIFEST1/c70/baseDATA4a852 before source. Rootordinarydependencymergea4d/sourcefreeze thenauthorreleaseNEXT. SOURCEUNIMPLEMENTED/pre17UNHOOKED/finaldirs-default-native/VERSION/full6OPEN. |")
    text = "\n".join(lines) + "\n"
    tmp = p.with_name(".HANDOFF.startup20-claim.tmp")
    assert not tmp.exists()
    tmp.write_text(text, encoding="utf-8", newline="\n")
    assert p.read_bytes() == original
    os.replace(tmp, p)
    subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "Claim genuine startup STATUS vertical and disjoint source ownership"], cwd=root, check=True)
    subprocess.run(["git", "push", "-u", "origin", target_branch], cwd=root, check=True)
print("GENUINE_STARTUP20_CLAIM_PUBLISHED_SOURCE_UNCHANGED")
