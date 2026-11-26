from pathlib import Path
import ast

OUT=Path(__file__).resolve().parent
BASE=OUT/'candidate/tests/integration/execution'
for path in BASE.glob('h2_simulation_*.py'):
    text=path.read_text(encoding='utf-8');lines=text.splitlines(keepends=True)
    nodes=[n for n in ast.walk(ast.parse(text)) if isinstance(n,ast.Assert) and isinstance(n.test,ast.BoolOp) and isinstance(n.test.op,ast.And) and n.msg is None]
    for node in sorted(nodes,key=lambda n:n.lineno,reverse=True):
        indent=' '*node.col_offset
        replacement=''.join(indent+'assert '+ast.unparse(part)+'\n' for part in node.test.values)
        lines[node.lineno-1:node.end_lineno]=[replacement]
    path.write_text(''.join(lines),encoding='utf-8',newline='\n')
path=BASE/'h2_simulation_child.py';text=path.read_text()
text=text.replace('from typing import NoReturn, cast','from typing import TYPE_CHECKING, NoReturn, cast')
text=text.replace('from trader_domain.venue_ports import VenueWrites  # noqa: E402','if TYPE_CHECKING:\n    from trader_domain.venue_ports import VenueWrites')
text=text.replace('    print(json.dumps(document, sort_keys=True), flush=True)','    sys.stdout.write(json.dumps(document, sort_keys=True) + "\\n")\n    sys.stdout.flush()')
text=text.replace('        print(f"READY {os.getpid()}", flush=True)','        ready()')
at=text.index('\n\ndef snapshot(')
text=text[:at]+'''\n\ndef ready() -> None:
    sys.stdout.write(f"READY {os.getpid()}\\n")
    sys.stdout.flush()
'''+text[at:]
path.write_text(text,encoding='utf-8',newline='\n')
path=BASE/'h2_simulation_campaign.py';text=path.read_text()
text=text.replace('import ParentSimulation, WAIT_S','import WAIT_S, ParentSimulation')
start=text.index('            venue.arm(')
end=text.index('            if own["state"] == "SENT":',start)
block=text[start:end]
block='\n'.join(line[8:] if line.startswith('        ') else line for line in block.split('\n'))
for line in [
    '        assert len(current) == cycle + 1\n',
    "        assert set(current) == {*previous, intent_id}\n",
    '        assert all(current[key] == value for key, value in previous.items())\n',
    '        if db_identity is None:\n            db_identity = (identity.st_dev, identity.st_ino)\n',
    '        assert (identity.st_dev, identity.st_ino) == db_identity\n',
    '        killed.append(first.real_pid)\n',
]:
    assert line in block,line
    block=block.replace(line,'',1)
block=block.replace('    finally:\n        first.dispose()\n        venue.release.set()', '''    finally:
        first.dispose()
        venue.release.set()
        if point is CrashPoint.CP2B:
            assert venue.held_reply_retired.wait(WAIT_S)
    return before, first.real_pid, (identity.st_dev, identity.st_ino)''',1)
helper='''def _kill(
    core: Path, venue: ParentSimulation, point: CrashPoint | None, serial: int, boot: str
) -> tuple[dict[str, object], int, tuple[int, int]]:
    database = core / "core.db"
'''+block+'\n\n'
text=text[:start]+'''            before, pid, identity = _kill(core, venue, point, serial, boot)
            killed.append(pid)
            if db_identity is None:
                db_identity = identity
            assert identity == db_identity
            current = _rows(before)
            intent_id = sim_entry(serial)[0].intent_id
            assert len(current) == cycle + 1
            assert set(current) == {*previous, intent_id}
            assert all(current[key] == value for key, value in previous.items())
            own = current[intent_id]
'''+text[end:]
start=text.index('def run_original_simulation_campaign(')
text=text[:start]+helper+text[start:]
text=text.replace('            rows_before = len(venue.snapshot())\n','')
# _kill needs the pre-write count, held only inside that actual child boundary.
text=text.replace('    database = core / "core.db"\n    venue.arm(', '    database = core / "core.db"\n    rows_before = len(venue.snapshot())\n    venue.arm(',1)
start=text.index('            log = venue.log_path.read_bytes()')
end=text.index('            schedule.append(',start)
block=text[start:end]
block='\n'.join(line[8:] if line.startswith('        ') else line for line in block.split('\n'))
helper='''def _assert_log(venue: ParentSimulation, prefix: bytes) -> None:
'''+block+'\n\n'
text=text[:start]+'            _assert_log(venue, prefix)\n'+text[end:]
start=text.index('def run_original_simulation_campaign(')
text=text[:start]+helper+text[start:]
text=text.replace('        print(\n', '        sys.stdout.write(\n',1)
text=text.replace('                sort_keys=True,\n            )\n        )','                sort_keys=True,\n            ) + "\\n"\n        )',1)
path.write_text(text,encoding='utf-8',newline='\n')
prep=OUT/'prepare.py';prep.write_text(prep.read_text().replace("RUN=OUT/'static01'", "RUN=OUT/'static02'"),encoding='utf-8',newline='\n')
