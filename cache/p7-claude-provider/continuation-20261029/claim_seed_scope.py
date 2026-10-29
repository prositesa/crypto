from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT / '.claude/worktrees/wf_2d4b76c0-7a4-30'
CACHE = ROOT / '.cache/p7-claude-provider/continuation-20261029'
PREFIXES = ('- **Phase 7 owner change', '| Phase 7 Claude provider continuation |', '- \u0627\u0644\u0633\u0627\u0628\u0639\u0629:')

def run(*args: str, cwd: Path = WORK) -> str:
    done = subprocess.run(args, cwd=cwd, encoding='utf-8', capture_output=True, check=True)
    if done.stderr.strip(): print(done.stderr.strip())
    return done.stdout.strip()

assert not run('git', 'status', '--porcelain')
assert run('git', 'rev-parse', 'HEAD').startswith('979fa460c')
claim = json.loads((CACHE / 'claim.json').read_text(encoding='utf-8'))
for name, expected in claim['plans_sha256'].items():
    assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
lease = {
    'owner': claim['owner'], 'machine': 'win-naji', 'date': '2026-10-30',
    'status': 'CLAIMED_BEFORE_SOURCE_EDIT', 'branch': 'claude/p7-p8-providers', 'pr': 46,
    'scope': ['tests/unit/scaffold/test_hypothesis.py'],
    'coordination': ['docs/HANDOFF.md', 'docs/evidence/phase-7/report.md'],
    'effective_scope': 'Existing P7 AMENDMENT6 claim; M84/M85/SWSC-03 fixed-seed reproducibility. Direct blocked-foundation-gate prerequisite only, not a product expansion.',
    'preflight': 'All original plan/precedence hashes held. No active shared-harness claim found in current canonical HANDOFF.',
    'evidence': 'AST inventory:57 modules,210 given definitions plus stateful case;943 ordinary definitions also replayed by whole-file selection. Timeout sole cause remains unproven.',
    'required_invariants': ['every existing real Hypothesis property including generated stateful runTest', 'both seeds1/2', 'dev100 examples', 'nested600s timeout', 'whole-suite outer coverage', 'default probes/soak exclusions', 'gate7200s limit'],
    'excluded': ['all production/risk code', 'scripts/linux_gate.py owned by Claude PR50', 'P5/P6 source', 'P8 expansion', 'gate/profile/financial/security limit relaxation'],
    'next': 'Verify pinned plugin marker ordering/stateful behavior, then minimal nested property selection and meaningful inclusion/exclusion/failure regression; integrated review and authoritative gates still required.'
}
(CACHE / 'seed-replay-claim.json').write_text(json.dumps(lease, indent=2) + '\n', encoding='utf-8')
path = WORK / 'docs/HANDOFF.md'
before = path.read_text(encoding='utf-8')
lines = before.splitlines()
for prefix in PREFIXES:
    ids = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(ids) == 1
    i = ids[0]
    if prefix.startswith('|'):
        assert lines[i].endswith(' |')
        lines[i] = lines[i][:-2] + ' CLAIMED before edit: only tests/unit/scaffold/test_hypothesis.py nested replay selection; evidence seed-replay-claim.json, all prior plan hashes held. Preserve actual properties/stateful, seeds1/2/dev100/nested600/default external exclusions/outer suite/gate7200. Source/linux_gate.py and risk remain other/unchanged owners. |'
    elif prefix.startswith('- **'):
        lines[i] += ' Shared-harness prerequisite lease CLAIMED before code: only tests/unit/scaffold/test_hypothesis.py on PR46; retain all real properties/stateful, seeds1/2/dev100/nested600/external exclusions/outer suite/gate7200. No product/risk/linux_gate.py edit; all plan hashes held; seed-replay-claim.json. Earlier source review does not yet accept this prospective delta.'
    else:
        lines[i] += ' حُجز تعديل اختيار إعادة اختبارات الخصائص فقط قبل تحريره، مع إبقاء جميع الخصائص والبذرتين وعدد الأمثلة والمهل وفحوص البوابة كاملة؛ لم يبدأ تعديل المصدر بعد.'
assert path.read_text(encoding='utf-8') == before
path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
for args in [('git', 'diff', '--check'), ('git', 'add', 'docs/HANDOFF.md'), ('git', 'commit', '-m', 'docs(p7): claim bounded property replay prerequisite before code'), ('git', 'push', 'origin', 'HEAD')]:
    print(run(*args))
head = run('git', 'rev-parse', 'HEAD')
lease['claim_commit'] = head
(CACHE / 'seed-replay-claim.json').write_text(json.dumps(lease, indent=2) + '\n', encoding='utf-8')
assert not run('git', 'status', '--porcelain', cwd=ROOT)
assert run('git', 'branch', '--show-current', cwd=ROOT) == 'main'
path = ROOT / 'docs/HANDOFF.md'
before = path.read_text(encoding='utf-8')
canonical = before.splitlines()
for prefix in PREFIXES:
    current = [i for i, line in enumerate(canonical) if line.startswith(prefix)]
    values = [line for line in lines if line.startswith(prefix)]
    assert len(current) == len(values) == 1
    canonical[current[0]] = values[0] + (' Current PR46 claim pointer ' + head + '.' if prefix.startswith('- **') else '')
assert path.read_text(encoding='utf-8') == before
path.write_text('\n'.join(canonical) + '\n', encoding='utf-8')
for args in [('git', 'diff', '--check'), ('git', 'add', 'docs/HANDOFF.md'), ('git', 'commit', '-m', 'docs(p7): publish exclusive seeded replay harness lease'), ('git', 'push', 'origin', 'main')]:
    print(run(*args, cwd=ROOT))
print(json.dumps({'claim_commit': head, 'status': 'CLAIMED_BEFORE_SOURCE_EDIT'}))
