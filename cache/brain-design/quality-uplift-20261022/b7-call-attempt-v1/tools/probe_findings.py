"""Probe the round-2 review findings against a candidate (cache tool, no product change).

Run with the project venv python (or its emulation) and PYTHONPATH=<tree>/src;<tree>, cwd <tree>,
where tree is a git archive of the worktree HEAD plus the two candidate files (v1 or v2). Prints
one JSON object: each probe's observed outcome. The same probes run on v1 (the findings) and v2
(the fixes).
"""

import hashlib
import json

from tests.unit.brain import test_records as t
from trader_domain.brain_pack import SelfReview, pack_bytes
from trader_domain.brain_records import (
    NOT_SENT_STATES,
    AttemptError,
    AttemptStage as S,
    AttemptReason as R,
    CallAttemptRecord,
    attempt_states,
)
from tests.unit.brain.discussion_builders import PACK
from tests.unit.brain.pack_builders import evidence_pack


def outcome(call):  # type: ignore[no-untyped-def]
    try:
        value = call()
    except AttemptError as error:
        return {"AttemptError": [error.position, error.fault.value]}
    except Exception as error:  # noqa: BLE001
        return {type(error).__name__: str(error).splitlines()[0][:160]}
    return {"ok": value}


def states(records):  # type: ignore[no-untyped-def]
    return [(s.state.value, list(s.positions)) for s in attempt_states(records)]


out: dict[str, object] = {}
review = SelfReview(
    invalid_outputs="INSUFFICIENT_DATA", late_answers="INSUFFICIENT_DATA",
    calibration="INSUFFICIENT_DATA", confident_misses="INSUFFICIENT_DATA",
    lessons="INSUFFICIENT_DATA",
)
reviewed = evidence_pack(self_review=review)
request = t.attempt_request(user_text=t.envelope(reviewed))
probe = outcome(lambda: t.binding(request, pack=PACK).full_pack_sha256)
out["F2_reviewed_text_with_plain_pack"] = {
    "outcome": probe,
    "full_pack_is_plain_pack": probe.get("ok") == hashlib.sha256(pack_bytes(PACK)).hexdigest(),
    "full_pack_is_offered_pack": probe.get("ok") == hashlib.sha256(pack_bytes(reviewed)).hexdigest(),
}
dup = t.refused(S.ADMISSION, R.DUPLICATE_REQUEST)
no_response = t.refused(S.EXCHANGE, R.NO_RESPONSE)
out["F3_day2_refusal_alone"] = outcome(lambda: states([no_response]))
out["F3_day2_result_alone"] = outcome(lambda: states([t.RESULT]))
out["F3_day1_begin_alone"] = outcome(lambda: states([t.BEGIN]))
first_dup = outcome(lambda: attempt_states([dup])[0].state)
out["F3_first_seen_duplicate"] = {
    "outcome": first_dup,
    "in_NOT_SENT": first_dup.get("ok") in NOT_SENT_STATES,
}
out["F3_dup_then_result"] = outcome(lambda: states([dup, t.RESULT]))
out["F8_begin_dup"] = outcome(lambda: states([t.BEGIN, dup]))
out["F8_begin_dup_result"] = outcome(lambda: states([t.BEGIN, dup, t.RESULT]))
out["F8_begin_dup_noresponse"] = outcome(lambda: states([t.BEGIN, dup, no_response]))
out["F8_begin_linkfailed_dup"] = outcome(
    lambda: states([t.BEGIN, t.refused(S.EXCHANGE, R.LINK_FAILED), dup])
)
body = json.loads(t.canonical_bytes(no_response.body()))
out["F9_refusal_handoff_null"] = outcome(
    lambda: CallAttemptRecord.model_validate_json(t.canonical_bytes({**body, "handoff": None}))
    and "ACCEPTED"
)
pair = t.BOUND.text_pair_sha256
schema = outcome(lambda: t.ai_call(prompt_sha256=pair, output_schema_id="brain.advisor.v1"))
out["F10_forecaster_call_with_advisor_schema_constructs"] = "ok" in schema
if "ok" in schema:
    other = schema["ok"]
    out["F10_mismatches"] = list(t.BOUND.mismatches(other))
    out["F10_replay"] = outcome(lambda: states([t.BEGIN, other]))
begin_t = CallAttemptRecord.begin(t.BOUND, at_utc_ns=t.AT_NS)
earlier = CallAttemptRecord.refusal(
    t.BOUND, S.EXCHANGE, R.NO_RESPONSE, at_utc_ns=t.AT_NS - 1
)
out["F18_refusal_before_begin_time"] = outcome(lambda: states([begin_t, earlier]))
late_begin = CallAttemptRecord.begin(t.BOUND, at_utc_ns=t.BOUND.deadline_utc_ns + 1)
out["F18_begin_after_deadline"] = outcome(lambda: states([late_begin]))
print(json.dumps(out, indent=1, default=str))
