"""Prepare only the four measured causes against the claimed clean VERSION source."""

import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-version-01a20b61"
ROOT = CANON / ".cache/integration/p6-version-simplify-01a20b61/native55-four-repair-20261124"
if ROOT.exists():
    raise RuntimeError("Preserve prior four-cause preparation")
head = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], check=True, capture_output=True).stdout.decode().strip()
status = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"], check=True, capture_output=True).stdout
if head != "5186fb1c2cd41263ee914e0a17bd2435bfbba4a3" or status:
    raise RuntimeError("Expected the clean committed four-repair claim")
ROOT.mkdir(parents=True)
notes = {}


def replace(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError(f"Expected unique measured repair anchor: {old[:100]}")
    return text.replace(old, new, 1)


def save(path, source, note):
    before = (REPO / path).read_bytes()
    ast.parse(source)
    for role, content in (("before", before), ("candidate", source.encode())):
        target = ROOT / role / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    patch = "".join(difflib.unified_diff(before.decode().splitlines(True), source.splitlines(True), fromfile="a/" + path, tofile="b/" + path)).encode()
    target = ROOT / "patches" / (path.replace("/", "__") + ".patch")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(patch)
    notes[path] = {"before_sha256": hashlib.sha256(before).hexdigest(), "candidate_sha256": hashlib.sha256(source.encode()).hexdigest(), "patch_sha256": hashlib.sha256(patch).hexdigest(), "repair": note}


path = "scripts/linux_si9_root_control.py"
source = (REPO / path).read_text(encoding="utf-8")
source = replace(source, '    "release_manifest.py": 0o644,\n}\nROLE_REQUIRED_SOURCE', '    "release_manifest.py": 0o644,\n    # Current IMAGE Root CLI installer, with its actual Dockerfile COPY mode.\n    "brain_cli_install.py": 0o644,\n}\nROLE_REQUIRED_SOURCE')
save(path, source, "Genuine missing IMAGE library: add its existing brain_cli_install.py0644 row. ROLE_REQUIRED_SOURCE derives this exact actual library name; no function/other DATA/code/ABI change.")

path = "tests/unit/scaffold/test_linux_si9_root_control.py"
source = (REPO / path).read_text(encoding="utf-8")
source = replace(source, '                "deploy/router/brain_clock_probe.py",\n', '                "deploy/router/brain_cli_install.py",\n                "deploy/router/brain_clock_probe.py",\n')
save(path, source, "Independent full required-source literal moves with actual new IMAGE library. Existing Dockerfile-derived exact-mode oracle remains unchanged and is the causal baseline that caught the omission.")

path = "tests/unit/scaffold/test_linux_gate_precondition.py"
source = (REPO / path).read_text(encoding="utf-8")
source = replace(source, '        "router_main": "29b2028b4b76d09950a4751754292dcb56e8c53be86313fcf8a6de9d07b82460",', '        "router_main": "13c08299da87c448a4ddf65b4971ef3fec6262d563db6759e475476b656c01e6",')
source = replace(source, '    # dispatch set; nothing else changed.\n', '    # dispatch set; nothing else changed. Native55 reviewed9ada adds exactly its one\n    # closed cli-installed name to that set; the ordinary S1 functions stay byte-held.\n')
save(path, source, "Move only the independent router_main segment pin to already independently reviewed9ada closed CLI dispatch; the existing S1 and S2/S3 order/guard assertions remain intact.")

path = "tests/unit/scaffold/test_linux_gate_retire.py"
source = (REPO / path).read_text(encoding="utf-8")
for old, new in [
    ("1b78661324dbe59a2c3090fe5335bf1adddff364caf85651429538d14dcc2feb", "1e0c8d35d76ecacdf9c478edf9c07bf09b1a11d1ae38b938edf23bf1b181bb1e"),
    ("2bf0c9b31005e679282c8d2dbd5679cd7d13e27b49750ec089178f7dd4d406da", "316027fa59b12f4df81ab342f3228a0dd4a623c64ad35d4546c51fc91daeb01d"),
    ("82af629f2d1a1c02ccc11646f2e9f88348a7f4bdda2355bd83994b0dfec1bbbc", "9dd0c611e88f7fe46c2cf2d5e576e4b57dcdee704813339a15cbb35eec06ecba"),
]:
    source = replace(source, old, new)
source = replace(source, "# Source segments at d85690a4d (the failed run's source): none of these may change here.\n", "# Original source segments remain pinned. The three reviewed9ada native55 additions\n# below retain every legacy case and add only closed CLI courier/pin/fixture retirement.\n")
save(path, source, "Move exactly3 independent source segment literals to already reviewed9ada CLI additions. Cleanup program, namespace, existing role branches, actual ownership and other pins remain unchanged.")

path = "tests/unit/scaffold/test_linux_gate.py"
source = (REPO / path).read_text(encoding="utf-8")
anchor = "def test_only_the_approved_tests_carry_the_router_only_mark_built_from_the_one_marker() -> None:\n"
helpers = '''def _native_target_observation(node: ast.AST) -> bool:
    """A direct native assertion observes the marker; it constructs no pytest skip."""
    match node:
        case ast.Compare(
            left=ast.Call(
                func=ast.Attribute(
                    value=ast.Attribute(value=ast.Name(id="os"), attr="environ"), attr="get"
                ),
                args=[ast.Constant(value=marker)],
                keywords=[],
            ),
            ops=[ast.Eq()],
            comparators=[ast.Constant(value="trader-test")],
        ):
            return marker == gate.ROUTER_TARGET_VARIABLE
        case _:
            return False


def _uses_router_only_policy(tree: ast.Module) -> bool:
    observations = {
        id(child)
        for node in ast.walk(tree)
        if isinstance(node, ast.Assert) and _native_target_observation(node.test)
        for child in ast.walk(node.test)
    }
    names = {"ROUTER_ONLY", "on_router_target"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in names:
            return True
        if isinstance(node, ast.Attribute) and node.attr in names:
            return True
        if isinstance(node, ast.ImportFrom) and any(alias.name in names for alias in node.names):
            return True
        if (
            isinstance(node, ast.Constant)
            and node.value == gate.ROUTER_TARGET_VARIABLE
            and id(node) not in observations
        ):
            return True
    return False


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("assert os.environ.get('LINUX_GATE_TARGET') == 'trader-test'", False),
        ("assert os.environ.get('OTHER_MARKER') == 'trader-test'", False),
        ("assert on_router_target(os.environ)", True),
        ("assert pytest.mark.skipif(os.environ.get('LINUX_GATE_TARGET') != 'trader-test')", True),
        ("assert os.environ.get('LINUX_GATE_TARGET') == 'trader-test' and pytest.skip('x')", True),
        ("policy = pytest.mark.skipif(os.environ.get('LINUX_GATE_TARGET') != 'trader-test')", True),
        ("if os.environ.get('LINUX_GATE_TARGET') != 'trader-test':\\n    pytest.skip('x')", True),
        ("ROUTER_ONLY = pytest.mark.skipif(not on_router_target(os.environ), reason='x')", True),
        ("@ROUTER_ONLY\\ndef test_native():\\n    pass", True),
        ("from scripts.linux_gate import on_router_target", True),
        ('"""Documentation mentions ROUTER_ONLY and on_router_target only."""', False),
    ],
)
def test_router_only_policy_classifies_actual_ast_without_a_helper_path_waiver(
    code: str, expected: bool
) -> None:
    assert _uses_router_only_policy(ast.parse(code)) is expected


'''
source = replace(source, anchor, helpers + anchor)
source = replace(source, '''    """The source side of the allowset: outside the gate's own tests, only test_si5c_system.py
    uses the router-only names, its ROUTER_ONLY is the skip of ``on_router_target`` with the one
    approved reason, and it marks exactly ``ROUTER_ONLY_TESTS``."""''', '''    """Only the approved test constructs or consumes the router-only skip policy.

    Native marker assertions alone grant no skip. Every actual policy reference and every
    other marker read is still classified; no support path or skip allowset is exempted.
    """''')
source = replace(source, '    names = ("ROUTER_ONLY", "on_router_target", gate.ROUTER_TARGET_VARIABLE)\n', "")
source = replace(source, '        if relative.startswith("tests/unit/scaffold/") or not any(n in text for n in names):\n', '        tree = ast.parse(text)\n        if relative.startswith("tests/unit/scaffold/") or not _uses_router_only_policy(tree):\n')
source = replace(source, '        for node in ast.walk(ast.parse(text)):\n', '        for node in ast.walk(tree):\n')
save(path, source, "Classify actual policy AST, not substring presence. Ignore only the exact direct native equality assertion that cannot construct a skip; all marker imports/names/attributes and other environment-marker reads still count, even inside other asserts/skip calls. No helper path waiver or skip-set expansion. Eleven literal independent AST cases cover true policies, direct/conditional skips, nested assert skip, native observation and docs.")

gate_source = (REPO / "scripts/linux_gate.py").read_text(encoding="utf-8")
segments = {}
for name in ("router_main", "_RootRoleFence", "_router_role_run", "router_role_inner_main"):
    [node] = [node for node in ast.parse(gate_source).body if isinstance(node, ast.FunctionDef | ast.ClassDef) and node.name == name]
    segment = ast.get_source_segment(gate_source, node)
    if segment is None:
        raise RuntimeError("Missing reviewed literal source segment")
    segments[name] = hashlib.sha256(segment.encode()).hexdigest()
expected = {"router_main": "13c08299da87c448a4ddf65b4971ef3fec6262d563db6759e475476b656c01e6", "_RootRoleFence": "9dd0c611e88f7fe46c2cf2d5e576e4b57dcdee704813339a15cbb35eec06ecba", "_router_role_run": "1e0c8d35d76ecacdf9c478edf9c07bf09b1a11d1ae38b938edf23bf1b181bb1e", "router_role_inner_main": "316027fa59b12f4df81ab342f3228a0dd4a623c64ad35d4546c51fc91daeb01d"}
if segments != expected:
    raise RuntimeError("Already reviewed9ada pin operands differ")
manifest = {"status": "CACHE_PREPARATION_ONLY_STATIC_PENDING", "claim_head": head, "product_source": "9ada5008ac5024f96bc3654c92333e44ee00a881", "existing_red_results": {"A": "dd9ebfff3d40f708deacb853e12aa36e819ff75d74a91c0a3a074b83f7e08fe5", "B": "9d3c27842e3842fab57e0ff92b04ccab1a8c28179ca3437f602564f189f87393"}, "rows": notes, "reviewed9ada_segment_pins": segments, "linux_gate_source_sha256_held": hashlib.sha256(gate_source.encode()).hexdigest(), "guards": "Existing3 role declarations, all actual OS/caps/peer/parent/courier function code and SOURCE11 image pins held; only actual missing library DATA row, AST static scanner and exact approved pin literals move", "windows_product_tests_run": False}
(ROOT / "preparation.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode())
print(json.dumps({"root": str(ROOT), "manifest_sha256": hashlib.sha256((ROOT / "preparation.json").read_bytes()).hexdigest(), "paths": list(notes)}))
