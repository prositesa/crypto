"""Copy the private Linux run receipts out of the scratch closures and pin every epoch-4 file.

Run: C:/Python314/python.exe -I pin_evidence_epoch4.py <epoch4 folder>
Writes evidence/linux-gate/<tree>/<label>/<run>/{summary.json,*.log} and evidence-pins-epoch4.json.
The scratch closures w0/w3/w3f/w4 are reproducible (git archive of HEAD 8bf76011f plus the
overlay) and are not pinned file by file; their run receipts are copied and pinned instead.
"""

import hashlib
import json
import shutil
import sys
from pathlib import Path

EPOCH4 = Path(sys.argv[1]).resolve()
SCRATCH = ("w0", "w3", "w3f", "w4")

for tree in SCRATCH:
    gate = EPOCH4 / tree / ".cache" / "linux-gate"
    if not gate.is_dir():
        continue
    for label in sorted(p for p in gate.iterdir() if p.is_dir()):
        for run in sorted(p for p in label.iterdir() if p.is_dir()):
            target = EPOCH4 / "evidence" / "linux-gate" / tree / label.name / run.name
            target.mkdir(parents=True, exist_ok=True)
            for item in sorted(run.iterdir()):
                if item.is_file():
                    shutil.copyfile(item, target / item.name)

pins = []
for path in sorted(EPOCH4.rglob("*")):
    rel = path.relative_to(EPOCH4).as_posix()
    if not path.is_file() or rel.split("/")[0] in SCRATCH or rel == "evidence-pins-epoch4.json":
        continue
    data = path.read_bytes()
    pins.append({"path": rel, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
document = {"root": str(EPOCH4), "count": len(pins), "pins": pins}
(EPOCH4 / "evidence-pins-epoch4.json").write_text(
    json.dumps(document, indent=1) + "\n", encoding="utf-8", newline="\n"
)
print(json.dumps({"count": len(pins)}))
