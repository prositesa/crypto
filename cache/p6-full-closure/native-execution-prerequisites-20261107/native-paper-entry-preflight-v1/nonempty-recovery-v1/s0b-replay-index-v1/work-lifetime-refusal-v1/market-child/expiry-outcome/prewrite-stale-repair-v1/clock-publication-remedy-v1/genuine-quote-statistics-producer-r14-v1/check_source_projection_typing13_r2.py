
from pathlib import Path
import ast, copy, hashlib, json, difflib
R=Path(r'C:\Users\NSDAA\CRYPTO')
D=Path('\\\\?\\'+str(R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1/genuine-quote-statistics-producer-r14-v1'))
dump=lambda n:ast.dump(n,include_attributes=False)
name=lambda n:n.name if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) else (tuple(ast.unparse(x) for x in n.targets) if isinstance(n,ast.Assign) else None)
def strip_imports(tree,original):
    old={ast.unparse(n):n for n in original.body if isinstance(n,(ast.Import,ast.ImportFrom))}
    for block in tree.body:
        if isinstance(block,ast.If) and isinstance(block.test,ast.Name) and block.test.id=='TYPE_CHECKING':
            original_block=next((n for n in original.body if isinstance(n,ast.If) and dump(n.test)==dump(block.test)),None)
            if original_block is not None:strip_imports(block,original_block)
    out=[]
    for n in tree.body:
        if not isinstance(n,(ast.Import,ast.ImportFrom)):
            out.append(n); continue
        base=ast.unparse(n)
        if base in old: out.append(n);continue
        for candidate in original.body:
            if not isinstance(candidate,type(n)): continue
            if isinstance(n,ast.ImportFrom) and (candidate.module,candidate.level)!=(n.module,n.level):continue
            if all(any(dump(a)==dump(b) for b in n.names) for a in candidate.names):
                out.append(copy.deepcopy(candidate));break
        else:
            assert all(not any(dump(a)==dump(b) for b in candidate.names) for candidate in original.body if isinstance(candidate,type(n)) for a in n.names),base
    tree.body=out
def top(tree,key):
    return next(n for n in tree.body if name(n)==key)
def member(tree,owner,method):
    return next(n for n in top(tree,owner).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==method)
def original_members(candidate,original,owner):
    old=top(original,owner);keep={name(n) for n in old.body}
    top(candidate,owner).body=[n for n in top(candidate,owner).body if name(n) in keep or not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))]
def remove_assigns(body,names):
    return [n for n in body if not (isinstance(n,(ast.Assign,ast.AnnAssign)) and any(isinstance(x,ast.Name) and x.id in names for x in (n.targets if isinstance(n,ast.Assign) else [n.target])))]
receipt=[];patch=[]
plan=json.loads((D/'PLAN_TYPING13_AMENDMENT.json').read_text(encoding='utf-8'))
for rel in plan['source_files']:
    p=D/'candidate'/rel;b=p.read_bytes();t=b.decode('utf-8');c=ast.parse(t);compile(c,str(p),'exec')
    original=D/'original'/rel
    if not original.is_file():
        receipt.append({'file':rel,'new_file':True,'sha256':hashlib.sha256(b).hexdigest()});continue
    raw=original.read_bytes();o=ast.parse(raw.decode('utf-8')); projected=copy.deepcopy(c)
    strip_imports(projected,o)
    oldkeys={name(n) for n in o.body if name(n) is not None}
    projected.body=[n for n in projected.body if name(n) is None or name(n) in oldkeys]
    # Exact known old scopes only; no generic replacement with original bodies.
    if rel.endswith('market_models.py') or rel.endswith('market_ports.py'):
        pass
    elif rel.endswith('market_real_wiring.py'):
        for n in ast.walk(projected):
            if isinstance(n,ast.Call):
                n.keywords=[k for k in n.keywords if k.arg!='stats']
    elif rel.endswith('session.py'):
        parts=top(projected,'HubParts')
        parts.body=[n for n in parts.body if not (isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='stats')]
        init=member(projected,'MarketHub','__init__')
        for entry in init.body:
            if isinstance(entry,ast.Assign) and isinstance(entry.targets[0],ast.Tuple) and isinstance(entry.value,ast.Tuple):
                pairs=[(x,y) for x,y in zip(entry.targets[0].elts,entry.value.elts,strict=True) if not (isinstance(x,ast.Attribute) and x.attr in ('_stats','_statistics_origin'))]
                if len(pairs)==1 and isinstance(pairs[0][0],ast.Attribute) and pairs[0][0].attr=='_rest':
                    entry.targets=[pairs[0][0]];entry.value=pairs[0][1]
        init.body=[n for n in init.body if not (isinstance(n,ast.Assign) and any(isinstance(x,ast.Attribute) and x.attr in ('_stats','_statistics_origin') for x in n.targets))]
        original_members(projected,o,'MarketHub')
        hub=top(projected,'MarketHub')
        hub.body=[n for n in hub.body if not (isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=='TYPE_CHECKING')]
        # Defining completion declarations moved together only; restore original top-level order.
        completion=next(n for n in projected.body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Tuple) and any(isinstance(y,ast.Name) and y.id=='_NATIVE_PAPER_HUB_READ_COMPLETION' for y in x.elts) for x in n.targets))
        declare=next(n for n in projected.body if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=='_paper_hub_origin')
        projected.body.remove(completion);projected.body.remove(declare)
        projected.body.extend((completion,declare))
    elif rel.endswith('market_source.py'):
        original_members(projected,o,'BinanceMarketSource')
        check=member(projected,'BinanceMarketSource','_check_links')
        assert ast.unparse(check.body[1])=='_quote_statistics_source_check(self, hub)'
        del check.body[1]
        maker=top(projected,'_make_contract_source_context'); omaker=top(o,'_make_contract_source_context')
        decl=next(n for n in maker.body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='declarations' for x in n.targets))
        for item in decl.value.elts:
            target=ast.unparse(item.elts[0]); fieldtuple=item.elts[1]
            removing={'BinanceMarketSource':{'_risk_client'},'MarketHub':{'_stats','_statistics_origin'}}.get(target,set())
            fieldtuple.elts=[x for x in fieldtuple.elts if not (isinstance(x,ast.Constant) and x.value in removing)]
        for n in ast.walk(maker):
            if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='source_names' for x in n.targets):
                n.value.elts=[x for x in n.value.elts if not (isinstance(x,ast.Constant) and x.value in ('quote_statistics_24h_snapshot','_validate_quote_statistics_24h_read','_check_risk_client'))]
            if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='root_helpers' for x in n.targets):
                for inner in ast.walk(n.value):
                    if isinstance(inner,ast.Tuple):
                        inner.elts=[x for x in inner.elts if not (isinstance(x,ast.Constant) and x.value=='_native_graph')]
        maker.body=remove_assigns(maker.body,{'quote_roles','quote_bindings','quote_checker','quote_cells'})
        maker.body=[n for n in maker.body if not (isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Tuple) and any(isinstance(x,ast.Name) and x.id=='quote_code' for x in n.targets[0].elts))]
        context=next(n for n in maker.body if isinstance(n,ast.FunctionDef) and n.name=='context')
        oldcontext=next(n for n in omaker.body if isinstance(n,ast.FunctionDef) and n.name=='context')
        condition=context.body[0];oldcondition=oldcontext.body[0]
        assert isinstance(condition,ast.If) and isinstance(condition.test,ast.BoolOp)
        oldtests=oldcondition.test.values
        assert [dump(x) for x in condition.test.values[-len(oldtests):]]==[dump(x) for x in oldtests]
        condition.test.values=condition.test.values[-len(oldtests):]
        # The existing method-name census has only the two new method names.
        for n in ast.walk(projected):
            if isinstance(n,ast.Tuple):
                n.elts=[x for x in n.elts if not (isinstance(x,ast.Constant) and x.value in ('quote_statistics_24h_snapshot','_validate_quote_statistics_24h_read'))]
    elif rel.endswith('test_native_paper_order_records.py'):
        original_members(projected,o,'_NativeHubReads')
        init=member(projected,'_NativeHubReads','__init__')
        old_init=member(o,'_NativeHubReads','__init__')
        assert [dump(n) for n in init.body[:len(old_init.body)]]==[dump(n) for n in old_init.body]
        del init.body[len(old_init.body):]
        chain=top(projected,'_controlled_manual_chain')
        class RestoreSelection(ast.NodeTransformer):
            def visit_Name(self,n):
                if n.id=='selection':n.id='intent'
                return n
            def visit_With(self,n):
                self.generic_visit(n)
                n.items=[i for i in n.items if not (isinstance(i.context_expr,ast.Call) and isinstance(i.context_expr.func,ast.Name) and i.context_expr.func.id=='_declared_quote_statistics_peer')]
                return n
            def visit_AsyncFunctionDef(self,n):
                self.generic_visit(n);return n
        RestoreSelection().visit(chain)
        # Issuance moved from fixed startup data to new request only after preparation.
        class StripIssuance(ast.NodeTransformer):
            def generic_visit(self,n):
                for field,value in ast.iter_fields(n):
                    if isinstance(value,list) and value and all(isinstance(x,ast.stmt) for x in value):
                        out=[];i=0
                        while i<len(value):
                            if isinstance(value[i],ast.Expr) and isinstance(value[i].value,ast.Await) and ast.unparse(value[i].value)=='await reads.refresh_statistics(intent.instrument_key)':
                                assert len(value)>=i+9
                                assert ast.unparse(value[i+8])=='cycle.begin()'
                                i+=9;continue
                            out.append(self.visit(value[i]));i+=1
                        setattr(n,field,out)
                    elif isinstance(value,ast.AST):setattr(n,field,self.visit(value))
                return n
        StripIssuance().visit(chain)
        idx=next(i for i,n in enumerate(chain.body) if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='intent' for x in n.targets))
        assert ast.unparse(chain.body[idx])=='intent = on_book(entry_case(), RiskBook.PAPER)[0]'
        oldchain=top(o,'_controlled_manual_chain')
        oldidx=next(i for i,n in enumerate(oldchain.body) if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='intent' for x in n.targets))
        chain.body[idx:idx+2]=copy.deepcopy(oldchain.body[oldidx:oldidx+3])
    elif rel.endswith('test_native_paper_primary_effect_receiver.py'):
        fn=top(projected,'_fresh_actual_manual_funding')
        old=top(o,'_fresh_actual_manual_funding')
        lines=[n for n in fn.body]
        begin=next(i for i,n in enumerate(lines) if isinstance(n,ast.Expr) and ast.unparse(n)=='await _refresh_actual_manual_statistics(reads, key, case)')
        del fn.body[begin]
    elif rel.endswith('hubrig.py'):
        fn=top(projected,'make_hub')
        fn.body=[n for n in fn.body if not (isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='rest_pool_arguments')]
        for node in ast.walk(fn):
            if isinstance(node,ast.keyword) and node.arg is None and isinstance(node.value,ast.Name) and node.value.id=='rest_pool_arguments':
                node.value=ast.parse('{} if rest_pool is None else {"rest_pool": rest_pool}',mode='eval').body
    else:
        # Child owns adapter proof of only additive definitions/method/import/table entries.
        child=json.loads((D/'ADAPTER_SOURCE_FREEZE_R3.json').read_text(encoding='utf-8'))
        expected=next(x for x in child['files'] if x['logical']==rel)['sha256'];assert hashlib.sha256(b).hexdigest()==expected
        receipt.append({'file':rel,'sha256':expected,'child_exact':True,'projection':'reused child5d7979de+R3typedonly5cce890f wholeRAW/AST inverse'});continue
    if dump(projected)!=dump(o):
        before=ast.unparse(o).splitlines(True);after=ast.unparse(projected).splitlines(True)
        failure=''.join(difflib.unified_diff(before,after,fromfile='original',tofile='projected'))
        (D/'SOURCE_PROJECTION_TYPING13_R2_REFUSAL.diff').write_bytes(failure.encode('utf-8'))
        raise AssertionError(rel+' projection mismatch: '+failure[:2000])
    # Raw lossless inverse: retain exact opcodes and deleted original bytes, never normalized source.
    a=raw.decode('utf-8').splitlines(True); z=t.splitlines(True)
    ops=list(difflib.SequenceMatcher(a=a,b=z,autojunk=False).get_opcodes());back=list(z)
    for tag,lo,hi,start,end in reversed(ops):
        if tag!='equal':back[start:end]=a[lo:hi]
    assert ''.join(back).encode('utf-8')==raw
    receipt.append({'file':rel,'sha256':hashlib.sha256(b).hexdigest(),'original_sha256':hashlib.sha256(raw).hexdigest(),'whole_ast_projected_exact':True,'whole_raw_inverse_exact':True})
    patch.extend(difflib.unified_diff(a,z,fromfile='a/'+rel,tofile='b/'+rel))
out={'status':'WHOLE_SOURCE_PROJECTION_ONLY','files':receipt,'runtime':'UNRUN','notes':['original MarketRest seven members unchanged','native Hub defining completion runs after new method installation; original guard bodies exact','original fixture intent only selected before preparation; original validated parse called once at new issuance after real inputs','all original2fixture test/driver/helper/oracles restored by exact authorized insertions projection']}
(D/'SOURCE_PROJECTION_TYPING13_R2.json').write_bytes((json.dumps(out,indent=2)+'\n').encode('utf-8'))
(D/'OWN_SOURCE_WIP.patch').write_bytes(''.join(patch).encode('utf-8'))
print(json.dumps({'pass':True,'files':len(receipt),'proof':hashlib.sha256((D/'SOURCE_PROJECTION_TYPING13_R2.json').read_bytes()).hexdigest()}))
