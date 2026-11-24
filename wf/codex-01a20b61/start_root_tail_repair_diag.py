"""Exact guarded Root-tail repair controls, unchanged official x86 workflow."""
import importlib.util
from pathlib import Path

PATH = Path("C:/Users/NSDAA/CRYPTO/_wf/codex-01a20b61/start_root_ownchild_diag.py")
spec = importlib.util.spec_from_file_location("_root_tls_freeze", PATH)
if spec is None or spec.loader is None:
    raise RuntimeError("owned exact-freeze dispatcher absent")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.HEAD = "397db6c04111f9da36177369eac4d40d23eb04b7"
module.LABEL = "DIAG-P6-PORTAL-TAIL-397-B"
module.REF = "codex/diag-p6-portal-tail-397-b-01a20b61"
module.O = module.C / ".cache/integration/p6-default-portal-ca-01a20b61/root-tail-repair-v1"
module.main()
