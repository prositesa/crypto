from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
C = B / 'framework-architecture2-repair-v1'
E = B / 'framework-architecture2-preservation-v1'
RP = B / 'integrated-review-v1/FRAMEWORK_ARCHITECTURE2_DELTA_REVIEW.json'
sha = lambda raw: hashlib.sha256(raw).hexdigest()

def git(*args):
    return subprocess.check_output(['git', *args], cwd=W).decode('utf-8').strip()

def read_pin(path, expected):
    raw = path.read_bytes()
    assert sha(raw) == expected, str(path)
    return raw

assert not E.exists() and not RP.exists()
assert git('branch', '--show-current') == 'codex/p6-portal-http-runtime'
assert git('rev-parse', 'HEAD') == 'f704c8aedd0fa02613703ab9e0f8cd2943cbaccb'
assert not git('diff', '--cached', '--name-only')
cp_raw = read_pin(C / 'CHECKPOINT.json', '55cbb27e7ee98983af67c1c3e39c6d36ce38615f1b4d51e449564815dfafc277')
cp = json.loads(cp_raw)
assert (cp['old_definitions_held'], cp['new_testfunctions'], cp['new_literal_cases']) == (146, 4, 22)
assert not cp['runtime_or_pytest_run'] and cp['source5_runtime52'] == 'UNRUN'
for name, key in [('PROOF.json', 'proof_sha256'), ('BYTE_INVERSE.json', 'inverse_sha256'),
                  ('SELECTORS.json', 'selectors_sha256'), ('PURE_AST_PROOF.json', 'pure_AST_sha256')]:
    read_pin(C / name, cp[key])
static = json.loads(read_pin(C / 'static-002/RESULT.json', cp['static_sha256']))
assert static['source_before_after_held']
assert set(static['checks']) == {'ruff', 'format', 'mypy'}
assert all(row['exit'] == 0 for row in static['checks'].values())
source2 = {n: read_pin(W / n, item['sha256']) for n, item in cp['sources'].items()}
assert set(git('diff', '--name-only').splitlines()) == set(source2)
old2 = {n: read_pin(B / 'framework-architecture2-claim-v1/BEFORE' / n, item['before_sha256'])
        for n, item in cp['sources'].items()}
for name, old in old2.items():
    assert subprocess.check_output(['git', 'show', 'HEAD:' + name], cwd=W) == old
    current = source2[name]
    if name.endswith('test_tripwires.py'):
        for line in (b'    PORTAL_APP_GRANTS,\n', b'ALL_GRANTS += PORTAL_APP_GRANTS\n'):
            assert current.count(line) == 1
            current = current.replace(line, b'', 1)
    assert current.startswith(old), name
    assert current[len(old):].startswith(b'\n\n')
    old_defs = [n for n in ast.parse(old.decode('utf-8')).body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    new_defs = {n.name: n for n in ast.parse(source2[name].decode('utf-8')).body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    assert all(ast.dump(n) == ast.dump(new_defs[n.name]) for n in old_defs)
assert sum(len([n for n in ast.parse(raw.decode('utf-8')).body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))])
           for raw in old2.values()) == 146
old_review = B / 'integrated-review-v1/FINAL_SOURCE_REVIEW.json'
old_review_raw = read_pin(old_review, '2ad647bca0a8991d055473e9e0b393ce486f990784f35b7449bd279b0e27def8')
old_review_data = json.loads(old_review_raw)
source5 = {n: read_pin(W / n, pin) for n, pin in old_review_data['subject']['source5'].items()}
assert len(source5) == 5
for name, pin in static['dependencies_before_after_held'].items():
    assert name != 'deploy/router/bootstrap.toml'
    root = R if name.startswith(('.cache/', '_wf/')) else W
    read_pin(root / name, pin)
for name, pin in old_review_data['effective6_before_after_held'].items():
    read_pin(R / name, pin)
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
review = {
    'utc': stamp, 'status': 'SOURCE_ONLY_C0', 'reviewer': 'RootCodex01a1d35d-6f16; nonauthor of delegated architecture2',
    'open_findings': 0, 'architecture_checkpoint': sha(cp_raw),
    'prior_HTTP5_integrated_source_review': sha(old_review_raw),
    'source7': {n: sha(raw) for n, raw in {**source5, **source2}.items()},
    'review': [
        'Only two identity-owned APP import rows, exact target and once-only ALL_GRANTS wiring; existing HTTP7/Pair4/Core2 and all original code are byte-preserved.',
        'Context consumes the actual FastAPI binding, TYPE_CHECKING Starlette type imports and three short factories, with exactly one constructor and same root-mount owner/return; application rebinding is rejected.',
        'Mandatory core_path remains DATA with no default/auth flag/callback; debug/docs disabled and Runtime lifespan kept. No HTTP security/body/lifetime implementation is mirrored by these guards.',
        'Current source and AST-normalized positive plus 13 same-import context mutations, three identity/wiring mutations and five unrelated capabilities are recorded by the original scanner proof; raw import permission alone is insufficient.',
        'Existing HTTP5 source C0 reused with all five exact bytes and effective inputs held; architecture changes are test-only and grant no production listener/write/provider/process capability.',
    ],
    'preservation': {'old_definitions_raw_and_AST': 146, 'whole_byte_prefix_inverses': True, 'dependency_pins': len(static['dependencies_before_after_held'])},
    'runtime': 'All HTTP52 and architecture22 remain UNRUN; Windows pure AST proof is not pytest/Linux/native acceptance.',
    'limits': 'No current default preGate, authoritative Linux/native gates, ready PR, verified merge, default/TLS/cohort/release/deploy/fullPhase6 acceptance.',
}
E.mkdir()
RP.write_text(json.dumps(review, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
hp = W / 'docs/HANDOFF.md'
ho = hp.read_bytes()
text = ho.decode('utf-8')
nl = '\r\n' if '\r\n' in text else '\n'
parts = text.replace('\r\n', '\n').split('\n\n')
ids = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and 'PORTALHTTPRUNTIME Draft195' in p]
assert len(ids) == 1
parts[ids[0]] = (
    f'ANSWER {stamp} TO ROOT / CODEX-P5: PORTALHTTPRUNTIME Draft195 source7 FROZEN/HOLD. '
    'HTTP5 CP7320/sourceC02ad647 unchanged; architecture2 CP55cbb27e/static917f869f PASS, '
    'scope3ec365/tripwires158250. Parent nonauthor integrated delta sourceC0 FRAMEWORK_ARCHITECTURE2_DELTA_REVIEW.json '
    'closes finite APP import2/consumed-context/wiring review with all seven exact bytes. All146 original definitions '
    'and HTTP7/Pair4/Core2 byte-preserved; old131 claim is historical census wording. New architecture4 functions22 '
    'literal cases plus HTTP26functions52cases remain runtime UNRUN. Pure AST proof5fdd is Windows only, not pytest '
    'or native gate; static001 formatting/assert style and helper metadata refusal retained in same packet. '
    'Original scanner68f68 newNET2 only, inherited securityPOST3 remain existingHTTP7; no scanner/conftest/MF/package '
    'or product mutation by architecture repair. Current upstream Portal0ab/Current37 except reviewed factory6613 '
    'qualified9ad86d64; effective6/answers2b73 held. NEXT original default PG on committed H/T/count2542 then '
    'actual original architecture controls and first real ASGI healthy1, then remaining HTTP51 without healthy replay. '
    'No prior runtime acceptance transferred; original startupNORMAL54 RED retained and PortalNORMAL64 RUNNING '
    'under separate Gate source0ab. Parent owns HTTP Git/index/HF; all authors source HOLD. '
    'Native UID1002/1003/Core1001 cohort/defaultIMAGE/TLS/provision/official errorlogger traceback+cause redaction/'
    'SSE/Arabic assets/owned early L12-B11 consumers/VERSION/full authoritative legs/integrated acceptance/'
    'verified merge/release/deploy/full6 OPEN. P9 producer/P17 extension ownership remains explicit in956b502b, '
    'not blanket P17 work assigned to6. Real signins/Kimi renewal/captures/canaries/probes BLOCKED until P7P8 '
    'acceptance; selected GitHub references retained/no scopefreeze/newpackage. Source/docs ordinary pushed, '
    'original sync7331 LOCK_HELD/e03c/ignored cache-memory mirror UNCONFIRMED. No P5 app/IMAGE/.3/paid/LIVE/'
    'RouterOS/production deployment action.'
)
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 actual browser HTTP pairing and private read |'
ids = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = prefix + ' RootCodex01a1d35d-6f16 / source7HOLD +RootGitHF / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | HTTP5 C02ad647 unchanged; architecture2 CP55cbb/static917f PASS/non-author delta C0. All146 old definitions+HTTP7/Pair4/Core2 held. HTTP52+newarchitecture22 UNRUN; NEXT committed H/T/count2542 originalPG/healthy1 then remaining51+architecture22. Native/defaultTLS/logger/SSE/early consumers/VERSION/gates/release/full6 OPEN. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, line in enumerate(lines[:end]) if line.startswith('- تأهلت مدخلات ربط المتصفح المجمعة،')]
assert len(ids) == 1
lines[ids[0]] = '- اكتمل تأهيل استيرادي إطار المتصفح وضوابطهما المحددة، مع حفظ كل التعريفات السابقة؛ الفحوص الثابتة والمراجعة المصدرية ناجحة. حالاتHTTP الـ٥٢ وضوابط المعمارية الـ٢٢ لم تُشغّل بعد. التالي الفحص الأصلي ثم المسار السليم أولًا؛ التشغيل على الراوتر والقبول الكامل باقٍ.'
assert hp.read_bytes() == ho
assert all((W / n).read_bytes() == raw for n, raw in {**source5, **source2}.items())
(E / 'BEFORE_HANDOFF.md').write_bytes(ho)
hp.write_bytes((nl.join(lines) + nl).encode('utf-8'))
names = [*source2, 'docs/HANDOFF.md']
subprocess.run(['git', 'add', '--', *names], cwd=W, check=True)
assert set(git('diff', '--cached', '--name-only').splitlines()) == set(names)
subprocess.run(['git', 'commit', '-m', 'test(p6): bound portal framework import grants to original ASGI composition'], cwd=W, check=True)
head, tree = git('rev-parse', 'HEAD'), git('rev-parse', 'HEAD^{tree}')
entries = subprocess.check_output(['git', 'ls-tree', '-rz', '--name-only', head], cwd=W).split(b'\0')
entries = [name for name in entries if name]
assert len(entries) == 2542 and b'deploy/router/bootstrap.toml' not in entries
assert all(subprocess.check_output(['git', 'show', head + ':' + n], cwd=W) == raw for n, raw in {**source5, **source2}.items())
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-http-runtime'], cwd=W, check=True)
assert git('ls-remote', 'origin', 'refs/heads/codex/p6-portal-http-runtime').split()[0] == head
assert not git('status', '--porcelain')
(E / 'RESULT.json').write_text(json.dumps({
    'head': head, 'tree': tree, 'count': 2542, 'protected_NAME_absent': True,
    'source7': review['source7'], 'architecture_checkpoint': sha(cp_raw),
    'independent_source7_delta_review': sha(RP.read_bytes()),
    'HTTP52_architecture22_UNRUN': True, 'clean_pushed_remote_verified': True,
    'next': 'original default preGate on this exact head/tree/count, then actual healthy1 and new/affected checks',
}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('HTTP_FRAMEWORK_ARCHITECTURE2_REVIEWED_PRESERVED', head, tree, '2542')
