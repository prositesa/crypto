"""Run pytest against the worktree's own src (the shared .venv is an editable install of main)."""

import sys

WT = "C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_727bfb2f-74e-15"
sys.path.insert(0, WT + "/src")
sys.path.insert(0, WT)
import pytest  # noqa: E402
import trader  # noqa: E402

assert trader.__file__.replace("\\", "/").startswith(WT), trader.__file__
sys.exit(pytest.main(sys.argv[1:]))
