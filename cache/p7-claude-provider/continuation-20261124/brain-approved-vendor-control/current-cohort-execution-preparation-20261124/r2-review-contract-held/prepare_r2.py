"""Preserve frozen R1 and prepare the explicit unbound-review R2; no driver execution."""

import hashlib
from pathlib import Path

OUT = Path(__file__).parent
OLD = OUT.parent
assert hashlib.sha256((OLD / "PACKAGE.json").read_bytes()).hexdigest() == "6d8384632a76ec42fa40802ebb925e5108c71a7e36e3466afc8148932f8fc812"
assert hashlib.sha256((OLD / "run_approved_native.py").read_bytes()).hexdigest() == "ccf41faf0b62a347c4caaf956766af97fa4b06df32511cb190d4f431f4651da2"
text = (OLD / "run_approved_native.py").read_text(encoding="utf-8")
old = '''    _review_path, review = pinned(record["review"])
    require(
        review.get("format") == "phase6.integrated-independent-privileged-source-review.v1"
        and review.get("status") == "ACTUAL_SOURCE_CLOSED0"
        and review.get("head") == head
        and review.get("open_findings") == [],
        "actual same privileged exact-source CLOSED0 record required; no inline approval",
    )
'''
assert text.count(old) == 1
text = text.replace(old, '    current_cohort_review(record["review"], head)\n')
anchor = "\n\ndef load_tool(path: Path, name: str) -> ModuleType:\n"
addition = '''

def current_cohort_review(_spec: dict[str, Any], _head: str) -> None:
    """Authority contract UNBOUND until the current owner's actual artifact exists.

    Historical DCD review bytes do not establish the current cohort's producer
    schema. No status regex, normalized approval wrapper or substitute record
    is accepted. A future bounded binding must read the actual owner artifact.
    """
    raise RuntimeError(
        "HELD_REVIEW_CONTRACT_UNBOUND: current cohort review producer/schema not supplied; "
        "--execute remains refused until its actual artifact contract is read and bound"
    )
'''
assert text.count(anchor) == 1
text = text.replace(anchor, addition + anchor)
text = text.replace('"actual current-head source CLOSED0",', '"current cohort review producer/schema UNBOUND",')
text = text.replace('"HELD: actual Root delivery required before any freeze or SSH"', '"HELD_REVIEW_CONTRACT_UNBOUND: actual current review contract and Root delivery required"')
(OUT / "run_approved_native.py").write_text(text, encoding="utf-8")
(OUT / "static_check.py").write_bytes((OLD / "static_check.py").read_bytes())
