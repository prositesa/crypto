from __future__ import annotations
import hashlib
import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-paper-protection'
E = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/native-protection-v1/r6-receive-market-lifetime-4744/root-repair-v1/coherent-4744-v1'
assert E.is_relative_to(R / '.cache') and '..' not in E.parts
E = Path('\\\\?\\' + str(E))
E.mkdir(parents=True, exist_ok=True)
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def run(*args: str) -> bytes:
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env, check=True, capture_output=True).stdout
def sh(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
def tree(ref: str) -> dict[str, tuple[str, str]]:
    result = {}
    for entry in run('ls-tree', '-r', '-z', ref).split(b'\0'):
        if entry:
            meta, path = entry.split(b'\t', 1)
            mode, kind, oid = meta.decode('ascii').split()
            assert kind == 'blob'
            result[path.decode('utf-8')] = (mode, oid)
    return result
assert run('rev-parse','HEAD').decode().strip() == '046a96bea1daf18e675ac2256f14bd3e7cdb916b'
assert run('rev-parse','MERGE_HEAD').decode().strip() == '4744c446b4d7c35f43c442f27c2552589dc62662'
conflicts = run('diff','--name-only','--diff-filter=U').decode('utf-8').splitlines()
assert set(conflicts) == {'AGENTS.md','docs/HANDOFF.md'}, conflicts
pattern = re.compile(r'(?ms)^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n?')
changed = {}
raws = {}
for name in conflicts:
    p = W / name
    raw = p.read_bytes()
    raws[name] = raw
    dest = E / (name.replace('/', '_') + '.merge-conflict.original')
    assert not dest.exists() or dest.read_bytes() == raw
    dest.write_bytes(raw)
    text = raw.decode('utf-8').replace('\r\n','\n')
    blocks = list(pattern.finditer(text))
    assert len(blocks) == (1 if name == 'AGENTS.md' else 2)
    def resolve(match: re.Match[str]) -> str:
        ours, theirs = match.group(1), match.group(2)
        if name == 'AGENTS.md':
            return ours.rstrip() + '\n\n' + theirs
        if ours.startswith('- **CURRENT PR174'):
            return ours + '\nHistorical dependency integration notes and mistaken takeover timestamps are preserved in the original conflict evidence and Git. Actual dependency commits1fd953ff and4744c446 occurred at21:22:46 and21:25:16 UTC; ownership remained Claude as corrected in canonical HANDOFF.\n'
        assert ours.startswith('| Native PAPER protection producer |')
        nonflat = [line for line in theirs.splitlines() if line.startswith('| P5 nonflat S9 financial/risk recovery |')]
        assert len(nonflat) == 1
        return ours + nonflat[0] + '\n'
    changed[name] = pattern.sub(resolve, text)
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note = (f'ANSWER {stamp} TO ROOT/CLAUDE: OWN PR174 coherent dependency integration copies exact4744 into retirement046a with an ordinary merge. '
        'Every non-doc Git entry matches4744 except service and the new lifetime test, both EXACT reviewed046a bytes94dd/8968; shared PRIMARY worktree/branch untouched. '
        'Doc conflicts preserved and both recovery/retirement rules retained. Native5 source preflight57ea/selector df44 remains useful, but the new frozen count/current PG is required before dispatch. '
        'Known plans-first import cycle remains Claude attribution, no whole-integration acceptance; standalone missing declaration is resolved by actual committed dependency, not a stub. '
        'NEXT current source-count preflight and the first bounded five-case native diagnostic, only under Root release; original20/39/H checks not repeated.')
h = changed['docs/HANDOFF.md']
anchor = '## Now (current entries only)\n'
assert h.count(anchor) == 1
h = h.replace(anchor, anchor + '\n' + note + '\n', 1)
old = next(s for s in h.splitlines() if s.startswith('| Native PAPER protection producer |'))
h = h.replace(old, old.replace('Native preparation after import qualification;', 'Actual4744 dependency integrated in OWN PR174; current frozen-source PG then native5 preparation;'), 1)
changed['docs/HANDOFF.md'] = h
for name, text in changed.items():
    assert (W / name).read_bytes() == raws[name]
    assert not pattern.search(text)
    (W / name).write_bytes(text.encode('utf-8'))
run('add','--',*conflicts)
assert not run('ls-files','-u')
expected = tree('4744c446b4d7c35f43c442f27c2552589dc62662')
supplier = tree('046a96bea1daf18e675ac2256f14bd3e7cdb916b')
own = ['src/trader/sys/service/paper_protection.py','tests/unit/service/test_native_protection_market_retirement.py']
for name in own:
    expected[name] = supplier[name]
actual = {}
for entry in run('ls-files','--stage','-z').split(b'\0'):
    if entry:
        meta, path = entry.split(b'\t',1)
        mode, oid, stage = meta.decode('ascii').split()
        assert stage == '0'
        actual[path.decode('utf-8')] = (mode,oid)
def code(entries: dict[str, tuple[str,str]]) -> dict[str, tuple[str,str]]:
    return {name:value for name,value in entries.items() if name != 'AGENTS.md' and not name.startswith('docs/')}
assert code(actual) == code(expected), sorted(k for k in set(actual)|set(expected) if code(actual).get(k)!=code(expected).get(k))
pins = {'src/trader/sys/service/paper_protection.py':'94dd223ddcb3eff60bac1f671cb3f8be23461331eab1b34ccc84b03243c42742','tests/unit/service/test_native_protection_market_retirement.py':'89686b5dc0a13791ae1444a63ea422499330b3b1ba705ca544fd17cdf7d89c98'}
for name, pin in pins.items():
    assert sh((W/name).read_bytes()) == pin
protected = 'deploy/router/bootstrap.toml'
assert actual[protected][1] == '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
run('diff','--check','--cached')
proof = {'utc':stamp,'parents':['046a96bea1daf18e675ac2256f14bd3e7cdb916b','4744c446b4d7c35f43c442f27c2552589dc62662'],'non_doc_inverse':'EXACT_4744_PLUS_TWO_REVIEWED_046A_FILES','own_physical_pins':pins,'metadata_count':len(actual),'protected':{'path':protected,'mode_oid':actual[protected],'physical':'UNREAD_UNQUALIFIED'},'conflict_artifacts':{name:sh(raw) for name,raw in raws.items()},'runtime':'UNRUN','pg':'PENDING_CURRENT_FROZEN_COUNT'}
(E/'MERGE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':'SOURCE_INVERSE_PASS','count':len(actual),'proof_sha256':sh((E/'MERGE_PROOF.json').read_bytes())}))
