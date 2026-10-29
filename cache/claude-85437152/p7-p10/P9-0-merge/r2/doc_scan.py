"""Run MOJ-1 over the tracked Markdown docs (not part of the tripwire): which lines are damaged."""

import collections
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path.cwd()))
from tests.architecture.rules.mojibake import scan_mojibake  # noqa: E402

counts: collections.Counter[str] = collections.Counter()
lines: dict[str, list[int]] = collections.defaultdict(list)
for path in sorted(pathlib.Path("docs").rglob("*.md")):
    label = path.as_posix()
    for finding in scan_mojibake(path.read_text(encoding="utf-8"), label):
        counts[label] += 1
        if finding.line not in lines[label]:
            lines[label].append(finding.line)
for label, n in sorted(counts.items()):
    print(label, n, "findings on lines", lines[label][:20])
