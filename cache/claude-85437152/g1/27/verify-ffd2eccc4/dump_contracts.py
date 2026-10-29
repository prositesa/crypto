"""List every import-linter contract list that names most core packages, and whether it names trader.obs."""

import sys
import tomllib
from pathlib import Path

root = Path(sys.argv[1])
data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
contracts = data["tool"]["importlinter"]["contracts"]
old_core = {
    "trader.config", "trader.store", "trader.bus", "trader.sys", "trader.marketdata",
    "trader.intel", "trader.risk", "trader.execution", "trader.recon", "trader.adapters",
    "trader.plans", "trader.agent", "trader.tools", "trader.learn", "trader.admin",
}
print("contracts:", len(contracts))
with_obs = []
for c in contracts:
    for key in ("source_modules", "forbidden_modules", "layers", "containers", "modules"):
        vals = c.get(key)
        if not isinstance(vals, list):
            continue
        flat = set()
        for v in vals:
            flat.update(x.strip() for x in str(v).split("|"))
        n = len(flat & old_core)
        has = any(x == "trader.obs" or x.startswith("trader.obs.") for x in flat)
        if has:
            with_obs.append((c["id"], key))
        if n >= 8:
            print(f"{c['id']:32} {key:18} core={n:2} obs={'YES' if has else 'no'}")
print("contracts naming trader.obs:", len({i for i, _ in with_obs}))
for i, k in with_obs:
    print("  ", i, k)
