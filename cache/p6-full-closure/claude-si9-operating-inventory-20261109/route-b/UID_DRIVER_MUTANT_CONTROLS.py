"""One-field mutations of retained modeled DATA through the real two-pass driver."""
import importlib.util
import json
from pathlib import Path

b = Path(__file__).parent
spec = importlib.util.spec_from_file_location("actual_driver_mutant_controls", b / "si9b_judge.py")
driver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(driver)
w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_b4e3c3ee-52a-1")
source = driver.identity(w)
home = b / ("driver-data-" + source["head"][:9])
pre_path = home / "DATA-manifest-pre.json"
final_path = home / "DATA-manifest-final.json"
previous = home / "DATA-pre-output.json"
assert driver.evaluate(w, pre_path, "pre-retire", None)["result"]["verdict"] == "GREEN"
assert driver.evaluate(w, final_path, "retire", previous)["result"]["verdict"] == "GREEN"
rows = []

def save(name, raw):
    path = home / name
    with path.open("xb") as output:
        output.write(raw)
    return str(path)

for damage in ("source", "unknown", "native_code_pin", "wrong_slot", "u6_stderr", "missing_report", "retire_late_leaf", "previous_bytes"):
    stage = "retire" if damage in {"retire_late_leaf", "previous_bytes"} else "pre-retire"
    body = json.loads((final_path if stage == "retire" else pre_path).read_bytes())
    if damage == "source":
        body["source"]["head"] = "f" * 40
    elif damage == "unknown":
        body["approved"] = True
    elif damage in {"native_code_pin", "wrong_slot"}:
        report = json.loads(Path(body["reports"]["O1"]).read_bytes())
        if damage == "native_code_pin":
            report["root_control"]["oracle_ast_sha256"] = "f" * 64
        else:
            report = json.loads(Path(body["reports"]["O0"]).read_bytes())
        body["reports"]["O1"] = save("MUTANT-" + damage + "-report.json", driver.canonical(report))
    elif damage == "u6_stderr":
        text = Path(body["transcripts"]["U6"]).read_bytes().replace(b"IMAGE operation refused", b"IMAGE operation refused\nUNEXPECTED ERROR")
        body["transcripts"]["U6"] = save("MUTANT-u6.txt", text)
    elif damage == "missing_report":
        del body["reports"]["O3"]
    elif damage == "retire_late_leaf":
        report = json.loads(Path(body["reports"]["RETIRE"]).read_bytes())
        report["root_control"]["receipt"]["before"]["census"]["si9b/ws-out/bench.identity"]["id"][1] += 1
        body["reports"]["RETIRE"] = save("MUTANT-late-leaf-report.json", driver.canonical(report))
    else:
        old = json.loads(previous.read_bytes())
        old["inputs"]["kit"] = "f" * 64
        previous = Path(save("MUTANT-previous.json", driver.canonical(old)))
    target = Path(save("MUTANT-" + damage + "-manifest.json", driver.canonical(body)))
    try:
        result = driver.evaluate(w, target, stage, previous if stage == "retire" else None)
    except ValueError as error:
        rows.append({"damage": damage, "refused": True, "reason": str(error)})
    else:
        assert result["result"]["verdict"] != "GREEN", damage
        rows.append({"damage": damage, "verdict": result["result"]["verdict"], "findings": result["result"]["findings"], "missing": result["result"]["missing"]})
try:
    driver.document(b'{"reports":{},"reports":{}}')
except ValueError:
    rows.append({"damage": "duplicate_Q3_input_map", "refused": True})
else:
    raise AssertionError("duplicate input map escaped original duplicate decoder")
assert driver.identity(w) == source
save("DATA-CONTROLS-RESULT.json", driver.canonical({"source": source, "qualification": "MODELED_DATA_ONLY_NOT_NATIVE_OR_OPERATOR_ACK", "two_pass_positive": True, "mutants": rows, "native": False, "ready": False}))
print("Real driver modeled two-pass positive; actual mutations refused/notGREEN", len(rows))
