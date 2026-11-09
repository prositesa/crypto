"""Append only the three explicitly released defining completions."""

import hashlib
import json
import subprocess
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p5-native-paper-system-settings"
Q = Path(__file__).parent
BASE = "0f4bf8edc6a152f63126503cc9c3c6f4c97f7763"

definitions = {
    "src/trader_domain/exec_plan.py": '''

# Defining completion precedes every native settings consumer import.
def _complete_native_paper_setting_envelope():
    namespace = globals()
    original = _envelope
    code, original_globals = original.__code__, original.__globals__
    closure = original.__closure__
    contents = tuple(cell.cell_contents for cell in closure or ())

    def definition():
        if (
            namespace.get("_envelope") is not original
            or original.__code__ is not code
            or original.__globals__ is not original_globals
            or original.__closure__ is not closure
            or any(
                cell.cell_contents is not value
                for cell, value in zip(closure or (), contents, strict=True)
            )
        ):
            raise ValueError("PAPER_SETTINGS_ORIGINAL_ENVELOPE_REQUIRED")
        return original

    return definition


_native_paper_setting_envelope = _complete_native_paper_setting_envelope()
_NATIVE_PAPER_SETTING_ENVELOPE_ROLE = (
    _native_paper_setting_envelope,
    _native_paper_setting_envelope.__code__,
    _native_paper_setting_envelope.__globals__,
    _native_paper_setting_envelope.__closure__,
    tuple(cell.cell_contents for cell in _native_paper_setting_envelope.__closure__ or ()),
)
del _complete_native_paper_setting_envelope
''',
    "src/trader_domain/risk_evaluate.py": '''

# Original H5 DATA check, captured before a service can replace its public name.
def _complete_native_paper_setting_check():
    namespace = globals()
    original = check_setting_change
    code, original_globals = original.__code__, original.__globals__
    closure = original.__closure__
    contents = tuple(cell.cell_contents for cell in closure or ())

    def definition():
        if (
            namespace.get("check_setting_change") is not original
            or original.__code__ is not code
            or original.__globals__ is not original_globals
            or original.__closure__ is not closure
            or any(
                cell.cell_contents is not value
                for cell, value in zip(closure or (), contents, strict=True)
            )
        ):
            raise ValueError("PAPER_SETTINGS_ORIGINAL_H5_REQUIRED")
        return original

    return definition


_native_paper_setting_check = _complete_native_paper_setting_check()
_NATIVE_PAPER_SETTING_CHECK_ROLE = (
    _native_paper_setting_check,
    _native_paper_setting_check.__code__,
    _native_paper_setting_check.__globals__,
    _native_paper_setting_check.__closure__,
    tuple(cell.cell_contents for cell in _native_paper_setting_check.__closure__ or ()),
)
del _complete_native_paper_setting_check
''',
    "src/trader/execution/settings_writes.py": '''

# No settings algorithm changes: consumers obtain the originals from this completion.
def _complete_native_paper_settings_writer():
    namespace = globals()
    kinds = (SettingsWriter, SettingTarget, SettingsOutcome, SettingAuditEntry)
    classes = tuple(
        (kind.__name__, kind, kind.__mro__, tuple(vars(kind).items())) for kind in kinds
    )
    functions = tuple(
        (kind, name, value, value.__code__, value.__globals__)
        for kind in kinds
        for name, value in vars(kind).items()
        if hasattr(value, "__code__")
    )
    exchange_code = _exchange_code
    exchange_role = (exchange_code.__code__, exchange_code.__globals__)

    def definition():
        if (
            any(
                namespace.get(name) is not kind
                or kind.__mro__ != mro
                or tuple(vars(kind)) != tuple(name for name, _value in layout)
                or any(vars(kind).get(name) is not value for name, value in layout)
                for name, kind, mro, layout in classes
            )
            or any(
                vars(kind).get(name) is not value
                or value.__code__ is not code
                or value.__globals__ is not original_globals
                for kind, name, value, code, original_globals in functions
            )
            or namespace.get("_exchange_code") is not exchange_code
            or exchange_code.__code__ is not exchange_role[0]
            or exchange_code.__globals__ is not exchange_role[1]
        ):
            raise SettingsError("PAPER_SETTINGS_ORIGINAL_WRITER_REQUIRED")
        return kinds

    return definition


_native_paper_settings_writer = _complete_native_paper_settings_writer()
_NATIVE_PAPER_SETTINGS_WRITER_ROLE = (
    _native_paper_settings_writer,
    _native_paper_settings_writer.__code__,
    _native_paper_settings_writer.__globals__,
    _native_paper_settings_writer.__closure__,
    tuple(cell.cell_contents for cell in _native_paper_settings_writer.__closure__ or ()),
)
del _complete_native_paper_settings_writer
''',
}
proof = {"grade": "EOF_ONLY_SOURCE_WIP_NO_NATIVE", "base": BASE, "files": {}}
for relative, addition in definitions.items():
    original = subprocess.run(
        ["git", "show", f"{BASE}:{relative}"], cwd=R, capture_output=True, check=True
    ).stdout
    path = W / relative
    actual = path.read_bytes()
    assert actual == original, relative
    payload = original + addition.encode("utf-8")
    path.write_bytes(payload)
    proof["files"][relative] = {
        "old_sha256": hashlib.sha256(original).hexdigest(),
        "new_sha256": hashlib.sha256(payload).hexdigest(),
        "old_prefix_exact": payload[:len(original)] == original,
    }
(Q / "EOF_EXPORTS_BEFORE_AFTER_E11.json").write_text(
    json.dumps(proof, indent=2) + "\n", encoding="utf-8"
)
print(json.dumps(proof, indent=2))
