"""Preserve two causal resource controls before measuring unchanged production."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-portal-pairing"
B = R / ".cache/p6-full-closure/early-portal-20261113"
E = B / "pairing-author-v1/pair01-02-baseline-source-v2"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
checkpoint = E / "CHECKPOINT.json"
assert sha(checkpoint.read_bytes()) == "e27fa6d96d705d03e231d3c7b6830adc7b8b9b9d3d44c91376ba5ca0d0e8cde0"
packet = json.loads(checkpoint.read_bytes())
proof_path = E / "SOURCE_PROOF.json"
assert sha(proof_path.read_bytes()) == packet["proof_sha256"]
proof = json.loads(proof_path.read_bytes())
assert sha((R / proof["static_path"]).read_bytes()) == packet["static_sha256"]
name = "tests/unit/dash/test_pairing.py"
assert sha((W / name).read_bytes()) == packet["test_source_sha256"]
for path, pin in packet["other3_fixed"].items():
    assert sha((W / path).read_bytes()) == pin, path
for path, pin in proof["original_device5_byte_exact"].items():
    assert sha((W / path).read_bytes()) == pin, path
selectors = [
    "tests/unit/domain/test_portal_pairing_wire.py::test_pair_request_and_private_reply_are_exact_canonical_roundtrips",
    "tests/unit/dash/test_pairing.py::test_owned_endpoint_tracks_distinct_kernel_and_path_identities_and_retires",
    *[row["selector"] for row in packet["new2_selectors"]],
]
assert len(selectors) == 4
(E / "FIRST_HEALTHY_AND_BASELINE4_SELECTORS.json").write_text(json.dumps(selectors, indent=2) + "\n", encoding="utf-8", newline="\n")
utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
now = (
    f"ANSWER {utc} TO ROOT / CODEX-P5: PR187 TESTS-ONLYnew2 frozene27fa6d9/test56c3f248/staticPASS c288/proof50fe, originalproduction5df/wire290f/domain304d/base5+old51wholeAST/bytes fixed. "
    "ActualordinarySocket/TaskDATA cancellationbeforeentry andoriginalfailedserve/listenercloseforward-secondary controls; no fake UID/admission, no productionrepair or measuredRED/cure. "
    "CurrentPair53+Root9ALLUNRUN. Root currentPG then FIRST4 exactlywirehealthy1/ownedendpointhealthy1/newcausal2 onunchangedproduction before sourcefix; actual1002/1003nativepositive remainsOPEN. "
    "Pair integratedV2dde7 OPEN2 lifecycle/source-only; Root2permissiondelta source-reviewedclosed/corrected_exact1_frame1 context proof14ef, old121AST held. "
    "While Rootmeasuresbaseline, sameauthor may resume SAME savedHTTP4c205 source/statics in disjointWT; actualPairRED mustreturntopriority underitsowner. No blanketrequiredscopefreeze. "
    "Nativeverdict56f48/735e/static8PASS3840/39UNRUN undernonauthorCoreagent integratedreview, currentPG34186 running. "
    "Autoformal4PASS7634/46ec/Coreformal5PASS7699/7c948/Deviceformal6PASS3162/db5e retained; fullphase6/native/default/finaltrain/merge/deployOPEN."
)
for root, branch in [(W, "codex/p6-portal-pairing"), (R, "main")]:
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=root).strip()
    path = root / "docs/HANDOFF.md"
    before = path.read_bytes()
    text = before.decode("utf-8").replace("\r\n", "\n")
    marker = "## Now (current entries only)\n"
    arabic = "## ملخص للمستخدم (Arabic summary for the user)\n"
    assert text.count(marker) == text.count(arabic) == 1
    text = text.replace(marker, marker + "\n" + now + "\n", 1)
    lines = text.splitlines()
    indexes = [i for i, line in enumerate(lines) if line.startswith("| P6 portal operator pairing Unix transport |")]
    assert len(indexes) == 1
    cells = lines[indexes[0]].split("|")
    cells[3] = " Source4fixed55596/5df; tests-only2e27f/56c3/staticPASSc288/proof50fe original51ASTheld. V2dde7OPEN2source; currentPG thenhealthy2+new2baselineNEXT, all53+Root9UNRUN. ActualnativeUID/SSH/IMAGE/HTTP/default/full6OPEN. "
    lines[indexes[0]] = "|".join(cells)
    text = ("\n".join(lines) + "\n").replace(arabic, arabic + "\n- حُفظ ضابطا إنهاء الموارد قبل إصلاح قناة الاقتران، مع ثبات المصدر والاختبارات القديمة. البداية ضابطان للمسار السليم ثم حالتا الخلل؛ بقية متطلبات٦ مستمرة بالتوازي والقبول الكامل باقٍ.\n", 1)
    temporary = path.with_name("." + path.name + ".pairbaseline.tmp")
    assert not temporary.exists()
    temporary.write_text(text, encoding="utf-8", newline="\n")
    assert path.read_bytes() == before
    os.replace(temporary, path)
    staged = [name, "docs/HANDOFF.md"] if root == W else ["docs/HANDOFF.md"]
    subprocess.run(["git", "add", "--", *staged], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "Preserve cancelled-worker and original-primary pairing lifecycle controls"], cwd=root, check=True)
    subprocess.run(["git", "push", "origin", branch], cwd=root, check=True)
    if root == W:
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=root, text=True).strip()
        (E / "ROOT_SOURCE_FREEZE.json").write_text(json.dumps({"head": head, "tree": tree, "count": 2503, "test": packet["test_source_sha256"], "original_product_fixed": True, "baseline4": "UNRUN"}, indent=2) + "\n", encoding="utf-8", newline="\n")
        print("PAIR_BASELINE_SOURCE_FREEZE", head, tree, flush=True)
print("PAIRING_LIFECYCLE_BASELINE_PRESERVED")
