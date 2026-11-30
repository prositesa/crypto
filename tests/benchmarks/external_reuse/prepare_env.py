"""Prepare isolated public benchmark dependencies, never the product environment."""

from __future__ import annotations

import importlib.metadata
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from common import run_child
from pip._vendor.packaging.tags import sys_tags
from pip._vendor.packaging.utils import parse_wheel_filename


REQUESTS = {
    "ccxt": "4.5.94",
    "cryptofeed": "3.0.5",
    "order_book": "1.2.1",
    "nautilus_trader": "1.231.0",
    "hummingbot": "20261118",
}


def metadata(name: str, version: str | None) -> dict[str, Any]:
    suffix = f"/{version}" if version else ""
    url = f"https://pypi.org/pypi/{name}{suffix}/json"
    with urllib.request.urlopen(url, timeout=30) as response:
        result = json.load(response)
    info = result["info"]
    return {
        "name": name,
        "version": info["version"],
        "requires_python": info["requires_python"],
        "project_urls": info.get("project_urls"),
        "requires_dist": info.get("requires_dist"),
        "files": [
            {"filename": row["filename"], "sha256": row["digests"]["sha256"], "url": row["url"]}
            for row in result["urls"]
        ],
        "source": url,
    }


def prepare(root: Path, names: list[str], *, allow_source_build: bool = False) -> dict[str, Any]:
    root.mkdir(parents=True, exist_ok=True)
    constraints = root / "base-constraints.txt"
    rows = sorted({f"{d.metadata['Name']}=={d.version}" for d in importlib.metadata.distributions()})
    constraints.write_text("\n".join(rows) + "\n", encoding="utf-8")
    results: dict[str, Any] = {}
    for name in names:
        directory = root / name
        directory.mkdir(exist_ok=True)
        try:
            public = metadata(name, REQUESTS[name])
        except (OSError, ValueError, urllib.error.URLError) as exc:
            results[name] = {"status": "METADATA_UNAVAILABLE", "error": str(exc)}
            continue
        # Do not execute an unrelated similarly named distribution.
        urls = json.dumps(public.get("project_urls", {})).lower()
        expected = {
            "hummingbot": "hummingbot",
            "nautilus_trader": "nautilus",
            "ccxt": "ccxt",
            "cryptofeed": "cryptofeed",
            "order_book": "orderbook",
        }[name]
        if expected not in urls:
            results[name] = {"status": "PROJECT_IDENTITY_UNCONFIRMED", "metadata": public}
            continue
        if not allow_source_build:
            supported = set(sys_tags())
            wheels = [row for row in public["files"] if row["filename"].endswith(".whl")]
            compatible = [row for row in wheels
                          if supported.intersection(parse_wheel_filename(row["filename"])[3])]
            if not compatible:
                results[name] = {"status": "NO_COMPATIBLE_PUBLISHED_WHEEL", "metadata": public,
                                 "reason": "No published wheel matches this interpreter/platform; no forced ABI"}
                print(f"EXTERNAL_SETUP {name} NO_COMPATIBLE_PUBLISHED_WHEEL", flush=True)
                continue
        report = directory / "pip-report.json"
        command = [
            sys.executable, "-m", "pip", "--isolated", "install", "--disable-pip-version-check",
            "--no-input", "--no-warn-script-location", "--index-url", "https://pypi.org/simple",
            "--target", str(directory / "site"),
            "--report", str(report),
        ]
        # CCXT's exact cffi==2.0.0 conflicts with the product's cffi==2.1.1.
        # Its separately imported diagnostic closure is not a deployable Core merge.
        if name != "ccxt":
            command += ["--constraint", str(constraints)]
        if not allow_source_build:
            command += ["--only-binary", ":all:"]
        command += [f"{name}=={public['version']}"]
        done = run_child(command, log=directory / "install.log", timeout=600)
        text = (directory / "install.log").read_text(encoding="utf-8", errors="replace")
        results[name] = {
            "status": "INSTALLED" if done["exit"] == 0 else "INSTALL_FAILED",
            "metadata": public,
            **done,
            "install_tail": text[-6000:],
            "pip_report": json.loads(report.read_text(encoding="utf-8")) if report.exists() else None,
            "target": str(directory / "site"),
            "source_build": allow_source_build,
            "uses_product_dependency_constraints": name != "ccxt",
            "integration_limit": "CCXT dependency conflict: isolated comparison only; no Core dependency change" if name == "ccxt" else "",
        }
        print(f"EXTERNAL_SETUP {name} {results[name]['status']}", flush=True)
    return results
