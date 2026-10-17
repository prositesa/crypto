from pathlib import Path

p = Path("tests/unit/marketdata/test_supervisor_rotation.py")
s = p.read_text(encoding="utf-8")
old = s[s.index("def test_a_failure_of_the_new_connection_while_the_old_one_is_still_closing"):s.index("    \"\"\"Concurrency review F4")]
new = "def test_a_failure_of_the_new_connection_during_the_old_close_is_noticed_at_once() -> None:\n"
s = s.replace(old, new, 1)
old = '''        assert f"close {MARKET}#1" in rig.events  # the old close has begun and is still waiting
'''
new = '''        assert ("commit", "fstream/market", 2) in rig.hook.calls  # handed over, the old close waits
        assert f"close {MARKET}#1" not in rig.events  # (it logs only when it gets past the gate)
'''
assert s.count(old) == 1
s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8", newline="\n")
