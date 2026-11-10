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
for code, expected in ((0, True), (1, False)):  # Root 22:58: exercise diff-index 0 and 1, never a literal pass
    def fake(args, *a, _code=code, **k):
        if "diff-index" in args:
            return subprocess.CompletedProcess(args, _code, "", "")
        return real(args, *a, **k)
    mod.subprocess = types.SimpleNamespace(run=fake, CompletedProcess=subprocess.CompletedProcess)
    try:
        got = mod.w_identity()["index_content_equals_head"]
        results[f"diff-index-{code}"] = "OK" if got is expected else f"WRONG {got!r}"
    except RuntimeError as error:
        results[f"diff-index-{code}"] = "WRONG INFRA " + str(error)
mod.subprocess = subprocess
healthy = mod.w_identity()  # real bounded healthy record check against the build record's w_after
record = __import__("json").loads((HERE / "IMAGE_BUILD_RECORD.json").read_text(encoding="utf-8"))["w_after"]
results["healthy_equals_record"] = "OK" if healthy == record else f"WRONG {healthy!r}"
ok = all(v.startswith("INFRA") for k, v in results.items() if k in ("status", "ls-files", "diff-index", "rev-parse")) and all(
    results[k] == "OK" for k in ("diff-index-0", "diff-index-1", "healthy_equals_record"))
print(results); print("CONTROLS", "GREEN" if ok else "RED"); sys.exit(0 if ok else 1)
