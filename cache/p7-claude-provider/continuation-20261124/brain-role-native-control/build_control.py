"""Cache-only native fixture source preparation; AST parsing, never product imports."""
from pathlib import Path
import ast
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
AREA=Path(__file__).parent
BASE='81dd5fdb01092ad4d593bc51253680e5f6a1044a'
PATH='scripts/linux_si9_root_control.py'
body=subprocess.check_output(['git','show',BASE+':'+PATH],cwd=ROOT).decode('utf-8')
def once(old,new):
    global body
    assert body.count(old)==1,(old[:90],body.count(old))
    body=body.replace(old,new,1)
once('        "cli-installed": (\n','        "brain-cli-installed": (\n            ("caps_drop", ("PRESENT",)),\n            ("caps_required", ("PRESENT",)),\n            ("container", ("TRADER_TEST",)),\n            ("credentials", ("ROOT",)),\n            ("prefix_parents", ("ROOT_SAFE",)),\n            ("prefixes", ("ABSENT",)),\n        ),\n        "cli-installed": (\n')
once('    def __init__(self, nonce: str) -> None:\n        require(re.fullmatch(r"[0-9a-f]{32}", nonce) is not None)\n        self.build = "/scratch/" + RELEASE_CASE + "-" + nonce\n        self.names = (*RELEASE_PREFIXES, self.build)\n','    def __init__(self, nonce: str, *, case: str = RELEASE_CASE) -> None:\n        require(re.fullmatch(r"[0-9a-f]{32}", nonce) is not None)\n        require(case in {RELEASE_CASE, BRAIN_CLI_CASE})\n        self.case = case\n        self.build = "/scratch/" + case + "-" + nonce\n        self.names = (*RELEASE_PREFIXES, *(("/data/bin",) if case == BRAIN_CLI_CASE else ()), self.build)\n')
once('            uid, gid, mode = (1003, 1004, 0o750) if raw == "/data/releases" else (0, 0, 0o755)\n','            uid, gid, mode = (1003, 1004, 0o755 if self.case == BRAIN_CLI_CASE else 0o750) if raw == "/data/releases" else (0, 0, 0o755)\n')
once('def _release_payload(raw: bytes) -> dict[str, Any]:\n','def _release_payload(raw: bytes, *, case: str = RELEASE_CASE) -> dict[str, Any]:\n    require(case in {RELEASE_CASE, BRAIN_CLI_CASE})\n')
once('body["format"] == "linux-gate.release-native-payload.v1" and body["case"] == RELEASE_CASE','body["format"] == "linux-gate.release-native-payload.v1" and body["case"] == case')
once('def _release_recipe(raw: bytes, document: dict[str, Any], gate: ModuleType) -> dict[str, Any]:\n','def _release_recipe(raw: bytes, document: dict[str, Any], gate: ModuleType, *, case: str = RELEASE_CASE) -> dict[str, Any]:\n    require(case in {RELEASE_CASE, BRAIN_CLI_CASE})\n')
once('body["format"] == "linux-gate.release-native-inputs.v1" and body["case"] == RELEASE_CASE','body["format"] == "linux-gate.release-native-inputs.v1" and body["case"] == case')
body+='\n\n'+(AREA/'fixture_extension.py.txt').read_text(encoding='utf-8')
ast.parse(body)
dest=AREA/'candidate'/PATH
dest.parent.mkdir(parents=True,exist_ok=True)
dest.write_text(body,encoding='utf-8',newline='\n')
before=AREA/'before'/PATH
before.parent.mkdir(parents=True,exist_ok=True)
before.write_bytes(subprocess.check_output(['git','show',BASE+':'+PATH],cwd=ROOT))
print('CACHE_CONTROL_AST_PASS')
