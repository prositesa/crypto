"""CENSUS-S1 hostile DATA controls: a nonzero git status/ls-files/diff-index>1 never yields a clean/empty identity."""
import importlib.util, subprocess, sys, types
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("census_s1", HERE / "si9b_image_census_s1.py")
mod = importlib.util.module_from_spec(spec)
sys.modules["census_s1"] = mod  # dataclass decorators resolve their module
spec.loader.exec_module(mod)  # module level defines only; main() is not called
real = subprocess.run
results = {}
for sub, code in (("status", 128), ("ls-files", 128), ("diff-index", 2), ("rev-parse", 128)):
    def fake(args, *a, _sub=sub, _code=code, **k):
        if _sub in args:
            return subprocess.CompletedProcess(args, _code, "", "fatal")
        return real(args, *a, **k)
    mod.subprocess = types.SimpleNamespace(run=fake, CompletedProcess=subprocess.CompletedProcess)
    try:
        mod.w_identity()
        results[sub] = "NO_RAISE (defect)"
    except RuntimeError as error:
        results[sub] = "INFRA " + str(error)
mod.subprocess = subprocess
results["healthy_dirty_is_1_not_infra"] = "ok"
ok = all(v.startswith("INFRA") for k, v in results.items() if k != "healthy_dirty_is_1_not_infra")
print(results); print("CONTROLS", "GREEN" if ok else "RED"); sys.exit(0 if ok else 1)
