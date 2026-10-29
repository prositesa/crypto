"""Per changed file: Arabic-block characters and non-ASCII on HEAD vs origin/main (mojibake probe)."""

import subprocess
import sys

REPO = sys.argv[1]


def text(ref: str, name: str) -> str | None:
    proc = subprocess.run(["git", "-C", REPO, "show", f"{ref}:{name}"], capture_output=True)
    return None if proc.returncode else proc.stdout.decode("utf-8", "replace")


names = subprocess.run(
    ["git", "-C", REPO, "diff", "--name-only", "origin/main", "HEAD"],
    capture_output=True,
    check=True,
).stdout.decode().split()
for name in names:
    head, main = text("HEAD", name), text("origin/main", name)
    if head is None:
        continue
    arabic = sum(1 for ch in head if "؀" <= ch <= "ۿ")
    arabic_main = 0 if main is None else sum(1 for ch in main if "؀" <= ch <= "ۿ")
    replacement = head.count("�")
    if arabic != arabic_main or replacement:
        print(f"{name}: arabic HEAD={arabic} main={arabic_main} U+FFFD={replacement}")
print("scanned", len(names))
