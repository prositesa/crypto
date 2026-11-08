"""Nonauthor frozen template delta review. Static bytes/AST only."""
import ast
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
Q = Path(__file__).resolve().parent
BEFORE = "2ff9c85fa007bc357cde6cf58ac6457b8ba3d063"
AFTER = "0520c803b2d289e3ea9880eb580300aaf4205c5b"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def source(ref, path):
    return subprocess.run(["git", "show", f"{ref}:{path}"], cwd=ROOT, check=True, capture_output=True).stdout


def dump(node):
    return ast.dump(node, include_attributes=False)


class RenameInverse(ast.NodeTransformer):
    def visit_Constant(self, node):
        if isinstance(node.value, str):
            node.value = node.value.replace("bootstrap.example.toml", "bootstrap.toml")
        return node

    def visit_Name(self, node):
        if node.id == "LEGACY_V1_SOURCE_FILES":
            return ast.parse("SOURCE_FILES[:13]", mode="eval").body
        return node

    def visit_Attribute(self, node):
        if node.attr == "LEGACY_V1_SOURCE_FILES":
            return ast.Subscript(value=ast.Attribute(value=deepcopy(node.value), attr="SOURCE_FILES", ctx=ast.Load()),
                                 slice=ast.Slice(lower=None, upper=ast.Constant(13), step=None), ctx=ast.Load())
        return self.generic_visit(node)


author = json.loads((Q / "PROOF.json").read_text(encoding="utf-8"))
pins = {}
for path, expected in author["files"].items():
    raw = source(AFTER, path)
    assert sha(raw) == expected, path
    pins[path] = expected

old_template = source(BEFORE, "deploy/router/bootstrap.toml")
new_template = source(AFTER, "deploy/router/bootstrap.example.toml")
assert old_template == new_template
template = {"old": "deploy/router/bootstrap.toml", "new": "deploy/router/bootstrap.example.toml", "sha256": sha(new_template), "bytes": len(new_template)}
for path in ("deploy/router/.dockerignore", "deploy/router/Dockerfile"):
    assert source(AFTER, path).replace(b"bootstrap.example.toml", b"bootstrap.toml") == source(BEFORE, path)
assert b"COPY --chmod=0644 bootstrap.example.toml /etc/trader/bootstrap.toml" in source(AFTER, "deploy/router/Dockerfile")

paths = ("scripts/deploy/build_image_context.py", "scripts/container_checks.py", "tests/unit/deploy/test_container_checks.py",
         "tests/unit/deploy/test_entrypoint_static.py", "tests/unit/deploy/test_image_context.py", "tests/unit/deploy/test_wrappers_static.py")
inverses = {}
trees = {}
for path in paths:
    old = ast.parse(source(BEFORE, path).decode("utf-8"))
    new = ast.parse(source(AFTER, path).decode("utf-8"))
    trees[path] = new
    if path == "scripts/container_checks.py":
        new.body = [n for n in new.body if not (isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == "LEGACY_V1_SOURCE_FILES")]
    inverse = RenameInverse().visit(deepcopy(new))
    inverses[path] = dump(old) == dump(inverse)
    assert inverses[path], path

def literal(ref, name):
    tree = ast.parse(source(ref, "scripts/container_checks.py").decode("utf-8"))
    return ast.literal_eval(next(n.value for n in tree.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == name))

before_files, after_files = literal(BEFORE, "SOURCE_FILES"), literal(AFTER, "SOURCE_FILES")
legacy = literal(AFTER, "LEGACY_V1_SOURCE_FILES")
assert legacy == before_files[:13] and len(legacy) == 13
assert len(before_files) == len(after_files) == 21
assert tuple(n.replace("bootstrap.example.toml", "bootstrap.toml") for n in after_files) == before_files

unchanged = {}
for path in ("scripts/linux_gate.py", "scripts/sync_state.py", ".gitignore", "deploy/router/README.md", "deploy/router/release_manifest.py", "scripts/deploy/build_sbox_bootstrap.py"):
    old, new = source(BEFORE, path), source(AFTER, path)
    assert old == new, path
    unchanged[path] = sha(new)

prior = Q.parents[1] / "INDEPENDENT_ROOT142_136_FIXED_DELTA_CLOSED0_SOURCE_RECON_TAKEOVER.json"
assert prior.exists()
old_review = json.loads(prior.read_text(encoding="utf-8"))
assert "CLOSED0_SOURCE" in old_review["disposition"]
dependency = Q.parent / "LATEST_DEPENDENCY_PROOF.json"
dep = json.loads(dependency.read_text(encoding="utf-8"))
assert dep["ordinary_dependency"] == "770e660ba25854d874dc14fa327d490c4fa19147"
assert subprocess.run(["git", "merge-base", "--is-ancestor", dep["ordinary_dependency"], BEFORE], cwd=ROOT).returncode == 0
assert subprocess.run(["git", "merge-base", "--is-ancestor", old_review["fixed_target142"], dep["ordinary_dependency"]], cwd=ROOT).returncode == 0

receipt_path = ROOT / ".cache/integration/receipts/ROOT136-TEMPLATE-0520.json"
receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
assert receipt["before"] == {**receipt["after"], "utc": receipt["before"]["utc"]}
assert receipt["before"]["head"] == AFTER and receipt["exit"] == 1
assert receipt["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"

result = {
    "status": "CLOSED0_NEW_TEMPLATE_SOURCE_ONLY_WITH_KNOWN_NATIVE_RED3_OPEN",
    "created_utc": datetime.now(timezone.utc).isoformat(), "reviewer": "/root/e11_takeover / nonauthor",
    "before": BEFORE, "after": AFTER, "claim": "INDEPENDENT_TEMPLATE_REVIEW_E11_CLAIM.json",
    "scope": "ONE new template-name delta only; original inherited142/136 integrated source review reused, no featureHEAD/HANDOFF/product mutation or native execution.",
    "new_findings": [], "new_source_delta_disposition": "CLOSED0_SOURCE_ONLY",
    "author_proof_sha256": sha((Q / "PROOF.json").read_bytes()), "source_pins": pins,
    "qualified_template": template, "whole_module_inverse_ast_exact": inverses,
    "legacy_v1": {"original13_tuple_exact": True, "files": list(legacy), "meaning": "Historical V1 codec names retain original bootstrap.toml; qualified/current SOURCE_FILES keeps21 and only public-template source name changes. V2 still requires current source set/context and all original report checks."},
    "current_source_count": {"before": len(before_files), "after": len(after_files), "meaning": "Known expected20 native test was already stale against before21; rename itself adds no source member."},
    "unchanged_filter_gate_and_provenance_files": unchanged,
    "useful_review_conclusions": [
        "Original tracked public template bytes survive exact rename; Docker COPY still installs same bytes/mode to /etc/trader/bootstrap.toml. Runtime configuration path/semantics unchanged.",
        "Default-deny Docker allowlist and explicit closed context ROUTER_FILES select only new public filename; original context pin/lock/wheel/source census/no-extra-file and digest logic unchanged by whole-module inverse.",
        "Current BAKED_FILES and SOURCE_FILES name new source consistently. Legacy V1 independently captures exact original13 rather than deriving historical codec names from changed current tuple; all V2/report/context validation outside exact name/predicate substitution is AST exact.",
        "All four affected test module changes invert exactly to originals by source-name substitution or explicit legacy13 reference. Original negative/refusal/assertion bodies remain unchanged. Secret filters/gate code are byte-exact; this review never reads actual credentials or proposes exclusions.",
        "Previous Recon fixed142 source review is reused, not replayed. Actual ordinary dependency770 is ancestor of2ff, and reviewed fixed142fbc is ancestor of770; no merge-ready/whole native upgrade follows from ancestry or this source review.",
    ],
    "known_required_native_failures": {
        "status": "OPEN_ROOT_OWNED_MEASURED_BEFORE_ORACLE_REPAIR", "receipt": str(receipt_path), "sha256": sha(receipt_path.read_bytes()),
        "identity": receipt["identity"], "exit": receipt["exit"], "reported_pytest_outcome": "3failed/382passed (Root official raw summary); judge result line retains4finding aggregation",
        "selectors": ["test_manifest_detects_changed_source_and_changed_build_artifact", "test_image_identities_groups_directory_modes_and_closed_build_context", "test_documentation_keeps_c3_and_unimplemented_runtime_explicit"],
        "measured_causes": ["Current21 manifest pins vs stale expected20 (before source already21)", "Actual SafeBox COPY includes original safebox.lock plus wheel glob; old strict expected list only has wheels", "Current README0.2.1 says image source not built/accepted, while old documentation test requires removed literal No new image build"],
        "limits": "Root owns exact measured oracle/source attribution repair; no guard/budget/filter/secret policy weakening and no full replay. Native result remains RED; no merge ACK.",
    },
    "remaining": ["Root exact3 measured stale-oracle repair and narrow fixed-delta qualification", "failed+genuinely affected current clean native scope/all required authoritative acceptance", "No IMAGE build, router source/release/deploy, original global C3, full136/142 or phase5/6 closure inferred"],
}
path = Q / "INDEPENDENT_TEMPLATE_REVIEW_E11.json"
path.write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
print("REVIEW", sha(path.read_bytes()))
print("TEMPLATE", template["sha256"], "CURRENT21/LEGACY13", "NATIVE_RED3_OPEN")
