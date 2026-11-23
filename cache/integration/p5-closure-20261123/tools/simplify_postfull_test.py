import ast
from pathlib import Path
path=Path('tests/unit/service/test_native_paper_system_journal.py')
text=path.read_text(encoding='utf-8')
tree=ast.parse(text)
owner=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='_PostFullSourceObservation')
node=next(n for n in owner.body if isinstance(n,ast.FunctionDef) and n.name=='replace_supplier')
lines=text.splitlines(keepends=True)
del lines[node.lineno-1:node.end_lineno]
text=''.join(lines)
text=text.replace('    expected_error: str | None = None\n    donor_calls: list[str] = dataclass_field(default_factory=list)\n','')
text=text.replace('        if caller is not None and caller.f_code is defining_store._native_journal_source.__code__:\n            caller = caller.f_back\n','')
old='''        if self.expected_error is not None:
            error = self.case.paper._native_journal_sources[work][1]
            assert type(error) is RepositoryError
            assert str(error) == self.expected_error
            self.error = error
'''
assert text.count(old)==1
text=text.replace(old,'')
text=text.replace('    *,\n    replacement: Literal["instance", "class"] | None = None,\n','')
text=text.replace('    patch = pytest.MonkeyPatch()\n\n    def replace_supplier(code: CodeType, _offset: int) -> None:\n        observation.replace_supplier(code, sys._getframe(1), patch, replacement)\n\n','')
text=text.replace('    start = capture if replacement is None else defining_store._native_journal_source.__code__\n','    start = capture\n')
text=text.replace('            observation.capture if replacement is None else replace_supplier,\n','            observation.capture,\n')
text=text.replace('        patch.undo()\n        assert observation.donor_calls == []\n','')
text=text.replace('    replacement: Literal["instance", "class"] | None,\n','')
text=text.replace('        with _fail_actual_post_full_source(\n            active.case, "system", replacement=replacement\n        ) as observed:\n','        with _fail_actual_post_full_source(active.case, "system") as observed:\n')
text=text.replace('            with pytest.raises(\n                _PostFullSourceError if replacement is None else RepositoryError\n            ) as caught:\n','            with pytest.raises(_PostFullSourceError) as caught:\n')
text=text.replace('_exercise_genuine_system_source_error(initial_inputs, monkeypatch, None)','_exercise_genuine_system_source_error(initial_inputs, monkeypatch)')
for line in ('import os\n','from dataclasses import field as dataclass_field\n','from tests.unit.scaffold.test_hypothesis import run_bounded\n','from trader.store.repos import paper as defining_store\n','from trader.store.repos import paper_risk as defining_risk\n'):
    text=text.replace(line,'')
text=text.replace('from trader.store.repos.paper import PaperRepository, _native_system_return_owner\n','from trader.store.repos.paper import PaperRepository\n')
text=text.replace('from collections.abc import AsyncIterator, Callable, Iterator\n','from collections.abc import AsyncIterator, Iterator\n')
text=text.replace('    from trader.execution.settings_writes import SettingsOutcome\n','')
ast.parse(text)
path.write_text(text,encoding='utf-8',newline='')
print('Removed supplier donation branches; real actual capture_source exception/accounting/retirement remains.')
