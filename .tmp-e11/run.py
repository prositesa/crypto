import os, sys
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(root, "src"), root]
os.chdir(root)
import pytest
raise SystemExit(pytest.main(["-p", "no:cacheprovider", "--basetemp", os.path.join(root, ".tmp-e11", "pt"), *sys.argv[1:]]))
