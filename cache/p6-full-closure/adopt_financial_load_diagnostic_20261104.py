from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = root / '.claude/worktrees/project-status-remaining-dd262f'
packet = root / '.cache/p6-full-closure/p5-financial-wait-integration-20261104/diagnostic-v3-load-cost'
ready = json.loads((packet / 'SOURCE_READY.json').read_text(encoding='utf-8'))
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=work, text=True).strip() == '02c4056685dff978ccca55de607f9675b873c48f'
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=work)
for name, pin in ready['source_baseline']['pins'].items():
    assert hashlib.sha256((work / name).read_bytes()).hexdigest() == pin, name
name = 'tests/unit/service/test_financial_read_load_diagnostic.py'
source = packet / 'files' / name
assert hashlib.sha256(source.read_bytes()).hexdigest() == ready['files'][name]['sha256']
function = 'test_original_positive_case_with_unqualified_delegated_native_stage_timing'
assert any(isinstance(node, ast.FunctionDef) and node.name == function for node in ast.parse(source.read_text(encoding='utf-8')).body)
subprocess.run(['git', 'switch', '-c', 'codex/p5-financial-load-diagnostic'], cwd=work, check=True)
(work / name).write_bytes(source.read_bytes())
path = work / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
needle = '## Now (current entries only; 2026-11-04)\n'
assert text.count(needle) == 1
text = text.replace(needle, needle + '\n- **P5 native load timing DIAGNOSTIC ONLY (ROOT01a187fc / win-naji):** Same failed V3 source02c405668 plus one120-line delegated timing test8ae1ecf2; original500ms/all12 assertions/source5pins exact. Native original11PASS1FAIL each retained. Instrumentation may change scheduling/method seals, so EVERY outcome is UNQUALIFIED diagnostic only, never production readiness or a gate repair. Correct selector is tests/unit/service/test_financial_read_load_diagnostic.py::test_original_positive_case_with_unqualified_delegated_native_stage_timing; original packet duplicated its directory in selector metadata, corrected by AST preflight without source change. NEXT native x86 sole diagnostic with -s, preserve worker stage timings before any optimization.\n')
path.write_text(text, encoding='utf-8', newline='\n')
proof = {'status': 'DIAGNOSTIC_ONLY_UNQUALIFIED', 'original_selector_metadata': ready['selector'], 'actual_AST_selector': name + '::' + function, 'original_source_pins_held': True, 'original_test_and_budget_unchanged': True, 'source_ready': hashlib.sha256((packet / 'SOURCE_READY.json').read_bytes()).hexdigest()}
(packet / 'ROOT-ADOPTION.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8', newline='\n')
subprocess.run(['git', 'add', '--', name, 'docs/HANDOFF.md'], cwd=work, check=True)
subprocess.run(['git', 'commit', '-m', 'test(diagnostic): measure original native load stages without acceptance credit'], cwd=work, check=True)
subprocess.run(['git', 'push', '-u', 'origin', 'HEAD'], cwd=work, check=True)
