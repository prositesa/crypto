from pathlib import Path
import ast, datetime, hashlib, json, subprocess
R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-native-paper-funding'; Q=R/'.cache/integration/funding44-native-window/source-field-remedy-v1'; Q.mkdir(exist_ok=True)
def git(*a): return subprocess.check_output(['git',*a],cwd=W)
assert not git('status','--porcelain'); base=git('rev-parse','HEAD').decode().strip()
source=W/'src/trader/admin/ctl/market_source.py'; funding=W/'src/trader/sys/service/paper_funding.py'; original=source.read_text(encoding='utf-8'); old=funding.read_text(encoding='utf-8')
for p in [source,funding]: (Q/('ORIGINAL_'+p.name)).write_bytes(p.read_bytes())
extra='''

def _paper_funding_source_access() -> Callable[[object], dict[str, Any] | None]:
    """Hold original storage and field namespaces before any field lookup."""
    kind = BinanceMarketSource
    hierarchy = kind.__mro__
    names = (
        "__getattribute__", "__getattr__", "__dict__",
        "_attempted", "_bundle", "_configuration_owner", "_controller", "_controls",
        "_hub", "_invocations", "_operations", "_ready", "_risk_client",
        "_risk_clock_binding", "_risk_exchange_now", "_risk_methods",
        "_risk_operations", "_risk_raw_get", "_risk_validation_slots",
    )
    namespaces = tuple(
        (base, tuple((name, vars(base).get(name)) for name in names)) for base in hierarchy
    )
    descriptor = vars(kind)["__dict__"]
    fields = names[3:]

    def values(value: object) -> dict[str, Any] | None:
        if (
            type(value) is not kind
            or kind.__mro__ != hierarchy
            or any(
                vars(base).get(name) is not held
                for base, rows in namespaces
                for name, held in rows
            )
        ):
            return None
        raw = descriptor.__get__(value, kind)
        if (
            type(raw) is not dict
            or any(type(name) is not str for name in raw)
            or any(name not in raw for name in fields)
        ):
            return None
        return raw

    return values


_original_paper_funding_source_values = _paper_funding_source_access()
'''
source.write_text(original+extra,encoding='utf-8')
marker='    _PAPER_PROFILE_CHECK_RISK_CLIENT,\n'; assert old.count(marker)==1; new=old.replace(marker,marker+'    _original_paper_funding_source_values,\n')
marker='def _check(origin: _Origin) -> None:\n    source, bundle, hub = origin.source, origin.bundle, origin.hub\n'; assert new.count(marker)==1
new=new.replace(marker,marker+'    if _original_paper_funding_source_values(source) is None:\n        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_SOURCE_CHANGED")\n')
marker='        bundle, hub = source._bundle, _HUB(source)\n'; assert new.count(marker)==1
new=new.replace(marker,'        if _original_paper_funding_source_values(source) is None:\n            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_SOURCE_CHANGED")\n'+marker)
funding.write_text(new,encoding='utf-8')
# Original Source prefix and every old function are exact; funding changes only two guards.
assert source.read_text(encoding='utf-8').startswith(original)
oldtree=ast.parse(old); newtree=ast.parse(new)
def functions(t):
    result={}
    for n in t.body:
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)): result[n.name]=n
        elif isinstance(n,ast.ClassDef):
            for f in n.body:
                if isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef)): result[n.name+'.'+f.name]=f
    return result
before=functions(oldtree); after=functions(newtree); changed=[]
for name,node in before.items():
    if ast.dump(node,include_attributes=False)!=ast.dump(after[name],include_attributes=False): changed.append(name)
assert changed==['_check','NativePaperFunding.__init__'],changed
lesson='- Original-owner field checks run before accessing any instance field that a class property can shadow.\n  Capture the defining class storage descriptor and original field namespaces, and reject changes\n  before binding or reading fields; a later graph/currentness check cannot undo a getter already run.\n\n'
p=W/'AGENTS.md'; a=p.read_text(encoding='utf-8'); assert lesson not in a; a=a.replace('- Agent dispatch:',lesson+'- Agent dispatch:',1); p.write_text(a,encoding='utf-8')
proof={'utc':datetime.datetime.now(datetime.UTC).isoformat(),'base':base,'original_source_whole_prefix_exact':True,'funding_only_changed_functions':changed,'actual_original_native_baseline':'ROOT-FUNDING-FIELD4-932-ARM CLEAN RED4/0PASS complete/removed; no math/age/clock change','tests':'all original tests byteexact; failed4 retry after static/currentPG','files':{str(p.relative_to(W)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest() for p in [source,funding,W/'tests/unit/service/test_paper_funding.py']},'grade':'SOURCE_REMEDY_AUTHORED_STATIC_AND_NATIVE_UNRUN'}
(Q/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8'); print(json.dumps(proof))
