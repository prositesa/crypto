"""Build the authorized private two-path candidate from the exact accepted cache baseline."""
import ast
import hashlib
import json
from pathlib import Path

BASE=Path(__file__).resolve().parent
ROOT=Path('C:/Users/NSDAA/CRYPTO')
ORIGIN=BASE.parent/'atomic-writer-v1'
FILE='src/trader_safebox/vault/filevault.py'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
write=lambda p,v:p.write_bytes((json.dumps(v,indent=2)+'\n').encode())
grant=BASE.parent/'held-auth-reader-cache2-root-grant-v1.json'
assert read(grant)['status']=='ROOT_GRANT_PRIVATE_HELD_AUTH_EXTRACTION_CACHE2_SOURCE_STATIC_ONLY'
union=ORIGIN/'fresh-runtime-union-packet-01a16039.json'
assert sha(union)=='fa3583e9e79cf95bade7095ee7271f8dbf7f524958fc7d1e59b0423bf16cbe12'
pins=read(union)['source21_pins']
assert len(pins)==21 and pins[FILE]=='ecaa37a9387399d533733e5d88c644c36144858f0f87b45c146f5adc9874cca1'
assert all(sha(ORIGIN/'source'/p)==h for p,h in pins.items())
for name in ('baseline-source21','source'):
    folder=BASE/name
    assert not folder.exists()
    folder.mkdir()
    for rel in pins:
        target=folder/rel
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes((ORIGIN/'source'/rel).read_bytes())
write(BASE/'baseline21-pins.json',pins)
raw=(BASE/'source'/FILE).read_bytes()
text=raw.decode('utf-8')
lines=text.splitlines(keepends=True)
tree=ast.parse(raw)
function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_perform')
block=next(n for n in function.body if isinstance(n,ast.Try))
start=next(i for i,n in enumerate(block.body) if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='primary' and isinstance(n.value,ast.Constant) and n.value.value is True)
assert start==3 and len(block.body)>=8
tail_nodes=block.body[start+3:]
assert isinstance(tail_nodes[0],ast.Assign) and isinstance(tail_nodes[-1],ast.Return)
tail=''.join(lines[tail_nodes[0].lineno-1:tail_nodes[-1].end_lineno])
tail=''.join(line[4:] if line.startswith('    ') else line for line in tail.splitlines(keepends=True))
new_read='''def _read_authenticated_fd(
    fd: int, uid: int, keys: tuple[Subkeys, ...] | None, namespace: str | None
) -> tuple[str, _Opened | None]:
    """Read/authenticate borrowed fresh offset-zero FD; never close, seek or retry.

    This is the original read tail, not an authentication/flock capability API.
    Its caller owns the descriptor and ordinary syscall-error mapping; the
    adjacent open helper applies that original mapping exactly once. An owner
    must retain the same checked parent/lock/old FD through any later mutation.
    No latestness, clock, transformation, key lookup or nonce is supplied here.
    """
'''+tail+'\n\n'
new_open='''def _open_authenticated_at(
    parent_fd: int,
    uid: int,
    keys: tuple[Subkeys, ...] | None,
    namespace: str | None,
    fds: list[int],
) -> tuple[str, _Opened | None, int | None]:
    """Open fixed primary under a caller-held checked parent and retain its FD.

    Every returned FD is already in the caller-owned list, including refusals
    after open. This function closes neither that list nor borrowed handles.
    None means no FD was returned/registered, not no syscall effect. Private
    tuple/int facts confer no authentication, lock or publication authority.
    Ordinary handler failures and active controls propagate to owner cleanup.
    """
    fd: int | None = None
    primary = True
    try:
        fd = _acquire("vault.tv1", _FILE_FLAGS, fds, dir_fd=parent_fd)
        primary = False
        reason, answer = _read_authenticated_fd(fd, uid, keys, namespace)
        return reason, answer, fd
    except OSError as error:
        return _fs_reason(error, primary=primary), None, fd
    except Exception:  # noqa: BLE001 -- Original fixed storage refusal, without foreign detail.
        return "STORAGE", None, fd


'''
prefix=''.join(lines[function.lineno-1:block.body[start].lineno-1])
handlers=''.join(lines[block.handlers[0].lineno-1:function.end_lineno])
new_perform=prefix+handlers+'''    reason, answer, _ = _open_authenticated_at(parent, uid, keys, namespace, fds)
    return reason, answer
'''
# This noqa belongs to the declared changed function; it is now unnecessary.
new_perform=new_perform.replace('def _perform(  # noqa: PLR0911 -- Each fixed stage refusal remains explicit.','def _perform(',1)
old=''.join(lines[function.lineno-1:function.end_lineno])
assert text.count(old)==1
modified=text.replace(old,new_read+new_open+new_perform,1)
ast.parse(modified)
(BASE/'source'/FILE).write_bytes(modified.encode('utf-8'))
write(BASE/'source-preparation-v1.json',{'status':'SOURCE_CANDIDATE_ONLY_NEW_TEST_AND_STATICS_PENDING','grant_sha256':sha(grant),'original_union_sha256':sha(union),'baseline21_pins':pins,'candidate_filevault_sha256':sha(BASE/'source'/FILE),'declared_changes':'Only _perform extraction plus two private helpers. No new import, ordinary/control error mapping exactly once, helper call outside path handler to avoid catching errors raised by primary handlers twice.','source_delta_paths':[FILE,'tests/safebox/vault/test_held_index_auth.py'],'product_imports_collection_or_functional_execution':0,'actual_source_or_docs_memory_git_sync_changes':False})
print(json.dumps({'source_sha256':sha(BASE/'source'/FILE),'baseline_files':len(pins),'status':'SOURCE_PREPARED_TESTS_STATICS_PENDING'}))
