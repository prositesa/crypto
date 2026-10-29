"""P78-3 r2 extra mutants: SC-order is equivalent once a refused version's status is not read,
so the precedence is shown pinned by the combined mutant; F3 (Linux-only killers) for Linux.

usage: make_r2_extra.py <copy-root> <out-windows.json> <out-linux.json>
"""

import json
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
B = "tests/unit/brain/"
STATUS = [B + "test_brain_status.py", B + "test_provider_status.py"]
CLAUDE_STATUS = "src/trader_harness/providers/claude/status.py"
STATUS_NOW = (
    "    status = (\n"
    "        None\n"
    "        if status_text is None or version_refusal is not None\n"
    "        else parse_claude_auth_status(status_text)\n"
    "    )\n"
)
STATUS_BEFORE = "    status = None if status_text is None else parse_claude_auth_status(status_text)\n"
ORDER_NOW = "        reason=status_refusal if version_refusal is None else version_refusal,\n"
ORDER_SWAPPED = "        reason=version_refusal if status_refusal is None else status_refusal,\n"

WINDOWS = [
    ("SC-order-equivalent", CLAUDE_STATUS, [(ORDER_NOW, ORDER_SWAPPED)], STATUS,
     "r1 SC-order alone: EQUIVALENT in r2 (a refused version's status is never read, so the "
     "two reasons are never both set)"),
    ("SC-order-and-read", CLAUDE_STATUS, [(STATUS_NOW, STATUS_BEFORE), (ORDER_NOW, ORDER_SWAPPED)],
     STATUS, "the status of a refused binary is read AND its reason wins over the version"),
]
LINUX = [
    ("F3", "tests/unit/brain/fakecli/fake_cli.py",
     [("        signal.signal(signal.SIGTERM, signal.SIG_IGN)\n", "        pass\n")],
     [B + "test_fakecli.py"], "remove the SIG_IGN handler (its killer runs on Linux only)"),
]


def as_json(rows: list[tuple[str, str, list[tuple[str, str]], list[str], str]]) -> list[dict]:
    out = []
    for ident, file, edits, tests, desc in rows:
        text = (ROOT / file).read_text(encoding="utf-8")
        for old, new in edits:
            assert text.count(old) == 1, (ident, old, text.count(old))
            text = text.replace(old, new, 1)
        out.append({"id": ident, "file": file, "edits": [list(e) for e in edits], "tests": tests,
                    "desc": desc})
    return out


if __name__ == "__main__":
    for rows, out in ((WINDOWS, Path(sys.argv[2])), (LINUX, Path(sys.argv[3]))):
        out.write_bytes(json.dumps(as_json(rows), indent=1, ensure_ascii=False).encode("utf-8"))
        print(out.name, len(rows))
