"""CACHE proposal authoring only: exact Git bytes, no product imports or tests."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = Path(__file__).resolve().parent
PACKET = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-continuity-20261124/B55-current-repairs-20261125/static.json')
BASE = '002cfda5658c7ac4b1623a4158235f1e00ee79d3'
packet = json.loads(PACKET.read_text(encoding='utf-8'))
assert packet['base'] == BASE
paths = packet['leased_test_paths']
assert len(paths) == 4
changes = {}

def remove_function(text, name):
    tree = ast.parse(text)
    nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    assert len(nodes) == 1, name
    node = nodes[0]
    start = min([node.lineno] + [d.lineno for d in node.decorator_list]) - 1
    end = node.end_lineno
    assert end is not None
    lines = text.splitlines(keepends=True)
    while end < len(lines) and lines[end].strip() == '':
        end += 1
    removed = ''.join(lines[start:end])
    return ''.join(lines[:start] + lines[end:]), removed

for relative in paths:
    original = subprocess.check_output(['git', 'show', f'{BASE}:{relative}'], cwd=ROOT)
    assert hashlib.sha256(original).hexdigest() == packet['before_sha256'][relative]
    assert (ROOT / relative).read_bytes() == original, relative
    before = OUT / 'before' / relative
    before.parent.mkdir(parents=True, exist_ok=True)
    before.write_bytes(original)
    text = original.decode('utf-8')
    record = {'before_sha256': hashlib.sha256(original).hexdigest(), 'removed_functions': []}
    if relative.endswith('test_native_risk_config_source.py'):
        old = '''        RiskLimitSet.__dict__["from_values"].__func__.__code__,
        RiskMethod.__dict__["from_values"].__func__.__code__,
        RiskLimitSet._one_entry_per_family.__code__,
        RiskLimitSet._no_contradiction.__code__,
        RiskMethod._lambda_of_the_half_life.__code__,
'''
        assert text.count(old) == 1
        text = text.replace(old, '')
        text = text.replace('    RiskLimitSet,\n', '').replace('    RiskMethod,\n', '')
        old = '    """Observe actual original functions, retaining their dispatch and results."""'
        new = '''    """Refuse new source acquisition, allowing pure validation of copied values.

    RiskLimitSet and RiskMethod factories only reconstruct retained values here;
    they do not reload settings, refresh clocks or consult an external source.
    """'''
        assert text.count(old) == 1
        text = text.replace(old, new)
        record['changed_scopes'] = ['imports', '_no_new_source_calls']
    elif relative.endswith('test_native_risk_policy_binding.py'):
        name = 'test_actual_private_scalar_or_model_storage_change_after_matching_cannot_publish'
        text, removed = remove_function(text, name)
        record['removed_functions'].append({'name': name, 'reason': 'SIMPLIFY-SELF-TAMPER-FENCES-20261119: six direct private scalar/model-dict substitutions', 'cases': 6, 'removed_sha256': hashlib.sha256(removed.encode()).hexdigest()})
        record['changed_scopes'] = [name]
    elif relative.endswith('test_stage_a_wiring.py'):
        for name, cases in (
            ('_original_configured_risk_read_body', 0),
            ('test_native_stage_a_rechecks_private_configured_source_after_heavy_work', 4),
            ('test_native_stage_a_rejects_foreign_genuine_configuration_owner_before_read', 2),
        ):
            text, removed = remove_function(text, name)
            record['removed_functions'].append({'name': name, 'reason': 'cancelled closure provenance helper' if cases == 0 else 'SIMPLIFY-SELF-TAMPER-FENCES-20261119: direct private model/index/repository substitution', 'cases': cases, 'removed_sha256': hashlib.sha256(removed.encode()).hexdigest()})
        text = text.replace('from types import FunctionType\n', '')
        assert text.count('_on_return(_original_configured_risk_read_body(), capture)') == 1
        text = text.replace('_on_return(_original_configured_risk_read_body(), capture)', '_on_return(PaperConfigurationOwner.risk_selection, capture)')
        old = 'test_native_stage_a_consumes_two_original_class_reads_without_another_method_factory'
        new = 'test_native_stage_a_consumes_two_owned_configured_reads_without_external_reads'
        assert text.count(old) == 1
        text = text.replace(old, new)
        record['renamed_tests'] = {old: new}
        record['changed_scopes'] = ['imports', *[x['name'] for x in record['removed_functions']], new]
    elif relative.endswith('test_paper_native_issuer.py'):
        old = '''    changed = event.model_dump()
    changed["risk_json"] = '{"public":"CHANGED"}'
    with pytest.raises(ValidationError):
        PaperRiskEvent.model_validate(changed, strict=True)
    event.effects["unexpected"] = "DATA"
    with pytest.raises(ValidationError):
        event.to_bytes()
'''
        new = '''    changed = event.model_dump(mode="json")
    changed["risk_json"] = '{"public":"CHANGED"}'
    with pytest.raises(ValidationError, match="PAPER_RISK_PAYLOAD_HASH_CHANGED"):
        PaperRiskEvent.from_bytes(canonical_bytes(changed))
    changed = event.model_dump(mode="json")
    changed["effects"] = {"unexpected": "DATA"}
    with pytest.raises(ValidationError, match="effects"):
        PaperRiskEvent.from_bytes(canonical_bytes(changed))
    assert event.effects == {}
    assert PaperRiskEvent.from_bytes(event.to_bytes()) == event
'''
        assert text.count(old) == 1
        text = text.replace(old, new)
        record['changed_scopes'] = ['test_combined_event_rejects_unknown_effects_and_changed_risk_bytes']
    ast.parse(text, filename=relative)
    target = OUT / 'candidate' / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(text.encode('utf-8'))
    record['candidate_sha256'] = hashlib.sha256(target.read_bytes()).hexdigest()
    changes[relative] = record

(OUT / 'AUTHORING.json').write_text(json.dumps({'base': BASE, 'packet_sha256': hashlib.sha256(PACKET.read_bytes()).hexdigest(), 'paths': paths, 'scope': 'CACHE_ONLY_NO_RUNTIME_OR_PRODUCT_SOURCE', 'changes': changes}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'paths': len(paths), 'base': BASE, 'output': str(OUT)}))
