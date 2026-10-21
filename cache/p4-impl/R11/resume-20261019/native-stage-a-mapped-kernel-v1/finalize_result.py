import ast
import hashlib
import json
from pathlib import Path
import subprocess
import tomllib

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = ROOT / ".cache/p4-impl/R11/resume-20261019/native-stage-a-mapped-kernel-v1"

def digest(path):
    data = path.read_bytes()
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())

comparison = json.loads((OUT / "old-default-comparison.json").read_text(encoding="utf-8"))
pins = {path: digest(ROOT / path) for path in comparison["sourcePins"]}
held = all(pins[path]["sha256"] == value for path, value in comparison["sourcePins"].items())
assert held
run = ROOT / ".cache/linux-gate/R11-STAGE-A-MAPPED/run-0001"
summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
report = summary["steps"]["pytest-B"]["report"]
assert summary["verdict"] == "GREEN" and report["outcomes"] == {"passed": 80}
assert report["exit_status"] == 0 and not report["deselected"] and not report["failures"] and not report["skips"]
formatting = subprocess.run([
    str(ROOT / ".venv/Scripts/python.exe"), "-I", "-m", "ruff", "format", "--check", *pins
], cwd=ROOT, capture_output=True, text=True)
assert formatting.returncode == 0, formatting.stdout + formatting.stderr
source = (ROOT / "tests/unit/risk/test_stage_a.py").read_text(encoding="utf-8")
old_tests = subprocess.run(
    ["git", "show", "75d065e4:tests/unit/risk/test_stage_a.py"], cwd=ROOT,
    check=True, capture_output=True, text=True
).stdout
names = lambda text: [node.name for node in ast.parse(text).body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")]
before, after = names(old_tests), names(source)
assert after[:len(before)] == before
result = dict(
    schema="native-stage-a-mapped-kernel-result-v1", claim="75d065e4",
    scope="Only mapped derive_inputs and pure StageACapture association; no complete native collector, coin-map authority, whole R11 or whole-tree gate claim",
    allFourSourcePinsHeldExactFromCompatibilityComparisonThroughLinux=held,
    sourcePins=pins,
    linux=summary,
    rawPins={str(path.relative_to(ROOT)).replace("\\", "/"): digest(path) for path in run.iterdir() if path.is_file()},
    windowsDevelopmentOnly=dict(passed=80, seconds=19.77, raw="windows-first.txt", xml="windows-first.xml", epoch="Before complexity-only extraction of mapped decision validation helper"),
    compatibility=dict(receipt="old-default-comparison.json", allExact=comparison["allExact"], checkedCompleteGraphs=len(comparison["checks"]), originalTestFunctionNamesRetained=before, newTestFunctionNames=after[len(before):]),
    statics=dict(ruffCheck="Actual tool call a68c3d exit0; all checks passed", strictMypy="Actual tool call ad5a5f exit0;4 source files", formatCheck=dict(exit=formatting.returncode, stdout=formatting.stdout, stderr=formatting.stderr)),
    noChangeTo=["risk_stats.py", "risk_book.py", "risk_replay.py", "wire", "risk limits", "known debt ledger"],
)
(OUT / "kernel-actual-result-v1.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps(dict(linuxPassed=80, sourcePinsHeldExact=held, defaultComparisons=5, oldTestFunctionsRetained=len(before), additionalCaptureTestFunctions=len(after)-len(before))))

mapper = ROOT / ".cache/p4-impl/R11/resume-20261019/stage-a-native-v1"
receipt = json.loads((mapper / "mapping-actual-result-v1.json").read_text(encoding="utf-8"))
map_pins = receipt["finalTargetPins"]
checks = {path: digest(ROOT / path) == expected for path, expected in map_pins.items()}
assert all(checks.values())
raw_checks = {}
for number, data in receipt["runs"].items():
    for path, expected in data["rawPins"].items():
        raw_checks[path] = digest(ROOT / path) == expected
assert all(raw_checks.values())
old_map_tests = (mapper / "recovered/tests/unit/venues/test_coin_map.py").read_text(encoding="utf-8")
new_map_tests = (ROOT / "tests/unit/venues/test_coin_map.py").read_text(encoding="utf-8")
assert names(new_map_tests)[:len(names(old_map_tests))] == names(old_map_tests)
old_defaults = tomllib.loads(subprocess.run(
    ["git", "show", "75d065e4:config/settings/defaults.export.toml"], cwd=ROOT,
    check=True, capture_output=True, text=True
).stdout)
new_defaults = tomllib.loads((ROOT / "config/settings/defaults.export.toml").read_text(encoding="utf-8"))
old_defaults, new_defaults = old_defaults["config"], new_defaults["config"]
assert all(new_defaults[key] == value and type(new_defaults[key]) is type(value) for key, value in old_defaults.items())
new_settings = {key: value for key, value in new_defaults.items() if key not in old_defaults}
assert new_settings == {"map.max_price_dev": "0.02", "map.confirm_reads": 2, "map.confirm_gap_s": 60, "map.alias_rho": "0.95"}
review = dict(
    schema="same-r11-mapper-independent-source-review-v1",
    status="CLEAR_WITH_BOUNDED_LIMITATIONS", reviewer="stage_a_review",
    all15ClaimedPathsMatchReportedPins=all(checks.values()), pathChecks=checks,
    allRawRunPinsExact=all(raw_checks.values()), rawChecks=raw_checks,
    linuxFinalPassed=receipt["finalLinux"]["steps"]["pytest-B"]["report"]["outcomes"]["passed"],
    originalRed=receipt["oldSourceRed"],
    preservedOldTestNames=len(names(old_map_tests)),
    originalConfiguredValuesAndTypesIndependentlyExact=len(old_defaults),
    onlyAddedConfiguredValues=new_settings,
    sourceReview=[
        "Original restored mapper source otherwise retained; local object bindings only restore deliberate runtime type checks under strictmypy.",
        "Both abs(Decimal) ambient-rounding defects replaced with Decimal.copy_abs; fixed explicit Context arithmetic and original thresholds preserved.",
        "Removed unreachable other_reference=None check only after comparator comprehension already excludes None.",
        "Original TradFi test reference dictionary lookup corrected to (entry.coin,entry.tradfi), retaining its intended assertion.",
        "Existing old test functions retained in order; new independent Fraction/hostile-context boundary regressions append; no skip/limit relaxation.",
        "Original recovered policy defaults/classC/Never retained; all original configured values and their TOML scalar types independently compared to claim75d065e4, with exactly the4 planned map additions."
    ],
    limitations=[
        "Pure CoinMap remains values, not native producer authority or freshness proof.",
        "This review verifies the reported selected15-path and raw-run epoch, not other parallel StageA source files or a whole-tree gate.",
        "Broader downstream mapped exposure/sizing remains separate from this pure mapper acceptance."
    ]
)
(mapper / "mapping-independent-review-stage-a-v1.json").write_text(json.dumps(review, indent=2) + "\n", encoding="utf-8")
print(json.dumps(dict(mapperReview=review["status"], paths=len(checks), rawPins=len(raw_checks), originalTestFunctions=review["preservedOldTestNames"], linuxPassed=review["linuxFinalPassed"])))
