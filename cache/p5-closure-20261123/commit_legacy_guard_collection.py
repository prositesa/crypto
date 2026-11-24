"""Record the bounded collection repair and commit through shared checked tooling."""
from pathlib import Path
import importlib.util
import json

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
area = root / '.cache/p5-closure-20261123/legacy-guard-collection-20261124'
proof = json.loads((area / 'source-proof.json').read_text(encoding='utf-8'))
assert proof['retained_definitions'] == 39 and proof['retained_repr_body_identical']
assert all(r['exit'] == 0 for r in json.loads((area / 'ruff-static.json').read_text(encoding='utf-8')))

path = root / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
lines = text.splitlines(keepends=True)
indices = [i for i, line in enumerate(lines) if line.startswith('- **P5-LEGACY-GUARD-COLLECTION-20261124 / Root01a20925 / win-naji:**')]
index, = indices
lines[index] = ('- **P5-LEGACY-GUARD-COLLECTION-20261124 / Root01a20925 / win-naji:** Claim82e5 +normal sync terminalLOCK_HELD preceded the bounded test-only correction for original P6 f130 collection failure bddd6a3c. Diagnostic parametrization retains _PreparedAssociation; three retired private identity/storage/binding variants and fake-bound-graph donor/composition-seal subject retired under SIMPLIFY-SELF-TAMPER-FENCES-20261119. All39 remaining class/function ASTs identical except that one narrowed decorator; its opaque-repr body, factory-assigned _copy_guard_view and every actual math/leverage/freshness/lifecycle/financial assertion stay unchanged. Exact proof .cache/p5-closure-20261123/legacy-guard-collection-20261124/source-proof.json/source095d6677. Ruff-stdin/format/fresh strictMypy1 GREEN. Initial mypy cache PermissionError is preparation failure, corrected by canonical cache; no tool upgrade/source waiver. Original direct Ruff returned no result and was interrupted through its own session; exact PID census then empty. Shared pre-gate/actual affected Linux remain UNRUN. Core b20 source/review/RED and P6 importer/H3 slices disjoint; no product change/module skip/phase acceptance.\n')
path.write_text(''.join(lines), encoding='utf-8', newline='\n')
path = root / 'docs/spec/mistakes-ledger.md'
text = path.read_text(encoding='utf-8')
title = '### 2026-11-24 Retired private guard subjects must not block retained financial tests'
assert title not in text
text += ('\n\n' + title + '\n\nActual P6 f130 full qualifying run preserved collection failure bddd6a3c because the P5 guard diagnostic parametrization eagerly referenced removed _NativeIdentityLink; _NativeStorage and guard._NativeBinding were also retired. A separate fake-bound-graph test still constructed removed Code/descriptor/composition seals and demanded rejection before callbacks, the exact canceled self-auth subject. Root read current constructors/registration and removed only that canceled test plus three nonexistent repr variants; the retained _PreparedAssociation opaque-repr body and all39 other class/function ASTs (including public-copy, genuine source/lifecycle and every mathematical/financial assertion) are preserved. No replacement private classes, collection skip or product relaxation. Source proof/cache originals retained under .cache/p5-closure-20261123/legacy-guard-collection-20261124. Static Ruff/format and fresh strictMypy1 GREEN; actual Linux remains required. First mypy attempt failed to create its task-cache directory with PermissionError, not a type result; the canonical existing project cache produced the real GREEN. Direct Ruff produced no result; only its own verified process/session was interrupted and exact post-census was empty. Lesson: when simplifying private authentication, retire only its obsolete test subjects in the same change while preserving independent real-risk controls; a collection error never qualifies the surviving suite.\n')
path.write_text(text, encoding='utf-8', newline='\n')
path = root / 'docs/spec/lessons.md'
text = path.read_text(encoding='utf-8')
text += ('\n- Retired private guard subjects (2026-11-24): reconcile eager diagnostic parametrizations and old donor/composition-seal tests with the exact source simplification. Remove canceled authentication subjects without restoring private classes or skipping the module; retain opaque-payload repr and every genuine copy/math/money/freshness/lifecycle assertion. Factory-assigned functions count as present. Preserve original collection errors and qualify the actual surviving Linux suite; static success alone does not close it.\n')
path.write_text(text, encoding='utf-8', newline='\n')
(area / 'mypy-static.json').write_text(json.dumps(dict(exit=0, stdout='Success: no issues found in 1 source file',
    cache='C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache/p5-legacy-guard-20261124',
    source_sha256=proof['after_sha256'], prior_preparation='PermissionError creating task-local cache; original traceback preserved in tool result'), indent=2) + '\n', encoding='utf-8')

def module(name, location):
    spec = importlib.util.spec_from_file_location(name, location)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result

guard = module('guard', root / '.cache/p5-closure-20261123/checked_git_evidence.py')
commit = module('commit', Path('C:/Users/NSDAA/CRYPTO/_wf/codex-01a20b61/checked_commit.py'))
commit.pipeline(root, 'test: reconcile retired private PAPER guard subjects',
    ['tests/unit/risk/test_paper_guard_source.py', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md', 'docs/spec/lessons.md'],
    'HEAD:claude/p5-path-merge', guard.runner, expected_head='82e5c0a9a551489934ab77d489f79cf82f647db6')
head = guard.git(root, 'rev-parse', 'HEAD')
assert not guard.git(root, 'status', '--porcelain')
print(json.dumps(dict(status='CLEAN_COMMITTED_PUSHED', head=head, runtime='UNRUN')))
