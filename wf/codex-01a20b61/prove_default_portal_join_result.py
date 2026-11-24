"""Exact Source17/32 result docs; no source delta or acceptance upgrade."""
import importlib.util
from pathlib import Path

PATH = Path("C:/Users/NSDAA/CRYPTO/_wf/codex-01a20b61/prove_root_ownchild_result.py")
spec = importlib.util.spec_from_file_location("_root_tls_receipt", PATH)
if spec is None or spec.loader is None:
    raise RuntimeError("owned result guard absent")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.HEAD = "7012e6137ef057a649a981dd97112153398c6283"
module.LABEL = "DIAG-P6-PORTAL-JOIN-701-B"
module.SHA = "a992d26153d7209238afd93aefe5bd7c63b10621d9e051ede27e503af53a3bab"
module.O = module.C / ".cache/integration/p6-default-portal-ca-01a20b61/final-repair-v1"
module.PASSED = 32
module.main()
