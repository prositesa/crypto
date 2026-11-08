import ast
import subprocess
source = subprocess.check_output(['git', '-C', 'C:/Users/NSDAA/CRYPTO', 'show', 'd58fb5e26:tests/unit/service/test_runtime_inputs.py']).decode('utf-8')
tree = ast.parse(source)
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name in {'_system_consumer_world', '_deny_start_ports', '_deny_finisher', 'test_actual_all_actor_system_scan_precedes_deny_only_venue_start'}:
        print(ast.get_source_segment(source, node))
