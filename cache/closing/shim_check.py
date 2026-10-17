"""Shim venv check with the corrected expectation (throwaway, .cache).

Project code alone (trader_shim, trader_domain) must load none of the forbidden libraries; importing the third-party
mcp afterwards is allowed to load cryptography and httpx2 (its own closure: httpx2, pyjwt[crypto], pywin32).
"""
import importlib
import json
import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/src")
FORBIDDEN = ["trader", "sqlalchemy", "alembic", "numpy", "fastapi", "websockets", "pytest", "hypothesis",
             "cryptography", "win32cred", "httpx2", "sqlite3"]
out: dict[str, object] = {"python": sys.version.split()[0]}
for name in ("trader_shim", "trader_domain"):
    importlib.import_module(name)
out["after_project_code_only_loaded_forbidden"] = sorted(m for m in FORBIDDEN if m in sys.modules)
importlib.import_module("mcp")
out["after_mcp_loaded_forbidden"] = sorted(m for m in FORBIDDEN if m in sys.modules)
print(json.dumps(out, indent=2))
ok = out["after_project_code_only_loaded_forbidden"] == [] and set(out["after_mcp_loaded_forbidden"]) <= {"cryptography", "httpx2"}
sys.exit(0 if ok else 1)
