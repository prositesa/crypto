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
 "lease":f"""def _build_prepared_capture(leases: {lease_type}, registry_current: object, registry_role: tuple[Any, ...]) -> Callable[[NativePaperPreparedEntry], _Capture]:
{textwrap.indent(capture_text,'    ')}
    return _capture


def _build_prepared_observation(leases: {lease_type}, registry_current: object, registry_role: tuple[Any, ...]) -> Callable[[RiskEngine, TradeIntent], AbstractAsyncContextManager[NativePaperPreparedEntry]]:
{textwrap.indent(prepare,'    ')}
    return _prepare_native_paper_entry


def _complete_prepared_registry(capture_builder: Callable[..., Any] = _build_prepared_capture, observation_builder: Callable[..., Any] = _build_prepared_observation) -> Callable[[RiskEngine, TradeIntent], AbstractAsyncContextManager[NativePaperPreparedEntry]]:
    # Values retain no prepared/strong Task; original weak retirement is unchanged.
    leases: {lease_type} = {{}}
    type.__setattr__(NativePaperPreparedEntry, "_capture", capture_builder(leases, _prepared_registry_current, _registry_current_role))
    return observation_builder(leases, _prepared_registry_current, _registry_current_role)


_prepare_native_paper_entry = _complete_prepared_registry()
del _complete_prepared_registry, _build_prepared_capture, _build_prepared_observation


""",
 "entry":f"""def _build_entry_claim(loans: {loan_type}, claimed: {claimed_type}, stages: weakref.WeakSet[object], registry_current: object, registry_role: tuple[Any, ...]) -> Callable[[NativePaperPreparedEntry, object], _EntryLoan]:
{textwrap.indent(claim,'    ')}
    return _claim_native_paper_entry


def _build_entry_check(loans: {loan_type}, registry_current: object, registry_role: tuple[Any, ...]) -> Callable[..., _EntryLoan]:
{textwrap.indent(check,'    ')}
    return _check_native_paper_entry


def _build_entry_finish(loans: {loan_type}, registry_current: object, registry_role: tuple[Any, ...]) -> Callable[[object], None]:
{textwrap.indent(finish,'    ')}
    return _finish_native_paper_entry


def _complete_entry_registries(claim_builder: Callable[..., Any] = _build_entry_claim, check_builder: Callable[..., Any] = _build_entry_check, finish_builder: Callable[..., Any] = _build_entry_finish) -> tuple[Callable[[NativePaperPreparedEntry, object], _EntryLoan], Callable[..., _EntryLoan], Callable[[object], None]]:
    loans: {loan_type} = weakref.WeakKeyDictionary()
    claimed: {claimed_type} = {{}}
    stages: weakref.WeakSet[object] = weakref.WeakSet()
    return (claim_builder(loans, claimed, stages, _prepared_registry_current, _registry_current_role), check_builder(loans, _prepared_registry_current, _registry_current_role), finish_builder(loans, _prepared_registry_current, _registry_current_role))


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

# Exact strengthening prefix: inspect actual callee before any callback invocation.
value=target.read_text(encoding="utf-8")
prefix="""    if (
        type(registry_current) is not FunctionType
        or registry_current is not registry_role[0]
        or registry_current.__code__ is not registry_role[1]
        or registry_current.__globals__ is not registry_role[2]
        or registry_current.__closure__ is not registry_role[3]
        or any(cell.cell_contents is not expected for cell, expected in zip(registry_role[3] or (), registry_role[4], strict=True))
        or registry_current.__defaults__ is not registry_role[5]
        or registry_current.__kwdefaults__ is not registry_role[6]
    ):
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
    registry_current()
"""
parsed=ast.parse(value);parts=value.splitlines(keepends=True)
edits=[]
for node in ast.walk(parsed):
 if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name in {"_capture","_prepare_native_paper_entry","_claim_native_paper_entry","_check_native_paper_entry","_finish_native_paper_entry"}:
  # Exclude the static TYPE_CHECKING signature.
  if len(node.body)==1 and isinstance(node.body[0],ast.Expr) and isinstance(node.body[0].value,ast.Constant) and node.body[0].value.value is Ellipsis:continue
  indent=" "*node.body[0].col_offset
  edits.append((node.body[0].lineno-1,textwrap.indent(textwrap.dedent(prefix),indent)))
for point,insert in sorted(edits,reverse=True):parts[point:point]=[insert]
value="".join(parts)
value=value.replace("        task = asyncio.current_task()\n        if task is None:\n            raise InvalidCommit(\"PAPER_PREPARATION_ACTUAL_TASK_REQUIRED\")\n", "        task = _prepared_original_task()\n",1)
target.write_text(value,encoding="utf-8",newline="\n")
print(json.dumps({"stage":"TASK_EXTRACTION_PLUS_INLINE_Fn7_PREFIX_WIP","sha256":hashlib.sha256(target.read_bytes()).hexdigest()}))
