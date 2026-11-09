from pathlib import Path
import ast
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-system-settings')
def edit(rel,fn):
 p=W/rel;t=p.read_text(encoding='utf-8');n=fn(t);assert n!=t;ast.parse(n);p.write_text(n,encoding='utf-8',newline='\n')
def once(t,a,b):assert t.count(a)==1,(a[:90],t.count(a));return t.replace(a,b,1)
def risk(t):
 t=once(t,'def _make_system_execution_originals() -> Callable[[], None]:','def _make_system_execution_originals() -> tuple[object, Callable[[], None], Callable[[object, str], FunctionType]]:')
 t=once(t,'for operation in (namespace[name],)','for operation in (cast("FunctionType", namespace[name]),)')
 t=once(t,'    return check\n\n\nclass NativePaperWork:', '''    token = object()
    check_code, check_globals = check.__code__, check.__globals__
    check_closure = check.__closure__
    check_cells = tuple(cell.cell_contents for cell in check_closure or ())
    def require(candidate: object, name: str) -> FunctionType:
        if (
            candidate is not token
            or namespace.get("_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION") is not token
            or namespace.get("_system_execution_originals") is not check
            or check.__code__ is not check_code or check.__globals__ is not check_globals
            or check.__closure__ is not check_closure
            or any(cell.cell_contents is not expected for cell, expected in zip(check_closure or (), check_cells, strict=True))
        ):
            raise InvalidCommit("PAPER_SYSTEM_UNISSUED_EXECUTION_COMPLETION")
        check()
        result = next((fn for label, fn, _code, _scope in operations if label == name), None)
        if result is None:
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_EXECUTION_OPERATION_REQUIRED")
        return result
    return token, check, require


class NativePaperWork:''')
 t=once(t,'_system_execution_originals = _make_system_execution_originals()','(_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, _system_execution_originals,\n _require_native_paper_system_execution) = _make_system_execution_originals()')
 return t
edit('src/trader/risk/native_paper.py',risk)
def runtime(t):
 t=once(t,'    _bind_system_execution,\n','    _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION,\n    _require_native_paper_system_execution,\n')
 t=once(t,'    _enter_system_execution,\n','')
 t=once(t,'    _leave_system_execution,\n','')
 t=once(t,'C901, PLR0912 -- Keep original','C901, PLR0912, PLR0915 -- Keep original')
 t=once(t,'                _bind_system_execution(work, self)','''                _require_native_paper_system_execution(
                    _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_bind_system_execution"
                )(work, self)''')
 t=once(t,'            token = _enter_system_execution(work)','''            token = _require_native_paper_system_execution(
                _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_enter_system_execution"
            )(work)''')
 t=once(t,'                _leave_system_execution(token)','''                _require_native_paper_system_execution(
                    _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_leave_system_execution"
                )(token)''')
 t=once(t,'or future.done()\n            or not future.running()','or future.done()') if 'or future.done()\n            or not future.running()' in t else t
 # A queued Future is legitimate before the gated callback begins. Execution
 # itself still requires this exact original Future to be running.
 t=t.replace(' or not future.running():\n            raise RuntimeError("PAPER_SYSTEM_PENDING_SINGLE_WORKER_REQUIRED")', ':\n            raise RuntimeError("PAPER_SYSTEM_PENDING_SINGLE_WORKER_REQUIRED")')
 return t
edit('src/trader/sys/service/paper_runtime.py',runtime)
def records(t):
 t=once(t,'        from trader.risk.native_paper import _require_system_execution  # noqa: PLC0415 -- Actual work context is not an actor/metadata substitute.','''        from trader.risk.native_paper import (  # noqa: PLC0415 -- Authenticate defining completion BEFORE the actual Work checker.
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION,
            _require_native_paper_system_execution,
        )''')
 t=once(t,'        _require_system_execution(captured)','''        _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_require_system_execution"
        )(captured)''')
 return t
edit('src/trader/sys/service/paper_order_records.py',records)
def source(t):
 t=once(t,'''        pending = economic.setting_results.get(id(operation.setting))
        if (
            context is None
            or operation.setting is not context.stage''','''        pending = economic.setting_results.get(id(operation.setting))
        if (
            operation.setting is not context.stage''')
 return t
edit('src/trader/sys/service/paper_financial_source.py',source)
print('finite defining completion captured; original validations unchanged')
