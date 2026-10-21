"""Read preserved source/raw files and save a bounded cache-only startup diagnosis."""

from pathlib import Path
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
RUN = ROOT / ".cache/linux-gate/R11-STAGE-A-CONFIG/run-0002"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


current_path = BASE / "stage-a-configured-risk-v1/fullgate-before.json"
prior_path = BASE / "risk-config-source-v1/fullgate-before.json"
assert digest(current_path.read_bytes()) == "733207bb761969425817241f1bcb2047aa00e8dfc66091ef491464637092291b"
assert digest(prior_path.read_bytes()) == "bc4fd9aa3b379837bb9abe83ec64f15b4dab0a34ccb4acd7ee1b41672246f859"
current = json.loads(current_path.read_bytes())
prior = json.loads(prior_path.read_bytes())
assert set(current["pins"]) == set(prior["pins"])
changed = {
    name: {"accepted0006": prior["pins"][name], "stage_a_run0002": value}
    for name, value in current["pins"].items()
    if prior["pins"][name] != value
}
assert set(changed) == {"docs/HANDOFF.md", "src/trader/admin/ctl/market_source.py", "tests/unit/ctl/test_stage_a_wiring.py"}
paths = [
    "tests/unit/ctl/test_market_loopback_hub.py",
    "tests/contract/stream/scripted_server.py",
    "src/trader/sys/marketcheck/runner.py",
    "src/trader/marketdata/session.py",
    "src/trader/marketdata/supervisor.py",
    "src/trader/marketdata/subscriptions.py",
    "src/trader/admin/ctl/market.py",
    "src/trader/admin/ctl/market_real_wiring.py",
]
source = {}
for name in paths:
    actual = digest((ROOT / name).read_bytes())
    assert actual == current["pins"][name] == prior["pins"][name], name
    source[name] = actual
node = "tests/unit/ctl/test_market_loopback_hub.py::test_the_whole_check_runs_on_the_real_stack_over_loopback_and_leaves_nothing_behind"
title = "_ test_the_whole_check_runs_on_the_real_stack_over_loopback_and_leaves_nothing_behind _"
expected = {
    "pytest-A": "439dcd3b8ab836ec49c0fa00b59dfa92b44ad5751068e9bef57e03c4e0c82584",
    "pytest-B": "7f76cefe3d23c6643c12e053001e22c34fe6caa9f4ea2aba20f1e4a8be06ea62",
}
raw = {}
for leg, fingerprint in expected.items():
    data = (RUN / (leg + ".log")).read_bytes()
    lines = data.decode("utf-8").splitlines()
    start = lines.index(title)
    end = next((n for n in range(start + 1, len(lines)) if re.match(r"^_+ .+ _+$", lines[n]) or lines[n].startswith("===")), len(lines))
    block = lines[start:end]
    errors = [line.rstrip() for line in block if line.startswith("E ")]
    actual = digest("\n".join(errors).encode("utf-8", errors="backslashreplace"))
    assert actual == fingerprint
    assert "tests/unit/ctl/test_market_loopback_hub.py:288: AssertionError" in block
    extracted = HERE / (leg + "-novel-complete-section.txt")
    extracted.write_text("\n".join(block) + "\n", encoding="utf-8")
    raw[leg] = {
        "log_sha256": digest(data),
        "node": node,
        "full_raw_E_lines_sha256": actual,
        "full_raw_E_lines": errors,
        "complete_section": str(extracted),
        "complete_section_sha256": digest(extracted.read_bytes()),
    }
record = {
    "schema": "same-r11-loopback-initial-subscription-source-raw-diagnosis-v1",
    "gate_verdict": "RED",
    "gate_acceptance_claimed": False,
    "source_freeze_sha256": digest(current_path.read_bytes()),
    "accepted0006_freeze_sha256": digest(prior_path.read_bytes()),
    "all966_pathsets_equal": True,
    "only_three_changed_paths_from_accepted0006": changed,
    "relevant_actual_sources_unchanged_from_both_freezes": source,
    "raw": raw,
    "finding": "The first fstream market SUBSCRIBE legitimately coalesces exactly the two base streams and the requested BTCUSDT 1m kline. The test incorrectly required only the first of two legal initial batches.",
    "source_chain": [
        {"path": "src/trader/sys/marketcheck/runner.py", "lines": "368-380,274-282,224-249", "fact": "Hub starts, automatic watch is disabled, listing availability is polled, then the requested watch is applied. No await proves first control delivery before watch application."},
        {"path": "src/trader/marketdata/session.py", "lines": "364-377,424-432,1104-1121,852-863,1130-1135", "fact": "Start returns when task group exists, not when data flows. Initial empty-watch plan is installed; supervisor starts runners. Later watch synchronously replans."},
        {"path": "src/trader/marketdata/supervisor.py", "lines": "1136-1144,422-428,503-515,692-705,810-821", "fact": "Runner start spawns tasks. New connections use current plan; update_plan replaces current desired. Transport open is awaited before subscriber task creation; first ledger batch uses current desired."},
        {"path": "src/trader/marketdata/subscriptions.py", "lines": "25-35,191-205,228-241,264,379-408", "fact": "Plans append watched kline to fstream universe market streams and keep canary first. Ledger batches all current additions, then LIST_SUBSCRIPTIONS. Contract requires no base-only startup handshake."},
        {"path": "tests/unit/ctl/test_market_loopback_hub.py", "lines": "229-230,280-290,312-321", "fact": "controls_of reads received strings in wire order; messages[0] is asserted. LIVE and complete socket/thread cleanup assertions occur after failing line288 and were not reached."},
        {"path": "src/trader/marketdata/session.py", "lines": "709-728", "fact": "Hub stop invokes session stop and supervisor stop; streaming metadata is cleared."},
        {"path": "src/trader/marketdata/supervisor.py", "lines": "588-609,644-650,708-711,1146-1159", "fact": "Cancellation reaps connection children, aborts sessions, marks link down, cancels and waits bounded supervisor tasks. No raw failure implicates these shutdown paths."},
        {"path": "src/trader/admin/ctl/market_real_wiring.py", "lines": "351-358", "fact": "Runtime finally stops hub then closes stream and HTTP transports."},
    ],
    "repair_recommendation": {
        "exact_future_claim_paths": ["tests/unit/ctl/test_market_loopback_hub.py"],
        "one_original_assertion_only": "Allow exactly base {mark array,tradingSession} OR that exact base plus requested btcusdt@kline_1m. No broad subset acceptance.",
        "two_added_controls": "Actual ControlLedger tests show base batch in flight followed by kline-only delta with exact independent LIST wishes, and current expanded watch present before initial batch with one exact coalesced SUBSCRIBE+LIST. Assert methods, tuples, IDs, pending and settled behavior.",
        "preserve": "All other original assertions, constants including 6s window/30s join, cleanup checks, timeouts, fake exchange behavior, production source, ledger and gate expectations remain unchanged.",
    },
    "limits": [
        "Source proves the observed first batch is legal under a permitted scheduling interleaving. Raw output contains no startup task trace proving its exact wall-clock scheduling order.",
        "No evidence relates this failure to legacy quality judgment UTC, configured-risk source mutation, native ENTRY authority or shutdown leakage.",
        "Fake serve_peer does not implement UNSUBSCRIBE semantics; this separate existing limitation did not generate the first-message assertion failure.",
        "No imports, runtime experiment, tests or tracked edits were performed for this diagnosis. Full gate remains unaccepted until a later unfiltered GREEN run.",
    ],
}
target = HERE / "source-raw-diagnosis-01a15df5-v1.json"
target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(target), "sha256": digest(target.read_bytes()), "candidate_scope": record["repair_recommendation"]["exact_future_claim_paths"]}))
