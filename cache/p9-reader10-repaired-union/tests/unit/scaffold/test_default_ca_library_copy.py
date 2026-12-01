"""Copy-plan collision controls using ordinary own-UID Linux files only.

The plan comes from the two current source statements. This deliberately does
not execute NativeDefaultLayout, _role_write or any native Root authority.
"""

import ast
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


def _copy_plan() -> list[tuple[str, str]]:
    """Read the actual library table and default-only extra-copy loop as DATA."""
    cohort = ast.parse((ROOT / "scripts/linux_si9_root_control.py").read_text(encoding="utf-8"))
    table = next(
        node.value
        for node in cohort.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(name, ast.Name) and name.id == "ROLE_LIBRARY_MODES" for name in node.targets
        )
    )
    library: dict[str, int] = ast.literal_eval(table)
    adapter = ast.parse((ROOT / "scripts/linux_default_ca_control.py").read_text(encoding="utf-8"))
    owner = next(
        node
        for node in adapter.body
        if isinstance(node, ast.ClassDef) and node.name == "NativeDefaultLayout"
    )
    create = next(
        node for node in owner.body if isinstance(node, ast.FunctionDef) and node.name == "create"
    )
    extras = next(
        node.iter
        for node in create.body
        if isinstance(node, ast.For)
        and isinstance(node.target, ast.Tuple)
        and [getattr(name, "id", None) for name in node.target.elts] == ["name", "source_name"]
    )
    extra_rows: tuple[tuple[str, str], ...] = ast.literal_eval(extras)
    return [(name, "deploy/router/" + name) for name in library] + list(extra_rows)


def _write_ordinary_copy_plan(directory: Path, plan: list[tuple[str, str]]) -> None:
    """Exercise actual exclusive-create collision semantics, without Root checks."""
    parent = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        for name, source in plan:
            descriptor = os.open(
                name,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                0o600,
                dir_fd=parent,
            )
            try:
                payload = source.encode("ascii")
                assert os.write(descriptor, payload) == len(payload)
            finally:
                os.close(descriptor)
    finally:
        os.close(parent)


def test_current_library_copy_plan_has_one_producer_per_leaf(tmp_path: Path) -> None:
    plan = _copy_plan()
    _write_ordinary_copy_plan(tmp_path, plan)
    assert len(plan) == len(set(tmp_path.iterdir()))
    assert sum(name == "portal_tls.py" for name, _source in plan) == 1
    assert sum(name == "native_default_ca.py" for name, _source in plan) == 1
    assert (tmp_path / "portal_tls.py").read_bytes() == b"deploy/router/portal_tls.py"
    assert (tmp_path / "native_default_ca.py").read_bytes() == b"scripts/native_default_ca.py"


def test_second_portal_producer_hits_real_exclusive_create(tmp_path: Path) -> None:
    duplicate_plan = [*_copy_plan(), ("portal_tls.py", "deploy/router/portal_tls.py")]
    with pytest.raises(FileExistsError) as failure:
        _write_ordinary_copy_plan(tmp_path, duplicate_plan)
    assert failure.value.filename == "portal_tls.py"
    assert (tmp_path / "portal_tls.py").read_bytes() == b"deploy/router/portal_tls.py"
