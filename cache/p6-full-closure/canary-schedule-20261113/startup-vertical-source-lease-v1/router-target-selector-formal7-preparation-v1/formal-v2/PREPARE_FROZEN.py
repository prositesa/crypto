from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

P = Path(__file__).parent
D = P / "source-cut-v1"
cut = json.loads((D / "CLAIM.json").read_text(encoding="utf-8"))
cut = {name: cut[name] for name in ("head", "tree", "count")}
driver = P / "DISPATCHER.py"
assert hashlib.sha256(driver.read_bytes()).hexdigest() == "f4d6ff4d9ee27eb3b9390776d879a6a52f60e54971af977984ff41150876b209"
spec = importlib.util.spec_from_file_location("frozen206_preparer", driver)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
R = module.R
work = R / ".claude/worktrees" / ("p6-target206-default-" + cut["head"][:9])
assert not work.exists()
assert len(module.metadata(module.git(R, "ls-tree", "-r", "-z", cut["head"]))) == cut["count"]
module.save(D / "WORKTREE_CREATION.json", {"worktree": str(work), "source": cut, "status": "CREATION_CLAIMED_BEFORE_GIT"})
subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(R), "worktree", "add", "--detach", str(work), cut["head"]], check=True)
assert not (work / ".cache").exists()
assert not (work / ".mypy_cache").exists()
assert not (work / ".ruff_cache").exists()
hashes = module.capture(work, cut, D / "BEFORE.zip")
assert module.lock_key(hashes) == module.VENV_KEY
module.save(D / "FROZEN.json", {"worktree": str(work), "source": cut,
                               "initial_ignored_tool_caches_absent": True,
                               "all_RAW_before_bound": True, "venv_key": module.lock_key(hashes)})
print(json.dumps({"worktree": str(work), "source": cut, "raw_files": len(hashes)}))
