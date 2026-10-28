"""Shared deterministic controls; no project imports, Docker or pytest execution."""
import ast
import hashlib
import importlib.util
import json
import os
import re
import stat
import sys
from pathlib import Path, PurePosixPath

PAYLOAD_SHA = "91225c58b77518bd855b44486e6b295ed499adba0faa89251d8b1a3328292f11"
TARGETS = {
    "src/trader_safebox/data/allowlist/binance.json": "3cc3059f5d371ba0426775998040852736310d657ad3e7f1a22f395135d0db7b",
    "src/trader_safebox/data/allowlist/bybit.json": "32894c681cc72a21b58c8448fbe4880bb053d1a3fdf8243d32375868db39ab49",
    "src/trader_safebox/data/allowlist/kraken.json": "e5b588ce063db64ee41f7f237e53f7e22cfe799cd5100d3982eb597830eda511",
    "src/trader_safebox/data/allowlist/okx.json": "01e463789ff64bfa26cfd1dc0e80de867cabf8f068ee251e4381e882ab3c517d",
    "src/trader_safebox/venues/common.py": "619f9521da7c83da8b938966be4f5d541ebb6fca6b7506b03a5ebb3ecb923ebd",
    "tests/safebox/frozen/test_allowlist_pins_binance.py": "9353b25fc4a9d5c9c40a4b4b3eee52158200d009ade977c74ba09f74aa442085",
}
BUNDLE = ("controller.py", "inner.py", "strict_plugin.py", "si2_common.py", "contracts-r3.json")

def require(condition, message):
    if not condition:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

def gate_module(source):
    name = "si2_frozen_linux_gate"
    spec = importlib.util.spec_from_file_location(name, source / "scripts/linux_gate.py")
    require(spec is not None and spec.loader is not None, "gate import spec")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module

def inventory(root, pruned):
    result = {}
    for current, directories, names in os.walk(root, followlinks=False):
        directories[:] = sorted(set(directories) - set(pruned))
        for name in directories:
            require(not (Path(current) / name).is_symlink(), "source directory symlink")
        for name in sorted(names):
            path = Path(current) / name
            require(stat.S_ISREG(path.lstat().st_mode) and not path.is_symlink(), "nonregular source")
            result[path.relative_to(root).as_posix()] = sha(path.read_bytes())
    return result

def verify_pins(root, pins):
    for name, digest in pins.items():
        path = root / name
        require(path.is_relative_to(root) and not path.is_symlink() and path.is_file(), "invalid pinned file: " + name)
        require(sha(path.read_bytes()) == digest, "pin mismatch: " + name)

def payload_at(path):
    require(sha(path.read_bytes()) == PAYLOAD_SHA, "original mutation payload changed")
    payload = load(path)
    items = payload["mutations"]
    require(len(items) == 44 and len({x["id"] for x in items}) == 44, "44 unique mutants required")
    require({e["file"] for x in items for e in x["edits"]} == set(TARGETS), "six exact targets required")
    selectors = sorted({s for item in items for s in item["tests"]})
    require(len(selectors) == 57, "57 original literal selectors required")
    return payload, selectors

def node_matches(node, selector):
    return node == selector or node.startswith(selector + "[")

def selector_ast(source, selector):
    path, _, node = selector.partition("::")
    target = source / path
    require(target.is_relative_to(source) and target.is_file(), "unknown selected path: " + path)
    tree = ast.parse(target.read_text(encoding="utf-8"), filename=path)
    for function in ast.walk(tree):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in function.decorator_list:
            if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize"):
                continue
            names = dec.args[0] if dec.args else next((k.value for k in dec.keywords if k.arg == "argnames"), None)
            if isinstance(names, ast.Constant) and isinstance(names.value, str):
                values = [s.strip() for s in names.value.split(",")]
            elif isinstance(names, (ast.Tuple, ast.List)):
                values = [x.value for x in names.elts if isinstance(x, ast.Constant)]
            else:
                continue
            require("request" not in values, "pytest reserved parameter request: " + path)
    require(bool(node) and "::" not in node, "function-only SI2 selector expected")
    name = node.split("[", 1)[0]
    require(sum(isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)) and x.name == name for x in tree.body) == 1,
            "unknown literal function: " + selector)

def edit_bytes(original, edit):
    if edit["type"] == "text":
        text = original.decode("utf-8")
        needle = edit["old"]
        occurrence = int(edit.get("occurrence", "0"))
        require(text.count(needle) > occurrence >= 0, "missing text mutation anchor")
        if occurrence == 0:
            require(text.count(needle) == 1, "ambiguous text mutation anchor")
        start = -1
        for _ in range(occurrence + 1):
            start = text.index(needle, start + 1)
        data = (text[:start] + edit["new"] + text[start + len(needle):]).encode("utf-8")
    else:
        require(edit["type"] == "json", "unsupported original mutation type")
        doc = json.loads(original.decode("utf-8"))
        def row(row_id):
            return next(x for x in doc["rows"] if x["id"] == row_id)
        def spec(row_id, name):
            return row(row_id)["params"][name]
        def rule(row_id, why):
            matches = [x for x in row(row_id)["rules"] if x["why"].startswith(why)]
            require(len(matches) == 1, "ambiguous mutation JSON rule")
            return matches[0]
        exec(compile(edit["python"], "<original-pinned-json-mutation>", "exec"), {"doc": doc, "row": row, "spec": spec, "rule": rule})
        data = (json.dumps(doc, indent=1, ensure_ascii=True) + "\n").encode("utf-8")
    require(data != original, "mutation made no byte change")
    if edit["file"].endswith(".py"):
        ast.parse(data.decode("utf-8"), filename=edit["file"])
    return data

def mutated_files(source, item):
    changed = {}
    for edit in item["edits"]:
        name = edit["file"]
        require(name in TARGETS, "nonowned mutation target")
        original = changed.get(name, (source / name).read_bytes())
        changed[name] = edit_bytes(original, edit)
    return changed

def exception_matches(call, witness):
    event = call.get("exception") or {}
    return (call.get("id") == witness["id"] and event.get("fqcn") == witness["exception_fqcn"]
            and event.get("terminal_frame") == witness["terminal_frame"]
            and all(frame in event.get("frames", []) for frame in witness.get("required_frames", []))
            and ("semantics" not in witness or event.get("semantics") == witness["semantics"]))

def causal_failures(failed, contract, *, semantic_approved=False):
    details = {"primary_assertion_ids": [], "ancillary_not_credited_ids": [], "semantic_contract_breach_ids": []}
    if contract is None or contract.get("mode") in {"STRICT_NAMED_ASSERTION_ONLY", "BASELINE"}:
        details["primary_assertion_ids"] = [x["id"] for x in failed if x.get("assertion_failure") is True]
        return ([] if details["primary_assertion_ids"] and all(x.get("assertion_failure") is True for x in failed)
                else ["unexpected exception is not a causal assertion kill"]), details
    if contract["mode"] == "PRIMARY_ASSERTION_WITH_EXACT_NONCREDITED_ANCILLARY":
        primary = [x for x in failed if x.get("assertion_failure") is True and exception_matches(x, contract["primary"])]
        problems = [] if len(primary) == 1 else ["mandatory exact primary assertion missing"]
        details["primary_assertion_ids"] = [x["id"] for x in primary]
        for call in failed:
            if call.get("assertion_failure") is True:
                continue
            matching = [w for w in contract["ancillary"] if exception_matches(call, w)]
            if len(matching) != 1:
                problems.append("unexpected nonassert CALL outside exact ancillary contract")
            else:
                details["ancillary_not_credited_ids"].append(call["id"])
        return problems, details
    if contract["mode"] == "PROPOSED_EXACT_TYPED_REFUSAL_SEMANTIC_CALL":
        problems = [] if semantic_approved else ["X17 exact typed-refusal semantic adjudication not released"]
        witnesses = contract["semantic_witnesses"]
        if {x["id"] for x in failed} != {w["id"] for w in witnesses} or len(failed) != len(witnesses):
            problems.append("exact both semantic CALL witnesses missing")
        if any(x.get("assertion_failure") is not False or sum(exception_matches(x, w) for w in witnesses) != 1 for x in failed):
            problems.append("semantic CALL class/args/frame/source identity differs")
        if not problems:
            details["semantic_contract_breach_ids"] = [x["id"] for x in failed]
        return problems, details
    return ["unknown reviewed mutant contract mode"], details

def qualify(report, observation, code, expected, *, kill, contract=None, semantic_approved=False):
    problems = []
    outcomes = report.get("outcomes", {})
    if observation.get("exit_status") != code:
        problems.append("control recorder exit mismatch")
    if code != (1 if kill else 0) or report.get("exit_status") != code:
        problems.append("unexpected pytest exit")
    if any(value for key, value in outcomes.items() if key not in {"passed", "failed"}):
        problems.append("collection/error/skip/xfail outcome")
    if report.get("deselected") != 0 or report.get("skips"):
        problems.append("skip or deselection")
    collected, calls = observation.get("collected", []), observation.get("calls", [])
    if len(collected) != len(set(collected)) or set(collected) != set(expected):
        problems.append("collected identity differs")
    if len(calls) != len(expected) or {x.get("id") for x in calls} != set(expected):
        problems.append("call identity differs")
    if any(x.get("outcome") not in {"passed", "failed"} for x in calls):
        problems.append("nonterminal call outcome")
    if contract is not None and contract.get("require_complete_phases"):
        phases = observation.get("phases", [])
        triples = {(x.get("id"), x.get("when")) for x in phases}
        required = {(n, phase) for n in expected for phase in ("setup", "call", "teardown")}
        if observation.get("telemetry_schema") != "si2-r3-exact-causal-v1" or len(phases) != len(required) or triples != required:
            problems.append("complete exact setup/call/teardown observation missing")
        if observation.get("phase_problems") or any(x.get("outcome") != "passed" for x in phases if x.get("when") != "call"):
            problems.append("setup/teardown error or skip")
        if {x.get("id"):x.get("outcome") for x in phases if x.get("when") == "call"} != {x.get("id"):x.get("outcome") for x in calls}:
            problems.append("call phase recorder parity differs")
    failed = [x for x in calls if x.get("outcome") == "failed"]
    recorded = report.get("failures", [])
    if outcomes.get("passed", 0) != sum(x.get("outcome") == "passed" for x in calls):
        problems.append("passed outcome recorder mismatch")
    if kill:
        if not failed or outcomes.get("failed", 0) != len(failed):
            problems.append("no named causal failure")
        causal_problems, _ = causal_failures(failed, contract, semantic_approved=semantic_approved)
        problems.extend(causal_problems)
        if any(f.get("kind") != "failed" or f.get("id") not in {x.get("id") for x in failed} for f in recorded):
            problems.append("unrelated recorded failure")
        if len(recorded) != len(failed):
            problems.append("failure recorder mismatch")
    elif failed or recorded or outcomes.get("passed", 0) != len(expected):
        problems.append("restored baseline is not completely green")
    return problems



def normalize_recorders(report, observation, expected_inventory):
    """Bind relative pytest IDs to observed native item paths; never suffix-match."""
    root = observation.get("pytest_root")
    config = observation.get("pytest_config", {})
    allowed = {".": "pyproject.toml", "tests/safebox": "tests/safebox/pytest.ini"}
    require(root in allowed and config.get("path") == allowed[root], "unqualified pytest root/config")
    require(config["path"] in expected_inventory and bool(re.fullmatch("[0-9a-f]{64}", config.get("sha256", ""))) and config["sha256"] == expected_inventory[config["path"]], "pytest config source identity differs")
    collected = observation.get("collected", [])
    origins = observation.get("node_origins", {})
    require(isinstance(collected, list) and len(collected) == len(set(collected)) and set(origins) == set(collected), "raw node origin bijection differs")
    mapped = {}
    for raw in collected:
        origin = origins[raw]
        path = origin.get("path")
        require(isinstance(path, str) and "\\" not in path and not PurePosixPath(path).is_absolute() and ".." not in PurePosixPath(path).parts and PurePosixPath(path).as_posix() == path, "unsafe node source path")
        require(path in expected_inventory and path.startswith("tests/") and path.endswith(".py") and bool(re.fullmatch("[0-9a-f]{64}", origin.get("sha256", ""))) and origin["sha256"] == expected_inventory[path], "actual node file is not the exact trial source")
        prefix = "" if root == "." else root + "/"
        require(path.startswith(prefix), "actual test is outside observed pytest root")
        filename, sep, suffix = raw.partition("::")
        require(sep and suffix and filename == path[len(prefix):], "raw node path is not relative to actual observed root")
        mapped[raw] = path + "::" + suffix
    require(len(set(mapped.values())) == len(mapped), "canonical node identity collision")
    normal_observation = json.loads(json.dumps(observation))
    normal_observation["raw_to_canonical"] = mapped
    normal_observation["collected"] = [mapped[n] for n in collected]
    for group in ("calls", "phases", "phase_problems"):
        for call in normal_observation.get(group, []):
            require(call.get("id") in mapped, "event missing exact collected origin")
            call["id"] = mapped[call["id"]]
    for call in normal_observation.get("calls", []):
        event = call.get("exception")
        if event is None:
            continue
        frames = event.get("frames", [])
        require(event.get("terminal_frame") == (frames[-1] if frames else None), "terminal exception frame differs")
        for frame in frames:
            if "path" not in frame:
                require(frame.get("outside_work") is True, "unqualified outside-source frame")
                continue
            path = frame["path"]
            require(path in expected_inventory and frame.get("sha256") == expected_inventory[path]
                    and isinstance(frame.get("line"), int) and frame["line"] > 0
                    and isinstance(frame.get("function"), str), "exception source frame identity differs")
    normal_report = json.loads(json.dumps(report))
    for failure in normal_report.get("failures", []):
        require(failure.get("id") in mapped, "official failure missing exact collected origin")
        failure["id"] = mapped[failure["id"]]
    return normal_report, normal_observation

def contracts_at(control, source, payload, *, archive=None):
    archive = source.parent if archive is None else archive
    contract = load(control / "contracts-r3.json")
    manifest = load(archive / "manifest.json")
    require(contract["schema"] == "si2-r3-finite-contracts-v1"
            and contract["payload_sha256"] == PAYLOAD_SHA
            and contract["source_head"] == manifest["head"]
            and contract["source_manifest_sha256"] == sha((archive / "manifest.json").read_bytes())
            and contract["source_zip_sha256"] == manifest["archive_sha256"]
            and contract["source_pins"] == len(manifest["files"]) == 1530, "R3 source/payload contract differs")
    items = contract["mutants"]
    require(set(items) == {x["id"] for x in payload["mutations"]} and len(items) == 44, "R3 exact44 contract inventory differs")
    effective = json.loads(json.dumps(payload))
    for item in effective["mutations"]:
        bound = items[item["id"]]
        require(bound["original_selectors"] == item["tests"] and bound["require_complete_phases"] is True,
                "R3 original selector or phase contract differs")
        require(bound["selectors"] == contract["selector_overlays"].get(item["id"], item["tests"]), "unreviewed selector overlay")
        item["tests"] = bound["selectors"]
        require({name:sha(data) for name,data in mutated_files(source,item).items()} == bound["mutated_target_sha256"],
                "original mutant edit bytes changed")
    require(set(contract["selector_overlays"]) == {"M15", "M21"}, "unreviewed retarget scope")
    selectors = sorted({s for item in effective["mutations"] for s in item["tests"]})
    require(selectors == contract["effective_literal_selectors"] and len(selectors) == 55
            and len(contract["effective_expected_ids"]) == len(set(contract["effective_expected_ids"])) == 179,
            "R3 effective selector/expected identity differs")
    require(items["M01"]["mode"] == "PRIMARY_ASSERTION_WITH_EXACT_NONCREDITED_ANCILLARY"
            and items["X17"]["mode"] == "PROPOSED_EXACT_TYPED_REFUSAL_SEMANTIC_CALL"
            and all(v["mode"] == "STRICT_NAMED_ASSERTION_ONLY" for k,v in items.items() if k not in {"M01","X17"}),
            "R3 finite exception scope differs")
    return contract, effective, selectors

def causal_contract_checks(contracts):
    """Pure model controls for finite reviewed contracts; never native mutation evidence."""
    clone = lambda value: json.loads(json.dumps(value))
    def witness_call(w, assertion=False):
        frames = [*w.get("required_frames", []), w["terminal_frame"]]
        return {"id": w["id"], "outcome": "failed", "assertion_failure": assertion,
                "exception": {"fqcn": w["exception_fqcn"], "semantics": w.get("semantics"),
                              "frames": frames, "terminal_frame": w["terminal_frame"]}}
    def model(contract, failed):
        bad = {x["id"]: x for x in failed}
        ids = contract["expected_ids"]
        calls = [bad.get(n, {"id":n, "outcome":"passed", "assertion_failure":False, "exception":None}) for n in ids]
        report = {"exit_status":1, "outcomes":{"passed":len(ids)-len(failed), "failed":len(failed)},
                  "deselected":0, "skips":{}, "failures":[{"id":x["id"], "kind":"failed"} for x in failed]}
        observed = {"exit_status":1, "collected":ids, "calls":calls,
                    "telemetry_schema":"si2-r3-exact-causal-v1", "phase_problems":[],
                    "phases":[{"id":x["id"], "when":phase, "outcome":x["outcome"] if phase=="call" else "passed"}
                              for x in calls for phase in ("setup","call","teardown")]}
        return report, observed
    m = contracts["mutants"]["M01"]
    primary, ancillary = witness_call(m["primary"], True), witness_call(m["ancillary"][0])
    pair = model(m, [primary, ancillary])
    x = contracts["mutants"]["X17"]
    semantic = model(x, [witness_call(w) for w in x["semantic_witnesses"]])
    checks = []
    def check(name, report, observation, contract, allowed, semantic_approved=False):
        problems = qualify(report, observation, 1, contract["expected_ids"], kill=True,
                           contract=contract, semantic_approved=semantic_approved)
        require(bool(problems) != allowed, "R3 pure control unexpected verdict: " + name)
        checks.append({"name":name, "expected_qualified":allowed, "passed":True})
    check("M01 exact primary plus ancillary not credited", *clone(pair), m, True)
    check("M01 primary alone remaining selected pass", *model(m,[primary]), m, True)
    check("M01 ancillary alone cannot kill", *model(m,[ancillary]), m, False)
    for field, value in (("fqcn","builtins.KeyError"),("semantics",{"reason":"DENIED","detail":"/sapi/v1/account/apiRestrictions"})):
        r,o=clone(pair);next(v for v in o["calls"] if v["id"]==ancillary["id"])["exception"][field]=value
        check("M01 wrong ancillary "+field,r,o,m,False)
    for field,value in (("path","tests/foreign.py"),("function","foreign"),("line",978),("sha256","0"*64)):
        r,o=clone(pair);target=next(v for v in o["calls"] if v["id"]==ancillary["id"])
        target["exception"]["terminal_frame"][field]=value
        check("M01 wrong ancillary terminal "+field,r,o,m,False)
    r,o=clone(pair);next(v for v in o["calls"] if v["id"]==ancillary["id"])["exception"]["frames"]=[]
    check("M01 absent required source test frame",r,o,m,False)
    r,o=clone(pair);next(v for v in o["calls"] if v["id"]==primary["id"])["exception"]["terminal_frame"]["line"]=263
    check("M01 wrong primary assertion frame",r,o,m,False)
    for name, mutate in [
        ("setup error",lambda r,o:o["phase_problems"].append({"id":primary["id"],"when":"setup","outcome":"failed"})),
        ("missing complete phase",lambda r,o:o["phases"].pop()),
        ("foreign phase id",lambda r,o:o["phases"][0].update(id="foreign")),
        ("duplicate phase",lambda r,o:o["phases"].append(o["phases"][0])),
        ("official collection error",lambda r,o:r["outcomes"].update(error=1)),
        ("official skip",lambda r,o:r["skips"].update(anything=1)),
        ("deselection",lambda r,o:r.update(deselected=1)),
        ("foreign official failure",lambda r,o:r["failures"][0].update(id="foreign")),
        ("official failure kind",lambda r,o:r["failures"][0].update(kind="error")),
        ("wrong official count",lambda r,o:r["outcomes"].update(passed=999)),
        ("missing collected id",lambda r,o:o["collected"].pop()),
        ("wrong observer exit",lambda r,o:o.update(exit_status=0)),
        ("phase skipped",lambda r,o:o["phases"][0].update(outcome="skipped")),
    ]:
        r,o=clone(pair);mutate(r,o);check("reject "+name,r,o,m,False)
    check("X17 exact both CALLs without adjudication refuses",*clone(semantic),x,False)
    check("X17 exact both CALLs with simulated explicit approval",*clone(semantic),x,True,True)
    for index in (0,1):
        for field,value in (("fqcn","builtins.ValueError"),("semantics",{"args":["other"]})):
            r,o=clone(semantic);o["calls"][index]["exception"][field]=value
            check("X17 witness"+str(index)+" wrong "+field,r,o,x,False,True)
        for field,value in (("path","tests/foreign.py"),("function","check"),("line",480),("sha256","0"*64)):
            r,o=clone(semantic);o["calls"][index]["exception"]["terminal_frame"][field]=value
            check("X17 witness"+str(index)+" wrong terminal "+field,r,o,x,False,True)
        r,o=clone(semantic);o["calls"][index]["exception"]["frames"]=[]
        check("X17 witness"+str(index)+" missing exact required frame",r,o,x,False,True)
    check("X17 one CALL alone refuses",*model(x,[witness_call(x["semantic_witnesses"][0])]),x,False,True)
    for name, contract in contracts["mutants"].items():
        if contract["mode"] != "STRICT_NAMED_ASSERTION_ONLY":
            continue
        call={"id":contract["expected_ids"][0],"outcome":"failed","assertion_failure":True}
        check(name+" strict named assertion",*model(contract,[call]),contract,True)
        call["assertion_failure"]=False
        call["exception"]={"fqcn":"builtins.KeyError","semantics":{"args":["recvWindow"]},"frames":[],"terminal_frame":None}
        check(name+" arbitrary exception never credits",*model(contract,[call]),contract,False)
    return {"status":"PASS","cases":checks,"positive":sum(c["expected_qualified"] for c in checks),
            "negative":sum(not c["expected_qualified"] for c in checks),
            "synthetic_controls_not_native_evidence":True,"native_runs":0}
