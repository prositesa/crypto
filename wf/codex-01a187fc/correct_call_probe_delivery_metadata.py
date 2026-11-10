from pathlib import Path
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
F = R / '.claude/worktrees/p5-quality-copy-baseline'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
N = Q / 'call-only-cost-probe-v1/r3'
source = json.loads((N / 'SOURCE_COMMITTED.json').read_bytes())
assert source['head'] == 'cef6b0ac7d6c4f28e5d328cd8bfab3b68396e89c' and source['static3'] == 'GREEN'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
for name in ('AGENTS.md', 'docs/spec/mistakes-ledger.md', 'docs/HANDOFF.md'):
    path = F / name
    text = path.read_text(encoding='utf-8')
    assert 'PT015/PT028' in text
    text = text.replace('PT015/PT028', 'PT019/PT028')
    if name == 'docs/HANDOFF.md':
        text = text.replace('Existingcall-onlyCOSTprobe R2 SOURCEFROZEN', 'Existingcall-onlyCOSTprobe R3 SOURCEFROZEN')
        text = text.replace('R2preservesexactoriginalsignature/no lintwaiver', 'R2booleanpositionalcallwasrefusedFBT003 beforegate; R3actualsetitemvaluekeyword+originalsignature/no lintwaiver')
        text = text.replace('Sourceproof call-only-cost-probe-v1/r2/SOURCE_PROOF.json', 'Sourceproof call-only-cost-probe-v1/r3/SOURCE_PROOF.json')
    path.write_text(text, encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'], ['commit', '-m', 'Bind diagnostic delivery notes to actual successful static source'], ['push', 'origin', 'codex/p5-quality-copy-baseline']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=F, env=env, check=True)
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=F, env=env).decode('utf-8').strip()
head, tree = git('rev-parse', 'HEAD'), git('rev-parse', 'HEAD^{tree}')
changed = git('diff', '--name-only', source['head'], head).splitlines()
assert changed == ['AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md']
assert not git('status', '--porcelain', '--', '.', ':(exclude)deploy/router/bootstrap.toml')
delivery = {'head': head, 'tree': tree, 'source_test_statics_head': source['head'], 'static3': 'GREEN_REUSED_EXACT_TEST_BYTES', 'doc_only_delta': changed, 'proof_path': str(N / 'SOURCE_PROOF.json'), 'R1_R2_raw_failures_preserved': True, 'metadata_correction': 'Successful source is R3. Installed Ruff rule query confirms PT019/PT028, not PT015. R2 FBT003 refusal preserved; keyword value=True verified against actual MonkeyPatch.setitem signature.', 'tests_unrun': True}
(N / 'CURRENT_DELIVERY.json').write_text(json.dumps(delivery, indent=2) + '\n', encoding='utf-8')
print(json.dumps(delivery))
