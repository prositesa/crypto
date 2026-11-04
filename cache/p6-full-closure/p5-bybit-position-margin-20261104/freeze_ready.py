from pathlib import Path
import ast,difflib,hashlib,json
root=Path('C:/Users/NSDAA/CRYPTO');out=root/'.cache/p6-full-closure/p5-bybit-position-margin-20261104'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def save(name,obj):
    p=out/name;assert not p.exists();p.write_bytes((json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
pre=json.loads((out/'PREFLIGHT.json').read_text(encoding='utf-8'))
for name,pin in pre['pins'].items():assert sha((root/name).read_bytes())==pin and sha((out/'originals'/name).read_bytes())==pin,name
first=json.loads((out/'ruff-first.json').read_text(encoding='utf-8'));fixed=json.loads((out/'ruff-doc-fix.json').read_text(encoding='utf-8'));assert all(x['exit']==0 for x in fixed);assert all(x['exit']==0 for x in first if x['file']!='src/trader/adapters/bybit/recon_reads.py');assert json.loads((out/'mypy-first.json').read_text(encoding='utf-8'))['exit']==0
before=ast.parse((out/'before-doc-wrap-recon.py').read_text(encoding='utf-8'));after=ast.parse((out/'files/src/trader/adapters/bybit/recon_reads.py').read_text(encoding='utf-8'));before.body=before.body[1:];after.body=after.body[1:];assert ast.dump(before)==ast.dump(after)
def funcs(t,prefix=''):
    found={}
    for node in t.body:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):found[prefix+node.name]=ast.dump(node,include_attributes=False)
        elif isinstance(node,ast.ClassDef):found.update(funcs(node,prefix+node.name+'.'))
    return found
changes={'src/trader/adapters/bybit/recon_reads.py':{'BybitReconReads._position','BybitReconReads.positions'},'src/trader/adapters/bybit/user_stream.py':{'_position'},'src/trader/adapters/bybit/key_reads.py':{'account_facts'}}
proof={};files={};patch=[]
for p in sorted((out/'files').rglob('*')):
    if not p.is_file():continue
    name=p.relative_to(out/'files').as_posix();raw=p.read_bytes();old=out/'originals'/name;oldraw=old.read_bytes()if old.exists()else b''
    diff=list(difflib.unified_diff(oldraw.decode('utf-8').splitlines(keepends=True),raw.decode('utf-8').splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name));patch+=diff
    add=sum(x.startswith('+')and not x.startswith('+++')for x in diff);delete=sum(x.startswith('-')and not x.startswith('---')for x in diff);files[name]={'sha256':sha(raw),'before_sha256':sha(oldraw)if old.exists()else'ABSENT','added':add,'deleted':delete}
    if name in changes:
        orig=funcs(ast.parse(oldraw.decode('utf-8')));current=funcs(ast.parse(raw.decode('utf-8')));held=set(orig)-changes[name]
        assert all(orig[n]==current[n]for n in held),name
        proof[name]={'old_functions_AST_held':len(held),'authorized_changed':sorted(changes[name]),'new_functions':sorted(set(current)-set(orig))}
for name in ['tests/unit/adapters/bybit/test_signed_reads.py','tests/unit/adapters/bybit/test_user_stream.py']:
    assert (root/name).read_bytes()==(out/'originals'/name).read_bytes()
new='tests/unit/adapters/bybit/test_bybit_position_margin.py';tree=ast.parse((out/'files'/new).read_text(encoding='utf-8'));selectors=[];count=0
for node in tree.body:
    if not isinstance(node,ast.FunctionDef)or not node.name.startswith('test_'):continue
    cases=1
    for deco in node.decorator_list:
        if isinstance(deco,ast.Call)and isinstance(deco.func,ast.Attribute)and deco.func.attr=='parametrize':
            names=ast.literal_eval(deco.args[0]);cols=names.split(',')if isinstance(names,str)else names;assert all(x.strip()!='request'for x in cols);values=deco.args[1];assert isinstance(values,(ast.List,ast.Tuple));cases*=len(values.elts)
    selectors.append({'selector':new+'::'+node.name,'cases':cases,'phase':'REPAIR_ONLY_NEW_API'if 'reusable_actual_account_producer'in node.name else'EXISTING_API_CAUSAL'});count+=cases
assert count==24,count
save('PROOF.json',{'original_input_hashes_held':True,'functions':proof,'old_test_bytes_assertions_held':True,'final_doc_wrap_only_non_doc_AST_exact':True,'literal_selectors_no_reserved_request':selectors,'cases':count,'baseline_scope':'Only EXISTING_API_CAUSAL selectors on untouched old source; repair-only producer method must not be used as a fake missing-API baseline. Native not run.'})
p=out/'candidate.patch';assert not p.exists();p.write_bytes(''.join(patch).encode('utf-8'));total=sum(f['added']+f['deleted']for f in files.values())
ready={'status':'FIRST_GOAL_SOURCE_READY_STATIC_ONLY; B2_FULL_AND_POSITIVE_WS_STILL_OPEN','claim':'ROOT a52e27547 B2 then exact key_reads producer extension before edits; native_ej_existing/win-naji; cache only, outcomes/Claude old tests/fakes untouched','files':files,'actual_source_test_diff_before_ROOT_coordination':total,'scope':'P5a370/MVc3cc2d539ea348e4609eec26bca2d2456b88f57e715566206673696d74024619/FV62407849 unchanged amendments; actual signed REST account margin + conservative WS deprecated-field refusal only','primary_contracts':pre['official_primary_sources'],'contract_interpretation':'Current Bybit docs deprecate tradeMode/positionBalance, expose account marginMode and distinguish1 classic vs3/4/5/6 UTA. REST requires actual known UTA mode; unsupported/missing/portfolio fails closed. Initial margin is not asserted to be a complete wallet fact; WS without genuine mode/wallet uses UNKNOWN/None conservatively.','actual_producer':'key_reads.read_margin_facts uses SAME passed SignedReads.get(account/info,{},deadline_ns), original account_facts parser, honest position_indices=None. BybitKeyReads.margin_facts reuses it. recon.positions fetches each call, no cached/constructor mode or duplicate signed reader sequence.','checks':'Ruff8 effective GREEN (first doc123-char RED preserved; affected2 rerun GREEN). strictmypy4 GREEN; final pure doc-line wrap has exact non-doc AST. No native/pytest/Git/WT edits.','selectors':selectors,'proofs':{'preflight_sha256':sha((out/'PREFLIGHT.json').read_bytes()),'proof_sha256':sha((out/'PROOF.json').read_bytes()),'patch_sha256':sha((out/'candidate.patch').read_bytes())},'existing_timeout_interfaces':{'signed_reads':'src/trader/adapters/base/gate_read.py::SignedReads(reader,venue,segment,classify); get(target,params,*,deadline_ns) forwards exact mandatory caller deadline.','transport':'src/trader/adapters/base/sbox_verbs.py::SboxGateReader(opener:LinkOpener,clock:Clock,*,max_connections=READ_CONNECTIONS_MAX); read(request,*,deadline_ns) bounds semaphore/open/exchange via same Clock._remaining_s; NO default timeout budget.','stream':'src/trader/adapters/base/user_stream.py::RelayedUserStream.events is async; decode is sync. Preserve hub buffering/epoch/gaps/dedupe in positive WS follow-up. No Bybit factory/callsite found in current src/trader/sys/service; no ad hoc factory/config authored.'},'required_followup':['Positive WS MUST await genuine current same-account/SignedReads account-info producer with finite actual per-call caller deadline/Clock; factory/runtime budget provenance is a mandatory future goal, never constructor mode forever, age/report renamed as timeout or caller-fabricated favourable facts. UNKNOWN interim is not B2/fullphase closure.','Existing signed-read position test lacks account-info DATA route, and old WS position test expects legacy isolated wallet24 with no genuine current account producer. Their bytes/assertions retained; ROOT/Claude must disposition original obsolete-oracle/fixture dependencies before whole-gate acceptance, not suppress failures.','Native causal baseline/repair/affected old adapter tests/architecture/SAME independent review/gates/final whole diff including coordination/merge/release/router deploy remain OPEN. No actual key reads/network/venue writes/credentials/paid calls by child.'],'next':'ROOT validates exact source/selector pins, runs existing-API causal scope against old source then adopted bounded first goal, preserves actual failures. Claim actual positive WS producer/freshness/runtime composition with authoritative budget provenance; never close B2 at UNKNOWN interim.'}
save('SOURCE_READY.json',ready);print(json.dumps({'SOURCE_READY_sha256':sha((out/'SOURCE_READY.json').read_bytes()),'diff':total,'cases':count,'files':files},indent=2))
