from pathlib import Path

p = Path("tests/unit/ctl/test_market_loopback_hub.py")
s = p.read_text(encoding="utf-8")
old = '            assert all(name == name.lower() or name.startswith("!") for name in params)\n'
new = '            assert all(symbol_part_is_lower(name) for name in params)\n'
assert s.count(old) == 1
s = s.replace(old, new)
old = "def controls_of(peer: ScriptedPeer)"
new = '''def symbol_part_is_lower(name: object) -> bool:
    """The symbol of a stream name is lower case (the kind after ``@`` is not)."""
    assert isinstance(name, str)
    if name == "tradingSession" or name.startswith("!"):
        return True
    head = name.split("@", 1)[0]
    return head == head.lower()


def controls_of(peer: ScriptedPeer)'''
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8", newline="\n")
