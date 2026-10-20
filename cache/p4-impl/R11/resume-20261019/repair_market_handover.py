from pathlib import Path
import ast,json,hashlib
base=Path('.cache/p4-impl/R11/resume-20261019')
receipt=json.loads((base/'market-source-callback-repair/receipt.json').read_text())
out=base/'market-source-handover-repair'
out.mkdir(exist_ok=False)
files=['src/trader/marketdata/supervisor.py','src/trader/marketdata/book_sync.py','src/trader/admin/ctl/market_source.py']
for f in files:
    data=Path(f).read_bytes();assert hashlib.sha256(data).hexdigest()==receipt['source_pins'][f]
    target=out/'before'/f;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
p=Path(files[0]);s=p.read_text(encoding='utf-8')
start=s.index('        parts.generations.commit(self.name, new.generation)',s.index('    async def _hand_over'))
end=s.index('        await self._retire(old)',start)
original=s[start:end]
wrapped='''        source_operation = self._s.source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.CONNECTION, (self.name,), "_LinkRunner._hand_over",
            control=MarketControlKind.SOURCE_REPLACED,
        )
        try:
'''+''.join('    '+line if line.strip() else line for line in original.splitlines(True))+'''            self._complete_source_connection(source_operation, new)
        except BaseException:
            self._s.source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._s.source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
'''
s=s[:start]+wrapped+s[end:];p.write_text(s,encoding='utf-8',newline='\n')
p=Path(files[1]);s=p.read_text(encoding='utf-8');node=next(n for n in ast.walk(ast.parse(s)) if isinstance(n,ast.FunctionDef) and n.name=='commit_generation')
lines=s.splitlines(True);body_start=node.body[1].lineno-1;body_end=node.end_lineno
original=''.join(lines[body_start:body_end])
wrapped='''        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.BOOK, ("*",), "BookSynchroniser.commit_generation",
            control=MarketControlKind.BOOK_UNAVAILABLE,
        )
        try:
'''+''.join('    '+line if line.strip() else line for line in original.splitlines(True))+'''        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
'''
s=''.join(lines[:body_start])+wrapped+''.join(lines[body_end:]);p.write_text(s,encoding='utf-8',newline='\n')
p=Path(files[2]);s=p.read_text(encoding='utf-8')
anchor='        "_LinkRunner._read_frame": ('
assert anchor in s
s=s.replace(anchor,'''        "_LinkRunner._hand_over": (ConnectionSupervisor, _SourceFamily.CONNECTION, "symbol", True),
'''+anchor)
anchor='        "BookSynchroniser._drop_link": ('
assert anchor in s
s=s.replace(anchor,'''        "BookSynchroniser.commit_generation": (BookSynchroniser, _SourceFamily.BOOK, "all", False),
'''+anchor)
p.write_text(s,encoding='utf-8',newline='\n')
for f in files:ast.parse(Path(f).read_text(encoding='utf-8'))
(out/'changes.json').write_text(json.dumps({'files':files,'runtime':False,'source_read_findings_only':True},indent=2))
