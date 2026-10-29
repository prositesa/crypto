"""Restore the cp1256-damaged comment lines of keys.py from origin/main, byte for byte.

Every line of the worktree file that holds the damaged section sign is replaced by the line of
origin/main at the same text position (found by matching the undamaged text); the PR31 changes
(the brain_keys import and *BRAIN_KEYS) are left as they are. Run from the worktree root.
"""

import subprocess
import sys

PATH = "src/trader/config/keys.py"
DAMAGED = "آ§"

main_text = subprocess.run(
    ["git", "show", f"origin/main:{PATH}"], capture_output=True, check=True
).stdout.decode("utf-8")
with open(PATH, "rb") as handle:
    head_bytes = handle.read()
head_text = head_bytes.decode("utf-8")
main_lines = set(main_text.splitlines(keepends=True))
out: list[str] = []
fixed = 0
for line in head_text.splitlines(keepends=True):
    if DAMAGED in line:
        repaired = line.replace(DAMAGED, "§")
        if repaired not in main_lines:
            sys.exit(f"no byte-identical main line for: {line!r}")
        out.append(repaired)
        fixed += 1
    else:
        out.append(line)
with open(PATH, "wb") as handle:
    handle.write("".join(out).encode("utf-8"))
print("lines fixed", fixed)
