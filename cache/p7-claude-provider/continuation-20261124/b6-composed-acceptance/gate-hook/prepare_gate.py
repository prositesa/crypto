"""CACHE-only bounded Gate proposal; development text transformation, no product import."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "source/scripts/linux_gate.py"
text = (ROOT / "before/scripts/linux_gate.py").read_text(encoding="utf-8")


def replace_once(before: str, after: str) -> None:
    global text
    if text.count(before) != 1:
        raise ValueError(f"expected one exact context, found {text.count(before)}: {before[:90]}")
    text = text.replace(before, after)


replace_once(
    '_PUBLIC_NATIVE_CASES: Final = _BRAIN_CLI_NATIVE_CASES | {RELEASE_NATIVE_CASE}',
    'BRAIN_COMPOSED_NATIVE_CASE: Final = "brain-b6-composed"\n'
    '_PUBLIC_NATIVE_CASES: Final = _BRAIN_CLI_NATIVE_CASES | {\n'
    '    RELEASE_NATIVE_CASE, BRAIN_COMPOSED_NATIVE_CASE\n'
    '}',
)

# Only the closed case joins the existing finite dispatch lists. No wildcard/callback entry.
text = text.replace(
    '            BRAIN_CLI_APPROVED_NATIVE_CASE,\n',
    '            BRAIN_CLI_APPROVED_NATIVE_CASE,\n            BRAIN_COMPOSED_NATIVE_CASE,\n',
)
text = text.replace(
    '        BRAIN_CLI_APPROVED_NATIVE_CASE,\n',
    '        BRAIN_CLI_APPROVED_NATIVE_CASE,\n        BRAIN_COMPOSED_NATIVE_CASE,\n',
)
# Indentation-specific replacement above also matches inner lists; remove duplicates only there.
text = text.replace(
    '        BRAIN_COMPOSED_NATIVE_CASE,\n            BRAIN_COMPOSED_NATIVE_CASE,\n',
    '            BRAIN_COMPOSED_NATIVE_CASE,\n',
)
replace_once(
    '        if self.root_control in {"core-trade", "core-trade-portal"} and (',
    '        if self.root_control == BRAIN_COMPOSED_NATIVE_CASE and (\n'
    '            self.leg != "B" or self.target != "test2"\n'
    '        ):\n'
    '            raise UsageError("brain B6 accepts only one closed B job on Phase7 target test2")\n'
    '        if self.root_control in {"core-trade", "core-trade-portal"} and (',
)
replace_once(
    '    def run_brain_cli_approved_install(self) -> dict[str, Any]: ...',
    '    def run_brain_cli_approved_install(self) -> dict[str, Any]: ...\n\n'
    '    def run_brain_composed_fixture(self) -> dict[str, Any]: ...',
)
replace_once(
    '        brain_cli_approved: bool = False,\n    ) -> None:',
    '        brain_cli_approved: bool = False,\n'
    '        brain_composed: bool = False,\n    ) -> None:',
)
replace_once(
    '        if release or brain_cli:\n            _release_prefix_absence(self.run, brain_cli=brain_cli, approved=brain_cli_approved)',
    '        if release or brain_cli:\n'
    '            _release_prefix_absence(self.run, brain_cli=brain_cli, approved=brain_cli_approved)\n'
    '        if brain_composed:\n'
    '            if scope.directory is None:\n'
    '                raise InfraError("brain B6 scope retired")\n'
    '            _trade_portal_control_module()._data_module().prove_restored(scope.directory)  # noqa: SLF001 -- Original retained /data restoration witness.\n'
    '            _brain_composed_prefix_absence()',
)
replace_once(
    '\ndef _root_role_uncertain(record: Mapping[str, Any]) -> bool:',
    '\ndef _brain_composed_prefix_absence() -> None:\n'
    '    """Fixed B6 fixture destinations only; refusal never retires its uncertainty marker."""\n'
    '    for raw in ("/run/brain", "/data/bin", "/home/ai"):\n'
    '        try:\n'
    '            Path(raw).lstat()\n'
    '        except FileNotFoundError:\n'
    '            continue\n'
    '        raise InfraError("brain B6 fixture prefix is not proven retired")\n\n\n'
    'def _root_role_uncertain(record: Mapping[str, Any]) -> bool:',
)
replace_once(
    '    if case == BRAIN_CLI_APPROVED_NATIVE_CASE:\n        report = module.run_brain_cli_approved_install()',
    '    if case == BRAIN_COMPOSED_NATIVE_CASE:\n'
    '        report = module.run_brain_composed_fixture()\n'
    '        fence.retire(scope, brain_composed=True)\n'
    '    elif case == BRAIN_CLI_APPROVED_NATIVE_CASE:\n'
    '        report = module.run_brain_cli_approved_install()',
)
replace_once(
    '    if job.root_control in _BRAIN_CLI_NATIVE_CASES and not _BRAIN_CLI_REQUIRED_SOURCE.issubset(\n'
    '        row[0] for row in sealed.public\n'
    '    ):\n'
    '        raise InfraError("brain CLI required public source closure unavailable")',
    '    if job.root_control in _BRAIN_CLI_NATIVE_CASES and not _BRAIN_CLI_REQUIRED_SOURCE.issubset(\n'
    '        row[0] for row in sealed.public\n'
    '    ):\n'
    '        raise InfraError("brain CLI required public source closure unavailable")\n'
    '    if job.root_control == BRAIN_COMPOSED_NATIVE_CASE:\n'
    '        _brain_composed_source_closure({row[0] for row in sealed.public})',
)
replace_once(
    '    captured, rows = _role_pack_inputs(pack)\n'
    '    if (\n'
    '        captured != source\n'
    '        or _public_source_metadata(omit_bootstrap=sealed.omit_bootstrap) != sealed\n'
    '    ):\n'
    '        raise InfraError("native release public source binding refused")',
    '    if case == BRAIN_COMPOSED_NATIVE_CASE:\n'
    '        _brain_composed_source_closure(set(source))\n'
    '    captured, rows = _role_pack_inputs(pack)\n'
    '    if (\n'
    '        captured != source\n'
    '        or _public_source_metadata(omit_bootstrap=sealed.omit_bootstrap) != sealed\n'
    '    ):\n'
    '        raise InfraError("native release public source binding refused")',
)
replace_once(
    '    artifacts = {"release-inputs.json": recipe}\n    if case == BRAIN_CLI_APPROVED_NATIVE_CASE:',
    '    artifacts = {"release-inputs.json": recipe}\n'
    '    if case == BRAIN_COMPOSED_NATIVE_CASE:\n'
    '        artifacts.update(_brain_composed_artifacts(source, _root_role_cache()))\n'
    '    if case == BRAIN_CLI_APPROVED_NATIVE_CASE:',
)
replace_once(
    '        else brain_cli_approved_native_findings(result or {}, counts["role_inputs"], run)',
    '        else brain_composed_native_findings(result or {}, counts["role_inputs"], run)\n'
    '        if job.root_control == BRAIN_COMPOSED_NATIVE_CASE\n'
    '        else brain_cli_approved_native_findings(result or {}, counts["role_inputs"], run)',
)
replace_once(
    '                else "NATIVE_APPROVED_BRAIN_CLI_COMPONENT_ONLY"',
    '                else "NATIVE_BRAIN_B6_COMPOSED_TWO_CASES_ONLY"\n'
    '                if job.root_control == BRAIN_COMPOSED_NATIVE_CASE\n'
    '                else "NATIVE_APPROVED_BRAIN_CLI_COMPONENT_ONLY"',
)

# Definitions are kept in separate CACHE text for review and inserted verbatim below.
replace_once('\nRELEASE_MIN_EPOCH: Final =', (ROOT / 'constants.py.txt').read_text(encoding='utf-8') + '\nRELEASE_MIN_EPOCH: Final =')
replace_once('\ndef _release_source_epoch(head: str) -> int:', (ROOT / 'artifacts.py.txt').read_text(encoding='utf-8') + '\ndef _release_source_epoch(head: str) -> int:')
replace_once('\ndef brain_cli_native_findings(', (ROOT / 'findings.py.txt').read_text(encoding='utf-8') + '\ndef brain_cli_native_findings(')
SOURCE.write_text(text, encoding="utf-8", newline="\n")
