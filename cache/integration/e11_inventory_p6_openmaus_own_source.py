import ast
import fnmatch
import hashlib
import json
import subprocess
import tomllib
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/external-components-20261107/current-phase56/p6-openmausbot'
GH = 'C:/Program Files/GitHub CLI/gh.exe'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=R)

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

out = Q / 'OWN_SOURCE_FIXTURE_PROVENANCE_INVENTORY.json'
assert not out.exists()
main = git('rev-parse', 'HEAD').decode().strip()
pr = json.loads(subprocess.check_output([GH, 'pr', 'view', '48', '--repo', 'prositesa/crypto', '--json', 'headRefName,headRefOid,baseRefOid,state'], cwd=R))
subprocess.run(['git', 'cat-file', '-e', pr['headRefOid'] + '^{commit}'], cwd=R, check=True)
selected = ('src/trader_domain/brain_cli.py', 'src/trader_domain/brain_specs.py', 'src/trader_domain/brain_catalog.py', 'src/trader_harness/supervisor/runner.py', 'src/trader_harness/supervisor/env.py', 'src/trader_harness/supervisor/attest_client.py', 'src/trader_safebox/attestd/protocol.py', 'src/trader_safebox/attestd/server.py', 'src/trader_safebox/attestd/spawn_profile.py', 'src/trader_safebox/attestd/slots.py', 'src/trader_safebox/attestd/tool_watch.py', 'src/trader_safebox/attestd/call_fault_execution.py', 'src/trader_safebox/attestd/execution.py', 'src/trader_safebox/attestd/core_rpc.py', 'src/trader_safebox/attestd/data/deciders.toml')
test_patterns = ('tests/unit/brain/test_cli_parsers*.py', 'tests/unit/brain/test_specs*.py', 'tests/unit/brain/test_fixture_conformance.py', 'tests/unit/brain/test_runner.py', 'tests/unit/brain/test_env.py', 'tests/unit/brain/test_attest_client.py', 'tests/safebox/attestd/test_*.py')
records: dict[str, object] = {}
for label, revision in (('canonical_main', main), ('delivered_PR48', pr['headRefOid'])):
    paths = set(git('ls-tree', '-r', '--name-only', revision).decode('utf-8').splitlines())
    wanted = set(selected) | {p for p in paths if any(fnmatch.fnmatchcase(p, pattern) for pattern in test_patterns)}
    files: dict[str, object] = {}
    for path in sorted(wanted):
        if path not in paths:
            files[path] = {'status': 'ABSENT_FROM_THIS_GIT_TREE_NOT_AN_EMPTY_IMPLEMENTATION'}
            continue
        raw = git('show', revision + ':' + path)
        item: dict[str, object] = {'sha256': sha(raw), 'bytes': len(raw)}
        if path.endswith('.py'):
            parsed = ast.parse(raw.decode('utf-8'))
            item['functions'] = [{'name': n.name, 'line': n.lineno, 'end_line': n.end_lineno, 'kind': type(n).__name__, 'ast_sha256': sha(ast.dump(n, include_attributes=False).encode('utf-8'))} for n in ast.walk(parsed) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            if path.endswith('/brain_specs.py'):
                item['version_pins'] = {n.target.id: n.value.value for n in parsed.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id.endswith('_VERSION_PIN') and isinstance(n.value, ast.Constant)}
                mapping = next(n for n in parsed.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == 'SPECS')
                assert isinstance(mapping.value, ast.Call) and isinstance(mapping.value.args[0], ast.Dict)
                item['runnable_spec_keys'] = [ast.unparse(k) for k in mapping.value.args[0].keys]
        else:
            parsed_toml = tomllib.loads(raw.decode('utf-8'))
            item['profiles'] = [{k: row[k] for k in ('provider', 'version', 'runner_uid', 'cli_uid', 'tree_sha256')} for row in parsed_toml['profiles']]
        files[path] = item
    corpus: list[dict[str, object]] = []
    for path in sorted(p for p in paths if p.startswith('tests/fixtures/brain/') and p.endswith('.json')):
        raw = git('show', revision + ':' + path)
        fixture = json.loads(raw)
        row = {key: fixture.get(key) for key in ('scenario', 'provider', 'title', 'provenance', 'source', 'derivation', 'redactions', 'not_applicable') if key in fixture}
        row.update({'path': path, 'sha256': sha(raw), 'input_kind': fixture.get('input', {}).get('kind'), 'expected_reason': fixture.get('expect', {}).get('reason')})
        corpus.append(row)
    counts = Counter((str(row.get('provider')), str(row.get('provenance'))) for row in corpus)
    records[label] = {'head': revision, 'files': files, 'fixture_metadata_only': corpus, 'fixture_provenance_counts': [{'provider': p, 'provenance': kind, 'count': count} for (p, kind), count in sorted(counts.items())]}

readme_paths = ('.cache/brain-design/captures/claude/README.md', '.cache/brain-design/captures/agy/README.md', '.cache/brain-design/captures/codex/README.md', '.cache/brain-design/captures/grok/README.md')
readmes = {p: {'sha256': sha((R / p).read_bytes()), 'qualification': 'Existing sanitized O2 provenance README; historical narrative, reconcile against later named fixture/capture records. No credential/session file accessed.'} for p in readme_paths}
facts = {'utc': datetime.now(timezone.utc).isoformat(), 'authority': 'EXTERNAL-COMPONENTS-20261107 / actual brainPLAN48baab / Root team currentP6 reference owner; Claude integration-only.', 'main_head_at_start': main, 'main_head_at_end': git('rev-parse', 'HEAD').decode().strip(), 'pr48_at_read': pr, 'trees': records, 'capture_provenance_readmes': readmes, 'analysis': {'path': '.cache/claude-85437152/openmausbot-20261107/ANALYSIS.md', 'sha256': sha((R / '.cache/claude-85437152/openmausbot-20261107/ANALYSIS.md').read_bytes()), 'grade': 'THIRDPARTY_VENDOR_BEHAVIOR_ONLY_NOT_OUR_CAPTURE'}, 'limits': 'Static immutable own Git object/AST/TOML/sanitized fixture metadata only. No import of project or upstream, tests/native/CLI/sign-in/credential/network capture/package install/source edit. Test existence and CAPTURED corpus metadata are not native runtime/UID/IMAGE acceptance. Missing main source is explicitly compared with delivered PR48; no false gap from unmerged source.'}
out.write_text(json.dumps(facts, indent=2) + '\n', encoding='utf-8')
print('INVENTORY_SHA256', sha(out.read_bytes()))
for label, value in records.items():
    print(label, value['head'], 'fixture_count', len(value['fixture_metadata_only']))
    print('PINS', value['files']['src/trader_domain/brain_specs.py'].get('version_pins'))
    print('PROVENANCE', json.dumps(value['fixture_provenance_counts']))
