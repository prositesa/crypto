from pathlib import Path
import ast
import copy
import datetime
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');Q=Path(__file__).parent
W=ROOT/'.claude/worktrees/p5-native-paper-funding'
HEAD='54905bfebeb7a1216537972778cd200b9441d9b2';BASE='a00ef191996a5a9616ebb46462e03cf6e08be80a';PRIOR='9c5825d9e0aba6dd321d7d5f84394cdcca767950'
def git(*args):return subprocess.run(['git',*args],cwd=W,check=True,capture_output=True).stdout
def sha(raw):return hashlib.sha256(raw).hexdigest()
def dump(node):return ast.dump(node,include_attributes=False)
def save(name,value):(Q/name).write_text(json.dumps(value,indent=2),encoding='utf-8')
def functions(raw):
    result={}
    def walk(nodes,prefix=''):
        for node in nodes:
            if isinstance(node,ast.ClassDef):walk(node.body,prefix+node.name+'.')
            elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):result[prefix+node.name]=node
    walk(ast.parse(raw.decode('utf-8')).body);return result
lease=json.loads((Q/'ROOT_INTEGRATED_REVIEW_LEASE_E11.json').read_text(encoding='utf-8'))
assert lease['head']==HEAD and lease['base']==BASE
manifest={p:sha(git('show',HEAD+':'+p)) for p in lease['files']}
prefixes={}
for path in ['src/trader/adapters/base/transport/httpx2_transport.py','src/trader/adapters/binance/client.py','src/trader/admin/ctl/clock_service.py','src/trader/admin/ctl/market_source.py']:
    left=ast.parse(git('show',BASE+':'+path).decode('utf-8'));right=ast.parse(git('show',HEAD+':'+path).decode('utf-8'))
    assert dump(ast.Module(body=right.body[:len(left.body)],type_ignores=right.type_ignores))==dump(left)
    assert len(right.body)==len(left.body)+1
    prefixes[path]={'old_nodes':len(left.body),'whole_original_AST_prefix':'EXACT','new_EOF_nodes':1}
named={}
for path in ['src/trader/adapters/binance/market_client.py','src/trader/adapters/binance/market_endpoints.py','src/trader/adapters/binance/parse_market_rest.py']:
    left,right=functions(git('show',BASE+':'+path)),functions(git('show',HEAD+':'+path))
    assert all(k in right and dump(n)==dump(right[k]) for k,n in left.items())
    named[path]={'old_function_count':len(left),'all_exact':True,'new':sorted(right.keys()-left.keys())}
superpath='src/trader/marketdata/supervisor.py'
left,right=functions(git('show',BASE+':'+superpath)),functions(git('show',HEAD+':'+superpath))
changed=[k for k,n in left.items() if dump(n)!=dump(right[k])];assert changed==['_LinkRunner._read']
restored=copy.deepcopy(right['_LinkRunner._read']);loop=next(n for n in restored.body if isinstance(n,ast.While))
assert len(loop.body)==5
first,assignment,second=loop.body[1:4];assert isinstance(first,ast.Try) and isinstance(assignment,ast.Assign) and isinstance(second,ast.Try)
assert isinstance(assignment.targets[0],ast.Name) and assignment.targets[0].id=='source_operation'
second.body=first.body+second.body;loop.body=[loop.body[0],assignment,second,*loop.body[4:]]
assert dump(restored)==dump(left['_LinkRunner._read'])
fundpath='src/trader/sys/service/paper_funding.py'
oldfund,newfund=functions(git('show',PRIOR+':'+fundpath)),functions(git('show',HEAD+':'+fundpath))
assert [k for k,n in oldfund.items() if dump(n)!=dump(newfund[k])]==['_methods']
method=copy.deepcopy(newfund['_methods']);forloop=next(n for n in method.body if isinstance(n,ast.For));assert isinstance(forloop.body[0],ast.If) and isinstance(forloop.body[1],ast.Assign)
forloop.body[0],forloop.body[1]=forloop.body[1],forloop.body[0];assert dump(method)==dump(oldfund['_methods'])
pins={}
for path in ['tests/architecture/rules/exec_static.py','tests/architecture/test_exec_static.py']:
    old=git('show',BASE+':'+path);new=git('show',HEAD+':'+path)
    oldhash=b'3a1c2a121ea0f427fffd9f8f969cea44d3828b2222a0e48b094b227e110ff32f';newhash=b'c70bd544547acff0b2e8ede26a485d15da1b2b725cfcce601f72331b327df147'
    assert new.count(newhash)==1 and new.replace(newhash,oldhash)==old
    pins[path]={'only_exact_hash_literal':'c70bd544547acff0b2e8ede26a485d15da1b2b725cfcce601f72331b327df147','whole_file_inverse':'BYTEEXACT'}
rawreader=git('show',HEAD+':src/trader/adapters/binance/client.py')
assert sha(dump(ast.parse(rawreader.decode('utf-8'))).encode('utf-8'))=='c70bd544547acff0b2e8ede26a485d15da1b2b725cfcce601f72331b327df147'
allproduct=git('diff','--name-only','e01d365bfbdb4e93349c4503bd97460a18eb25dc',HEAD,'--','src').decode().splitlines();assert allproduct==[]
evidence={}
for label in ['ROOT-FUNDING44-E01-ARM','ROOT-FUNDING23-A48-ARM','ROOT-FUNDING-ARCH-H1H5-549-ARM']:
    p=ROOT/'.cache/integration/receipts'/(label+'.json');raw=p.read_bytes();value=json.loads(raw)
    assert value['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and value['exit']==1
    evidence[label]={'sha256':sha(raw),'source':value['before']['head'],'exit':value['exit'],'identity':value['identity'],'result_lines':value['result_lines']}
compat={'head':HEAD,'base':BASE,'prior_review_source':PRIOR,'listed19_path_sha256':manifest,'original_EOF_prefixes':prefixes,'original_named_nodes':named,'supervisor':{'only_original_changed':'_LinkRunner._read','all_other_old_count':len(left)-1,'inverse':'WHOLE original _read ASTexact after moving originalbegin back and merging originalingest+complete try bodies; new failure-only begin/abort/end branch removed'},'descriptor_fix':'Whole_methods ASTexact prior9c after moving ONLY classslot check after getattr again; current slot BEFOREbinding qualifies prior OPEN1 source remedy','ASTpins':pins,'entire_product_bytes_exact_E01':True,'native_receipts':evidence,'no_execution':'git/AST/JSON reads only, no targetimports/native/testexecution'}
save('E11_SOURCE_COMPATIBILITY_549.json',compat)
priorpath=ROOT/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-fresh-startup-preflight-v1/funding-native-facts-v1/RECON_INTEGRATED_FUNDING_SOURCE_REVIEW.json'
prior=json.loads(priorpath.read_text(encoding='utf-8'));assert prior['head']==PRIOR
review={
 'verdict':'OPEN1_SOURCE_ONLY_CANDIDATE_NATIVE_CAUSE_UNRUN',
 'head':HEAD,'base':BASE,'reviewer':'E11/e11_takeover/win-naji','utc':datetime.datetime.now(datetime.UTC).isoformat(),
 'lease_sha256':sha((Q/'ROOT_INTEGRATED_REVIEW_LEASE_E11.json').read_bytes()),'claim_sha256':sha((Q/'E11_REVIEW_CLAIM.json').read_bytes()),
 'source_compatibility_sha256':sha((Q/'E11_SOURCE_COMPATIBILITY_549.json').read_bytes()),
 'scope':'ONE integrated complete publicUSD-M history/quota/closedFunding producer plus measuredSource connection repair, exact19leased source/test/pin/docs files. Read all added meaningful product/test bodies and original callers; no155 Protocol/capsule credit.',
 'prior_review_reused':{'path':str(priorpath),'sha256':sha(priorpath.read_bytes()),'source':PRIOR,'disposition':'Prior9c original descriptor-order OPEN1 SOURCE-CLOSED by precise classslot-before-getattr inverse and actual2originalproperty/getter0 controls in retained23native scope; no whole review repetition or current native forgery.'},
 'qualified_source':[
  'USD-M DTOs preserve segment/symbol/native scalar/time/Decimal bytes/duplicate arrival ordering/opaque ratetype. Wholepage count/window/instrument mismatch refuses; observedbody samples/hash are DATA only.',
  'Original unsigned ReadClient/HTTPX2 header/status/ban/body/response cap flow unchanged; endpoint conservative weight1 explicitly engineering ratherthan APIweight claim. Extra500/300s quota binds exact actual shared WeightBudget+Clock, samplesinsideadmissionlock, bounded deque and no refunds/retry.',
  'Definingmodule original method references frozen at EOF; actualNativeFunding completed weak identity origin, once-lifetime tombstone and expectedSource/key census remain; copied owner/cut/shell refuse. _methods now rejects changed classdescriptor before bound retrieval.',
  'Actual STREAM mark publication, exact selected nativeinstrument/currentRawHub record+mark+reception, current LIVEconnection/generation/private fences and original correctedClock bracket precede pair. No RESTlast asprediction/default8h/missing0; latest two strictascending Regular-or-original-legacy-absent history rows must match sameobservedperiod and futureboundary.',
  'Capture issuesone original ownedClock cut/allkeys; validate originalcut identity/exactJSON representation/clock snapshot and rechecks current pair+original cut age/boundary without restamping raw reception or rewriting cut. Unrelated top updates admitted while selected pair remains valid.',
  'Refresh actualoriginal HTTP observation records actualbody/page samples, expectedTask/onekey/loop/period/deadline before install, restores previoushistory on rejection; close/cancel cannotinstall a latebody after origin revocation. Actual hostile lifecycle evidence remains separately bounded/open.',
  'Measured supervisor change starts distinct connection terminal AFTER synchronous genuine ingest/watch child; original read/decoder/watch/reply/ledger/reconnect loops AST retained. Failure path closes/ends sameconnection, unrelated financial CAS still refuses ratherthan rebasing/copying/retrying.',
  'PairedReadClient AST-pin source c70 independently recomputed; bothscanner declarations change literal only with complete byteinverse and oldReadClient sourceprefix exact. No signer/grant exception or oldmonetary/COIN-M algorithm change.'
 ],
 'finding':{
  'id':'RF162-SOURCE-FIELD-ORDER-02','status':'OPEN_SOURCE_ONLY_ACTUAL4_CAUSAL_UNRUN','severity':'P1 closed-original callback boundary; no financial effect bypass claimed',
  'file':fundpath,'anchors':['NativePaperFunding.__init__: bundle,hub=source._bundle,_HUB(source) before rootcontext','_check: source._bundle and _HUB before origin.current','Source._hub_required: direct self._hub lookup','_nq_root_context: fixed storage descriptors/raw anchors, notfull Source fieldproperty namespace'],
  'cause':'An added class property Source._bundle or _hub can execute a donated getter on a genuine original Source before original funding source checks. Returning exactcaptured original value can preserve raw anchored graph; later refusal is NOT guaranteed. Existing _methods fix covers actual methodslots, not these earlier field lookups.',
  'native_measurement':'Rootapproved exact2targets x2phases actualunstarted original owner control; nativeUNRUN. Actualconstructor success or actualrefusal must be recorded, not predicted or counted as source-census success.',
  'control':'E11_SOURCE_FIELD_CONTROL_DRAFT.py / E11_SOURCE_FIELD_NATIVE4_READY.json; primary donor0 + exact ORIGINAL_SOURCE_CHANGED, originalCLOCKunavailable onlyrestorationbaseline; classproperty restored before actualcandidate/HTTP/fixturecleanup.',
  'fix':'Rootauthor owns original nativecause then narrow source-census-before-descriptor/field lookup remedy under existingRule59; no edit or guessed guard by reviewer.',
 },
 'native_evidence':'Actual44distinctnew nativeARM = firstE0121PASS (wire1+connection4+domain16) +A48remaining23 (adapter9+otherowner14), oldshared-budget badoracle and earlierallfailures retained. Source6files GREEN beforearchitecture failure, not freshwhole gate; actual product549 byteexactE01, only2AST literals later. Receipts/sourcequalification are component scope only.',
 'actual_current_gate':'Current549 defaultPG171 STATIC GREEN/CLEAN; nativeARCH549 originalpin firstpasses but later current_execution_controls testRED, ownedUID; H1-H5 stillUNRUN because -x. No whole/currentunion or phaseGREEN inferred.',
 'limits':'Healthy publicHTTPX2/WS/SystemClock pair is now bounded actualPASS, not nativePAPER155 clock/financialRoot/GR1/ENTRY/defaultfactory/deploy/whole5/6. Actual period/special/changedselected/boundary/stale/foreign-clock/lateclose-cancel hostile scenarios require declared current coverage; unexecuted/unauthored scope not upgraded by44. No publiccredential or privateExchange/LIVE authority added.',
 'preparation':'Ignored4case draft initialRuff rejected print; diagnostic moved to fixed-field assertionmessage without noqa/rule change, payload/primaryoracles retained. Native notrun. Constructor classnamespace-later-refusal hypothesis corrected after originalRootcontextsource read; no false cause claimed.',
 'no_mutation':'No tracked/source/HF/AGENTS/main/sourceHEAD edit or targetimport/native/resource/inboxACK. Review+ignoredcontrol only.',
}
save('INDEPENDENT_FUNDING_549_REVIEW_E11.json',review)
print(json.dumps({'verdict':review['verdict'],'review_sha256':sha((Q/'INDEPENDENT_FUNDING_549_REVIEW_E11.json').read_bytes()),'compatibility_sha256':review['source_compatibility_sha256'],'control_sha256':sha((Q/'E11_SOURCE_FIELD_CONTROL_DRAFT.py').read_bytes()),'prior_descriptor_source_closed':True},indent=2))
