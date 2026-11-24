"""Prepare only CACHE source from the immutable original brain component packet."""
from pathlib import Path
import ast
import hashlib

AREA = Path(__file__).parent
OLD = AREA.parent / "brain-role-native-control"
logical = "scripts/linux_si9_root_control.py"
original = (OLD / "candidate" / logical).read_bytes()
assert hashlib.sha256(original).hexdigest() == "5f5a66cc55cab9daf411151261a5cc9b6945e8d9a518fe2b4c33a7b0dcccb7d5"
(AREA / "before/scripts").mkdir(parents=True, exist_ok=True)
(AREA / "candidate/scripts").mkdir(parents=True, exist_ok=True)
(AREA / "before" / logical).write_bytes(original)
text = original.decode()
text = text.replace('        "brain-cli-installed": (', '        "brain-cli-approved-installed": (\n            ("caps_drop", ("PRESENT",)),\n            ("caps_required", ("PRESENT",)),\n            ("container", ("TRADER_TEST",)),\n            ("credentials", ("ROOT",)),\n            ("prefix_parents", ("ROOT_SAFE",)),\n            ("prefixes", ("ABSENT",)),\n        ),\n        "brain-cli-installed": (', 1)
text = text.replace('{RELEASE_CASE, BRAIN_CLI_CASE}', '{RELEASE_CASE, BRAIN_CLI_CASE, BRAIN_APPROVED_CASE}')
text = text.replace('if case == BRAIN_CLI_CASE else ()', 'if case in {BRAIN_CLI_CASE, BRAIN_APPROVED_CASE} else ()')
text = text.replace('0o755 if self.case == BRAIN_CLI_CASE else 0o750', '0o755 if self.case in {BRAIN_CLI_CASE, BRAIN_APPROVED_CASE} else 0o750')
old = '    def __init__(self, parent: int, name: str, purpose: str) -> None:\n        super().__init__(parent, name)\n        self.purpose = purpose\n        self.artifacts: dict[str, tuple[int, str]] = {}\n'
new = old.replace('purpose: str) -> None:', 'purpose: str, *, approved_vendor: bool = False) -> None:') + '''        if approved_vendor and purpose == "releases":
            self.artifacts["cli-intake/claude_cli/2.1.292/bundle.tar.gz"] = (
                BRAIN_APPROVED_BUNDLE_BYTES, BRAIN_APPROVED_BUNDLE_SHA256
            )
        elif approved_vendor and name == "bin":
            self.artifacts["claude_cli/2.1.292/bin/claude"] = (
                BRAIN_APPROVED_ARTIFACT_BYTES, BRAIN_APPROVED_ARTIFACT_SHA256
            )
'''
assert text.count(old) == 1
text = text.replace(old, new)
old = 'self.prefixes[raw] = _ReleasePrefix(parent.fd, path.name, purpose)'
new = 'self.prefixes[raw] = _ReleasePrefix(parent.fd, path.name, purpose, approved_vendor=case == BRAIN_APPROVED_CASE)'
assert text.count(old) == 1
text = text.replace(old, new)

tree = ast.parse(text)
payload = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_release_payload')
old = ast.get_source_segment(text, payload)
assert old is not None
new = old.replace('require(type(body["artifacts"]) is dict and set(body["artifacts"]) == {"release-inputs.json"})', '''expected = {"release-inputs.json"}
    if case == BRAIN_APPROVED_CASE:
        expected.add(BRAIN_APPROVED_BUNDLE_NAME)
    require(type(body["artifacts"]) is dict and set(body["artifacts"]) == expected)''')
new = new.replace('for row in body["artifacts"].values():', 'for name, row in body["artifacts"].items():')
new = new.replace('require(type(row["size"]) is int and 0 < row["size"] <= ROLE_MANIFEST_LIMIT)', '''if name == BRAIN_APPROVED_BUNDLE_NAME:
            require(row == {"sha256": BRAIN_APPROVED_BUNDLE_SHA256, "size": BRAIN_APPROVED_BUNDLE_BYTES})
        else:
            require(type(row["size"]) is int and 0 < row["size"] <= ROLE_MANIFEST_LIMIT)''')
assert new != old
text = text.replace(old, new)

marker = 'BRAIN_CLI_FORMAT = "linux-gate.root-control.brain-cli-installed.v1"\n'
constants = '''BRAIN_APPROVED_CASE = "brain-cli-approved-installed"
BRAIN_APPROVED_FORMAT = "linux-gate.root-control.brain-cli-approved-installed.v1"
BRAIN_APPROVED_BUNDLE_NAME = "claude-cli-2.1.292-approved.tar.gz"
BRAIN_APPROVED_BUNDLE_BYTES = 110_318_926
BRAIN_APPROVED_BUNDLE_SHA256 = "aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e785a3944f5a69568"
BRAIN_APPROVED_TAR_BYTES = 250_808_320
BRAIN_APPROVED_TAR_SHA256 = "ba65b816a32aa7538de48768295524650b886cb50a55d8c74c52438d0285d576"
BRAIN_APPROVED_ARTIFACT_BYTES = 250_798_072
BRAIN_APPROVED_ARTIFACT_SHA256 = "24caa9e6ff13bf227049a2626f1c816fc895023050f0ec3b12dbf14d897367e0"
BRAIN_APPROVED_TREE_SHA256 = "4e07572b4c67375cb0821c15dd042fcc62e9f2102a02c0113c0e035830725238"
'''
assert text.count(marker) == 1
text = text.replace(marker, marker + constants)

tree = ast.parse(text)
run = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'run_brain_cli_install')
old = ast.get_source_segment(text, run)
assert old is not None
new = old.replace('def run_brain_cli_install()', 'def _run_brain_cli(case: str)')
new = new.replace('case=BRAIN_CLI_CASE', 'case=case')
new = new.replace('require(set(_role_directory_entries(payload)) == {"release-inputs.json"})', '''expected = {"release-inputs.json"}
        if case == BRAIN_APPROVED_CASE:
            expected.add(BRAIN_APPROVED_BUNDLE_NAME)
        require(set(_role_directory_entries(payload)) == expected)''')
new = new.replace('bundle, fixture = _brain_cli_fixture(gate, source, trees, timer)', '''bundle, fixture = (
            _brain_cli_approved_fixture(source, trees, payload, document["head"], timer)
            if case == BRAIN_APPROVED_CASE else _brain_cli_fixture(gate, source, trees, timer)
        )''')
new = new.replace('hashlib.sha256(_role_source_data(target / "bin/claude")).hexdigest()', '''(_brain_cli_approved_binary_hash(target / "bin/claude", timer)
             if case == BRAIN_APPROVED_CASE else hashlib.sha256(_role_source_data(target / "bin/claude")).hexdigest())''')
new = new.replace('"format": BRAIN_CLI_FORMAT,\n        "case": BRAIN_CLI_CASE,', '"format": BRAIN_APPROVED_FORMAT if case == BRAIN_APPROVED_CASE else BRAIN_CLI_FORMAT,\n        "case": case,')
begin = new.index('        "fixture_approval_only": True,')
end = new.index('        "artifact_sha256": fixture["artifact_sha256"],', begin)
new = new[:begin] + '''        **(_brain_cli_approved_proof(fixture) if case == BRAIN_APPROVED_CASE else {
            "fixture_approval_only": True,
            "fixture_artifact_bytes": fixture["artifact_bytes"],
            "original_installer_sha256": fixture["original_installer_sha256"],
            "derived_installer_sha256": fixture["derived_installer_sha256"],
            "fixture_tar_sha256": fixture["tar_sha256"],
            "fixture_context_sha256": fixture["context_sha256"],
            "approval_row_replacements": fixture["approval_row_replacements"],
        }),
''' + new[end:]
assert new != old and 'case=BRAIN_CLI_CASE' not in new
text = text.replace(old, new)
text += (AREA / 'approved_extension.py.txt').read_text()
ast.parse(text)
(AREA / 'candidate' / logical).write_text(text, encoding='utf-8', newline='\n')
print('CACHE control prepared from immutable original component bytes')
