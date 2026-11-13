from pathlib import Path
import json

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
E = R / '.cache/claude-85437152/p5-primary-receiver/r6-postcommit-source-v1'
p = W / 'tests/unit/service/test_native_paper_primary_effect_receiver.py'
old = p.read_bytes()
with (E / 'lifetime-observer-before-static-repair.py.txt').open('xb') as f:
    f.write(old)
with (E / 'lifetime-observer-static1.json').open('x', encoding='utf-8') as f:
    json.dump({'ruff': {'chunk': '216d99', 'exit': 1, 'findings': ['print', 'unused BLE001']}, 'mypy': {'chunk': 'acd5f0', 'exit': 0, 'files': 1}, 'source_preflight': 'DECISION, EXPIRY and STATE must be included in the finite kind census; exact failed kind not yet measured', 'runtime': 'UNRUN'}, f, indent=2)
text = old.decode('utf-8')
anchor = '(NativePaperWorkKind.READ, "READ"),'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n                    (NativePaperWorkKind.DECISION, "DECISION"),\n                    (NativePaperWorkKind.EXPIRY, "EXPIRY"),\n                    (NativePaperWorkKind.STATE, "STATE"),', 1)
assert text.count('            print(\n') == 1
text = text.replace('            print(\n', '            sys.stdout.write(\n', 1)
anchor = '                    sort_keys=True,\n                )\n            )'
assert text.count(anchor) == 1
text = text.replace(anchor, '                    sort_keys=True,\n                )\n                + "\\n"\n            )', 1)
text = text.replace('except Exception:  # noqa: BLE001 -- Preserve the exact original scenario failure on output/retirement failure.', 'except Exception:  # Preserve the exact scenario failure on output/retirement failure.')
compile(text, str(p), 'exec')
assert p.read_bytes() == old
p.write_bytes(text.encode('utf-8'))
print('PRESERVED_INITIAL_STATIC_FAILURE_AND_COMPLETED_FINITE_KIND_CENSUS')
