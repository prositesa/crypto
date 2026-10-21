"""Append explicit caller-ID removal controls; preserve frozen v1 bytes exactly."""

import hashlib
from pathlib import Path


HERE = Path(__file__).resolve().parent
REL = Path("tests/unit/risk/test_engine_feasibility.py")
SOURCE = HERE / "test-candidates-v1" / REL
TARGET = HERE / "test-candidates-v2" / REL
EXPECTED = "f0bca2bf4db15693abdece6eb2d6297cd69927579ffc2784bc3c2d622056effa"
APPEND = '''


@pytest.mark.parametrize("dry_run", [False, True])
@pytest.mark.parametrize("blocked", [False, True])
def test_minimum_strips_caller_reservation_even_with_executable_policy_flags(
    *, dry_run: bool, blocked: bool
) -> None:
    case = _base()
    policy = replace(case[5], dry_run=dry_run, reservation_id="rsv-query-must-strip")
    state = case[3]
    if blocked:
        state = state.model_copy(update={"status": StateStatus.UNRESTORED})
    answer, witness = _minimum((*case[:3], state, case[4], policy))
    assert answer.verdict.dry_run
    assert answer.verdict.reservation_id is None
    if blocked:
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert RiskCode.STATE_NOT_RESTORED in answer.verdict.reason_codes
        assert witness is None
    else:
        assert witness is not None, answer.verdict.reason_codes
        assert witness.policy.reservation_id != policy.reservation_id
        assert witness.answer.verdict.reservation_id != policy.reservation_id
        assert witness.answer.approval is not None
        assert witness.answer.approval.reservation_id != policy.reservation_id
    assert policy.reservation_id == "rsv-query-must-strip"
    assert policy.dry_run is dry_run
'''


def main():
    original = SOURCE.read_bytes()
    assert hashlib.sha256(original).hexdigest() == EXPECTED
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    if TARGET.exists():
        history = HERE / "history-test-v2-before-policy-id-correction.py"
        if not history.exists():
            history.write_bytes(TARGET.read_bytes())
    TARGET.write_bytes(original.rstrip(b"\r\n") + APPEND.encode("utf-8"))
    static1 = HERE / "test-static-v1/save_review_receipt.py"
    static2 = HERE / "test-static-v2/save_review_receipt.py"
    static2.parent.mkdir(parents=True, exist_ok=True)
    text = static1.read_text(encoding="utf-8").replace("test-candidates-v1", "test-candidates-v2")
    text = text.replace("test-candidate-review-01a15df5-v1.json", "test-candidate-review-01a15df5-v2.json")
    static2.write_text(text, encoding="utf-8")
    print(hashlib.sha256(TARGET.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
