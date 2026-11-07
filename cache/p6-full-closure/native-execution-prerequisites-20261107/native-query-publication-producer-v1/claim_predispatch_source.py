import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
q = Path(__file__).parent / 'predispatch-context-v1'
q.mkdir(exist_ok=True)
paths = ['src/trader/sys/service/runtime_inputs.py', 'src/trader/sys/service/order_records.py', 'src/trader/store/repos/order_machine.py', 'tests/unit/service/test_runtime_inputs.py', 'tests/unit/service/test_order_records.py', 'tests/unit/store/test_order_machine.py']
fields = ['format', 'dispatch_key', 'request_sha256', 'boot_id', 'position_json', 'fills_cursor', 'fills_until_ms', 'pre_fill_ids', 'position_received_mono_ns', 'fills_received_mono_ns', 'position_result_sha256', 'fills_result_sha256']
claim = {'owner': 'E11 same QUERY/ABSENT prerequisite under Root', 'status': 'CLAIM BEFORE SOURCE', 'base': 'fceb0895af72285cf3bea18a9c67f63171c8fda8', 'dependency': 'b626096b38dbdcd3af238d9e76c4754ac59c4133', 'paths': paths, 'exact6': len(paths), 'node_lease': 'NativeMarketPlans ctor/inputs/origin retention and RuntimeInputs.execution_inputs injection only; order_records consumed baseline/origin; order_machine origin/admission/history; whole3 listed tests', 'context_format': 'trader.native-dispatch-read-context.v1', 'closed_context_fields': fields, 'origin_format': 'trader.native-plan-origin.v2', 'origin_fields': ['format', 'approval_json', 'spec_json', 'facts_json', 'request_json', 'record_json', 'read_context_json'], 'reader': 'SAME actor-book NativeBinanceProjection._reads and original _check_reader before/after awaits; positions supplement consumed immediately', 'clock': 'ONE original signing_timestamp_ms lower before first private await; ONE same provider sample upper after position; original deadline unchanged', 'v1': 'exact six fields/bytes/legacyNone preserved; no retrofill', 'no_source_authority_from': ['DTO/hash', 'method shape', 'caller flag', 'simulated zero', 'partial/replaced response'], 'readonly': ['all NativeBinanceProjection nodes', 'staged/factory/finisher nodes except exact injection callsite', 'P6 Source', 'read protocols/parsers', 'SQL schema', 'all other owners'], 'native': 'HOLD TRAIN6E; source/statics only; old d7 native18 preserved UNRUN', 'effective_plan': 'a370c679 E1/E3/E13/E17 AM4/AM5; no Scope/signing authority widening'}
(q / 'CLAIM_AND_FROZEN_CONTRACT.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8')
p = root / 'docs/HANDOFF.md'
lines = p.read_text(encoding='utf-8').splitlines()
extra = (' E11 now CLAIMS BEFORE SOURCE the Root-frozen pre-dispatch context goal in six exact paths. '
         'Ordinary integrate UID b626 first. Use exact closed origin v2 with read_context_json and the closed12-field context; retain v1/legacyNone and original SAME TX1. '
         'Only plans ctor/inputs/origin and the exact execution_inputs injection node are writable in runtime_inputs; projection/staged/factory/finisher and P6 Source/reader nodes remain readonly. '
         'Next: preserve merge stages, implement genuine retained same-Task reader context and native baseline consumption, then coherent statics/inverse. No native during TRAIN6E.')
prefixes = ('- **ROOT/E11 native QUERY producer CURRENT:**', '| Native QUERY order/fill pending producer |', '- QUERY OMS:')
for prefix in prefixes:
    indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(indexes) == 1
    i = indexes[0]
    if lines[i].endswith(' |'):
        lines[i] = lines[i][:-2] + extra + ' |'
    else:
        lines[i] += extra
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Claim frozen native predispatch context producer before source'], ['push', 'origin', 'codex/p5-native-query-publication']):
    subprocess.run(['git', '-C', str(root), *args], check=True)
