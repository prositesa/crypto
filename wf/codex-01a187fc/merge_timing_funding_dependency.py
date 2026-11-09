from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
F = R / '.claude/worktrees/p5-execution-timing'
O = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/execution-timing-producer-v1'
base = 'f6c90f3ce09acd3903e74bce2904bdc52832aa04'
supplier = '5567bb1274cf55ed434bd1b06a8a67f0718917ea'
assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=F).decode().strip() == base
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=F)
out = O / 'ordinary-funding-5567-integration'
assert not out.exists()
out.mkdir()
frozen = json.loads((O / 'ROOT_FROZEN_SOURCE.json').read_text(encoding='utf-8'))
for name, digest in frozen['physical_source_sha256'].items():
    assert hashlib.sha256((F / name).read_bytes()).hexdigest() == digest
claim = {'parent': base, 'supplier': supplier, 'owner': 'Root01a187fc/win-naji', 'goal': 'Ordinary development integration of existing H3 actual97/CLEAN supplier plus its real upstream fcb/d312 raw1m/price/origin/initial-state suppliers before current coherent qualification.', 'not_two_files_only': True, 'source': 'One final coherent current entry path; originalprice/H3 receipts retained and changed config/package/caller inputs requalified before full gates.', 'current_config_native': 'Separate own frozenf6c wholeconfig diagnostic running; no edits to that receipt W.', 'status': 'CLAIM_BEFORE_DEPENDENCY_MERGE'}
(out / 'CLAIM.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8')
p = F / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: Root ordinary DEVELOPMENT dependencyintegration CLAIM beforemerge: actualfrozen configtimingf6c +existing5567 H3transportprovenance/actual97 supplier and its actualupstream fcb/d312 price/raw1m/initial-state/test prerequisites; NOT2file-only transplant. Sourceactor/currentSettings/price/H3inputs qualified after composition, originalGREENnotreplayed without affectedinputcause. Separate OWNfrozenf6c wholeconfig diagnostic remainsunchanged/running. Preserveall conflictstages/oldRAW, no force/rebase/reset or MAINmerge/READY. This is current missingENTRY path, not extra phasefeature.\n'
s = s.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
assert p.read_bytes() == before
p.write_bytes(s.encode('utf-8'))
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=F, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'Claim ordinary funding and price inputs for current execution path'], cwd=F, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'codex/p5-execution-timing'], cwd=F, check=True)
run = subprocess.run(['git', '-c', 'core.fsmonitor=false', 'merge', '--no-ff', '--no-commit', supplier], cwd=F, capture_output=True, text=True, encoding='utf-8')
(out / 'MERGE.stdout.log').write_text(run.stdout, encoding='utf-8')
(out / 'MERGE.stderr.log').write_text(run.stderr, encoding='utf-8')
unmerged = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'ls-files', '-u'], cwd=F).decode('utf-8')
(out / 'UNMERGED.txt').write_text(unmerged, encoding='utf-8')
for line in unmerged.splitlines():
    meta, name = line.split('\t', 1)
    stage = meta.split()[-1]
    data = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'show', ':' + stage + ':' + name], cwd=F)
    archive = out / (name.replace('/', '__') + '.stage' + stage)
    archive.write_bytes(data)
print(run.stdout + run.stderr)
print('UNMERGED', unmerged)
if run.returncode not in (0, 1):
    raise SystemExit(run.returncode)
if run.returncode and not unmerged:
    raise SystemExit(run.returncode)
print('DEPENDENCY_MERGE_STAGED_OR_CONFLICTS_PRESERVED; NO_COMMIT_OR_READY')
