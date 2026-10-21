"""Summarize bounded internal-source assessment and cache-only prototype evidence."""

import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
repo = here.parents[2]

def pin(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

candidate_paths = [
    'src/trader_safebox/vault/__init__.py',
    'src/trader_safebox/vault/vaultkey.py',
    'tests/safebox/vault/__init__.py',
    'tests/safebox/vault/test_vault_key.py',
]
candidate = {name: pin(here / 'source' / name) for name in candidate_paths}
runtime = json.loads((here / 'runs/run0002/receipt.json').read_text())
statics = json.loads((here / 'runs/run0003/receipt.json').read_text())
mutations = json.loads((here / 'mutation-run0001/receipt.json').read_text())
assert runtime['results'][1]['proof']['cases'] == 379
assert runtime['results'][2]['proof']['cases'] == 379
assert all(t['exit'] == 0 for t in statics['results'][0]['proof']['tools'])
assert mutations['exit'] == 0 and len(mutations['proof']['results']) == 10
assert mutations['runtime_evidence_reuse']['test_ast_exact']
assert mutations['runtime_evidence_reuse']['production_source_exact']
for name in candidate_paths:
    assert not (repo / name).exists(), 'tracked adoption unexpectedly happened'
inputs = [
    'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/readme-answers.md',
    '.cache/linux-design/PLAN.md', '.cache/linux-design/result.json',
    '.cache/si-design/PLAN.md', '.cache/p17-design/PLAN.md',
    '.cache/reconciliation/pending/lane-newfiles.patch',
    'src/trader/admin/vault/__main__.py', 'src/trader/admin/ctl/entry.py',
    'src/trader/admin/vault/vault.py', 'src/trader/admin/vault/secret.py',
    'src/trader_safebox/data/MANIFEST.toml',
    'tests/safebox/frozen/test_boundary.py',
    'tests/architecture/rules/contracts.py', 'src/trader_safebox/data/egress.toml',
]
evidence_paths = [
    'runs/run0001/receipt.json', 'runs/run0001/statics.stdout.txt',
    'runs/run0001/pytest-A.stdout.txt', 'runs/run0001/pytest-B.stdout.txt',
    'runs/run0002/receipt.json', 'runs/run0002/statics.stdout.txt',
    'runs/run0002/pytest-A.stdout.txt', 'runs/run0002/pytest-B.stdout.txt',
    'runs/run0003/receipt.json', 'runs/run0003/statics.stdout.txt',
    'mutation-run0001/receipt.json', 'mutation-run0001/stdout.txt',
    'mutation-run0001/stderr.txt', 'mutation-run0001/mutations.json',
]
report = {
 'format':1, 'owner':'linux_mail_review helper under SAME Codex01a16039/main claim',
 'scope':'Internal read-only assessment plus explicitly assigned CACHE ONLY key-envelope prototype',
 'repo':'C:/Users/NSDAA/CRYPTO',
 'no_tracked_edit':True, 'no_git_or_sync_write':True, 'no_router_account_secret_mail_action':True,
 'observation':'Pins identify files observed; no global source freeze is asserted by this helper.',
 'input_pins':{name:pin(repo/name) for name in inputs},
 'accepted_foundations':[
  'SI0 safe-box wire/data/closed-import/frozen MANIFEST boundary already exists; reuse HANDOFF SI0 GREEN21076 per leg and 10 mutation kills, do not rerun unchanged SI0.',
  'Current R11 native Stage A and original MV2 CoinMap integration has accepted bounded gate evidence; it does not provide a vault or notification runtime.',
  'Existing Secret, Masker, Vault Protocol and portable vault tests give behavior to preserve, but safe-box code must not import trader.admin.vault or trader.config.',
  'Notification metadata in config keys records mandatory email provenance. defaultFalse is not working delivery.',
 ],
 'current_runtime_gaps':[
  'Both real legacy composition roots still import WindowsVault: src/trader/admin/vault/__main__.py and src/trader/admin/ctl/entry.py.',
  'No current Linux encrypted file-vault backend, tvk1 fd intake, process/supervisor migration, atomic writer/rotation or key setup path.',
  'No current trader_safebox/mail implementation, durable notification delivery queue, configured mail identity/password, TLS sender, health banner or actual delivery evidence.',
  'No independent off-router outage heartbeat implementation/configuration. Market-data mark heartbeat and core heartbeat are not external outage detection.',
 ],
 'reuse':{
  'original_vault_design':'.cache/linux-design/result.json research item headed VAULT DESIGN FOR LINUX; exact checksum section4, exact64byte file header section5, API section11',
  'vault_plan':'.cache/linux-design/PLAN.md L6 plus .cache/si-design/PLAN.md SI3; latter retargets vault package/tests into safe box',
  'mv2_patch':'.cache/reconciliation/pending/lane-newfiles.patch contains instrument/coin models/config/tests, NOT vault or mail. CoinMap is already integrated in current source; do not reapply whole patch.',
  'mail_plan':'.cache/si-design/PLAN.md SI7 and section4.17 plus retargeted FN12; SMTP belongs only in safe box, not old trader/notify/smtp.py plan path',
 },
 'prototype':{
  'directory':'.cache/si-design/linux-vault-key-20261021',
  'status':'FOCUSED CACHE PROTOTYPE GREEN; NOT ADOPTED; not whole SI3/L6/email acceptance',
  'source_and_test_pins':candidate,
  'implemented':[
   'Exact documented32byte tvk1 envelope: 43 canonical unpadded base64url chars plus6 check chars; checksum first4bytes SHA256 of documented domain concatenated with key.',
   'Explicit parse/generate/text export, private32byte buffer, readonly borrowed view, safe repr/str/format, no-copy/no-pickle/no-hash, context/destructor/manual wiping.',
   'Closed prefix/length/charset/check refusals; input cleared from candidate-owned malformed parse traceback frames. No guarantee about caller-owned immutable strings or caller frames.',
   'Strict canonical unused padding bits and memoryview byte-count checks prevent alternative encodings and32element/64byte acceptance.',
  ],
  'deferred':[
   'FIFO fd intake/1KiB cap/fd lifetime, KeyIntake and masker registration; no fd behavior invented.',
   'AEAD/HKDF/file format/storage/locking/backups/rotation, old roots/shim/security grants/legacy deletion, image process hardening and all runtime activation.',
   'render_text call-site restriction to local new-key is documented but no such command exists yet. No claim of root-only command enforcement.',
   'Full authoritative combined gate, safe-box frozen boundary on actual adopted source and ARM64 evidence remain required; no component or phase acceptance.',
  ],
  'linux':{
   'image':runtime['image'], 'python':'3.14.8', 'uid_gid':'1000:1000',
   'network':'none', 'account_mounts':False, 'root_repo_mount':False,
   'runtime_run':'runs/run0002/receipt.json',
   'legA':runtime['results'][2]['proof'], 'legB':runtime['results'][1]['proof'],
   'final_statics_run':'runs/run0003/receipt.json',
   'statics':statics['results'][0]['proof']['tools'],
   'runtime_final_bytes_reuse':mutations['runtime_evidence_reuse'],
   'mutation_run':'mutation-run0001/receipt.json',
   'behavioral_mutations':[{k:v for k,v in row.items() if k not in ('stdout','stderr')}
                          for row in mutations['proof']['results']],
  },
  'preserved_original_failures':[
   'run0001: all379 tests passed each leg; statics RED for source/test style/types and direct Windows bind executable modes. Full bytes and raws retained.',
   'run0002: all379 tests passed each leg; strictmypy and format GREEN, ruff RED only intentional legacy-format noqa positions after formatting. No oracle/case change.',
   'run0003: statics only on final bytes allGREEN. Runtime reused by exact production SHA and exact complete test AST; only noqa placement changed.',
  ],
 },
 'proposed_claim_after_independent_review':{
  'same_main_checkout_only':True,
  'new_source_test_paths':candidate_paths,
  'existing_manifest':'src/trader_safebox/data/MANIFEST.toml',
  'manifest_entries':[{'path':name,'kind':'FILE','sha256':digest}
                      for name,digest in candidate.items()],
  'shared_docs_memory':'Root owns existing HANDOFF/decision/shared-memory updates and ordinary sync; helper does not edit them.',
  'excluded':'No roots/shim/ledger/lock/INVARIANT/permission changes. No R11/provider installer source overlap.',
  'next':'Peer review exact candidate/source/test and preserved receipts; publish exact4newpath+MANIFEST claim before adoption. Actual focused frozen-boundary/import tests, required ARM64, coordinated whole gate and audit follow root freeze schedule.',
 },
 'mail_next_slice':{
  'independent_cache_preparation':'Closed Arabic template schema/sanitizer/budget pure functions under future trader_safebox/mail and tests/safebox/mail, using SI7 exact rules, no SMTP socket or recipient configuration yet.',
  'delivery_requirements':'FN12 STARTTLS mandatory587/default system trust/TLS>=1.2/20s worker timeout; durable queue+bounded backoff; portal send-failure banner; dedup6h urgent repeats until clear; protected actions continue on mail failure.',
  'identity_boundary':'Sender/recipient/host/port belong to sbox mail_identity; SMTP password in encrypted vault; no address/host in mail.send data. Do not enable unconfigured legacy notify.email.enabled as a substitute.',
  'outside_router':'Existing P17 Q9 external heartbeat requires user account creation and local ping-URL entry, off until configured; implement/test code now without creating account or requesting credentials. FN33 router-side mail uses separate app password and cannot detect full router power/internet loss.',
 },
 'design_conflicts_to_preserve':[
  'Original fileformat investigator suggests pydantic; current frozen safe-box closure allows only stdlib plus cryptography/websockets. Use closed stdlib data validation in future format work, never weaken closure to import pydantic.',
  'LX process_guard proposed ctypes prctl; current frozen safe-box closure intentionally forbids ctypes. Process hardening must be resolved in the existing image/supervisor split before runtime wiring, without editing frozen INVARIANT simply to admit ctypes.',
  'SI3 nominal slot is after P4-V. Latest user parallel authorization supports independent cache foundations; source adoption/full task acceptance still needs explicit root claim, dependency integration and gates.',
 ],
 'evidence_pins':{name:pin(here/name) for name in evidence_paths},
}
output=here.parent/'linux-mail-review-01a16039.json'
with output.open('x',encoding='utf-8',newline='\n') as stream:
    json.dump(report,stream,indent=2,ensure_ascii=False)
    stream.write('\n')
print(json.dumps({'report':str(output),'sha256':pin(output),
                  'source':candidate['src/trader_safebox/vault/vaultkey.py'],
                  'test':candidate['tests/safebox/vault/test_vault_key.py']}))
