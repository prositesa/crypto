from pathlib import Path

p = Path("src/trader_safebox/gate/bench.py")
s = p.read_text(encoding="utf-8")
old = "gate (about 8 ms per commit on the laptop's Docker volume). The venue's own round trip is not the gate's\n"
assert s.count(old) == 1
s = s.replace(old, "gate (about 8 ms per commit on the laptop's Docker volume).\nThe venue's own round trip is not the gate's\n")
p.write_text(s, encoding="utf-8", newline="\n")

p = Path("tests/safebox/gate/test_si5c_system.py")
s = p.read_text(encoding="utf-8")
old = "from tests.safebox.gate.wirepeer import lease_for, request_frame\n"
assert s.count(old) == 1
s = s.replace(
    old,
    "from tests.safebox.gate.test_web_pins_leaf import (  # noqa: F401 - a fixture, used by name\n"
    "    earlier_garbage_collected,\n"
    ")\n" + old,
)
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
