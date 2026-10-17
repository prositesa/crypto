"""Test leg of a router manifest entry whose code needs Linux (fcntl, websockets): runs the offline suite of
the current folder in a Docker container with no network (kr-design PLAN.md LA-KR6). Laptop only, never a
router file. Usage, as a manifest test argv with cwd cache/venues or cache/recorder:

    {python} -I ../sync-router/docker_unittest.py

Exits non-zero when Docker is down, the image is missing (--pull=never) or a test fails, so the deploy
is refused.
"""

import os
import subprocess
import sys

IMAGE = "python:3.14-slim-trixie@sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170"


def main() -> int:
    folder = os.path.abspath(os.getcwd())
    argv = [
        "docker", "run", "--rm", "--network", "none", "--pull=never", "--tmpfs", "/tmp",
        "-v", f"{folder}:/src:ro", IMAGE,
        "sh", "-c", "cp -r /src /tmp/w && cd /tmp/w && unset START_SCRIPT_TEST && "
        "python -I -B -m unittest discover -s tests -t .",
    ]
    env = dict(os.environ, MSYS_NO_PATHCONV="1")
    try:
        return subprocess.run(argv, env=env, timeout=1800).returncode
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"docker_unittest: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
