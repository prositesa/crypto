"""Authorize reviewed cache candidate only while actual guard whole source stays frozen."""
import hashlib
import json
from pathlib import Path

here=Path(__file__).resolve().parent
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
design=here/'native-quality-native-winner-design-worker-01a16039-v2.json'
peer=here/'native-quality-v2-independent-design-peer-01a16039-v1.json'
closure=here/'native-quality-v2-design-closure-worker-01a16039.json'
assert sha(design)=='ba1825af3bc935b51813deb51294727a0fe19b8469366530d17031ec0f39c65c'
assert sha(peer)=='2a990a201f4f1cf0cbba41deadf42d4764a27e8a213c81fcc3f62d2532dfb43c'
assert sha(closure)=='e17013d9170d999570540072b9a25f1d84fa249a7bf5c23a0706948513d000a7'
out=here/'native-quality-root-cache-scope-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({
 'status':'ROOT_APPROVED_NATIVE_QUALITY_CACHE_CANDIDATE_ONLY',
 'authority':'User same-project parallel topdown+bottomup continuation; root read full substantive designv2 and original _OwnedMarket/_publish/_QualityPassWriter/nativebridge/LegacyQualityTime sources; independentfinalpeer2a990a20 closes declared design. This is not an actual source claim/adoption or new product decision.',
 'design_sha256':sha(design),'peer_sha256':sha(peer),'closure_sha256':sha(closure),
 'allowed_modified_source':['src/trader/risk/market_source.py','src/trader/admin/ctl/market_source.py','src/trader/marketdata/publisher.py','src/trader_domain/quality_publication.py','src/trader_domain/market_source.py'],
 'allowed_new_tests':['tests/unit/ctl/test_native_quality_producer.py','tests/unit/marketdata/test_native_quality_inputs.py'],
 'scope':'Fresh native-quality-producer-v1 cache candidate over exact current published2c60 source bytes. Same original working directory/main; candidate evidence snapshots are not a checkout/branch/worktree or active project/memory. No actual source/docs/answers/SAME2/grants/contracts/ledger/MANIFEST/router/Git changes while whole guard969/970 frozen.',
 'binding_conditions':[
  'Exact all six choices in ba1825. Genuine noarg fixedbridge method and original new publisher callsite. Original owner/current invocation/transient candidate/history predecessor identity checked before structural copy or foreignprotocol. Distinct QUALITY/NATIVE_PASS may repair only its matching scope, never legacyPASS/wildcard or stale-root siblings.',
  'Native immutable publication+accepted history installed inside one prebuilt _OwnedMarket child via existing full expected_root CAS. No _Root/memory_store/state/session/MQalgorithm changes or second accepted-history location. Initial history only genuine bind, never None/ENDED reseed. Reset/forgetclose nativecontinuation preservinghistoricalwinner; lifecycle repair/routing unsupported explicitly.',
  'Complete finite original raw capture BEFORE held original SystemClock M0/U/M1; no live time-projected stats/hidden clock/proof/reset/resume mutation callbacks in frozen evaluation. Exact actualbounds, no new truncation/threshold/limit. Selectedbranch+usable set/count/fullbracket evidence. T observation is not UTC(M1); unadopted required UTC predicate returns unavailable before CAS.',
  'No proof scheduling in firstslice. No mutablelegacyhysteresis/Storelegacy/events/counters writes. Preserve legacy run_pass/reset/forget/helper definitions and all original old testassertions/fields/graphs/None/splitfloor. Original sourceoperation lifecycle methods remain exact; any unavoidable declared insertion must be disclosed/proved before expanding scope.',
  'Cleanup failure AFTER root store preserves actualwinner/history, no rollback/unpublished/retry claim. Pre-CASstale/failure never advances accepted history. Cleanup of this transient slot cannot erase a later nested slot. Preallocate outward result and all candidatework offlock; no callback/copy/clock/model work under publicationlock.'
 ],
 'verification':'Require genuine nonempty original-producer positive and secondwinner/history, adverse fullroot clock/financial A-B-A/control/donation/callback ordering/UTCunavailable/pre+postCASfailures/legacycompatibility, then focused meaningfulLinux newtests/statics and affected existing tests only when justified by newsourcechanges. Preserve every RED/nonclear epoch; no old guard211/whole24109 reruns. Independent candidate peer+rootreview before any adoption. Whole guard gate terminal audit takes precedence over sharedfiles.',
 'stop_for_concrete_blocker':'Any needed additional source/helper owner, unsafe unbounded raw operand, missing native constructor/callback/callsite contract or incompatible UTC requirement is reported with exact code/evidence before scope expansion. Do not manufacture success by weakening quality/source/clock/financial invariants.',
 'not_acceptance':'No current ENTRY/native69/effective18P/evaluate-recheck/routing/legacyrepair/phaseR11/quality-runtime completion or actual candidate authority inferred from this grant.'
},indent=2)+'\n')
print(json.dumps({'scope':str(out),'sha256':sha(out)}))
