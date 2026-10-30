import os
import sys

sys.path.insert(0, os.path.join(os.getcwd(), "src"))
import pytest

sys.exit(pytest.main(sys.argv[1:]))
