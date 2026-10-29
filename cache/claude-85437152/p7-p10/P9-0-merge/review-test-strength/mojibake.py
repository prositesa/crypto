"""Count cp1256 mojibake of the section sign in PR31's changed files vs origin/main (read-only)."""

import subprocess
import sys

REPO = sys.argv[1]
BAD = "آ§".encode()  # ARABIC ALEF WITH MADDA + SECTION SIGN (UTF-8 bytes read as cp1256)
GOOD = "M§".encode()
names = subprocess.run(
    ["git", "-C", REPO, "diff", "--name-only", "origin/main", "HEAD"],
    capture_output=True,
    check=True,
).stdout.decode().split()
for name in names:
    for ref in ("HEAD", "origin/main"):
        proc = subprocess.run(["git", "-C", REPO, "show", f"{ref}:{name}"], capture_output=True)
        if proc.returncode:
            continue
        data = proc.stdout
        bad = data.count(BAD)
        if bad or name.endswith("config/keys.py"):
            print(f"{ref:12} {name}: mojibake={bad} clean_M_section={data.count(GOOD)}")
