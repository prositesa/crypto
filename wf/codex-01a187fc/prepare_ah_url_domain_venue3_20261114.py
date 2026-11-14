"""Author three disjoint cache-only repairs from the frozen actual AH_I source."""
from pathlib import Path
import ast
import difflib
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
OUT = R / ".cache/p5-ah-r17j-root3"
OUT.mkdir(exist_ok=False)
names = ["src/trader/adapters/binance/market_endpoints.py", "src/trader_domain/market_models.py", "tests/architecture/test_venue_static.py"]
before = {name: (W / name).read_bytes() for name in names}
texts = {name: raw.decode("utf-8").replace("\r\n", "\n") for name, raw in before.items()}
name = names[0]
text = texts[name]
url = "https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/"
old = '        "Binance USD-M 24hr Ticker Price Change Statistics, official DOC 2026-11-14: "\n        "' + url + '"\n        "rest-api/24hr-Ticker-Price-Change-Statistics; single symbol1/all symbols40"'
assert text.count(old) == 1
text = text.replace(old, '        "Binance USD-M 24hr Ticker Price Change Statistics, official DOC 2026-11-14; "\n        "single symbol1/all symbols40 (official reference in module documentation)"')
doc = ast.parse(text).body[0]
assert isinstance(doc, ast.Expr) and isinstance(doc.value, ast.Constant)
lines = text.splitlines(keepends=True)
end = doc.end_lineno - 1
assert lines[end].strip() == '"""'
lines.insert(end, "\nUSD-M rolling 24h statistics, official reference (DOC 2026-11-14):\n" + url + "rest-api/24hr-Ticker-Price-Change-Statistics\n")
texts[name] = "".join(lines)

name = names[1]
text = texts[name]
needle = '        if self.venue is not ContractVenue.USD_M:\n            raise ValueError("24h statistics require the original USD-M segment")'
assert text.count(needle) == 1
text = text.replace(needle, '        try:\n            require_binance_segment(self.venue)\n        except (TypeError, ValueError):\n            raise ValueError("24h statistics require the original USD-M segment") from None\n' + needle)
needle = '        statistics = self.observation.statistics\n        if (\n            self.venue is not ContractVenue.USD_M'
assert text.count(needle) == 1
text = text.replace(needle, '        statistics = self.observation.statistics\n        try:\n            require_binance_segment(self.venue)\n        except (TypeError, ValueError):\n            raise ValueError("Hub 24h read changed its selected symbol, segment or samples") from None\n        if (\n            self.venue is not ContractVenue.USD_M')
texts[name] = text

name = names[2]
text = texts[name]
rows = [
    ("src/trader/sys/service/paper_financial_source.py", "NativePaperFinancialSource._check_flat_market_source", "pool.segment"),
    ("src/trader_domain/market_models.py", "UsdMQuoteStatistics24h.__post_init__", "self.venue"),
    ("src/trader_domain/market_models.py", "HubQuoteStatistics24hRead.__post_init__", "self.venue"),
]
needle = '        ("src/trader_domain/usdm_funding_history.py", "_instrument"),\n'
assert text.count(needle) == 2
addition = "".join('        ("' + label + '", "' + scope + '"),\n' for label, scope, _operand in rows)
text = text.replace(needle, needle + addition)
needle = '        ("src/trader_domain/usdm_funding_history.py", "_instrument"): "venue",\n'
assert text.count(needle) == 1
addition = "".join('        ("' + label + '", "' + scope + '"): "' + operand + '",\n' for label, scope, operand in rows)
text = text.replace(needle, needle + addition)
text = text.replace("# R12: exact native Binance/PAPER owners; every row retains the real early guard.", "# R17: exact native Binance/PAPER owners and statistics DATA; each has its real early guard.")
assert text.count("assert len(NATIVE_PAPER_GUARDED_BRANCHES) == 14") == 1
text = text.replace("assert len(NATIVE_PAPER_GUARDED_BRANCHES) == 14", "assert len(NATIVE_PAPER_GUARDED_BRANCHES) == 17")
texts[name] = text

records = {}
patch = []
for name in names:
    raw = texts[name].encode("utf-8")
    ast.parse(texts[name], filename=name)
    for node in ast.walk(ast.parse(texts[name])):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize" and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            assert "request" not in [item.strip() for item in node.args[0].value.split(",")]
    target = OUT / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    records[name] = {"before_sha256": hashlib.sha256(before[name]).hexdigest(), "after_sha256": hashlib.sha256(raw).hexdigest(), "delivery_path": str(target)}
    patch.extend(difflib.unified_diff(before[name].decode("utf-8").replace("\r\n", "\n").splitlines(keepends=True), texts[name].splitlines(keepends=True), fromfile="a/"+name, tofile="b/"+name))
(OUT / "ROOT_SOURCE3.patch").write_text("".join(patch), encoding="utf-8")
metadata = {"status": "CACHE_SOURCE3_PREPARED_STATIC_REVIEW_PENDING", "source_head": "cdae8ce6922270d5574cba0fad74aa0abee2676d", "claim_sha256": "0d8b6441c27ff68e0e79c7351dc5d3202265065050fa7bb01388bc8e61dd287f", "files": records, "scope": "URL provenance in true module documentation; actual guard before both DTO segment branches with original ValueError/message/order; three exact guarded-site rows, 21 additional causal model cases via existing parametrization", "PFS_guard": "SEPARATE_ORIGINAL_OWNER_REPAIR_PENDING", "scanner_algorithm_changed": False, "runtime_acceptance": False, "phase5": "OPEN"}
raw = json.dumps(metadata, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
(OUT / "ROOT_SOURCE3_PREPARED.json").write_bytes(raw)
print(json.dumps({"metadata_sha256": hashlib.sha256(raw).hexdigest(), "files": records}, ensure_ascii=False))
