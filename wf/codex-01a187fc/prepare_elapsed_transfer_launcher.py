from pathlib import Path
import ast

R = Path('C:/Users/NSDAA/CRYPTO')
source = R / '_wf/codex-01a187fc/run_same_hold_file_transfer_once.py'
raw = source.read_text(encoding='utf-8')
changes = {
    "original-api-adapter-draft-v1'": "original-api-adapter-draft-v1/elapsed-source3a8-v1'",
    "'276b470893adae770c60ef6d6daf5be85631ce0af5577ec203fe0e7dfe0769fa'": "'9db271ab1308e796853a03c16f3a9c627ab7b021a455ef41eaf38babd5c4ef92'",
    "'075bdb5b9f62af874b88481b7f2a988290657e9a86a6783c7ce6261914206a37'": "'bcdeb221647a4f21f17affb5e7c2b8210db79a229aac64f27a789e7731963d3a'",
    'same_hold_original_api_DRAFT.py': 'same_hold_elapsed_original_api_DRAFT.py',
    'ROOT_SAME_HOLD_FILE_TRANSFER_ACK.json': 'ROOT_ELAPSED_FILE_TRANSFER_ACK.json',
    '473dc49801c100a0ad4c3541fbcf3a899477500c': 'e72a59d68f9f7512ad48e1e055b5769869130bad',
    "'wait_s_nominal_not_elapsed_guarantee': 120.0": "'elapsed_poll_budget_s': 7200.0, 'final_probe_overrun_s': 5.0, 'local_io_scheduling_overrun_possible': True",
    'wait_s=120.0': 'wait_s=7200.0',
}
new = raw
for before, after in changes.items():
    expected = 2 if before == 'same_hold_original_api_DRAFT.py' else 1
    assert new.count(before) == expected, (before, new.count(before))
    new = new.replace(before, after)
restored = new
for before, after in changes.items():
    restored = restored.replace(after, before)
assert restored == raw
compile(ast.parse(new), '<same-one-attempt-elapsed-launcher>', 'exec')
target = R / '_wf/codex-01a187fc/run_elapsed_file_transfer_once.py'
assert not target.exists()
target.write_text(new, encoding='utf-8')
print('PREPARED_SAME_SINGLE_ATTEMPT_LAUNCHER_NO_OPERATION')
