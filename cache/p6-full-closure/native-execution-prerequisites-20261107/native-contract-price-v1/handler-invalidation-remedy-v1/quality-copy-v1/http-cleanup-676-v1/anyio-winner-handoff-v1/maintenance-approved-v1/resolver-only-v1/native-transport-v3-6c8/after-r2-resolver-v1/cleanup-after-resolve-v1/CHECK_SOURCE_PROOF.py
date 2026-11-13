"""Read/AST-only cleanup source proof. Never executes caller/library/native functions."""
from pathlib import Path
from hashlib import sha256
from datetime import datetime, timezone
import ast
import copy
import json

R = Path(r'\\?\C:\Users\NSDAA\CRYPTO')
B = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8'
E = B / 'after-r2-resolver-v1/cleanup-after-resolve-v1'


def dump(node):
    return ast.dump(node, include_attributes=False)


def calls(tree, owner, name):
    return [n for n in ast.walk(tree) if isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)
            and n.func.value.id == owner and n.func.attr == name]


def main():
    old = (E / 'ORIGINAL_F3_RESOLVE_BEFORE.py.txt').read_bytes()
    new = (E / 'run_anyio_after_r2_cleanup_once_20261113.py').read_bytes()
    assert sha256(old).hexdigest() == 'f3a0f927e90d1f99096f6cd66a46ef3762cfa02d0c289a194b1bcad88f22cf49'
    assert sha256(new).hexdigest() == 'aa4a84214780c322718fa0f0a68c362837f8c3b81c633c93c1de305e6a1ca365'
    a = ast.parse(old.decode('utf-8'))
    z = ast.parse(new.decode('utf-8'))
    r2 = ast.parse((E / 'ORIGINAL_R2_TERMINAL_BEFORE.py.txt').read_text(encoding='utf-8'))
    fa = {n.name: n for n in a.body if isinstance(n, ast.FunctionDef)}
    fz = {n.name: n for n in z.body if isinstance(n, ast.FunctionDef)}
    exact = []
    for name in ('io', 'digest', 'put', 'json_bytes'):
        assert dump(fa[name]) == dump(fz[name]), name
        exact.append(name)
    api = []
    for owner, name in [('cli', 'Host'), ('cli', 'make_context'), ('cli', 'held_lock'),
                        ('cli', 'ssh_argv'), ('cli', 'openssh_tool'), ('cli', 'load_manifest'),
                        ('host', 'original_cli')]:
        x, y = calls(a, owner, name), calls(z, owner, name)
        assert len(x) == len(y) == 1 and dump(x[0]) == dump(y[0]), (owner, name)
        api.append(owner + '.' + name)
    for owner, name, before, after in [('ctx', 'runner', 660.0, 120.0),
                                       ('cli', 'quote_argv', 'resolve', 'cleanup')]:
        x, y = calls(a, owner, name), calls(z, owner, name)
        assert len(x) == len(y) == 1
        restored = copy.deepcopy(y[0])
        hits = 0
        for node in ast.walk(restored):
            if isinstance(node, ast.Constant) and type(node.value) is type(after) and node.value == after:
                node.value = before
                hits += 1
        assert hits == 1 and dump(restored) == dump(x[0])
        api.append(owner + '.' + name + ' EXACT_AFTER_SINGLE_LITERAL_INVERSE')
    handlers = []
    for marker in ('capture_failure_type', 'source_pin_failure_type', 'terminal_capture_failure_type'):
        selected = [[n for n in ast.walk(t) if isinstance(n, ast.ExceptHandler)
                     and any(isinstance(c, ast.Constant) and c.value == marker for c in ast.walk(n))]
                    for t in (a, z, r2)]
        assert all(len(part) == 1 for part in selected)
        assert len({dump(part[0]) for part in selected}) == 1
        handlers.append(marker)
    def primary(t):
        return [n for n in ast.walk(t) if isinstance(n, ast.ExceptHandler)
                and any(isinstance(c, ast.Assign) and isinstance(c.value, ast.Name)
                        and c.value.id == 'failure' and any(isinstance(k, ast.Name)
                        and k.id == 'operation_failure' for k in c.targets) for c in n.body)]
    selected = [primary(t) for t in (a, z, r2)]
    assert all(len(part) == 1 for part in selected) and len({dump(part[0]) for part in selected}) == 1
    handlers.append('operation_failure')
    selected = [[n for n in ast.walk(t) if isinstance(n, ast.If)
                 and isinstance(n.test, ast.Compare) and isinstance(n.test.left, ast.Name)
                 and n.test.left.id == 'operation_failure' and len(n.body) == 1
                 and isinstance(n.body[0], ast.Raise)] for t in (a, z, r2)]
    assert all(len(part) == 1 for part in selected) and len({dump(part[0]) for part in selected}) == 1
    projection_raw = (E / 'WHOLE_BYTE_PROJECTION.json').read_bytes()
    projection = json.loads(projection_raw)
    text = new.decode('utf-8')
    cursor, rebuilt = 0, []
    for edit in projection['inverse_edits']:
        start, end = edit['candidate_start'], edit['candidate_end']
        assert start >= cursor and text[start:end] == edit['candidate']
        rebuilt.extend((text[cursor:start], edit['original']))
        cursor = end
    rebuilt.append(text[cursor:])
    assert ''.join(rebuilt).encode('utf-8') == old
    library_calls = [n.func.attr for n in ast.walk(fz['r2_inputs']) if isinstance(n, ast.Call)
                     and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)
                     and n.func.value.id == 'library']
    assert library_calls == ['r2_inputs', 'release_inputs']
    original_binding_writes = []
    for node in ast.walk(z):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, (ast.AnnAssign, ast.AugAssign)) else []
        for target in targets:
            if any(isinstance(c, ast.Attribute) and isinstance(c.value, ast.Name)
                   and c.value.id == 'library' and c.attr != '__file__' for c in ast.walk(target)):
                original_binding_writes.append(node.lineno)
    assert original_binding_writes == []
    for name in ('required_binding', 'validate_cleanup_report'):
        assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                       and n.func.attr in {'open', 'read_bytes', 'read_text', 'write_bytes',
                                          'write_text', 'runner', 'run', 'unlink', 'rmdir'}
                       for n in ast.walk(fz[name]))
    originals = {
        'ORIGINAL_C0E_NATIVE_BEFORE.py.txt': (B / 'native_maintenance_DRAFT.py', 'c0e49f4afe71c9fd934b94be3419581da9a35eaf38dec7ff767d7e6ea1909084'),
        'ORIGINAL_R2_HOST_BEFORE.py.txt': (B / 'original-deploy-r2-v1/transport_host_R2_DRAFT.py', '9283139c561a0264aaab680cdc1059e8161945799d25e1a6cdf4c346f64fc0fd'),
        'ORIGINAL_CLI_BEFORE.py.txt': (R / '.claude/worktrees/run-p6-longpath-c186-pg/scripts/sync_state.py', 'ba251eee7f9d262899cdca42d5a8af49b377c2df12087f7989f9b1c5a957a6d9'),
        'ORIGINAL_F3_RESOLVE_BEFORE.py.txt': (R / '_wf/codex-01a187fc/run_anyio_after_r2_resolve_once_20261113.py', 'f3a0f927e90d1f99096f6cd66a46ef3762cfa02d0c289a194b1bcad88f22cf49'),
    }
    for name, (path, expected) in originals.items():
        assert path.read_bytes() == (E / name).read_bytes()
        assert sha256(path.read_bytes()).hexdigest() == expected
    result = {
        'format': 'root.anyio-after-resolve-cleanup-source-proof.v1',
        'utc': datetime.now(timezone.utc).isoformat(),
        'status': 'PASS_SOURCE_ONLY_NOT_DISPATCH_OR_NATIVE_QUALIFICATION',
        'candidate_sha256': sha256(new).hexdigest(), 'candidate_bytes': len(new),
        'exact_original_f3_function_AST': exact, 'original_API_call_AST': api,
        'original_R2_and_f3_failure_handler_AST_exact': handlers,
        'final_original_operation_rethrow_AST_exact': True,
        'original_remote_request_count': len(calls(z, 'ctx', 'runner')),
        'remote_mode': 'cleanup', 'remote_timeout_seconds': 120,
        'readonly_f3_library_calls': library_calls, 'readonly_f3_run_called': False,
        'readonly_f3_original_binding_writes': original_binding_writes,
        'pure_binding_and_report_parser_no_IO': True,
        'whole_byte_inverse_reconstructs_f3': True,
        'whole_byte_projection_sha256': sha256(projection_raw).hexdigest(),
        'original_native_helper_Host_CLI_f3_bytes_exact_current': True,
        'native_cleanup_semantics': 'Pinned C0e cleanup353/run407: full original IDs, namespace census, runner reopen/fstat/flock before unlink, reverse10files+6dirs, data_current+absentTASK before status; any close error PARTIAL_HOLD',
        'Root_release_ACK_intent_native_or_tests_executed': False,
        'prior_C186': 'UNKNOWN_INTERRUPTED_NO_TERMINAL_CAPTURE_UNCHANGED',
        'ordinary_dot3_window': 'ROOT_EXCLUSIVE_HOLD_REMAINS',
        'prior_proof_failure_preserved': 'PROOF1_FAILURE.json',
    }
    raw = (json.dumps(result, sort_keys=True, indent=2) + '\n').encode('utf-8')
    with (E / 'SOURCE_PROOF.json').open('xb') as output:
        output.write(raw)
    print('SOURCE_PROOF_SHA256', sha256(raw).hexdigest())


if __name__ == '__main__':
    main()
