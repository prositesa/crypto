"""Current TLS/keys/build context; existing native case stays behind the new custody HOLD."""

from __future__ import annotations

# ruff: noqa: INP001, SLF001 -- Reuse original metadata/Git APIs; no product import or execution.
import ast
import hashlib
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping
    from types import ModuleType

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
HEAD = "f99d808823af9dee0fb42087750a4c61468a75c6"
BASE = "12ff07ffcd71791b1d4dc32b4490254f241fb7f4"
BUILD_HEAD = "2d850c3e4bd4969f5de2d05129fb5c458cdfa300"
BUILD_TREE = "6581d5ae9c9c70664833c9f4826d6e453d409f90"
V10 = A.parent / "v10-current-cwd-preparation"
TLS_HEAD = "68426bded78028d6167c8abcbbd81a9d0971f33a"
KEYS_HEAD = "f1845b876f57184681dfa0336f91a185a8c6f181"
ACTUAL_REQUIRED_A_PASS = 4


def _require(ok: object, reason: str) -> None:
    if not ok:
        raise RuntimeError(reason)


def _object(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise TypeError("Actual published metadata object required")
    return value


def _pinned(path: Path, pin: str) -> dict[str, Any]:
    _require(hashlib.sha256(path.read_bytes()).hexdigest() == pin, "Actual metadata changed")
    return _object(path)


def _retained() -> ModuleType:
    import importlib.util  # noqa: PLC0415 -- Only the retained metadata reader is imported.
    import sys  # noqa: PLC0415 -- Only the retained metadata reader is imported.

    path = V10 / "component_ready.py"
    _require(
        hashlib.sha256(path.read_bytes()).hexdigest()
        == "9e1122ab111490017694a0bb8b66938e91c5cde4da22b454bf774973f9f57c17",
        "Retained V10 metadata reader changed",
    )
    spec = importlib.util.spec_from_file_location("p6_v11_retained_v10_metadata", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Retained metadata reader unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _scoped_review(
    source: Path, binding: Mapping[str, Any], prefix: str, head: str
) -> dict[str, str]:
    review = _pinned(Path(binding[prefix + "_path"]), binding[prefix + "_sha256"])
    _require(
        review["actual_head"] == head
        and review["status"] == "ACTUAL_SOURCE_CLOSED0_IN_STATED_SCOPE"
        and review["actual_source_closed0_in_stated_scope"] is True
        and review["findings"] == [],
        "Actual returned scoped source review changed",
    )
    rows: dict[str, str] = review["source_sha256"]
    for name, pin in rows.items():
        _require(
            hashlib.sha256((source / name).read_bytes()).hexdigest() == pin,
            "Current source differs from returned scoped input",
        )
    return rows


def verify_ready(source: Path, before: Mapping[str, Any]) -> None:
    """Scoped source/artifact applicability, never whole-current/native/phase acceptance."""
    binding = _object(A / "BINDINGS.json")
    _require(
        before["head"] == HEAD == binding["head"]
        and before["tree"] == binding["tree"]
        and not before["status_porcelain"]
        and source.resolve() == Path(binding["source"]).resolve(),
        "Exact current clean carrier required",
    )
    prior = _retained()
    legacy = prior._retained()
    legacy._verify_retained_v8()
    tree = legacy._tree(source, HEAD)
    base = legacy._tree(source, BASE)
    tls = _scoped_review(source, binding, "tls_review", TLS_HEAD)
    keys = _scoped_review(source, binding, "keys_review", KEYS_HEAD)
    consumer = _scoped_review(source, binding, "consumer_review", HEAD)
    changed = set(tls) | set(keys) | set(consumer)
    _require(
        {
            name: row
            for name, row in tree.items()
            if not name.startswith("docs/") and name not in changed
        }
        == {
            name: row
            for name, row in base.items()
            if not name.startswith("docs/") and name not in changed
        },
        "Current source outside returned TLS5 keys3 and consumer1 changed",
    )
    legacy._verify_cleanup_and_default_witness(source, tree, binding)
    prior._verify_cwd(source, binding)
    _verify_current_qualification(legacy, before, binding)
    _verify_retained_required_a(legacy, binding)
    _verify_current_build(tree, binding)
    _verify_actual_artifact_consumer(source)
    # Retained91/130 remain original-input facts. Fresh build/A4 are scoped facts;
    # old wheel67f54 and old174-input census never become current build evidence.


def _verify_current_qualification(
    prior: ModuleType, before: Mapping[str, Any], binding: Mapping[str, Any]
) -> None:
    """Actual f99 original full PG chooses B1/Aempty; no A4/current GREEN relabel."""
    result = _pinned(
        Path(binding["current_qualification_path"]), binding["current_qualification_sha256"]
    )
    process = _pinned(
        Path(binding["current_pg_process_path"]), binding["current_pg_process_sha256"]
    )
    stdout_path = Path(binding["current_pg_stdout_path"])
    _require(
        hashlib.sha256(stdout_path.read_bytes()).hexdigest() == binding["current_pg_stdout_sha256"],
        "Actual current original PG stdout changed",
    )
    _require(
        result["head"] == HEAD
        and result["base"] == BUILD_HEAD
        and result["before"]["tree"] == before["tree"]
        and result["leg"] == "A"
        and result["target"] == "x86"
        and result["required"] == []
        and result["status"] == "NOT_REQUIRED"
        and result["leg_launched"] is False
        and result["exit"] == result["pregate_exit"] == 0
        and result["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
        and process["terminal"] is True
        and process["exit"] == 0,
        "Actual current original PG/source and Aempty result changed",
    )
    q = prior._load(C / "_wf/claude-85437152/qualify.py", "p6_v11_current_original_pg_metadata")
    stdout = stdout_path.read_text(encoding="utf-8")
    _require(
        "PREGATE GREEN (static)." in stdout
        and q.receipt.selected_scope(stdout, "B", native=False) == ["tests/architecture"]
        and q.receipt.selected_scope(stdout, "A", native=False) == [],
        "Actual current selected B1/Aempty changed",
    )
    _require(q.receipt.unchanged(result["before"], result["after"]), "Actual f99 source changed")


def _verify_retained_required_a(prior: ModuleType, binding: Mapping[str, Any]) -> None:
    result = _pinned(
        Path(binding["retained_required_a_result_path"]),
        binding["retained_required_a_result_sha256"],
    )
    association = _pinned(
        Path(binding["required_a_association_path"]), binding["required_a_association_sha256"]
    )
    _require(
        result["head"] == BUILD_HEAD
        and result["base"] == BASE
        and result["before"]["tree"] == BUILD_TREE
        and result["leg"] == "A"
        and result["target"] == "x86"
        and result["required"] == ["tests/unit/deploy/test_default_ca_key_identifiers.py"]
        and result["status"] == "GREEN"
        and result["exit"] == result["gate_exit"] == result["pregate_exit"] == 0
        and result["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
        and association["source_result_sha256"] == binding["retained_required_a_result_sha256"]
        and association["head"] == BUILD_HEAD
        and association["base"] == BASE
        and association["archive_sha256"] == result["archive_sha256"]
        and association["full_original_pregate_exit"] == 0
        and association["required_A_paths"] == result["required"]
        and association["actual_A_pass"] == ACTUAL_REQUIRED_A_PASS
        and association["actual_A_other"] == 0,
        "Actual retained2d850 original full PG and scoped required A evidence changed",
    )
    q = prior._load(C / "_wf/claude-85437152/qualify.py", "p6_v11_original_A_metadata")
    _require(
        q.receipt.unchanged(result["before"], result["after"]), "Actual joined A source changed"
    )


def _verify_current_build(tree: Mapping[str, list[str]], binding: Mapping[str, Any]) -> None:
    review = _pinned(Path(binding["build_review_path"]), binding["build_review_sha256"])
    delivery = _pinned(Path(binding["build_delivery_path"]), binding["build_delivery_sha256"])
    _require(
        review["status"] == "SCOPED_CURRENT_TLS_PUBLIC_BOOTSTRAP_BUILD_CONTENT_AND_EVIDENCE_CLOSED0"
        and review["findings"] == []
        and review["actual_source"]["head"] == BUILD_HEAD == delivery["head"]
        and review["actual_source"]["tree"] == BUILD_TREE == delivery["tree"]
        and delivery["source_clean_detached_before_after"] is True
        and delivery["owned_cleanup_complete"] is True,
        "Actual current public BUILD review/source changed",
    )
    inventory_ref = delivery["references"]["artifacts/source-input-inventory.json"]
    inventory = _pinned(Path(inventory_ref["path"]), inventory_ref["sha256"])
    _require(
        inventory["head"] == BUILD_HEAD and inventory["tree"] == BUILD_TREE,
        "Actual current BUILD inventory source changed",
    )
    for name, row in inventory["selected"].items():
        _require(
            tree[name] == [row["mode"], "blob", row["git_blob"]],
            "Current selected public BUILD input changed",
        )
    for key in ("wheel", "source_census", "safebox_lock"):
        artifact = delivery[key]
        _require(
            artifact == review["artifacts"][key]
            and hashlib.sha256(Path(artifact["path"]).read_bytes()).hexdigest()
            == artifact["sha256"],
            "Actual current BUILD artifact changed",
        )
    receipt_ref = delivery["references"]["artifacts/build-receipt.json"]
    receipt = _pinned(Path(receipt_ref["path"]), receipt_ref["sha256"])
    _require(
        receipt["source_head"] == BUILD_HEAD
        and receipt["source_tree"] == BUILD_TREE
        and receipt["wheel_sha256"] == delivery["wheel"]["sha256"]
        and receipt["source_census_sha256"] == delivery["source_census"]["sha256"]
        and receipt["safebox_lock_sha256"] == delivery["safebox_lock"]["sha256"]
        and receipt["source_inputs"] == len(inventory["selected"])
        and receipt["build_inputs"] == len(inventory["build_selected"]),
        "Actual current BUILD receipt differs from its own inventory/artifacts",
    )


def _verify_actual_artifact_consumer(source: Path) -> None:
    """No CACHE-only map can substitute for the actual original fixed consumer literals."""
    module = ast.parse((source / "scripts/linux_default_ca_control.py").read_bytes())
    pins: dict[str, str] = {}
    root: ast.expr | None = None
    for node in module.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "BOOTSTRAP_PINS"
            for target in node.targets
        ):
            _require(isinstance(node.value, ast.Dict), "Original bootstrap pin map changed")
            if not isinstance(node.value, ast.Dict):
                raise TypeError("Original bootstrap pin dictionary required")
            for key, value in zip(node.value.keys, node.value.values, strict=True):
                if key is None:
                    raise TypeError("Bootstrap pin unpacking is not an original literal")
                name = (
                    "trader_safebox_bootstrap-0-py3-none-any.whl"
                    if isinstance(key, ast.Name) and key.id == "BOOTSTRAP_WHEEL"
                    else ast.literal_eval(key)
                )
                pins[name] = ast.literal_eval(value)
        if isinstance(node, ast.FunctionDef) and node.name == "fresh_artifacts":
            root = next(
                child.value
                for child in node.body
                if isinstance(child, ast.Assign)
                and any(
                    isinstance(target, ast.Name) and target.id == "root" for target in child.targets
                )
            )
    _require(
        pins
        == {
            "trader_safebox_bootstrap-0-py3-none-any.whl": (
                "26282d6546a4f1b76d8296f758324d670386e39a36a6206f689727a446db78ca"
            ),
            "source.json": "255bd28fda26e595f165269ea1e387ed1014c9f5b4a1d381786ad08f001f4990",
            "safebox.lock": "3543514eb79cd5cc7a8631efc1b71f93b0e33c3cee69e63886ca13f76944f98d",
        }
        and root is not None
        and ast.dump(root, include_attributes=False)
        == ast.dump(
            ast.parse(
                'cache / "integration/p6-current-tls-bootstrap-build-01a20b61/v1/artifacts"',
                mode="eval",
            ).body,
            include_attributes=False,
        ),
        "ORIGINAL_ARTIFACT_CONSUMER_REBIND_PENDING_NO_CACHE_OVERRIDE",
    )
