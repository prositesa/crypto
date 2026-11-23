import ast
from pathlib import Path
path=Path('tests/unit/service/test_native_paper_system_journal.py')
text=path.read_text(encoding='utf-8')
anchor='\ndef _assert_actual_setting_history(\n'
assert text.count(anchor)==1
helper='''
@asynccontextmanager
async def _live_setting_peer(actual: _ActualSettingChain) -> AsyncIterator[None]:
    """Keep the actual loopback exchange live during the positive setting operation."""
    case = actual.original.active.case
    await actor_cases._resume_declared_peer(actual.original)
    try:
        yield
    finally:
        case.peer_quiet[0] = True
        case.peer_emitting[0] = False

'''
text=text.replace(anchor,'\n'+helper+anchor,1)
old='''            await actor_cases._resume_declared_peer(original)
            try:
'''
assert text.count(old)==1
text=text.replace(old,'            async with _live_setting_peer(actual):\n',1)
old='''            finally:
                active.case.peer_quiet[0] = True
                active.case.peer_emitting[0] = False
            assert result.verdict is SettingsVerdict.READY
'''
assert text.count(old)==1
text=text.replace(old,'            assert result.verdict is SettingsVerdict.READY\n',1)
ast.parse(text)
path.write_text(text,encoding='utf-8',newline='')
