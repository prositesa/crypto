"""Authorize bounded fake-only top-down composition using existing brain contracts."""
import hashlib
import json
from pathlib import Path

here=Path(__file__).resolve().parent
p=here/'provider-dispatch-next-scope-01a16039.json'
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
assert sha(p)=='1ff8f010c1ad80cbec51013f1588aa08b51a009fa4bc9b40df8be99a5d50beb2'
out=here/'provider-dispatch-root-scope-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({
 'status':'ROOT_APPROVED_CACHE_ONLY_FAKE_TRANSPORT_COMPOSITION',
 'proposal_sha256':sha(p),
 'authority':'Latest user requests same-project work in parallel from top down and bottom up, in existing provider integration tasks B1/B6/B7/B13-B15. Root inspected actual B1 request/result/status validators and existing RoleRouting/SeatState. Implementation choices, no new user product policy.',
 'allow':'Exactly proposal observe/role_chain/dispatch_role_once APIs in provider-dispatch-v1 candidate plus focused test; immutable minimal source closure copied from current original main, existing ProviderId/RoleRouting/SeatState/B1 DTOs reused byte exact. Fake adapters only in tests; no second catalog/book or installed-toREADY promotion.',
 'clarifications':[
  'Require exact native RoleRouting/Role/ProviderId and native SeatState with exactbool ready and actual VendorPlan orNone before delegation. A truthy string/model_construct/public observation cannot silently supply READY. Readiness remains hypothetical trusted-owner input; actual current demo allfalse, DeepSeekfailed.',
  'Snapshot selected provider/request/binding and detached strict revalidated request before invoking fake transport. Do not reread caller maps/models after external call. Revalidate result, require provider/request/account/model identities and existing B1 full invariants.',
  'Explicit now uses existing UtcNs unsigned/domain rule, not an invented width. Require now<request.deadline before call; result times must satisfy now<=started<=received<=deadline. This is declared fake transport chronology against supplied reference, not attestation of real source/host time or clock-step safety.',
  'Use existing routing chain firstseat once only. No ABSTAIN retry/fallback, no skipping missingfirstbinding/request. Emptychain returnsNone with0calls. Closed fixed cache-private refusal outside foreign handlers after input/snapshot/callback/result refs cleanup.',
  'A B1 OK output_json remains transport data only. No evidence-pack fabrication, decision-validity, quorum/READY/ENTRY/order or production-adapter completion claim. Preserve unsupported actual SPECS and source config locks.'
 ],
 'verification':'Only new focused fake tests/statics3 A/Bx64+ARM, immutable pinned package closure/no rootrepo/account/network mounts. Meaningful current-statusfalse, all8hypotheticalIDs/role/deadline/identity/mutation/ownlocals tests, fresh causal controls. Do not rerun existing unchanged B1-B5 suites. Root independently reviews final exact source/tests/raw before acceptance.',
 'forbid':'Actual source/docs/answers/memory/git/contracts/grants/MANIFEST/router changes; vendorbinary/realmodel/account/statuscheck/network/credentials/spend or enabled DeepSeekprepaid. Wholeguard969/SAME2 freeze remains active. No new stage numbers or erased already-planned B13/B14/B15.'
},indent=2)+'\n')
print(json.dumps({'scope':str(out),'sha256':sha(out)}))
