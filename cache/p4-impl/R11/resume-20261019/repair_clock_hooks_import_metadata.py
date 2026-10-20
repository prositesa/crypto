"""Preserve generated unexecuted candidate; correct scope and bind setup-file stability."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
path = HERE / "check_runtime_clock_hooks_import_linux.py"
raw = path.read_bytes()
assert hashlib.sha256(raw).hexdigest() == "0fe7deab2c9ff106c6527e4dda8f2647c1dcc507675acfd6cfccf90474d72159"
with (HERE / "runtime-clock-hooks-history/import-recheck-first-0fe7.py").open("xb") as stream:
    stream.write(raw)
text = raw.decode()
old = "Focused R11 actual clock-hook migration, affected fixture/runtime modules plus five architecture controls;926inputs; no source freshness or full gate or phase acceptance"
new = "ONE original fresh-process no-ctl import node; fixed runtime plus readonly real source-path installation;926inputs; prior RED retained, no phase acceptance"
assert text.count(old) == 1
text = text.replace(old, new)
old = "    complete = bool(result.get(\"complete\")) and error is None and before==after and pins_unchanged\n"
new = "    site_unchanged = sha(SITE_FILE.read_bytes()) == SITE_SHA256\n    complete = bool(result.get(\"complete\")) and error is None and before==after and pins_unchanged and site_unchanged\n"
assert text.count(old) == 1
text = text.replace(old, new)
text = text.replace('"site_file_unchanged":sha(SITE_FILE.read_bytes())==SITE_SHA256', '"site_file_unchanged":site_unchanged')
path.write_text(text, encoding="utf-8", newline="\n")
receipt = {"utc": datetime.now(UTC).isoformat(), "status": "UNEXECUTED_GENERATED_METADATA_REPAIR",
    "before": hashlib.sha256(raw).hexdigest(), "after": hashlib.sha256(path.read_bytes()).hexdigest(),
    "scope_correction_only": True, "setup_stability_required_for_complete": True,
    "product_or_test_edits": 0, "test_execution": False}
with (HERE / "runtime-clock-hooks-import-recheck-metadata-repair.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(receipt, stream, indent=2)
    stream.write("\n")
print(json.dumps(receipt))
