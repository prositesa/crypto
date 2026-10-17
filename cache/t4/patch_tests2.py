import sys

path = sys.argv[1]
text = open(path, encoding="utf-8").read()
edits = open(sys.argv[2], encoding="utf-8").read().split("\n=====\n")
for block in edits:
    if not block.strip():
        continue
    old, _, new = block.partition("\n-----\n")
    old = old.strip("\n")
    new = new.strip("\n")
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"expected exactly one match, found {count}:\n{old[:200]}")
    text = text.replace(old, new)
open(path, "w", encoding="utf-8", newline="\n").write(text)
print("patched", len(edits), "edits")
