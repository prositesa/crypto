"""Run fixed32 actual joined Owner controls through the exact official freeze workflow."""
import importlib.util
from pathlib import Path

PATH = Path("C:/Users/NSDAA/CRYPTO/_wf/codex-01a20b61/start_root_ownchild_diag.py")
spec = importlib.util.spec_from_file_location("_root_tls_freeze", PATH)
if spec is None or spec.loader is None:
    raise RuntimeError("owned exact-freeze dispatcher absent")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.HEAD = "7012e6137ef057a649a981dd97112153398c6283"
module.LABEL = "DIAG-P6-PORTAL-JOIN-701-B"
module.REF = "codex/diag-p6-portal-join-701-b-01a20b61"
module.O = module.C / ".cache/integration/p6-default-portal-ca-01a20b61/final-repair-v1"
module.main()
