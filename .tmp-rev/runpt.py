import os
import sys

WT = r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_cdbf6774-8c9-8"
sys.path[:0] = [os.path.join(WT, "src"), WT]
os.chdir(WT)
import pytest  # noqa: E402

import trader  # noqa: E402

assert os.path.normcase(trader.__file__).startswith(
    os.path.normcase(os.path.join(WT, "src"))
), trader.__file__
sys.exit(pytest.main(sys.argv[1:]))
