"""New cache epoch; leaves limited c9 source and every completed proof intact."""
import ast
import hashlib
from pathlib import Path
import shutil

root=Path(__file__).resolve().parent
old=root/"candidates-v6-startup"
new=root/"candidates-v6-startup-v2"
assert hashlib.sha256((old/"install_verified_dsh.py").read_bytes()).hexdigest()=="c9e0322a28c4827987d5a4792cb5f749445eb03b02db4acc8de137dc35c6c7cd"
if new.exists():
    assert {p.name for p in new.iterdir()}=={p.name for p in old.iterdir()}
    assert all((new/p.name).read_bytes()==p.read_bytes() for p in old.iterdir())
else:
    new.mkdir()
    for path in old.iterdir():
        shutil.copyfile(path,new/path.name)
source=(old/"install_verified_dsh.py").read_text(encoding="utf-8")
tree=ast.parse(source)
node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="terminal_valid")
lines=source.splitlines(keepends=True)
lines[node.lineno-1:node.end_lineno]=['def terminal_valid(result, owner):\n    """Every terminal status has a closed schema, including partial failures."""\n    try:\n        return _terminal_metadata_valid(result, owner)\n    except (ValueError, TypeError, OverflowError, KeyError):\n        return False\n']
source="".join(lines)
start=source.index('    samples = probe["samples"]\n',source.index("def _diagnostic_metadata_valid("))
end=source.index("\n\ndef main():",start)
sample_body=source[start:end].splitlines(keepends=True)[1:]
source=source[:start]+'    return diagnostic_samples_valid(probe["samples"])\n\n\ndef diagnostic_samples_valid(samples):\n    try:\n        return _diagnostic_samples_valid(samples)\n    except (ValueError, TypeError, OverflowError, KeyError):\n        return False\n\n\ndef _diagnostic_samples_valid(samples):\n    number = _metadata_number\n'+"".join(sample_body)+source[end:]
source=source.replace('"error": type(error).__name__,\n            "install": None,','"error": safe_error_class(error),\n            "install": None,')
needle='result.update(\n                status="JOB_FAILED", error="InvalidReceipt", phase="terminal-validation"\n            )'
assert source.count(needle)==1
source=source.replace(needle,'result.update(status="JOB_FAILED", error="InvalidReceipt", phase="terminal-validation", operation="terminal-validation", diagnostic=None, verification=None, probe_diagnostics=[], phases=[])\n        if not terminal_valid(result, owner):\n            raise InstallError("invalid closed terminal receipt")')
add=(root/"v6_closed_metadata_v2_additions_01a16039.py").read_text(encoding="utf-8")
source=source.replace("\n\ndef main():", "\n\n"+add+"\n\ndef main():")
ast.parse(source)
(new/"install_verified_dsh.py").write_text(source,encoding="utf-8",newline="\n")
print("Prepared v2 cache source only; not executed, adopted or deployed")
