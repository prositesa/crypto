"""New cache diagnostic source; original v5 source/tests remain immutable."""
import ast
import hashlib
from pathlib import Path

root = Path(__file__).resolve().parent
base = root / "candidates-v5-diagnostic/install_verified_dsh.py"
target = root / "candidates-v6-startup/install_verified_dsh.py"
assert hashlib.sha256(base.read_bytes()).hexdigest() == "7188ab7141132a61a6e0c1341b84d608acc96ab46b43e737f742aa067cd97529"
assert target.read_bytes() == base.read_bytes()
source = base.read_text(encoding="utf-8")
extension = (root / "v6_extension_01a16039.py").read_text(encoding="utf-8")
tree = ast.parse(extension)
replacement_names = {"recovery_preconditions", "terminal_valid", "run_staged_job"}
lines = extension.splitlines(keepends=True)
replacements = {node.name: "".join(lines[node.lineno-1:node.end_lineno]) for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in replacement_names}
remove = {i for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in replacement_names for i in range(node.lineno-1,node.end_lineno)}
additions = "".join(line for i,line in enumerate(lines) if i not in remove)
original = ast.parse(source)
source_lines = source.splitlines(keepends=True)
for node in reversed(original.body):
    if isinstance(node, ast.FunctionDef) and node.name in replacements:
        source_lines[node.lineno-1:node.end_lineno] = [replacements[node.name]+"\n"]
source = "".join(source_lines)
source = source.replace('WORKER_NAME = "install_verified_dsh_v5_diagnostic.py"', 'WORKER_NAME = "install_verified_dsh_v6_startup_diagnostic.py"')
source = source.replace('JOB_NAME = "dsh-install-job-v5-diagnostic"', 'JOB_NAME = "dsh-startup-diagnostic-job-v6"')
source = source.replace('JOB_OWNER = "verified-dsh-install-job-v5-diagnostic-v1"', 'JOB_OWNER = "verified-dsh-startup-diagnostic-job-v6-v1"')
source = source.replace("def main():\n", additions+"\n\ndef main():\n")
source = source.replace("if arguments.install or arguments.install_staged:", "if arguments.install or arguments.install_staged or arguments.check_installed:")
source = source.replace('"v5 diagnostics require the guarded one-shot staged job"', '"startup diagnostics require the guarded one-shot job"')
source = source.replace('"status": "installer-ready",', '"status": "diagnostic-ready",\n                    "purpose": PURPOSE_DIAGNOSTIC,\n                    "installed": False,')
# Launch failure is a diagnostic terminal too; ACKs explicitly carry its purpose.
source = source.replace('"status": "JOB_STARTED",\n', '"status": "JOB_STARTED",\n            "purpose": PURPOSE_DIAGNOSTIC,\n')
source = source.replace('"status": "JOB_START_FAILED",\n', '"status": "JOB_START_FAILED",\n            "purpose": PURPOSE_DIAGNOSTIC,\n            "installed": False,\n')
module = ast.parse(source)
first = module.body[0]
source_lines = source.splitlines(keepends=True)
source_lines[first.lineno-1:first.end_lineno] = ['"""One guarded startup diagnostic: exact extraction/version only, never installation."""\n']
source = "".join(source_lines)
ast.parse(source)
target.write_text(source, encoding="utf-8", newline="\n")
assert hashlib.sha256(base.read_bytes()).hexdigest() == "7188ab7141132a61a6e0c1341b84d608acc96ab46b43e737f742aa067cd97529"
print("Prepared cache v6 source; no tests or runtime executed.")
