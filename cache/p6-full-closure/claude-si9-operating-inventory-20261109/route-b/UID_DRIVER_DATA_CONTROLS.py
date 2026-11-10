"""Real source identity and original driver/judges; modeled report DATA, never a native receipt."""
import hashlib
import json
import runpy
import sys
from pathlib import Path

b = Path(__file__).parent
loaded = runpy.run_path(str(b / "UID_ROUTE_B_DATA_PREFLIGHT.py"))
driver, h, w = loaded["m"], loaded["h"], loaded["w"]
source = driver.identity(w)
h["_TEST_TABLES"] = h["_si9b_tables"]()
h["_HEAD"] = source["head"]
h["_TAR_SHA256"] = "52a281349ff27fb80caa898f0ed18d1ca39f741785a111951dfa341e3ddea2e6"
h["_TAR_BYTES"] = 168735744
tar = w.parents[2] / ".cache/router/trader-vps-0.2.1-si9b-8e96edfe-arm64.tar"
assert tar.is_file(), tar
home = b / ("driver-data-" + source["head"][:9])
home.mkdir(exist_ok=False)
assert "driver-data-" in home.name

def save(name, raw):
    path = home / name
    with path.open("xb") as output:
        output.write(raw)
    return str(path)

def raw_doc(value):
    return driver.canonical(value)

evidence = h["_route_evidence"]()
acceptance = json.loads(evidence["acceptance_json"])
acceptance["source"] = source
evidence["source_files"] = source["files"]
evidence["acceptance_json"] = raw_doc(acceptance).decode("ascii")
actual_pins = {name: source["files"]["scripts/" + name] for name in ("linux_gate.py", "linux_si9_root_control.py")}
scaffold = runpy.run_path(str(b / "UID_SCAFFOLD_DATA_PREFLIGHT.py"))
factory = scaffold["home"]["_route_b_result"]
manifest = {"format": driver.FORMAT, "source": source, "reports": {}, "transcripts": {},
            "tar": str(tar), "retire_acceptance": None}
for name, receipt in evidence["reports"].items():
    case = "si9b-prepare" if name == "O0" else "si9b-observe"
    report = factory(case)
    report["root_control"]["receipt"] = receipt
    # Modeled native headers exercise the source-bound grammar only; no physical event asserted.
    report["root_control"]["source"] = actual_pins
    report["root_control_source"] = actual_pins
    manifest["reports"][name] = save("DATA-" + name + ".json", raw_doc(report))
for name, raw in evidence["transcripts"].items():
    manifest["transcripts"][name] = save("DATA-" + name + ".txt", raw)
for name in ("record", "census", "kit"):
    manifest[name] = save("DATA-" + name + ".json", evidence[name])
manifest["acceptance"] = save("DATA-PRE-ACCEPTANCE-NOT-OPERATOR.json", evidence["acceptance_json"].encode("ascii"))
manifest_path = Path(save("DATA-manifest-pre.json", raw_doc(manifest)))
pre = driver.evaluate(w, manifest_path, "pre-retire", None)
assert pre["result"]["verdict"] == "GREEN", pre["result"]
previous = Path(save("DATA-pre-output.json", raw_doc(pre)))

retired = h["_retire_evidence"]()
retire_acceptance = json.loads(retired["retire_acceptance_json"])
retire_acceptance["source"] = source
retire_acceptance["pre_retire_json"] = previous.read_text(encoding="ascii")
retired["source_files"] = source["files"]
retired["retire_acceptance_json"] = raw_doc(retire_acceptance).decode("ascii")
final_manifest = json.loads(json.dumps(manifest))
final_manifest["retire_acceptance"] = save("DATA-RETIRE-ACCEPTANCE-NOT-OPERATOR.json", retired["retire_acceptance_json"].encode("ascii"))
report = factory("si9b-retire")
report["root_control"]["receipt"] = retired["reports"]["RETIRE"]
report["root_control"]["acceptance_sha256"] = hashlib.sha256(retired["retire_acceptance_json"].encode("ascii")).hexdigest()
report["root_control_acceptance_sha256"] = report["root_control"]["acceptance_sha256"]
final_manifest["reports"]["RETIRE"] = save("DATA-RETIRE.json", raw_doc(report))
final_manifest["transcripts"]["U9"] = save("DATA-U9.txt", retired["transcripts"]["U9"])
final_path = Path(save("DATA-manifest-final.json", raw_doc(final_manifest)))
final = driver.evaluate(w, final_path, "retire", previous)
assert final["result"]["verdict"] == "GREEN", final["result"]
save("DATA-final-output.json", raw_doc(final))
assert driver.identity(w) == source
assert not any(name == "tests" or name.startswith("tests.") for name in sys.modules)
print("Two-pass real source-bound driver DATA returned", home)
