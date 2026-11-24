"""Fixed semantic mutation/static guard; original candidate and all tests remain exact."""
import argparse
import hashlib
import importlib.util
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/mutants-701-v1"
MODULE = "deploy/router/portal_tls.py"
parser = argparse.ArgumentParser()
parser.add_argument("--repo", type=Path, required=True)
parser.add_argument("--head", required=True)
args = parser.parse_args()
entries = json.loads((O / "claims.json").read_bytes())
entry = next((entry for entry in entries.values() if Path(entry["worktree"]).resolve() == args.repo.resolve()), None)
if entry is None or args.head != entry["claim"]:
    raise RuntimeError("exact claimed fixed mutant required")
W, area = args.repo, Path(entry["area"])
def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True).stdout
if git("rev-parse", "HEAD").decode().strip() != entry["claim"]:
    raise RuntimeError("mutant source moved")
changed = set(git("diff", "HEAD", "--name-only", "-z").decode().split("\0")) - {""}
if changed != {MODULE, "docs/HANDOFF.md"} or git("ls-files", "--others", "--exclude-standard", "-z"):
    raise RuntimeError("only one source module and HF may change")
spec = importlib.util.spec_from_file_location("_owned_mutant_recipe", C / "_wf/codex-01a20b61/prepare_portal_mutants.py")
if spec is None or spec.loader is None:
    raise RuntimeError("fixed semantic recipe absent")
recipe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recipe)
recipe.original_held()
original = git("show", recipe.BASE + ":" + MODULE)
if recipe.transform(original, entry["kind"]) != (W / MODULE).read_bytes():
    raise RuntimeError("actual source must equal exact approved semantic transform")
guard_path = area / "source-guard.json"
guard = json.loads(guard_path.read_bytes())
for path, digest in guard["source"].items():
    if hashlib.sha256((W / path).read_bytes()).hexdigest() != digest:
        raise RuntimeError("all other Source17 and test bytes must stay held: " + path)
results = {}
for name, argv in (
    ("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", MODULE]),
    ("format", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", MODULE]),
    ("mypy", [str(C / ".venv/Scripts/mypy.exe"), "--strict", MODULE]),
):
    done = subprocess.run(argv, cwd=W, capture_output=True, timeout=300)
    (area / (name + ".stdout.txt")).write_bytes(done.stdout)
    (area / (name + ".stderr.txt")).write_bytes(done.stderr)
    results[name] = done.returncode
    if done.returncode:
        print(done.stdout.decode(errors="replace"))
        raise RuntimeError("mutant static failure; no runtime or commit")
guard["static1"] = results
guard_path.write_text(json.dumps(guard, indent=2) + "\n", encoding="utf-8")
print("fixed semantic mutant/static1 GREEN; original candidate/all test bytes held")
