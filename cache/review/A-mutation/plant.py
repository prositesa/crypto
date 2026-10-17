"""Planted violations on the second copy (work2): add or change a file, run the guard tests, restore."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"C:/Users/NSDAA/CRYPTO/.cache/review/A-mutation")
WORK = ROOT / "work2"
PY = r"C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
OUT = ROOT / "plant.jsonl"

GUARDS = [
    "tests/architecture",
    "tests/unit/binance_read/test_scope_law.py",
    "tests/unit/transport/test_surface.py",
    "tests/unit/boundary",
]


def run(targets: list[str]) -> tuple[int, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(WORK / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PYTHONUTF8", None)
    cmd = [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-header", "--tb=no", *targets]
    proc = subprocess.run(  # noqa: S603
        cmd, cwd=WORK, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=900, check=False,
    )
    return proc.returncode, proc.stdout + proc.stderr


def plant(pid: str, what: str, edits: list[tuple[str, str | None, str | None]]) -> None:
    """edits: (relative path, old or None for a new file, new text). Restores everything afterwards."""
    saved: dict[Path, str | None] = {}
    try:
        for rel, old, new in edits:
            path = WORK / rel
            saved[path] = path.read_text(encoding="utf-8") if path.exists() else None
            if old is None:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(new or "", encoding="utf-8", newline="")
            else:
                text = saved[path] or ""
                if text.count(old) != 1:
                    raise SystemExit(f"{pid}: {rel}: old text occurs {text.count(old)} times")
                path.write_text(text.replace(old, new or "", 1), encoding="utf-8", newline="")
        started = time.monotonic()
        code, out = run(GUARDS)
        failed = sorted({line.split(" ")[1].split("[")[0] for line in out.splitlines() if line.startswith("FAILED")})
    finally:
        for path, text in saved.items():
            if text is None:
                path.unlink(missing_ok=True)
            else:
                path.write_text(text, encoding="utf-8", newline="")
    record = {"id": pid, "what": what, "exit": code, "caught_by": failed, "seconds": round(time.monotonic() - started, 1)}
    with OUT.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")
    print(pid, "CAUGHT" if code != 0 else "MISSED", what, "->", failed, flush=True)


BIN = "src/trader/adapters/binance/"
MD = "src/trader/marketdata/"
TR = "src/trader/adapters/base/transport/"

PLANTS = [
    ("V01", "import websockets in the Binance stream decoder", [(BIN + "parse_stream.py", "import json\n", "import json\nimport websockets\n")]),
    ("V02", "import websockets in a new marketdata module", [(MD + "hub.py", None, "import websockets\n")]),
    ("V03", "marketdata imports the ws_transport module", [(MD + "hub.py", None, "from trader.adapters.base.transport import ws_transport\n")]),
    ("V04", "marketdata imports trader.config", [(MD + "hub.py", None, "import trader.config\n")]),
    ("V05", "marketdata imports trader.admin", [(MD + "hub.py", None, "import trader.admin.ctl\n")]),
    ("V06", "marketdata imports the Binance adapter", [(MD + "hub.py", None, "import trader.adapters.binance\n")]),
    ("V07", "marketdata imports ssl", [(MD + "hub.py", None, "import ssl\n")]),
    ("V08", "marketdata imports socket", [(MD + "hub.py", None, "import socket\n")]),
    ("V09", "a listenKey string literal in stream_names", [(BIN + "stream_names.py", "ROUTES_VERIFIED_ON: Final = \"2026-10-10\"", "ROUTES_VERIFIED_ON: Final = \"2026-10-10\"\n_X: Final = \"listenKey\"")]),
    ("V10", "a /private path literal in the transport", [(TR + "stream_model.py", "_HEADER_VALUE: Final", "_PRIVATE: Final = \"/private/ws\"\n_HEADER_VALUE: Final")]),
    ("V11", "an HTTP write verb literal in the decoder", [(BIN + "parse_stream.py", "_BOOK_EVENT: Final = \"bookTicker\"", "_VERB: Final = \"POST\"\n_BOOK_EVENT: Final = \"bookTicker\"")]),
    ("V12", "a user data stream identifier in the transport", [(TR + "stream_policy.py", "MAX_RETRY_AFTER_DIGITS: Final = 9", "user_data_stream: Final = 1\nMAX_RETRY_AFTER_DIGITS: Final = 9")]),
    ("V13", "a function that places an order in ws_transport", [(TR + "ws_transport.py", "class _NoRedirectConnect(connect):", "def place_order() -> None:\n    return None\n\n\nclass _NoRedirectConnect(connect):")]),
    ("V14", "an order.place method name in the decoder", [(BIN + "parse_stream.py", "_BOOK_EVENT: Final = \"bookTicker\"", "_M: Final = \"order.place\"\n_BOOK_EVENT: Final = \"bookTicker\"")]),
    ("V15", "a second module imports websockets in the transport package", [(TR + "stream_policy.py", "import re\n", "import re\nimport websockets\n")]),
    ("V16", "a ws-fapi host literal", [(BIN + "stream_names.py", "ROUTES_VERIFIED_ON: Final = \"2026-10-10\"", "ROUTES_VERIFIED_ON: Final = \"2026-10-10\"\n_H: Final = \"ws-fapi\"")]),
    ("V17", "an empty-package breach: code in trader.intel", [("src/trader/intel/leak.py", None, "X = 1\n")]),
    ("V18", "the stream decoder imports asyncio (binance package law)", [(BIN + "parse_stream.py", "import json\n", "import asyncio\nimport json\n")]),
    ("V19", "a lower-case http write verb literal (httpx upper-cases it)", [(BIN + "parse_stream.py", "_BOOK_EVENT: Final = \"bookTicker\"", "_VERB: Final = \"post\"\n_BOOK_EVENT: Final = \"bookTicker\"")]),
    ("V20", "a bytes literal naming the listenKey", [(BIN + "parse_stream.py", "_BOOK_EVENT: Final = \"bookTicker\"", "_RAW: Final = b\"listenKey\"\n_BOOK_EVENT: Final = \"bookTicker\"")]),
    ("V21", "the trader_domain seam imports trader (L0 law)", [("src/trader_domain/candles.py", "from collections.abc", "import trader.config\nfrom collections.abc")]),
    ("V22", "a user-data stream method name constructed by concatenation", [(BIN + "parse_stream.py", "_BOOK_EVENT: Final = \"bookTicker\"", "_JOIN: Final = \"listen\" + \"Key\"\n_BOOK_EVENT: Final = \"bookTicker\"")]),
    ("V23", "the stream catalog gets a private route kind", [("src/trader_domain/stream_seam.py", "    MARKET = \"MARKET\"\n", "    MARKET = \"MARKET\"\n    PRIVATE = \"PRIVATE\"\n")]),
]

if __name__ == "__main__":
    wanted = set(sys.argv[1:])
    for pid, what, edits in PLANTS:
        if wanted and pid not in wanted:
            continue
        plant(pid, what, edits)
