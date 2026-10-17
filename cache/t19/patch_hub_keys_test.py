from pathlib import Path

p = Path("tests/unit/config/test_hub_keys.py")
s = p.read_text(encoding="utf-8")
old = '        (k.BOOK_VERIFY_MAX_AGE_S, ["1", "180"], ["0", "-1", \'"180"\']),\n'
new = '        (k.BOOK_VERIFY_MAX_AGE_S, ["66", "180"], ["0", "-1", \'"180"\']),  # 66: the proof cadence\n'
assert s.count(old) == 1
s = s.replace(old, new, 1)
start = s.index("def test_a_book_proof_lifetime_that_is_not_longer_than_the_proof_cadence")
end = s.index('    """60 s interval + 4 s round trip limit', start)
s = s[:start] + "def test_a_book_lifetime_not_longer_than_the_proof_cadence_is_a_contradiction() -> None:\n" + s[end:]
s = s.replace('    """60 s interval + 4 s round trip limit + 1 s verdict period = 65 s: 65 is refused, 66 is not."""', '    """60 s interval + 4 s round trip limit + 1 s verdict period = 65 s: 65 is refused, 66 is not"""')
p.write_text(s, encoding="utf-8", newline="\n")
