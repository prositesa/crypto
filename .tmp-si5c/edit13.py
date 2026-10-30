from pathlib import Path

p = Path("tests/safebox/gate/test_si5c_system.py")
s = p.read_text(encoding="utf-8")
old_a = '    pool = SenderPool("flood", threads=12, per_host=3, reserved=2)\n    try:\n'
new_a = '    pool = SenderPool("flood", threads=12, per_host=3, reserved=2)\n    holders: list[socket.socket] = []\n    try:\n'
assert s.count(old_a) == 1
s = s.replace(old_a, new_a)
old_b = "        holders = []\n"
assert s.count(old_b) == 1
s = s.replace(old_b, "")
old_c = "        for holder in holders:\n            holder.close()\n    finally:\n        pool.stop()\n"
assert s.count(old_c) == 1
s = s.replace(old_c, "    finally:\n        for holder in holders:\n            holder.close()\n        pool.stop()\n")
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
