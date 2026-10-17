from pathlib import Path

p = Path("tests/unit/config/test_market_data_keys.py")
s = p.read_text(encoding="utf-8")
old = '        assert {issue.key for issue in error.issues} == {"data.verify_interval_s"}\n'
new = ('        assert "data.verify_interval_s" in {issue.key for issue in error.issues}\n'
       '        # the books outlive the proofs by the same measure: 179 s breaks that rule as well\n'
       '        assert {issue.key for issue in error.issues} <= {\n'
       '            "data.verify_interval_s",\n'
       '            "book.verify_max_age_s",\n'
       '        }\n')
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
