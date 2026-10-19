"""Root read-only hash freeze after full source/test review, before execution."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
old = json.loads((HERE / "clock-snapshot-linux-pins.json").read_bytes())
files = ("src/trader_domain/clock.py", "tests/unit/clock/test_offset_bracket.py",
         "tests/unit/clock/test_offset_snapshot.py", "tests/unit/clock/test_offset_estimator.py",
         "tests/unit/clock/test_offset_alarm_default.py", "tests/architecture/test_tripwires.py")
current = {name: sha((ROOT / name).read_bytes()) for name in files}
assert current[files[0]] == "d08f4f541cc59dd2812d230ed92651a068f72406e24b9e793a40a1fc2883aa73"
assert current[files[1]] == "4f3ce968468826f7c4bb5d791e8e93d2f8a7422eea0ce40a28b706c1509b7212"
assert all(current[name] == old[name] for name in files[2:])
statics = json.loads((HERE / "clock-bracket-tests-statics-20261019T215157162806Z.json").read_bytes())
assert all(row["exit"] == 0 for row in statics["runs"])
assert all(current[name] == value for name, value in statics["pins"].items())
review = {
    "utc": datetime.now(UTC).isoformat(), "source": current[files[0]], "new_test": current[files[1]],
    "root_full_source_delta_and_complete_test_read": True,
    "controls": [
        "Generic Fraction halfspace intersection plus unrearranged original floor/skew predicate, signed drift p0/<Q/=Q/>Q, equal and outside age/skew probes.",
        "Public actual point parity; interior-only better and worse competitors, closed-endpoint touches and original-index tie ranking.",
        "Every health equality/signing edge, same NO_TRADE with changed reasons, simultaneous cap/resync, uncertainty millisecond ceiling change.",
        "Actual selected expiry equality-to-1ns-later refuses positive selection/index/bounds; p37 exact floor step; literal0.29 binary64 multiplication vs rational floor preserves actual old semantics.",
        "Strict erased field/default repair, original types/extras/sample/snapshot shapes and required read arguments; negative and degenerate brackets, no samples/invalidated/stale mixtures.",
        "Mutually detached graphs/no hidden host/provider reads/current U+offset; existing overflow fails without fake negative observation.",
    ],
    "statics": "Own source Ruff/format/strict no-incremental mypy and test Ruff/format/strict mypy exit0; initial static errors retained",
    "helpers": "Linux reviewed finite delta from accepted snapshot helper; Windows structured UUID-exclusive paths, collection/final identity and exact XML IDs, bounded proof-error retention; no run yet",
    "blockers": [], "runtime_pending": True, "phase_acceptance": False,
    "limits": "Pure arithmetic prerequisite only, no source ownership/current temporal admission/StageA authentication/durability/order dispatch/fullR11",
}
for name, value in (("clock-bracket-linux-pins.json", current),
                    ("clock-bracket-root-test-review.json", review)):
    path = HERE / name
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2); stream.write("\n")
    print(json.dumps({"path": str(path), "sha256": sha(path.read_bytes())}))
