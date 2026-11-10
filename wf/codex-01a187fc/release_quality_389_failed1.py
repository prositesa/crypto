from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
raw_pg = (Q / 'root-invalidation389-pregate/RESULT.json').read_bytes()
assert hashlib.sha256(raw_pg).hexdigest() == 'a3188a6cbb64efb11222f1be26bb3c8837a65ec208160943dc145904a7c4eb07'
pg = json.loads(raw_pg)
assert pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact'] and len(pg['actual_affected_paths']) == 207
selectors = json.loads((Q / 'ROOT_FIELDS517_SELECTORS.json').read_bytes())
failed = 'tests/unit/risk/test_market_source_quality_copy.py::test_actual_store_invocation_winner_does_not_publish_the_displaced_candidate'
assert failed in selectors and len(selectors) == 12
for name, value in [('ROOT_389_FAILED1_SELECTORS.json', [failed]), ('ROOT_389_ALL22_SELECTORS.json', selectors)]:
    path = Q / name
    assert not path.exists()
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
old = 'RootNOWcurrentdefaultPG OWNnewdetachedrun-quality-invalidation-389-pg/public2563+metadata2564/protectedUNQUALIFIED; actualfailed1localthenFIRSTnativeall22aftercurrentqualification'
assert text.count(old) == 1
text = text.replace(old, 'Current389DEFAULTPG TERMINAL0/a3188a6c/207actualToolpaths/CLEAN/public2563RAW+2564Gitmetadataexact/b16f70c0/protectedphysicalUNREAD_UNQUALIFIED. RootactualnewtestdiffREADclosed0: genuinepriorinvalidation+hostileoldendedpointer/refusal/noCopy/freshactualrestore; original4product+other21casesheld/SAMEproductreview52e56 reused. RootRELEASES ONLYchangedfailed1 DIAGlocalA ownrun-quality-389-failed1-x86 thenFIRSTnativeall22afteractualpass; no21localrepeat/no scopepromotion', 1)
text = text.replace('ignoredmirrorUNCONFIRMEDLOCK_HELD/nooverride.', 'ignoredmirrorUNCONFIRMEDLOCK_HELD/nooverride.', 1)
lines = text.splitlines(keepends=True)
hits = [i for i, line in enumerate(lines) if line.startswith('| P5 PRICE native target integration |')]
assert len(hits) == 1
lines[hits[0]] = '| P5 PRICE native target integration | Root01a187fc / win-naji | TEST-only389/bc9 +currentdefaultPG0/a3188a6c/public2563RAW+2564metadataheld/protectedUNQUALIFIED. Rootreviewnewtestclosed0/original4products+other21casesheld/SAMEproductreview52e reused. ONLYfailed1local released ownfrozenW, firstnative22 after actualpass, changedPAPERtargetpending; old21P1F retained/full5OPEN. |\n'
anchor = '## Now (current entries only)\n'
assert ''.join(lines).count(anchor) == 1
text = ''.join(lines).replace(anchor, anchor + '\nANSWER 2026-11-10 13:56 UTC TO ROOT: NormalRootsync30115 terminalLOCK_HELD exit1/nooverride; main/sourcepushesverified, ignored cache/memory mirror remainsUNCONFIRMED. Existingmemoryindex nowlinks actualSOLOwatcherexception; no externalinboxpoll/ACK or lock/processsteal.\n', 1)
assert hf.read_bytes() == raw
hf.write_text(text, encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Run only corrected quality invalidation case before first native controls'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True)
