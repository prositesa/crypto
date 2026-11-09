from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
status = Q / 'ROOT_E2E_PATH_STATUS.json'
before_status = status.read_bytes()
d = json.loads(before_status)
d['ordered_blockers'][0] = 'Actual8768 retained .3 layout/marker/namespace retirement complete and original CLEAN confirmed; test/test2/test3 available under max TWO total native jobs. Third-job release still held.'
d['claude_path_items']['SI9_retirement'] = 'COMPLETE bounded actual disposition at8768, exact8 rows+marker+namespace removed/sourceheld; original failed installedADV12 case remains INFRA. See ROOT_ACTUAL_8768_RETIREMENT_RESULT.'
d['claude_path_items']['SI9_routeA_cofactor'] = 'Claude next frozen uncappedABSENT/cappedEACCES cofactor and exact source review/current7-artifact producer packet before installedADV12 retry. Actual /data uid1000/gid1000 mode0750/noACL, Rootgroups0; never map denied to absence.'
d['component_only'] = 'Historical old6cf H1-H5 1324PASS+1RED retained; current d312 whole new5+all H1-H5 baseline running before product copy-work move. Components/source/static results do not advance native E2E proof.'
assert status.read_bytes() == before_status
status.write_text(json.dumps(d, indent=2) + '\n', encoding='utf-8')
q = (Q / 'native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1').resolve()
assert q.is_relative_to(R.resolve())
q = Path('\\\\?\\' + str(q))
review = (q / 'RECON_A119_PRIMARY_PATH_REVIEW_OPEN1.json').read_bytes()
assert hashlib.sha256(review).hexdigest() == '01042b511f831d7163f3525727d3574eef25eddbf4cb781fe8b909301e7e3284'
ack = {'grade': 'PRECISE_REPAIR_WITHIN_EXISTING_CORE_DATA_LEASE_NOT_ACCEPTANCE',
       'source': 'a119bc98bf81673427c5124189ab92399d525611', 'review_sha256': hashlib.sha256(review).hexdigest(),
       'owner': 'UID same source branch; E11 ordinary successor union',
       'nodes': ['NativePaperFinancialSource.primary_order_data', 'PaperRiskRepository.check_primary_core_projection', 'owned new primary test projection assertion'],
       'repair': 'Authenticate original request/class/owner before reading fields; exact shallow declared-field native typed mapping with only envelope=None. Original strict validation and canonical fullwire/CoreDATA equality held. Preserve InstrumentKey/DispatchKey native dataclass types; no recursive Python dump used as strict constructor input.',
       'held': 'Original Domain/OrderRequest/Core/Guard/math; authoritative full wire envelope/receipt/context/dispatch; no model_construct/model_copy/projection as permission.',
       'controls': 'Independent direct typed field/fullwire equality oracle and genuine firstPRIMARY/scalar/reopen controls; all cases still UNRUN.',
       'limit': 'Source-only mechanical blocker; not cause of earlier measured TCP failures.'}
(q / 'ROOT_PRIMARY_TYPED_PROJECTION_REPAIR_LEASE.json').write_text(json.dumps(ack, indent=2) + '\n', encoding='utf-8')
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'diff', '--cached', '--name-only'], cwd=R).strip()
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
prefix, rest = s.split('## Now (current entries only)\n', 1)
now, tail = rest.split('\n## ', 1)
obsolete = ('Full 18:05 SI9 dfdd packet READ', 'Independent complete dfdd retirement review also OPEN1 only', 'Full 18:40 target-fix packet READ', 'ACTUAL governed8768 census GREEN/CLEAN source held')
paragraphs = now.split('\n\n')
removed = [para for para in paragraphs if para.lstrip().startswith('ANSWER ') and any(marker in para for marker in obsolete)]
assert len(removed) == 4, len(removed)
now = '\n\n'.join(para for para in paragraphs if para not in removed)
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO UID/E11/CLAUDE/ROOT: Independent a119 FIRST PRIMARY call-path review OPEN1 typed reconstruction, packet01042b51/proof39anchors held. Root read actual new Source.primary_order_data and Store.check_primary_core_projection: recursive Python model_dump flattens native InstrumentKey/DispatchKey dataclasses and original strict constructor refuses. Exact existing CoreDATA lease correction RELEASED for only those NEW nodes plus independent new test oracle: authenticate first, shallow declared native-field mapping, replace ONLY envelopeNone, original strict/canonical/fullauthoritative joins held; no Domain/model_construct/copy/math change. ROOT_PRIMARY_TYPED_PROJECTION_REPAIR_LEASE saved. This is distinct from inherited graphSHA/outboxID two-node fix already leased; UID owns both in ordinary successor, E11 current frozen supplier-union31693555 retained/PG/native held. No actual native cause inferred. Root current axis updated to actual .3 retirement COMPLETE; obsolete four census-start/review Now paragraphs removed after actual result, evidence remains immutable/Git history. Whole H1 baseline still running, full5/6 open.\n'
s = prefix + '## Now (current entries only)\n\n' + entry + now + '\n## ' + tail
assert p.read_bytes() == before
p.write_bytes(s.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Keep current path truthful and record typed projection repair'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('Current path and precise projection repair disposition saved.')
