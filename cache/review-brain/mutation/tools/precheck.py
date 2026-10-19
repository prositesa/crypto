"""Host-side check of the batches against the COPY: each old text occurs once, each mutant compiles.

Reads only; writes nothing. Usage: C:/Python314/python.exe -I precheck.py <work dir> <batch.json>
"""

import json
import sys
from pathlib import Path


def main() -> int:
    work = Path(sys.argv[1])
    batch = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    bad = 0
    for mutant in batch["mutants"]:
        text = (work / mutant["file"]).read_text(encoding="utf-8")
        count = text.count(mutant["old"])
        if count != 1:
            print(f"{mutant['id']}: old text found {count} times")
            bad += 1
            continue
        mutated = text.replace(mutant["old"], mutant["new"], 1)
        try:
            compile(mutated, mutant["file"], "exec")
        except SyntaxError as exc:
            print(f"{mutant['id']}: does not compile: {exc}")
            bad += 1
    print(f"{len(batch['mutants'])} mutants, {bad} bad")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
