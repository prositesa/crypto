import ast
from tests.architecture.rules.scope import scan_scope_law

SRC = '''"""Phase 4 risk."""
import socket
import subprocess
LK = "listenKey"
URL = "https://fapi.binance.com"
class RiskEngine:
    pass
def cancel_order():
    return 1
'''

def test_show():
    for v in scan_scope_law(ast.parse(SRC), "src/trader/risk/__init__.py"):
        print("FINDING", repr(v))
    assert False
