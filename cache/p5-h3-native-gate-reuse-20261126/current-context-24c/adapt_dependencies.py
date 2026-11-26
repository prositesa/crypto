from pathlib import Path
import ast
import subprocess

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
BASE='c3ce67b4399faca2453dde6c544c482359682095'

def definition(raw, name):
    lines=raw.decode().splitlines(keepends=True)
    node=next(n for n in ast.parse(raw).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name==name)
    first=min([node.lineno,*[n.lineno for n in node.decorator_list]])-1
    return ''.join(lines[first:node.end_lineno])

p6=(OUT/'source-basis/scripts/linux_si9_root_control.py').read_bytes()
control=OUT/'candidate/scripts/linux_si9_root_control.py'
s=control.read_text(encoding='utf-8')
s=s.replace('from typing import Any, cast','from types import ModuleType\nfrom typing import Any, cast',1)
s=s.replace('                GATE_READ_HELPER,','                GATE_READ_HELPER,\n                "scripts/linux_trade_portal_data.py",',1)
at=s.index('def _role_gate_cohort(')
s=s[:at]+definition(p6,'_role_gate_data')+'\n\n\n'+s[at:]
old=definition(s.encode(),'_role_uid_preabsence')
s=s.replace(old,definition(p6,'_role_uid_preabsence'),1)
at=s.index('def _role_cleanup(')
s=s[:at]+definition(p6,'_role_gate_window_retire')+'\n\n\n'+s[at:]
s=s.replace('''def _role_cleanup(
    prefixes: _RolePrefixes | None,
    owner: _RoleChildren | None,
    descriptors: tuple[int, ...],
) -> list[str]:''','''def _role_cleanup(  # noqa: PLR0912 -- Original resources and fixed Gate DATA-window retirement.
    prefixes: _RolePrefixes | None,
    owner: _RoleChildren | None,
    descriptors: tuple[int, ...],
    window: Any = None,  # noqa: ANN401 -- Same retained original DATA-window owner.
) -> list[str]:''',1)
s=s.replace('''    cleanup = -1
    failure: OSError | ControlError | None = None
    removed: list[str] = []''','''    cleanup = -1
    failure: BaseException | None = None
    descendants_retired = False
    removed: list[str] = []''',1)
s=s.replace('''                owner.retire(cleanup)
            except (OSError, ControlError) as error:''','''                owner.retire(cleanup)
                descendants_retired = True
            except (OSError, ControlError) as error:''',1)
s=s.replace('''        try:
            _role_close((*descriptors, cleanup))
        except (OSError, ControlError) as error:
            failure = failure or error
    if failure is not None:
        raise ControlError("SBOX_ROLE_CLEANUP_UNCONFIRMED")''','''        if window is None:
            try:
                _role_close((*descriptors, cleanup))
            except (OSError, ControlError) as error:
                failure = failure or error
        else:
            window_failure = _role_gate_window_retire(
                window, descriptors, cleanup, descendants_retired=descendants_retired
            )
            failure = failure or window_failure
    if failure is not None:
        raise ControlError("SBOX_ROLE_CLEANUP_UNCONFIRMED")''',1)
s=s.replace('    gate_facts: dict[str, Any] = {}\n    directory = payload = -1','    gate_facts: dict[str, Any] = {}\n    window: Any = None\n    directory = payload = -1',1)
s=s.replace('''        prefixes = _RolePrefixes(metadata=metadata, gate_read=gate_read)

        def record_created''','''        prefixes = _RolePrefixes(metadata=metadata, gate_read=gate_read)
        if gate_read:
            data_window_module = _role_gate_data()
            data_window_module.retirement_capabilities()
            # Original P6 required CAP_CHOWN + CAP_KILL; the first is checked above.
            require(int(data_window_module._proc_fields(os.getpid())["CapEff"], 16) & (1 << 5))  # noqa: SLF001 -- Original fixed native CapEff fact, no Root approval from receipt DATA.
            _role_uid_preabsence(frozenset({1000, 1001, ROLE_UID}))
            window = data_window_module.DataWindow.fixed(sys.modules[__name__])
            _role_write(
                directory,
                data_window_module.BEFORE_NAME,
                data_window_module.canonical(window.before_record()),
                0o444,
                timer,
            )
            _role_uid_preabsence(frozenset({1000, 1001, ROLE_UID}))
            window.activate()

        def record_created''',1)
s=s.replace('''            removed = _role_cleanup(prefixes, owner, (payload, directory))
        finally:
            signals.close()''','''            if gate_read:
                primary = sys.exception()
                try:
                    removed = _role_cleanup(prefixes, owner, (payload, directory), window)
                except BaseException as cleanup_error:
                    if primary is not None:
                        primary.add_note("SBOX_GATE_RETIREMENT_UNCONFIRMED")
                        raise primary from cleanup_error
                    raise
            else:
                removed = _role_cleanup(prefixes, owner, (payload, directory))
        finally:
            signals.close()''',1)
s=s.replace('''    if gate_read:
        result.update(format=GATE_READ_FORMAT, case=GATE_READ_CASE, gate_read=gate_facts)''','''    if gate_read:
        require(window is not None)
        result.update(
            format=GATE_READ_FORMAT,
            case=GATE_READ_CASE,
            gate_read=gate_facts,
            data_window=window.report(),
        )''',1)
control.write_text(s,encoding='utf-8',newline='\n')

data='scripts/linux_trade_portal_data.py'
target=OUT/'candidate'/data
target.write_bytes((OUT/'source-basis'/data).read_bytes())

host=OUT/'candidate/scripts/linux_gate.py'
s=host.read_text(encoding='utf-8')
s=s.replace('''        if gate_read:
            try:
                Path("/run/trader-sbox").lstat()''','''        if gate_read:
            if scope.directory is None:
                raise InfraError("installed Gate scope retired")
            _root_role_module()._role_gate_data().prove_restored(scope.directory)  # noqa: SLF001 -- Same protected finished DATA helper; no Portal framework.
            try:
                Path("/run/trader-sbox").lstat()''',1)
needle='''class _InstalledRoleControl(Protocol):
'''
assert s.count(needle)==1
s=s.replace(needle,needle+'''    def _role_gate_data(self) -> Any: ...  # noqa: ANN401 -- Same dynamically loaded stdlib resource helper.

''',1)
portal=(OUT/'source-basis/scripts/linux_trade_portal_control.py').read_bytes()
validator=definition(portal,'valid_data_window').replace('def valid_data_window(', 'def _role_gate_valid_data_window(',1)
at=s.index('def root_role_findings(')
s=s[:at]+'''# Actual original external DATA-window receipt grammar constants.
DATA_ENTRY_LIMIT = 256
NAMESPACE_ID_FIELDS = 2


'''+validator+'\n\n\n'+s[at:]
s=s.replace('''    if gate_read:
        expected.update(
            format="linux-gate.root-control.sbox-installed-gate-read.v1",''','''    if gate_read:
        if not _role_gate_valid_data_window(report.get("data_window")):
            return failure
        expected["data_window"] = report["data_window"]
        expected.update(
            format="linux-gate.root-control.sbox-installed-gate-read.v1",''',1)
host.write_text(s,encoding='utf-8',newline='\n')

router='tests/unit/scaffold/test_linux_gate_router.py'
raw=subprocess.check_output(['git','show',BASE+':'+router],cwd=ROOT)
target=OUT/'before'/router
target.parent.mkdir(parents=True,exist_ok=True)
target.write_bytes(raw)
s=raw.decode()
needle='''    for command in ("router-inner", "router-clean", "router-role-inner"):
'''
at=s.index(needle,s.index('def test_the_router_commands_take_the_target_and_default_to_test('))
s=s[:at]+'''    gate_read = ["router-pytest", "--leg", "A", "--root-control", "sbox-installed-gate-read"]
    assert gate._router_job_of(parse([*gate_read, "--target", "test3"])) == RouterJob(
        "pytest", "A", (), "sbox-installed-gate-read", "test3"
    )
'''+s[at:]
target=OUT/'candidate'/router
target.write_text(s,encoding='utf-8',newline='\n')
print('Complete contextual Gate/Data/UID/own-FD cohort authored in CACHE; no tracked edits/runtime.')
