"""Scratch prototype: do the proposed Phase 3 modules keep the 11 import-linter contracts, and does a
12th contract (marketdata imports no adapter) break exactly on its own violation?"""
import os, shutil, subprocess, sys, pathlib, re, tempfile
ROOT = pathlib.Path(r"C:\Users\NSDAA\CRYPTO")
DRIVER = "import sys\nfrom importlinter.cli import lint_imports\nsys.exit(lint_imports(no_cache=True, no_logo=True))\n"
VERDICT = re.compile(r"^(?P<name>.+) (?P<verdict>KEPT|BROKEN)\s*$")

def build(base: pathlib.Path, files: dict[str, str], pyproject_text: str | None = None):
    base.mkdir(parents=True, exist_ok=True)
    (base / "pyproject.toml").write_text(pyproject_text or (ROOT / "pyproject.toml").read_text(encoding="utf-8"), encoding="utf-8")
    for init in sorted((ROOT / "src").rglob("__init__.py")):
        t = base / "src" / init.relative_to(ROOT / "src"); t.parent.mkdir(parents=True, exist_ok=True); t.write_text("", encoding="utf-8")
    for rel, text in files.items():
        t = base / "src" / rel; t.parent.mkdir(parents=True, exist_ok=True); t.write_text(text, encoding="utf-8")

def run(base: pathlib.Path):
    env = {**os.environ, "PYTHONPATH": str(base / "src"), "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1", "COLUMNS": "1000", "NO_COLOR": "1"}
    done = subprocess.run([sys.executable, "-c", DRIVER], cwd=base, env=env, capture_output=True, text=True, encoding="utf-8", check=False)
    out = done.stdout + done.stderr
    verdicts = {m["name"]: m["verdict"] for line in out.splitlines() if (m := VERDICT.match(line))}
    return done.returncode, verdicts, out

PROPOSED = {
  # L0 (pure)
  "trader_domain/market_models.py": "from decimal import Decimal\nimport dataclasses\nfrom trader_domain import clock\n",
  "trader_domain/order_book.py": "from trader_domain import market_models\n",
  "trader_domain/stream_seam.py": "from trader_domain import clock\n",
  # transport implementation: the only importer of websockets and ssl
  "trader/adapters/base/transport/ws_transport.py": "import websockets\nimport ssl\nfrom trader_domain import stream_seam\n",
  # binance: pure names + parsers + market client (no websockets, no ws_transport)
  "trader/adapters/binance/stream_names.py": "from trader_domain import market_models\n",
  "trader/adapters/binance/market_client.py": "from trader.adapters.base import transport\nfrom trader_domain import market_models\n",
  # marketdata: L0 only
  "trader/marketdata/hub.py": "import asyncio\nfrom trader_domain import stream_seam, order_book, market_models, clock\n",
  # sys.marketcheck: may import marketdata and sys.preflight.model
  "trader/sys/marketcheck/checks.py": "from trader.marketdata import hub\nfrom trader.sys.preflight import model\n",
  # composition root: everything
  "trader/admin/ctl/market.py": "from trader.marketdata import hub\nfrom trader.adapters.binance import market_client\nfrom trader.adapters.base.transport import ws_transport\nfrom trader.sys.marketcheck import checks\n",
  # an engine that reads the market through the hub
  "trader/risk/reader.py": "from trader.marketdata import hub\nfrom trader_domain import market_models\n",
}
tmp = pathlib.Path(tempfile.mkdtemp(prefix="proto-", dir=str(pathlib.Path(__file__).parent)))
try:
    # A: today's pyproject, proposed modules: must still keep all 11 contracts (the risk engine imports marketdata: allowed)
    a = tmp / "a"; build(a, PROPOSED); rc, v, out = run(a)
    print("A proposed tree, current contracts: rc", rc, "contracts", len(v), "BROKEN:", [k for k, x in v.items() if x == "BROKEN"])
    # B: marketdata imports an adapter module, current pyproject: only effect on risk -> marketdata -> adapters
    b = tmp / "b"; files = dict(PROPOSED); files["trader/marketdata/hub.py"] += "from trader.adapters.base.transport import stream_x\n"; files["trader/adapters/base/transport/stream_x.py"] = ""
    build(b, files); rc, v, out = run(b)
    print("B marketdata -> adapters (risk imports marketdata), current contracts: rc", rc, "BROKEN:", [k for k, x in v.items() if x == "BROKEN"])
    # C: binance imports ws_transport directly, current contracts
    c = tmp / "c"; files = dict(PROPOSED); files["trader/adapters/binance/market_client.py"] += "from trader.adapters.base.transport import ws_transport\n"
    build(c, files); rc, v, out = run(c)
    print("C binance -> ws_transport module, current contracts: rc", rc, "BROKEN:", [k for k, x in v.items() if x == "BROKEN"])
    # D: binance imports websockets directly
    d = tmp / "d"; files = dict(PROPOSED); files["trader/adapters/binance/market_client.py"] += "import websockets\n"
    build(d, files); rc, v, out = run(d); print("D binance -> websockets: BROKEN:", [k for k, x in v.items() if x == "BROKEN"])
    # E: add contract 12 and re-run B and A
    toml = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    new = '''
[[tool.importlinter.contracts]]
id = "AR-D-08-MD"
name = "AR-D-08: market data never imports an adapter or the admin package"
type = "forbidden"
source_modules = ["trader.marketdata"]
forbidden_modules = ["trader.adapters", "trader.admin"]
broken_contract_guidance = "x"
'''
    toml2 = toml.replace("# END IMPORT-LINTER CONTRACTS", new + "# END IMPORT-LINTER CONTRACTS")
    e = tmp / "e"; build(e, PROPOSED, toml2); rc, v, out = run(e)
    print("E proposed tree, 12 contracts: rc", rc, "contracts", len(v), "BROKEN:", [k for k, x in v.items() if x == "BROKEN"])
    f = tmp / "f"; build(f, files_b := {**PROPOSED, "trader/marketdata/hub.py": PROPOSED["trader/marketdata/hub.py"] + "from trader.adapters.base.transport import stream_x\n", "trader/adapters/base/transport/stream_x.py": ""}, toml2)
    rc, v, out = run(f); print("F marketdata -> adapters, 12 contracts: rc", rc, "BROKEN:", [k for k, x in v.items() if x == "BROKEN"])
    # G: marketdata imports a socket library with the AR-D-06-SEAM widened to marketdata
    toml3 = toml2.replace('source_modules = ["trader.adapters.binance"]', 'source_modules = ["trader.adapters.binance", "trader.marketdata"]')
    g = tmp / "g"; build(g, {**PROPOSED, "trader/marketdata/hub.py": PROPOSED["trader/marketdata/hub.py"] + "import socket\n"}, toml3)
    rc, v, out = run(g); print("G marketdata -> socket, SEAM widened: BROKEN:", [k for k, x in v.items() if x == "BROKEN"])
    # H: ws_transport module in forbidden list: binance -> ws_transport (via the widened TRANSPORT_IMPLEMENTATIONS)
    toml4 = toml3.replace('"trader.adapters.base.transport.stdlib_transport",\n]', '"trader.adapters.base.transport.stdlib_transport",\n  "trader.adapters.base.transport.ws_transport",\n]')
    h = tmp / "h"; build(h, files := {**PROPOSED, "trader/adapters/binance/market_client.py": PROPOSED["trader/adapters/binance/market_client.py"] + "from trader.adapters.base.transport import ws_transport\n"}, toml4)
    rc, v, out = run(h); print("H binance -> ws_transport, forbidden list widened: BROKEN:", [k for k, x in v.items() if x == "BROKEN"])
finally:
    shutil.rmtree(tmp, ignore_errors=True)
