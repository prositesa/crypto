"""Read-only dependency handoff after focused ARM64 proof; no new source scope adopted."""

import hashlib
import json
from pathlib import Path

here=Path(__file__).resolve().parent
repo=here.parents[2]
arm=here/'arm64-run0001/receipt.json'
receipt=json.loads(arm.read_text())
peer=here/'peer-review-01a16039-final.json'
assert json.loads(peer.read_text())['status']=='CLEAR_CACHE_TVK1_FOUNDATION_AFTER_CONSTRUCTOR_FIX_FOCUSED_ONLY'
assert receipt['source_before']==receipt['source_after']
for row in receipt['results']:
    proof=row['proof']
    assert row['exit']==0 and proof['cases']==385
    assert proof['errors']==proof['failures']==proof['skips']==0
    assert proof['machine']=='aarch64' and proof['home']=='/home/tester'
inputs=[
 '.cache/linux-design/result.json','.cache/linux-design/PLAN.md','.cache/si-design/PLAN.md',
 'src/trader/admin/vault/secret.py','src/trader/admin/vault/scrub.py',
 'src/trader/admin/vault/errors.py','src/trader/config/secret_scan.py',
 'src/trader/admin/vault/console.py','tests/unit/vault/test_secret.py',
 'tests/unit/vault/test_scrub.py','tests/unit/vault/test_masker_floor.py',
 'tests/unit/vault/test_no_secret_leak.py','tests/unit/vault/support.py',
 'tests/safebox/frozen/test_boundary.py','tests/architecture/rules/contracts.py',
]
raw_paths=['arm64-run0001/receipt.json','arm64-run0001/pytest-A.stdout.txt',
           'arm64-run0001/pytest-A.stderr.txt','arm64-run0001/pytest-B.stdout.txt',
           'arm64-run0001/pytest-B.stderr.txt','arm64-run0001/image-inspect.stdout.json',
           'arm64-run0001/run_inner.py','peer-review-01a16039-final.json']
report={
 'format':1,'scope':'Cache-only ARM64 focused proof plus read-only exact next dependencies',
 'no_tracked_docs_memory_git_sync_router_account_mail_action':True,
 'candidate_pins':receipt['source_before'],
 'arm64':{
  'status':'FOCUSED_GREEN385_EACH_LEG_NOT_FULL_SI3',
  'receipt':'arm64-run0001/receipt.json','image':receipt['image'],
  'image_architecture':'arm64','python':'3.14.8','machine':'aarch64','pytest':'9.1.1',
  'installed_image_reused':True,'download_install_new_image':False,
  'network':'none','root_repo_mount':False,'account_mounts':False,
  'HOME':'Default /home/tester retained; no HOME environment override',
  'legA':receipt['results'][1]['proof'],'legB':receipt['results'][0]['proof'],
  'raw_hash_semantics':'Actual subprocess byte streams written with write_bytes; no newline normalization',
  'old10mutation_credit':'Retained old414 source epoch only; not rerun or relabeled for source269d',
 },
 'independent_peer':{'status':'CLEAR foundation only','path':'peer-review-01a16039-final.json'},
 'next_source_dependency_order':[
  {
   'slice':'Own Secret/Masker foundations before fd intake, still cache only until root claims',
   'proposed_new_sources':['src/trader_safebox/vault/errors.py',
      'src/trader_safebox/vault/secret_scan.py','src/trader_safebox/vault/secret.py',
      'src/trader_safebox/vault/scrub.py'],
   'existing_sources_to_reuse':['src/trader/admin/vault/errors.py',
      'src/trader/config/secret_scan.py','src/trader/admin/vault/secret.py',
      'src/trader/admin/vault/scrub.py'],
   'rules':'SI3 requires its own secret-scan copy/clock seam and no trader* imports. Preserve existing Secret/Masker behavior; re-own local imports, no direct import of trader.config or trader.admin.vault. No clock is needed by these pure foundations.',
   'must_preserve':['Secret views/reveal/wipe/context behavior and no-copy/no-pickle/redacted text.',
      'Masker raw text/base64/base64url with and without padding/hex upper+lower/percent/repr renderings; whole private-PEM marker refusal.',
      'Existing MIN_MASKED_BYTES8 and its short-value rationale; no new threshold.',
      'Masker retains immutable secret rendering copies by design; do not claim complete zeroization or arbitrary transformation coverage.'],
   'candidate_tests':['tests/safebox/vault/test_secret.py','tests/safebox/vault/test_scrub.py',
      'tests/safebox/vault/test_no_secret_leak.py'],
   'reuse_tests':['tests/unit/vault/test_secret.py','tests/unit/vault/test_scrub.py',
      'tests/unit/vault/test_masker_floor.py','tests/unit/vault/support.py'],
   'test_boundary':'Existing command-level no-secret-leak tests import trader/admin configuration and ManualClock; reuse their independent rendering/leaked-fragment oracles selectively, never import these old helpers from safe-box runtime.',
  },
  {
   'slice':'Documented KeyIntake/FIFO fd intake and VaultKey.register_with masker',
   'existing_candidate_to_extend':'src/trader_safebox/vault/vaultkey.py',
   'documented_API':'KeyIntake frozen dataclass(current,next,problems); read_key_intake(fd)->KeyIntake; VaultKey.register_with(masker). No additional public API is needed.',
   'documented_payload':'ASCII current=<tvk1 or empty> newline next=<tvk1 or empty> newline; at most1KiB; fstat FIFO only; close fd after every path; EBADF maps KEY_MISSING; bad content does not escape as an exception.',
   'needed_closed_dependencies':['VaultKey.parse and its safe reasons, already source269d.',
      'Own Secret/Masker and safe missing/malformed issue records; no raw payload or foreign exception text in problems.',
      'os/stat for FIFO validation and read/close; stdlib allowlist already includes both. No env reads, no regular-file fallback, no sockets.',
      'Register tvk1 and raw key renderings before output. Keep render_text call-site restriction reserved for local new-key: reuse internal serialization logic for registration rather than widening outbound explicit export callers.'],
   'meaningful_tests':['Real pipe accepted; regular file/terminal refused; EBADF KEY_MISSING; fstat after ownership closure gets EBADF.',
      'One valid current/next pair, missing values, malformed key forms, non-ASCII, oversized payload and incomplete/duplicate/unknown framing refuse without partial key authority or raw text leaks.',
      'Closures on read/parse/refusal paths; caller-owned original memoryviews remain usable; any accepted key not retained by returned intake is wiped.',
      'Synthetic tvk1/raw/base64/base64url/hex forms suppressed from errors/stdout/stderr/debug logs/owned traceback locals, using existing10character-fragment oracle.'],
   'unresolved_contract_to_review_before_io':'The design fixes FIFO/1KiB/close/EBADF and two-line payload but does not state a new read timeout or the precise duplicate/unknown framing problem enum. Resolve with existing supervisor boot bounds and closed bad-content semantics before implementation; this review invents no numeric deadline or alternate input channel.',
  },
 ],
 'integration_conflicts_and_boundaries':[
  'Frozen test_ar_sb_02_keeps_every_trader_package_off_the_safe_box explicitly asserts no ignore_imports (TMP-SB-L6 does not exist yet), while SI3/C29 mandates a temporary shim. Do not insert runtime shim or weaken this INVARIANT as a routine foundation edit; root must reconcile the planned transition with frozen policy separately.',
  'Original LX fileformat investigator proposed pydantic; frozen closed graph allows only stdlib plus cryptography/websockets. Future format work must preserve the closed graph.',
  'Original process_guard uses ctypes and existing console uses ctypes/getpass; frozen safe-box stdlib allowlist omits ctypes and getpass. They cannot be copied wholesale into vault runtime. Image/supervisor/root-wrapper roles require separate review.',
  'No legacy WindowsVault deletion, core import grant, MANIFEST update, ledger change, actual fd/supervisor entry migration or deployment is included in this read-only packet.',
 ],
 'mail_dependency_chain':[
  'SMTP password must have working own Secret/Masker + encrypted file vault storage and protected identity, not merely tvk1 parsing.',
  'SI7 owns mail/{smtp,templates,sanitize,queue,identity,budget}.py and closed templates. FN12 old trader/notify/smtp.py location is superseded by safe-box sender.',
  'Closed templates/budget/sanitizer can be prepared independently in cache. Sender/durable queue/real configured identity/password and outside-router healthcheck still require their runtime dependencies and focused proofs.',
  'External heartbeat URL is a protected local entry; user creates account/enters URL locally in existing setup. No account creation, URL/credential request or outbound mail is needed for code preparation.',
 ],
 'input_pins':{name:hashlib.sha256((repo/name).read_bytes()).hexdigest() for name in inputs},
 'evidence_raw_byte_pins':{name:hashlib.sha256((here/name).read_bytes()).hexdigest() for name in raw_paths},
}
output=here/'arm64-next-slice-review-01a16039.json'
with output.open('x',encoding='utf-8',newline='\n') as stream:
    json.dump(report,stream,indent=2,ensure_ascii=False)
    stream.write('\n')
print(json.dumps({'path':str(output),'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),
 'arm64_receipt_sha256':hashlib.sha256(arm.read_bytes()).hexdigest()}))
