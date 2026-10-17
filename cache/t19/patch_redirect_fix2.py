from pathlib import Path

p = Path("tests/contract/stream/test_ws_transport.py")
s = p.read_text(encoding="utf-8")
newline = chr(10)
backslash = chr(92)
broken = 'return Response(status, "Test", headers, b"x' + newline + '")'
fixed = 'return Response(status, "Test", headers, b"x' + backslash + 'n")'
assert s.count(broken) == 1
p.write_text(s.replace(broken, fixed, 1), encoding="utf-8", newline="\n")
