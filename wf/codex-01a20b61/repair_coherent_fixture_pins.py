"""Two-test literal oracle repair; no product import or execution."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-phase-join-01a20b61'
H = 'e90035b750811f209dc832ced8363d22e07390c2'
O = C / '.cache/integration/p6-phase-join-01a20b61/literal-oracle-repair-v1'
REPLACEMENTS = {
    'tests/unit/deploy/test_sbox_release.py': [
        (b'assert limit == native_supervisor.CONTROL_LIMIT', b'assert limit == 1024'),
        (b'assert maximum == owner.MAX_META', b'assert maximum == 65536'),
    ],
    'tests/unit/scaffold/test_linux_brain_approved_control.py': [
        (b'assert original.file_limit(relative) == control.ROLE_ARTIFACT_LIMIT', b'assert original.file_limit(relative) == 32 * 1024 * 1024'),
        (b'assert approved.file_limit("unlisted") == control.ROLE_ARTIFACT_LIMIT', b'assert approved.file_limit("unlisted") == 32 * 1024 * 1024'),
    ],
}

def git(*args):
    return subprocess.check_output(['git', '-C', str(R), *args])

def proof():
    if git('rev-parse', 'HEAD').decode().strip() != H:
        raise RuntimeError('Preserve moved source')
    rows = {}
    for name, changes in REPLACEMENTS.items():
        old = git('show', f'{H}:{name}')
        expected = old
        for before, after in changes:
            if expected.count(before) != 1:
                raise RuntimeError('Missing unique original assertion')
            expected = expected.replace(before, after, 1)
        actual = (R / name).read_bytes().replace(b'\r\n', b'\n')
        if actual != expected:
            raise RuntimeError('Unexpected test edit')
        rows[name] = {'before_sha256': hashlib.sha256(old).hexdigest(), 'after_sha256': hashlib.sha256(actual).hexdigest(), 'changed_assertions': 2}
    allowed = {*REPLACEMENTS, 'docs/HANDOFF.md', 'docs/spec/lessons.md', 'docs/spec/mistakes-ledger.md'}
    changed = set(git('diff', '--name-only', 'HEAD').decode().splitlines())
    if not changed <= allowed or not set(REPLACEMENTS) <= changed:
        raise RuntimeError('Changed path ownership mismatch')
    return {'base': H, 'test_files': rows, 'product_source_unchanged': True, 'independent_literal_assertions': 4, 'runtime_or_phase_acceptance': False}

def prepare():
    if O.exists():
        raise RuntimeError('Preserve existing result')
    result = proof()
    for rel, anchor, added in [
        ('docs/HANDOFF.md', '# HANDOFF: current work', '- **P6-COHERENT-LITERAL-ORACLE-REPAIR-20261124:** Root two-test-only repair of measured e900 full-static four refusals: independent 1024-byte proc row, 65536-byte owner metadata and 32MiB default census assertions. Original inputs, unknown-owner/no-effects guards and approved closed exception remain unchanged; all product source held. Original e900 STATIC_RED archive1db2e7d0 preserved, normal sync64308 terminal LOCK_HELD after main claimb74f1588 without lock/deletion override. Existing independent-oracle guard caught all4; repair proof at literal-oracle-repair-v1. Current full-source/native/default/phase acceptance stillOPEN.\n\n'),
        ('docs/spec/lessons.md', '- Independent test oracles (Phase8, 2026-11-17):', '- Phase6 coherent fixture boundary repair (2026-11-24): pin observed 1024-byte proc rows, 65536-byte owner records and 32MiB generic census independently in assertions; keep the invoked subject constants and exact approved exception separate. Existing independent-oracle pre-gate caught all four coupled assertions before runtime.\n\n'),
        ('docs/spec/mistakes-ledger.md', '# Mistakes ledger: what went wrong, what it cost, what now prevents it', '\n\n## 2026-11-24: independent coherent fixture bounds\n\nFour expected bounds reused subject constants in two deployment/scaffold tests. Exact e900 full pre-gate refused before runtime (archive1db2e7d0). Four independent literal assertions now bind 1024-byte proc rows, 65536-byte owner records and 32MiB generic census while preserving original calls, approved closed exception and every product source byte. Existing automated independent-oracle guard retained; source/component checks never replace the coherent pre-gate. Proof: literal-oracle-repair-v1/SOURCE-PROOF.json.\n'),
    ]:
        path = R / rel
        raw = path.read_bytes()
        text = raw.decode('utf-8')
        if text.count(anchor) != 1 or added.strip() in text:
            raise RuntimeError('Unexpected or repeated document anchor')
        if rel.endswith('mistakes-ledger.md'):
            text += added
        else:
            text = text.replace(anchor, added + anchor, 1)
        if path.read_bytes() != raw:
            raise RuntimeError('Concurrent document write')
        path.write_bytes(text.encode('utf-8'))
    O.mkdir(parents=True)
    (O / 'SOURCE-PROOF.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result))

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--repo')
    p.add_argument('--head')
    a = p.parse_args()
    if a.repo:
        if Path(a.repo).resolve() != R.resolve() or a.head != H:
            raise RuntimeError('Wrong source fence')
        print(json.dumps(proof()))
    else:
        prepare()
