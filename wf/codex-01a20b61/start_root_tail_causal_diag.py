"""Use the same guarded exact-freeze dispatcher for the fixed two-cause baseline."""
import importlib.util
from pathlib import Path

PATH = Path("C:/Users/NSDAA/CRYPTO/_wf/codex-01a20b61/start_root_ownchild_diag.py")
spec = importlib.util.spec_from_file_location("_root_tls_freeze", PATH)
if spec is None or spec.loader is None:
    raise RuntimeError("owned exact-freeze dispatcher absent")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.HEAD = "97802aa32b0adcc22c760d80273ddc2a92f97ef8"
module.LABEL = "DIAG-P6-PORTAL-TAIL-978-B"
module.REF = "codex/diag-p6-portal-tail-978-b-01a20b61"
module.O = module.C / ".cache/integration/p6-default-portal-ca-01a20b61/root-tail-causal-v1"
module.main()
