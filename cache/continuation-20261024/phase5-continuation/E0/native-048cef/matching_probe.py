"""Dependency API metadata probe only; no project module import or pytest/native execution."""
import hashlib
import importlib.metadata
import json
from pathlib import Path

import grimp

graph = grimp.ImportGraph()
nodes = (
    'trader', 'trader.execution', 'trader.execution.dispatch',
    'trader.execution.guard', 'trader.execution.nested', 'trader.execution.nested.dispatch',
    'trader.execution.oms', 'trader.sys', 'trader.sys.control', 'trader.sys.control.emergency_mode',
)
for node in nodes:
    graph.add_module(node)
expressions = (
    'trader.execution.**.dispatch', '*.execution.dispatch', 'trader.*.dispatch',
    'trader.execution.**.guard', '*.execution.guard',
    'trader.sys.control.**.emergency_mode', '*.sys.control.emergency_mode',
)
result = {
    'versions': {name: importlib.metadata.version(name) for name in ('grimp', 'import-linter')},
    'nodes': nodes,
    'matching': {expr: sorted(graph.find_matching_modules(expr)) for expr in expressions},
    'meaning': 'Native dependency matcher; artificial in-memory graph, no source/project import or behavioral test result.',
}
path = Path(__file__).with_name('matching-probe.json')
path.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
print('RECEIPT', hashlib.sha256(path.read_bytes()).hexdigest())
