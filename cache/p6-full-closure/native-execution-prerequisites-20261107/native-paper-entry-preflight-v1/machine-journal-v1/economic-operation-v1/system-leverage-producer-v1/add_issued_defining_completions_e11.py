from pathlib import Path

W = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-system-settings")
items = [
    ("src/trader_domain/exec_plan.py", "envelope", "_native_paper_setting_envelope", "_NATIVE_PAPER_SETTING_ENVELOPE_ROLE", "_NATIVE_PAPER_SETTING_ENVELOPE_COMPLETION", "_require_native_paper_setting_envelope"),
    ("src/trader_domain/risk_evaluate.py", "check", "_native_paper_setting_check", "_NATIVE_PAPER_SETTING_CHECK_ROLE", "_NATIVE_PAPER_SETTING_CHECK_COMPLETION", "_require_native_paper_setting_check"),
    ("src/trader/execution/settings_writes.py", "writer", "_native_paper_settings_writer", "_NATIVE_PAPER_SETTINGS_WRITER_ROLE", "_NATIVE_PAPER_SETTINGS_WRITER_COMPLETION", "_require_native_paper_settings_writer"),
]
for relative, label, getter, role, completion, require in items:
    p = W / relative
    text = p.read_text(encoding="utf-8")
    assert completion not in text
    addition = f'''

# One defining issuance. No supplied getter, tuple, type or callback creates it.
def _issue_native_paper_setting_{label}_completion() -> tuple[
    object, _SettingCallable[[object], object]
]:
    namespace = globals()
    original: _SettingFunctionType = {getter}
    declaration = {role}
    code, original_globals = original.__code__, original.__globals__
    closure = original.__closure__
    contents = tuple(cell.cell_contents for cell in closure or ())
    issued = object()

    def require(candidate: object) -> object:
        # Identity is checked BEFORE even a getter or a declaration field is read.
        if candidate is not issued:
            raise ValueError("PAPER_SETTINGS_UNISSUED_DEFINING_COMPLETION")
        if (
            namespace.get("{completion}") is not issued
            or namespace.get("{getter}") is not original
            or namespace.get("{role}") is not declaration
            or original.__code__ is not code
            or original.__globals__ is not original_globals
            or original.__closure__ is not closure
            or any(
                cell.cell_contents is not value
                for cell, value in zip(closure or (), contents, strict=True)
            )
        ):
            raise ValueError("PAPER_SETTINGS_DEFINING_COMPLETION_CHANGED")
        return original()

    return issued, require


{completion}, {require} = (
    _issue_native_paper_setting_{label}_completion()
)
del _issue_native_paper_setting_{label}_completion
'''
    p.write_text(text + addition, encoding="utf-8", newline="\n")

p = W / "src/trader/sys/service/paper_settings.py"
text = p.read_text(encoding="utf-8")
text = text.replace("    _NATIVE_PAPER_SETTINGS_WRITER_ROLE,\n    _native_paper_settings_writer,", "    _NATIVE_PAPER_SETTINGS_WRITER_COMPLETION,\n    _require_native_paper_settings_writer,")
text = text.replace("    _NATIVE_PAPER_SETTING_ENVELOPE_ROLE,\n    _native_paper_setting_envelope,", "    _NATIVE_PAPER_SETTING_ENVELOPE_COMPLETION,\n    _require_native_paper_setting_envelope,")
text = text.replace("    _NATIVE_PAPER_SETTING_CHECK_ROLE,\n    _native_paper_setting_check,", "    _NATIVE_PAPER_SETTING_CHECK_COMPLETION,\n    _require_native_paper_setting_check,")
start = text.index("def _definitions() -> None:")
end = text.index("\n\ndef _planning_owner", start)
text = text[:start] + '''def _definitions() -> None:
    # These fixed defining checkers authenticate their opaque original issuance
    # before touching the mutable public getter/declaration. No tuple is origin.
    _require_native_paper_setting_envelope(_NATIVE_PAPER_SETTING_ENVELOPE_COMPLETION)
    _require_native_paper_setting_check(_NATIVE_PAPER_SETTING_CHECK_COMPLETION)
    _require_native_paper_settings_writer(_NATIVE_PAPER_SETTINGS_WRITER_COMPLETION)
''' + text[end:]
p.write_text(text, encoding="utf-8", newline="\n")
print("Issued defining identities now precede all three mutable getter/declaration reads")
