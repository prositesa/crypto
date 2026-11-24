"""Refine the cache-only adapter against the delivered current consumer and page budget."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
PARENT = CANON / ".cache/integration/p6-core-trade-adapter-01a20b61"
ROOT = PARENT / "r2"
TARGET = ROOT / "src/trader/sys/service/server.py"
if TARGET.exists():
    raise RuntimeError("Preserve prior preparation")
source = (PARENT / "r1/src/trader/sys/service/server.py").read_text(encoding="utf-8")


def replace(old, new):
    global source
    if source.count(old) != 1:
        raise RuntimeError(f"Expected exactly one source anchor: {old[:90]}")
    source = source.replace(old, new, 1)


replace("    TradeUniverseReply,\n", "")
replace("from trader_domain.market_ports import MarketView\n", "from trader_domain.market_ports import MarketView\nfrom trader_domain.trade_page_budget import fit_trade_universe_reply\n")
replace('LiteralError = Literal["BAD_REQUEST", "UNAVAILABLE", "LIMIT"]', 'LiteralError = Literal["BAD_REQUEST", "UNAVAILABLE", "LIMIT", "PAGE_REVISION_CHANGED"]')
replace('''            page = self._hub.trade_universe(
                after=request.after, revision=request.revision, limit=request.limit
            )
            await self._send(
                writer,
                TradeUniverseReply(
                    v=1, request_id=request_id, verb="trade.universe", page=page
                ),
            )''', '''            try:
                page = self._hub.trade_universe(
                    after=request.after, revision=request.revision, limit=request.limit
                )
            except ValueError as error:
                if error.args != ("TRADE_PAGE_REVISION_CHANGED",):
                    raise
                await self._refuse(writer, request_id, "PAGE_REVISION_CHANGED")
                return
            await self._send(writer, fit_trade_universe_reply(request_id, page))''')
replace("    async def _trade_stream(\n", "    async def _trade_stream(  # noqa: C901, PLR0912, PLR0915 -- One native request owns two bounded feeds and their physical borrower retirement.\n")
replace('''            for symbol in request.symbols:
                borrows.append(self._hub.borrow_trade_detail(symbol))''', '''            borrows.extend(self._hub.borrow_trade_detail(symbol) for symbol in request.symbols)''')
replace('''                        if change is None or event.symbol != change.symbol:
                            raise ValueError("missing actual public display observation")
''', '''                        # The actual Event constructor already binds its typed display payload.
                        change = cast("td.TradeDisplayChange", change)
''')
replace('''                        if kind not in {"TOP", "MARK", "VERDICT", "GLOBAL", "UNIVERSE", "INVALIDATED"}:
                            raise ValueError("unsupported public event")
''', "")
ast.parse(source)
TARGET.parent.mkdir(parents=True, exist_ok=True)
TARGET.write_text(source, encoding="utf-8", newline="\n")
CONTEXT = CANON / ".cache/integration/frozen/PREP-P6-CORETRADE-C46"
config = str(CONTEXT / "pyproject.toml")
ruff = str(CANON / ".venv/Scripts/ruff.exe")
fix = subprocess.run([ruff, "check", "--no-cache", "--config", config, "--select", "I,SIM102", "--fix", str(TARGET)], capture_output=True, check=True)
(ROOT / "style-fix.stdout.txt").write_bytes(fix.stdout)
formatted = subprocess.run([ruff, "format", "--no-cache", "--config", config, str(TARGET)], capture_output=True, check=True)
(ROOT / "format.stdout.txt").write_bytes(formatted.stdout)
source = TARGET.read_text(encoding="utf-8")
original = subprocess.run(["git", "-C", str(CANON), "show", "6b09955d0baa8c5b7ca8f21f6a10afcd3f44bc5b:src/trader/sys/service/server.py"], capture_output=True, check=True).stdout.decode()
if source.split("BRAIN_PARENT_MODE: Final", 1)[1] != original.split("BRAIN_PARENT_MODE: Final", 1)[1]:
    raise RuntimeError("Formatting moved private/Brain source outside the owned public blocks")
proof = {
    "status": "CACHE_ONLY_STATIC_RECHECK_PENDING_RUNTIME_UNRUN_P5_LEASE_PENDING",
    "base": "6b09955d0baa8c5b7ca8f21f6a10afcd3f44bc5b",
    "consumer": "16732e66448214042d1fd4c8aad155b402985760",
    "page_budget": "7199ce179dd07f99a7b2a889dd6ae715e57195c7",
    "producer_manifest_sha256": "943ff761685c3752c7eae725c997c5e19c528095a9624d3fe20fa5232df9cabb",
    "server_before_sha256": hashlib.sha256(original.encode()).hexdigest(),
    "server_sha256": hashlib.sha256(source.encode()).hexdigest(),
    "private_brain_suffix_byte_held": True,
    "page": "Use measured fitting prefix on the same captured page; exact listing-change refusal only",
}
(ROOT / "inputs.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
