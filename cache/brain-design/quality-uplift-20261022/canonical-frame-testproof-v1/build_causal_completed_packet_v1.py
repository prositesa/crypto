"""Immutable completed finite7 addendum; preserve all earlier static/fresh packets."""

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
static_path, four_path = HERE / "packet.json", HERE / "fresh-four-runtime-packet-v1.json"
assert sha(static_path.read_bytes()) == "9f314a998f7ae8ba9fe836863fc4462994ffc3b99eb40e759fcdfad2c41f76c8"
assert sha(four_path.read_bytes()) == "8bb2798909c44ee3fc10cd8f8fc786be51b97a4cbc69cc80cd591eb1d0604208"
for prior in [static_path, four_path]:
    for rel, h in json.loads(prior.read_bytes())["evidence_pins"].items():
        assert sha((HERE / rel).read_bytes()) == h
author_path = HERE / "causal-seven-completed-author-audit-v1.json"
assert sha(author_path.read_bytes()) == "411b066e2854a862436eb8c173d570ea7d184b93ad9a36948da057019a8b3f4a"
author = json.loads(author_path.read_bytes())
paths = ["causal-seven-metadata-v1.json", "prepare_causal_metadata_v1.py", "run_causal_inner_v1.py", "run_causal_seven_v1.py", "causal7-metadata-completed-root-review-v1.json", "causal-runtime-root-grant-20261022.json", "audit_causal_seven_author_v1.py", "causal-seven-completed-author-audit-v1.json", "build_causal_completed_packet_v1.py", "fresh52-four-completed-root-audit.json", "fresh-four-runtime-independent-peer-r11-v1.json"]
for p in sorted((HERE / "causal-runtime/run0001").rglob("*")):
    if p.is_file():
        paths.append(p.relative_to(HERE).as_posix())
pins = {rel: sha((HERE / rel).read_bytes()) for rel in paths}
report = {
    "status": "FINITE7_COMPLETE_AUTHOR_CAUSAL_CLOSED_ROOT_AND_PEER_COMPLETED_AUDITS_PENDING",
    "original_static_packet": {"path": static_path.name, "sha256": sha(static_path.read_bytes()), "all90_original_evidence_pins_still_exact": True},
    "fresh52_four_packet": {"path": four_path.name, "sha256": sha(four_path.read_bytes()), "all66_original_evidence_pins_still_exact": True, "root_completed_review_sha256": pins["fresh52-four-completed-root-audit.json"], "peer_completed_review_sha256": pins["fresh-four-runtime-independent-peer-r11-v1.json"]},
    "metadata_recipe_sha256": pins["causal-seven-metadata-v1.json"],
    "release_sha256": pins["causal-runtime-root-grant-20261022.json"],
    "root_metadata_review_sha256": pins["causal7-metadata-completed-root-review-v1.json"],
    "author_causal_review_sha256": sha(author_path.read_bytes()),
    "observed": {"containers": 7, "single_selected_case_per_fresh_AMD64_B": True, "baseline52_rerun": False, "functional_failed_calls": 6, "survivor_passed_calls": 1, "collection_setup_teardown_errors_skip_deselect": 0, "rows": author["cases"]},
    "source_policy": "Each snapshot differs from accepted baseline24 only in the private fixture using its exact one recipe; unchanged NEWtest and every original dependency raw exact. Baseline source24 remains unchanged. No actual owner/module/init/scope, source/HF/SAME2/Git/sync/router/account/model change.",
    "causal_attribution": "Expected original first oracles verified in raw-vv/hook/JUnit, not exit1 alone. CF02 is fixed UNAVAILABLE refusal plus exact source argument change only; no downstream claims. CF03 uses original validator with only account-neutralized valid result copy and observes DID NOT RAISE. CF05 fabricated fully typed synthetic failure result is deliberate mutant fault, its zero times/hash are not facts. CF04 keeps independent BrainCallResult guard and receives zero kill credit; no second guard/assertion weakened.",
    "raw_preservation": "Complete subprocess stdout/stderr bytes, base64-decoded exact hook/JUnit bytes, source24 and control snapshots pinned percase. Large CF07 failure includes only synthetic repeated public bytes due original assertion verbosity; full raw preserved, author report stores prefix/hash rather than duplicating raw message.",
    "no_further_runtime": True,
    "scope_limit": "PRIVATE TEST FIXTURE ONLY. No mutation-score/performance/security-isolation claim. Actual B8/CFE-S01 remains NONCLEAR under original package scope. No model delivery, admission, READY/STRONG, current UTC, journal formula, risk/quorum/execution/economic authority. Root+peer completed causal audits pending.",
    "evidence_pins": pins
}
out = HERE / "causal-seven-completed-packet-v1.json"
assert not out.exists()
raw = (json.dumps(report, indent=2) + "\n").encode()
out.write_bytes(raw)
print(json.dumps({"path": str(out), "sha256": sha(raw), "evidence_pins": len(pins), "functional_failures": 6, "survivor_zero_kill": 1}))
