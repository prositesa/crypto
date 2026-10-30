import re
from pathlib import Path


def edit(path: str, pairs: list[tuple[str, str]]) -> None:
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) == 1, (path, old[:80], s.count(old))
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8", newline="\n")


edit("src/trader_safebox/gate/decoder.py", [("def decode_array(\n", "def decode_array(  # noqa: PLR0913 - every bound explicit\n")])
p = Path("tests/safebox/gate/test_web_pins_leaf.py")
s = p.read_text(encoding="utf-8")
s = s.replace(
    "@pytest.fixture\ndef earlier_garbage_collected() -> Iterator[None]:\n",
    "@pytest.fixture\ndef earlier_garbage_collected() -> None:\n",
)
s = s.replace(
    "    finally:\n        sys.unraisablehook = hook\n    yield\n",
    "    finally:\n        sys.unraisablehook = hook\n",
)
s = re.sub(
    r"def test_the_longest_hold_of_a_reload_stays_far_below_a_whole_document_load\(\n\s+earlier_garbage_collected: None,\n\) -> None:\n",
    '@pytest.mark.usefixtures("earlier_garbage_collected")\n'
    "def test_the_longest_hold_of_a_reload_stays_far_below_a_whole_document_load() -> None:\n",
    s,
)
p.write_text(s, encoding="utf-8", newline="\n")
p = Path("tests/safebox/gate/test_si5c_system.py")
s = p.read_text(encoding="utf-8")
s = re.sub(
    r"def test_the_gate_adds_at_most_3_ms_p99_and_6_ms_p999\(\n\s+tmp_path: Path, earlier_garbage_collected: None\n\) -> None:\n",
    '@pytest.mark.usefixtures("earlier_garbage_collected")\n'
    "def test_the_gate_adds_at_most_3_ms_p99_and_6_ms_p999(tmp_path: Path) -> None:\n",
    s,
)
s = s.replace(
    "from tests.safebox.gate.test_web_pins_leaf import earlier_garbage_collected\n",
    "from tests.safebox.gate.test_web_pins_leaf import earlier_garbage_collected  # noqa: F401\n",
)
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
