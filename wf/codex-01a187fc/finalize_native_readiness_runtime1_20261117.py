from pathlib import Path
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
D = Path(r'\\?\C:\Users\NSDAA\CRYPTO\.cache\p6-full-closure\native-execution-prerequisites-20261107\native-paper-entry-preflight-v1\nonempty-recovery-v1\s0b-replay-index-v1\work-lifetime-refusal-v1\market-child\expiry-outcome\prewrite-stale-repair-v1\clock-publication-remedy-v1\genuine-native-paper-default-factory-r17-v1\default-bootstrap-b3-v1\constructive-birth4-v1\quote-statistics-route-preflight-v1\readiness-return-observer-r1-v1\integration-native-one-preparation-v1')
sha = lambda raw: hashlib.sha256(raw).hexdigest()
old = (D / 'run_native_readiness_one.py').read_bytes()
assert sha(old) == '4e5f16180a2a40ded10f24c33735b4b89a3e832e7559980d12f57dbaec6c4ce8'
old_part = "'prior_actual_candle68':'779a539a6d5a1baa14277f15b06900e99aad8d4996d90dfd4704b3c90c2e4cd6','prior_scope':'14PASS54FAIL retained; no full68 or54 replay; first same-Code ValueError has no branch by design'"
new_part = "'prior_actual_native3':'49f9b222d815e2d73d678568405e8a00d524dad02566e80e0df7a4c75ee62c77','prior_scope':'0PASS/firstENTRY FAILED+teardownERROR sameID/2UNRUN retained; only firstENTRY1 selected, no Factory6 replay; readiness output may be absent on PASS'"
text = old.decode('utf-8')
assert text.count(old_part) == 1
new = text.replace(old_part, new_part).encode('utf-8')
assert new.decode('utf-8').replace(new_part, old_part).encode('utf-8') == old
runner = D / 'run_native_readiness_one_r2.py'
with runner.open('xb') as file:
    file.write(new)
module = ast.parse(new.decode('utf-8'))
compile(module, str(runner), 'exec')
selection = next(ast.literal_eval(n.value) for n in module.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'SELECTORS' for t in n.targets))
assert selection == ('tests/unit/service/test_default_paper_execution.py::test_actual_service_primary_submit_has_original_answer_and_unchanged_parent',)
archive = D / 'archive_native_readiness_one.py'
raw = archive.read_bytes()
assert sha(raw) == '3cf8c8fdee9e7c9d162b105291729ebaf99875ca9414dae7abba9254392800db'
tree = ast.parse(raw.decode('utf-8'))
compile(tree, str(archive), 'exec')
parser = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'parse_readiness_line')
ns = {'ast': ast}
exec(compile(ast.Module(body=[parser], type_ignores=[]), '<stdlib-only-marker-parser>', 'exec'), ns)
parse = ns['parse_readiness_line']
assert parse("NATIVE_READINESS_RETURN (1, 0, (('READINESS', False, ('proof:USD_M',)),))")['seen'] == 1
assert parse('NATIVE_READINESS_RETURN (0, 0, ())')['rows'] == ()
assert parse("NATIVE_READINESS_RETURN (6, 2, (('READINESS', False, ()), ('READINESS', False, ()), ('INVALID_TYPE', None, ()), ('INVALID_FIELDS', None, ())))")['overflow'] == 2
for bad in ('NATIVE_READINESS_RETURN (1, 1, ())', "NATIVE_READINESS_RETURN (1, 0, (('READINESS', False, ('unknown',)),))", "NATIVE_READINESS_RETURN __import__('os').getcwd()"):
    if bad == 'NATIVE_READINESS_RETURN (1, 1, ())':
        assert parse(bad)['overflow'] == 1
        continue
    try:
        parse(bad)
    except (ValueError, AssertionError):
        pass
    else:
        raise AssertionError('invalid marker accepted')
proof = {'scope': 'one metadata START-dictionary correction only; all run/capture/selector algorithms unchanged', 'original_runner_sha256': sha(old), 'runner_sha256': sha(new), 'whole_raw_inverse': True, 'compile_pass': True, 'parser_stdlib_controls': 'PASS; valid/empty/overflow/unknown-category/nonliteral; never product imports', 'archive_sha256': sha(raw), 'prior_runner_proof': '5f8602dc7dcce6977b1294fa807b5fdbd60219726379ee5a61bb54e39154e17b', 'prior_archive_proof': 'd95fb07eddc9181bd69ec0a01508b70faf92c89814b88ef5af9bb3171dff413d', 'selectors': selection, 'request_absent': True}
integration = R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/native-readiness-return-observer1-integration-20261117-v1/SOURCE_INTEGRATION.json'
integration_raw = integration.read_bytes()
assert sha(integration_raw) == '86ef78776a8584a6503dead8da80a61ea01fbcc08e73bfb5580f7da09466912e'
receipt = json.loads(integration_raw)
proof.update({'integration_path': str(integration), 'integration_sha256': sha(integration_raw), 'source_head': receipt['source_head'], 'source_tree': receipt['source_tree'], 'runtime': 'UNRUN', 'retirement_after_archive_and_Root_release': True})
for name, value in [('NATIVE_RUNNER_R2_PROOF.json', proof), ('RUNTIME_FREEZE.json', {'runner_path': str(runner), 'runner_sha256': sha(new), 'archive_path': str(archive), 'archive_sha256': sha(raw), **proof})]:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8')
    with (D / name).open('xb') as file:
        file.write(encoded)
    print(name, sha(encoded))
print('RUNNER', sha(new), 'ARCHIVE', sha(raw))
