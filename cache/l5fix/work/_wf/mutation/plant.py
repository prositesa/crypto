"""Planted violations in the COPY .cache/l5fix/work (never the tree), L5 fix round.

C:/Python314/python.exe -I .cache/l5fix/tools/plant.py noreport|imp3|undo
"""

import sys
from pathlib import Path

WORK = Path("C:/Users/NSDAA/CRYPTO/.cache/l5fix/work")
EXIT_TEST = WORK / "tests" / "unit" / "config" / "test_zz_planted_exit.py"
VOCAB = WORK / "src" / "trader" / "config" / "vocab.py"
IMPORT = "import hypothesis  # planted: a dev-only package in a core module\n"


def main() -> int:
    what = sys.argv[1]
    if what == "noreport":
        # The interpreter ends with status 0 in the middle of pytest's progress line.
        EXIT_TEST.write_text("import os\n\n\ndef test_planted_exit() -> None:\n    os._exit(0)\n",
                             encoding="utf-8")
    elif what == "imp3":
        text = VOCAB.read_text(encoding="utf-8")
        marker = "from enum import"
        assert marker in text and IMPORT not in text
        VOCAB.write_text(text.replace(marker, IMPORT + marker, 1), encoding="utf-8")
    elif what == "undo":
        EXIT_TEST.unlink(missing_ok=True)
        VOCAB.write_text(VOCAB.read_text(encoding="utf-8").replace(IMPORT, ""), encoding="utf-8")
    print("planted", what)
    return 0


if __name__ == "__main__":
    sys.exit(main())
