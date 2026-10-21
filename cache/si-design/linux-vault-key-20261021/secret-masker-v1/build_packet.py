"""Bounded own-package portable foundation handoff, with original evidence retained."""

import hashlib
import json
from pathlib import Path

here=Path(__file__).resolve().parent
source=here/'source'
amd=json.loads((here/'runs/run0001/receipt.json').read_text())
tools=json.loads((here/'runs/run0002/receipt.json').read_text())
arm=json.loads((here/'runs/run0003/receipt.json').read_text())
reuse=json.loads((here/'runtime-reuse-final.json').read_text())
assert all(row['exit']==0 for row in tools['results'])
for row in amd['results'][1:]+arm['results']:
    p=row['proof'];assert row['exit']==0 and p['cases']==125
    assert p['failures']==p['errors']==p['skips']==0
assert reuse['all_test_function_class_AST_exact'] and reuse['test_import_sets_exact']
newpaths=['src/trader_safebox/vault/'+x for x in ['errors.py','secret_scan.py','secret.py','scrub.py']]
newpaths += ['tests/safebox/vault/'+x for x in ['support.py','test_secret.py','test_scrub.py','test_masker_floor.py','test_secret_scan.py']]
pins={n:hashlib.sha256((source/n).read_bytes()).hexdigest() for n in newpaths}
raws=['reuse-proof-final.json','runtime-reuse-final.json','runs/run0001/receipt.json',
      'runs/run0001/statics.stdout.txt','runs/run0001/pytest-A.stdout.txt','runs/run0001/pytest-B.stdout.txt',
      'runs/run0002/receipt.json','runs/run0002/statics.stdout.txt',
      'runs/run0003/receipt.json','runs/run0003/pytest-A.stdout.txt','runs/run0003/pytest-B.stdout.txt']
report={
 'format':1,'scope':'CACHE ONLY SI3 own Secret/Masker/errors/secret_scan portable foundation',
 'status':'FOCUSED125_X64_A_B_ARM64_A_B_AND_FINAL_STATICS_GREEN_NOT_ADOPTED_NOT_FULL_SI3',
 'no_tracked_docs_memory_MANIFEST_git_sync_router_account_mail_action':True,
 'key_foundation_269d_3484_unchanged':True,
 'candidate_pins':pins,
 'implementation':'All4 production modules AST exact to legacy after own namespace/docstrings only. Own package imports only itself/stdlib. Existing bounds8/40/8, exceptions/class hierarchy, Secret lifetime/printing/reveal and Masker representation behavior preserved.',
 'reuse_proof':'reuse-proof-final.json',
 'tests':{'cases_each_leg':125,'configured_hypothesis':{'max_examples':500,'derandomize':True,'database':None,'deadline':None},
  'included':'Whole21 Secret test functions;12 portable Masker/Emitter functions;4 portable floor functions;13 scanner/name/depth functions and original independent renderings/leaked_fragments helpers. Parameterization expands to125 runtime cases.',
  'omitted':'Command-context, KeyManager, config loader/registry integration require old runtime roots. They are not imported or claimed covered; omitted function names are explicit in reuse-proof-final.json.',
  'canary':'Deterministic unique public synthetic counter value replaces random helper canary only. No production randomness change or actual credential.',
  'final_format_reuse':'Only test/helper formatting and import order changed after runtime125. All production raw bytes, all test/helper function/class AST and import sets exact; runtime-reuse-final.json avoids redundant unchanged full module execution.'},
 'linux_evidence':{'amd64_run':'runs/run0001/receipt.json','amd64_image':amd['image'],
  'final_statics_run':'runs/run0002/receipt.json','statics':tools['results'][0]['proof']['tools'],
  'arm64_run':'runs/run0003/receipt.json','arm64_image':arm['image'],
  'arm64_machine':'aarch64','python':'3.14.8','network':'none','UID_GID':'1000:1000',
  'HOME':'Image default /home/tester; no override','root_repo_mount':False,'account_mounts':False,
  'raw_hash_semantics':'Actual subprocess byte streams via write_bytes; receipt hashes match raw bytes.'},
 'preserved_failures':['Initial preparation AST helper AssertionError before any runtime: independent deep-copy comparator now verifies all complete current AST. Cause of first helper assertion is not asserted; candidate and diagnostic helper retained.',
  'run0001 staticsRED: import sorting/formatting in newly assembled tests; strictmypy alreadyGREEN; all125 tests pass each A/B. Original source snapshots/raws retained. run0002 finalstatics allGREEN.'],
 'proposed_exact_later_claim':{'new_paths':newpaths,
  'shared_existing_or_prior_foundation_dependencies':['src/trader_safebox/vault/__init__.py','tests/safebox/vault/__init__.py'],
  'MANIFEST':'src/trader_safebox/data/MANIFEST.toml; ordinary FILE rows with candidate pins only after exact source claim/review',
  'no_new_permission':'No TMP-SB-L6 ignore, frozen invariant edit, new dependency, getpass/ctypes, root shim or source967 change.'},
 'limitations':['Not the encrypted vault, IO/FD intake, key registration, file format, AEAD, durability, roots, email sender, delivery queue or external heartbeat.',
  'Masker only knows registered renderings and retains immutable needle strings; Secret wiping is best effort. No arbitrary transformation/caller-memory/caller-traceback isolation guarantee.',
  'No full authoritative SI3 gate or actual adoption/frozen MANIFEST validation is claimed.'],
 'next':'Root authorized fresh keyintake-v1 cache prototype combining this immutable source snapshot and key269d; exact documented FIFO/1KiB/always-close/EBADF=>KEY_MISSING/register_with only, preserving both prior candidates.',
 'evidence_raw_pins':{n:hashlib.sha256((here/n).read_bytes()).hexdigest() for n in raws},
}
output=here/'packet.json'
with output.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2);f.write('\n')
print(json.dumps({'packet':str(output),'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),'pins':pins},indent=2))
