from pathlib import Path
import ast
import hashlib
import json
import re
import subprocess
import textwrap

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = Path(__file__).resolve().parent
BASE = 'c39ccbd355f1a3addbefb26d859b5259b7bc166a'
NAMES = ['tests/unit/service/test_default_paper_execution.py', 'tests/unit/service/test_default_paper_full_path.py']

def git(*args):
    return subprocess.run(['git','-C',str(ROOT),*args],capture_output=True,check=True).stdout

rows=[]
for name in NAMES:
    raw=git('show',BASE+':'+name)
    assert (ROOT/name).read_bytes().replace(b'\r\n',b'\n')==raw
    old=raw.decode()
    new=old
    if name.endswith('test_default_paper_execution.py'):
        node=next(n for n in ast.parse(old).body if isinstance(n,ast.AsyncFunctionDef) and n.name=='_leave_original_restart_row')
        lines=old.splitlines(keepends=True)
        block=''.join(lines[node.lineno-1:node.end_lineno])
        signature=block[:block.index('    retired:')]
        body=block[block.index('            await service.start_execution()'):block.index('    except BaseExceptionGroup as failure:')]
        tail=block[block.index('    assert retired is not None'):]
        replacement=signature+'''    retired: asyncio.CancelledError | None = None
    async with AsyncExitStack() as contexts:
        service, owner = await contexts.enter_async_context(
            _owner_case(directory, monkeypatch, declared=True, healthy_brain=True)
        )
'''+textwrap.indent(textwrap.dedent(body),'        ')+'''        with _actual_retirement_returns(service, owner) as returned:
            # Only original Service teardown may report this retained cancellation.
            with pytest.raises(asyncio.CancelledError) as closed:
                await contexts.aclose()
            retired = closed.value
'''+tail+'''
    assert [label for label, _value in returned] == [
        "execution",
        "hub",
        "contexts",
        "clock",
        "runtime",
    ]
    assert service._runtime_job is not None
    assert service._runtime_job.physical_reaped
    errors = prior_owner._closing.result()
    assert len(errors) == 1
    assert type(errors[0]) is asyncio.CancelledError
    assert returned[0][1] is errors
    retirement = service._retirement
    assert retirement is not None
    assert retirement.done()
    assert retirement.cancelled()
    # shield cancels its outer Future without consuming the inner Task's error.
    # This first result() retrieves the exact error; repeated reads need not do so.
    with pytest.raises(asyncio.CancelledError) as original:
        retirement.result()
    assert original.value is errors[0]
'''
        new=''.join(lines[:node.lineno-1])+replacement+''.join(lines[node.end_lineno:])
    ast.parse(new)
    for folder,text in [('before',old),('candidate',new)]:
        path=OUT/folder/name
        path.parent.mkdir(parents=True,exist_ok=True)
        assert not path.exists()
        path.write_text(text,encoding='utf-8',newline='\n')
    rows.append({'path':name,'before_sha256':hashlib.sha256(raw).hexdigest(),'candidate_sha256':hashlib.sha256(new.encode()).hexdigest(),'changed':old!=new})
stdout=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/receipts/DIAG-P5-POSITIVE-SIZE-c39ccb-FAILED5-B.stdout.txt')
raw=stdout.read_bytes();text=raw.decode();headers=list(re.finditer(r'^_+ (.+?) _+$',text,re.M))
failures=[]
for i,h in enumerate(headers):
    end=headers[i+1].start() if i+1<len(headers) else len(text)
    block=text[h.end():end]
    failures.append({'id':h[1],'character_span':[h.start(),end],'errors':[line[:400] for line in block.splitlines() if line.startswith(('E ','tests/'))]})
assert len(failures)==3
(OUT/'measured-failures.json').write_text(json.dumps({'base':BASE,'stdout':str(stdout),'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'result':'2PASS3FAIL/79.45s DIAG only; prior two positives unchanged and not rerun by author','archive_sha256':'3d55d1398774220bf76138d5628b187932ec98111fc8a57ddfbd331672b6a674','failures':failures},indent=2)+'\n',encoding='utf-8')
(OUT/'candidates.json').write_text(json.dumps({'base':BASE,'files':rows,'runtime':'UNRUN','product_edits':[],'IOC':'UNCHANGED real source boundary returned to Root'},indent=2)+'\n',encoding='utf-8')
print(json.dumps(rows,indent=2))
