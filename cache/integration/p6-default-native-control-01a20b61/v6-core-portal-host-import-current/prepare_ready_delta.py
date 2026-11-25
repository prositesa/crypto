"""Prepare exact inherited/raw evidence reader; current repair facts remain unbound."""

from pathlib import Path

A = Path(__file__).resolve().parent
R = A.parent / "v5-independent-e6da-diag-r3-producer"
raw = (R / "component_ready.py").read_text(encoding="utf-8")
raw = raw.replace('HEAD = "e6da23e7697c4a26d212c474536696e50880c976"', 'PARENT_HEAD = "e6da23e7697c4a26d212c474536696e50880c976"\nHEAD = "UNBOUND_CORRECTED_SOURCE"')
raw = raw.replace('    _require(\n        before["head"] == HEAD', '    _require(HEAD != "UNBOUND_CORRECTED_SOURCE", "HOLD: actual corrected source bindings unavailable")\n    _require(\n        before["head"] == HEAD', 1)
raw = raw.replace('old, HEAD])', 'old, PARENT_HEAD])')
raw = raw.replace('value["head"] == HEAD\n            and value["tree"] == before["tree"]', 'value["head"] == PARENT_HEAD\n            and value["tree"] == subprocess.check_output(["git", "-C", str(source), "rev-parse", PARENT_HEAD + "^{tree}"]).decode().strip()')
raw = raw.replace('summary["head"] == HEAD', 'summary["head"] == PARENT_HEAD')
raw += '''
    _verify_repair_delta(source, before)


def _verify_repair_delta(source: Path, before: Mapping[str, Any]) -> None:
    """Actual helper-only source proof precedes raw current review/PG/x86 reads."""
    repair = C / ".cache/integration/p6-core-portal-host-import-01a20b61/v1"
    guard = _object(repair / "SOURCE-GUARD.json")
    path = "scripts/linux_trade_portal_control.py"
    changed = subprocess.check_output(["git", "-C", str(source), "diff", "--name-only", PARENT_HEAD, HEAD]).decode().splitlines()
    _require([n for n in changed if not n.startswith("docs/")] == [path], "Repair changed another code input")
    _require(guard["status"] == "IMPORT_ONLY_REPAIR_AST_AND_INVERSE_HELD" and guard["base"] == PARENT_HEAD and guard["path"] == path and guard["two_import_hunks"] is True and guard["entire_other_ast_held"] is True and guard["whole_inverse_exact"] is True, "Actual import-only source proof differs")
    _require(hashlib.sha256((source / path).read_bytes()).hexdigest() == guard["after_sha256"] == "55847bb45d7cee0fa50a9f073d007a3f87928dd068ab1bd4102df544f6bbe7e2", "Corrected helper input differs")
    _require(before["head"] == HEAD, "Current correction source differs")
    raise RuntimeError("HOLD: raw current review/static/x86 bindings not yet supplied")
'''
(A / "component_ready.py").write_text(raw, encoding="utf-8", newline="\n")
