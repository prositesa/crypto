"""Retain the first bounded refusal and make the literal pin a direct owner-scope assertion."""

import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-phase-join-01a20b61"
A = C / ".cache/integration/p6-phase-join-01a20b61/rss-bounded-static-7e6c"
O = C / ".cache/integration/p6-completion-driver-01a20b61/rss-pin-repair-v2"
HEAD = "7e6c3ffa6d8d61d6e576e802e06cc7282da6b076"
FIXTURE = "tests/unit/deploy/test_brain_spawn_helper.py"
CONSUMER = "scripts/linux_si9_root_control.py"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*args):
    return subprocess.check_output(["git", "-C", str(R), *args])


assert git("rev-parse", "HEAD").decode().strip() == HEAD and not git("status", "--porcelain")
result = json.loads((A / "PROCESS.json").read_bytes())
assert result["terminal"] and result["exit"] == 1 and result["source_unchanged"] and result["tool_unchanged"]
text = (A / "stdout.txt").read_text(encoding="utf-8")
failures = [line[3:] for line in text.splitlines() if line.startswith(" - ")]
assert len(failures) == 1 and "test_brain_spawn_helper.py:3093: unpinned subject constant" in failures[0]
mypy = Path(next(line.removeprefix("MYPY-COMPLETE-REPORT ") for line in text.splitlines() if line.startswith("MYPY-COMPLETE-REPORT ")))
assert "Success: no issues found in 2 source files" in (mypy / "stdout.txt").read_text(encoding="utf-8")
payload = {name: (A / name).read_bytes() for name in ("COMMAND.json", "PROCESS.json", "SOURCE-BEFORE.json", "SOURCE-AFTER.json", "stdout.txt", "stderr.txt")}
payload["complete-mypy/stdout.txt"] = (mypy / "stdout.txt").read_bytes()
payload["complete-mypy/stderr.txt"] = (mypy / "stderr.txt").read_bytes()
archive = A / "BOUNDED-STATIC-FIRST-RED.zip"
with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as zipped:
    for name, raw in payload.items():
        zipped.writestr(name, raw)
with zipfile.ZipFile(archive) as zipped:
    assert len(zipped.namelist()) == len(set(zipped.namelist())) == 8 and zipped.testzip() is None
    assert all(zipped.read(name) == raw for name, raw in payload.items())
O.mkdir(parents=True, exist_ok=False)
before = (R / FIXTURE).read_bytes()
consumer_before = (R / CONSUMER).read_bytes()
assert sha(before) == "3988afb01db0192c41c3346cd9477d460391f620d73981d21efd54069f0573b7"
assert sha(consumer_before) == "c635ba351196ed364a1fa06a26c600f8f08ee5b4a15040f8e071f755a0143db1"
nested = b'        assert helper.RSS_CAP_BYTES == 1_610_612_736\n'
direct = b'    assert helper.RSS_CAP_BYTES == 1_610_612_736\n'
entry = b'    assert connection.getsockname() == str(HELPER_SOCKET)\n'
assert before.count(nested) == before.count(entry) == 1
after = before.replace(nested, b"", 1).replace(entry, entry + direct, 1)
assert after.replace(direct, b"", 1).replace(b'    if case.scenario == "S20":\n', b'    if case.scenario == "S20":\n' + nested, 1) == before
old = b'B6_FIXTURE_SHA256 = "' + sha(before).encode() + b'"'
new = b'B6_FIXTURE_SHA256 = "' + sha(after).encode() + b'"'
assert consumer_before.count(old) == 1
consumer_after = consumer_before.replace(old, new, 1)
assert consumer_after.replace(new, old, 1) == consumer_before
old_assertions = Counter(ast.dump(node) for node in ast.walk(ast.parse(before)) if isinstance(node, ast.Assert))
new_assertions = Counter(ast.dump(node) for node in ast.walk(ast.parse(after)) if isinstance(node, ast.Assert))
assert old_assertions == new_assertions and sum(old_assertions.values()) == 386
function = next(node for node in ast.parse(after).body if isinstance(node, ast.FunctionDef) and node.name == "helper_connection")
pin = ast.parse("assert helper.RSS_CAP_BYTES == 1610612736").body[0]
assert sum(ast.dump(statement) == ast.dump(pin) for statement in function.body) == 1
for name, raw in ((FIXTURE, before), (CONSUMER, consumer_before)):
    saved = O / "before" / name
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_bytes(raw)
(R / FIXTURE).write_bytes(after)
(R / CONSUMER).write_bytes(consumer_after)
assert set(git("diff", "--name-only").decode().splitlines()) == {FIXTURE, CONSUMER}
proof = {"status": "DIRECT_FUNCTION_SCOPE_RSS_PIN_CORRECTION_STATIC_PENDING", "before_head": HEAD,
         "source_claim": "e146b864761a0eac099968eeaf621f87191eb068", "claim_sync_terminal_LOCK_HELD": 91411,
         "initial_bounded_RED_archive_sha256": sha(archive.read_bytes()), "initial_bounded_failures": failures,
         "root_cause": "self_oracle_guard reachable_direct requires parents[assert] is function scope; a dynamic S20 If pin is not credited",
         "guard_changed_or_waived": False, "all385_original_assertions_plus_same_new_pin_AST_held": True,
         "direct_assert_after_original_Root_UID_and_socket_guards_before_helper_execution": True,
         "whole_file_inverse_held": True, "runtime_or_native": False,
         "files": {FIXTURE: {"before_sha256": sha(before), "after_sha256": sha(after)}, CONSUMER: {"before_sha256": sha(consumer_before), "after_sha256": sha(consumer_after)}},
         "build174_disjoint_same_two_paths_no_rebuild": True, "next": "Official bounded static repairbase17bf, then RETURN2 and SAME RSS+R8 review once"}
raw = (json.dumps(proof, indent=2, sort_keys=True) + "\n").encode()
(O / "SOURCE-GUARD.json").write_bytes(raw)
row = (
    "- **P6-RSS-PIN-FIRST-BOUNDED-REFUSAL-AND-DIRECT-SCOPE-CORRECTION-20261125:** First bounded7e6/base17bf was RED1 at the new nested pin, despite Mypy2/fence0; archive " + sha(archive.read_bytes())
    + ". Actual unchanged self_oracle_guard reachable_direct credits only a direct scope-body assertion, not a dynamic S20 child. Move the SAME1610612736 pin after original RootUID/socket assertions before helperexecution; all385 original assertions plus same new pin AST held, wholeinverse exact; update only B6_FIXTURE_SHA256 to " + sha(after)
    + ". Guard/sourceproof " + sha(raw) + "; no guard waiver, production cap/deadline/native change or rebuild174. Claim e146/sync91411 still covers exactly2 paths. Next boundedstatic then RETURN2; SAME review waits actualRSS+R8 union, protected11/whole B/A/native/phase/release/deploy remain OPEN.\n\n"
)
handoff = R / "docs/HANDOFF.md"
handoff.write_bytes(row.encode() + handoff.read_bytes())
lessons = R / "docs/spec/lessons.md"
text = lessons.read_text(encoding="utf-8")
old_sentence = "Read the actual original cap expression, assert its independent literal in the same consuming scope, retain every old peak/cleanup/security assertion, and update only the declared fixture-hash consumer."
new_sentence = "Read the actual original cap expression and the guard's pin-credit contract: reachable_direct requires a direct function-body assertion before an evident unconditional stop, so the first nested S20 pin remained RED1. Put the same literal after original Root admission guards and before execution; retain every old peak/cleanup/security assertion and update only the declared fixture-hash consumer."
assert text.count(old_sentence) == 1
lessons.write_text(text.replace(old_sentence, new_sentence, 1), encoding="utf-8", newline="\n")
ledger = R / "docs/spec/mistakes-ledger.md"
text = ledger.read_text(encoding="utf-8")
needle = "The existing self_oracle guard is the automated guard; no suppression or duplicate rule."
assert text.count(needle) == 1
addition = " First bounded7e6/base17bf stayed RED1 because the new equality assertion was inside dynamic S20; Mypy2 and fence0 passed. Read the unchanged reachable_direct contract, preserve that refusal and move the identical assertion into the direct function body after original RootUID/socket guards and before helper effects. All386 assertion ASTs remain, including the one independent pin; only its position and exact fixture consumer digest change."
ledger.write_text(text.replace(needle, needle + addition, 1), encoding="utf-8", newline="\n")
git("diff", "--check")
print(json.dumps({"source_guard_sha256": sha(raw), "first_bounded_archive_sha256": sha(archive.read_bytes()), "fixture_after_sha256": sha(after), "consumer_after_sha256": sha(consumer_after)}))
