import ast
from pathlib import Path

root=Path(__file__).resolve().parents[1]
name='tests/unit/ctl/test_paper_fee_wiring.py';text=(root/name).read_text(encoding='utf-8')
t=ast.parse(text);ops=[]
for n in t.body:
    if isinstance(n,ast.FunctionDef) and n.name=='_original_fee_check_body':
        ops.append((n.lineno,n.end_lineno,'''def _original_fee_check_body() -> FunctionType:
    """Compatibility address for the normal fee check until its two callers move."""
    return PaperConfigurationOwner._check_fee_model
'''))
    if isinstance(n,ast.FunctionDef) and n.name=='_mutate_actual_fee_original':ops.append((n.lineno,n.end_lineno,''))
    if isinstance(n,ast.FunctionDef) and n.name=='_actual_producer_storage':
        ops.append((n.lineno,n.end_lineno,'''def _actual_producer_storage(owner: PaperConfigurationOwner) -> tuple[custody._NativeBinding, dict[str, object]]:
    binding = owner._binding
    assert binding is not None
    return binding, vars(binding.producer)
'''))
lines=text.splitlines(keepends=True)
for start,end,new in sorted(ops,reverse=True):lines[start-1:end]=[new.rstrip()+'\n' if new else '']
text=''.join(lines)
start=text.index('    lifecycle = [',text.index('def test_actual_finalized_builder_keeps_active_historical_fee_model'))
end=text.index('    activation = owner.capture().activation',start)
text=text[:start]+'''    # The actual finally ended its producer; the already installed model stays ACTIVE.
    assert not custody._binding_current(binding)
    assert owner.capture().availability is PaperConfigAvailability.ACTIVE
'''+text[end:]
# The enum is already imported by the caller's source module, not a new fixture.
text=text.replace('from trader_domain.paper_config import (','from trader_domain.paper_config import (\n    PaperConfigAvailability,')
ast.parse(text);(root/name).write_text(text,encoding='utf-8',newline='\n')

name='src/trader/risk/paper_config.py';text=(root/name).read_text(encoding='utf-8')
text=text.replace('def _binding_current(binding: _NativeBinding, *, retained_model: bool = False) -> bool:','def _binding_current(binding: _NativeBinding) -> bool:')
text=text.replace('    if retained_model:\n        return True\n','')
ast.parse(text);(root/name).write_text(text,encoding='utf-8',newline='\n')
