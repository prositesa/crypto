"""Adopt reviewed four paths only AFTER the SAME exact claim is published."""
from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *args: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=ROOT)
assert git('status', '--porcelain').strip() == b''
head = git('rev-parse', 'HEAD').decode().strip()
assert head == git('rev-parse', 'origin/main').decode().strip()
assert head == '54ea5db4ce17b84b04dad1ace275ea90a4469858'
claim = json.loads((HERE / 'root-before-next-claim.json').read_text())
assert sha(HERE / 'root-before-next-claim.json') == '71b18a5d87b35566cbfae8ea4b3c1296f0885bfbdc7740b5435bb5acd599898c'
assert sha(HERE.parent / 'loopback-subscription-v1/focused-root-audit-run0001.json') == 'b8971b6808c97a0977c50a3707ce8b245ecf44cd41e6622d64a498281f036c13'
assert sha(HERE.parent / 'loopback-subscription-v1/independent-focused-review-01a15df5-run0001.json') == 'de1c44e01f1b29545ea82a07ca2239f2d44db7d755d87e36777100d00d20f6c6'
hf = (ROOT / 'docs/HANDOFF.md').read_bytes()
assert hf.replace(b'\r\n', b'\n') == git('show', 'HEAD:docs/HANDOFF.md').replace(b'\r\n', b'\n')
assert hf.replace(b'\r\n', b'\n') == git('show', 'origin/main:docs/HANDOFF.md').replace(b'\r\n', b'\n')
assert b'NEXT exact FOUR-path SAME claim BEFORE CODE: src/trader/risk/engine.py, src/trader_domain/risk_evaluate.py, src/trader_domain/risk_verify.py and NEW tests/unit/risk/test_engine_feasibility.py.' in hf
review = HERE / 'independent-source-test-review-01a15df5-v1-v3.json'
assert sha(review) == '1dc84326032e2dbad3517f08214de84b083ed19453467d8d1a31f67203e9ffa1'
assert sha(HERE / 'ordinary-false-branch-normalization-v2.json') == '8d209053b69f31f9a7750e0f717f1311197e2851e221144a99c77cd851f410e2'
source_freeze = HERE / 'source-freeze-v1.json'
assert sha(source_freeze) == 'aa200d7dbb4f5a352a4525766baaf0afbb6f5e77f88dffe9848d5f4f2c663f24'
assert sha(HERE / 'test-static-v3/test-candidate-review-01a15df5-v3.json') == 'bb023e34eb80ca4d58d2858b06c84acdde14138c2bac522e8ff796e455290d09'
prior = json.loads((HERE.parent / 'loopback-subscription-v1/focused-before.json').read_text())['pins']
assert len(prior) == 966
assert set(filter(None, git('ls-files', '-z').decode().split('\0'))) == set(prior)
deliberate_docs = {'docs/HANDOFF.md', 'docs/spec/readme-answers.md', 'docs/research/ai-providers.md'}
assert all(sha(ROOT / name) == value for name, value in prior.items() if name not in deliberate_docs)
doc_adjustments = {}
for name in sorted(deliberate_docs):
    actual_doc = (ROOT / name).read_bytes()
    published_doc = git('show', 'HEAD:' + name)
    assert actual_doc.replace(b'\r\n', b'\n') == published_doc.replace(b'\r\n', b'\n')
    doc_adjustments[name] = {'old_focused_freeze_sha256': prior[name], 'published_actual_sha256': sha(ROOT / name), 'published_git_blob_sha256': hashlib.sha256(published_doc).hexdigest(), 'normalized_exact_published': True}
assert b'Continue all tasks in parallel (2026-10-21)' in (ROOT / 'docs/spec/readme-answers.md').read_bytes()

research_commit = git('log', '-1', '--format=%H', '--', 'docs/research/ai-providers.md').decode().strip()
assert research_commit.startswith('22d7939e')
assert git('merge-base', '--is-ancestor', research_commit, head) == b''
research_bytes = (ROOT / 'docs/research/ai-providers.md').read_bytes()
assert research_bytes.replace(b'\r\n', b'\n') == git('show', research_commit + ':docs/research/ai-providers.md').replace(b'\r\n', b'\n')
doc_adjustments['docs/research/ai-providers.md']['published_change_commit'] = research_commit
rows = claim['scope']
assert len(rows) == 4
output = HERE / 'actual-adoption-v1.json'
saved = HERE / 'actual-adoption-v1-preimages'
assert not output.exists() and not saved.exists()
plan = []
for row in rows:
    name = row['path']
    target = ROOT / name
    new = name == 'tests/unit/risk/test_engine_feasibility.py'
    candidate = HERE / ('test-candidates-v3' if new else 'candidates-v1') / name
    assert sha(candidate) == row['candidate_sha256']
    if new:
        assert row['actual_preimage'] == 'ABSENT' and not target.exists()
    else:
        assert sha(target) == row['actual_preimage_sha256']
    plan.append((name, target, candidate, new))
saved.mkdir()
receipt = {}
for name, target, candidate, new in plan:
    before = None if new else target.read_bytes()
    if before is not None:
        p = saved / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(before)
    assert (not target.exists()) if new else sha(target) == hashlib.sha256(before).hexdigest()
    target.write_bytes(candidate.read_bytes())
    assert sha(target) == sha(candidate)
    receipt[name] = {'before': None if before is None else hashlib.sha256(before).hexdigest(),
                     'after': sha(target), 'candidate': str(candidate)}
output.write_text(json.dumps({'schema': 'same-r11-minimum-query-exact-four-actual-adoption-v1',
    'published_claim_head': head, 'deliberate_published_doc_adjustments': doc_adjustments, 'paths': receipt, 'independent_review_sha256': sha(review),
    'claim_preimages_sha256': sha(HERE / 'root-before-next-claim.json'),
    'runtime_or_gate_claim': False, 'whole_gate_state': 'StageA fullRED retained; pending ONE combined StageA+loopback+minimum fullgate'}, indent=2) + '\n')
print(json.dumps({'receipt': str(output), 'sha256': sha(output), 'paths': receipt}))
