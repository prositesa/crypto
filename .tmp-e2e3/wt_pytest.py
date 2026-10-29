"""Run pytest with this worktree's src first on sys.path (no env changes)."""

import sys

WT = r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_727bfb2f-74e-13"
sys.path.insert(0, WT + r"\src")
sys.path.insert(0, WT)
import pytest  # noqa: E402

import trader_domain  # noqa: E402

assert trader_domain.__file__.startswith(WT), trader_domain.__file__
raise SystemExit(pytest.main(sys.argv[1:]))
