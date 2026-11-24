"""Prepare additive review-only Gate hooks from exact Source8; never edit tracked source."""

import ast
import difflib
import json
import subprocess
from pathlib import Path

PACKET = Path(__file__).parent
CARRIER = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-trade-portal-native-01a20b61")
BASE = "59016bd750c82c31467cf7a4bf73207fda908a67"

def source(name: str) -> str:
    return subprocess.run(["git", "-C", str(CARRIER), "show", BASE + ":" + name], check=True, capture_output=True).stdout.decode()
original = source("scripts/linux_gate.py")
text = original
edits = []


def change(old: str, new: str, count: int = 1) -> None:
    global text
    actual = text.count(old)
    if actual != count:
        raise ValueError((old[:90], actual, count))
    text = text.replace(old, new)
    edits.append({"old": old, "new": new, "matches": count})


change('if self.root_control == "core-trade" and (self.leg != "B" or self.target != "test"):',
       'if self.root_control in {"core-trade", "core-trade-portal"} and (self.leg != "B" or self.target != "test"):')
old = '        "core-trade",\n'
change(old, old + '        "core-trade-portal",\n', text.count(old))
change('\n        core_trade: bool = False,\n', '\n        core_trade: bool = False,\n        trade_portal: bool = False,\n')
change('        if core_trade:\n            if scope.directory is None:',
       '        if trade_portal:\n            if scope.directory is None:\n                raise InfraError("Trade Portal scope retired")\n            _trade_portal_control_module().prove_removed(scope.directory)\n        if core_trade:\n            if scope.directory is None:')
change('            if cli or core_trade\n', '            if cli or core_trade or trade_portal\n')
change('\n    core_trade: bool = False,\n', '\n    core_trade: bool = False,\n    trade_portal: bool = False,\n')
change('    if core_trade:\n        try:\n            artifacts = _core_trade_control_module().fresh_artifacts(source, cache)',
       '    if trade_portal:\n        try:\n            artifacts = _trade_portal_control_module().fresh_artifacts(source, cache, read=_role_host_artifact)\n        except (RuntimeError, ValueError, KeyError, TypeError) as error:\n            raise InfraError("closed native Trade Portal source or wheel payload refused") from error\n    elif core_trade:\n        try:\n            artifacts = _core_trade_control_module().fresh_artifacts(source, cache)')
change('        "format": "linux-gate.core-trade-payload.v1"\n',
       '        "format": "linux-gate.core-trade-portal-payload.v1"\n        if trade_portal\n        else "linux-gate.core-trade-payload.v1"\n')
change('    return (\n        _role_prepare_courier(staging, pack, _root_role_cache(), core_trade=True)',
       '    return (\n        _role_prepare_courier(staging, pack, _root_role_cache(), trade_portal=True)\n        if job.root_control == "core-trade-portal"\n        else _role_prepare_courier(staging, pack, _root_role_cache(), core_trade=True)')
change('    if case == "core-trade":\n',
       '    if case == "core-trade-portal":\n        report = cast("dict[str, Any]", _trade_portal_control_module().run())\n        fence.retire(scope, trade_portal=True)\n        return report\n    if case == "core-trade":\n')
change('        if job.root_control == "core-trade":\n',
       '        if job.root_control == "core-trade-portal":\n            for name in ("linux_trade_portal_control.py", "linux_trade_portal_data.py"):\n                pins[name] = hashlib.sha256((ROOT / "scripts" / name).read_bytes()).hexdigest()\n        if job.root_control == "core-trade":\n')
change('    findings = (\n        _core_trade_control_module().findings(',
       '    findings = (\n        _trade_portal_control_module().findings(\n            result or {},\n            counts["role_inputs"],\n            {name: hashlib.sha256((ROOT / "scripts" / name).read_bytes()).hexdigest()\n             for name in ("linux_gate.py", "linux_si9_root_control.py", "linux_trade_portal_control.py", "linux_trade_portal_data.py")},\n        )\n        if job.root_control == "core-trade-portal"\n        else _core_trade_control_module().findings(')
change('                "NATIVE_CORE_TRADE_COMPONENT_ONLY"\n',
       '                "NATIVE_TRADE_PORTAL_CONTROL_ONLY"\n                if job.root_control == "core-trade-portal"\n                else "NATIVE_CORE_TRADE_COMPONENT_ONLY"\n')
change('def _core_trade_control_module() -> Any:', '''def _trade_portal_control_module() -> Any:  # noqa: ANN401 -- Protected fixed workflow helper.
    """One finite three-role test case; no caller module/path/command API."""
    path = ROOT / "scripts/linux_trade_portal_control.py"
    name = "_closed_trade_portal_control"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise InfraError("native Trade Portal helper unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _core_trade_control_module() -> Any:''')
# Do not open or hash any existing bootstrap*.toml, even a public example or an
# OID alias of one. The decision is made on Git names/OIDs before content reads.
# Legacy cases retain their exact original public source behavior by default.
change('    ignored: bytes\n\n\n', '    ignored: bytes\n    omit_bootstrap: bool = False\n\n\n')
change('def _public_source_metadata(*, all_public: bool = False) -> _PublicSource:',
       'def _public_source_metadata(*, all_public: bool = False, omit_bootstrap: bool = False) -> _PublicSource:')
change('    public = _public_metadata_filter(rows, ignored, denied_oids=_PUBLIC_DENIED_OIDS)\n    if not public or (all_public and public != rows):',
       '    excluded = frozenset(oid for name, _mode, oid in rows\n                         if omit_bootstrap and fnmatch.fnmatchcase(name.rsplit("/", 1)[-1].lower(), "bootstrap*.toml"))\n    public = _public_metadata_filter(rows, ignored, denied_oids=_PUBLIC_DENIED_OIDS | excluded)\n    admissible = tuple(row for row in rows if row[2] not in excluded)\n    if not public or (all_public and public != admissible):')
change('return _PublicSource(head, tree, rows, public, index, ignored)',
       'return _PublicSource(head, tree, rows, public, index, ignored, omit_bootstrap)')
change('_public_source_metadata() != sealed',
       '_public_source_metadata(omit_bootstrap=sealed.omit_bootstrap) != sealed',
       text.count('_public_source_metadata() != sealed'))
change('    sealed = _public_source_metadata(all_public=all_public)\n',
       '    sealed = _public_source_metadata(all_public=all_public, omit_bootstrap=job.root_control == "core-trade-portal")\n')
change('_public_source_metadata(all_public=not release)',
       '_public_source_metadata(all_public=not release, omit_bootstrap=job.root_control == "core-trade-portal")',
       text.count('_public_source_metadata(all_public=not release)'))
si9 = source("scripts/linux_si9_root_control.py")
needle = '        # Core Trade owns only its protected nonce subtree, not global role prefixes.\n'
addition = '''        "core-trade-portal": (
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
        ),
'''
if si9.count(needle) != 1:
    raise ValueError("Source8 precondition anchor moved")
si9_new = si9.replace(needle, addition + needle)
patches = []
for name, before, after in (
    ("scripts/linux_gate.py", original, text),
    ("scripts/linux_si9_root_control.py", si9, si9_new),
):
    ast.parse(after)
    for group, content in (("source", after), ("before", before)):
        destination = PACKET / group / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content, encoding="utf-8", newline="\n")
    patches.extend(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                                     fromfile="a/" + name, tofile="b/" + name))
(PACKET / "gate-hooks.patch").write_text("".join(patches), encoding="utf-8", newline="\n")
(PACKET / "gate-hook-transforms.json").write_text(json.dumps(edits, indent=2) + "\n", encoding="utf-8", newline="\n")
print("Exact additive transforms:", len(edits))
