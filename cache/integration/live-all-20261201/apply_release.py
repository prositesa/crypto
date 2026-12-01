"""Point the public-release gate at the all-coin live qualifications and deploy them.

Runs only after the sync lock is free. Does not touch tape data or break a lock.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import time
from pathlib import Path

ROOT = Path(r"C:/Users/NSDAA/CRYPTO")
HEAD = "650601bfc3d9802470d26c2e12608ec69d299c3c"
LOCK = ROOT / ".git/sync-state/lock"
PY = r"C:/Python314/python.exe"
QUALIFICATIONS = [
    ".cache/integration/qualifications/LIVE-ALL-HEAD-A/result.json",
    ".cache/integration/qualifications/LIVE-ALL-HEAD-B/result.json",
    ".cache/integration/qualifications/LIVE-ALL-20261201-NA/result.json",
    ".cache/integration/qualifications/LIVE-ALL-HEAD-NB/result.json",
]
FILES = [
    "scripts/public_market_recorder.py",
    "deploy/router/start-public-market.sh",
    "deploy/router/live.json",
]
LIVE_ENTRY = """    {
      "name": "live_config",
      "src": "repo/deploy/router/live.json",
      "dst": "/data/recorder/live.json",
      "mode": "0644",
      "test": {
        "argv": [
          "{python}",
          "-I",
          "public_release_receipts.py"
        ],
        "cwd": "cache/sync-router"
      },
      "after": [
        "/data/recorder/venv/bin/python",
        "-I",
        "/data/recorder/public_market_recorder.py",
        "check-config",
        "/data/recorder/live.json"
      ],
      "restart": [
        "sh",
        "/data/recorder/start-public-market.sh",
        "reload",
        "live",
        "live-binance",
        "live-bybit",
        "live-okx",
        "ratios",
        "history"
      ]
    }"""

RESTART = [
    "sh",
    "/data/recorder/start-public-market.sh",
    "reload",
    "live",
    "live-binance",
    "live-bybit",
    "live-okx",
    "ratios",
    "history",
]


def git(*args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(ROOT), *args],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return done.stdout.strip()


def wait_unlocked() -> None:
    deadline = time.time() + 1200
    while time.time() < deadline:
        if not LOCK.exists():
            return
        time.sleep(2)
    raise SystemExit("sync lock still held after 20 minutes")


def require_source() -> str:
    branch = git("branch", "--show-current")
    if branch != "main":
        raise SystemExit(f"refusing deploy: branch is {branch}")
    head = git("rev-parse", "HEAD")
    git("merge-base", "--is-ancestor", HEAD, "HEAD")
    changed = [line for line in git("diff", "--name-only", HEAD, "HEAD").splitlines() if line]
    if any(not line.startswith("docs/") for line in changed):
        raise SystemExit(f"code changed after qualification: {changed}")
    dirty = git("status", "--porcelain", "--untracked-files=no")
    if dirty:
        raise SystemExit(f"tracked changes: {dirty}")
    for relative in QUALIFICATIONS:
        result = json.loads((ROOT / relative).read_bytes())
        if result.get("head") != HEAD or result.get("status") != "GREEN":
            raise SystemExit(f"qualification is not this head: {relative}")
    return head


def write_proof(merged: str) -> None:
    review = {
        "head": HEAD,
        "status": "CLOSED0_SOURCE_REVIEW_ONLY",
        "findings": [],
        "note": (
            "All-coin crypto perpetual live workers. Combined live is retired. "
            "Prune stays off and the 23h overlap rotation is not in this release. "
            "Four official legs are GREEN on this head."
        ),
    }
    review_path = ROOT / ".cache/integration/live-all-20261201/review-650601bfc.json"
    review_path.write_bytes(json.dumps(review, indent=1).encode() + b"\n")
    release = {
        "format": 1,
        "status": "ALL4_GREEN_ON_650601BFC_DOCS_ONLY_AFTER",
        "qualified_head": HEAD,
        "merged_commit": merged,
        "qualifications": QUALIFICATIONS,
        "review": {
            "path": ".cache/integration/live-all-20261201/review-650601bfc.json",
            "sha256": hashlib.sha256(review_path.read_bytes()).hexdigest(),
        },
        "files": [
            {"path": path, "sha256": hashlib.sha256((ROOT / path).read_bytes()).hexdigest()}
            for path in FILES
        ],
    }
    proof = ROOT / ".cache/integration/live-all-20261201/qualified-release.json"
    proof.write_bytes(json.dumps(release, indent=1).encode() + b"\n")
    receipts = ROOT / ".cache/sync-router/public_release_receipts.py"
    text = receipts.read_text(encoding="utf-8")
    old_config = "CONFIG = CANON / '.cache/integration/kraken-ts-20261129/qualified-release.json'"
    new_config = "CONFIG = CANON / '.cache/integration/live-all-20261201/qualified-release.json'"
    old_payload = "PAYLOAD = {'deploy/router/venues.py'}"
    new_payload = (
        "PAYLOAD = {'scripts/public_market_recorder.py', "
        "'deploy/router/start-public-market.sh', 'deploy/router/live.json'}"
    )
    if old_config not in text or old_payload not in text:
        raise SystemExit("release gate text changed; not patched")
    receipts.write_text(
        text.replace(old_config, new_config, 1).replace(old_payload, new_payload, 1),
        encoding="utf-8",
        newline="\n",
    )


def patch_manifest() -> None:
    path = ROOT / ".cache/sync-router/manifest.json"
    text = path.read_text(encoding="utf-8")
    old = """      "restart": [
        "sh",
        "-c",
        "sh /data/recorder/start-public-market.sh reload ratios && sh /data/recorder/start-public-market.sh reload history && sh /data/recorder/start-public-market.sh reload live && sh /data/recorder/start-public-market.sh reload deribit && sh /data/recorder/start-public-market.sh reload liquidations"
      ]
    },
    {
      "name": "public_deribit_recorder","""
    new = """      "restart": null
    },
    {
      "name": "public_deribit_recorder","""
    if old not in text:
        raise SystemExit("recorder restart block not found")
    text = text.replace(old, new, 1)
    if '"name": "live_config"' not in text:
        suffix = '\n  ],\n  "format": 1,'
        pos = text.rfind(suffix)
        if pos < 0:
            raise SystemExit("manifest end not found")
        text = text[:pos] + ",\n" + LIVE_ENTRY + suffix + text[pos + len(suffix) :]
    path.write_text(text, encoding="utf-8", newline="\n")
    json.loads(path.read_bytes())


def future_recorder_restart() -> None:
    path = ROOT / ".cache/sync-router/manifest.json"
    text = path.read_text(encoding="utf-8")
    old = """      "name": "public_market_recorder",
      "src": "repo/scripts/public_market_recorder.py",
      "dst": "/data/recorder/public_market_recorder.py",
      "mode": "0644","""
    # Keep the next recorder-only deploy on the venue workers. This deploy already restarted.
    if old not in text:
        raise SystemExit("recorder entry moved; future restart not written")
    path.write_text(text.replace('"restart": null\n    },\n    {\n      "name": "public_deribit_recorder"',
        '"restart": [\n        "sh",\n        "/data/recorder/start-public-market.sh",\n        "reload",\n        "live",\n        "live-binance",\n        "live-bybit",\n        "live-okx",\n        "ratios",\n        "history"\n      ]\n    },\n    {\n      "name": "public_deribit_recorder"', 1),
        encoding="utf-8", newline="\n")
    json.loads(path.read_bytes())


def main() -> None:
    wait_unlocked()
    merged = require_source()
    write_proof(merged)
    patch_manifest()
    check = subprocess.run(
        [PY, "-I", "public_release_receipts.py"],
        cwd=ROOT / ".cache/sync-router",
        check=False,
        text=True,
        timeout=60,
    )
    if check.returncode != 0:
        raise SystemExit(check.stderr or check.stdout or "release gate refused")
    print(check.stdout.strip())
    deploy = subprocess.run(
        [
            PY,
            "-I",
            "scripts/sync_state.py",
            "deploy",
            "--yes",
            "--only",
            "public_market_recorder",
            "start_public_market",
            "live_config",
        ],
        cwd=ROOT,
        check=False,
        text=True,
        timeout=600,
    )
    print(deploy.stdout)
    print(deploy.stderr)
    if deploy.returncode != 0:
        raise SystemExit(deploy.returncode)
    future_recorder_restart()
    print("DEPLOY_OK")


if __name__ == "__main__":
    main()
