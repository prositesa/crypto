"""Reviser helper: replace the text between two markers of PLAN.md with the content of a file.
usage: python splice.py <plan> <start-marker> <end-marker> <new-text-file>
The start marker is replaced (it must open the new text); the end marker is kept."""
import sys

plan, start_m, end_m, new_f = sys.argv[1:5]
s = open(plan, encoding="utf-8").read()
assert s.count(start_m) == 1, ("start marker count", s.count(start_m))
assert s.count(end_m) == 1, ("end marker count", s.count(end_m))
a = s.index(start_m)
b = s.index(end_m)
assert a < b
new = open(new_f, encoding="utf-8").read()
s = s[:a] + new + s[b:]
open(plan, "w", encoding="utf-8", newline="\n").write(s)
print("spliced", len(new), "chars")
