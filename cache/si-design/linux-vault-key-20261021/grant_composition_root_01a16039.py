"""Record bounded cache composition implementation scope, not actual adoption."""
import hashlib
import json
from pathlib import Path

here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
proposal=here/'composition-next-scope-01a16039.json'
assert sha(proposal)=='13703ac398276c7502c85a3e30439e5fc7865de6111f7ea765e2d1f9f89936d4'
review=here/'index-codec-v1/root-review-01a16039.json'
assert sha(review)=='9e8699f05b7f4c0968a31cb9d19f755bb43f1e5bb380659a763315407a2ec720'
p=json.loads(proposal.read_text())
root=here.parents[2]
for name,record in p['evidence_pins'].items():
    f=root/name
    assert sha(f)==record['sha256'] and f.stat().st_size==record['bytes'],name
out=here/'composition-root-scope-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({
 'status':'ROOT_APPROVED_CACHE_ONLY_COMPOSITION_IMPLEMENTATION_DEFAULTS',
 'proposal_sha256':sha(proposal),'codec_root_review_sha256':sha(review),
 'authority':'Continuation of current claimed Linux security cache work under root supervision; implementation choices, not new user answers. All actual tracked files and SAME2 remain frozen during actual211. No parallel task lane or memory.',
 'allow':'Fresh composition-v1 cache snapshot preserving all final codec base34 bytes; add only src/trader_safebox/vault/composition.py and tests/safebox/vault/test_composition.py. Four wrappers exactly as reviewed proposal names/signatures. No change to accepted foundations. Root reviewed complete proposal1370 and exact prerequisite source/tests.',
 'reason_table':{
  'open_index_file':'Call unchanged open_payload first once, preserving parser length/format then native candidate/key/auth precedence. Preserve only fixed FileCorruptError/FormatUnsupportedError/KeyMissingError/KeyWrongError/VaultUnavailableError from this stage. After authentication call decode_index exactly once; only its fixed InvalidNameError/FileCorruptError/VaultUnavailableError allowed. No other key/format classification from decoder. New unknown ordinary failures become fixed composition unavailable outside handlers.',
  'seal_index_file':'Native explicit context/key/generation/time/model validation and canonical byte-size preflight before nonce. Invalid explicit namespace fixed InvalidNameError; valid namespace mismatch or invalid programmatic graph fixedUnavailable. encode exactly once and seal_payload once with held immutable snapshot/nativekeyrefs. Preserve only known expected InvalidNameError/VaultUnavailableError for their legitimate stage; unknown foreign errors genericUnavailable.',
  'seal_entry_record':'Explicit native timestamp bounds and name/namespace before nonce/value seal; InvalidNameError only from configured context/user name. Preserve SecretTooLargeError/SecretWipedError only from unchanged entry value stage; expected fixed VaultUnavailableError remains. Return native metadata/cipher record; created/updated values authenticated only inside file index, not entryAAD.',
  'open_entry_record':'Validate configured namespace/keyshape; malformed stored record shape/name/time/nonce/sealed becomes FileCorruptError. Delegate unchanged open_value once. Preserve only fixed FileCorruptError/VaultUnavailableError from value open; no KEY_WRONG/header or forged unrelated failure. Caller owns returned Secret.'
 },
 'capture_and_cleanup':'Capture exact native immutable model metadata and Subkeys key_id/index_aead/entry_aead refs before external nonce. Detached internal holders only, no raw key operation. Wrapper inputs/snapshots/canonical bytes/keys/records/callback refs removed or None in finally before fresh fixed errors outside foreign handlers. No extra plaintext copy, reveal or caller Secret wipe. Do not broaden to arbitrary interpreter/private-graph mutation isolation.',
 'verification':'Fresh only new composition tests A/B x64+ARM and3statics under existing no-network/no-account/no-root mounts, no prior171/82/73 reruns. Literal independent file golden, callback mutation with ownlocals assertions, namespace/parser precedence, explicitu64 endpoints/backstep, preallocation/noncedonation control, zero entry decrypt during file open, causal mutations tied to new duties and actual final source/test pins. Preserve RED epochs and do not reuse stale evidence after changes.',
 'forbid':'Actual source/docs/memory/contracts/grants/wire/MANIFEST/git/router/account/network/mail I/O/clock/random fallback/nonce retry or uniqueness rules/file persistence/rotation/runtime adoption. No reread of caller model after nonce. Do not claim SI3 or full FileVault done.',
 'next':'Agent may implement within exact cache scope and deliver packet with raw artifacts. Root independently reviews source, tests and raw evidence before acceptance. Concrete newly found design conflicts stop only dependent implementation and are reported without invented user decisions.'
},indent=2)+'\n')
print(json.dumps({'scope':str(out),'sha256':sha(out)}))
