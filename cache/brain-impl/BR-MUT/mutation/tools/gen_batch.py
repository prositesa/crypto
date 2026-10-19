"""Build the BR-MUT mutation batch: the reviewer's surviving mutants plus the fix's own mutants."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REVIEW = HERE.parents[3] / "review-brain" / "mutation" / "tools" / "all.json"
T = "tests/unit/brain/"
SELECTION = {
    "O4": [T + "test_outputs.py"], "O37": [T + "test_outputs.py"],
    "O25": [T + "test_outputs.py"], "O32": [T + "test_outputs.py"],
    "E1": [T + "test_ensemble.py"], "E2": [T + "test_ensemble.py"],
    "E12": [T + "test_ensemble.py"], "E13": [T + "test_ensemble.py"],
    "E14": [T + "test_ensemble.py"], "E15": [T + "test_ensemble.py"],
    "E16": [T + "test_ensemble.py"], "E17": [T + "test_ensemble.py"],
    "E18": [T + "test_ensemble.py"], "Q5": [T + "test_ensemble.py"],
    "Q2": [T + "test_ensemble.py"], "PL7": [T + "test_ensemble.py"],
    "C5": [T + "test_ids.py"], "I1": [T + "test_ids.py"], "I8": [T + "test_ids.py"],
    "W19": [T + "test_wire.py"], "P12": [T + "test_pack.py"],
    "WG16": [T + "test_weights.py"], "WG15": [T + "test_weights.py"],
    "WG7": [T + "test_weights.py"], "WG6": [T + "test_weights.py"],
    "WG8": [T + "test_weights.py"], "WG12": [T + "test_weights.py"],
    "WG2": [T + "test_weights.py"],
    "S9": [T + "test_scoring.py"], "S13": [T + "test_scoring.py"], "S20": [T + "test_scoring.py"],
    "CA6": [T + "test_calibration.py"], "CA3": [T + "test_calibration.py"],
    "CA11": [T + "test_calibration.py"], "CA2": [T + "test_calibration.py"],
    "CA1": [T + "test_calibration.py"],
    "T7": [T + "test_targets.py"], "T13": [T + "test_targets.py"], "T15": [T + "test_targets.py"],
}
OUTPUTS = "src/trader_domain/brain_outputs.py"
FIX = [
    {
        "id": "F1",
        "file": OUTPUTS,
        "old": '            (all(item.price for item in decision.take_profits), "every take_profit has a price"),\n',
        "new": "",
        "tests": [T + "test_outputs.py", T + "test_output_properties.py"],
    },
    {
        "id": "F2",
        "file": OUTPUTS,
        "old": "    except ArithmeticError:\n",
        "new": "    except ZeroDivisionError:\n",
        "tests": [T + "test_outputs.py"],
    },
    {
        "id": "F3",
        "file": OUTPUTS,
        "edits": [
            {
                "old": '            (all(item.price for item in decision.take_profits), "every take_profit has a price"),\n',
                "new": "",
            },
            {"old": "    except ArithmeticError:\n", "new": "    except ZeroDivisionError:\n"},
        ],
        "tests": [T + "test_output_properties.py"],
    },
]


def main() -> None:
    review = json.loads(REVIEW.read_text(encoding="utf-8"))
    by_id = {m["id"]: m for m in review["mutants"]}
    mutants = []
    for mid, tests in SELECTION.items():
        m = by_id[mid]
        mutants.append({"id": mid, "file": m["file"], "old": m["old"], "new": m["new"],
                        "tests": tests, "maxfail": 1000})
    mutants += [{**f, "maxfail": 1000} for f in FIX]
    batch = {"timeout_s": 900, "fresh_hypothesis_db": True, "mutants": mutants}
    (HERE / "brmut.json").write_text(json.dumps(batch, indent=1), encoding="utf-8")
    print(len(mutants), "mutants")


main()
