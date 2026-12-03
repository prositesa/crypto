"""P12 BT1 point-in-time epochs and a declared-data Merkle manifest (pure L0).

Hashes identify supplied bytes, not authenticity or completeness of an archive. Verification
of downloaded bytes and discovery of delisted instruments remain actual reader/producer work.
An epoch interval is [listed_from_ns, listed_to_ns); a dead bar cannot resurrect it.
"""

import hashlib
from itertools import pairwise
from typing import Annotated, Self

from pydantic import Field, StrictBool, StrictInt, model_validator

from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractFamily
from trader_domain.lab_vocab import LabLabel, LabModel, Nanoseconds, RawDecimal, Ref
from trader_domain.risk_records import Sha256Hex, plain_object
from trader_domain.venues import InstrumentKey

_LOWEST_PRINTABLE_CODEPOINT = 32


class InstrumentEpoch(LabModel):
    key: InstrumentKey
    family: ContractFamily
    epoch_id: Ref
    listed_from_ns: Nanoseconds
    listed_to_ns: Nanoseconds | None
    contract_multiplier: Annotated[RawDecimal, Field(gt=0)]
    source_ref: Ref
    source_sha256: Sha256Hex

    @model_validator(mode="after")
    def _interval(self) -> Self:
        InstrumentKey(self.key.segment, self.key.symbol)
        if self.listed_to_ns is not None and self.listed_to_ns <= self.listed_from_ns:
            raise ValueError("instrument epoch must have a positive listed interval")
        return self

    def listed_at(self, timestamp_ns: int) -> bool:
        if type(timestamp_ns) is not int or timestamp_ns < 0:
            raise ValueError("epoch query uses an explicit nonnegative exchange timestamp")
        return self.listed_from_ns <= timestamp_ns and (
            self.listed_to_ns is None or timestamp_ns < self.listed_to_ns
        )


class UniverseRecord(LabModel):
    timestamp_ns: Nanoseconds
    epoch_ids: tuple[Ref, ...]
    complete: StrictBool
    source_ref: Ref
    source_sha256: Sha256Hex

    @model_validator(mode="after")
    def _unique_epochs(self) -> Self:
        if tuple(sorted(dict.fromkeys(self.epoch_ids))) != self.epoch_ids:
            raise ValueError("universe epoch ids occur once in lexical order")
        return self


class ManifestFile(LabModel):
    name: Ref
    sha256: Sha256Hex
    size_bytes: Annotated[StrictInt, Field(ge=0)]
    epoch_ids: tuple[Ref, ...]
    start_ns: Nanoseconds
    end_ns: Nanoseconds

    @model_validator(mode="after")
    def _file_identity(self) -> Self:
        if (
            self.name.startswith("/")
            or "\\" in self.name
            or ":" in self.name
            or any(part in ("", ".", "..") for part in self.name.split("/"))
            or any(ord(char) < _LOWEST_PRINTABLE_CODEPOINT for char in self.name)
        ):
            raise ValueError("manifest file name is a regular relative archive name")
        if self.start_ns >= self.end_ns:
            raise ValueError("manifest file interval is nonempty and half open")
        if not self.epoch_ids or tuple(sorted(dict.fromkeys(self.epoch_ids))) != self.epoch_ids:
            raise ValueError("manifest file names its unique epochs in lexical order")
        return self


class DataManifest(LabModel):
    """Merkle v1: tagged SHA256 leaves, 0x01 parents, odd final child duplicated."""

    format_version: Annotated[StrictInt, Field(ge=1, le=1)] = 1
    epochs: tuple[InstrumentEpoch, ...]
    files: tuple[ManifestFile, ...]
    universes: tuple[UniverseRecord, ...]
    labels: tuple[LabLabel, ...]

    @model_validator(mode="after")
    def _references_and_epochs(self) -> Self:
        epochs = {epoch.epoch_id: epoch for epoch in self.epochs}
        if not epochs or len(epochs) != len(self.epochs):
            raise ValueError("manifest contains distinct epoch ids")
        if not self.files or len({item.name for item in self.files}) != len(self.files):
            raise ValueError("manifest contains distinct supplied file names")
        if tuple(sorted(self.epochs, key=lambda item: item.epoch_id)) != self.epochs:
            raise ValueError("manifest epochs use lexical id order")
        if tuple(sorted(self.files, key=lambda item: item.name)) != self.files:
            raise ValueError("manifest files use lexical name order")
        self._nonoverlapping_epochs()
        for item in self.files:
            if any(epoch not in epochs for epoch in item.epoch_ids):
                raise ValueError("file references an absent instrument epoch")
        self._universes(epochs)
        if tuple(label for label in LabLabel if label in self.labels) != self.labels:
            raise ValueError("manifest labels occur once in S8 catalogue order")
        if (
            any(not item.complete for item in self.universes)
            and LabLabel.SURVIVORSHIP_RISK not in self.labels
        ):
            raise ValueError("incomplete universe snapshots retain SURVIVORSHIP_RISK")
        return self

    def _nonoverlapping_epochs(self) -> None:
        ordered = sorted(self.epochs, key=lambda item: (item.key.text, item.listed_from_ns))
        for previous, current in pairwise(ordered):
            if previous.key == current.key and (
                previous.listed_to_ns is None or current.listed_from_ns < previous.listed_to_ns
            ):
                raise ValueError("epochs of the same actual instrument do not overlap")

    def _universes(self, epochs: dict[str, InstrumentEpoch]) -> None:
        times = tuple(item.timestamp_ns for item in self.universes)
        if tuple(sorted(dict.fromkeys(times))) != times:
            raise ValueError("universe snapshots use distinct increasing exchange timestamps")
        for item in self.universes:
            if any(
                epoch not in epochs or not epochs[epoch].listed_at(item.timestamp_ns)
                for epoch in item.epoch_ids
            ):
                raise ValueError("a universe snapshot references only then-listed epochs")
            active = tuple(
                sorted(
                    epoch.epoch_id for epoch in self.epochs if epoch.listed_at(item.timestamp_ns)
                )
            )
            if item.complete and item.epoch_ids != active:
                raise ValueError(
                    "a declared complete snapshot includes every known then-listed epoch"
                )

    @property
    def data_manifest_hash(self) -> str:
        """Changes in epochs, data, snapshots or labels all change the declared root."""
        leaves = [
            hashlib.sha256(b"\x00" + canonical_bytes(["manifest-v1", list(self.labels)])).digest()
        ]
        for tag, records in (
            ("epoch", self.epochs),
            ("file", self.files),
            ("universe", self.universes),
        ):
            leaves.extend(
                hashlib.sha256(b"\x00" + canonical_bytes([tag, plain_object(record)])).digest()
                for record in records
            )
        while len(leaves) > 1:
            if len(leaves) % 2:
                leaves.append(leaves[-1])
            leaves = [
                hashlib.sha256(b"\x01" + leaves[index] + leaves[index + 1]).digest()
                for index in range(0, len(leaves), 2)
            ]
        return leaves[0].hex()

    def verify_file(self, name: str, data: bytes) -> bool:
        """Verify supplied bytes only; no filesystem or fetching side effects."""
        item = next((item for item in self.files if item.name == name), None)
        return (
            item is not None
            and type(data) is bytes
            and len(data) == item.size_bytes
            and hashlib.sha256(data).hexdigest() == item.sha256
        )
