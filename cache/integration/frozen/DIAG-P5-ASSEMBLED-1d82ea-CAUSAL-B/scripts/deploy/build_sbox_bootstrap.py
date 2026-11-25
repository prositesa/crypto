"""Deterministic IMAGE-only bootstrap distribution, never release/slot approval.

The caller must first validate the complete frozen source inventory. Every tracked
SafeBox source/data byte enters the wheel; the source census remains explicit.
"""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import zipfile
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

WHEEL_NAME = "trader_safebox_bootstrap-0-py3-none-any.whl"
_PREFIX = "src/trader_safebox/"
_DIST = "trader_safebox_bootstrap-0.dist-info/"


class BootstrapBuildError(ValueError):
    """Closed bootstrap distribution refusal, no input or native error text."""


def distribution(source: Mapping[str, bytes]) -> tuple[bytes, bytes]:
    """Pure byte assembly; a caller mapping is DATA, not source/release authority."""
    if any(type(name) is not str or type(data) is not bytes for name, data in source.items()):
        raise BootstrapBuildError("bootstrap source bytes refused")
    package = {
        name.removeprefix("src/"): data for name, data in source.items() if name.startswith(_PREFIX)
    }
    required = {
        "trader_safebox/" + name
        for name in ("__init__.py", "bootstrap.py", "sbx.py", "data/MANIFEST.toml")
    }
    if not required <= package.keys() or any(
        type(name) is not str
        or type(data) is not bytes
        or any(part in {"", ".", "..", "__pycache__"} for part in name.split("/"))
        or "\\" in name
        or "\x00" in name
        for name, data in package.items()
    ):
        raise BootstrapBuildError("bootstrap source closure refused")
    inventory = {
        name: {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
        for name, data in sorted(package.items())
    }
    census = (
        json.dumps(
            {
                "format": "trader.sbox-bootstrap-source.v1",
                "files": inventory,
                "source_files": len(package),
                "source_bytes": sum(map(len, package.values())),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("ascii")
    members = package | {
        _DIST
        + "METADATA": b"Metadata-Version: 2.1\nName: trader-safebox-bootstrap\nVersion: 0\n\n",
        _DIST + "WHEEL": (
            b"Wheel-Version: 1.0\nGenerator: trader-image-bootstrap\n"
            b"Root-Is-Purelib: true\nTag: py3-none-any\n"
        ),
        _DIST + "bootstrap-source.json": census,
    }
    records = io.StringIO(newline="")
    writer = csv.writer(records, lineterminator="\n")
    for name, data in sorted(members.items()):
        digest = (
            base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
        )
        writer.writerow((name, "sha256=" + digest, str(len(data))))
    writer.writerow((_DIST + "RECORD", "", ""))
    members[_DIST + "RECORD"] = records.getvalue().encode("utf-8")
    result = io.BytesIO()
    with zipfile.ZipFile(result, "w", compression=zipfile.ZIP_DEFLATED) as wheel:
        for name, data in sorted(members.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100444 << 16
            wheel.writestr(info, data)
    return result.getvalue(), census
