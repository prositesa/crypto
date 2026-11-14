"""Repair formatting and use logical file paths for the configured static checks."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
OLD = R / ".cache/p5-ah-r17j-root3"
D = R / ".cache/p5-ah-r17j-root3-r2"
D.mkdir(exist_ok=False)
prior = json.loads((OLD / "ROOT_SOURCE3_PREPARED.json").read_text(encoding="utf-8"))
tool = [str(R / ".venv/Scripts/python.exe"), "-I", "-B", "-X", "utf8", "-m", "ruff"]
config = str(W / "pyproject.toml")
rows, checks = {}, []
for name, entry in prior["files"].items():
    raw = Path(entry["delivery_path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == entry["after_sha256"]
    if name != "src/trader/adapters/binance/market_endpoints.py":
        argv = tool + ["format", "--config", config, "--stdin-filename", str(W / name), "-"]
        q = subprocess.run(argv, input=raw, capture_output=True, check=True)
        raw = q.stdout
        assert ast.dump(ast.parse(raw.decode("utf-8"))) == ast.dump(ast.parse(Path(entry["delivery_path"]).read_text(encoding="utf-8")))
    p = D / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(raw)
    rows[name] = {"before_sha256": entry["before_sha256"], "after_sha256": hashlib.sha256(raw).hexdigest(), "delivery_path": str(p)}
    argv = tool + ["check", "--config", config, "--stdin-filename", str(W / name), "-"]
    q = subprocess.run(argv, input=raw, capture_output=True)
    checks.append({"logical_name": name, "argv": argv, "exit": q.returncode, "stdout": q.stdout.decode("utf-8"), "stderr": q.stderr.decode("utf-8")})
    if q.returncode:
        (D / "STATIC_CHECK_REFUSAL.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf-8")
        raise SystemExit(q.returncode)
meta = {**prior, "status": "CACHE_SOURCE3_CONFIGURED_RUFF_PASS_FORMAT2_REPAIRED_SOURCE_REVIEW_PENDING", "files": rows, "checks": checks, "prior_failure_preserved": str(OLD / "RUFF_FORMAT3_FIRST.json"), "prior_failure_scope": "Real added line formatting plus sparse-cache logical path omitted package/test configuration; original source untouched. Corrected using original logical stdin filenames, unchanged config and rules."}
raw = json.dumps(meta, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
(D / "ROOT_SOURCE3_R2_FREEZE.json").write_bytes(raw)
print(json.dumps({"status": meta["status"], "freeze_sha256": hashlib.sha256(raw).hexdigest(), "files": rows}))
