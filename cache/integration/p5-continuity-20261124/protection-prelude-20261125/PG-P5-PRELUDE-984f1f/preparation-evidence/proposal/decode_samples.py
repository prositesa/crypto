"""Deferred, bounded decode observations; no product imports or body work in add.

Only report(), after the horizon, compares bytes/anchors or computes digests.
The caller supplies the actual job/direct-operation serial as scope_id.
"""

from __future__ import annotations

from hashlib import sha256
from typing import NamedTuple

_DECODE_LABELS = (
    "replay_scope._job_decode",
    "domain.decode_decision_context",
    "domain._decode_decision_context_full",
)


class _DecodeSample(NamedTuple):
    scope_id: int
    label: str
    raw: bytes
    wall_ns: int
    thread_cpu_ns: int
    error_type: str | None
    expected_context_hash: str | None
    release_sha256: str | None
    expected_record_bytes: bytes | None


class _DeferredDecodeSamples:
    """Keep at most32 original-byte records TOTAL for this helper's lifetime."""

    LIMIT = 32

    def __init__(self) -> None:
        self._samples: list[_DecodeSample] = []
        self._accepted = 0
        self._dropped = 0

    def add(
        self,
        label: str,
        raw: bytes,
        wall_ns: int,
        thread_cpu_ns: int,
        *,
        scope_id: int,
        error_type: str | None = None,
        expected_context_hash: str | None = None,
        release_sha256: str | None = None,
        expected_record_bytes: bytes | None = None,
    ) -> None:
        # Static label/elapsed scalars and immutable byte references only. No body work.
        if self._accepted >= self.LIMIT:
            self._dropped += 1
            return
        self._samples.append(
            _DecodeSample(
                scope_id,
                label,
                raw,
                wall_ns,
                thread_cpu_ns,
                error_type,
                expected_context_hash,
                release_sha256,
                expected_record_bytes,
            )
        )
        self._accepted += 1

    @staticmethod
    def _stats(samples: tuple[_DecodeSample, ...], indices: list[int]) -> dict[str, object]:
        labels = {
            label: {
                "count": 0,
                "wall_ns_sum": 0,
                "wall_ns_max": 0,
                "thread_cpu_ns_sum": 0,
                "thread_cpu_ns_max": 0,
                "error_count": 0,
            }
            for label in _DECODE_LABELS
        }
        unknown_labels = 0
        for index in indices:
            sample = samples[index]
            values = labels.get(sample.label)
            if values is None:
                unknown_labels += 1
                continue
            values["count"] += 1
            values["wall_ns_sum"] += sample.wall_ns
            values["wall_ns_max"] = max(values["wall_ns_max"], sample.wall_ns)
            values["thread_cpu_ns_sum"] += sample.thread_cpu_ns
            values["thread_cpu_ns_max"] = max(values["thread_cpu_ns_max"], sample.thread_cpu_ns)
            values["error_count"] += int(sample.error_type is not None)
        return {"count": len(indices), "by_label": labels, "unknown_label_count": unknown_labels}

    def report(self, clear: bool = True) -> dict[str, object]:
        """Group only after the horizon; by default release all retained byte refs."""
        samples = tuple(self._samples)
        try:
            data_keys: list[tuple[int, bytes]] = []
            data_members: list[list[int]] = []
            anchor_keys: list[tuple[int, str, str, bytes]] = []
            anchor_members: list[list[int]] = []
            data_ids: list[int] = []
            anchor_ids: list[int | None] = []
            for index, sample in enumerate(samples):
                data_key = (sample.scope_id, sample.raw)
                data_id = next((i for i, key in enumerate(data_keys) if key == data_key), None)
                if data_id is None:
                    data_id = len(data_keys)
                    data_keys.append(data_key)
                    data_members.append([])
                data_members[data_id].append(index)
                data_ids.append(data_id)
                context_hash = sample.expected_context_hash
                release_hash = sample.release_sha256
                expected = sample.expected_record_bytes
                if context_hash is None or release_hash is None or expected is None:
                    anchor_ids.append(None)
                    continue
                anchor_key = (sample.scope_id, context_hash, release_hash, expected)
                anchor_id = next((i for i, key in enumerate(anchor_keys) if key == anchor_key), None)
                if anchor_id is None:
                    anchor_id = len(anchor_keys)
                    anchor_keys.append(anchor_key)
                    anchor_members.append([])
                anchor_members[anchor_id].append(index)
                anchor_ids.append(anchor_id)
            data_groups = [
                {
                    "data_group": index,
                    "scope_id": scope_id,
                    "bytes_length": len(raw),
                    "bytes_sha256": sha256(raw).hexdigest(),
                    "known_anchor_groups": sorted(
                        {
                            anchor_id
                            for i in data_members[index]
                            if (anchor_id := anchor_ids[i]) is not None
                        }
                    ),
                    "unknown_anchor_count": sum(anchor_ids[i] is None for i in data_members[index]),
                    **self._stats(samples, data_members[index]),
                }
                for index, (scope_id, raw) in enumerate(data_keys)
            ]
            anchor_groups = [
                {
                    "anchor_group": index,
                    "scope_id": scope_id,
                    "expected_context_hash": context_hash[:128],
                    "release_sha256": release_hash[:128],
                    "anchor_text_truncated": len(context_hash) > 128 or len(release_hash) > 128,
                    "expected_record_bytes_length": len(expected),
                    "expected_record_bytes_sha256": sha256(expected).hexdigest(),
                    "data_groups": sorted({data_ids[i] for i in anchor_members[index]}),
                    **self._stats(samples, anchor_members[index]),
                }
                for index, (scope_id, context_hash, release_hash, expected) in enumerate(anchor_keys)
            ]
            return {
                "scope": "DIAGNOSTIC_NOT_QUALIFYING",
                "capture_limit_total": self.LIMIT,
                "accepted_total": self._accepted,
                "records_in_report": len(samples),
                "dropped_total": self._dropped,
                "coverage_after_cap": "UNKNOWN_NOT_OBSERVED",
                "byte_refs_cleared_after_report": clear,
                "data_groups": data_groups,
                "anchor_groups": anchor_groups,
                "unknown_anchor_count": sum(group is None for group in anchor_ids),
                "samples": [
                    {
                        "sample": index,
                        "scope_id": sample.scope_id,
                        "label": sample.label[:128],
                        "data_group": data_ids[index],
                        "anchor_group": "UNKNOWN" if anchor_ids[index] is None else anchor_ids[index],
                        "wall_ns": sample.wall_ns,
                        "thread_cpu_ns": sample.thread_cpu_ns,
                        "error_type": None if sample.error_type is None else sample.error_type[:128],
                    }
                    for index, sample in enumerate(samples)
                ],
                "caveats": [
                    "Actual byte equality groups are per physical job/direct-operation scope.",
                    "Data equality and complete anchor equality are separate grouping axes.",
                    "Missing anchor fields remain UNKNOWN; matching missing values prove no anchor equality.",
                    "Nested wall/thread CPU spans are nonadditive, including across the three labels.",
                    "OVERHEAD_NOT_ISOLATED: observed span costs include wrappers and nested calls.",
                    "Repeated full-decode label counts show calls, not cache authority or business success.",
                    "No raw financial body is included; digests are computed only during report.",
                ],
            }
        finally:
            if clear:
                self._samples.clear()
