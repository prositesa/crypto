"""Data-only MV0/MV1 catalogue: AST/literal reads, never import or execute project code."""
import ast
import hashlib
import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
OUT = Path(__file__).resolve().parent
ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY'
SOURCE = ARCHIVE / 'source'
MANIFEST = json.loads((ARCHIVE / 'manifest.json').read_text(encoding='utf-8'))
PLAN = ROOT / '.cache/mv-design/PLAN.md'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pin(path):
    return {'path': str(path), 'sha256': sha(path.read_bytes())}


def save(name, value):
    target = OUT / name
    if target.exists():
        raise ValueError(f'preserve frozen artifact: {target}')
    target.write_bytes((json.dumps(value, indent=2, ensure_ascii=True) + '\n').encode('ascii'))


def source(path):
    data = (SOURCE / path).read_bytes()
    assert sha(data) == MANIFEST['files'][path], path
    return data.decode('utf-8')


def read_table(task):
    path = ROOT / f'.cache/mv-impl/{task}/mutate.py'
    tree = ast.parse(path.read_text(encoding='utf-8'))
    names = {}
    def literal(node):
        if isinstance(node, ast.Name):
            return names[node.id]
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, (ast.List, ast.Tuple)):
            value = [literal(item) for item in node.elts]
            return tuple(value) if isinstance(node, ast.Tuple) else value
        if isinstance(node, ast.Dict):
            return {literal(key): literal(value) for key, value in zip(node.keys, node.values)}
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return literal(node.left) + literal(node.right)
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == 'chr' and len(node.args) == 1 and not node.keywords
                and isinstance(node.args[0], ast.Constant) and node.args[0].value == 10):
            return '\n'
        raise ValueError(f'not original table data: {ast.dump(node)}')
    for statement in tree.body:
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1 and isinstance(statement.targets[0], ast.Name):
            try:
                names[statement.targets[0].id] = literal(statement.value)
            except (ValueError, KeyError):
                pass
        if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name) and statement.target.id == 'MUTATIONS':
            return path, literal(statement.value)
    raise ValueError('missing MUTATIONS')


def definitions(text):
    found = {}
    def walk(body, prefix=''):
        for node in body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + node.name
                found[name] = node
                walk(node.body, name + '.')
    walk(ast.parse(text).body)
    return found


def witness(selector):
    path, name = selector.split('::', 1)
    text = source(path)
    node = definitions(text)[name]
    assert name.startswith('test_')
    assertions = [ast.get_source_segment(text, item) for item in ast.walk(node) if isinstance(item, ast.Assert)]
    raises = [ast.get_source_segment(text, item) for item in ast.walk(node) if isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute) and item.func.attr == 'raises']
    helper_contracts = []
    if path == 'tests/unit/venues/test_segment_guards.py' and name == 'test_the_host_of_a_segment':
        helper = definitions(text)['refused']
        helper_contracts = [ast.get_source_segment(text, helper)]
        assert 'pytest.raises(ValueError, match=REFUSED)' in helper_contracts[0]
        assert 'refused(lambda: endpoints._host_of(segment))' in ast.get_source_segment(text, node)
    assert assertions or raises or helper_contracts, selector
    return {'selector': selector, 'test_path_sha256': MANIFEST['files'][path],
            'line': node.lineno, 'end_line': node.end_lineno,
            'function_ast_sha256': sha(ast.dump(node, include_attributes=False).encode()),
            'assertions': assertions, 'raises_contracts': raises, 'called_native_test_helper_contracts': helper_contracts,
            'decorators': [ast.get_source_segment(text, item) for item in node.decorator_list]}


MV0, rows0 = read_table('MV0')
MV1, rows1 = read_table('MV1')
assert len(rows0) == 8 and len(rows1) == 5
V = 'tests/architecture/test_venue_static.py::'
B = 'tests/unit/boundary/test_scope_mv_rule.py::'
I = 'tests/unit/risk/test_intent_schema.py::'
R = 'tests/unit/risk/test_venue_inputs.py::'
D = 'tests/unit/domain/test_contract_segments.py::'
S = 'tests/unit/venues/test_segment_guards.py::'
WITNESSES = {
    'M0-1': [S + 'test_the_host_of_a_segment', V + 'test_every_binary_branch_over_the_segments_is_listed_and_guarded'],
    'M0-2': ['tests/unit/domain/test_venues.py::test_venue_of_names_the_account_of_each_segment', V + 'test_the_venue_and_segment_tables_are_total_and_inverse'],
    'M0-3': [D + 'test_the_okx_notional_is_contracts_times_contract_value_times_price', D + 'test_the_plans_k6_figure_for_btc_on_okx'],
    'M0-4': [D + 'test_each_segment_carries_exactly_its_size_fields'],
    'M0-5': [B + 'test_every_venue_host_is_a_url_finding'],
    'M0-6': [B + 'test_every_venue_write_path_and_every_read_on_a_write_path_is_a_stream_finding', B + 'test_the_read_tables_are_exactly_the_reviewed_ones'],
    'M0-7': ['tests/architecture/test_import_contracts.py::test_contracts_are_exactly_the_documented_set'],
    'M0-8': [V + 'test_every_binary_branch_over_the_segments_is_listed_and_guarded'],
    'M1-1': [R + 'test_btcusdt_on_usd_m_and_on_bybit_linear_coexist_and_are_found_by_key'],
    'M1-2': [I + 'test_the_scope_is_asked_with_the_reference_symbol_never_the_venue_symbol'],
    'M1-3': [I + 'test_the_golden_intent_id', I + 'test_the_same_decision_on_two_segments_is_two_intents'],
    'M1-4': [R + 'test_a_segment_without_a_rule_is_refused_not_a_lookup_error'],
    'M1-5': [R + 'test_the_inputs_hold_one_account_one_set_of_facts_and_one_authorization_per_venue'],
}
REASONS = {
    'M0-1': 'Original foreign-segment parameter cases expect ValueError(not to Binance); native AST test independently requires this site to retain its guard.',
    'M0-2': 'Literal OKX_SWAP->OKX param and independent inverse SEGMENTS_OF enumeration disagree with changed table; no invented venue data.',
    'M0-3': 'Captured OKX ctVal/ctMult and quantities/prices feed the real ContractRecord.notional; literal K6 48.73257 and independent multiplication reject base-quantity pricing.',
    'M0-4': 'Existing USD_M record with an extra contract_value must raise ValueError. Omitting only this field comparison permits the fixture and violates the original pytest.raises contract.',
    'M0-5': 'Existing api.bybit.com and stream.bybit.com host strings pass through actual scan_scope_law and must produce exactly SCOPE-URL; only Bybit provider token is removed.',
    'M0-6': 'MUT-MV-01 explicitly requires the current read-table fault. Existing /api/v5/trade/order path and uppercase spellings must remain SCOPE-STREAM; independent pinned read set and captured POST disjointness forbid this insertion.',
    'M0-7': 'TOML configuration is read as data; configured contract-ID set must equal literal documented CONTRACTS, so deleting only AR-MV-INDEP creates a direct named assertion without relying on an importlinter subprocess or incidental KeyError.',
    'M0-8': 'Native source-tree AST test calls scan_branches over every real SRC_CODE file; absence baseline and each unlisted member spelling are a source-text contract, not a module import contract.',
    'M1-1': 'Valid coexisting USD_M+Bybit BTCUSDT instruments are distinct by InstrumentKey. Replacing key by bare symbol rejects this valid fixture while constructing RiskInputs before later equality assertions.',
    'M1-2': 'Existing OKX BTC-USDT-SWAP and Bybit SHIB1000USDT intents are covered by reference BTCUSDT/1000SHIBUSDT; source test checks positive and excluded venue-symbol scopes through TradeIntent.authority_covers.',
    'M1-3': 'Golden intent ID literal and same decision on USD_M/Bybit/OKX native intents require segment in sealed key payload. No hash/oracle implementation is changed.',
    'M1-4': 'Existing monkeypatch removes only OKX from native _SEGMENT_RULES; make_okx_spec must raise ValidationError(no instrument rule), never raw KeyError. This is the intentionally exercised API refusal boundary.',
    'M1-5': 'Baseline native accounts contain separate Binance/Bybit rows; same-venue duplicates in existing negative loop must raise ValidationError(repeats), independently of operating/auth duplicates.',
}
SCOPES = {
    'M0-1': '_host_of', 'M0-2': None, 'M0-3': 'ContractRecord.notional',
    'M0-4': '_size_problem', 'M0-5': None, 'M0-6': None, 'M0-7': None,
    'M1-1': 'RiskInputs._one_per_instrument_and_venue', 'M1-2': 'TradeIntent.authority_covers',
    'M1-3': 'trade_intent_id', 'M1-4': 'InstrumentRiskSpec._segment_problems',
    'M1-5': 'RiskInputs._one_per_instrument_and_venue',
}
FORECASTS = {
    'M1-1': {'class': 'pydantic_core.ValidationError', 'message_fragment': 'an instrument repeats',
              'call': 'test fixture make_inputs -> RiskInputs validator -> _one_per_instrument_and_venue -> _distinct',
              'policy': 'Native observation only; no assertion or automatic semantic acceptance forecast. Exact actual message/class/valid baseline need future raw review.'},
    'M1-4': {'class': 'builtins.KeyError', 'message_fragment': 'OKX_SWAP',
              'call': 'test monkeypatch _SEGMENT_RULES (only OKX removed) -> make_okx_spec -> InstrumentRiskSpec._segment_problems -> _SEGMENT_RULES[self.venue]',
              'policy': 'Native observation only; expected ValidationError boundary is deliberately replaced by KeyError, not setup/import failure. Strict classifier unchanged.'},
}
catalogue = []
oracle_evidence = []
for task, runner, original_rows in [('MV0', MV0, rows0), ('MV1', MV1, rows1)]:
    history = ROOT / f'.cache/mv-impl/{task}/mutations.log'
    history_lines = history.read_text(encoding='utf-8').splitlines()
    for index, original in enumerate(original_rows):
        identifier = original['id']
        primaries = WITNESSES[identifier]
        evidence = [witness(item) for item in primaries]
        oracle_evidence.extend(evidence)
        row = {'id': 'H4-' + task + '-' + identifier,
               'origin': {'task': task, 'id': identifier, 'catalogue': str(runner),
                          'sha256': sha(runner.read_bytes()), 'row_index': index},
               'description': original['edit'],
               'requirement': '.cache/mv-design/PLAN.md:573-574 (P4 AMENDMENT 5), MV0:872-880 / MV1 mutation table',
               'path': original['path'], 'tests': primaries, 'primary_nodes': primaries,
               'original_tests': original['tests'], 'original_row': original,
               'expected_assertion': {'any_message_contains': []},
               'oracle_rationale': REASONS[identifier],
               'original_log': pin(history),
               'historical_lines_selection_rationale_only': [line for line in history_lines if line.startswith(identifier + ' |')],
               'historical_kill_credit_donated': 0,
               'selectors_note': 'Original runner selected modules; bounded named functions are surviving original named failed witnesses, except amended M0-6 additionally uses the current pinned read-table assertion. Parameterization is retained by selecting the full named function.'}
        if identifier == 'M0-8':
            row.update({'status': 'BLOCKED', 'target_kind': 'new_source_text', 'base_sha256': None,
                        'application': None,
                        'disposition': 'CREATE_DRIVER_AND_NATIVE_CONTROLS_PENDING; four sealed current/amended spellings in create-variants.json, one original obligation with four required spellings; root authorized absent src/trader_domain/scratch_mv0.py rather than copying an old producer into an existing module.'})
            catalogue.append(row)
            continue
        text = source(row['path'])
        old, new = original.get('old'), original['new']
        mapping = 'Exact retained original payload in an explicit current qualified scope.'
        if identifier == 'M0-5':
            old = '    r"|bybit|bytick|okx"\n'
            new = '    r"|bytick|okx"\n'
            mapping = 'Same original Bybit provider-token deletion on current concatenated regex; Kraken and every other provider token remain byte-identical.'
        elif identifier == 'M0-6':
            old = '        "api/": frozenset(\n            {\n                "system/status", "account/balance", "account/positions", "account/config",\n'
            new = old.replace('"system/status",', '"trade/order", "system/status",')
            mapping = 'Explicit MUT-MV-01 current amendment, not obsolete removed write regex: add only trade/order to current OKX VENUE_READS[api/]. No runtime grant or scanner source is edited; candidate exists only as sealed mutation bytes.'
        elif identifier == 'M0-7':
            start, _ = original['between']
            first = text.index(start)
            last = text.index('\n# --- the Kraken adapter', first)
            old = text[first:last]
            mapping = 'Delete only the current AR-MV-INDEP contract. Original broad between-to-END would additionally erase later Kraken/safebox contracts and is intentionally not transplanted.'
        scope = SCOPES[identifier]
        if scope:
            node = definitions(text)[scope]
            region = ''.join(text.splitlines(keepends=True)[node.lineno - 1:node.end_lineno])
            region_pin = {'scope': scope, 'line': node.lineno, 'end_line': node.end_lineno, 'sha256': sha(region.encode())}
        else:
            region = text
            region_pin = None
        assert region.count(old) == 1, (identifier, region.count(old))
        assert text.count(old) == 1, (identifier, 'whole-file ambiguity')
        changed = text.replace(old, new, 1)
        if row['path'].endswith('.py'):
            compile(changed, row['path'], 'exec', dont_inherit=True)
        else:
            parsed_before, parsed_after = tomllib.loads(text), tomllib.loads(changed)
            original_contracts = parsed_before['tool']['importlinter']['contracts']
            amended_contracts = parsed_after['tool']['importlinter']['contracts']
            assert amended_contracts == [item for item in original_contracts if item['id'] != 'AR-MV-INDEP']
        row.update({'base_sha256': MANIFEST['files'][row['path']],
                    'application': {'kind': 'scoped_replace', 'scope': scope, 'old': old, 'new': new, 'expected_matches': 1},
                    'target_kind': 'python_module' if row['path'].startswith('src/') else 'source_text',
                    'status': 'READY', 'disposition': 'SOURCE_ELIGIBLE_NATIVE_OBSERVATION_ONLY' if identifier in FORECASTS else 'SOURCE_ELIGIBLE_STRICT_NAMED_ASSERTION_PENDING_NATIVE_BASELINE_AND_TRIAL',
                    'application_mapping': mapping, 'scope_pin': region_pin,
                    'candidate_mutant_sha256': sha(changed.encode()), 'static_anchor_matches': 1,
                    'compile_or_toml_parse_without_execution': True})
        if identifier in FORECASTS:
            row['semantic_forecast_not_observed'] = FORECASTS[identifier]
        catalogue.append(row)

new_path = 'src/trader_domain/scratch_mv0.py'
assert new_path not in MANIFEST['files'] and not (SOURCE / new_path).exists()
prefix = '"""Sealed MV0 M0-8 source-text fault; never imported by the proof.\n"""\n\nfrom trader_domain.contract_family import ContractVenue\n\n'
variants = [
    ('enum-member', prefix + '\ndef host(venue: ContractVenue) -> str:\n    return "fapi" if venue is ContractVenue.USD_M else "dapi"\n'),
    ('value-string', prefix + '\ndef host(venue: ContractVenue) -> str:\n    return "fapi" if venue == "USD_M" else "dapi"\n'),
    ('enum-alias', prefix + '\nsegment = ContractVenue\n\ndef host(venue: ContractVenue) -> str:\n    return "fapi" if venue is segment.USD_M else "dapi"\n'),
    ('match-value', prefix + '\ndef host(venue: ContractVenue) -> str:\n    match venue.value:\n        case "USD_M":\n            return "fapi"\n        case _:\n            return "dapi"\n'),
]
sealed = []
for spelling, candidate in variants:
    compile(candidate, new_path, 'exec', dont_inherit=True)
    sealed.append({'id': 'H4-MV0-M0-8-' + spelling, 'origin_id': 'M0-8', 'spelling': spelling,
                   'path': new_path, 'base_absent': True, 'target_kind': 'new_source_text',
                   'candidate': candidate, 'candidate_mutant_sha256': sha(candidate.encode()),
                   'tests': WITNESSES['M0-8'], 'primary_nodes': WITNESSES['M0-8'],
                   'status': 'BLOCKED', 'disposition': 'CREATE_DRIVER_NATIVE_CONTROLS_PENDING',
                   'source_authority': 'Original runner M0-8 + MUT-MV-02 PLAN:880; root explicitly selected absent domain scratch path for sealed source-text-only driver proposal.',
                   'syntax_compiles_without_execution': True})

plan_lines = PLAN.read_text(encoding='utf-8').splitlines()
plan_ranges = [(572, 584), (815, 829), (872, 880), (891, 904)]
authority = {'plan': pin(PLAN), 'bounded_plan_excerpts': [
    {'first_line': first, 'last_line': last, 'lines': plan_lines[first - 1:last]}
    for first, last in plan_ranges],
    'original_tables': [pin(MV0), pin(MV1)],
    'original_table_counts': {'MV0': 8, 'MV1': 5},
    'runner_note': 'Both retained table literals are read through AST only. M0-6 retains obsolete pre-MUT-MV-01 regex payload and M0-8 only direct-enum create; amendment obligations are separately explicit, not presumed historically executed.',
    'scope': 'Only Phase4 MV0/MV1 originals named by P4AMEND5; no inference that all later MV tasks enter this obligation list.'}
save('catalogue.json', {'schema': 'h4-pack-v1', 'pack_id': 'mv01-current-proposal',
    'source_head': MANIFEST['head'], 'source_manifest_sha256': sha((ARCHIVE/'manifest.json').read_bytes()),
    'source_archive_sha256': '95a2647d0551cd2a45243942f40bc9ba03394bd4591dac6a2762fc59a17e951b', 'mutations': catalogue})
save('create-variants.json', {'schema': 'h4-create-source-proposal-v1', 'source_head': MANIFEST['head'],
     'path_allowlist_exact': [new_path], 'variants': sealed,
     'four_variants_are_not_four_original_list_rows': True, 'driver_pending': True, 'runtime_credit': 0})
save('source-and-oracles.json', {'authority': authority, 'oracles': oracle_evidence,
     'original_logs': [pin(ROOT/f'.cache/mv-impl/{task}/mutations.log') for task in ('MV0','MV1')],
     'no_project_imports_or_tests_or_mutants_executed': True})
save('review.json', {'status': 'FROZEN_SOURCE_PROPOSAL_12_REPRESENTABLE_1_ORIGINAL_WITH_4_CREATE_SPELLINGS_PENDING',
    'source_head': MANIFEST['head'], 'source_manifest': pin(ARCHIVE/'manifest.json'), 'source_file_count': len(MANIFEST['files']),
    'original_rows': 13, 'representable_READY_metadata': 12, 'strict_assertion_forecasts': 10,
    'exact_call_semantic_observation_forecasts': 2, 'original_BLOCKED_create_rows': 1,
    'pending_create_spellings': 4, 'runtime_executions': 0, 'H4_credit': 0,
    'amendments': {'M0-6': 'Explicit MUT-MV-01 VENUE_READS[api/] insertion mapped; legacy dropped-write-regex would not test current default-deny rule.',
                   'M0-8': 'Original direct enum plus required string/alias/match-value spellings sealed; absent domain scratch path explicitly authorized by root; native create-driver controls required first.'},
    'preservation': 'No tracked source/test/docs changes. Other adapter grants, Kraken providers, later import contracts and every test body preserved.',
    'replay_policy': 'Old log failures justify original named selector selection only; no old kill or accepted row replay/credit donation. Root independently deduplicates complete payloads before release.',
    'semantic_policy': 'M1-1 valid coexisting inputs rejected by bare-symbol uniqueness; M1-4 intentional missing-rule API boundary raw KeyError. Observe exact native contracts under unchanged strict classifier; no blanket exception acceptance.',
    'next': 'Root/peer source review and complete-payload dedup, release representable rows only as appropriate; separate minimal create-source driver proposal + harmless source comment/wrong existing pin native controls before four source creates.',
    'artifacts': {name: sha((OUT/name).read_bytes()) for name in ('catalogue.json','create-variants.json','source-and-oracles.json')},
    'generator': pin(Path(__file__))})
print(json.dumps({'status': 'FROZEN', 'artifacts': {name: sha((OUT/name).read_bytes()) for name in ('catalogue.json','create-variants.json','source-and-oracles.json','review.json')}, 'counts': [13,12,1,4]}))
