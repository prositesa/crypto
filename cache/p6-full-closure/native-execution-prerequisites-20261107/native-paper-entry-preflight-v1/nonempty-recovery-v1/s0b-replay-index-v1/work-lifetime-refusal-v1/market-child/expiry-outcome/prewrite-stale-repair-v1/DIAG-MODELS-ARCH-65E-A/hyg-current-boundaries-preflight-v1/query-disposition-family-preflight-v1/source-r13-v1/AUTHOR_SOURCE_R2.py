from pathlib import Path
import ast,hashlib,json,textwrap
E=Path(__file__).parent
for logical in ('src/trader/risk/native_paper.py','src/trader/store/repos/paper.py'):
 p=E/'historical-unqualified-r1'/logical;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((E/'candidate'/logical).read_bytes())
native='src/trader/risk/native_paper.py';store='src/trader/store/repos/paper.py'
t=(E/'original'/native).read_text(encoding='utf-8');lines=t.splitlines(keepends=True);tree=ast.parse(t)
kind=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperRiskRepository')
names=('commit_primary_query_async','release_primary_query_disposition')
methods={n.name:n for n in kind.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in names}
getter=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_query_disposition_cell')
segments={name:''.join(lines[n.lineno-1:n.end_lineno]) for name,n in methods.items()}
segments[getter.name]=''.join(lines[getter.lineno-1:getter.end_lineno])
changes=[]
for name,n in methods.items():
 declaration=segments[name].splitlines(keepends=True)[0]
 changes.append((n.lineno-1,n.end_lineno,'    if TYPE_CHECKING:\n'+textwrap.indent(declaration,'    ')+'            ...\n'))
registry=next(n for n in tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='_QUERY_DISPOSITIONS')
builders=(('_make_native_query_commit','commit_primary_query_async','Callable[[NativePaperRiskRepository, object], Awaitable[bool]]'),('_make_native_query_release','release_primary_query_disposition','Callable[[NativePaperRiskRepository, object], None]'),('_make_native_query_cell','_query_disposition_cell','Callable[[NativePaperRiskRepository, object], _QueryDisposition | None]'))
family=''
for builder,name,annotation in builders:
 family+=f'def {builder}(\n    dispositions: dict[object, _QueryDisposition],\n) -> {annotation}:\n'
 part=textwrap.dedent(segments[name]).replace('_QUERY_DISPOSITIONS','dispositions')
 if name in names:part=part.replace('(self,','(self: NativePaperRiskRepository,',1)
 family+=textwrap.indent(part,'    ')+f'\n    return {name}\n\n\n'
family+='''def _complete_native_query_dispositions() -> Callable[
    [NativePaperRiskRepository, object], _QueryDisposition | None
]:
    """Seal the three defining operations over the same strong physical-debt registry."""
    dispositions: dict[object, _QueryDisposition] = {}
    commit = _make_native_query_commit(dispositions)
    release = _make_native_query_release(dispositions)
    cell = _make_native_query_cell(dispositions)
    type.__setattr__(NativePaperRiskRepository, "commit_primary_query_async", commit)
    type.__setattr__(NativePaperRiskRepository, "release_primary_query_disposition", release)
    namespace = globals()
    for name in (
        "_make_native_query_commit",
        "_make_native_query_release",
        "_make_native_query_cell",
        "_complete_native_query_dispositions",
    ):
        del namespace[name]
    return cell


_query_disposition_cell = _complete_native_query_dispositions()
'''
changes.append((registry.lineno-1,getter.end_lineno,family))
for a,b,value in sorted(changes,reverse=True):lines[a:b]=[value]
t=''.join(lines)
t=t.replace('_QUERY_DISPOSITION_REGISTRY_ORIGINAL = _QUERY_DISPOSITIONS\n','')
t=t.replace('    if _QUERY_DISPOSITIONS is not _QUERY_DISPOSITION_REGISTRY_ORIGINAL:\n        raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_DISPOSITION_REGISTRY_REQUIRED")\n','')
old='''        ("_query_disposition_cell", _query_disposition_cell),
        ("native_paper_query_disposition_writer", native_paper_query_disposition_writer),
'''
new=old+'''        ("commit_primary_query_async", NativePaperRiskRepository.commit_primary_query_async),
        (
            "release_primary_query_disposition",
            NativePaperRiskRepository.release_primary_query_disposition,
        ),
'''
assert t.count(old)==1;t=t.replace(old,new)
old='''            globals().get(name) is not fn
            or fn.__code__ is not code
'''
new='''            (
                vars(_NATIVE_PAPER_JOURNAL_CLASS).get(name)
                if name in {"commit_primary_query_async", "release_primary_query_disposition"}
                else globals().get(name)
            )
            is not fn
            or fn.__code__ is not code
'''
assert t.count(old)==1;t=t.replace(old,new)
assert '_QUERY_DISPOSITIONS' not in t
(E/'candidate'/native).write_text(t,encoding='utf-8',newline='\n')
p=(E/'original'/store).read_text(encoding='utf-8')
a=p.index('    operations = tuple(\n',p.index('def _make_native_query_disposition_writer'))
b=p.index('    fixed = tuple(\n',a)
p=p[:a]+'''    repository_kind = namespace["NativePaperRiskRepository"]
    operations = tuple(
        (
            repository_kind
            if name in {"commit_primary_query_async", "release_primary_query_disposition"}
            else None,
            name,
            fn,
            code,
            scope,
            closure,
            cells,
            defaults,
            keywords,
        )
        for name, fn, code, scope, closure, cells, defaults, keywords in namespace[
            "_QUERY_DISPOSITION_FUNCTIONS"
        ]
    )
'''+p[b:]
for old,new in [('            "_QUERY_DISPOSITIONS",\n','            "NativePaperRiskRepository",\n'),('            "_QUERY_DISPOSITION_REGISTRY_ORIGINAL",\n','')]:
 assert p.count(old)==1;p=p.replace(old,new)
a=p.index('    def require(work: NativePaperWork, captured: _NativePaperQueryInput)');b=p.index('    return require\n',a)
part=p[a:b]
part=part.replace('for name, fn, code, scope, closure, cells, defaults, keywords in operations:', 'for owner, name, fn, code, scope, closure, cells, defaults, keywords in operations:')
part=part.replace('namespace.get(name) is not fn','(namespace.get(name) if owner is None else vars(owner).get(name)) is not fn')
p=p[:a]+part+p[b:]
(E/'candidate'/store).write_text(p,encoding='utf-8',newline='\n')
print(json.dumps({path:hashlib.sha256((E/'candidate'/path).read_bytes()).hexdigest() for path in (native,store)},indent=2))
