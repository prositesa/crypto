"""Freeze exact CACHE9 source/static evidence; no functional code imports."""
import hashlib
import json
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO')
HERE=Path(__file__).resolve().parent
SOURCE=HERE/'candidates-v4'
OUT=HERE/'source-static-packet-v4.json'
assert not OUT.exists()
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
pins=load(HERE/'candidate-v4-pins.json')
assert len(pins)==9 and all(sha(SOURCE/n)==d for n,d in pins.items())
pre=load(HERE/'preimage-pins.json')
assert len(pre)==7 and all(sha(ROOT/n)==d==sha(HERE/'preimages'/n) for n,d in pre.items())
inverse=load(HERE/'inverse-ast-v4.json')
assert len(inverse['records'])==7 and all(x['whole_module_inverse_ast_exact'] for x in inverse['records'])
assert sum(t['case_forecast_not_runtime'] for t in inverse['new_tests'])==40
statics=load(HERE/'statics-v3-v4/receipt.json')
assert len(statics)==9
for index,row in enumerate(statics):
    assert row['v4_sha256']==pins[row['path']]
    for run in row['runs']:
        assert sha(HERE/f'statics-v3-v4/{index}-{run["label"]}.stdout')==run['stdout_sha256']
        assert sha(HERE/f'statics-v3-v4/{index}-{run["label"]}.stderr')==run['stderr_sha256']
        if run['label'].startswith('v4-'):assert run['exit']==0
strict=load(HERE/'mypy-v4/receipt.json')
assert strict['exit']==0 and len(strict['pins'])==128
assert sha(HERE/'mypy-v4/stdout.txt')==strict['stdout_sha256']
assert sha(HERE/'mypy-v4/stderr.txt')==strict['stderr_sha256']
for name,row in strict['pins'].items():
    assert sha(HERE/'mypy-v4/closure'/name)==row['sha256']
    if row['actual_preimage'] is not None:assert sha(ROOT/name)==row['actual_preimage']
hyg=load(HERE/'hyg-scope-v4/receipt.json')
assert len(hyg['records'])==6 and not any(x['new_findings'] for x in hyg['records'])
for name,digest in hyg['helper_pins'].items():assert sha(ROOT/name)==digest==sha(HERE/'hyg-scope-v4/helpers'/name)
quality=Path('.cache/p4-impl/R11/resume-20261019/native-quality-producer-v1')
external={str(quality/'funding-knowledge-facts9-cache-root-grant-v1.json').replace('\\','/'):'22c6277c0326c10c2f4afa043eabb4aa6dba5cfda63d7d3954e325d7108a41ef',
          str(quality/'coin-m-funding-knowledge-capture-next-contract-worker-01a16039-v2.json').replace('\\','/'):'fbb568beee5a9f92232a2e44abc219461994df5c6622693fa2a63fc131a6a717',
          str(quality/'coin-m-funding-knowledge-contract-independent-review-r11-v1.json').replace('\\','/'):'9f8e963d0c0d9d4de1163dfbf691ca44db4ce67ebf51d171108888ba07c9ec44'}
assert all(sha(ROOT/n)==d for n,d in external.items())
evidence={p.relative_to(HERE).as_posix():sha(p) for p in sorted(HERE.rglob('*'))
          if p.is_file() and 'mypy-cache' not in p.parts and '__pycache__' not in p.parts}
receipt={
 'status':'CACHE9_SOURCE_AST_STATIC_COMPLETE_PENDING_ROOT_AND_DIFFERENT_PEER_NO_RUNTIME',
 'source':'candidates-v4','candidate_pins':pins,'preimage_pins':pre,'external_pins':external,
 'meaning':'Supplied UNQUALIFIED historical body/page knowledge facts only. Numeric order does not prove shared Clock coordinates, original native transport, currentness/UTC/freshness, source-family/rootCAS or financial authority.',
 'architecture_blocker':'KCF01 remains explicitly unresolved: late intermediate collector/caller dispatch can invoke a donor before entry/post-await checks. No admin entry/binding/native provenance claim or reverse admin import is implemented.',
 'behavior':['Original two collectors freeze bounded bytes once after original checks and reuse ONE original end-clock reading for elapsed and optional metadata.',
             'Legacy HttpResponse metadata defaults None and is omitted from default dump/JSON through exclude_if; supplied metadata is additive. Existing repr remains status/body length exactly; schema necessarily adds the optional property.',
             'One unsigned direct request/admission/send/interpret reuses original pipeline helpers; missing metadata refusal follows original status/header/budget consequences.',
             'Private shallow frozen-response snapshot precedes interpretation callbacks; a locally held immutable body is used for SHA, matching the private decoder response. No request/target/header/raw body retained in carrier or Observation.',
             'New public observed history method uses original endpoint/weight1/configured ordinary cap/native request/parser; K_page is read only after full page parse. No UTC/fallback/retry/second GET.',
             'Pure Observation validates exact Page/int/order/lowercase digest with fixed safe errors/repr; original venue/request/row/page helpers including VEN-1 remain AST exact.'],
 'preservation':{'inverse_whole_modules':7,'proof':'inverse-ast-v4.json','read_client_and_market_client_old_methods_exact':True,
                 'old_public_surface_only_one_addition':True,'transport_only_collect_and_optional_response_field_changed':True,
                 'preimages_unchanged_at_packet_build':True,'byte_line_endings':'Preimages raw retained; formatted candidates LF. AST proof does not claim raw-byte equality.'},
 'static_evidence':{'ruff_check9_and_format9':'statics-v3-v4/receipt.json','strict9_closure128':'mypy-v4/receipt.json',
                    'original_hyg_scope6':'hyg-scope-v4/receipt.json','hyg_scope_raw_existing_findings':3,'hyg_scope_new_findings':0,
                    'projection_limit':'Original seven helper files raw exact, metadata-only tests.conftest PROJECT_ROOT. No actual conftest/product/test execution; not actual architecture gate acceptance.',
                    'not_full_repo_lint_or_mypy':True},
 'test_forecast_only':{'new_cases':40,'new_module_counts':[{'path':t['path'],'cases':t['case_forecast_not_runtime'],'assertions':t['assertions']} for t in inverse['new_tests']],
                       'new_assertions':79,'collected':False,'executed':0,'PASS_credit':0},
 'preserved_red_epochs':{'v1_v2':'statics-v1-v2 raw check/format epochs preserved; v2 had five Ruff diagnostics (named digest bound plus test hygiene) and strict two test typing errors.',
                         'mypy_v2':'mypy-v2/receipt.json remains exit1; errors were Awaitable passed directly to asyncio.run and a non-exported parser access from a module. No failed functional epoch exists.',
                         'v3_v4':'Named constant, top-level test imports, typed async wrapper, direct parser import, test deadlines assertion and meaningful test additions; formatter/import normalization only into v4.'},
 'fresh_runtime_plan_NOT_RELEASED':{'first':'One bounded fresh normal CLI AMD64 B run of NEW two modules only, forecast40; immutable original source snapshot plus exact9 overlays, canonical modules/full ordinary conftest. Stop on collection/infra/functional RED and preserve raw IDs before edits.',
                                   'after_review':'If root grants and first run closes, remaining architecture/leg verification with fixed pins; target old public-surface assertion and justified affected transport/read tests separately. No acceptance donation from old history/quality evidence.',
                                   'causal_metadata_only':['Drop emitted body sample -> real loopback sample assertion fails.','Add second collector end read -> freeze/mono/response sequence oracle fails.','Remove private response snapshot -> recorded budget mutation causes decoder/hash association target to fail.','Hash canonicalized JSON instead of actual body -> raw body SHA oracle fails.','Read K_page before parse -> delayed original parser target expected107 fails.','Refuse missing metadata before interpretation -> status/header/budget effects target fails.','Use shared latest receipt across concurrent calls -> request/body/page A/B association target fails.'],
                                   'causal_execution':'No recipes, mutants or runs authorized now; individual target, exact change, expected first oracle and independent review required before any causal execution.'},
 'evidence_excluded':'Only derived mypy-cache and __pycache__ are excluded from evidence manifest. They are not source/proof acceptance. All source closures/raw reports/static helpers/preimages/candidate epochs below are retained and pinned.',
 'evidence_pins':evidence,
 'actions':'No functional product import, pytest collection/runtime, API/network, actual/source/HF/SAME2/memory/git/sync/router/model/account changes. Parent freeze remains separate.'}
OUT.write_bytes((json.dumps(receipt,indent=2)+'\n').encode())
print(json.dumps({'path':str(OUT),'sha256':sha(OUT),'evidence_pins':len(evidence),'candidate':9,
                  'new_forecast_not_run':40,'product_runtime':False}))
