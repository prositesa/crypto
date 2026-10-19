"""Derive the bounded bracket helper from the reviewed snapshot helper, no run."""
from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent
source = HERE / "check_clock_snapshot_linux.py"
raw = source.read_bytes()
text = raw.decode("utf-8")
text = text.replace("clock-snapshot", "clock-bracket")
text = text.replace("detached clock snapshot, original estimator", "closed-bracket clock evidence, original estimator")
text = text.replace("one-source/four-test-module", "one-source/five-test-module")
text = text.replace("1source+4test-module", "1source+5test-module")
text = text.replace("expected904", "expected910").replace("!= 904", "!= 910")
text = text.replace("expected905", "expected911").replace("!= 905", "!= 911")
text = text.replace("905inputs", "911inputs")
text = text.replace("new snapshot test explicitly included", "new bracket test explicitly included")
text = text.replace("Focused R11 clock snapshot", "Focused R11 clock bracket")
old = "TEST_MODULES = ('tests/unit/clock/test_offset_snapshot.py', 'tests/unit/clock/test_offset_estimator.py', 'tests/unit/clock/test_offset_alarm_default.py', 'tests/architecture/test_tripwires.py')"
new = "TEST_MODULES = ('tests/unit/clock/test_offset_bracket.py', 'tests/unit/clock/test_offset_snapshot.py', 'tests/unit/clock/test_offset_estimator.py', 'tests/unit/clock/test_offset_alarm_default.py', 'tests/architecture/test_tripwires.py')"
assert text.count(old) == 1
text = text.replace(old, new)
text = text.replace("TESTS = (*TEST_MODULES[:3], *(TEST_MODULES[3]+", "TESTS = (*TEST_MODULES[:4], *(TEST_MODULES[4]+")
text = text.replace("NEW_FILES = frozenset({'tests/unit/clock/test_offset_snapshot.py'})", "NEW_FILES = frozenset({'tests/unit/clock/test_offset_bracket.py'})")
assert "clock-snapshot" not in text
target = HERE / "check_clock_bracket_linux.py"
with target.open("x", encoding="utf-8", newline="\n") as stream:
    stream.write(text)
print(json.dumps({"source_sha256": hashlib.sha256(raw).hexdigest(),
                  "path": str(target), "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                  "ran_tests": False}))
