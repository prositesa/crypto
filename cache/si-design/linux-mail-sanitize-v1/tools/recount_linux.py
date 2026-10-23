r"""Recount the passed node ids of a run_linux.py folder from its copied raw logs.

Usage: python -I recount_linux.py RUN_FOLDER

run_linux.py of run linux-run0001 matched ``^PASSED (\S+)``, which stops at the first space of a
parametrized id that holds a space, so its unique and per-file counts were low. This reads the
same copied logs (their sha256 is checked against the receipt) and adds the corrected counts to
receipt.json under "recount"; nothing else in the receipt changes.
"""

import hashlib
import json
import re
import sys
from pathlib import Path

PASSED = re.compile(r"^PASSED (.+?)\s*$", re.MULTILINE)


def main() -> int:
    folder = Path(sys.argv[1]).resolve()
    receipt = json.loads((folder / "receipt.json").read_text(encoding="utf-8"))
    recount = {}
    ids = {}
    for leg, row in receipt["legs"].items():
        log = folder / f"leg-{leg}" / f"pytest-{leg}.log"
        assert hashlib.sha256(log.read_bytes()).hexdigest() == row["log_sha256"]
        found = PASSED.findall(log.read_text(encoding="utf-8"))
        unique = sorted(set(found))
        by_file: dict[str, int] = {}
        for node in unique:
            name = node.split("::", 1)[0]
            by_file[name] = by_file.get(name, 0) + 1
        ids[leg] = set(unique)
        recount[leg] = {"passed_lines": len(found), "unique_passed": len(unique),
                        "passed_by_file": by_file}  # fmt: skip
    recount["same_passed_ids_both_legs"] = ids["A"] == ids["B"]
    recount["why"] = "the first count used ^PASSED (\\S+); ids with spaces collapsed"
    receipt["recount"] = recount
    (folder / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(recount))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
