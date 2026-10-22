"""Copy accepted raw parent closure; no actual source import or mutation."""
from pathlib import Path
import hashlib
import json
import shutil

here = Path(__file__).resolve().parent
project = here.parents[2]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(here / "precall-grounded-context-root-cache-scope.json") == "292f647fa414d663c70093e0623ff0810c3a0b461ced9461bfd45e5001275533"
parent = project / ".cache/ai-tools/provider-subscription-audit-20261021/grounded-transport-v1"
out = here / "precall-grounded-context-v1"
out.mkdir()
source = out / "source"
source.mkdir()
base = {}
for relative, digest in json.loads((parent / "packet.json").read_bytes())["source_pins"].items():
    if relative == "tests/test_grounded_transport.py":
        continue
    origin = parent / "source" / relative
    assert sha(origin) == digest
    target = source / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(origin, target)
    base[relative] = digest
assert len(base) == 30
(out / "base-pins.json").write_bytes((json.dumps(base, indent=2) + "\n").encode())
for name in ["run_inner.py", "run_linux.py", "pytest.ini", "format_new_01a16039.py"]:
    text = (parent / name).read_bytes().decode()
    text = text.replace("test_grounded_transport", "test_grounded_context")
    text = text.replace("providers/grounding.py", "providers/context.py").replace("providers.grounding", "providers.context")
    text = text.replace("grounded-transport", "precall-grounded-context")
    (out / name).write_bytes(text.encode())
print(out, len(base))
