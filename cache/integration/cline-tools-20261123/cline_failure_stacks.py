"""Print the last stack frames of one failure per reason class (log parsing only, no product code).

usage: python -I cline_failure_stacks.py <pytest-B.log> <reasons.tsv> [frames]
"""

import re
import sys
from pathlib import Path

HEADER = re.compile(r"^_+ (test\S*) _+$")
FRAME = re.compile(r"^(src|tests)/\S+:\d+: in |^E ")


FIRST_EXC = re.compile(r"^E   ([A-Za-z_][\w.]*(?:Error|Exception|Commit|Unavailable|Integrity\w*)\b.*)")
CODE = re.compile(r"\b([A-Z][A-Z0-9]+(?:_[A-Z0-9]+){2,})\b")


def first_causes(log):
    """Classify each failed test by the FIRST exception of its chained traceback (the cause)."""
    starts = [i for i, line in enumerate(log) if HEADER.match(line)]
    rows = []
    for n, start in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else len(log)
        body = log[start:end]
        first = next((m.group(1) for line in body if (m := FIRST_EXC.match(line))), None)
        if first is None:
            first = next((line[1:].strip() for line in body if line.startswith("E ")), "(none)")
        code = CODE.search(first)
        cause = code.group(1) if code else first[:90]
        if "not this current source" in first:
            cause = "CONFIG_NOT_CURRENT_SOURCE"
        rows.append((HEADER.match(log[start]).group(1), cause))
    return rows


def main():
    log = Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace").splitlines()
    if len(sys.argv) > 2 and sys.argv[2] == "--chain":
        # Every exception of each failure's chained traceback, in display order, as codes.
        import collections

        starts = [i for i, line in enumerate(log) if HEADER.match(line)]
        rows = []
        for n, start in enumerate(starts):
            end = starts[n + 1] if n + 1 < len(starts) else len(log)
            chain = []
            for line in log[start:end]:
                m = FIRST_EXC.match(line)
                if not m:
                    continue
                text = m.group(1)
                code = CODE.search(text)
                label = (
                    "CONFIG_NOT_CURRENT_SOURCE"
                    if "not this current source" in text
                    else code.group(1)
                    if code
                    else text.split(":")[0].split(".")[-1]
                )
                if not chain or chain[-1] != label:
                    chain.append(label)
            rows.append((HEADER.match(log[start]).group(1), " > ".join(chain) or "(none)"))
        if len(sys.argv) > 3:
            Path(sys.argv[3]).write_text(
                "\n".join(f"{c}\t{n}" for n, c in rows) + "\n", encoding="utf-8"
            )
        for chain, count in collections.Counter(c for _, c in rows).most_common():
            print(f"{count:4d}  {chain[:230]}")
        print("failed sections:", len(rows))
        return
    if len(sys.argv) > 2 and sys.argv[2] == "--first-stack":
        wanted = sys.argv[3]
        limit = int(sys.argv[4]) if len(sys.argv) > 4 else 2
        starts = [i for i, line in enumerate(log) if HEADER.match(line)]
        shown = 0
        for n, start in enumerate(starts):
            end = starts[n + 1] if n + 1 < len(starts) else len(log)
            body = log[start:end]
            k = next((i for i, line in enumerate(body) if FIRST_EXC.match(line)), None)
            if k is None or wanted not in body[k]:
                continue
            print(f"=== {HEADER.match(log[start]).group(1)}")
            for line in [b for b in body[:k] if FRAME.match(b)][-22:]:
                print("   ", line[:200])
            print("   ", body[k][:220])
            shown += 1
            if shown >= limit:
                break
        return
    if len(sys.argv) > 2 and sys.argv[2] == "--first":
        import collections

        rows = first_causes(log)
        if len(sys.argv) > 3:
            Path(sys.argv[3]).write_text(
                "\n".join(f"{c}\t{n}" for n, c in rows) + "\n", encoding="utf-8"
            )
        for cause, count in collections.Counter(c for _, c in rows).most_common():
            print(f"{count:4d}  {cause}")
        print("failed sections:", len(rows))
        return
    frames = int(sys.argv[3]) if len(sys.argv) > 3 else 14
    reasons = {}
    for row in Path(sys.argv[2]).read_text(encoding="utf-8").splitlines():
        reason, test_id = row.split("\t", 1)
        reasons.setdefault(reason, test_id)
    starts = [i for i, line in enumerate(log) if HEADER.match(line)]
    for reason, test_id in reasons.items():
        name = test_id.split("::")[-1]
        start = next((i for i in starts if HEADER.match(log[i]).group(1).endswith(name)), None)
        if start is None:
            continue
        end = next((i for i in starts if i > start), len(log))
        body = [line for line in log[start:end] if FRAME.match(line)]
        print(f"=== {reason[:60]}  ({name})")
        for line in body[-frames:]:
            print("   ", line[:200])


main()
