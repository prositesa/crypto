"""Apply the measured RSS fixture pin and only its exact fixture-hash consumer."""

import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess


C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-phase-join-01a20b61"
O = C / ".cache/integration/p6-completion-driver-01a20b61/rss-pin-repair-v1"
CLAIM = "e146b864761a0eac099968eeaf621f87191eb068"
FIXTURE = "tests/unit/deploy/test_brain_spawn_helper.py"
CONSUMER = "scripts/linux_si9_root_control.py"


def git(*args):
    return subprocess.check_output(["git", "-C", str(R), *args])


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


assert git("rev-parse", "HEAD").decode().strip() == CLAIM and not git("status", "--porcelain")
fixture_before = (R / FIXTURE).read_bytes()
consumer_before = (R / CONSUMER).read_bytes()
assert sha(fixture_before) == "e040de0253d1a10b5fd783036b4bf3794daeaab83d07896d252cf41849b19f34"
assert sha(consumer_before) == "a8c5f9ccb5deb6e8ba8b1bfc5392d9314b42f3517e1563cf505b88232bf86909"
product = ast.parse((R / "deploy/router/brain_spawn_helper.py").read_bytes())
cap = next(node for node in product.body if isinstance(node, ast.AnnAssign)
           and isinstance(node.target, ast.Name) and node.target.id == "RSS_CAP_BYTES")
assert ast.dump(cap.value) == ast.dump(ast.parse("1536 * 1024 * 1024", mode="eval").body)
old_use = b'    if case.scenario == "S20":\n        assert result.peak_rss_bytes > helper.RSS_CAP_BYTES\n'
literal_pin = b'        assert helper.RSS_CAP_BYTES == 1_610_612_736\n'
assert fixture_before.count(old_use) == 1
fixture_after = fixture_before.replace(old_use, b'    if case.scenario == "S20":\n' + literal_pin + b'        assert result.peak_rss_bytes > helper.RSS_CAP_BYTES\n', 1)
assert fixture_after.replace(literal_pin, b"", 1) == fixture_before
pin_before = b'B6_FIXTURE_SHA256 = "' + sha(fixture_before).encode() + b'"'
pin_after = b'B6_FIXTURE_SHA256 = "' + sha(fixture_after).encode() + b'"'
assert consumer_before.count(pin_before) == 1
consumer_after = consumer_before.replace(pin_before, pin_after, 1)
assert consumer_after.replace(pin_after, pin_before, 1) == consumer_before
assertions_before = Counter(ast.dump(node) for node in ast.walk(ast.parse(fixture_before)) if isinstance(node, ast.Assert))
assertions_after = Counter(ast.dump(node) for node in ast.walk(ast.parse(fixture_after)) if isinstance(node, ast.Assert))
assert not assertions_before - assertions_after
assert sum(assertions_after.values()) == sum(assertions_before.values()) + 1
build = C / ".cache/integration/p6-sbox-build-5f05-01a20b61/applicability-17bf/CURRENT-BUILD-174-PINS.json"
assert sha(build.read_bytes()) == "859bbfb657bd68e8b4b8284a07885c618e8719abc7a3ffb58f722c701f3c6d1e"
build_pins = json.loads(build.read_bytes())["selected"]
assert len(build_pins) == 174 and not {FIXTURE, CONSUMER} & set(build_pins)
O.mkdir(parents=True, exist_ok=False)
for path, raw in ((FIXTURE, fixture_before), (CONSUMER, consumer_before)):
    saved = O / "before" / path
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_bytes(raw)
(R / FIXTURE).write_bytes(fixture_after)
(R / CONSUMER).write_bytes(consumer_after)
assert set(git("diff", "--name-only").decode().splitlines()) == {FIXTURE, CONSUMER}
proof = {
    "status": "ACTUAL_RSS_PIN_PLUS_EXACT_CONSUMER_ADOPTED_STATIC_RUNTIME_PENDING",
    "before_head_claim": CLAIM, "repair_base": "17bf27b677050d2cad122af024bd452a0dfe43f0",
    "claim_sync": {"session": 91411, "terminal_exit": 1, "LOCK_HELD_preserved": True},
    "files": {FIXTURE: {"before_sha256": sha(fixture_before), "after_sha256": sha(fixture_after)},
              CONSUMER: {"before_sha256": sha(consumer_before), "after_sha256": sha(consumer_after)}},
    "actual_original_RSS_cap_expression": "1536 * 1024 * 1024", "independent_literal_pin": 1610612736,
    "whole_file_inverse_held": True, "all_original_assertion_ASTs_held": sum(assertions_before.values()),
    "new_assertions": 1, "production_delta": "Only B6_FIXTURE_SHA256 actual fixture consumer",
    "all_other_product_deadline_native_behavior_and_guards_held": True,
    "build174_input_path_overlap": [], "build174_pins_proof_sha256": sha(build.read_bytes()),
    "rebuild": False, "runtime_or_native": False, "same_review_extension": "RSS plus subsequent returned R8 actual cohort; do not duplicate baseline31 review",
    "known_protected_two_projection_and_seven_HYG_waived": False,
}
raw = (json.dumps(proof, indent=2, sort_keys=True) + "\n").encode()
(O / "SOURCE-GUARD.json").write_bytes(raw)
row = (
    "- **P6-MEASURED-RSS-PIN-ACTUAL-REPAIR-20261125 / p6_completion_driver:** After claim e146b864 and terminal normal sync91411 LOCK_HELD, "
    "helper_connection S20 pins actual RSS_CAP_BYTES independently to literal1610612736 before its retained peak comparison; all " + str(sum(assertions_before.values()))
    + " old fixture assertion ASTs and whole-file inverse held. Only production delta is existing B6_FIXTURE_SHA256 to actual fixture " + sha(fixture_after)
    + "; source guard " + sha(raw) + ". Original cap1536MiB/value/deadlines/default/native behavior/OS/Task/IMAGE remain unchanged. "
    "Exact two changed paths are disjoint from all174 proven build inputs; no rebuild. Existing self_oracle guard caught the real new class, no waiver/new duplicate guard. "
    "Next ONE official bounded static repairbase17bf; no whole711 replay or knownbad architecture B/native. SAME review extends RSS+R8 actual cohort once after RETURN; protected11/all11+17/wholephase/finaltrain/release/deploy remain OPEN.\n\n"
)
handoff = R / "docs/HANDOFF.md"
handoff.write_bytes(row.encode() + handoff.read_bytes())
lesson = (
    "- Pin a subject constant independently before using it as a native fixture oracle (2026-11-25): full normal-main static17bf caught unpinned RSS_CAP_BYTES in S20 while strict Mypy661 and donor static30 were GREEN. "
    "Read the actual original cap expression, assert its independent literal in the same consuming scope, retain every old peak/cleanup/security assertion, and update only the declared fixture-hash consumer. "
    "Keep existing self_oracle_guard as the automated prevention; a narrow repair-base static does not promote the still-RED protected whole source, and disjoint artifact inputs do not need rebuilding.\n\n"
)
lessons = R / "docs/spec/lessons.md"
first, separator, rest = lessons.read_bytes().partition(b"\n")
lessons.write_bytes(first + separator + b"\n" + lesson.encode() + rest.lstrip(b"\n"))
ledger = R / "docs/spec/mistakes-ledger.md"
entry = (
    "## 2026-11-25 - Independent native RSS oracle and exact fixture consumer\n\n"
    "Actual full normal-main static17bf/base5c80 scanned711 files/661Python: Mypy661 and fence0 passed, but a new self_oracle finding exposed S20 comparing peak RSS against the production cap without an independent pin. "
    "Original normal RED3 is archived86924b1f, retaining both unrelated protected projection refusals. After read/claim/sync, pin only the actual1536MiB cap as1610612736 in helper_connection before its existing comparison; preserve all original fixture assertions and every other function/body byte. "
    "Refresh the sole B6_FIXTURE_SHA256 consumer to the exact changed fixture bytes; product limits/defaults/deadlines and native security behavior stay fixed. Both changed paths are disjoint from174 actual build inputs, so no rebuild is needed. "
    "The existing self_oracle guard is the automated guard; no suppression or duplicate rule. Bounded static17bf and subsequent SAME RSS+R8 actual review remain required; no knownbad architecture B/native or whole acceptance follows from this repair.\n\n"
)
first, separator, rest = ledger.read_bytes().partition(b"\n")
ledger.write_bytes(first + separator + b"\n" + entry.encode() + rest.lstrip(b"\n"))
git("diff", "--check")
print(json.dumps({"source_guard_sha256": sha(raw), "fixture_after_sha256": sha(fixture_after),
                  "consumer_after_sha256": sha(consumer_after), "assertions_held": sum(assertions_before.values()),
                  "new_assertions": 1, "build174_overlap": [], "runtime": False}))
