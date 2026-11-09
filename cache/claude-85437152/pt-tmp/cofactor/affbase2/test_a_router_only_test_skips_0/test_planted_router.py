
import os

import pytest
from scripts.linux_gate import ROUTER_ONLY_REASON, on_router_target


@pytest.mark.skipif(not on_router_target(os.environ), reason=ROUTER_ONLY_REASON)
def test_router_only():
    pass
