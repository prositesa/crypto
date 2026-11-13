from pathlib import Path
import ast,hashlib,json,textwrap
E=Path(__file__).parent
native='src/trader/risk/native_paper.py';store='src/trader/store/repos/paper.py'
t=(E/'original'/native).read_text(encoding='utf-8')
lines=t.splitlines(keepends=True);tree=ast.parse(t)
kind=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperRiskRepository')
names=('commit_primary_query_async','release_primary_query_disposition')
methods={n.name:n for n in kind.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in names}
getter=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_query_disposition_cell')
segments={name:''.join(lines[n.lineno-1:n.end_lineno]) for name,n in methods.items()}
segments[getter.name]=''.join(lines[getter.lineno-1:getter.end_lineno])
changes=[]
for name,n in methods.items():
 declaration=segments[name].splitlines(keepends=True)[0]
 # These are static declarations only: the complete defining functions are installed below.
 changes.append((n.lineno-1,n.end_lineno,'    if TYPE_CHECKING:\n'+textwrap.indent(declaration,'    ')+'            ...\n'))
registry=next(n for n in tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='_QUERY_DISPOSITIONS')
family='def _complete_native_query_dispositions() -> Callable[\n    [NativePaperRiskRepository, object], _QueryDisposition | None\n]:\n    """Own the physical QUERY debt in one shared defining lexical cell."""\n    dispositions: dict[object, _QueryDisposition] = {}\n\n'
for name in (*names,'_query_disposition_cell'):
 part=textwrap.dedent(segments[name]).replace('_QUERY_DISPOSITIONS','dispositions')
 if name in names:part=part.replace('(self,','(self: NativePaperRiskRepository,',1)
 family+=textwrap.indent(part,'    ')+'\n\n'
family+='    type.__setattr__(NativePaperRiskRepository, "commit_primary_query_async", commit_primary_query_async)\n    type.__setattr__(NativePaperRiskRepository, "release_primary_query_disposition", release_primary_query_disposition)\n    del globals()["_complete_native_query_dispositions"]\n    return _query_disposition_cell\n\n\n_query_disposition_cell = _complete_native_query_dispositions()\n'
changes.append((registry.lineno-1,getter.end_lineno,family))
for a,b,value in sorted(changes,reverse=True):lines[a:b]=[value]
t=''.join(lines)
t=t.replace('_QUERY_DISPOSITION_REGISTRY_ORIGINAL = _QUERY_DISPOSITIONS\n','')
t=t.replace('    if _QUERY_DISPOSITIONS is not _QUERY_DISPOSITION_REGISTRY_ORIGINAL:\n        raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_DISPOSITION_REGISTRY_REQUIRED")\n','')
assert '_QUERY_DISPOSITIONS' not in t
(E/'candidate'/native).write_text(t,encoding='utf-8',newline='\n')
p=(E/'original'/store).read_text(encoding='utf-8')
for line in ('            "_QUERY_DISPOSITIONS",\n','            "_QUERY_DISPOSITION_REGISTRY_ORIGINAL",\n'):
 assert p.count(line)==1;p=p.replace(line,'')
(E/'candidate'/store).write_text(p,encoding='utf-8',newline='\n')
print(json.dumps({path:hashlib.sha256((E/'candidate'/path).read_bytes()).hexdigest() for path in (native,store)},indent=2))
