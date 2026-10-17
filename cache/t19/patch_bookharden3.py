from pathlib import Path

p = Path("tests/unit/domain/test_order_book_hardening.py")
s = p.read_text(encoding="utf-8")
old = '''def test_the_removal_of_an_unknown_level_is_counted_on_each_side() -> None:
    book = seeded_book(100)
'''
new = '''def test_the_removal_of_an_unknown_level_is_counted_on_each_side() -> None:
    book = seeded_book(100, requested_limit=1000)  # complete sides: no frontier hides the removal
'''
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
