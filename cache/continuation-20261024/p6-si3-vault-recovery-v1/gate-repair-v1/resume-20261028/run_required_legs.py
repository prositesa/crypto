"""Resume only interrupted full pytest legs; unchanged strict gate judge and held tools."""
from pathlib import Path
import hashlib, importlib.util, json, sys, datetime, stat

BASE = Path(__file__).resolve().parent
ROOT = Path("C:/Users/NSDAA/CRYPTO")
ARCHIVE = ROOT / ".cache/continuation-20261024/linux-archives/P6-SI3-GATE-ARM-SOURCE-20261027"
SOURCE = ARCHIVE / "source"
MANIFEST = json.loads((ARCHIVE / "manifest.json").read_text(encoding="utf-8"))
HEAD = "76df5bd658edba777eaebcc590b0eb8cbaefd2f5"
LABEL = "P6-SI3-RESUME-FULL-LEGS-20261028"
TOOLS_LOG = SOURCE / ".cache/linux-gate/P6-SI3-AUTHORITATIVE-AFTER-REPAIR-20261027/run-0001/tools.log"
TOOLS_SHA = "f8320e883438a414f7533ff66ceea8e9b681d97772916a3aa2f8c747abf767c6"
EXPECTED_IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
PRUNED = frozenset({".git", ".venv", ".cache", "_wf", ".pytest_cache", ".hypothesis", ".import_linter_cache", "__pycache__", ".mypy_cache", ".ruff_cache"})

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def intact():
    actual = set()
    for current, directories, names in SOURCE.walk(top_down=True):
        directories[:] = sorted(set(directories) - PRUNED)
        if any((current / n).is_symlink() for n in directories):
            return False
        for n in names:
            p = current / n
            if not stat.S_ISREG(p.stat(follow_symlinks=False).st_mode):
                return False
            actual.add(p.relative_to(SOURCE).as_posix())
    return actual == set(MANIFEST["files"]) and all(sha(SOURCE / n) == h for n,h in MANIFEST["files"].items())

def save(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8", newline="\n")

assert MANIFEST["head"] == HEAD and len(MANIFEST["files"]) == 1513
assert sha(ARCHIVE / "source.zip") == MANIFEST["archive_sha256"]
assert intact(), "SOURCE_IDENTITY_BEFORE_FAILED"
assert sha(TOOLS_LOG) == TOOLS_SHA, "RETAINED_TOOLS_LOG_CHANGED"
spec = importlib.util.spec_from_file_location("si3_frozen_gate_resume", SOURCE / "scripts/linux_gate.py")
gate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gate
spec.loader.exec_module(gate)
assert PRUNED == gate.PRUNED_DIRECTORIES
assert sha(SOURCE / "scripts/linux_gate.py") == "d669f860a468b49a2e81cbed3cd809e5a639142a9bd433476e3670fa288a4949"
tools = gate.find_result(TOOLS_LOG.read_text(encoding="utf-8"))
assert tools and tools["machine"] == "x86_64" and tools["python"] == "3.14.8"
assert tools["steps"]["snapshot"]["files"] == 1513
assert tools["steps"]["snapshot"]["skipped"] == 0
assert all(s["exit"] == 0 for s in tools["steps"].values())
assert set(tools["steps"]) == {"snapshot", "install", "ruff-check", "ruff-format", "mypy", "lint-imports", "lock-verify"}
tag = gate.ensure_image("amd64")
image_id = gate._image_id(tag)
assert tag == "trader-linux-test:c4c2f8cdce5c" and image_id == EXPECTED_IMAGE
run_dir = BASE / "native-full-legs"
run_dir.mkdir(exist_ok=False)
start = {"source":HEAD,"files":1513,"archive_sha256":MANIFEST["archive_sha256"],"image":{"tag":tag,"id":image_id},"retained_tools":{"path":str(TOOLS_LOG),"sha256":TOOLS_SHA,"result":tools},"started_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"source_unchanged_before":True,"scope":"complete original A/B legs, no selectors; original strict observe/compare; tools reused only on identical1513inputpins"}
save(BASE / "running.json", start)
print(json.dumps({k:v for k,v in start.items() if k != "retained_tools"}), flush=True)
jobs = {f"pytest-{leg}":(gate.leg_spec(tag,LABEL,leg),gate.PYTEST_TIMEOUT_S) for leg in gate.LEGS}
outcomes = gate._run_parallel(jobs, run_dir)
infra = gate._infra_problems(outcomes)
for job, outcome in outcomes.items():
    if isinstance(outcome, gate.ContainerOutcome) and outcome.result is not None:
        result = outcome.result
        snapshot = result.get("steps", {}).get("snapshot", {})
        if result.get("machine") != "x86_64" or result.get("python") != "3.14.8" or snapshot.get("files") != 1513 or snapshot.get("skipped") != 0:
            infra.append(f"{job}: native platform/source snapshot identity is unqualified")
results = {"tools":tools}
results.update({job:o.result for job,o in outcomes.items() if isinstance(o,gate.ContainerOutcome) and o.result is not None})
held = intact() and sha(ARCHIVE / "source.zip") == MANIFEST["archive_sha256"] and sha(TOOLS_LOG) == TOOLS_SHA and gate._image_id(tag) == image_id
summary = {**start,"source_unchanged_after":held,"counts":gate._counts(results),"native_result_keys":list(results),"infra":infra}
save(BASE / "native-results.json", results)
if infra:
    summary.update(verdict="INFRA",findings=infra,acceptance_exit=gate.EXIT_INFRA)
else:
    observed=gate.observe(results)
    findings,notes=gate.compare(observed)
    about={"label":LABEL,"run":run_dir.name,"head":HEAD}
    save(BASE / "observed-results.json",gate.observed_results(observed,about))
    save(BASE / "failures.json",{**about,"failures":gate.failure_evidence(observed)})
    summary.update(verdict="RED" if findings else "GREEN",findings=findings,notes=notes,acceptance_exit=gate.EXIT_RED if findings else gate.EXIT_GREEN)
if not held:
    summary.update(verdict="UNQUALIFIED_SOURCE_IDENTITY",acceptance_exit=1)
save(BASE / "summary.json",summary)
print(json.dumps({k:v for k,v in summary.items() if k != "retained_tools"}),flush=True)
raise SystemExit(summary["acceptance_exit"])
