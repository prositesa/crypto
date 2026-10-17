from pathlib import Path

p = Path("tests/unit/binance_market/test_stream_names.py")
s = p.read_text(encoding="utf-8")
old = '''        "fstream/market !markPrice@arr@1s": 690,
'''
new = '''        "fstream/market !markPrice@arr@1s": 690,
        "fstream/market !markPrice@arr": 3290,  # UNVERIFIED: the 3 s array is assumed to keep the
        # cadence of the captured 3 s single stream
'''
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
