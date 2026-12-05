"""Build an isolated source packet using Path/AST only; execute no product or child code."""

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AUTHOR = ROOT.parent / "p13-resume-20261202"
RELATIVE = Path("src/trader/sys/service/paper_profiles.py")
before = (AUTHOR / RELATIVE).read_bytes()
text = before.decode("utf-8")
old_import = "from trader.config.keys import PAPER_FAULT_RATE, PAPER_SEED"
new_import = (
    "from trader.config.keys import "
    "PAPER_FAULT_RATE, PAPER_QUEUE_AHEAD_FACTOR, PAPER_SEED"
)
marker = "    def risk_selection(self, *, deadline_ns: int) -> PaperRiskSelection:\n"
method = '''    def queue_ahead_factor(self, *, deadline_ns: int) -> Decimal:
        """The original configured queue factor, without any calibration or permission claim."""
        self.check_current(deadline_ns=deadline_ns)
        return self._origin.compiled.settings.get(PAPER_QUEUE_AHEAD_FACTOR)

'''
newline = "\r\n" if "\r\n" in text else "\n"
normalized = text.replace("\r\n", "\n")
if normalized.count(old_import) != 1 or normalized.count(marker) != 1:
    raise ValueError("original import/method insertion context changed")
if "def queue_ahead_factor(" in normalized:
    raise ValueError("candidate read port collides with an existing source method")
after = normalized.replace(old_import, new_import).replace(marker, method + marker)
after_bytes = after.replace("\n", newline).encode("utf-8")
paths = {
    str(RELATIVE).replace("\\", "/"): (before, after_bytes),
}
for relative, (old, new) in paths.items():
    ast.parse(new.decode("utf-8"), filename=relative)
    compile(new, relative, "exec")
    for kind, raw in (("beforeimages", old), ("afterimages", new)):
        path = ROOT / kind / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)

manifest = []
for relative in (
    "src/trader/sys/service/paper_profiles.py",
    "src/trader/sys/service/native_paper_v2.py",
    "tests/unit/service/test_native_paper_v2.py",
):
    path = ROOT / "afterimages" / relative
    raw = path.read_bytes()
    ast.parse(raw.decode("utf-8"), filename=relative)
    compile(raw, relative, "exec")
    old_path = AUTHOR / relative
    old = old_path.read_bytes() if old_path.exists() else None
    if relative != str(RELATIVE).replace("\\", "/") and old is not None:
        raise ValueError(f"new path already exists: {relative}")
    manifest.append(
        {
            "path": relative,
            "before_sha256": None if old is None else hashlib.sha256(old).hexdigest(),
            "after_sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw),
            "validation": "AST_AND_COMPILE_ONLY",
        }
    )

(ROOT / "manifest.json").write_text(
    json.dumps(
        {
            "scope": "candidate-only original-input queue-v2 factory; no H6/STRESS2 claim",
            "runtime": "UNRUN",
            "cli_statics": "UNRUN",
            "paths": manifest,
        },
        indent=2,
    )
    + "\n",
    encoding="utf-8",
)
print(json.dumps(manifest, indent=2))
