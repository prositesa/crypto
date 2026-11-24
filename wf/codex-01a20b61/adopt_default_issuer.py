"""Adopt only exact claimed issuer/Outbox delta after first actual causal RED."""
import ast
import hashlib
import json
import re
import subprocess
import tomllib
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61"
HEAD = "6824a0e059508d52209f015c060985e28ab3dfe0"
OLD = "3a1850653ae8427754d727727fb45229eefcfbbb"
PRODUCT = (
    "src/trader_safebox/gate/portal.py", "src/trader_safebox/vault/tls_ca.py",
    "src/trader_safebox/sbx.py", "src/trader_safebox/mail/data/templates.toml",
)


def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True).stdout


def main():
    if git("rev-parse", "HEAD").decode().strip() != HEAD or git("status", "--porcelain", "--", ".", ":!bootstrap*.toml", ":!**/bootstrap*.toml"):
        raise RuntimeError("exact clean pre-adoption head required")
    archive = C / ".cache/integration/run-logs/p6-default-portal-ca-01a20b61/DIAG-P6-DEFAULT-TLS-B9B-B.zip"
    if hashlib.sha256(archive.read_bytes()).hexdigest() != "8e22d47655ee4fcc31ff5de99f2d448a2e9b45f6b7d61fd897904f2ef6469a2b":
        raise RuntimeError("actual first cause archive absent")
    static = json.loads((O / "static-v4/result.json").read_bytes())
    if static["results"] != {"ruff": 0, "format": 0, "mypy": 0}:
        raise RuntimeError("CACHE actual static not green")
    staged = {}
    for path in PRODUCT:
        before = git("show", OLD + ":" + path)
        if (W / path).read_bytes() != before:
            raise RuntimeError("actual contextual input changed: " + path)
        raw = (O / "candidate" / path).read_bytes()
        if path.endswith(".py"):
            if hashlib.sha256(raw).hexdigest() != static["files"][path]:
                raise RuntimeError("candidate Python changed after static")
            ast.parse(raw)
        else:
            if not raw.startswith(before) or len(tomllib.loads(raw.decode())["template"]) != len(tomllib.loads(before.decode())["template"]) + 2:
                raise RuntimeError("only exact two templates may extend original DATA")
        staged[path] = raw
    test = "tests/unit/safebox/test_default_portal_ca.py"
    old_test = (W / test).read_text()
    candidate = (O / "candidate" / test).read_text()
    if hashlib.sha256(candidate.encode()).hexdigest() != static["files"][test]:
        raise RuntimeError("candidate issuer controls changed")
    tree = ast.parse(old_test)
    lines = old_test.splitlines(keepends=True)
    old_cases = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            old_cases.append(re.sub(r"\bNOW\b", "BASELINE_NOW", "".join(lines[node.lineno - 1:node.end_lineno])))
    if len(old_cases) != 2:
        raise RuntimeError("retain both measured first causal tests")
    candidate = candidate.replace("from tests.safebox.gate.wirepeer import lease_for\n", "from tests.safebox.gate.fakes import FakeClock\nfrom tests.safebox.gate.test_web_pins_leaf import make_ca\nfrom tests.safebox.gate.wirepeer import lease_for\n", 1)
    candidate += "\n\nBASELINE_NOW = 1_798_761_600_000_000_000\n\n\n" + "\n\n".join(old_cases)
    staged[test] = candidate.encode()
    manifest_path = "src/trader_safebox/data/MANIFEST.toml"
    manifest = (W / manifest_path).read_bytes()
    for path in PRODUCT:
        pattern = rb'(path = "' + re.escape(path.encode()) + rb'"\nkind = "FILE"\nsha256 = ")([0-9a-f]{64})(")'
        if len(list(re.finditer(pattern, manifest))) != 1:
            raise RuntimeError("manifest row not unique: " + path)
        manifest = re.sub(pattern, lambda m: m[1] + hashlib.sha256(staged[path]).hexdigest().encode() + m[3], manifest)
    staged[manifest_path] = manifest
    # All inputs/anchors checked before any tracked write.
    for path, raw in staged.items():
        (W / path).write_bytes(raw)
    (O / "issuer-adopted-working.json").write_text(json.dumps({"before_head": HEAD,
        "files": {path: hashlib.sha256(raw).hexdigest() for path, raw in staged.items()},
        "runtime_after": "UNRUN", "review": "OPEN", "Root_default": "OPEN"}, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "ACTUAL_ISSUER_AND_OUTBOX_ADOPTED_PENDING_STATIC", "files": len(staged), "first_causal_cases_retained": len(old_cases)}))


if __name__ == "__main__":
    main()
