"""CACHE preparation only. Preserve R3 and every prior grant/result."""
import ast
import zipfile
from pathlib import Path

B = Path(__file__).resolve().parent
OLD = B / "v4-r3-disposition"
NEW = B / "v4-r4-disposition-second"
NEW.mkdir(exist_ok=True)
for name in ("native_prefix_retirement.py", "namespace_mechanics.py", "reconstruct_public_records.py", "native_readonly_probe.py"):
    (NEW / name).write_bytes((OLD / name).read_bytes())
body = (OLD / "native_disposition.py").read_text()
body = body.replace('from typing import Any\n', 'from typing import TYPE_CHECKING, Any\n\nif TYPE_CHECKING:\n    from collections.abc import Callable\n')
diag = (B / "v4-precheck-observation/native_disposition.py").read_text()
node = next(n for n in ast.parse(diag).body if isinstance(n, ast.FunctionDef) and n.name == "process_projection")
replacement = ast.get_source_segment(diag, node)
assert replacement is not None
oldnode = next(n for n in ast.parse(body).body if isinstance(n, ast.FunctionDef) and n.name == "process_projection")
oldfn = ast.get_source_segment(body, oldnode)
assert oldfn is not None and body.count(oldfn) == 1
body = body.replace(oldfn, replacement)
anchor = 'class FixedDisposition:'
assert body.count(anchor) == 1
body = body.replace(anchor, '''def arm_namespace_timer(timer: int, fresh: Callable[[], None]) -> None:
    """Never renew an expired resource lifetime into the original final2s phase."""
    fresh()
    os.timerfd_settime_ns(timer, initial=NAMESPACE_NS, interval=0)


''' + anchor)
anchor = '        os.timerfd_settime_ns(self.timer, initial=NAMESPACE_NS, interval=0)'
assert body.count(anchor) == 1
body = body.replace(anchor, '        arm_namespace_timer(self.timer, self.fast)')
oldrun = next(n for n in ast.parse(body).body if isinstance(n, ast.FunctionDef) and n.name == "run")
oldruntext = ast.get_source_segment(body, oldrun)
assert oldruntext is not None
header = oldruntext[:oldruntext.index('\n')]
owned = oldruntext.replace(header, 'def _run_owned(owner: FixedDisposition) -> int:', 1)
owned = owned.replace('    owner = FixedDisposition(probe, core, namespace, expected)\n', '', 1)
anchor = '''        emit(
            "PARTIAL_OR_REFUSED",
            failed_phase=owner.phase,
            error_type=type(error).__name__,
            error=str(error),
            namespace_removed=owner.namespace_removed,
            uncertainty=marker,
        )'''
assert owned.count(anchor) == 1
safe = '''        try:
            emit(
                "PARTIAL_OR_REFUSED",
                failed_phase=owner.phase,
                error_type=type(error).__name__,
                error=str(error),
                namespace_removed=owner.namespace_removed,
                uncertainty=marker,
            )
        except BaseException as secondary:  # noqa: BLE001 -- Evidence failure cannot replace the original P6 primary.
            prior = error.__cause__
            error.__cause__ = BaseExceptionGroup(
                "partial disposition evidence", ([prior] if prior else []) + [secondary]
            )'''
owned = owned.replace(anchor, safe)
public = '''def run(probe: Any, core: Any, namespace: Any, expected: dict[str, Any]) -> int:
    return _run_owned(FixedDisposition(probe, core, namespace, expected))'''
body = body.replace(oldruntext, owned + '\n\n\n' + public)
ast.parse(body)
(NEW / "native_disposition.py").write_text(body, newline="\n")
host = (OLD / "retire_once.py").read_text().replace('LABEL = "DISPOSE-P6-CORE-PORTAL-E694-20261125"', 'LABEL = "DISPOSE-P6-CORE-PORTAL-E694-R4-20261125"')
(NEW / "retire_once.py").write_text(host, newline="\n")
archive = OLD / "public-records-before.zip"
(NEW / archive.name).write_bytes(archive.read_bytes())
public_dir = NEW / "public-records-before"
public_dir.mkdir(exist_ok=False)
with zipfile.ZipFile(archive) as saved:
    for name in saved.namelist():
        assert '/' not in name and '\\' not in name
        (public_dir / name).write_bytes(saved.read(name))
print(NEW)
