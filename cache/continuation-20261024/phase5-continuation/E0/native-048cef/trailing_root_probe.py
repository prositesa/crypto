"""Follow-up matcher metadata for the package-__init__ coverage boundary, no project imports."""
import hashlib
import json
from pathlib import Path
import grimp

graph = grimp.ImportGraph()
for name in ('trader', 'trader.adapters', 'trader.adapters.binance', 'trader.config', 'trader.config.keys'):
    graph.add_module(name)
result = {expr: sorted(graph.find_matching_modules(expr)) for expr in
          ('trader.adapters.**', 'trader.adapters', 'trader.config.**', 'trader.config')}
path = Path(__file__).with_name('trailing-root-probe.json')
path.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
print(hashlib.sha256(path.read_bytes()).hexdigest())
