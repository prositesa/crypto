"""Exact source17 held while recording scoped review/mutation/custody evidence."""
import hashlib
import importlib.util
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
spec = importlib.util.spec_from_file_location("_root_tls_result", C / "_wf/codex-01a20b61/prove_root_ownchild_result.py")
if spec is None or spec.loader is None:
    raise RuntimeError("owned docs result proof absent")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.HEAD = "bfb50030cd9d9be839b297a290f0f688fdcbca4b"
module.LABEL = "DIAG-P6-PORTAL-JOIN-701-B"
module.SHA = "a992d26153d7209238afd93aefe5bd7c63b10621d9e051ede27e503af53a3bab"
module.O = C / ".cache/integration/p6-default-portal-ca-01a20b61/final-repair-v1"
module.PASSED = 32
module.main()
for path, expected in (
    (module.O / "independent-review.json", "3649c497f32614e210e0e31423023659e0a1684d19eb14a759860779ff7e1834"),
    (C / ".cache/integration/p6-default-portal-ca-01a20b61/mutants-701-v1/MUTATION-SERIES-TERMINAL.json", "3745efbc888873841c8cefc261651526493ac4983884f461df67e7ed95367248"),
):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise RuntimeError("exact review/terminal receipt changed")
print("actual scoped Source17 review and three-mutant terminal evidence exact; no source delta")
