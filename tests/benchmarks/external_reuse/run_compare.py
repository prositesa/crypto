"""Run isolated real-package diagnostic comparisons and emit a portable receipt."""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import json
import os
import platform
import subprocess
import sys
from pathlib import Path
from typing import Any

from prepare_env import prepare
from common import run_child


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
COMPONENTS = {
    "ccxt": ("ccxt_compare.py", ["ccxt"]),
    "market": ("market_compare.py", ["cryptofeed", "order_book"]),
    "orders": ("orders_compare.py", ["hummingbot", "nautilus_trader"]),
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="/scratch/external-reuse")
    parser.add_argument("--only", choices=["all", "market-orders", *COMPONENTS], default="all")
    parser.add_argument("--samples", type=int, default=9)
    parser.add_argument("--loops", type=int, default=100)
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--hb-compat", action="store_true")
    args = parser.parse_args()
    directory = Path(args.root)
    directory.mkdir(parents=True, exist_ok=True)
    if args.hb_compat:
        chosen = {"orders": COMPONENTS["orders"]}
    elif args.only == "all":
        chosen = COMPONENTS
    elif args.only == "market-orders":
        chosen = {name: COMPONENTS[name] for name in ("market", "orders")}
    else:
        chosen = {args.only: COMPONENTS[args.only]}
    packages = list(dict.fromkeys(name for _, names in chosen.values() for name in names))
    setup = {} if args.hb_compat else prepare(directory / "packages", packages)
    result: dict[str, Any] = {
        "kind": "DIAGNOSTIC_COMPARISON_NOT_PHASE_ACCEPTANCE",
        "platform": platform.platform(),
        "python": sys.version,
        "samples": args.samples,
        "loops": args.loops,
        "setup": setup,
        "source_hashes": {
            path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(HERE.rglob("*"))
            if path.is_file() and path.suffix in {".py", ".json"}
        },
        "components": {},
    }
    if not args.prepare_only:
        for name, (script, dependencies) in chosen.items():
            paths = [row["target"] for dependency in dependencies
                     if (row := setup.get(dependency, {})).get("status") == "INSTALLED"]
            output = directory / f"{name}.json"
            command = [sys.executable, str(HERE / script), "--output", str(output),
                       "--samples", str(args.samples), "--loops", str(args.loops)]
            if args.hb_compat:
                command += ["--bootstrap-py313"]
            env = {
                **os.environ,
                "PYTHONPATH": os.pathsep.join([*paths, str(ROOT), str(ROOT / "src"), str(HERE)]),
                "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
            }
            try:
                done = run_child(command, env=env, log=directory / f"{name}.log", timeout=600)
                result["components"][name] = {
                    **done,
                    "report": json.loads(output.read_text(encoding="utf-8")) if output.exists() else None,
                    "log": (directory / f"{name}.log").read_text(encoding="utf-8", errors="replace"),
                }
            except subprocess.TimeoutExpired as exc:
                result["components"][name] = {"status": "SUBJECT_TIMED_OUT", "seconds": exc.timeout}
            except (OSError, ValueError) as exc:
                result["components"][name] = {
                    "status": "HARNESS_OR_ARTIFACT_ERROR", "error": f"{type(exc).__name__}: {exc}",
                    "log": (directory / f"{name}.log").read_text(encoding="utf-8", errors="replace")
                    if (directory / f"{name}.log").exists() else "",
                }
            print(f"EXTERNAL_COMPONENT {name} exit={result['components'][name].get('exit')}", flush=True)
    raw = json.dumps(result, sort_keys=True, default=str).encode("utf-8")
    (directory / "bundle.json").write_bytes(raw + b"\n")
    zipped = gzip.compress(raw)
    print("EXTERNAL_COMPARISON_SHA256=" + hashlib.sha256(raw).hexdigest(), flush=True)
    print("EXTERNAL_COMPARISON_GZIP_BASE64=" + base64.b64encode(zipped).decode("ascii"), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
