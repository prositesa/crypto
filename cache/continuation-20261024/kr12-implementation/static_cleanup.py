"""Narrow initial test-draft import/type cleanup; originals are retained in evidence."""
import ast
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[3]
WT = ROOT / '.claude/worktrees/codex-kr12-aggregate'
evidence = Path(__file__).parent / 'static-cleanup-before'
evidence.mkdir(exist_ok=False)
test = WT/'tests/unit/risk/test_kr12_composition.py'
shutil.copyfile(test, evidence/test.name)
source = test.read_text(encoding='utf-8')
tree = ast.parse(source)
lines = source.splitlines(keepends=True)
imports = []
for node in ast.walk(tree):
    if isinstance(node, (ast.Import, ast.ImportFrom)) and node.col_offset:
        imports.append(''.join(lines[node.lineno-1:node.end_lineno]).strip()+'\n')
        for index in range(node.lineno-1, node.end_lineno):
            lines[index] = ''
source = ''.join(lines)
offset = source.index('from dataclasses import')
source = source[:offset] + ''.join(dict.fromkeys(imports)) + source[offset:]
source = source.replace('from dataclasses import dataclass, field', 'from dataclasses import dataclass, field')
start = source.index('    @dataclass\n    class Mail:')
end = source.index('    repository = _world(', start)
classes = source[start:end]
classes = ''.join(line[4:] if line.startswith('    ') else line for line in classes.splitlines(keepends=True))
classes = classes.replace('class Mail:', 'class RecordedMail:').replace('class Fx:', 'class RecordedFx:')
classes = classes.replace('def settlement(self, book):', 'def settlement(self, _book: RiskBook) -> SettlementSourceView:')
source = source[:start] + source[end:]
start = source.index('def native_driver(')
source = source[:start] + classes + source[start:]
source = source.replace('def native_driver(case: EngineCase, scope: AggregateContext):', 'def native_driver(case: EngineCase, scope: AggregateContext) -> tuple[SettlementDriver, MemoryRiskRepository, RiskCollector, RecordedMail, RecordedFx]:')
source = source.replace('fx = Fx(', 'fx = RecordedFx(').replace('mail = Mail()', 'mail = RecordedMail()')
source = source.replace('from trader.risk.inputs import RiskCollector', 'from trader.risk.inputs import RiskCollector\nfrom trader.risk.memory_store import MemoryRiskRepository')
source = source.replace('case, scope = settlement_case()\n    inputs = with_settlement(', 'case, _scope = settlement_case()\n    inputs = with_settlement(')
source = source.replace('driver, repository, _, _, _ = native_driver(case, scope)\n    first =', 'driver, _repository, _, _, _ = native_driver(case, scope)\n    first =')
test.write_text(source, encoding='utf-8', newline='\n')
# APPEND-only property ownership: local imports are deliberate, preserving original imports.
for filename in ('test_engine_gate_properties.py','test_engine_limit_properties.py','test_risk_math_properties.py'):
    p = WT/'tests/unit/risk'/filename
    text = p.read_text(encoding='utf-8')
    marker = text.index('# KR12 MVP-')
    prefix, added = text[:marker], text[marker:]
    nodes = ast.parse(added)
    added_lines = added.splitlines(keepends=True)
    for node in ast.walk(nodes):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            index = node.lineno-1
            added_lines[index] = added_lines[index].rstrip('\n') + '  # noqa: PLC0415 - append-only KR12 extension\n'
    p.write_text(prefix+''.join(added_lines), encoding='utf-8', newline='\n')
print('test draft imports/types and append-only local import markers updated')
