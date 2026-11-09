from pathlib import Path
import datetime
import hashlib
import json
import stat
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
D = B / 'native-adv12-d856-retire'
F = R / '.claude/worktrees/run-si9-retire-8768'
head = '8768c2ca34ae0a523248902c43343dc42617b263'
run = 'ROOT-SI9-ADV12-D856-R2-ARM-A--role-b9a7bf04603a4c8d4fe0b20efac2b0cb'
census_sha = 'b47d71310677ce7f1a2b445c3b4ee7f241ccc442047a7be41e5d2debb49344e4'
program_sha = '17666eed056c4324048963bd8c91c6a0f3311dc1ebf2220403e9d9db9bed9921'
raw = (D / 'retire-census.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == census_sha
c = json.loads(raw)
report = json.loads((D / 'census-report.json').read_text(encoding='utf-8'))
receipt = json.loads((R / '.cache/integration/receipts/ROOT-SI9-RETIRE-CENSUS-8768.json').read_text(encoding='utf-8'))
assert receipt['exit'] == 0 and receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert receipt['before']['head'] == head and receipt['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
assert report['verdict'] == 'CENSUS_RECORDED' and report['recovery_source_held'] is True
assert report['recovery_source']['head'] == head and report['recovery_source']['program_sha256'] == program_sha
assert report['phase1']['census_sha256'] == census_sha and report['phase1']['custody_line_match'] is True
assert report['layout_regular_files_opened'] == 0 and report['runtime_authority'] is False
assert c['run'] == run and (c['dev'], c['ino']) == (27, 27399923)
assert c['binding_sha256'] == 'a768e55ed7e9a89e6c960ec65aa7cbcc000296a5c35cd17258497913b518e483'
assert c['pack_sha256'] == 'e6c1523be0550d70ee6a54a334659286de65cfbc250eb72ec8e0c21fd6d81d69'
assert c['owner'] == 'RETIRED' and c['uids'] == c['global_prefixes'] == 'ABSENT'
assert c['namespace_census'] == c['result'] == 'ABSENT'
assert c['root_groups'] == [0]
assert c['data'] == {'acl_access': 'ABSENT', 'acl_default': 'ABSENT', 'gid': 1000, 'kind': 'd', 'mode': 0o750, 'uid': 1000}
expected = {'adv12': ('d', 0, 0, 0o700, ['data']), 'adv12/data': ('d', 0, 0, 0o755, ['sb']),
            'adv12/data/sb': ('d', 0, 0, 0o755, ['keys', 'trust']),
            'adv12/data/sb/keys': ('d', 0, 0, 0o711, ['sbgk']),
            'adv12/data/sb/keys/sbgk': ('d', 0, 1011, 0o750, ['sbgk.key']),
            'adv12/data/sb/keys/sbgk/sbgk.key': ('f', 1011, 1011, 0o600, 32),
            'adv12/data/sb/trust': ('d', 0, 0, 0o700, ['sbgk.identity']),
            'adv12/data/sb/trust/sbgk.identity': ('f', 0, 0, 0o400, 149)}
assert set(c['layout']) == set(expected)
for name, (kind, uid, gid, mode, extra) in expected.items():
    row = c['layout'][name]
    values = row['stat']
    assert len(values) == 9 and all(type(value) is int for value in values)
    assert values[0] == 27 and values[1] > 0 and (values[3], values[4], stat.S_IMODE(values[2])) == (uid, gid, mode)
    if kind == 'd':
        assert stat.S_ISDIR(values[2]) and row['entries'] == extra
    else:
        assert stat.S_ISREG(values[2]) and values[5] == 1 and values[6] == extra and row['entries'] is None
assert c['marker'][:7] == [27, 27400772, 33060, 0, 0, 1, 119]
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=F)
assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=F).decode().strip() == head
assert hashlib.sha256((F / 'scripts/linux_gate.py').read_bytes()).hexdigest() == report['recovery_source']['linux_gate_sha256']
assert set(p.name for p in D.iterdir()) == {'census.log', 'retire-census.json', 'census-report.json'}
ack = {'census_sha256': census_sha, 'format': 'linux-gate.role-retire-census-ack.v1', 'program_sha256': program_sha, 'run': run}
with (D / 'ROOT_CENSUS_ACK.json').open('x', encoding='utf-8') as stream:
    stream.write(json.dumps(ack, sort_keys=True, separators=(',', ':')))
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'diff', '--cached', '--name-only'], cwd=R).strip()
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT: ACTUAL governed8768 census GREEN/CLEAN source held; Root read exact public metadata/whole8rows and authored ROOT_CENSUS_ACK.json for actual census {census_sha}, program {program_sha}, exact retained nonce. Old owner RETIRED, role UIDs/global prefixes ABSENT, original marker PRESENT, no completed result/namespace census, exact dev27/ino27399923/binding/pack/custody. Actual /data uid=gid1000 mode0750, Root groups[0], ACL access/defaultABSENT explains why cappedRoot cannot search it; keep actual EACCES distinct from uncapped absence in pending cofactor. Zero layout regular-file reads. STARTONLY ROOT-SI9-RETIRE-ACTUAL-8768 phase retire from SAME OWN clean detached8768, source/program frozen; exact whole-census recheck before effects, original marker-last and unchanged CLEAN required. No actual deletion success yet, no nativecase/phase acceptance; original d856 INFRA unchanged.\n'
s = s.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
assert p.read_bytes() == before
p.write_bytes(s.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record actual retained-layout census and exact Root disposition'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
raise SystemExit(subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(F), 'ROOT-SI9-RETIRE-ACTUAL-8768', '--diagnostic', 'router-role-retire', '--phase', 'retire', '--run', run, '--evidence', str(B / 'native-adv12-d856-failure'), '--census-sha256', census_sha], cwd=R).returncode)
