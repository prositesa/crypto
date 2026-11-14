from pathlib import Path
import ast, copy, collections, difflib, hashlib, json, re, sys, traceback, types
R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
E=Path(__file__).parent

def xp(p):
    prefix=chr(92)*2+'?'+chr(92)
    return p if str(p).startswith(prefix) else Path(prefix+str(p))
def read(d,n): return xp(E/d/n).read_bytes()
def dump(n): return ast.dump(n,include_attributes=False)
def node(t,name):
    current=t
    for part in name.split('.'):
        current=next(n for n in current.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==part)
    return current

def assigned(n):
    if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name): return n.targets[0].id
    if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name): return n.target.id
    return None

def strip_imports(t,old):
    # Changes in actual imports are reported separately; no original import can disappear silently.
    t.body=[n for n in t.body if not isinstance(n,(ast.Import,ast.ImportFrom))]
    originals=[copy.deepcopy(n) for n in old.body if isinstance(n,(ast.Import,ast.ImportFrom))]
    position=1 if isinstance(t.body[0],ast.Expr) and isinstance(t.body[0].value,ast.Constant) else 0
    t.body[position:position]=originals

def replace_none_arg(t,callname,index,extra=False):
    calls=[n for n in ast.walk(t) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id==callname]
    assert len(calls)==1,(callname,len(calls))
    calls[0].args[index]=ast.Constant(None)
    if extra:
        assert len(calls[0].args)==11
        calls[0].args.pop()


def inverse_store(t,old):
    newtop={'_SERIES_MAPPING_ARITY','_SERIES_FUNCTION_ARITY','_SERIES_BODY_ARITY','_SERIES_CLOCK_ARITY','_SERIES_OBSERVATION_ARITY','_SeriesBody','_SeriesMapping','_SeriesObservation','_SeriesFunction','_SeriesLayout','_SeriesClock','_series_builtins','_series_function_image','_series_function_current','_series_callback_images','_series_callback_subjects','_series_clock_links','_series_observation_fence','_series_clock_origin','_series_clock_current'}
    kept=[]
    for n in t.body:
        name=n.name if isinstance(n,ast.FunctionDef) else n.name.id if isinstance(n,ast.TypeAlias) else assigned(n)
        if name in newtop: continue
        if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=='_SERIES_OBSERVATION_SEAL': continue
        if isinstance(n,ast.Delete) and dump(n)==dump(ast.Delete(targets=[ast.Name(id='_SERIES_OBSERVATION_SEAL',ctx=ast.Del())])): continue
        if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Tuple) and any(isinstance(x,ast.Name) and x.id=='_SERIES_OBSERVATION_SEAL' for x in n.targets[0].elts):
            n.targets[0].elts=[x for x in n.targets[0].elts if x.id!='_SERIES_OBSERVATION_SEAL']
        kept.append(n)
    t.body=kept
    f=node(t,'_Frame');f.body=[n for n in f.body if assigned(n)!='observation']
    cls=node(t,'CandleStore');newmethods={'series_observation','series_observation_publication','_observation_reading','_observation_body','_observe_series','_read_observation'}
    cls.body=[n for n in cls.body if not(isinstance(n,ast.FunctionDef) and n.name in newmethods)]
    ctor=node(t,'CandleStore.__init__');original=node(old,'CandleStore.__init__')
    assert [dump(n) for n in ctor.body[:len(original.body)]]==[dump(n) for n in original.body]
    assert len(ctor.body)-len(original.body)==4
    ctor.body=ctor.body[:len(original.body)]
    complete=node(t,'CandleStore._complete_source_series')
    assert len(complete.body)==len(node(old,'CandleStore._complete_source_series').body)+4
    complete.body=complete.body[:1]+complete.body[5:]
    factory=node(t,'_make_contract_candle_ports')
    extra={'series_observation','series_observation_publication','_complete_source_series','_observation_clock','_observation_reading','_observation_body','_observe_series','_read_observation','closed','coverage','series_facts','venue_of','_facts_of'}
    assignment=next(n for n in factory.body if assigned(n)=='names');assignment.value.elts=[x for x in assignment.value.elts if x.value not in extra]
    data=next(n for n in factory.body if assigned(n)=='data_layouts')
    for n in ast.walk(data):
        if isinstance(n,ast.comprehension) and isinstance(n.iter,ast.Tuple):
            rows=n.iter.elts
            if rows and isinstance(rows[0],ast.Tuple) and isinstance(rows[0].elts[0],ast.Name) and rows[0].elts[0].id=='_Sym':
                n.iter.elts=[x for x in rows if x.elts[0].id not in {'ClockBracketRead','SeriesCoverage','SeriesFacts','OwnedSeries'}]
                for row in n.iter.elts:
                    if row.elts[0].id=='_Frame': row.elts[1].elts=[x for x in row.elts[1].elts if x.value!='observation']
                    if row.elts[0].id=='Candle': row.elts[1]=ast.Tuple(elts=[ast.Constant(x) for x in ('close','open_time_ms','closed','timeframe')],ctx=ast.Load())
    factory.body=[n for n in factory.body if assigned(n) not in {'observation_home','observation_roles','observation_methods','observation_sealed','observation_data'} and not(isinstance(n,ast.FunctionDef) and n.name=='seal_observation_methods')]
    context=node(factory,'source_context')
    a=next(i for i,n in enumerate(context.body) if assigned(n)=='storage')
    assert [assigned(context.body[a]),assigned(context.body[a+2])]==['storage','source_fields']
    del context.body[a:a+4]
    current=node(factory,'current')
    assert isinstance(current.body[0],ast.If) and 'observation_sealed' in dump(current.body[0])
    assert isinstance(current.body[1],ast.If) and 'observation_roles' in dump(current.body[1])
    del current.body[:2]
    a=next(i for i,n in enumerate(current.body) if assigned(n)=='sink')
    assert assigned(current.body[a+1])=='context' and isinstance(current.body[a+2],ast.If)
    del current.body[a:a+3]
    final=factory.body[-1];assert isinstance(final,ast.Return) and len(final.value.elts)==4
    final.value.elts.pop()
    factory.returns.slice.elts.pop()
    strip_imports(t,old)
    return t


def inverse_source(t,old):
    newtop={'_SERIES_TERMINAL_ARITY','_STAGE_A_OBSERVATION_NATIVE','_STAGE_A_OBSERVATION_PUBLICATION','_make_candle_publication_matcher','_same_candle_publication','_candle_observation_utc','_map_published_candle_observations','_series_observation_times'}
    t.body=[n for n in t.body if (n.name if isinstance(n,ast.FunctionDef) else assigned(n)) not in newtop]
    checks=next(n for n in t.body if isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=='TYPE_CHECKING')
    original_checks=next(n for n in old.body if isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=='TYPE_CHECKING')
    # This is the exact annotation-only import moved to an existing runtime dependency.
    missing=[n for n in original_checks.body if isinstance(n,ast.ImportFrom) and n.module=='trader.risk.memory_store']
    assert len(missing)==1
    checks.body.insert(1,copy.deepcopy(missing[0]))
    c=node(t,'BinanceMarketSource');c.body=[n for n in c.body if not(isinstance(n,ast.FunctionDef) and n.name in {'_complete_observed_series','_candle_read_context'})]
    replace_none_arg(node(t,'BinanceMarketSource._series'),'OwnedSeries',9)
    f=node(t,'BinanceMarketSource._source_complete')
    extra=[n for n in f.body if isinstance(n,ast.If) and '_complete_observed_series' in dump(n)];assert len(extra)==1;f.body.remove(extra[0])
    reads=next(n for n in t.body if assigned(n)=='_STAGE_A_CANDLE_READS');reads.value.elts=[x for x in reads.value.elts if x.elts[0].value not in {'series_observation','series_observation_publication'}]
    f=node(t,'_observe_series');f.body=[n for n in f.body if assigned(n)!='original_time'];replace_none_arg(f,'OwnedSeries',9,extra=True)
    f=node(t,'_statistics_series');assert f.args.args[-1].arg=='original_times';f.args.args[-1]=ast.arg(arg='now',annotation=ast.Name(id='int',ctx=ast.Load()))
    call=next(n for n in ast.walk(f) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='SeriesCompleteness')
    next(x for x in call.keywords if x.arg=='as_of_utc_ns').value=ast.Name(id='now',ctx=ast.Load())
    f=node(t,'_collect_native_stage_a');f.body=[n for n in f.body if assigned(n) not in {'require_candles','original_times_reader','original_times'} and not(isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=='require_candles')]
    call=next(n for n in ast.walk(f) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='_statistics_series');call.args[-1]=ast.Name(id='now',ctx=ast.Load())
    f=node(t,'collect_native_stage_a');f.body=[n for n in f.body if not(isinstance(n,ast.FunctionDef) and n.name=='require_source_context')]
    tr=next(n for n in f.body if isinstance(n,ast.Try));assert isinstance(tr.body[0],ast.Expr) and 'require_source_context' in dump(tr.body[0]);tr.body.pop(0)
    fac=node(t,'_make_contract_source_context')
    fac.body=[n for n in fac.body if assigned(n)!='candle_observation_helpers']
    declarations=next(n for n in fac.body if assigned(n)=='declarations')
    for row in declarations.value.elts:
        if isinstance(row.elts[0],ast.Name) and row.elts[0].id=='CandleStore':row.elts[1].elts=[x for x in row.elts[1].elts if x.value!='_observation_clock']
    names=next(n for n in fac.body if assigned(n)=='source_names');names.value.elts=[x for x in names.value.elts if x.value not in {'_complete_observed_series','_candle_read_context','collect_stage_a'}]
    helpers=next(n for n in fac.body if assigned(n)=='root_helpers')
    for n in ast.walk(helpers):
        if isinstance(n,ast.comprehension) and isinstance(n.iter,ast.Tuple): n.iter.elts=[x for x in n.iter.elts if not(isinstance(x,ast.Constant) and x.value in {'_candle_observation_utc','_map_published_candle_observations','_series_observation_times'})]
    aliases=next(n for n in fac.body if assigned(n)=='clock_aliases');aliases.value.elts=[x for x in aliases.value.elts if x.elts[0].value!='CandleClockRefusal']
    context=node(fac,'context');assert 'candle_observation_helpers' in dump(context.body[0]);context.body.pop(0)
    a=next(i for i,n in enumerate(context.body) if assigned(n)=='clock_origin');assert assigned(context.body[a+2])=='controller_fields' and isinstance(context.body[a+3],ast.Try);del context.body[a:a+4]
    strip_imports(t,old)
    return t


def inverse_tests(t,old,name):
    old_funcs={n.name:n for n in old.body if isinstance(n,ast.FunctionDef)}
    t.body=[n for n in t.body if not(isinstance(n,ast.FunctionDef) and n.name not in old_funcs)]
    if name.endswith('test_stage_a_wiring.py'):
        f=node(t,'test_native_stage_a_uses_same_bundle_originals_and_fresh_coverage_observation')
        changed=0
        for n in f.body:
            if isinstance(n,ast.Assert) and isinstance(n.test,ast.Compare) and isinstance(n.test.ops[0],ast.IsNot) and 'original_observed_mono_ns' in dump(n):
                n.test.ops=[ast.Is()];changed+=1
        i=next(i for i,n in enumerate(f.body) if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=='_assert_original_candle_time')
        replacement=ast.parse('assert completeness.as_of_utc_ns >= sample.now_utc_ns').body[0];f.body[i]=replacement;changed+=1;assert changed==2
    strip_imports(t,old)
    return t


def main():
    paths=['src/trader/marketdata/candle_store.py','src/trader/admin/ctl/market_source.py','tests/unit/marketdata/test_candle_store_stream.py','tests/unit/ctl/test_stage_a_wiring.py']
    report={'scope':'WHOLE RAW patch reverse + exact enumerated AST inverse; compile-only/no product import/runtime','files':{},'exceptions':['imports and fixed private metadata/data declarations','new private Frame observation field','old constructor append of readonly metadata lookup only','old _complete_source_series strengthening prefix at same point','existing defining factory metadata/custody prefixes, private construction return3->4, USED one-shot late binding seal/barecall/Delete; exported3 and terminal2 unchanged','Source series timestamp argument and StageA original publisher-time mapping','existing Source completion guards/new original-only helper and source_name rows; no output row ABI growth','same immutable history identity via actual scalar copier lineage; StageA retains original captured contract_price','two exact affected old StageA None/getter-time assumptions only','optional PAGE two integer literal locations only']}
    patches=[]
    for name in paths:
        oldraw=read('original',name);newraw=read('candidate',name);old=ast.parse(oldraw.decode());new=ast.parse(newraw.decode())
        if name.endswith('candle_store.py'):result=inverse_store(copy.deepcopy(new),old)
        elif name.endswith('/market_source.py'):result=inverse_source(copy.deepcopy(new),old)
        else:result=inverse_tests(copy.deepcopy(new),old,name)
        if dump(result)!=dump(old):
            diff='\n'.join(difflib.unified_diff(ast.unparse(old).splitlines(),ast.unparse(result).splitlines(),fromfile='ORIGINAL_AST',tofile='ENUMERATED_INVERSE_AST',n=3))
            xp(E/'AST_INVERSE_FAILURE.diff').write_text(diff,encoding='utf-8');raise AssertionError('whole AST inverse differs '+name)
        # A byte-level edit script is replayed backward, validating every actual candidate slice.
        oldlines=oldraw.splitlines(keepends=True);newlines=newraw.splitlines(keepends=True);ops=difflib.SequenceMatcher(a=oldlines,b=newlines,autojunk=False).get_opcodes();back=list(newlines)
        for tag,a,b,c,d in reversed(ops):
            assert back[c:d]==newlines[c:d]
            if tag!='equal':back[c:d]=oldlines[a:b]
        assert b''.join(back)==oldraw
        old_noqa=collections.Counter(x.strip() for x in oldraw.decode().splitlines() if '# noqa:' in x);new_noqa=collections.Counter(x.strip() for x in newraw.decode().splitlines() if '# noqa:' in x);assert not(new_noqa-old_noqa)
        patch=''.join(difflib.unified_diff(oldraw.decode().splitlines(keepends=True),newraw.decode().splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name))
        patches.append(patch)
        report['files'][name]={'original_sha256':hashlib.sha256(oldraw).hexdigest(),'candidate_sha256':hashlib.sha256(newraw).hexdigest(),'whole_RAW_reverse':True,'whole_enumerated_AST_inverse':True,'new_noqa':0,'raw_edit_blocks':sum(tag!='equal' for tag,*_ in ops)}
    # The metadata-only dependent fifth file was already proven by its exact two-token inverse.
    page=json.loads(xp(E/'PAGE_CODE_LITERAL_PROOF.json').read_text(encoding='utf-8'));assert page['whole_page_RAW_inverse']
    n='tests/unit/service/test_native_paper_order_records.py';oldraw=read('original',n);newraw=read('candidate',n);patches.append(''.join(difflib.unified_diff(oldraw.decode().splitlines(keepends=True),newraw.decode().splitlines(keepends=True),fromfile='a/'+n,tofile='b/'+n)))
    report['optional_page']=page
    raw=''.join(patches).encode('utf-8');xp(E/'CANDLE_OBSERVATION_ONLY.patch').write_bytes(raw);report['patch_sha256']=hashlib.sha256(raw).hexdigest()
    b=(json.dumps(report,indent=2)+'\n').encode();xp(E/'WHOLE_SCOPE_AND_INVERSE_PROOF.json').write_bytes(b);print(json.dumps({'status':'PASS','proof_sha256':hashlib.sha256(b).hexdigest(),'patch_sha256':report['patch_sha256'],'files':len(report['files'])+1},indent=2))

if __name__=='__main__':
    try: main()
    except Exception:
        xp(E/'SCOPE_PROOF_PREPARATION_FAILURE.txt').write_text(traceback.format_exc(),encoding='utf-8')
        raise
