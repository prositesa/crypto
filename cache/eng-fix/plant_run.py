"""Plant violations in a COPY of the tree and report which test sets go red (the real tree is never touched)."""

import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO/.cache/eng-fix/plant")
PYTHON = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
SETS = {
    "tripwires": ["tests/architecture/test_tripwires.py"],
    "surface": ["tests/unit/transport/test_surface.py"],
}
MARKETDATA = "src/trader/marketdata/plant.py"
TRANSPORT = "src/trader/adapters/base/transport"

# (name, path, text, mode) mode "new" writes a file, "append" appends to an existing one
PLANTS = [
    ("T12 def cancel_all", MARKETDATA, "def cancel_all() -> None: ...\n", "new"),
    ("T13 def cancel_all_orders", MARKETDATA, "def cancel_all_orders() -> None: ...\n", "new"),
    ("T14 def place_limit_order", MARKETDATA, "def place_limit_order() -> None: ...\n", "new"),
    ("T15 async def new_market_order", f"{TRANSPORT}/plant.py", "async def new_market_order() -> None: ...\n", "new"),
    ("close_all_positions", MARKETDATA, "def close_all_positions() -> None: ...\n", "new"),
    ("flatten_all", MARKETDATA, "def flatten_all() -> None: ...\n", "new"),
    ("liquidate_all", MARKETDATA, "def liquidate_all() -> None: ...\n", "new"),
    ("cancel_everything", MARKETDATA, "def cancel_everything() -> None: ...\n", "new"),
    ("set_leverage", MARKETDATA, "def set_leverage() -> None: ...\n", "new"),
    ("change_margin_type", MARKETDATA, "def change_margin_type() -> None: ...\n", "new"),
    ("post_order", MARKETDATA, "def post_order() -> None: ...\n", "new"),
    ("placeLimitOrder", MARKETDATA, "def placeLimitOrder() -> None: ...\n", "new"),
    ("client.cancel_all_orders()", MARKETDATA, "client.cancel_all_orders()\n", "new"),
    ("client.order_place()", MARKETDATA, "client.order_place()\n", "new"),
    ("getattr cancel_order", MARKETDATA, "getattr(c, 'cancel_order')\n", "new"),
    ("str cancelAllOpenOrders", MARKETDATA, "M = 'cancelAllOpenOrders'\n", "new"),
    ("str /fapi/v1/order", MARKETDATA, "P = '/fapi/v1/order'\n", "new"),
    ("str /fapi/v1/allOpenOrders", MARKETDATA, "P = '/fapi/v1/allOpenOrders'\n", "new"),
    ("str /fapi/v1/leverage", MARKETDATA, "P = '/fapi/v1/leverage'\n", "new"),
    ("str newOrder", MARKETDATA, "M = 'newOrder'\n", "new"),
    ("T24 client.post in httpx2", f"{TRANSPORT}/httpx2_transport.py", "\n\nasync def _plant(client):\n    await client.post('x')\n", "append"),
    ("T26 VERB = 'post' (new file)", f"{TRANSPORT}/plant.py", "VERB = 'post'\n", "new"),
    ("X09 conn.put in stdlib", f"{TRANSPORT}/stdlib_transport.py", "\n\ndef _plant(conn):\n    conn.put(b'x')\n", "append"),
    ("X10 conn.delete in ws", f"{TRANSPORT}/ws_transport.py", "\n\ndef _plant(conn):\n    conn.delete('p')\n", "append"),
    ("b'POST' in marketdata", MARKETDATA, "V = b'POST'\n", "new"),
    ("HttpMethod['PO'+'ST']", MARKETDATA, "m = HttpMethod['PO' + 'ST']\n", "new"),
    ("HttpMethod.POST in marketdata", MARKETDATA, "m = HttpMethod.POST\n", "new"),
    ("lower post in marketdata", MARKETDATA, "async def f(client):\n    await client.post('x')\n", "new"),
    ("request lower verb", MARKETDATA, "client.request('post', url)\n", "new"),
]


def run(sets: dict[str, list[str]]) -> dict[str, bool]:
    result: dict[str, bool] = {}
    for label, args in sets.items():
        done = subprocess.run(  # noqa: S603
            [PYTHON, "-m", "pytest", *args, "-q", "-x", "-p", "no:cacheprovider", "--no-header", "--tb=no"],
            cwd=ROOT, capture_output=True, text=True, timeout=300, check=False,
        )
        result[label] = done.returncode != 0
    return result


(ROOT / "src/trader/marketdata").mkdir(exist_ok=True)
baseline = run(SETS)
print("baseline red:", baseline)
for name, rel, text, mode in PLANTS:
    path = ROOT / rel
    original = path.read_bytes() if path.exists() else None
    if mode == "new":
        path.write_text(text, encoding="utf-8", newline="\n")
    else:
        assert original is not None
        path.write_bytes(original + text.encode("utf-8"))
    try:
        red = run(SETS)
    finally:
        if original is None:
            path.unlink()
        else:
            path.write_bytes(original)
    caught = [label for label, value in red.items() if value]
    print(f"{'caught' if caught else 'MISSED'}: {name} -> {caught}")
