"""Read immutable actual Git source, run AST-only checks, retain source hash/results."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = "19865dcb0cab745557d66605db1129079c2c27fe"
PATHS = [
    "src/trader/sys/service/paper_protection_source.py",
    "tests/unit/sim/test_venue_core.py",
    "tests/unit/execution/test_plan.py",
    "tests/unit/service/test_native_paper_fill_protection.py",
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location(
        "strict_projection_guard", HERE / "strict_projection_guard.py"
    )
    assert spec is not None and spec.loader is not None
    guard = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = guard
    spec.loader.exec_module(guard)
    start = time.perf_counter()
    rows = []
    for path in PATHS:
        raw = subprocess.run(
            ["git", "show", f"{SOURCE}:{path}"],
            cwd=args.root,
            check=True,
            stdout=subprocess.PIPE,
            timeout=30,
        ).stdout
        text = raw.decode("utf-8")
        findings = guard.check_source(text, path)
        corrected = text.replace('request.model_dump(mode="python")', "dict(request)")
        corrected = corrected.replace('base.model_dump(mode="python")', "dict(base)")
        corrected = corrected.replace(
            'context.position.model_dump(mode="python")', "dict(context.position)"
        )
        after = guard.check_source(corrected, path)
        assert findings and not after, (path, findings, after)
        rows.append(
            {
                "path": path,
                "source_sha256": hashlib.sha256(raw).hexdigest(),
                "before": [asdict(f) for f in findings],
                "corrected_text_only_count": len(after),
            }
        )
    result = {
        "source_commit": SOURCE,
        "status": "GREEN_TOOL_CONTROLS",
        "rows": rows,
        "elapsed_seconds": time.perf_counter() - start,
        "product_imports": 0,
        "product_execution": 0,
    }
    (HERE / "actual-source-result.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "source": SOURCE,
                "before_findings_by_file": [len(r["before"]) for r in rows],
                "after_findings": 0,
                "elapsed_seconds": result["elapsed_seconds"],
            }
        )
    )


if __name__ == "__main__":
    main()
