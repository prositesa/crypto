from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT / '.claude/worktrees/wf_9d669769-6a3-9'
BASE = ROOT / '.cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5/actual-clock-relay-native-v1/root-wrapper-v1'
paths = [ROOT / '.cache/clock-relay18c-p', ROOT / '.cache/clock-relay18c-n']
assert all(not path.exists() and path.resolve().is_relative_to((ROOT / '.cache').resolve()) for path in paths)
target = BASE / 'OUTPUT-LEASE-short-paths.json'
assert not target.exists()
target.write_text(json.dumps({
    'state': 'ROOT_EXTENDS_CACHE_ONLY_OUTPUT_LEASE_BEFORE_SHORT_EXPORT_PREPARATION',
    'owner': 'ROOT01a187fc / p6_core_invocation same wrapper author / win-naji',
    'paths': [str(path) for path in paths],
    'use': 'Two separately bound single-control strict V5 packages and fresh pure ZIP exports; no active project/source/memory checkout or new branch.',
    'source': '18c626f10464b4ae83a642239598b9bf2eff711a', 'files': 2031,
    'zip': '6def5a03bf1284d7cce60e45ca2926bc882e16dc48067663a17bac8ccbca80b5',
    'preserved_stop': 'Long authorized wrapper path hit Windows FileNotFoundError at source/docs/evidence/step-1b/config-deferred-keys-and-bounds.md. Partial export stays UNQUALIFIED/incomplete and preserved, not an empty inventory. Earlier exact-origin host assertion stop preserved. Original ZIP/manifest unchanged, no native dispatch.',
    'rules': 'Same resource71c73 V5/defaultCaps/netnone/4g/5/45/300/slotwait7200/SRCRO/heldFD/stage/source/ZIP/image/instrumentation/nativeidentity/onlyowned64IDcleanup constraints. No pathlength bypass/delete/dirty reuse/relaxed inventory/secretaccess. Author may prepare/bind/statics only; Root reviews and dispatches later.',
    'next': 'Complete full fresh2031-file exports on short paths and exact receipts, closed typed/DATA judges, immutable PREPARED/READY then same integrated wrapper review before Root native. No native/Docker/Git/HANDOFF by author.'
}, indent=2) + '\n', encoding='utf-8')
pin = hashlib.sha256(target.read_bytes()).hexdigest()
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=WORK, encoding='utf-8').strip()
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 integrated startup CURRENT CLAIM'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'p6_core_invocation ACTIVE on cache-only strict V5 wrapper, no native by author.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'p6_core_invocation ACTIVE on cache-only strict V5 wrapper, no native by author. Host long-path export stopped FileNotFound at docs/evidence/step-1b/config-deferred-keys-and-bounds.md; partial export and earlier origin-assertion stop preserved UNQUALIFIED, original ZIP/manifest held. Cache-only OUTPUT-LEASE ' + pin[:12] + ' BEFOREwrite permits fresh short .cache/clock-relay18c-p and -n two single-control packages/pure ZIP exports; no active checkout/memory/new branch or relaxed inventory.')
old = 'Latest72691 sync pending;'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'Latest72691 LOCK_BUSY;')
prefix = '| P6 CLOCK ephemeral observer lifetime |'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
lines[at[0]] = lines[at[0]][:-2] + ' Host long-path preparation UNQUALIFIED/preserved; output lease' + pin[:12] + ' fresh short p/n cache packages before native. |'
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'docs(p6): preserve path-length stop and lease short native outputs'], ['push', 'origin', 'claude/p6-attestd-runkinds']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
print(json.dumps({'lease_sha256': pin, 'paths': [str(path) for path in paths]}))
