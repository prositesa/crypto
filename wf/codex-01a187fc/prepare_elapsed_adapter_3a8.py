from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
U = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/governed-stage1-transport-v1'
AD = U / 'sync-deploy-mutex-lifecycle-v1/original-api-adapter-draft-v1'
N = AD / 'elapsed-source3a8-v1'
def io(p):
    assert p.is_absolute() and p.is_relative_to(R)
    return Path('\\\\?\\' + str(p))
raw = io(AD / 'same_hold_original_api_DRAFT.py').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '276b470893adae770c60ef6d6daf5be85631ce0af5577ec203fe0e7dfe0769fa'
cli = R / '.claude/worktrees/run-p6-lock3a8-affected-a/scripts/sync_state.py'
cli_sha = hashlib.sha256(cli.read_bytes()).hexdigest()
assert cli_sha == 'c44407389db93327916a6e7ccef3b42aa13f8dbc0c624372ee80b35a05d31247'
text = raw.decode('utf-8')
changes = {
    'sync-deploy-mutex-lifecycle-v1/original-api-adapter-draft-v1': 'sync-deploy-mutex-lifecycle-v1/original-api-adapter-draft-v1/elapsed-source3a8-v1',
    '.claude/worktrees/run-p6-deploy6e9e-affected-a/scripts/sync_state.py': '.claude/worktrees/run-p6-lock3a8-affected-a/scripts/sync_state.py',
    '6e9e65ac96637ad189193f027e26d4ebacaa9c4c': '3a8771be7fa963469f81c6db77ff1698cd00fc8e',
    'dcc3856912c0690c37bf5688e61e87463cdc634d168387a175f603b35fefbd2e': cli_sha,
    '_root_frozen_sync_state_6e9e_single_adapter': '_root_frozen_sync_state_3a8_single_adapter',
    'Original acquisition can exceed wait_s due to tasklist; no elapsed/FIFO fix.': 'Current original acquisition uses elapsed wait_s plus at most one final 5s probe and local IO/scheduling; no hard deadline or FIFO.',
}
for before, after in changes.items():
    assert text.count(before) == 1, before
    text = text.replace(before, after)
restored = text
for before, after in changes.items():
    assert restored.count(after) == 1
    restored = restored.replace(after, before)
assert restored.encode('utf-8') == raw
tree = ast.parse(text)
compile(tree, str(N / 'same_hold_elapsed_original_api_DRAFT.py'), 'exec')
# All executable function structure remains the reviewed adapter's structure;
# only source DATA, its internal module name and the truthful docstring differ.
class Restore(ast.NodeTransformer):
    def visit_Constant(self, node):
        if isinstance(node.value, str):
            value = node.value
            for before, after in changes.items():
                value = value.replace(after, before)
            return ast.copy_location(ast.Constant(value=value), node)
        return node
assert ast.dump(Restore().visit(tree)) == ast.dump(ast.parse(raw.decode('utf-8')))
assert not io(N).exists()
io(N).mkdir()
out = io(N / 'same_hold_elapsed_original_api_DRAFT.py')
out.write_text(text, encoding='utf-8', newline='')
record = {
    'status': 'DATA_REBIND_SOURCE_REVIEWED_PREPARATION_ONLY_NO_OPERATION_ACK',
    'created_utc': datetime.now(timezone.utc).isoformat(),
    'parent_adapter_sha256': hashlib.sha256(raw).hexdigest(),
    'adapter_sha256': hashlib.sha256(out.read_bytes()).hexdigest(),
    'cli_head': '3a8771be7fa963469f81c6db77ff1698cd00fc8e', 'cli_sha256': cli_sha,
    'source_inverse': 'Whole text and AST exact after six explicit source-data/name/docstring substitutions',
    'original_mechanism_review': ['AD/E11_ORIGINAL_DONE_FIXED_SOURCE_REVIEW.json 3024457f', 'AD/ROOT_ORIGINAL_API_INTEGRATION_REVIEW.json a5a3847b'],
    'current_producer_review': 'elapsed-wait-proposal-v1/ROOT_ELAPSED_WAIT_SOURCE_REVIEW.json f1980773',
    'preserved': ['Original Done ABI', 'Single original hold with no break-lock', 'Nine pinned public inputs rechecked after acquisition', 'Original IDs+fresh absence NoOp inside hold before any original deploy', 'One original selected-manifest locked_command/deploy only', 'Original default manifest and test-before-copy/after/rollback', 'Post-original-ID join remains mandatory', 'No RSC/RouterOS/roles/start permission'],
    'required_before_use': ['Current formal actual4-affected x86 GREEN and native20 receipt archived', 'Root fresh exact one-shot ACK binding new source and explicit long elapsed wait', 'Exclusive ordinary .3 window', 'Post-transfer original ID join after actual producer success'],
    'actual_operation': 'NONE; originalCLI not imported and no locks/SSH taken',
}
p = io(N / 'ELAPSED_ADAPTER_PREPARATION.json')
p.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'source': record['adapter_sha256'], 'packet': hashlib.sha256(p.read_bytes()).hexdigest()}))
