"""Guard exact repaired19 result docs while retaining disjoint IMAGE WIP."""
import importlib.util
from pathlib import Path

PATH = Path("C:/Users/NSDAA/CRYPTO/_wf/codex-01a20b61/prove_root_ownchild_result.py")
spec = importlib.util.spec_from_file_location("_root_tls_receipt", PATH)
if spec is None or spec.loader is None:
    raise RuntimeError("owned result guard absent")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.HEAD = "397db6c04111f9da36177369eac4d40d23eb04b7"
module.LABEL = "DIAG-P6-PORTAL-TAIL-397-B"
module.SHA = "98d76402b07470f0d1b95137abca8519913a8e7b614cd0117bb1b85c4c0a119d"
module.O = module.C / ".cache/integration/p6-default-portal-ca-01a20b61/root-tail-repair-v1"
module.PASSED = 19
module.main()
