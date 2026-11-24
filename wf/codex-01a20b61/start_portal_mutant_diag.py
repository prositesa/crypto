"""One of three fixed approved mutants; callers serialize these x86 jobs."""
import argparse
import importlib.util
import json
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/mutants-701-v1"
parser = argparse.ArgumentParser()
parser.add_argument("kind", choices=("primary", "birth", "intent"))
args = parser.parse_args()
entry = json.loads((O / "source-heads.json").read_bytes())[args.kind]
spec = importlib.util.spec_from_file_location("_root_tls_freeze", C / "_wf/codex-01a20b61/start_root_ownchild_diag.py")
if spec is None or spec.loader is None:
    raise RuntimeError("owned exact-freeze dispatcher absent")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.W = Path(entry["worktree"])
module.HEAD = entry["head"]
module.LABEL = entry["label"]
module.REF = "codex/diag-p6-portal-mu-" + args.kind + "-701-b-01a20b61"
module.O = Path(entry["area"])
module.SELECTORS = entry["selectors"]
module.main()
