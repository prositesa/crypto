"""Root-authorized one-hunk CACHE proposal; no product execution."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = Path(__file__).resolve().parent
BASE = '002cfda5658c7ac4b1623a4158235f1e00ee79d3'
REL = 'src/trader/risk/paper_config.py'
EXT = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-continuity-20261124/B55-current-repairs-20261125/source-lease-extensions-v1.json')
extension = json.loads(EXT.read_text(encoding='utf-8'))
decision = extension['decisions']['D-P5-CONFIG-CLOSE-CURRENT-READ-20261125']
assert decision['path'] == REL and extension['base'] == BASE
before = subprocess.check_output(['git','show',f'{BASE}:{REL}'], cwd=ROOT)
assert hashlib.sha256(before).hexdigest() == decision['before_sha256']
assert (ROOT / REL).read_bytes() == before
old = b'if not self._fee_current(root, active, ()):\n            raise PaperConfigurationUnavailable("owned risk source closed during read")'
new = b'if not self._fee_current(self._repository._capture_root(), active, ()):\n            raise PaperConfigurationUnavailable("owned risk source closed during read")'
assert before.count(old) == 1
candidate = before.replace(old,new)
assert candidate.replace(new,old) == before
for prefix, data in (('before',before),('candidate',candidate)):
    path = OUT / prefix / REL
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(data)
ast.parse(candidate, filename=REL)
(OUT / 'DECISION.json').write_text(json.dumps({'base':BASE, 'decision_name':'D-P5-CONFIG-CLOSE-CURRENT-READ-20261125','root_claim':'dd25e747bda79b6d0b6f7a310347d611254a093d','path':REL,'extension_packet_sha256':hashlib.sha256(EXT.read_bytes()).hexdigest(),'decision':decision,'old':old.decode(),'new':new.decode(),'scope':'CACHE one hunk only; Root owns tracked adoption/runtime'}, indent=2)+'\n',encoding='utf-8')

def extract(relative, wanted):
    raw = subprocess.check_output(['git','show',f'{BASE}:{relative}'],cwd=ROOT)
    text = raw.decode('utf-8')
    tree = ast.parse(text)
    lines = text.splitlines(keepends=True)
    nodes = {}
    for node in ast.walk(tree):
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name in wanted:
            label = node.name
            if label == 'from_values':
                owner = next(c.name for c in tree.body if isinstance(c,ast.ClassDef) and node in c.body)
                label = owner + '.' + label
            start = min([node.lineno]+[n.lineno for n in node.decorator_list])-1
            segment = ''.join(lines[start:node.end_lineno])
            nodes[label] = {'line':node.lineno,'end_line':node.end_lineno,'sha256':hashlib.sha256(segment.encode()).hexdigest(),'source':segment}
    return {'file_sha256':hashlib.sha256(raw).hexdigest(),'functions':nodes}

pure = extract('src/trader_domain/risk_limits.py',{'from_values','_one_entry_per_family','_no_contradiction','_lambda_of_the_half_life','to_values','limit_contradictions','ordering_contradictions','_exact','ewma_lambda_for','family_key'})
assert {'RiskLimitSet.from_values','RiskMethod.from_values','_one_entry_per_family','_no_contradiction','_lambda_of_the_half_life'} <= set(pure['functions'])
copy = extract('src/trader_domain/paper_config.py', {'copy_paper_risk_selection','same_paper_risk_selection'})
copy['held_factories'] = ['_LIMIT_FROM_VALUES: Final = RiskLimitSet.from_values','_METHOD_FROM_VALUES: Final = RiskMethod.from_values']
spy_path = 'tests/unit/ctl/test_native_risk_config_source.py'
spy_text = (OUT.parent / 'candidate' / spy_path).read_text(encoding='utf-8')
tree = ast.parse(spy_text)
spy = next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name == '_no_new_source_calls')
spy_segment = ast.get_source_segment(spy_text,spy)
assert spy_segment is not None
for token in ('_NativePaperConfiguration.validate.__code__','_NativePaperConfiguration.validate_guard.__code__','_NativePaperConfiguration.finish.__code__','prior._no_new_loader_or_clock_reads()','assert observed == []'):
    assert token in spy_segment
proof = {
    'baseline':BASE,'scope':'static current-source causal explanation; actual20 observations are original full-B evidence, no new runtime',
    'observed_extra_sequence':['from_values','_one_entry_per_family','_no_contradiction','from_values','_lambda_of_the_half_life']*4,
    'call_chain':'_read_risk_selection -> same_paper_risk_selection(result, original) -> copy_paper_risk_selection(left) +copy_paper_risk_selection(right). Each copy builds selected limits/method and declared-default limits/method; 2copies ×2sets ×5 observed calls =20.',
    'factory_contract':'RiskLimitSet.from_values reads its input Mapping, checks keys and model fields, then validates family uniqueness and numeric contradictions. RiskMethod.from_values reads its input Mapping, checks keys/half-life and computes the decay factor using Decimal arithmetic. They perform local validation of already retained values; no configuration loader, native source validate/guard/finish, clock, transport or source publication occurs in those factories.',
    'real_source_oracles_retained_byte_exact_bodies': ['native._NativePaperConfiguration.validate','native._NativePaperConfiguration.validate_guard','native._NativePaperConfiguration.finish','prior._no_new_loader_or_clock_reads'],
    'candidate_spy_sha256':hashlib.sha256(spy_segment.encode()).hexdigest(), 'candidate_spy_source':spy_segment,
    'risk_factory_source':pure,'selection_copy_source':copy,
    'no_product_validation_loosened':True,
    'main_packet_manifest_sha256':'adb07688e426d19d2de0faa59ec84a441e4ad386071040be1b085a3ae8ddda5f',
    'main_packet_unchanged':True,
}
(OUT / 'PURE-FACTORY-PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':REL,'before_sha256':hashlib.sha256(before).hexdigest(),'candidate_sha256':hashlib.sha256(candidate).hexdigest()}))
