"""New minimal raw closure only; no product import or tracked write."""
from pathlib import Path
import hashlib
import json
import shutil

here = Path(__file__).resolve().parent
project = here.parents[2]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
scope = here / "grounded-transport-root-scope-01a16039.json"
assert sha(scope) == "fef64291bb24198d844ba7aa3f114763341e2a9d7b92eed389f975e84fd6fe8c"
out = here / "grounded-transport-v1"
out.mkdir()
source = out / "source"
source.mkdir()
previous = here / "provider-dispatch-v2"
pins = json.loads((previous / "packet.json").read_bytes())["source_pins"]
base = {}
for relative, digest in pins.items():
    if relative == "tests/test_provider_dispatch.py":
        continue
    path = source / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    assert sha(previous / "source" / relative) == digest
    shutil.copyfile(previous / "source" / relative, path)
    base[relative] = digest
for relative in ("tests/unit/__init__.py", "tests/unit/brain/__init__.py", "tests/unit/brain/pack_builders.py"):
    path = source / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(project / relative, path)
    base[relative] = sha(path)
assert len(base) == 29
(out / "base-pins.json").write_bytes((json.dumps(base, indent=2) + "\n").encode())
for name in ("run_inner.py", "run_linux.py", "pytest.ini", "format_new_01a16039.py"):
    raw = (previous / name).read_bytes().decode()
    raw = raw.replace("test_provider_dispatch", "test_grounded_transport")
    raw = raw.replace("providers/dispatch.py", "providers/grounding.py")
    raw = raw.replace("providers.dispatch", "providers.grounding")
    raw = raw.replace("provider-dispatch", "grounded-transport")
    (out / name).write_bytes(raw.encode())
report = {
    "status": "INSTALLED_PACKAGE_API_ASSESSMENT_NO_PRODUCT_EXECUTION",
    "choice": "Retain parent-approved warnings='error' snapshot then strictvalidate of native tree. It prevents emitted warnings, fully revalidates nested domain and detaches native nested models. Catch without str/repr/logging foreignexception, clear owned input/tree/errorcontext, raise fixed own error outside handler.",
    "proof": "Pydantic2.13.5 matches actualcore+harnesslocks. CPython3.14.8/uid1000/defaultHOME/networknone/no product imports. Directmodel_validate(instance) or root knownfields containing nestedmodel retained invalidnested domain; dump native tree plus strictvalidate rejected it. Valid reconstruction detached root+child.",
    "phase_limit": "Second finite probe separates phases: foreignrepr already occurred DURING model_dump(warnings='error'), before any errorrendering, and exceptiontext includes syntheticvalue. No stdout/stderr/warning emitted. Thus this is emission/errorprivacy under trusted typed graph, not callbackfree/unboundedmodelallocation or arbitrarysameprocessisolation. Exact MappingProxyType can wrap foreign backing, independently proved items callback.",
    "alternative_not_implemented": "A callback-free graph boundary would require an explicitly reviewed closed native recursive projection before serialization, plus allocation/cycle policy. Not needed for parent-approved trustedowner scope; do not silently add a general serializer/schema/preflightpolicy.",
    "evidence": {name: {"sha256": sha(here / name), "bytes": (here / name).stat().st_size} for name in [
        "pack-snapshot-api-run0001/receipt.json", "pack-snapshot-api-run0001/probe.py", "pack-snapshot-api-run0001/stdout.txt", "pack-snapshot-api-run0001/stderr.txt",
        "pack-snapshot-error-phase-run0001/receipt.json", "pack-snapshot-error-phase-run0001/probe.py", "pack-snapshot-error-phase-run0001/stdout.txt", "pack-snapshot-error-phase-run0001/stderr.txt"]},
    "actual_source_locks": {name: {"sha256": sha(project / name), "bytes": (project / name).stat().st_size} for name in ["src/trader_domain/brain_pack.py", "deps/locks/core.lock", "deps/locks/harness.lock"]},
}
(here / "pack-snapshot-api-assessment-01a16039.json").write_bytes((json.dumps(report, indent=2) + "\n").encode())
print(out, len(base), sha(here / "pack-snapshot-api-assessment-01a16039.json"))
