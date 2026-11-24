"""Freeze consolidated exact397-algorithm final cause batch, no Root or UID grants."""
import importlib.util
from pathlib import Path

PATH = Path("C:/Users/NSDAA/CRYPTO/_wf/codex-01a20b61/start_root_ownchild_diag.py")
spec = importlib.util.spec_from_file_location("_root_tls_freeze", PATH)
if spec is None or spec.loader is None:
    raise RuntimeError("owned exact-freeze dispatcher absent")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.W = module.C / ".claude/worktrees/p6-default-portal-causal-01a20b61"
module.HEAD = "cba8d082cc2a13fce11d6e9f2c2032888c88aa06"
module.LABEL = "DIAG-P6-PORTAL-FINAL-CBA-B"
module.REF = "codex/diag-p6-portal-final-cba-b-01a20b61"
module.O = module.C / ".cache/integration/p6-default-portal-ca-01a20b61/final-causal-v1"
module.main()
