"""Build epoch-4 sources from the exact HEAD preimages and the declared edit table.

Run with: C:/Python314/python.exe -I build_epoch4.py <epoch4 folder>
Writes <epoch4>/source/<path> for the three production files and copies the new test from
<epoch4>/new-test/. Every edit's old text must occur exactly once before it is applied and its
new text exactly once in the final file, so the inverse is well defined.
"""

import hashlib
import importlib.util
import json
import shutil
import sys
from pathlib import Path

EPOCH4 = Path(sys.argv[1]).resolve()
PREIMAGES = EPOCH4.parent / "preimages"

spec = importlib.util.spec_from_file_location("edits_epoch4", EPOCH4 / "tools" / "edits_epoch4.py")
assert spec is not None and spec.loader is not None
edits = importlib.util.module_from_spec(spec)
spec.loader.exec_module(edits)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


texts: dict[str, str] = {}
for _hunk, path, _old, _new in edits.EDITS:
    if path not in texts:
        texts[path] = (PREIMAGES / path).read_bytes().decode("utf-8")
for hunk, path, old, new in edits.EDITS:
    count = texts[path].count(old)
    assert count == 1, (hunk, "old occurrences", count)
    texts[path] = texts[path].replace(old, new)
for hunk, path, _old, new in edits.EDITS:
    count = texts[path].count(new)
    assert count == 1, (hunk, "new occurrences", count)

result: dict[str, object] = {}
for path, text in texts.items():
    target = EPOCH4 / "source" / path
    target.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode("utf-8")
    target.write_bytes(data)
    result[path] = {"sha256": sha(data), "bytes": len(data)}
test_source = EPOCH4 / "new-test" / edits.NEW_TEST
test_target = EPOCH4 / "source" / edits.NEW_TEST
test_target.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(test_source, test_target)
data = test_target.read_bytes()
result[edits.NEW_TEST] = {"sha256": sha(data), "bytes": len(data)}
print(json.dumps(result, indent=1))
