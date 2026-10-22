"""Create a separate diagnostic release against the unchanged running-whole epoch."""
import ast
from pathlib import Path
H = Path(__file__).resolve().parent
old = H / 'release_scope_stage_root_v1.py'
text = old.read_bytes().decode()
text = text.replace('Future exact SCOPE diagnostic release, after whole dualclosure and free private slot.', 'Exact SCOPE diagnostic release on frozen running-whole epoch and free private slot.')
before = "assert load(wr)['whole_green_component_acceptance_eligible'] and load(wp)['acceptance_eligible']"
after = """wf = C / 'actual2-whole-before-root-v1.json'
assert sha(wf) == '3cb39869d4e6745c509991cd7203fa27ce65282c8eb88887aaa2ae91acd75567'
whole = load(wf)
assert len(whole['pins']) == 984 and all(sha(R / n) == d for n, d in whole['pins'].items())
assert all(sha(Path(n)) == d for n, d in whole['shared_memory_pins'].items())
v2 = B / 'finite-causal6-v1/continuation-v2'
assert sha(v2 / 'first-runtime-RED-completed-root-review-v2.json') == '20102c34c84318836c039fe7279a8758359990e085cced7ce6e8f6512bee8de5'
assert sha(v2 / 'completed-execution-independent-peer-linux-01a16039-v2.json') == 'e441f61b475378b95fdf21443e6f9b40cee691aa6b82a8ef6fbf8c9fb2c96713'
assert load(B / 'finite-causal6-v1/continuation-runtime-v2/epoch-1792663879690590200/terminal.json')['all_owned_names_absent_confirmed']"""
assert text.count(before) == 1; text = text.replace(before, after)
before = "release['completed_original_whole_root_peer_pins'] = {str(wr): sha(wr), str(wp): sha(wp)}"
after = "release['running_original_whole_freeze_pin_no_whole_acceptance'] = {str(wf): sha(wf)}"
assert text.count(before) == 1; text = text.replace(before, after)
text = text.replace('epoch after normal whole dualclosure.', 'epoch while original normal whole runs, with its984/SAME2 freeze rechecked.')
text = text.replace("release['scheduling'] =", "release['capacity_and_scope'] = 'Docker reports20 logicalCPUs; original whole runs independently on frozen actual. Diagnostic elapsed stamps do not prove workload-independent CPU/IO/performance causation. No actual/source/HF/SAME2/manualSYNC edits until all terminal audits close.'\nrelease['scheduling'] =")
ast.parse(text)
out = H / 'release_scope_stage_parallel_root_v1.py'; assert not out.exists()
out.write_bytes(text.encode())
print(str(out))
