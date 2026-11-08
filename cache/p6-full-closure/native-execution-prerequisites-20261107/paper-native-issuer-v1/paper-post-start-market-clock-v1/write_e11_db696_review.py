from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-clock')
Q=Path(__file__).parent
HEAD='db696d7df09c31ef10d0d06dbaa36b1bb5169d9c';BASE='a5e74db7b2002c55ec6dcc3fe19dcc03123b48d8'
def git(*args):return subprocess.run(['git',*args],cwd=W,check=True,capture_output=True).stdout
def sha(raw):return hashlib.sha256(raw).hexdigest()
def save(name,value):(Q/name).write_text(json.dumps(value,indent=2),encoding='utf-8')
def functions(raw):
    result={}
    def walk(nodes,prefix=''):
        for node in nodes:
            if isinstance(node,ast.ClassDef):walk(node.body,prefix+node.name+'.')
            elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):result[prefix+node.name]=ast.dump(node,include_attributes=False)
    walk(ast.parse(raw.decode('utf-8')).body);return result
expected={
 'src/trader/sys/service/paper_clock.py':{'NativePaperClockBundle.__init__','NativePaperClockBundle.require_current_metadata','NativePaperClockBundle._check_runtime_methods'},
 'src/trader/admin/ctl/market_source.py':{'BinanceMarketSource.__init__','build_binance_market_source','_native_graph','_native_bundle_values','_nq_root_context'},
 'src/trader/sys/service/paper_funding.py':{'NativePaperFunding.__init__','_check'},
 'src/trader/admin/ctl/market_real_wiring.py':set(),
}
manifest={};inverses={}
for i,(path,allowed) in enumerate(expected.items()):
    old=git('show',BASE+':'+path);new=git('show',HEAD+':'+path)
    left,right=functions(old),functions(new)
    changed={k for k in left.keys()&right.keys() if left[k]!=right[k]}
    assert changed==allowed and not (left.keys()-right.keys())
    inverses[path]={'old_function_count':len(left),'exact_old_function_count':len(left)-len(changed),'only_changed_original':sorted(changed),'new_nodes':sorted(right.keys()-left.keys())}
    artifact=f'E11_DB696_SOURCE{i}.py';(Q/artifact).write_bytes(new);manifest[path]={'sha256':sha(new),'snapshot':artifact}
for i,path in enumerate(['src/trader/admin/ctl/paper_clock_binding.py','tests/unit/service/test_native_paper_market_clock.py'],start=4):
    raw=git('show',HEAD+':'+path);artifact=f'E11_DB696_SOURCE{i}.py';(Q/artifact).write_bytes(raw);manifest[path]={'sha256':sha(raw),'snapshot':artifact}
oldtest='tests/unit/service/test_paper_clock.py';assert git('show',BASE+':'+oldtest)==git('show',HEAD+':'+oldtest)
save('E11_DB696_SOURCE_INVERSE.json',{'head':HEAD,'base':BASE,'manifest':manifest,'independent_inverses':inverses,'old_clock16_test_bytes_exact':True,'no_execution':'All gitblob/AST/source reads; no targetimport/native/productmethods invoked'})
gcproposal={
 'status':'EXACT_NATIVE_CAUSAL_PREPARATION_PROPOSAL_UNRUN_NO_SOURCE_EDIT',
 'source':HEAD,'finding':'PAPER-CLOCK-ISSUANCE-RETENTION-01',
 'path':'_ISSUED globalWeakKeyDictionary -> strong23tuple -> _reader/_service -> _bundle -> originalkey. close/quiesce does not popmap.',
 'fixture':'Use original parts(tmp_path) + original NativePaperRuntime/_started + actual NativePaperClockBundle, same declared-financial DATA fixture. No fake Store/capsule/source. Count no new market authority.',
 'construction_scope':'A nested synchronous owner_scope creates the entire with parts context; nested async scenario starts actualRuntime, constructs genuine bundle, verifies actualmetadata+release baseline, returns ONLY weakref.ref(bundle) and weakref.ref(runtime). finally await bundle.quiesce and runtime.close with physical_reaped/release_ready checked before scope returns. asyncio.run returns, parts context/real Writer exits, THEN owner_scope returns only weakrefs.',
 'why_scope':'parts/native._client time-source, provider sync, service/reader and localruntime themselves retain bundle. Assert GC only OUTSIDE all these real locals/context/loop scopes; no closure/frame/local retaining owners. Do not inspect gc.get_referrers or traceback locals.',
 'oracle':'After successful physicalretirement, perform bounded gc.collect twice, assert bundleweak() is None and runtimeweak() is None. On original db696 expected realfailure; preserve raw nativeRED and unmodified product before remedy. No _ISSUED clearing/removing roots to make it pass.',
 'limits':'Declared transport fixture/real nativeStore custody, nothealthyHTTPX2/PAPERwire/freshGR1; GC alone is notphysicalretirement. Originalsuccessful quiesce/runtimeclose is required before GC.',
 'remedy_direction_after_measurement_only':'Bundle-owned immutable weakrefable private witness containing all23 originalrefs; global WeakKeyDictionary value weakref(witness), identity-pin actualwitness/fields via originaldescriptor; preservecompletedmembership/tombstone/activephysicalstrongcustody, no id-only check.',
}
save('E11_GC_MEASURE_PROPOSAL.json',gcproposal)
findings=[
 {'id':'PAPER-CLOCK-ISSUANCE-RETENTION-01','status':'OPEN_SOURCE_ONLY_NATIVE_GC_UNRUN','severity':'high-lifetime','file':'src/trader/sys/service/paper_clock.py','anchors':['83-88 _ISSUED WeakKeyDictionary','343-351 global strong originTuple issuance','169-171 _ExchangeReader._bundle','193-195 _ClockService._bundle','334-344 original._paper_bundle=self and _service wrapper','599-645 close/quiesce no successful-registry withdrawal'],'cause':'WeakKey values retain the key via wrappers/market closure/actualruntime graph, globallyrooting successfulclosedbundle and Runtime. Exact new registry retention edge; originalphysicalretirement alone cannot release it.','measurement':'E11_GC_MEASURE_PROPOSAL.json; Rootauthor to preserve originalactualnativeGC cause before remedy.'},
 {'id':'PAPER-CLOCK-ORIGINAL-MRO-02','status':'OPEN_SOURCE_ONLY_NATIVE_MRO_CAUSE_UNRUN','severity':'high-original-call-custody','file':'src/trader/sys/service/paper_clock.py','anchors':['648+ _CLOCK_NAMESPACES only vars(kind) snapshots','685+ _require_original_clock_class namespace-only','424-435 checks fixed Base slot/direct Retained vars then object.__getattribute__'],'cause':'Changing RetainedClockService.__bases__ to same-layout inserted subclassof actual originalBase can preserve all own/originalBase dictionaries while changing real methodresolution. An inserted property _read_time can execute before later MethodType rejection. Original MRO is not pinned.','measurement':'Rootauthor has appended actualsameclassMRO/getter0 control while originalproduct remains; exactnativeassignment/getter outcome UNRUN. No foreignmodule or arbitrary sys.modules adversary claimed.','bounded_direction':'After actualmeasurement, pin original class MRO/bases along with exact namespaces before any graph/property/boundmethod retrieval; no genericregistry/framework.'},
 {'id':'PAPER-CLOCK-PREIMPORT-ORIGINAL-03','status':'OPEN_SOURCE_ONLY_NATIVE_PREFIRSTIMPORT_CAUSE_UNRUN','severity':'high-closed-original-call','files':['src/trader/admin/ctl/paper_clock_binding.py','src/trader/admin/ctl/market_source.py','src/trader/admin/ctl/market_real_wiring.py','src/trader/sys/service/paper_funding.py'],'cause':'New public binding exports are imported by their current moduleattributes, without definingmodule frozenoriginal aliases: native_paper_market_bundle_values, native_paper_market_owned_reader, is_native_paper_market_bundle. A publicexport replacement before consumerimport becomes the consumer trusted function.','concrete_path':'Preload actualBinding; replace public native_values with counter+raise; import actualSource/Sys fresh; exactclass unconstructed NativePaperClockBundle passes original is_native(type/canonical) and Source calls donatedvalues before originalconstruction registry check. No fakeStore/platform/sysmodule or modulepoisoning required.','measurement':'Genuine Linux isolatedchild snippet prepared separately; nativeUNRUN/no productedit. Rootauthor acknowledged exact Rule59 cause and plans fixed aliases only after measurement.','bounded_direction':'Reuse definingmodule frozenoriginal export constants for exactly3 helpers and import those constants in actualconsumers. Keep zeroarg canonicalcapsule/current completed registry/lifetime and all original algorithms.'},
]
review={
 'verdict':'OPEN3_SOURCE_ONLY_INTEGRATED_SEALED_BATCH',
 'head':HEAD,'base':BASE,'reviewer':'E11/e11_takeover/win-naji','utc':datetime.datetime.now(datetime.UTC).isoformat(),
 'claim_sha256':sha((Q/'E11_REVIEW_CLAIM.json').read_bytes()),'source_inverse_sha256':sha((Q/'E11_DB696_SOURCE_INVERSE.json').read_bytes()),
 'scope':'Actual5source+wholeNewTest immutabledb696, all meaningful added code/original callees; no current authorWIP acceptance or speculative fullproducer expansion.',
 'closed_qualified_source_edges':[
  'Admin no Sys import cycle: canonical loadedservice module used as ADDRESS; completedzeroarg declaration captures exact concrete class ctor/metadata/functions+code/globals and actualmodule namespace, privateports issuance equality notshape/type-name authority. Review assumes trusted canonicalmodule execution, not arbitrary sys.modules/code replacement security.',
  'Exact actual NativePaperClock completed instance/tombstone, raw fixed descriptor+23 originalgraph identities precede normal live metadata checks; copy/unconstructed/foreign owner refusal source qualified except open lifetime/MRO/preimport edges.',
  'Direct class-property replacement guarded before binding for actual service/reader/controller/runtime and wrapper donation; original retained operation/HTTPloan/interrupt/drain/calibration/math bodies unchanged by independent AST census.',
  'Native PAPER Source _nq_root_context checks exact NativePaperRiskRepository classnamespace and same original issued bundle/repository identity before current_root; no Memory alias or copied Root/history.',
  'paper_runtime uses SAME originalHTTP/clock/budgets/Repo and existing Hub algorithms, owns hub+newstreamtransport only, stops hub before stream close, doesnotdispose borrowedHTTP/Runtime/Store.',
  'Funding still actualoriginalSource/key/selectedmark/clock/fence/cut validation; Native branch unwraps actual original OwnedExchangeTime after bundle lifetime validation, no raw DTO grant or fixedfunding/time values.',
 ],
 'findings':findings,
 'test_oracle':{'status':'SOURCE_REVIEW_FOUND_FIXED_BY_AUTHOR13c476a68_NOT_NATIVE_REPLAY','case':'test_actual_clock_owner_refuses_property_before_the_getter[bundle]','original':'Expected ORIGINAL_CLASS_CHANGED but ADMIN _CANONICAL first rejects changedrequire_current_metadata with PAPER_CLOCK_MARKET_CANONICAL_EXPORTS_REQUIRED. Getter0 and healthyrestore goal remain meaningful.','scope':'Rootreported sourcefix exactearliererror beforefirstnative; sealed db696 stillhasoldoracle; fixed-delta not approved blindly.'},
 'tests':'New10actualmetadata/Store controls and affectedold16 ALLUNRUN ondb696; meaningful actual constructors/copy/unconstructed/closed/getter0/borrowedHTTP goals inspected. No producerpositive/GC/MRO/native claims. Rootauthor current adds hostile/wire/GC/MRO controls outside frozenreview, explicit pending.',
 'known_author_delta':'Root reported Protocol-only _reader OwnedExchangeTime/_window RestRttWindow annotation correction after actual statictypingRED2, financialSource unchanged; currentdelta needs precise boundedqualification, not whole re-review.',
 'whole_acceptance':'HealthyoriginalPAPER HTTPX2/WS wire+continuousclockrefresh/freshGR1/defaultcomposition/ENTRY/current native/architecture/H1-H5/fullgates/verifiedmerge/deploy/full5/6 remainOPEN. Own149 actual22+profile31 and prepared201/edge9b3 are separate scopes.',
 'no_mutation':'No tracked/HF/AGENTS/author source edit, no targetimports/native/resources/inboxACK; ignored reviewevidence only.',
}
save('INDEPENDENT_DB696_REVIEW_E11.json',review)
print(json.dumps({'verdict':review['verdict'],'review':str(Q/'INDEPENDENT_DB696_REVIEW_E11.json'),'sha256':sha((Q/'INDEPENDENT_DB696_REVIEW_E11.json').read_bytes()),'source_inverse_sha256':review['source_inverse_sha256'],'gc_proposal_sha256':sha((Q/'E11_GC_MEASURE_PROPOSAL.json').read_bytes()),'old_function_counts':inverses},indent=2))
