"""Path/AST-only repair of the owned prospective cost candidate; no source imports."""

import ast
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/.codex/worktrees/e4de/CRYPTO")
AUTHOR = ROOT / ".cache/integration/p13-resume-20261202"
OLD = ROOT / ".cache/integration/p13-cost-reference-candidate-v2-20261203"
OUT = Path(__file__).parent
ARTIFACT = ROOT / ".cache/integration/p13-built-source-20261203/cost-reference-ruff-failures.json"
OWN = (
    "src/trader_domain/calibration_reference.py",
    "src/trader/sys/service/paper_calibration_reference.py",
    "tests/unit/domain/test_calibration_reference.py",
    "tests/unit/service/test_paper_calibration_reference.py",
)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"expected exactly one scoped hunk: {old[:90]}")
    return source.replace(old, new, 1)


def offsets(source):
    positions, total = [], 0
    for line in source.splitlines(keepends=True):
        positions.append(total)
        total += len(line)
    positions.append(total)
    return positions


def edits(source, changes):
    for start, end, replacement in sorted(changes, reverse=True):
        source = source[:start] + replacement + source[end:]
    return source


def split_assertions(source):
    positions = offsets(source)
    changes = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Assert) or not isinstance(node.test, ast.BoolOp):
            continue
        if not isinstance(node.test.op, ast.And):
            continue
        if node.msg is not None:
            raise ValueError("unexpected assertion message needs explicit review")
        indent = " " * node.col_offset
        text = ("\n" + indent).join("assert " + ast.unparse(value) for value in node.test.values)
        changes.append((positions[node.lineno - 1] + node.col_offset,
                        positions[node.end_lineno - 1] + node.end_col_offset, text))
    return edits(source, changes)


def named_constructor_arguments(source):
    constructors = {}
    for filename in ("exec_journal.py", "venue_core.py"):
        tree = ast.parse((AUTHOR / "src/trader_domain" / filename).read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name in {"DispatchRecord", "CoreFill", "CoreOrder"}:
                constructors[node.name] = [field.target.id for field in node.body
                    if isinstance(field, ast.AnnAssign) and isinstance(field.target, ast.Name)]
    positions = offsets(source)
    changes = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        if node.func.id not in constructors or not node.args:
            continue
        names = constructors[node.func.id]
        keywords = [ast.keyword(arg=name, value=value) for name, value in zip(names, node.args, strict=False)]
        keywords.extend(node.keywords)
        updated = ast.Call(func=node.func, args=[], keywords=keywords)
        changes.append((positions[node.lineno - 1] + node.col_offset,
                        positions[node.end_lineno - 1] + node.end_col_offset, ast.unparse(updated)))
    return edits(source, changes)


if set(OUT.iterdir()) != {Path(__file__)}:
    raise ValueError("successor directory is not the new owned builder-only directory")
old_manifest = json.loads((OLD / "manifest.json").read_text(encoding="utf-8"))
for row in old_manifest["files"]:
    if digest((OLD / "after" / row["path"]).read_bytes()) != row["after_sha256"]:
        raise ValueError("immutable v2 packet changed")

sources = {name: (AUTHOR / name).read_text(encoding="utf-8") for name in OWN}
before = {name: digest((AUTHOR / name).read_bytes()) for name in OWN}
for name in OWN:
    expected = next(row["after_sha256"] for row in old_manifest["files"] if row["path"] == name)
    if before[name] != expected:
        raise ValueError(f"AUTHOR changed since reviewed v2: {name}")

# Consume the actual Ruff I001 fix only. TC001 runtime-field false positives stay
# with the original configuration owner; no fake use/noqa/type-only move is added.
diagnostics = json.loads(ARTIFACT.read_text(encoding="utf-8"))["diagnostics"]
for name in OWN:
    source = sources[name]
    positions = offsets(source)
    changes = []
    for diagnostic in diagnostics:
        if Path(diagnostic["filename"]) != AUTHOR / name or diagnostic["code"] != "I001":
            continue
        for edit in diagnostic["fix"]["edits"]:
            a, b = edit["location"], edit["end_location"]
            changes.append((positions[a["row"] - 1] + a["column"] - 1,
                            positions[b["row"] - 1] + b["column"] - 1, edit["content"]))
    sources[name] = edits(source, changes)

domain = sources[OWN[0]]
domain = replace_once(domain,
    "from trader_domain.fill_calibration import CalibBucket, OrderKind\n",
    "from trader_domain.fill_calibration import CalibBucket, OrderKind\nfrom trader_domain.guard_wire import GateOrigin\n")
domain = replace_once(domain,
    "def _association(\n",
    "def _dispatch_origin_matches(intent: TradeIntent, dispatch: DispatchRecord) -> bool:\n"
    "    if dispatch.origin is GateOrigin.SYSTEM:\n"
    "        # Original protection/close dispatch facts, never authority from this DATA.\n"
    "        return dispatch.reduce_only or dispatch.safety_exit\n"
    "    return dispatch.origin.value == intent.origin.value\n\n\n"
    "def _association(\n")
domain = replace_once(domain,
    "        or dispatch.origin.value != intent.origin.value\n",
    "        or not _dispatch_origin_matches(intent, dispatch)\n")
domain = replace_once(domain,
    "        contexts[0].origin != reference.intent.origin.value\n",
    "        contexts[0].origin != reference.dispatch.origin.value\n")
sources[OWN[0]] = domain

service = sources[OWN[1]]
service = replace_once(service,
    "class CostReferenceRead:\n",
    "def _propagate_interruption(interrupted: asyncio.CancelledError | None) -> None:\n"
    "    if interrupted is not None:\n"
    "        raise interrupted\n\n\n"
    "class CostReferenceRead:\n")
service = replace_once(service,
    "            if interrupted is not None:\n                raise interrupted\n            return result\n        except BaseException as error:\n            self._error = error\n            raise\n        finally:\n            self._pending = False\n",
    "            _propagate_interruption(interrupted)\n        except BaseException as error:\n            self._error = error\n            raise\n        else:\n            return result\n        finally:\n            self._pending = False\n")
service = replace_once(service,
    "                    result = await asyncio.shield(task)\n                    return result, interrupted\n",
    "                    result = await asyncio.shield(task)\n")
service = replace_once(service,
    "                    raise\n        except BaseException as error:\n            self._error = error\n            raise\n        finally:\n            self._busy = False\n",
    "                    raise\n                else:\n                    return result, interrupted\n        except BaseException as error:\n            self._error = error\n            raise\n        finally:\n            self._busy = False\n")
sources[OWN[1]] = service

test = sources[OWN[2]]
test = replace_once(test,
    "def reference(*, origin: IntentOrigin = IntentOrigin.AI, closing: bool = False) -> ProspectiveCostReference:\n",
    "def reference(\n    *, origin: IntentOrigin = IntentOrigin.AI, closing: bool = False,\n    dispatch_origin: GateOrigin | None = None,\n) -> ProspectiveCostReference:\n")
test = replace_once(test,
    "    key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)\n",
    "    actual_origin = GateOrigin(origin.value) if dispatch_origin is None else dispatch_origin\n"
    "    key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)\n")
test = replace_once(test,
    "cid, request, hashlib.sha256(request).hexdigest(), Side.BUY, D(10), False,\n        GateOrigin(origin.value), None, False, \"DB\", 3000, 9_000_000_000,",
    "cid, request, hashlib.sha256(request).hexdigest(), Side.BUY, D(10), closing,\n        actual_origin, None, closing, \"DB\", 3000, 9_000_000_000,")
test = replace_once(test,
    "        dispatch_key=ref.dispatch.key, origin=ref.intent.origin.value,\n",
    "        dispatch_key=ref.dispatch.key, origin=ref.dispatch.origin.value,\n")
test = replace_once(test,
    "@pytest.mark.parametrize(\"origin\", [IntentOrigin.AI, IntentOrigin.SYSTEM, IntentOrigin.MANUAL])\n"
    "def test_original_three_origins_preserve_manual_exclusion_without_excluding_system(\n"
    "    origin: IntentOrigin,\n) -> None:\n    ref = reference(origin=origin)\n",
    "@pytest.mark.parametrize(\n    (\"origin\", \"dispatch_origin\", \"closing\"),\n    [\n"
    "        (IntentOrigin.AI, GateOrigin.AI, False),\n"
    "        (IntentOrigin.AI, GateOrigin.SYSTEM, True),\n"
    "        (IntentOrigin.MANUAL, GateOrigin.MANUAL, False),\n    ],\n)\n"
    "def test_original_three_origins_preserve_manual_exclusion_without_excluding_system(\n"
    "    origin: IntentOrigin, dispatch_origin: GateOrigin, closing: bool,\n) -> None:\n"
    "    ref = reference(origin=origin, dispatch_origin=dispatch_origin, closing=closing)\n")
test = replace_once(test,
    "    ref = reference(origin=IntentOrigin.SYSTEM, closing=True)\n",
    "    ref = reference(origin=IntentOrigin.AI, dispatch_origin=GateOrigin.SYSTEM, closing=True)\n")
test = replace_once(test,
    "    assert ref.intent.entry_direction is None\n",
    "    assert ref.intent.entry_direction is None\n"
    "    assert ref.intent.origin is IntentOrigin.AI\n"
    "    assert ref.dispatch.origin is GateOrigin.SYSTEM\n"
    "    assert ref.dispatch.reduce_only\n"
    "    assert ref.dispatch.safety_exit\n")
test += "\n\ndef test_system_without_original_protective_dispatch_facts_is_not_associated() -> None:\n"
test += "    with pytest.raises(ValueError, match=\"original PAPER\"):\n"
test += "        reference(dispatch_origin=GateOrigin.SYSTEM)\n"
test += "\n\ndef test_manual_protective_system_dispatch_remains_excluded_without_reading_fills() -> None:\n"
test += "    ref = reference(origin=IntentOrigin.MANUAL, dispatch_origin=GateOrigin.SYSTEM, closing=True)\n"
test += "    assert CostReferenceReason.MANUAL in ref.reasons\n"
test += "    assert ref.estimate is None\n"
test += "    joined = join_cost_reference(ref, result_data(ref), fill_index=0)\n"
test += "    assert joined.fill is None\n"
test += "    assert joined.fill_audit is None\n"
test = named_constructor_arguments(test)
sources[OWN[2]] = test

for name in OWN[2:]:
    sources[name] = split_assertions(sources[name])
    # PT018 may flatten one nested AND per pass; continue until no top AND remains.
    sources[name] = split_assertions(sources[name])

for name, source in sources.items():
    tree = ast.parse(source, filename=name)
    compile(tree, name, "exec")
    target = OUT / "after" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(source.encode("utf-8"))

association = {
    "status": "ISOLATED_SUCCESSOR_PENDING_ROOT_FORMAT_CLI_AND_SAME_REVIEW",
    "source_before": before,
    "source_after": {name: digest((OUT / "after" / name).read_bytes()) for name in OWN},
    "old_candidate_manifest": digest((OLD / "manifest.json").read_bytes()),
    "old_candidate_unchanged": True,
    "original_p12_unchanged": {},
    "runtime_field_imports_required": {
        "DispatchRecord": "ProspectiveCostReference.dispatch",
        "CoreFill": "CostReferenceJoin.fill",
        "CoreFillAudit": "CostReferenceJoin.fill_audit",
        "InstrumentKey": "CalibrationSourceCut.key",
    },
    "tc001": "Runtime Pydantic/TypeAdapter fields; imports retained. Root confirmed LabModel absent from runtime-evaluated-base-classes. No fake use/ignore/config edit.",
    "semantic_delta": "Only actual protective SYSTEM DispatchOrigin association with original reduce_only/safety_exit, underlying original IntentOrigin AI/MANUAL unchanged; fill context follows actual dispatch origin. No permission from DATA.",
    "try_flow": "Same original interruption raised in helper WITHIN original try/except coverage; plain returns moved to else only. result/error/pending/FULL ACK semantics retained.",
    "fixture_calls": "DispatchRecord/CoreFill/CoreOrder positional arguments mapped by exact current dataclass field declarations, same values; no enum invented.",
    "assertions": "AND predicates split in original left-to-right failure order; no predicate removed.",
    "checks": {"ast_compile4": "PASS", "ruff_format_mypy": "PENDING_ROOT", "runtime_sql_tests": "UNRUN"},
}
for name in ("src/trader_domain/cost_model.py", "src/trader_domain/data_manifest.py"):
    actual = (AUTHOR / name).read_bytes()
    old = (OLD / "after" / name).read_bytes()
    if actual != old:
        raise ValueError("original P12 source changed")
    association["original_p12_unchanged"][name] = digest(actual)
patch = ""
for name in OWN:
    patch += "".join(difflib.unified_diff(
        (AUTHOR / name).read_text(encoding="utf-8").splitlines(keepends=True),
        sources[name].splitlines(keepends=True), fromfile="a/" + name, tofile="b/" + name))
(OUT / "delta-v2-v3.patch").write_bytes(patch.encode())
association["delta_sha256"] = digest(patch.encode())
(OUT / "association.json").write_text(json.dumps(association, indent=2) + "\n", encoding="utf-8")
print(json.dumps(association, indent=2))
