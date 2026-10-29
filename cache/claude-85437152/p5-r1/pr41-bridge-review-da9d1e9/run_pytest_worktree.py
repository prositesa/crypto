"""Run pytest with the reviewed worktree's own src and tests first on sys.path."""

import os
import sys

ROOT = sys.argv[1]
sys.path[:0] = [ROOT, ROOT + "/src"]
os.chdir(ROOT)

import pytest  # noqa: E402

sys.exit(pytest.main(sys.argv[2:]))
