"""Clone the validated scratch harness; only build/compile cache scripts, never run them."""
import ast
import copy
import hashlib
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent
BASE = OUT.parent / 'harness-v2-scratch-only'
ROOT = OUT.parents[3]
ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY'
PROPOSAL = OUT.parent / 'packs/mv01-proposal'
MANIFEST = json.loads((ARCHIVE / 'manifest.json').read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('ascii')


def save(name, value):
    target = OUT / name
    with target.open('xb') as stream:
        stream.write(encoded(value))


def replace(text, old, new):
    assert text.count(old) == 1, (old[:100], text.count(old))
    return text.replace(old, new, 1)


def function(text, name, replacement):
    node, = [node for node in ast.parse(text).body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name]
    lines = text.splitlines(keepends=True)
    return ''.join(lines[:node.lineno - 1]) + replacement.rstrip() + '\n' + ''.join(lines[node.end_lineno:])


scripts = {name: (BASE/name).read_text(encoding='utf-8') for name in ('common.py','host.py','inner.py','fresh_pytest.py')}
base_pins = {name: sha((BASE/name).read_bytes()) for name in scripts}
common = replace(scripts['common.py'], 'SCHEMA = "h4-pack-v1"', 'SCHEMA = "h4-create-source-pack-v1"')
common = function(common, 'validate_pack', '''
CREATE_PATH = "src/trader_domain/scratch_mv0.py"
SCANNER_PATH = "tests/architecture/test_venue_static.py"
SCANNER_TEST = SCANNER_PATH + "::test_every_binary_branch_over_the_segments_is_listed_and_guarded"


def create_bytes(row: dict) -> bytes:
    application = row["application"]
    candidate = application["new"].encode("utf-8")
    if sha(candidate) != row["candidate_mutant_sha256"]:
        raise ValueError("Sealed new-source candidate hash differs")
    # No syntax-error acceptance and no execution/import of this source-text candidate.
    compile(candidate, CREATE_PATH, "exec", dont_inherit=True)
    return candidate


def validate_pack(pack: dict, manifest: dict, manifest_sha: str) -> list[dict]:
    if pack.get("schema") != SCHEMA or not IDENT.fullmatch(pack.get("pack_id", "")):
        raise ValueError("Wrong narrow create-source pack schema or ID")
    expected = (manifest["head"], manifest_sha, manifest["archive_sha256"])
    actual = tuple(pack.get(key) for key in ("source_head", "source_manifest_sha256", "source_archive_sha256"))
    if actual != expected or len(manifest["files"]) != 1257:
        raise ValueError("Create pack does not bind the exact CEF 1257-file source")
    if CREATE_PATH in manifest["files"]:
        raise ValueError("Declared scratch source must be absent in the immutable baseline")
    rows = pack.get("mutations")
    if not isinstance(rows, list) or not rows:
        raise ValueError("Create pack has no rows")
    ids = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Mutation row must be an object")
        ident, status = row.get("id", ""), row.get("status")
        if not IDENT.fullmatch(ident) or ident in ids or status not in STATUSES:
            raise ValueError("Duplicate/invalid mutation ID or disposition")
        ids.add(ident)
        for field in ("description", "requirement", "disposition"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f"{ident}: missing explicit {field}")
        origin = row.get("origin", {})
        if not isinstance(origin, dict) or any(not isinstance(origin.get(field), str) or not origin[field].strip() for field in ("task", "id", "catalogue")):
            raise ValueError(f"{ident}: missing provenance")
        if not isinstance(origin.get("sha256"), str) or not HEX.fullmatch(origin["sha256"]) or type(origin.get("row_index")) is not int or origin["row_index"] < 0:
            raise ValueError(f"{ident}: invalid provenance pin/index")
        if status != "READY":
            continue
        if row.get("path") != CREATE_PATH or row.get("target_kind") != "new_source_text" or row.get("base_absent") is not True or row.get("base_sha256") is not None:
            raise ValueError(f"{ident}: only the exact absent scratch new_source_text path is supported")
        guard = row.get("existing_source_guard")
        if guard != {"path": SCANNER_PATH, "sha256": manifest["files"][SCANNER_PATH]}:
            raise ValueError(f"{ident}: wrong existing scanner source pin")
        application = row.get("application", {})
        if set(application) != {"kind", "expected_absent", "new"} or application["kind"] != "create_sealed_source" or application["expected_absent"] is not True or not isinstance(application["new"], str) or not application["new"]:
            raise ValueError(f"{ident}: exact sealed-source creation protocol required")
        if not isinstance(row.get("candidate_mutant_sha256"), str) or not HEX.fullmatch(row["candidate_mutant_sha256"]):
            raise ValueError(f"{ident}: missing candidate source pin")
        if row.get("tests") != [SCANNER_TEST] or row.get("primary_nodes") != [SCANNER_TEST] or row.get("recheck_restored") is not True:
            raise ValueError(f"{ident}: only the original native AST source test with a restored recheck is supported")
        oracle = row.get("expected_assertion")
        if not isinstance(oracle, dict) or set(oracle) != {"any_message_contains"} or not isinstance(oracle["any_message_contains"], list) or not all(isinstance(value, str) and value for value in oracle["any_message_contains"]):
            raise ValueError(f"{ident}: explicit unchanged strict named assertion policy required")
        create_bytes(row)
    return rows
''')
scripts['common.py'] = common

host = replace(scripts['host.py'], 'from common import FILES, check_manifest, changed_bytes, inventory, read, save, sha, validate_pack',
               'from common import CREATE_PATH, FILES, check_manifest, create_bytes, inventory, read, save, sha, validate_pack')
host = replace(host, '''        original_bytes = path.read_bytes()
        changed = changed_bytes(original_bytes, row)
        if path.suffix == ".py":
            # A syntax error is not an executable semantic mutant or a kill.
            compile(changed, row["path"], "exec", dont_inherit=True)
        prepared[row["id"]] = {"original_sha256": sha(original_bytes), "mutant_sha256": sha(changed)}''',
'''        if row["path"] != CREATE_PATH or path.exists() or path.is_symlink():
            raise ValueError("Sealed scratch path is not absent in immutable source")
        changed = create_bytes(row)
        prepared[row["id"]] = {"base_absent": True, "original_sha256": None, "mutant_sha256": sha(changed)}''')
scripts['host.py'] = host

inner = replace(scripts['inner.py'], 'from common import check_manifest, changed_bytes, clean_private_bytecode, encoded, inside, inventory, label_for, node_matches, read, save, sha, validate_pack',
                'from common import CREATE_PATH, check_manifest, create_bytes, clean_private_bytecode, encoded, inside, inventory, label_for, node_matches, read, save, sha, validate_pack')
inner = replace(inner, '    originals, private_base = {}, None', '    originals, private_base = {}, None\n    created_candidates = {}')
inner = replace(inner, '        if target is not None:\n            expected[target["path"]] = target["sha256"]',
'''        if target is not None and target["sha256"] is not None:
            expected[target["path"]] = target["sha256"]''')
start = inner.index('            backup = inside(EVIDENCE, old["backup"])')
end = inner.index('            raise ValueError("Recovered prior target;', start)
inner = inner[:start] + '''            if old.get("path") != CREATE_PATH or old.get("base_absent") is not True or old.get("original_sha256") is not None:
                raise ValueError("Unexpected create recovery journal")
            prepared = bundle["prepared_ready_rows"].get(old["id"], {})
            if prepared.get("mutant_sha256") != old.get("mutant_sha256") or prepared.get("base_absent") is not True:
                raise ValueError("Create recovery journal differs from sealed candidate")
            backup = inside(EVIDENCE, old["backup"])
            absence = read(backup)
            if absence != {"path": CREATE_PATH, "base_absent": True, "source_head": bundle["source_head"]}:
                raise ValueError("Interrupted absence backup is corrupt")
            target = inside(WORK, CREATE_PATH)
            if target.exists():
                if not target.is_file() or sha(target.read_bytes()) != old["mutant_sha256"]:
                    raise ValueError("Unexpected scratch bytes retained for manual recovery")
                target.unlink()
            if target.exists() or target.is_symlink():
                raise ValueError("Interrupted scratch absence could not be restored")
            save(EVIDENCE / "recovery-result.json", {"target_absence_restored": True, "prior": old, "whole_source_not_yet_certified": True}, exclusive=True)
            journal.unlink()
''' + inner[end:]
inner = replace(inner, '        originals = {row["path"]: inside(WORK, row["path"]).read_bytes() for row in chosen}',
'''        if CREATE_PATH in private_base or inside(WORK, CREATE_PATH).exists() or inside(WORK, CREATE_PATH).is_symlink():
            raise ValueError("Scratch path must be absent after native install")
        originals = {CREATE_PATH: None}''')
inner = replace(inner, '            target = {"path": group["path"], "kind": group["kind"], "sha256": source_files[group["path"]]}',
'''            target = {"path": group["path"], "kind": group["kind"], "sha256": None, "base_absent": True}''')
start = inner.index('            original = originals[row["path"]]')
end = inner.index('            entry = {"id": row["id"]', start)
inner = inner[:start] + '''            if row["path"] != CREATE_PATH or target.exists() or target.is_symlink():
                raise ValueError("Scratch path not absent before sealed creation")
            changed = create_bytes(row)
            prepared = bundle["prepared_ready_rows"][row["id"]]
            if prepared.get("base_absent") is not True or prepared["original_sha256"] is not None or sha(changed) != prepared["mutant_sha256"]:
                raise ValueError("Created exact candidate differs from frozen preparation")
            absence = {"path": CREATE_PATH, "base_absent": True, "source_head": bundle["source_head"]}
            backup = backups / (sha(encoded(absence)) + ".absence.json")
            if backup.exists():
                if read(backup) != absence:
                    raise ValueError("Absence backup differs")
            else:
                save(backup, absence, exclusive=True)
            recovery = {"id": row["id"], "path": CREATE_PATH, "bundle_sha256": args.bundle_sha256, "base_absent": True, "original_sha256": None, "mutant_sha256": sha(changed), "backup": backup.relative_to(EVIDENCE).as_posix()}
            save(journal, recovery, exclusive=True)
            created_candidates[CREATE_PATH] = sha(changed)
''' + inner[end:]
inner = replace(inner, '"base_sha256": sha(original), "mutant_sha256": sha(changed)', '"base_sha256": None, "base_absent": True, "mutant_sha256": sha(changed)')
inner = replace(inner, '                target.write_bytes(changed)',
'''                with target.open("xb") as handle:
                    handle.write(changed)
                if sha(target.read_bytes()) != sha(changed):
                    raise ValueError("Actual sealed source creation differs")''')
inner = replace(inner, '''                target.write_bytes(original)
                entry["byte_exact_restored"] = target.read_bytes() == original''',
'''                if target.exists():
                    if not target.is_file() or sha(target.read_bytes()) != sha(changed):
                        raise ValueError("Unexpected created bytes retained with journal for manual recovery")
                    target.unlink()
                entry["base_absence_restored"] = not target.exists() and not target.is_symlink()
                entry["byte_exact_restored"] = entry["base_absence_restored"]''')
inner = replace(inner, '{"path": row["path"], "kind": row["target_kind"], "sha256": sha(original)}',
                '{"path": row["path"], "kind": row["target_kind"], "sha256": None, "base_absent": True}')
inner = replace(inner, '''        for name, raw in originals.items():
            inside(WORK, name).write_bytes(raw)''',
'''        for name, candidate_hash in created_candidates.items():
            target = inside(WORK, name)
            if target.exists():
                if target.is_file() and sha(target.read_bytes()) == candidate_hash:
                    target.unlink()
                else:
                    report.setdefault("restore_debt", []).append("Unexpected scratch bytes retained: " + name)''')
scripts['inner.py'] = inner

fresh = replace(scripts['fresh_pytest.py'], 'import importlib\n', 'import ast\nimport importlib\n')
fresh = replace(fresh, 'from common import bytecode, inside, module_name, read, save, sha',
                'from common import CREATE_PATH, SCANNER_PATH, SCANNER_TEST, bytecode, encoded, inside, module_name, read, save, sha')
fresh = replace(fresh, '        actual = sha(path.read_bytes())',
'''        if target["kind"] != "new_source_text" or target["path"] != CREATE_PATH:
            raise ValueError("Only the exact new source-text scratch proof is allowed")
        if module_name(CREATE_PATH) in sys.modules:
            raise ValueError("Scratch source must be scanned as text, never imported")
        if target["sha256"] is None:
            if target.get("base_absent") is not True or path.exists() or path.is_symlink():
                raise ValueError("Baseline/restored scratch absence differs")
            return {"path": str(path), "kind": "new_source_text", "sha256": None, "base_absent": True, "import_claim": False}
        if not path.is_file() or path.is_symlink():
            raise ValueError("Created source missing or linked during child")
        actual = sha(path.read_bytes())''')
fresh = replace(fresh, '        result = {"path": str(path), "sha256": actual, "kind": target["kind"]}',
'''        result = {"path": str(path), "sha256": actual, "kind": target["kind"], "import_claim": False,
                  "ast_sha256": sha(ast.dump(ast.parse(path.read_bytes()), include_attributes=False).encode("utf-8"))}''')
fresh = replace(fresh, '    import pytest\n', '''    def scan_membership() -> dict:
        module = sys.modules.get("tests.architecture.test_venue_static")
        scanner = inside(work, SCANNER_PATH)
        if module is None or Path(module.__file__).resolve() != scanner.resolve() or sha(scanner.read_bytes()) != expected_files[SCANNER_PATH]:
            raise ValueError("Native scanner test module must come from its exact frozen source")
        actual = sorted(path.resolve().relative_to(work).as_posix() for path in module.SRC_CODE)
        expected = sorted(name for name in expected_files if name.startswith("src/") and name.endswith(".py"))
        if actual != expected or len(actual) != len(set(actual)):
            raise ValueError("Native SRC_CODE differs from the complete expected Python source inventory")
        target = request["target"]
        if (CREATE_PATH in actual) != (target["sha256"] is not None):
            raise ValueError("Actual native AST scanner scratch membership differs")
        if data["collected_nodeids"] != [SCANNER_TEST]:
            raise ValueError("Only the original exact native source-tree AST oracle may run")
        return {"test_module": str(scanner), "sha256": expected_files[SCANNER_PATH], "native_SRC_CODE_count": len(actual),
                "native_SRC_CODE_sha256": sha(encoded(actual)), "created_path_in_native_SRC_CODE": CREATE_PATH in actual,
                "native_scanner_primary": SCANNER_TEST, "no_scratch_module_import_claim": True}

    import pytest
''')
fresh = replace(fresh, '''            data["collected_nodeids"] = [item.nodeid for item in session.items]
            for item in session.items:''',
'''            data["collected_nodeids"] = [item.nodeid for item in session.items]
            data["source_scan_collection"] = scan_membership()
            for item in session.items:''')
fresh = replace(fresh, '                data["target_after"] = target_pin()',
'''                data["target_after"] = target_pin()
                data["source_scan_after"] = scan_membership()''')
scripts['fresh_pytest.py'] = fresh

unchanged = {}
for name, text in scripts.items():
    compile(text, name, 'exec', dont_inherit=True)
    before = {node.name: ast.dump(node, include_attributes=False) for node in ast.parse((BASE/name).read_text()).body if isinstance(node, ast.FunctionDef)}
    after = {node.name: ast.dump(node, include_attributes=False) for node in ast.parse(text).body if isinstance(node, ast.FunctionDef)}
    unchanged[name] = sorted(key for key, value in before.items() if after.get(key) == value)
    with (OUT/name).open('xb') as stream:
        stream.write(text.encode('utf-8'))
assert 'classify' in unchanged['inner.py'] and 'run_command' in unchanged['inner.py'] and 'execute' in unchanged['host.py']

scanner_path = 'tests/architecture/test_venue_static.py'
selector = scanner_path + '::test_every_binary_branch_over_the_segments_is_listed_and_guarded'
authority = {'purpose': 'Narrow absence/create/native-AST-scan/restoration harness validation only',
             'root_authorization': 'Only declared absent src/trader_domain/scratch_mv0.py; no general source creation or compile bypass.',
             'source_head': MANIFEST['head'], 'source_test_path': scanner_path,
             'source_test_sha256': MANIFEST['files'][scanner_path], 'selector': selector,
             'expected_harmless': 'fresh absence GREEN -> harmless-comment SURVIVED with actual native SRC_CODE membership -> fresh restored absence GREEN',
             'expected_wrong_existing_pin': 'prepare refuses before gate import/output/native child or scratch write',
             'zero_H4_credit': True, 'native_runs': 0}
save('control-authority.json', authority)
origin = {'task': 'H4-harness-validation', 'id': 'harmless-comment-create', 'catalogue': str(OUT/'control-authority.json'), 'sha256': sha((OUT/'control-authority.json').read_bytes()), 'row_index': 0}
def row(identifier, body, description, status='READY', source_origin=None):
    return {'id': identifier, 'origin': source_origin or origin, 'description': description,
            'requirement': 'MV0 M0-8 + MUT-MV-02; native absence/source-text scan proof before four original/amended fault spellings',
            'path': 'src/trader_domain/scratch_mv0.py', 'target_kind': 'new_source_text', 'base_absent': True, 'base_sha256': None,
            'existing_source_guard': {'path': scanner_path, 'sha256': MANIFEST['files'][scanner_path]},
            'application': {'kind': 'create_sealed_source', 'expected_absent': True, 'new': body},
            'candidate_mutant_sha256': sha(body.encode()), 'tests': [selector], 'primary_nodes': [selector],
            'expected_assertion': {'any_message_contains': []}, 'status': status, 'recheck_restored': True,
            'disposition': 'PROPOSED_ONLY_ROOT_PEER_REVIEW_AND_NATIVE_CONTROLS_REQUIRED; no automatic H4 acceptance'}
basepack = {'schema': 'h4-create-source-pack-v1', 'pack_id': 'create-harmless-comment-validation',
            'source_head': MANIFEST['head'], 'source_manifest_sha256': sha((ARCHIVE/'manifest.json').read_bytes()),
            'source_archive_sha256': MANIFEST['archive_sha256']}
harmless = {**basepack, 'mutations': [row('CREATE-VALIDATION-HARMLESS-COMMENT', '# Harmless sealed source-text create validation only.\n', 'Create only a comment in the exact absent scratch file; no imports/branches/financial behavior')]}
save('control-harmless-comment.json', harmless)
wrong = copy.deepcopy(harmless)
wrong['mutations'][0]['existing_source_guard']['sha256'] = '0' * 64
save('control-wrong-existing-pin.json', wrong)
variants = json.loads((PROPOSAL/'create-variants.json').read_bytes())['variants']
original = json.loads((PROPOSAL/'catalogue.json').read_bytes())['mutations'][7]['origin']
realpack = {**basepack, 'pack_id': 'mv0-m08-four-create-spellings', 'mutations': [
    row(item['id'], item['candidate'], 'Original/amended M0-8 ' + item['spelling'], 'BLOCKED', original)
    for item in variants]}
save('m08-four-spellings-proposed.json', realpack)
save('control-expectations.json', {'status': 'PROPOSED_NOT_EXECUTED',
    'harmless': {'catalogue': 'control-harmless-comment.json', 'baseline_cases': 1, 'mutant_cases': 1, 'restored_cases': 1,
                 'expected_status': 'SURVIVED', 'full_source_private_inventory_restored_count': 1257,
                 'mutant_private_inventory_count': 1258, 'requires_actual_native_SRC_CODE_membership': True,
                 'scratch_import_claim': False, 'H4_credit': 0},
    'wrong_existing_pin': {'catalogue': 'control-wrong-existing-pin.json', 'only_changed_leaf': 'mutations[0].existing_source_guard.sha256',
                            'expected': 'ValueError wrong existing scanner source pin during prepare before gate import/output creation/native run', 'native_runs': 0, 'H4_credit': 0},
    'real_four': {'catalogue': 'm08-four-spellings-proposed.json', 'status': 'BLOCKED_UNTIL_BOTH_CONTROLS_AND_INDEPENDENT_REVIEW', 'H4_credit': 0}})
save('source-review.json', {'status': 'SOURCE_PROPOSAL_COMPILED_NOT_EXECUTED_REQUIRES_INDEPENDENT_REVIEW',
    'base_driver': str(BASE), 'base_driver_pins': base_pins,
    'proposal_driver_pins': {name: sha((OUT/name).read_bytes()) for name in scripts},
    'same_ast_top_level_functions': unchanged,
    'strict_classifier_AST_unchanged': True, 'resource_launch_execute_AST_unchanged': True,
    'only_source_path': 'src/trader_domain/scratch_mv0.py', 'only_target_kind': 'new_source_text',
    'baseline': 'Exact absence in sealed1257 manifest, full private inventory and child; native source test remains real archived body.',
    'mutant': 'Sealed candidate syntax compiled without execution; exclusive create after absence journal; actual child pins bytes/AST and exact native scanner SRC_CODE universe including new file; no target import claim.',
    'restore': 'Only exact created candidate in private /work may be unlinked; unexpected bytes remain with journal for manual recovery. Restore absence + full1257 before mandatory fresh original test recheck.',
    'backup': 'Sealed absence JSON + journal, since no prior source bytes exist. Interrupted restoration verifies bundle/candidate/path/absence metadata then halts for a fresh run.',
    'no_general_creation_or_compile_exception': True, 'no_project_imports_tests_or_native_execution': True,
    'native_runs': 0, 'H4_credit': 0, 'acceptance_complete': False,
    'required_next': 'Root/peer inspect clone source and controls; root invokes narrow wrong-pin prepare refusal + fresh Linux harmless-comment control. Only after full controls pass consider promoting exactly four proposed M0-8 rows.',
    'artifacts': {name: sha((OUT/name).read_bytes()) for name in ('control-authority.json','control-harmless-comment.json','control-wrong-existing-pin.json','control-expectations.json','m08-four-spellings-proposed.json')},
    'builder_sha256': sha(Path(__file__).read_bytes())})
print(json.dumps({'status':'FROZEN_SOURCE_PROPOSAL_NO_EXECUTION', 'receipt_sha256':sha((OUT/'source-review.json').read_bytes())}))
