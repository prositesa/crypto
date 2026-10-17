from pathlib import Path

p = Path("tests/contract/stream/test_ws_transport.py")
s = p.read_text(encoding="utf-8")
broken = 'return Response(status, "Test", headers, b"x\n")'
fixed = 'return Response(status, "Test", headers, b"x\n")'
assert s.count(broken) == 1
p.write_text(s.replace(broken, fixed, 1), encoding="utf-8", newline="\n")
