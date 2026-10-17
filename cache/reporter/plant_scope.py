"""Throwaway: does the scope-law scanner see planted write-capable code? (no file is written to src)"""
import ast
import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
from tests.architecture.rules.scope import scan_scope_law  # noqa: E402

PLANTS = {
    "import-subprocess": "import subprocess\n",
    "import-requests": "import requests\n",
    "import-socket": "import socket\n",
    "def-cancel_order": "def cancel_order(order_id):\n    return order_id\n",
    "def-place_order": "def place_order(symbol, qty):\n    return symbol\n",
    "order-url": 'URL = "https://fapi.binance.com/fapi/v1/order"\n',
    "leverage-path": 'PATH = "/fapi/v1/leverage"\n',
    "listenKey-path": 'PATH = "/fapi/v1/listenKey"\n',
    "withdraw-path": 'PATH = "/sapi/v1/capital/withdraw/apply"\n',
    "post-literal": 'METHOD = "POST"\n',
    "delete-literal": 'METHOD = "DELETE"\n',
    "innocent": "VALUE = 1\n",
}
caught = 0
for name, src in PLANTS.items():
    found = scan_scope_law(ast.parse(src), f"src/trader/planted/{name}.py")
    verdict = "CAUGHT" if found else "not flagged"
    if found:
        caught += 1
    print(f"{name:20s} {verdict}  {[getattr(f, 'rule', None) for f in found][:2]}")
print("caught", caught, "of", len(PLANTS) - 1, "plants (innocent control must stay not flagged)")
