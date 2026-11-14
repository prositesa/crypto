from pathlib import Path
import ast,hashlib,json
E=Path(__file__).parent;W=Path(r'\\?\C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_716d3a0b-6d1-1')
logical='src/trader/adapters/binance/market_client.py';t=(E/'adapter-original'/logical).read_text(encoding='utf-8')
t=t.replace('from types import MappingProxyType','from types import FunctionType, MappingProxyType, MemberDescriptorType, MethodType, ModuleType',1).replace('from typing import Final','from typing import Any, Final',1)
t=t.replace('from collections.abc import Callable, Mapping','import sys\nfrom collections.abc import Callable, Mapping',1)
t=t.replace('    USD_M_FUNDING_HISTORY,\n','    USD_M_FUNDING_HISTORY,\n    USD_M_QUOTE_STATISTICS_24H,\n',1)
t=t.replace('    parse_usdm_funding_history,\n','    parse_usdm_funding_history,\n    parse_usdm_quote_statistics_24h,\n',1)
t=t.replace('    MarkPriceBatch,\n','    MarkPriceBatch,\n    QuoteStatistics24hObservation,\n',1).replace('    TradingSchedule,\n','    TradingSchedule,\n    UsdMQuoteStatistics24h,\n',1)
method='''    async def fetch_usdm_quote_statistics_24h_observed(
        self, *, symbol: str
    ) -> QuoteStatistics24hObservation:
        """One public symbol read with original exchange-window/body/page facts only."""
        endpoint = USD_M_QUOTE_STATISTICS_24H
        name = self._local(endpoint.name, lambda: _checked_symbol(symbol))
        parser = parse_usdm_quote_statistics_24h
        observation_kind = QuoteStatistics24hObservation
        verify, mono, whole, refusal = _quote_statistics_boundary(self)
        code, namespace, closure = verify.__code__, verify.__globals__, verify.__closure__
        cells = tuple(cell.cell_contents for cell in closure or ())
        defaults, keywords, any_true, paired = verify.__defaults__, verify.__kwdefaults__, any, zip
        observed = await self._get_observed(endpoint, ((SYMBOL_PARAM, name),))
        if (
            verify.__code__ is not code
            or verify.__globals__ is not namespace
            or verify.__closure__ is not closure
            or verify.__defaults__ is not defaults
            or verify.__kwdefaults__ is not keywords
            or any_true(
                cell.cell_contents is not original
                for cell, original in paired(closure or (), cells, strict=True)
            )
        ):
            raise refusal
        verify()
        statistics = whole(endpoint, lambda: parser(observed.payload, symbol=name))
        verify()
        accepted = mono()
        verify()
        result: QuoteStatistics24hObservation = whole(
            endpoint,
            lambda: observation_kind(
                statistics=statistics,
                body_available_mono_ns=observed.body_available_mono_ns,
                page_accepted_mono_ns=accepted,
                body_sha256=observed.body_sha256,
            ),
        )
        return result

'''
needle='    # -- the risk engine';idx=t.index(needle);t=t[:idx]+method+t[idx:]
# Reuse ONLY the previously authored metadata DATA algorithm, with no risk dependency,
# publication/registry or owner enrollment. Scope is this single statistics read.
p=W/'src/trader/risk/memory_store.py';m=p.read_text(encoding='utf-8');ls=m.splitlines(keepends=True);tree=ast.parse(m)
rename={'_owned_clock_callback_functions':'_quote_statistics_callback_functions','_capture_owned_clock_callbacks':'_capture_quote_statistics_callbacks','_require_owned_clock_callbacks':'_require_quote_statistics_callbacks'}
helpers=''
for n in tree.body:
 if isinstance(n,ast.FunctionDef)and n.name in rename:
  part=''.join(ls[n.lineno-1:n.end_lineno])
  for old,new in rename.items():part=part.replace(old,new)
  part=part.replace('InvalidCommit(', 'ValueError(').replace('owned Clock','quote statistics').replace('Only a real original constructor/bind\n    can retain it inside that producer\'s private weakly registered origin.','It is retained only for one existing\n    read and never issues a producer, native origin or publication.')
  if n.name=='_owned_clock_callback_functions':
   part=part.replace('    return tuple(functions)\n','''    pending = list(functions)
    seen: set[FunctionType] = set()
    while pending:
        operation = pending.pop()
        if operation in seen:
            continue
        seen.add(operation)
        candidates = tuple(operation.__globals__.get(name) for name in operation.__code__.co_names)
        candidates += tuple(cell.cell_contents for cell in operation.__closure__ or ())
        pending.extend(value for value in candidates if type(value) is FunctionType)
    return tuple(seen)
''')
  helpers+=part+'\n\n'
helpers+='''def _build_quote_statistics_verify(
    snapshots: tuple[tuple[Any, ...], ...], refusal: MarketRestError
) -> FunctionType:
    require = _require_quote_statistics_callbacks
    shape = (
        require.__code__, require.__globals__, require.__closure__,
        tuple(cell.cell_contents for cell in require.__closure__ or ()),
        require.__defaults__, require.__kwdefaults__,
    )
    scope, builtins_scope = require.__globals__, require.__builtins__
    operands = tuple(
        (name, name in scope, scope.get(name) if name in scope else builtins_scope.get(name))
        for name in require.__code__.co_names
    )
    any_true, paired, value_error = any, zip, ValueError

    def verify() -> None:
        if (
            require.__code__ is not shape[0]
            or require.__globals__ is not shape[1]
            or require.__closure__ is not shape[2]
            or require.__defaults__ is not shape[4]
            or require.__kwdefaults__ is not shape[5]
            or any_true(
                cell.cell_contents is not value
                for cell, value in paired(require.__closure__ or (), shape[3], strict=True)
            )
            or any_true(
                (name in scope) is not present
                or (scope.get(name) if present else builtins_scope.get(name)) is not value
                for name, present, value in operands
            )
        ):
            raise refusal
        try:
            for snapshot in snapshots:
                require(snapshot)
        except value_error:
            raise refusal from None

    if not isinstance(verify, FunctionType):
        raise ValueError("quote statistics definition metadata required")
    return verify


def _quote_statistics_boundary(
    client: BinanceMarketClient,
) -> tuple[FunctionType, Callable[[], int], Callable[..., Any], MarketRestError]:
    """One transient callback witness, never Clock/Source/financial authority."""
    clock, whole = client._clock, client._whole
    capture = _capture_quote_statistics_callbacks
    venue = ContractVenue.USD_M
    snapshots = (
        capture(client, (
            "_clock", "_client", "fetch_usdm_quote_statistics_24h_observed",
            "_get_observed", "_whole", "_fail", "_note_sample",
        )),
        capture(clock, ("monotonic_ns",)),
        capture(UsdMQuoteStatistics24h, ("__init__", "__post_init__")),
        capture(QuoteStatistics24hObservation, ("__init__", "__post_init__")),
        capture(ParseFailure, ("__init__", "__str__", "location", "reason")),
        capture(MarketRestError, ("__init__", "__str__")),
        capture(MarketRestFault, ("UNREADABLE",)),
        capture(MarketRestFault.UNREADABLE, ("_value_", "_name_", "__objclass__")),
        capture(ContractVenue, ("USD_M",)),
        capture(venue, ("_value_", "_name_", "__objclass__")),
    )
    refusal = MarketRestError(
        MarketRestFault.UNREADABLE,
        "usdm_quote_statistics_24h: original callback metadata changed",
    )
    verify = _build_quote_statistics_verify(snapshots, refusal)
    return verify, clock.monotonic_ns, whole, refusal


'''
# No module namespace lookup is needed; captured callable globals/operands are the real dictionaries.
t=t.replace('import sys\n','',1)
needle='# Defining-module originals for the concrete native funding owner.';idx=t.index(needle);t=t[:idx]+helpers+t[idx:]
(E/'adapter-candidate'/logical).write_text(t,encoding='utf-8',newline='\n')
# Export the real added parser consistently with the existing public parser table.
p=E/'adapter-candidate/src/trader/adapters/binance/parse_market_rest.py';text=p.read_text(encoding='utf-8')
if '    "parse_usdm_funding_history",'in text:text=text.replace('    "parse_usdm_funding_history",','    "parse_usdm_funding_history",\n    "parse_usdm_quote_statistics_24h",',1)
p.write_text(text,encoding='utf-8')
(E/'ADAPTER_WIP_STATUS.json').write_text(json.dumps({'state':'SOURCE3_AUTHORED_PENDING_STATIC_AND_REAL_LOOPBACK_CONTROL_AUTHORING','clock_callback_fence':'bounded metadata DATA copied/reused from actual existing snapshot algorithm, no risk import/registry; direct/transitive function operands captured; checker7shape validated before afterawait delegation','helper_names':list(rename.values())+['_build_quote_statistics_verify','_quote_statistics_boundary'],'Mypy':'HOLD','runtime':'UNRUN'},indent=2)+'\n',encoding='utf-8')
print('SOURCE3 authored WIP; no runtime/typing; helpers',list(rename.values())+['_build_quote_statistics_verify','_quote_statistics_boundary'])
