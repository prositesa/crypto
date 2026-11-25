"""Bind only actual corrected source/review/static; leave actual x86 digest unbound."""

from pathlib import Path

A = Path(__file__).resolve().parent
R = A.parent / "v5-independent-e6da-diag-r3-producer"
HEAD = "66488808ed24257d6cdec9c03cad1c82d576f023"
for name in ("native_courier.py", "native_bindings.py", "run_current_diagnostic.py"):
    raw = (A / name).read_text(encoding="utf-8")
    raw = raw.replace("UNBOUND_CORRECTED_SOURCE", HEAD)
    (A / name).write_text(raw, encoding="utf-8", newline="\n")
raw = (R / "component_ready.py").read_text(encoding="utf-8")
raw = raw.replace('HEAD = "e6da23e7697c4a26d212c474536696e50880c976"', 'HEAD = "'+HEAD+'"\nPARENT_HEAD = "e6da23e7697c4a26d212c474536696e50880c976"\nEXPECTED_ARCHIVE = "UNBOUND_CURRENT_X86"')
raw = raw.replace('LABEL = "DIAG-P6-CORE-PORTAL-E6DA-X86-B-20261125"', 'LABEL = "DIAG-P6-CORE-PORTAL-HOSTFIX-6648-X86-B-20261125"')
raw = raw.replace('C / ".cache/integration/p6-independent-core-portal-diag-01a20b61/v1/X86-COMPONENT-RESULT.json"', 'C / ".cache/integration/p6-core-portal-host-import-01a20b61/v1/X86-COMPONENT-RESULT.json"')
raw = raw.replace('PUBLIC = C / ".cache/integration/p6-public-okx-main-01a20b61/v1"', 'PUBLIC = C / ".cache/integration/p6-public-okx-main-01a20b61/v1"\nREPAIR = C / ".cache/integration/p6-core-portal-host-import-01a20b61/v1"')
raw = raw.replace('    _require(\n        before["head"] == HEAD', '    _require(EXPECTED_ARCHIVE != "UNBOUND_CURRENT_X86", "HOLD: actual current x86 evidence is not yet bound")\n    _require(\n        before["head"] == HEAD', 1)
raw = raw.replace('pg = PUBLIC / "bounded-static"', 'pg = REPAIR / "bounded-static"')
raw = raw.replace('process["terminal"] is True and process["exit"] == 0,', 'process["terminal"] is True and process["exit"] == 0 and process["head"] == HEAD and process["base"] == PARENT_HEAD and process["source_unchanged"] is True and process["tool_unchanged"] is True,')
raw = raw.replace('for old in (review["actual"]["head"], process["head"]):', 'for old in (review["actual"]["head"],):')
raw = raw.replace('old, HEAD])', 'old, PARENT_HEAD])')
raw = raw.replace('    result = _object(RESULT)', '    _verify_repair_delta(source, before)\n    result = _object(RESULT)')
raw = raw.replace('"2672a17857488b3d946c1a063c023a57cef7a862ff8b8cf8f7c5359346e7ff72"', 'EXPECTED_ARCHIVE')
raw = raw.replace('(RESULT.parent / "X86-INPUT-PREFLIGHT.json")', '(C / ".cache/integration/p6-independent-core-portal-diag-01a20b61/v1/X86-INPUT-PREFLIGHT.json")')
raw += '''

def _verify_repair_delta(source: Path, before: Mapping[str, Any]) -> None:
    """Read the original actual one-file reviewer schema without normalization."""
    current_review = REPAIR / "independent-source-review.json"
    _require(hashlib.sha256(current_review.read_bytes()).hexdigest() == "d237295e5aa33ce9e69f9ea8bc7c0c42c04b07c6aca144dbabe573546b8c9401", "Actual import-delta review changed")
    review = _object(current_review)
    _require(review["status"] == "ACTUAL_66488808_HOST_NATIVE_IMPORT_DELTA_SOURCE_CLOSED0" and review["actual_source_closed0_in_stated_scope"] is True and review["findings"] == [] and review["open_source_findings_in_stated_scope"] == 0, "Actual scoped source review is incomplete")
    actual = review["actual"]
    path = "scripts/linux_trade_portal_control.py"
    _require(actual["head"] == HEAD and actual["base"] == PARENT_HEAD and actual["tree"] == before["tree"] and actual["source_path"] == path, "Actual reviewed source differs")
    changed = subprocess.check_output(["git", "-C", str(source), "diff", "--name-only", PARENT_HEAD, HEAD]).decode().splitlines()
    _require([n for n in changed if not n.startswith("docs/")] == [path], "Repair changed another code input")
    guard_path = REPAIR / "SOURCE-GUARD.json"
    _require(hashlib.sha256(guard_path.read_bytes()).hexdigest() == review["source_guard"]["sha256"], "Import-only source guard changed")
    guard = _object(guard_path)
    _require(guard["status"] == "IMPORT_ONLY_REPAIR_AST_AND_INVERSE_HELD" and guard["base"] == PARENT_HEAD and guard["path"] == path and guard["two_import_hunks"] is True and guard["entire_other_ast_held"] is True and guard["whole_inverse_exact"] is True, "Actual import-only source proof differs")
    _require(hashlib.sha256((source / path).read_bytes()).hexdigest() == guard["after_sha256"] == actual["after_sha256"] == "55847bb45d7cee0fa50a9f073d007a3f87928dd068ab1bd4102df544f6bbe7e2", "Corrected helper input differs")
'''
(A / "component_ready.py").write_text(raw, encoding="utf-8", newline="\n")
