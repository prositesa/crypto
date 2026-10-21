"""Root-confirmed native None contract; preserve both previous cache versions."""

import hashlib
from pathlib import Path


HERE = Path(__file__).resolve().parent
REL = Path("tests/unit/risk/test_engine_feasibility.py")


def main():
    previous = HERE / "test-candidates-v2" / REL
    assert hashlib.sha256(previous.read_bytes()).hexdigest() == "a30847aaf53ae7d803f542293a1d56faa200628f99bc967013e839a5eadbdb9a"
    text = previous.read_text(encoding="utf-8")
    for expression in (
        "witness.policy.reservation_id",
        "witness.answer.verdict.reservation_id",
        "witness.answer.approval.reservation_id",
    ):
        old = f"assert {expression} != policy.reservation_id"
        assert text.count(old) == 1
        text = text.replace(old, f"assert {expression} is None")
    target = HERE / "test-candidates-v3" / REL
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="\n")
    static = HERE / "test-static-v3/save_review_receipt.py"
    static.parent.mkdir(parents=True, exist_ok=True)
    receipt = (HERE / "test-static-v2/save_review_receipt.py").read_text(encoding="utf-8")
    receipt = receipt.replace("test-candidates-v2", "test-candidates-v3")
    receipt = receipt.replace("test-candidate-review-01a15df5-v2.json", "test-candidate-review-01a15df5-v3.json")
    receipt = receipt.replace(
        "Four caller dry_run False/True x genuine approved/rejected state cases. Public always stripped; internal IDs only asserted unequal to donated caller ID, without inventing a None/DRY identity.",
        "Four caller dry_run False/True x genuine approved/rejected state cases. Public always stripped; internal policy/verdict/approval ID None follows actual source contract confirmed by root; no invented DRY or allocated ID.",
    )
    receipt = receipt.replace(
        "Unrun initial assertion of internal None was weakened in type-neutral scope per root instruction to assert only caller ID cannot persist; public stripping unchanged; no runtime failure or success claimed.",
        "Unrun initial internal None assertions were temporarily changed to donor-ID inequality in v2 on root suggestion; root then read source and confirmed original None assertion correct. Final v3 restores stronger None assertions. v1/v2/initial bytes retained; no runtime failure or success claimed.",
    )
    static.write_text(receipt, encoding="utf-8", newline="\n")
    print(hashlib.sha256(target.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
