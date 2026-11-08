from pathlib import Path
import ast,datetime,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-clock';Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/paper-post-start-market-clock-v1/candidate-guard-v1';p=W/'src/trader/sys/service/paper_clock.py';old=p.read_text(encoding='utf-8');assert not subprocess.check_output(['git','-c','core.fsmonitor=false','status','--porcelain'],cwd=W).strip();assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()=='e21f5edd2acbd564dbf1ff40a89f8829b45cc10b';assert hashlib.sha256((Q/'ROOT_CACHE_CAUSE_NATIVE.json').read_bytes()).hexdigest()=='360de04a61a680e7c8c64b0ba5108f5cfba4f4eb11ade69f8209dc06b60d5845';(Q/'CACHE_REMEDY_ORIGINAL_PRODUCT.py').write_bytes(p.read_bytes())
new=old.replace('import asyncio\n','import asyncio\nimport copyreg\n',1);marker='_CLOCK_NAMESPACES = tuple(\n';assert new.count(marker)==1
extra='''# CPython copy materializes this standard cache lazily. Complete it through
# the original stdlib operation before freezing the entire class namespace;
# later copies cannot look like a changed runtime method/property surface.
_original_slot_names = cast("Callable[[type[object]], list[str]]", vars(copyreg)["_slotnames"])
for _original_kind in (
    NativePaperClockBundle,
    _ExchangeReader,
    _ClockService,
    _RetainedClockService,
    _BinanceClockService,
):
    _original_slot_names(_original_kind)


''';new=new.replace(marker,extra+marker,1);p.write_text(new,encoding='utf-8',newline='\n')
def functions(s):
    out={}
    for n in ast.parse(s).body:
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):out[n.name]=ast.dump(n,include_attributes=False)
        elif isinstance(n,ast.ClassDef):
            for f in n.body:
                if isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef)):out[n.name+'.'+f.name]=ast.dump(f,include_attributes=False)
    return out
assert functions(old)==functions(new);assert new.replace('import copyreg\n','',1).replace(extra,'',1)==old
test=W/'tests/unit/service/test_native_paper_market_clock.py';test.write_bytes((Q/'CACHE_DIAG_ORIGINAL_TEST.py').read_bytes());assert subprocess.check_output(['git','show','22e20a440887a5a9ed597ed3b040dd90755ef99b:tests/unit/service/test_native_paper_market_clock.py'],cwd=W)==test.read_bytes()
p=W/'AGENTS.md';s=p.read_text(encoding='utf-8');lesson='- A closed class snapshot must account for normal interpreter-owned lazy metadata.\n  Measure the actual namespace delta first; materialize the original stdlib cache before\n  the defining snapshot rather than ignoring added fields or weakening callable/MRO guards.\n  Retain the failed diagnostic and retry only the concretely affected scope.\n\n';assert lesson not in s;p.write_text(s.replace('- Agent dispatch:',lesson+'- Agent dispatch:',1),encoding='utf-8',newline='\n')
proof={'grade':'ACTUAL_MEASURED_CAUSE_NARROW_SOURCE_REMEDY_NATIVE_UNRUN','base':'e21f5edd2acbd564dbf1ff40a89f8829b45cc10b','cause_sha256':'360de04a61a680e7c8c64b0ba5108f5cfba4f4eb11ade69f8209dc06b60d5845','change':'Original CPython3.14 copyreg._slotnames on fixed5defining classes BEFORE full closednamespace snapshot; typed reference because private stdlib function absent in bundledtypeshed, actualstdlib source verified. No user callback/type registration.','all_old_function_AST_exact':True,'wholeproduct_inverse_exact':True,'test_module_restored_exact22e':True,'guard':'entire class namespace/property/method/field/MRO/base checker UNCHANGED; no allowance for addedfields','product_sha256':hashlib.sha256((W/'src/trader/sys/service/paper_clock.py').read_bytes()).hexdigest(),'test_sha256':hashlib.sha256(test.read_bytes()).hexdigest(),'next':'Ruff/mypy/importcontract/currentPG +independent delta review +failed14actualnative, old28 retainedexceptif concreteaffectedscope found'};out=Q/'CACHE_REMEDY_SOURCE_PROOF.json';out.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n');d=hashlib.sha256(out.read_bytes()).hexdigest()
p=W/'docs/HANDOFF.md';s=p.read_text(encoding='utf-8');now=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC');line=f'ANSWER {now} TO E11/UID/CLAUDE/ROOT: Actualcachecause360de04a measured native; narrowstdlibcache materialization before fullclosedclasssnapshot authored, SOURCEPROOF{d}. Everyold productfunction AST/guard exact; original26testmodule restoredexact22e, diagnosticraw/sourcecommit retained. No ignoredextraattrs/allowlist/MRO/fieldrelaxation. Newstatic/currentPG/independent E11delta review thenONLYfailed14retry; old28native passes retained unless new concreteinput concern. RootG1CFG846currentlyrunning separately; allcurrentfull/default/phaseOPEN.';assert p.read_text(encoding='utf-8')==s;p.write_text(s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1),encoding='utf-8',newline='\n');print('PROOF',d)
