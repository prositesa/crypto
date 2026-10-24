"""Build the codex_cli CLI fixture corpus (task B13) from the O2 captures and the matrix.

Reads the capture files of .cache/brain-design/captures/codex/, normalizes thread ids (the
fixture corpus forbids uuid shapes) and writes tests/fixtures/brain/codex_cli/*.json.
Run from the worktree root: python -I .cache/brain-impl/p6-codex-corpus/build_fixtures.py
"""

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CAP = ROOT.parent.parent.parent / ".cache" / "brain-design" / "captures" / "codex"
# the worktree sits at <CRYPTO>/.claude/worktrees/kimi-p6-chatgpt; parents[3] is the worktree root
CAP = Path("C:/Users/NSDAA/CRYPTO/.cache/brain-design/captures/codex")
OUT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/kimi-p6-chatgpt/tests/fixtures/brain/codex_cli")
OUT.mkdir(parents=True, exist_ok=True)

UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def section(path: str, marker: str) -> str:
    text = (CAP / path).read_text(encoding="utf-8")
    m = re.search(r"===== " + marker + r" \(\d+ bytes after redaction\) =====\n(.*?)===== ", text, re.S)
    assert m, (path, marker)
    return m.group(1).rstrip("\n")


def stream(path: str) -> list[str]:
    return [UUID.sub("<redacted:uuid>", line) for line in section(path, "stdout").splitlines()]


def sha(path: str) -> str:
    return hashlib.sha256((CAP / path).read_bytes()).hexdigest()[:16]


ROUTER_REDACTION = (
    "redacted on the router (e-mail, JWT, keys, account ids, URL query values, long token runs);"
    " thread ids normalized to <redacted:uuid> here (the corpus forbids uuid shapes)"
)
NOW = "2026-10-24T15:30:00Z"


def fx(scenario, title, provenance, source, derivation, kind, stdout, stderr=None, exit_code=0,
       signal=None, stop=None, model=None, reason=None, detail=None, quota=None, output=None,
       not_applicable=None):
    body = {
        "scenario": scenario,
        "provider": "codex_cli",
        "title": title,
        "provenance": provenance,
        "source": source,
        "derivation": derivation,
        "redactions": ROUTER_REDACTION if provenance == "CAPTURED" else "nothing to redact",
        "input": {
            "kind": kind,
            "now_utc": NOW,
            "exit_code": exit_code,
            "signal": signal,
            "stop": stop,
            "model": model,
            "stdout_lines": stdout,
            "stderr_lines": stderr or [],
        },
        "expect": {
            "reason": reason,
            "detail_code": detail,
            "quota_until_utc": quota,
            "output_json": output,
        },
    }
    if not_applicable is not None:
        body["not_applicable"] = not_applicable
    (OUT / f"{scenario.lower()}-{title.replace(' ', '-')}.json".replace("/", "_")).write_text(
        json.dumps(body, indent=1, ensure_ascii=True) + "\n", encoding="utf-8"
    )


def call_stream(lines, **kw):
    fx(kw.pop("scenario"), kw.pop("title"), kw.pop("provenance"), kw.pop("source"),
       kw.pop("derivation"), "call", lines, **kw)


ANSWER = '{"ok":true,"n":5840}'
CASE2 = stream("case2-exec-success.txt")      # the captured success call (S01)
CASE3 = stream("case3-exec-schema-unsatisfiable.txt")  # the captured schema-constrained answer (S02)
DEAD = stream("case2-exec-dead-token.txt")    # the captured dead-token call (S10)
USAGE = '{"type":"turn.completed","usage":{"input_tokens":10148,"cached_input_tokens":0,"cache_write_input_tokens":0,"output_tokens":20,"reasoning_output_tokens":0}}'
T0 = '{"type":"thread.started","thread_id":"<redacted:uuid>"}'
TURN0 = '{"type":"turn.started"}'
MSG = '{"type":"item.completed","item":{"id":"item_1","type":"agent_message","text":%s}}' % json.dumps(ANSWER)

src2 = f".cache/brain-design/captures/codex/case2-exec-success.txt (sha256 {sha('case2-exec-success.txt')}..., captured 2026-10-24)"
src3 = f".cache/brain-design/captures/codex/case3-exec-schema-unsatisfiable.txt (sha256 {sha('case3-exec-schema-unsatisfiable.txt')}..., captured 2026-10-24)"
src10 = f".cache/brain-design/captures/codex/case2-exec-dead-token.txt (sha256 {sha('case2-exec-dead-token.txt')}..., captured 2026-10-24)"
src1b = f".cache/brain-design/captures/codex/case1b-login-status-signed-out.txt (sha256 {sha('case1b-login-status-signed-out.txt')}..., captured 2026-10-24)"
src1 = f".cache/brain-design/captures/codex/case1-login-status-20261024.txt (sha256 {sha('case1-login-status-20261024.txt')}..., captured 2026-10-24)"
src5 = f".cache/brain-design/captures/codex/case5-version.txt (sha256 {sha('case5-version.txt')}..., captured 2026-10-15)"
src4 = f".cache/brain-design/captures/codex/case4-exec-invalid-flag.txt (sha256 {sha('case4-exec-invalid-flag.txt')}..., captured 2026-10-15)"

# S01: schema-valid answer (CAPTURED case2 of 2026-10-24)
call_stream(CASE2, scenario="S01", title="schema-valid-answer", provenance="CAPTURED",
            source=src2, derivation="the captured stream as it is (thread id normalized)",
            reason=None, output=ANSWER)
# S02: schema not satisfiable; codex still answers schema-VALID (CAPTURED case3)
call_stream(CASE3, scenario="S02", title="schema-constrained-anyway", provenance="CAPTURED",
            source=src3,
            derivation="the captured stream as it is (thread id normalized). The prompt asked for "
            "a 4-digit echo while the schema allowed only 0..9: codex's --output-schema enforced "
            "the schema and answered n=0, so the CLI layer sees a valid answer; the semantic "
            "mismatch is core's grounding/validation (task B2), never the CLI parser's",
            reason=None, output='{"ok":true,"n":0}')
# S03: exit 0, empty output
call_stream([], scenario="S03", title="exit-0-empty-output", provenance="SYNTHETIC",
            source="brain plan B5 matrix S03", derivation="typed minimal stream shape: no lines",
            reason="PROV.CLI_ERROR", detail="empty_stdout")
# S04: exit 0 carrying a failure
call_stream([T0, TURN0, '{"type":"turn.failed","error":{"message":"unknown"}}'],
            scenario="S04", title="exit-0-carrying-a-failure", provenance="SYNTHETIC",
            source="brain plan B5 matrix S04",
            derivation="turn.failed with exit 0: the final event names the failure",
            reason="PROV.CLI_ERROR", detail="failure_result")
# S05: an answer with a failing exit (M01)
call_stream([T0, TURN0, MSG, USAGE], scenario="S05", title="answer-with-a-failing-exit",
            provenance="SYNTHETIC", source="brain plan B5 matrix S05 (mutation M01)",
            derivation="a complete answer stream with exit 1", exit_code=1,
            reason="PROV.CLI_ERROR", detail="exit_with_answer")
# S06: answer only in free text (M04)
call_stream([T0, TURN0,
             '{"type":"item.completed","item":{"id":"item_1","type":"agent_message","text":"The answer is ok."}}',
             USAGE], scenario="S06", title="answer-only-in-free-text", provenance="SYNTHETIC",
            source="brain plan B5 matrix S06 (mutation M04)",
            derivation="the agent_message text is not the schema object",
            reason="PROV.INVALID_OUTPUT", detail="not_json")
# S07: output cut in the middle
call_stream([T0, TURN0, '{"type":"item.completed","item":{"id":"item_1","type":"agent_messa'],
            scenario="S07", title="output-cut-in-the-middle", provenance="SYNTHETIC",
            source="brain plan B5 matrix S07", derivation="a truncated final line",
            reason="PROV.CLI_ERROR", detail="stdout:NOT_JSON")
# S08: two final results
call_stream([T0, TURN0, USAGE, USAGE], scenario="S08", title="two-final-results",
            provenance="SYNTHETIC", source="brain plan B5 matrix S08",
            derivation="two turn.completed events", reason="PROV.AMBIGUOUS_OUTPUT",
            detail="two_finals")
# S09: a tool enabled or requested -> the item-type lockdown
call_stream([T0, '{"type":"item.started","item":{"id":"item_0","type":"command_execution","command":"ls"}}',
             TURN0, MSG, USAGE], scenario="S09", title="a-tool-enabled-or-requested",
            provenance="SYNTHETIC",
            source="brain plan B13 (codex lockdown: any item type outside agent_message/reasoning/error)",
            derivation="a command_execution item starts; the watch records it on sight",
            reason="PROV.LOCKDOWN_VIOLATION", detail="tool_use:command_execution")
# S10: sign-in needed, seen in a call (CAPTURED dead-token stream of 2026-10-24)
call_stream(DEAD, scenario="S10", title="sign-in-needed-seen-in-a-call", provenance="CAPTURED",
            source=src10,
            derivation="the captured stream as it is (thread id normalized); the stderr evidence "
            "(token_revoked, 'Your session has ended') stays in the capture file because its "
            "request ids are forbidden shapes here", exit_code=1,
            reason="PROV.NOT_SIGNED_IN", detail="codex_cli.text1")
# S11: sign-in needed, status (CAPTURED case1b)
fx("S11", "sign-in-needed-status", "CAPTURED", src1b,
   "the captured stderr line as the status text (on the wire it is stderr; the runner hands it "
   "to the status parser)", "status", ["Not logged in"], exit_code=1, reason="PROV.NOT_SIGNED_IN")
# S12: version mismatch (SYNTHETIC with a reason, allowed for S12)
fx("S12", "version-mismatch", "SYNTHETIC",
   "brain plan B5 matrix S12 (S12 may be SYNTHETIC)",
   "S12 may be SYNTHETIC: the pinned version with one digit up, from the captured case5 shape",
   "version", ["codex-cli 0.163.0"], reason="PROV.VERSION_MISMATCH")
# S13/S14: usage limit with/without a reset -> uncaptured for codex, so CLI_ERROR
for scenario, title, when in (("S13", "usage-limit-with-a-reset", " resets 3:45pm"),
                              ("S14", "usage-limit-without-a-reset", "")):
    call_stream([T0, TURN0, '{"type":"turn.failed","error":{"message":"usage limit reached%s"}}' % when],
                scenario=scenario, title=title, provenance="SYNTHETIC",
                source="brain plan B5 matrix " + scenario,
                derivation="a quota-looking text that NO codex capture shows: never a guessed "
                "QUOTA, CLI_ERROR (the anchored table has no codex quota row)",
                exit_code=1, reason="PROV.CLI_ERROR", detail="exit:1")
# S15: server throttle, not the limit (M31)
call_stream([T0, TURN0, '{"type":"turn.failed","error":{"message":"server is temporarily limiting requests"}}'],
            scenario="S15", title="server-throttle-not-the-limit", provenance="SYNTHETIC",
            source="brain plan B5 matrix S15 (mutation M31)",
            derivation="no codex throttle text is captured, so it is CLI_ERROR, never QUOTA",
            exit_code=1, reason="PROV.CLI_ERROR", detail="exit:1")
# S16: model id refused
fx("S16", "model-id-refused", "SYNTHETIC", "brain plan B5 matrix S16",
   "a model of another family, offered to the codex grammar", "model", [], model="gemini-3-pro",
   reason="PROV.MODEL_REJECTED")
# S17: overloaded
call_stream([T0, TURN0, '{"type":"turn.failed","error":{"message":"overloaded"}}'],
            scenario="S17", title="overloaded", provenance="SYNTHETIC",
            source="brain plan B5 matrix S17",
            derivation="no codex overloaded signal is captured (no 529 mapping), so CLI_ERROR",
            exit_code=1, reason="PROV.CLI_ERROR", detail="exit:1")
# S18-S21: the runner's own stops
for scenario, title, stop, reason in (
    ("S18", "the-runners-deadline", "TIMEOUT", "PROV.TIMEOUT"),
    ("S19", "cancelled-by-core", "CANCELLED", "PROV.CANCELLED"),
    ("S20", "over-the-memory-cap", "RSS_LIMIT", "PROV.RESOURCE_LIMIT"),
    ("S21", "over-the-output-cap", "OUTPUT_LIMIT", "PROV.OUTPUT_TOO_LARGE"),
):
    call_stream([T0, TURN0], scenario=scenario, title=title, provenance="SYNTHETIC",
                source="brain plan B5 matrix " + scenario,
                derivation="the runner's stop, reported with a partial stream", stop=stop,
                reason=reason, detail="runner:" + stop)
# S22: binary cannot be executed
call_stream([], scenario="S22", title="binary-cannot-be-executed", provenance="SYNTHETIC",
            source="brain plan B5 matrix S22", derivation="exit 127 with no output",
            exit_code=127, reason="PROV.SPAWN_FAILED", detail="exit:127")
# S23: crash by a signal
call_stream([T0, TURN0], scenario="S23", title="crash-by-a-signal", provenance="SYNTHETIC",
            source="brain plan B5 matrix S23", derivation="SIGSEGV after the turn started",
            exit_code=None, signal=11, reason="PROV.CLI_ERROR", detail="signal:11")
# S24: an invalid flag (CAPTURED case4)
call_stream([], scenario="S24", title="an-invalid-flag", provenance="CAPTURED", source=src4,
            derivation="the captured case4: exit 2, empty stdout, the clap usage error on stderr",
            stderr=["error: unexpected argument '--no-such-flag' found"],
            exit_code=2, reason="PROV.CLI_ERROR", detail="codex_cli.text0")
# S25: auth method refused (M27) -> not applicable to codex
fx("S25", "auth-method-refused", "SYNTHETIC", "brain plan B5 matrix S25 (mutation M27)",
   "the scenario has no codex fixture: see not_applicable", "not_applicable", [],
   not_applicable=("codex signs in only with the ChatGPT subscription (--device-auth); no API-key "
                   "auth surface exists in the pinned call, and OPENAI_* environment names are "
                   "forbidden by the spec (proven in tests/unit/brain/test_specs_codex.py), so "
                   "there is no auth-method status shape to refuse"))
# S26: an error text in no table
call_stream([T0, TURN0, '{"type":"turn.failed","error":{"message":"some brand new failure"}}'],
            scenario="S26", title="an-error-text-in-no-table", provenance="SYNTHETIC",
            source="brain plan B5 matrix S26",
            derivation="an unknown text is CLI_ERROR, never a guessed reason", exit_code=1,
            reason="PROV.CLI_ERROR", detail="exit:1")
# K01: status, signed in (CAPTURED case1 of 2026-10-24)
fx("K01", "status-signed-in", "CAPTURED", src1,
   "the captured stderr line as the status text (on the wire it is stderr)", "status",
   ["Logged in using ChatGPT"], reason=None)
# K02: version (CAPTURED case5)
fx("K02", "version-pinned-binary", "CAPTURED", src5, "the captured version line as it is", "version",
   ["codex-cli 0.162.1"], reason=None)

print("wrote", len(list(OUT.glob('*.json'))), "fixtures to", OUT)
