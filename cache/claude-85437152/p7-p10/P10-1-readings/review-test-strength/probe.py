"""Run a reviewer probe test file on tree2: unmutated, then under one mutant (restored after)."""

import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import runpt  # noqa: E402

TREE2 = os.path.join(runpt.ROOT, "tree2")


def show(tag: str, args: list[str]) -> None:
    rc, out, _ = runpt.run(tag, [*args, "-rA"], tree=TREE2)
    lines = [ln for ln in out.splitlines() if ln.startswith(("PASSED", "FAILED", "ERROR"))]
    print(tag, "rc=", rc, *lines, sep="\n  ")


def under(tag: str, rel: str, old: str, new: str, args: list[str]) -> None:
    path = os.path.join(TREE2, rel)
    with open(path, "rb") as handle:
        original = handle.read()
    text = original.decode()
    assert text.count(old) == 1, old
    try:
        with open(path, "wb") as handle:
            handle.write(text.replace(old, new).encode())
        show(tag, args)
    finally:
        with open(path, "wb") as handle:
            handle.write(original)
    with open(path, "rb") as handle:
        assert hashlib.sha256(handle.read()).digest() == hashlib.sha256(original).digest()


if __name__ == "__main__":
    probe = sys.argv[1]
    show("unmutated", [probe])
    if len(sys.argv) > 2:
        under("mutant", sys.argv[2], sys.argv[3], sys.argv[4], [probe])
