from pathlib import Path
import ast, hashlib, json, textwrap
E=Path(__file__).parent
logical="src/trader/risk/paper_prepared.py"
original=(E/"original"/logical).read_text(encoding="utf-8")
tree=ast.parse(original)
lines=original.splitlines(keepends=True)
nodes={node.name:node for node in tree.body if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
def raw(node):
    start=min([node.lineno]+[decorator.lineno for decorator in getattr(node,"decorator_list",())])
    return "".join(lines[start-1:node.end_lineno])
def full(name, substitutions):
    value=raw(nodes[name])
    for old,new in substitutions.items():
        value=value.replace(old,new)
    return value
capture=next(node for node in nodes["NativePaperPreparedEntry"].body if isinstance(node,ast.FunctionDef) and node.name=="_capture")
capture_text=textwrap.dedent(raw(capture)).replace("self) -> _Capture", "self: NativePaperPreparedEntry) -> _Capture").replace("_LEASES", "leases")
lease_type="dict[int, tuple[weakref.ReferenceType[NativePaperPreparedEntry], _Capture]]"
loan_type="weakref.WeakKeyDictionary[_EntryLoan, tuple[_Capture, _EntryPlanMetadata, object, _EntryPlanData, int, ReservationEvent]]"
claimed_type="dict[int, weakref.ReferenceType[NativePaperPreparedEntry]]"
prepare=full("_prepare_native_paper_entry",{"_LEASES":"leases"})
claim=full("_claim_native_paper_entry",{"_ENTRY_LOANS":"loans","_ENTRY_CLAIMED":"claimed","_ENTRY_STAGE_CLAIMED":"stages"})
check=full("_check_native_paper_entry",{"_ENTRY_LOANS":"loans"})
finish=full("_finish_native_paper_entry",{"_ENTRY_LOANS":"loans"})
builders={
 "lease":f"""def _build_prepared_capture(leases: {lease_type}) -> Callable[[NativePaperPreparedEntry], _Capture]:
{textwrap.indent(capture_text,'    ')}
    return _capture


def _build_prepared_observation(leases: {lease_type}) -> Callable[[RiskEngine, TradeIntent], AbstractAsyncContextManager[NativePaperPreparedEntry]]:
{textwrap.indent(prepare,'    ')}
    return _prepare_native_paper_entry


def _complete_prepared_registry() -> Callable[[RiskEngine, TradeIntent], AbstractAsyncContextManager[NativePaperPreparedEntry]]:
    # Values retain no prepared/strong Task; original weak retirement is unchanged.
    leases: {lease_type} = {{}}
    type.__setattr__(NativePaperPreparedEntry, "_capture", _build_prepared_capture(leases))
    return _build_prepared_observation(leases)


_prepare_native_paper_entry = _complete_prepared_registry()
del _complete_prepared_registry, _build_prepared_capture, _build_prepared_observation


""",
 "entry":f"""def _build_entry_claim(loans: {loan_type}, claimed: {claimed_type}, stages: weakref.WeakSet[object]) -> Callable[[NativePaperPreparedEntry, object], _EntryLoan]:
{textwrap.indent(claim,'    ')}
    return _claim_native_paper_entry


def _build_entry_check(loans: {loan_type}) -> Callable[..., _EntryLoan]:
{textwrap.indent(check,'    ')}
    return _check_native_paper_entry


def _build_entry_finish(loans: {loan_type}) -> Callable[[object], None]:
{textwrap.indent(finish,'    ')}
    return _finish_native_paper_entry


def _complete_entry_registries() -> tuple[Callable[[NativePaperPreparedEntry, object], _EntryLoan], Callable[..., _EntryLoan], Callable[[object], None]]:
    loans: {loan_type} = weakref.WeakKeyDictionary()
    claimed: {claimed_type} = {{}}
    stages: weakref.WeakSet[object] = weakref.WeakSet()
    return (_build_entry_claim(loans, claimed, stages), _build_entry_check(loans), _build_entry_finish(loans))


(_claim_native_paper_entry, _check_native_paper_entry, _finish_native_paper_entry) = _complete_entry_registries()
del _complete_entry_registries, _build_entry_claim, _build_entry_check, _build_entry_finish


"""}
edits=[]
# The class's declared type corresponds to the actual full function installed below.
edits.append((capture.lineno-1,capture.end_lineno,"    if TYPE_CHECKING:\n        def _capture(self) -> _Capture: ...\n"))
for name in ("_prepare_native_paper_entry","_claim_native_paper_entry","_check_native_paper_entry","_finish_native_paper_entry"):
 node=nodes[name];start=min([node.lineno]+[d.lineno for d in node.decorator_list])-1
 edits.append((start,node.end_lineno,""))
# Delete ONLY original raw registry declarations, preserving adjacent comments/body.
for node in tree.body:
 if isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name) and node.target.id in {"_LEASES","_ENTRY_LOANS","_ENTRY_CLAIMED","_ENTRY_STAGE_CLAIMED"}:
  edits.append((node.lineno-1,node.end_lineno,""))
for start,end,replacement in sorted(edits,reverse=True):lines[start:end]=[replacement]
value="".join(lines)
value=value.replace("    from collections.abc import AsyncIterator, Callable\n","    from collections.abc import AsyncIterator, Callable\n    from contextlib import AbstractAsyncContextManager\n")
value=value.replace("_PREPARED_SURFACE = _surface(NativePaperPreparedEntry)\n",builders["lease"]+"_PREPARED_SURFACE = _surface(NativePaperPreparedEntry)\n",1)
value=value.replace("_ENTRY_PLAN_METADATA_CHECK = _EntryPlanMetadata.check\n",builders["entry"]+"_ENTRY_PLAN_METADATA_CHECK = _EntryPlanMetadata.check\n",1)
# No imports/running of the product: parse/compile only.
ast.parse(value);compile(value,logical,"exec")
target=E/"candidate"/logical;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(value,encoding="utf-8",newline="\n")
print(json.dumps({"candidate":str(target),"sha256":hashlib.sha256(target.read_bytes()).hexdigest(),"status":"WIP_UNQUALIFIED_AUTHENTICATED_FN7_COUNTERPART_PENDING","registry_names_removed":all(name not in {n.id for n in ast.walk(ast.parse(value)) if isinstance(n,ast.Name)} for name in ("_LEASES","_ENTRY_LOANS","_ENTRY_CLAIMED","_ENTRY_STAGE_CLAIMED"))}))
