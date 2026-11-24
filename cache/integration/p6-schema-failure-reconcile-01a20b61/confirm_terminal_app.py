"""Read the byte-pinned official Linux terminal trace; no runtime imports."""
from pathlib import Path
import hashlib
import json

O = Path(__file__).resolve().parent
log = O.parent / "p6-phase-join-01a20b61/4c-terminal-inspection-v1/pytest-B.log"
raw = log.read_bytes()
digest = hashlib.sha256(raw).hexdigest()
assert digest == "d2dc40da919baffedae64501d64c2151c2d04b287d03e4b368ae157cd2198219"
text = raw.decode()
name = "test_native_default_public_reads_survive_missing_execution_without_effect_authority"
cases = {}
for variant, line, wait in (("fresh_missing", 1374, "execution_created"), ("live_missing", 1368, "safety_requested"), ("live_pending_cancel", 1368, "safety_requested")):
    header = "_ " + name + "[" + variant + "] _"
    start = text.index(header)
    end = text.index("\n_", start + len(header))
    block = text[start:end]
    assert "tests/unit/service/test_app.py:" + str(line) + ": in case" in block
    assert "await asyncio.wait_for(" + wait + ".wait(), timeout=5)" in block
    assert "E   TimeoutError" in block
    if variant == "live_pending_cancel":
        assert "tests/unit/service/test_app.py:1482: in case" in block
        assert "E   Failed: DID NOT RAISE CancelledError" in block
    cases[variant] = {"first_test_await_line": line, "wait_event": wait, "trace": block}
out = {"status": "ACTUAL_TERMINAL_PRIMARY_APP_WAITS_CONFIRMED", "source_head": "4c2399027f0b965601146b8a547e6bbeddbb40fd", "log_sha256": digest,
       "archive_sha256": "a7d711a687e0c3972baac3bd4501970ad434ef4b0ac96d96a460850546dea8b1", "cases": cases,
       "cause": "Actual primary awaits are the two5000ms test observer waits; retained source places them after original8000ms PAPER startup. Secondary pending_cancel assertion is reached before the test called service.cancel.",
       "permitted_fix": "Only two test observer waits to FUNCTIONAL_JOURNAL_WAIT_MS/1000; all72original assertions held; no production deadline/readiness bypass."}
path = O / "actual-adoption/APP-TERMINAL-TRACE-CONFIRMATION.json"
assert not path.exists()
path.write_bytes((json.dumps(out, sort_keys=True, indent=2) + "\n").encode())
print(json.dumps({"status": out["status"], "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}))
