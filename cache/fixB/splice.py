import sys
target, anchor_file, snippet_file = sys.argv[1:4]
s = open(target, encoding="utf-8").read()
anchor = open(anchor_file, encoding="utf-8").read().rstrip("\n")
snippet = open(snippet_file, encoding="utf-8").read()
assert s.count(anchor) == 1, s.count(anchor)
s = s.replace(anchor, snippet.rstrip("\n") + "\n\n\n" + anchor)
open(target, "w", encoding="utf-8").write(s)
