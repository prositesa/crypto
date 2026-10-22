"""Root review of completed held-reader artifacts, no offered imports or test run."""
import base64
import collections
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
H = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
pp = H / 'runtime-four-completed-packet-linux-01a16039-v1.json'
assert sha(pp) == '9302d1d2c6572704dc55b380092c40525158ac8e02e82ec32772a4c51ea03241'
p = read(pp)
ep = H / p['evidence']['path']
assert sha(ep) == p['evidence']['sha256'] and len(read(ep)) == 140
for rel, digest in read(ep).items(): assert sha(H / rel) == digest, rel
for key in ['terminal', 'source_static_packet', 'root_source_static_review', 'independent_source_static_review', 'harness_review', 'runtime_release', 'runtime_plan', 'owned_container_absence']:
    assert sha(H / p[key]['path']) == p[key]['sha256'], key
assert p['owned_container_absence']['all_four_absent'] is True
expected = p['source22_pins']; assert len(expected) == 22
for folder in ['source', 'frozen-source22', 'runtime-source22']:
    assert {q.relative_to(H / folder).as_posix(): sha(q) for q in (H / folder).rglob('*') if q.is_file()} == expected
terminal = read(H / p['terminal']['path']); assert terminal['status'] == 'FOUR_FRESH_98_GREEN'
observed = []
ids0 = None
for row in p['legs']:
    rp = H / row['receipt_path']; assert sha(rp) == row['receipt_sha256']
    r = read(rp); leg = rp.parent
    assert r['exit'] == 0 and r['status'] == 'GREEN_98_NEW28_AFFECTED_READER70' and not r['metadata_errors']
    assert r['stdout_sha256'] == sha(leg / 'stdout.txt') and r['stderr_sha256'] == sha(leg / 'stderr.txt')
    raw = (leg / 'stdout.txt').read_bytes()
    blocks = [json.loads(v.split(b' ', 1)[1]) for v in raw.splitlines() if v.startswith(b'HELD_AUTH_RUNTIME_RESULT ')]
    assert len(blocks) == 1
    rawxml = base64.b64decode(blocks[0].pop('junit_raw_base64'), validate=True)
    assert rawxml == (leg / 'report.xml').read_bytes()
    proof = read(leg / 'proof.json'); assert blocks[0] == proof == r['proof']
    assert proof['junit_raw_sha256'] == sha(leg / 'report.xml')
    vv = [v.decode() for v in re.findall(rb'^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$', raw, re.M)]
    assert vv == proof['collected_unique_nodeids'] == r['successful_unique_vv_nodeids'] == r['xml_nodeids']
    assert len(vv) == len(set(vv)) == 98 and len(proof['families']) == 39
    assert proof['cases_by_file'] == {'tests/safebox/vault/test_held_index_auth.py': 28, 'tests/safebox/vault/test_file_vault_read.py': 70}
    assert proof['pytest_exit'] == 0 and proof['collection_errors'] == proof['deselected_nodeids'] == []
    assert proof['unexpected_product_or_kernel_modules'] == []
    phases = proof['reports']
    assert len(phases) == 294 and all(v['outcome'] == 'passed' for v in phases)
    assert collections.Counter((v['nodeid'], v['when']) for v in phases) == collections.Counter({(n, phase): 1 for n in vv for phase in ['setup', 'call', 'teardown']})
    cases = ET.fromstring(rawxml).findall('.//testcase')
    assert collections.Counter(c.attrib['classname'].replace('.', '/') + '.py::' + c.attrib['name'] for c in cases) == collections.Counter(vv)
    assert not any(list(c) for c in cases)
    for field in ['source22_private_before', 'source22_private_after', 'source22_ro_before', 'source22_ro_after']: assert proof[field] == expected
    assert proof['network_interfaces'] == ['lo'] and proof['security_status'] == {'CapEff': '0000000000000000', 'NoNewPrivs': '1'}
    assert proof['uid'] == proof['gid'] == 1000 and proof['HOME'] == '/home/tester' and proof['vault_test_mode'] == '0o700'
    assert r['host_source22_before_after_exact'] and r['unchanged_kernel53_other_foundations_or_causal_executed'] is False
    if ids0 is None: ids0 = vv
    else: assert vv == ids0
    observed.append({'leg': row['leg'], 'observed_cases': 98, 'new': 28, 'affected_reader': 70, 'families': 39, 'passed_phases': 294, 'receipt_sha256': sha(rp)})
peerpath = H / 'runtime-four-completed-execution-peer-r11-v1.json'
assert sha(peerpath) == '08182048d5ad777af08e3b3f4f69bd8d84d0d552904743137e5084cc2958c0a5'
assert read(peerpath)['findings'] == []
out = H / 'runtime-four-completed-root-v1.json'; assert not out.exists()
out.write_bytes((json.dumps({'status': 'ROOT_COMPLETED_HELD_AUTH98_FOUR_RUNTIME_ARTIFACT_AUDIT_CLOSED', 'author_packet_sha256': sha(pp), 'evidence140_raw_exact': True, 'source22_frozen_runtime_raw_exact': True, 'observed': observed, 'vv_hook_XML_and_all_three_phases_exact': True, 'owned_four_absence_receipt_sha256': p['owned_container_absence']['sha256'], 'execution_peer_sha256': sha(peerpath), 'role_disclosure': 'Root plus r11 independent of Linux harness executor. r11 authored source extraction; source independence was already separately provided by root and linux source reviews.', 'original_kernel53_or_baseline_rerun_by_reviewer': False, 'full_owner_5s_flock_generation_nonce_powerloss_latestness_actual_SI3_acceptance': False, 'next': 'Reuse completed private98x4. Full owner and original duration policy remain separate unfinished work; no routine baseline repeat.'}, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'cases_each': 98, 'legs': 4}))
