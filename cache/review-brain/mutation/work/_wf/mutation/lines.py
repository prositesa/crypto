"""Print file:line of each mutant's old text in the TREE (read only)."""

import json
import sys
from pathlib import Path

TREE = Path("C:/Users/NSDAA/CRYPTO-brain")


def main() -> int:
    spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["mutants"]
    wanted = set(sys.argv[2:])
    for m in spec:
        if wanted and m["id"] not in wanted:
            continue
        text = (TREE / m["file"]).read_text(encoding="utf-8")
        index = text.find(m["old"])
        line = text.count("\n", 0, index) + 1 + (1 if m["old"].startswith("\n") else 0)
        print(f"{m['id']}: {m['file']}:{line}  {m['desc']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
