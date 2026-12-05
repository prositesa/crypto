"""Canonical BT8 worker delivery shared across the actual process boundary.

Only the satellite publishes files. Core decodes these exact bytes before its
single Store transaction; neither process imports the other's implementation.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from trader_domain.lab_records import LabRecord, RunSeal, parse_record
from trader_domain.lab_spec import JobSpec, RunManifest

BUNDLE_ENVELOPE_LINES = 3


@dataclass(frozen=True, slots=True)
class JobBundle:
    job: JobSpec
    manifest: RunManifest
    records: tuple[LabRecord, ...]
    seal: RunSeal

    @classmethod
    def build(cls, job: JobSpec, records: Iterable[LabRecord]) -> "JobBundle":
        rows = tuple(records)
        manifest = RunManifest.for_job(job)
        return cls(job, manifest, rows, RunSeal.build(job, manifest, rows))

    def lines(self) -> Iterable[bytes]:
        yield self.job.canonical_bytes() + b"\n"
        yield self.manifest.canonical_bytes() + b"\n"
        for row in self.records:
            yield row.canonical_bytes() + b"\n"
        yield self.seal.canonical_bytes() + b"\n"


def decode_bundle(data: bytes, *, max_bytes: int, max_records: int) -> JobBundle:
    if (
        type(data) is not bytes
        or type(max_bytes) is not int
        or type(max_records) is not int
        or max_bytes <= 0
        or max_records < 0
        or not data
        or len(data) > max_bytes
        or not data.endswith(b"\n")
    ):
        raise ValueError("bundle must be a bounded complete canonical delivery")
    lines = data.splitlines(keepends=True)
    if not BUNDLE_ENVELOPE_LINES <= len(lines) <= max_records + BUNDLE_ENVELOPE_LINES:
        raise ValueError("bundle record count exceeds its admitted bound")
    job = JobSpec.from_bytes(lines[0][:-1])
    manifest = RunManifest.from_bytes(lines[1][:-1])
    rows = tuple(parse_record(line[:-1]) for line in lines[2:-1])
    seal = RunSeal.from_bytes(lines[-1][:-1])
    result = JobBundle(job, manifest, rows, seal)
    if b"".join(result.lines()) != data:
        raise ValueError("bundle must use the exact canonical UTF-8 line encoding")
    if not seal.verify(job, manifest, rows):
        raise ValueError("bundle seal does not match its actual job and ordered rows")
    return result
