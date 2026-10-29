import os, sys
root = r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_727bfb2f-74e-9"
os.chdir(root)
sys.path.insert(0, os.path.join(root, "src"))
sys.path.insert(0, root)
import pytest
import trader, trader_domain
assert trader.__file__.startswith(root), trader.__file__
assert trader_domain.__file__.startswith(root), trader_domain.__file__
sys.exit(pytest.main(sys.argv[1:]))
