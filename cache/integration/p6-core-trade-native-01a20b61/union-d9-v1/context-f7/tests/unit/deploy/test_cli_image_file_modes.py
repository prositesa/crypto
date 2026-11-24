# ruff: noqa: INP001
"""Declared target/file metadata DATA for the original IMAGE mode consumer.

This is no Root, aarch64, filesystem-custody or native execution proof. The reader
models the producer's fixed modes; all source bodies and pin bytes are real inputs.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest
from deploy.router import supervisor_image as image


@pytest.mark.parametrize("homes_mode", [0o555, 0o644])
def test_cli_image_consumer_uses_the_actual_fixed_homes_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, homes_mode: int
) -> None:
    names = (
        "supervisor.py",
        "supervisor_image.py",
        "trader_release.py",
        "release_manifest.py",
        "brain_cli_install.py",
        "brain_root_policy.py",
        "brain_spawn_helper.py",
        "brain_account_homes.py",
    )
    source = Path(image.__file__).parent
    contents = {name: (source / name).read_bytes() for name in names}
    context = {
        "format": "trader.image-context.v1",
        "image": {"version": "0.2.1"},
        "target": {"python": "cp314", "platform": "manylinux_2_41_aarch64"},
        "source": {"head": "a" * 40},
        "lock_sha256": "b" * 64,
        "files": {
            name: {"sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw)}
            for name, raw in contents.items()
        },
    }
    interpreter = tmp_path / "python3"
    interpreter.write_bytes(b"declared interpreter DATA")
    observed: list[tuple[str, int | None]] = []

    def reader(path: Path, maximum: int, *, mode: int | None = None) -> bytes:
        assert maximum > 0
        if path == image._RELEASE_CONTEXT:
            assert mode == 0o444
            return json.dumps(context).encode()
        if path == interpreter:
            assert mode is None
            return interpreter.read_bytes()
        observed.append((path.name, mode))
        actual = homes_mode if path.name == "brain_account_homes.py" else 0o644
        if mode != actual:
            raise image.ImageError("SYNTHETIC_FILE_MODE_REFUSED")
        return contents[path.name]

    native = os.uname()
    declared = os.uname_result(
        (native.sysname, native.nodename, native.release, native.version, "aarch64")
    )
    extras = names[4:]
    with monkeypatch.context() as data:
        data.setattr(image, "require_root", lambda: None)
        data.setattr(image, "_release_bytes", reader)
        data.setattr(image, "_RELEASE_PYTHON", interpreter)
        data.setattr(os, "uname", lambda: declared)
        data.setattr(os, "confstr", lambda _name: "glibc 2.41")
        if homes_mode == 0o555:
            result = image._release_image_identity(extras)
            assert result["image"] == "0.2.1"
        else:
            with pytest.raises(image.ImageError) as caught:
                image._release_image_identity(extras)
            assert caught.value.args == ("SYNTHETIC_FILE_MODE_REFUSED",)
    assert ("brain_account_homes.py", 0o555) in observed
    assert all(mode == 0o644 for name, mode in observed if name != "brain_account_homes.py")
