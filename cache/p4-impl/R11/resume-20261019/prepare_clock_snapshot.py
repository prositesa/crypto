"""Root-owned mechanical extraction after the shared task claim was synced."""
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
p = ROOT / 'src/trader_domain/clock.py'
before = p.read_bytes()
assert sha256(before).hexdigest() == 'c0fc1e34215effaad3c28deb5d4c74ad58c84f1adb618ded2d994ce83450d200'
assert b'\r' not in before
history = Path(__file__).parent / 'clock-snapshot-history'
history.mkdir(exist_ok=True)
with (history / 'clock-c0fc1e34.py').open('xb') as f:
    f.write(before)
t = before.decode().replace('\r\n', '\n')
start = t.index('    def _sample_cause(\n', t.index('class ClockOffsetEstimator:'))
end = t.index('    def corrected_utc_ns(self)', start)
old_methods = t[start:end]
# Preserve the original expressions; only ownership/parameter names change.
pure = '\n'.join(line[4:] if line.startswith('    ') else line for line in old_methods.split('\n'))
pure = pure.replace('def _sample_cause(\n    self, sample: OffsetSample, mono_now: int, utc_now: int\n)',
    'def _sample_cause(\n    policy: ClockOffsetPolicy, sample: OffsetSample, mono_now: int, utc_now: int\n)')
pure = pure.replace('self._policy', 'policy').replace('self._allowance_ns(age_ns)', '_offset_allowance_ns(policy, age_ns)')
pure = pure.replace('def _estimate_without_sample(self, causes: set[OffsetReason]) -> OffsetEstimate:',
    'def _estimate_without_sample(\n    samples: tuple[OffsetSample, ...], invalidated: bool, causes: set[OffsetReason]\n) -> OffsetEstimate:')
pure = pure.replace('self._samples', 'samples').replace('self._invalidated', 'invalidated')
pure = pure.replace('def _estimate_from(self, best: OffsetSample, usable: int, mono_now: int) -> OffsetEstimate:\n    policy = policy',
    'def _estimate_from(\n    policy: ClockOffsetPolicy, best: OffsetSample, usable: int, mono_now: int, held: int\n) -> OffsetEstimate:')
# The first len(samples) belongs to the no-sample branch; the second to selected estimation.
at = pure.index('def _estimate_from(')
pure = pure[:at] + pure[at:].replace('samples_held=len(samples)', 'samples_held=held')
assert 'self.' not in pure

addition = '''@dataclass(frozen=True, slots=True)
class OffsetObservation:
    """One supplied host reading and the exact sample selected for its estimate.

    This is arithmetic evidence, not source authentication or entry permission.
    In particular, signing usability can coexist with a NO_TRADE offset alarm.
    """

    host_utc_ns: int
    monotonic_ns: int
    selected_sample: OffsetSample | None
    estimate: OffsetEstimate


def _detached_offset_sample(sample: OffsetSample) -> OffsetSample:
    if type(sample) is not OffsetSample:
        raise ValueError("an exact OffsetSample is required")
    return OffsetSample(
        offset_ns=sample.offset_ns,
        rtt_ns=sample.rtt_ns,
        uncertainty_ns=sample.uncertainty_ns,
        anchor_utc_ns=sample.anchor_utc_ns,
        anchor_mono_ns=sample.anchor_mono_ns,
        server_time_ms=sample.server_time_ms,
    )


@dataclass(frozen=True, slots=True)
class ClockOffsetSnapshot:
    """Detached estimator originals for pure projection of supplied host readings.

    Export has the estimator's SINGLE OWNER contract. A composition owner must
    couple actual producer changes to its publication; this object alone proves
    neither cross-thread consistency nor a governing source generation.
    """

    policy: ClockOffsetPolicy
    samples: tuple[OffsetSample, ...]
    invalidated: bool

    def __post_init__(self) -> None:
        """Revalidate and detach originals, including nested frozen objects."""
        if type(self.policy) is not ClockOffsetPolicy:
            raise ValueError("an exact ClockOffsetPolicy is required")
        raw = self.policy.model_dump(mode="python", warnings="error")
        if set(self.policy.__dict__) != set(raw):
            raise ValueError("clock policy has unknown original fields")
        policy = ClockOffsetPolicy.model_validate(raw, strict=True)
        if type(self.samples) is not tuple or len(self.samples) > policy.sample_count:
            raise ValueError("samples must be a tuple within the original policy bound")
        if type(self.invalidated) is not bool or (self.invalidated and self.samples):
            raise ValueError("invalidated state must be explicit and have no samples")
        samples = tuple(_detached_offset_sample(sample) for sample in self.samples)
        object.__setattr__(self, "policy", policy)
        object.__setattr__(self, "samples", samples)

    def project(self, *, host_utc_ns: int, monotonic_ns: int) -> OffsetObservation:
        """Use CURRENT host UTC plus selected offset semantics, without a clock read.

        A backwards monotonic reading retains the original CLOCK_STEPPED result.
        No anchored-monotonic substitute or implicit host-time fallback is used.
        """
        if type(host_utc_ns) is not int or type(monotonic_ns) is not int:
            raise ValueError("host readings must be integer nanoseconds")
        return _project_offset(
            self.policy, self.samples, self.invalidated, host_utc_ns, monotonic_ns
        )


def _offset_allowance_ns(policy: ClockOffsetPolicy, elapsed_ns: int) -> int:
    return WALL_CLOCK_ALLOWANCE_NS + elapsed_ns * policy.drift_bound_ppm // PPM_DIVISOR


'''
addition += pure + '''def _project_offset(
    policy: ClockOffsetPolicy,
    samples: tuple[OffsetSample, ...],
    invalidated: bool,
    utc_now: int,
    mono_now: int,
) -> OffsetObservation:
    usable: list[OffsetSample] = []
    causes: set[OffsetReason] = set()
    for sample in samples:
        cause = _sample_cause(policy, sample, mono_now, utc_now)
        if cause is None:
            usable.append(sample)
        else:
            causes.add(cause)
    if not usable:
        estimate = _estimate_without_sample(samples, invalidated, causes)
        selected = None
    else:
        best = min(usable, key=lambda sample: (sample.rtt_ns, -sample.anchor_mono_ns))
        estimate = _estimate_from(policy, best, len(usable), mono_now, len(samples))
        selected = _detached_offset_sample(best)
    return OffsetObservation(utc_now, mono_now, selected, estimate)


'''
t = t[:start] + t[end:]
old = '''        usable: list[OffsetSample] = []
        causes: set[OffsetReason] = set()
        for sample in self._samples:
            cause = self._sample_cause(sample, mono_now, utc_now)
            if cause is None:
                usable.append(sample)
            else:
                causes.add(cause)
        if not usable:
            return self._estimate_without_sample(causes)
        best = min(usable, key=lambda sample: (sample.rtt_ns, -sample.anchor_mono_ns))
        return self._estimate_from(best, len(usable), mono_now)
'''
assert t.count(old) == 1
t = t.replace(old, '''        return _project_offset(
            self._policy, tuple(self._samples), self._invalidated, utc_now, mono_now
        ).estimate
''')
old = '        return WALL_CLOCK_ALLOWANCE_NS + elapsed_ns * self._policy.drift_bound_ppm // PPM_DIVISOR'
assert t.count(old) == 1
t = t.replace(old, '        return _offset_allowance_ns(self._policy, elapsed_ns)')
marker = '@dataclass(frozen=True, slots=True)\nclass RoundReport:'
assert t.count(marker) == 1
t = t.replace(marker, addition + marker)
marker = '    # -- measuring ---------------------------------------------------------------------------\n'
assert t.count(marker) == 1
t = t.replace(marker, '''    def snapshot(self) -> ClockOffsetSnapshot:
        """Export detached originals under the existing single-owner discipline.

        This performs no clock read and grants no publication/entry authority.
        Later record/invalidate calls cannot change the exported snapshot.
        """
        return ClockOffsetSnapshot(self._policy, tuple(self._samples), self._invalidated)

''' + marker)
after = t.encode()
assert p.read_bytes() == before
p.write_bytes(after)
print(sha256(after).hexdigest())
