"""Copy the fingerprints of a gate run into the ledger rows with the same key (L5 fix round).

C:/Python314/python.exe -I .cache/l5fix/tools/fill_fingerprints.py .cache/linux-gate/L5-fix/run-0001
"""

import json
import sys
from pathlib import Path

TREE = Path("C:/Users/NSDAA/CRYPTO")
LEDGER = TREE / "scripts" / "linux_ledger.json"


def main() -> int:
    observed = json.loads((TREE / sys.argv[1] / "observed-ledger.json").read_text(encoding="utf-8"))
    prints = {(r["id"], r["kind"], r["leg"]): r["fingerprint"] for r in observed["pytest"]}
    original = LEDGER.read_text(encoding="utf-8")
    document = json.loads(original)
    assert json.dumps(document, indent=1, ensure_ascii=False) + "\n" == original, "format differs"
    for row in document["pytest"]:
        key = (row["id"], row["kind"], row["leg"])
        row["fingerprint"] = prints[key]
        print(key, prints[key])
    LEDGER.write_text(json.dumps(document, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
