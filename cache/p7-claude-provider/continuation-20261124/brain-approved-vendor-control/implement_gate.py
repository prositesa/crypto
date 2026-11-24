from pathlib import Path
p=Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/brain-approved-vendor-control')
f=p/'candidate/scripts/linux_gate.py';s=f.read_text(encoding='utf-8')
def change(old,new,count=1):
 global s
 assert s.count(old)==count,(old[:100],s.count(old),count)
 s=s.replace(old,new)
change('_PUBLIC_NATIVE_CASES: Final = frozenset({RELEASE_NATIVE_CASE, BRAIN_CLI_NATIVE_CASE})','''BRAIN_CLI_APPROVED_NATIVE_CASE: Final = "brain-cli-approved-installed"
_BRAIN_CLI_NATIVE_CASES: Final = frozenset({BRAIN_CLI_NATIVE_CASE, BRAIN_CLI_APPROVED_NATIVE_CASE})
_PUBLIC_NATIVE_CASES: Final = _BRAIN_CLI_NATIVE_CASES | {RELEASE_NATIVE_CASE}
_BRAIN_APPROVED_LEAF: Final = "claude-cli-2.1.292-approved.tar.gz"
_BRAIN_APPROVED_BYTES: Final = 110_318_926
_BRAIN_APPROVED_SHA256: Final = "aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e785a3944f5a69568"
_BRAIN_APPROVED_TAR_SHA256: Final = "ba65b816a32aa7538de48768295524650b886cb50a55d8c74c52438d0285d576"
_BRAIN_APPROVED_ARTIFACT_SHA256: Final = "24caa9e6ff13bf227049a2626f1c816fc895023050f0ec3b12dbf14d897367e0"
_BRAIN_APPROVED_TREE_SHA256: Final = "4e07572b4c67375cb0821c15dd042fcc62e9f2102a02c0113c0e035830725238"''')
change('self.root_control in {"cli-installed", BRAIN_CLI_NATIVE_CASE}','self.root_control in {"cli-installed", *_BRAIN_CLI_NATIVE_CASES}')
# Existing closed case lists gain just the new finite alternative.
for old in ('                BRAIN_CLI_NATIVE_CASE,\n','            BRAIN_CLI_NATIVE_CASE,\n','        BRAIN_CLI_NATIVE_CASE,\n'):
 count=s.count(old)
 if count:s=s.replace(old,old+old.replace('BRAIN_CLI_NATIVE_CASE','BRAIN_CLI_APPROVED_NATIVE_CASE'))
change('if job.root_control == BRAIN_CLI_NATIVE_CASE and not _BRAIN_CLI_REQUIRED_SOURCE.issubset(','if job.root_control in _BRAIN_CLI_NATIVE_CASES and not _BRAIN_CLI_REQUIRED_SOURCE.issubset(')
change('if case == BRAIN_CLI_NATIVE_CASE and not _BRAIN_CLI_REQUIRED_SOURCE.issubset(source):','if case in _BRAIN_CLI_NATIVE_CASES and not _BRAIN_CLI_REQUIRED_SOURCE.issubset(source):')
change('    artifacts = {"release-inputs.json": recipe}','''    artifacts = {"release-inputs.json": recipe}
    if case == BRAIN_CLI_APPROVED_NATIVE_CASE:
        fixed = (
            _root_role_cache()
            / "p7-claude-provider/continuation-20261124/brain-approved-vendor-control"
            / "approved-payload"
            / _BRAIN_APPROVED_LEAF
        )
        approved_bundle = _role_host_artifact(fixed, _BRAIN_APPROVED_BYTES)
        if (
            len(approved_bundle) != _BRAIN_APPROVED_BYTES
            or hashlib.sha256(approved_bundle).hexdigest() != _BRAIN_APPROVED_SHA256
        ):
            raise InfraError("approved brain CLI fixed artifact refused")
        artifacts[_BRAIN_APPROVED_LEAF] = approved_bundle''')
change('        "sidecar_files": 1,','        "sidecar_files": len(artifacts),')
change('            if case == BRAIN_CLI_NATIVE_CASE\n','            if case in _BRAIN_CLI_NATIVE_CASES\n')
change('        "current_producer": {\n            "format": "linux-gate.release-native-inputs.v1",','''        **(
            {"approved_vendor_bundle": {
                "file": _BRAIN_APPROVED_LEAF,
                "size": _BRAIN_APPROVED_BYTES,
                "sha256": _BRAIN_APPROVED_SHA256,
            }} if case == BRAIN_CLI_APPROVED_NATIVE_CASE else {}
        ),
        "current_producer": {
            "format": "linux-gate.release-native-inputs.v1",''')
change('    def run_brain_cli_install(self) -> dict[str, Any]: ...','    def run_brain_cli_install(self) -> dict[str, Any]: ...\n\n    def run_brain_cli_approved_install(self) -> dict[str, Any]: ...')
change('        brain_cli: bool = False,\n    ) -> None:','        brain_cli: bool = False,\n        brain_cli_approved: bool = False,\n    ) -> None:')
change('        if release or brain_cli:\n            _release_prefix_absence(self.run, brain_cli=brain_cli)','''        if brain_cli_approved:
            _release_prefix_absence(self.run, brain_cli=True, approved=True)
        elif release or brain_cli:
            _release_prefix_absence(self.run, brain_cli=brain_cli)''')
change('def _release_prefix_absence(run: str, *, brain_cli: bool = False) -> None:','def _release_prefix_absence(run: str, *, brain_cli: bool = False, approved: bool = False) -> None:')
change('        + (BRAIN_CLI_NATIVE_CASE if brain_cli else RELEASE_NATIVE_CASE)','        + (BRAIN_CLI_APPROVED_NATIVE_CASE if approved else BRAIN_CLI_NATIVE_CASE if brain_cli else RELEASE_NATIVE_CASE)')
change('    if case == BRAIN_CLI_NATIVE_CASE:\n        report = module.run_brain_cli_install()','''    if case == BRAIN_CLI_APPROVED_NATIVE_CASE:
        report = module.run_brain_cli_approved_install()
        fence.retire(scope, brain_cli=True, brain_cli_approved=True)
    elif case == BRAIN_CLI_NATIVE_CASE:
        report = module.run_brain_cli_install()''')
change('def brain_cli_native_findings(  # noqa: PLR0911 -- Each closed native relation has an explicit refusal.\n    result: Mapping[str, Any], inputs: Mapping[str, Any], run: str\n)', 'def _brain_cli_native_findings(  # noqa: PLR0911 -- Each closed native relation has an explicit refusal.\n    result: Mapping[str, Any], inputs: Mapping[str, Any], run: str, *, approved: bool = False\n)')
change('    """Exact synthetic-approval channel/install/restart component, never provider readiness."""','    """Shared actual lifecycle; the approved variant retains the original production pin."""')
old='''    for name in (
        "original_installer_sha256",
        "derived_installer_sha256",
        "artifact_sha256",
        "installed_tree_sha256",
        "fixture_tar_sha256",
        "fixture_context_sha256",
    ):'''
new='''    hash_fields = (
        "original_installer_sha256", "artifact_sha256", "installed_tree_sha256",
        *(("installed_installer_sha256", "tar_sha256", "context_sha256") if approved else
          ("derived_installer_sha256", "fixture_tar_sha256", "fixture_context_sha256")),
    )
    for name in hash_fields:'''
change(old,new)
change('        or report["derived_installer_sha256"] == report["original_installer_sha256"]','''        or (approved and report["installed_installer_sha256"] != report["original_installer_sha256"])
        or (not approved and report["derived_installer_sha256"] == report["original_installer_sha256"])''')
needle='''    consumers, images, replies = (
        report.get(name) for name in ("consumer_children", "image_children", "root_replies")
    )'''
change(needle,'''    if approved and inputs.get("approved_vendor_bundle") != {
        "file": _BRAIN_APPROVED_LEAF, "size": _BRAIN_APPROVED_BYTES, "sha256": _BRAIN_APPROVED_SHA256,
    }:
        return failure
    tar_key = "tar_sha256" if approved else "fixture_tar_sha256"
'''+needle)
change('report["fixture_tar_sha256"]','report[tar_key]',2)
change('''        "format": "linux-gate.root-control.brain-cli-installed.v1",
        "case": BRAIN_CLI_NATIVE_CASE,''','''        "format": ("linux-gate.root-control.brain-cli-approved-installed.v1" if approved else
                   "linux-gate.root-control.brain-cli-installed.v1"),
        "case": BRAIN_CLI_APPROVED_NATIVE_CASE if approved else BRAIN_CLI_NATIVE_CASE,''')
start=s.index('        "fixture_approval_only": True,',s.index('def _brain_cli_native_findings'))
end=s.index('        "root_replies": replies,',start)
s=s[:start]+'''        **{name: report[name] for name in hash_fields},
        **({
            "actual_approved_vendor": True, "approval_data_overridden": False,
            "namespace_test_only": True, "bundle_bytes": _BRAIN_APPROVED_BYTES,
            "bundle_sha256": _BRAIN_APPROVED_SHA256, "tar_bytes": 250_808_320,
            "tar_sha256": _BRAIN_APPROVED_TAR_SHA256, "artifact_bytes": 250_798_072,
            "artifact_sha256": _BRAIN_APPROVED_ARTIFACT_SHA256,
            "installed_tree_sha256": _BRAIN_APPROVED_TREE_SHA256,
        } if approved else {
            "fixture_approval_only": True, "fixture_artifact_bytes": 128,
            "approval_row_replacements": 1,
        }),
'''+s[end:]
change('            "/scratch/brain-cli-installed-" + validate_root_role_run(run)[-32:],','            "/scratch/" + (BRAIN_CLI_APPROVED_NATIVE_CASE if approved else BRAIN_CLI_NATIVE_CASE) + "-" + validate_root_role_run(run)[-32:],')
needle='\ndef release_native_findings(\n'
change(needle,'''
def brain_cli_native_findings(
    result: Mapping[str, Any], inputs: Mapping[str, Any], run: str
) -> list[str]:
    """Original synthetic-approval case keeps its exact report contract."""
    return _brain_cli_native_findings(result, inputs, run)


def brain_cli_approved_native_findings(
    result: Mapping[str, Any], inputs: Mapping[str, Any], run: str
) -> list[str]:
    """Real approved vendor bytes install only inside the retired native namespace."""
    return _brain_cli_native_findings(result, inputs, run, approved=True)

'''+needle)
change('''        else brain_cli_native_findings(result or {}, counts["role_inputs"], run)
        if job.root_control == BRAIN_CLI_NATIVE_CASE''','''        else brain_cli_approved_native_findings(result or {}, counts["role_inputs"], run)
        if job.root_control == BRAIN_CLI_APPROVED_NATIVE_CASE
        else brain_cli_native_findings(result or {}, counts["role_inputs"], run)
        if job.root_control == BRAIN_CLI_NATIVE_CASE''')
change('''                else "NATIVE_BRAIN_CLI_COMPONENT_ONLY"
                if job.root_control == BRAIN_CLI_NATIVE_CASE''','''                else "NATIVE_APPROVED_BRAIN_CLI_COMPONENT_ONLY"
                if job.root_control == BRAIN_CLI_APPROVED_NATIVE_CASE
                else "NATIVE_BRAIN_CLI_COMPONENT_ONLY"
                if job.root_control == BRAIN_CLI_NATIVE_CASE''')
# The native bootstrap authenticates the case+payload table before the one finite exception.
change('def rows_ok(rows):\n','''def approved_payload_rows(binding, role_manifest):
    body = json.loads(role_manifest, object_pairs_hook=pairs)
    if type(body) is not dict or body.get("case") != "brain-cli-approved-installed":
        return False
    leaf = "claude-cli-2.1.292-approved.tar.gz"
    expected = {"size": 110318926,
                "sha256": "aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e785a3944f5a69568"}
    if (binding["format"] != "linux-gate.release-native-bootstrap-binding.v1"
            or body.get("format") != "linux-gate.release-native-payload.v1"
            or body.get("artifacts") != binding["payload"]
            or type(binding["payload"]) is not dict
            or set(binding["payload"]) != {"release-inputs.json", leaf}
            or binding["payload"].get(leaf) != expected):
        refuse()
    return True

def rows_ok(rows, approved=False):
''')
change('''        if type(row["size"]) is not int or not 0 <= row["size"] <= 33554432:
            refuse()''','''        large = (approved and name == "claude-cli-2.1.292-approved.tar.gz"
                 and row == {"size": 110318926,
                             "sha256": "aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e785a3944f5a69568"})
        if type(row["size"]) is not int or row["size"] < 0 or (row["size"] > 33554432 and not large):
            refuse()''')
change('''def unpack(parent, target, packed, rows, mode):
    # No extract/extractall: every path, type, length and byte digest is closed.
    rows_ok(rows)''','''def unpack(parent, target, packed, rows, mode, approved=False):
    # No extract/extractall: every path, type, length and byte digest is closed.
    rows_ok(rows, approved)''')
change('    unpack(parent, "payload", payload_pack, binding["payload"], 0o444)','    unpack(parent, "payload", payload_pack, binding["payload"], 0o444,\n           approved=approved_payload_rows(binding, role_manifest))')
f.write_text(s,encoding='utf-8',newline='\n')
print('Implemented gate approved variant and closed payload-only bootstrap exception')