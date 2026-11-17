"""Pure, conditional arithmetic; no clocks, processes, files, or runtime authority.

The caller must independently qualify the evidence and supply a certified lower
bound on COMMAND duration. A rounded surrounding step is not such a bound unless
all time outside the command has a certified upper bound.
"""

from decimal import Decimal, InvalidOperation, ROUND_FLOOR

NS = 1_000_000_000
QUALIFICATIONS = (
    "native_before_precedes_command",
    "native_after_follows_command_and_retirement",
    "same_comparable_timeline_with_bounded_error",
    "command_duration_lower_bound_certified",
    "source_tool_and_run_identity_verified",
)


def command_lower_ns(step_seconds, non_command_upper_ns, duration_conversion_loss_ns=0):
    """Subtract rounding, ALL outside-command overhead, and clock-conversion loss.

    None means unknown, never zero overhead. The 0.1-second rounding allowance
    intentionally exceeds half a rounding unit and must match the pinned producer.
    This calculation does not itself certify any of its inputs.
    """
    if non_command_upper_ns is None:
        return None
    for value in (non_command_upper_ns, duration_conversion_loss_ns):
        if type(value) is not int or value < 0:
            raise ValueError("overhead and conversion loss must be nonnegative integer ns")
    if isinstance(step_seconds, bool):
        raise ValueError("duration is not boolean")
    try:
        seconds = Decimal(str(step_seconds))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("duration is not finite decimal seconds") from exc
    if not seconds.is_finite() or seconds < 0:
        raise ValueError("duration is not finite nonnegative seconds")
    nanos = int((seconds * NS).to_integral_value(rounding=ROUND_FLOOR))
    return max(0, nanos - 100_000_000 - non_command_upper_ns - duration_conversion_loss_ns)


def evaluate(rows, qualifications, *, evidence_kind):
    """Return only a sufficient conditional bound; a failed bound proves no absence.

    Every row is an interval on one independently qualified common timeline:
    before event lies in [S-eS,S+eS]; after event in [F-eF,F+eF].
    COMMAND elapsed time on that timeline is at least L. Error margins include
    timestamp precision, sampling skew, UTC mapping, clock drift, and discontinuity
    bounds. Endpoint consistency alone does not establish those bounds.
    """
    if evidence_kind not in {"INERT_SYNTHETIC", "NATIVE_OBSERVATIONS"}:
        raise ValueError("unknown evidence kind")
    if not isinstance(rows, list) or len(rows) != 3:
        raise ValueError("this bounded calculation requires exactly three command records")
    missing = [name for name in QUALIFICATIONS if qualifications.get(name) is not True]
    terms = []
    labels = set()
    for row in rows:
        label = row.get("label")
        if not isinstance(label, str) or not label or label in labels:
            raise ValueError("three distinct nonempty command labels required")
        labels.add(label)
        names = ("before_utc_ns", "after_utc_ns", "before_error_ns", "after_error_ns")
        for name in names:
            value = row.get(name)
            if value is None:
                missing.append(label + ":" + name)
            elif type(value) is not int or value < 0:
                raise ValueError(name + " must be nonnegative integer ns or unknown")
        lower = row.get("command_lower_ns")
        if lower is None:
            missing.append(label + ":command_lower_ns")
        elif type(lower) is not int or lower < 0:
            raise ValueError("command lower bound must be nonnegative integer ns or unknown")
        if any(row.get(name) is None for name in names) or lower is None:
            continue
        start = row["before_utc_ns"]
        finish = row["after_utc_ns"]
        before_error = row["before_error_ns"]
        after_error = row["after_error_ns"]
        if finish + after_error < start - before_error:
            raise ValueError("causal anchor intervals inconsistent")
        if lower > finish + after_error - start + before_error:
            raise ValueError("duration lower bound exceeds possible containing interval")
        terms.append({
            "label": label,
            "command_start_upper_ns": finish + after_error - lower,
            "command_end_lower_ns": start - before_error + lower,
        })
    if missing:
        return {"status": "UNPROVEN", "missing": missing, "evidence_kind": evidence_kind}
    start_upper = max(term["command_start_upper_ns"] for term in terms)
    end_lower = min(term["command_end_lower_ns"] for term in terms)
    bound = end_lower - start_upper
    positive = bound > 0
    return {
        "status": ("INERT_CONDITIONAL_OVERLAP" if evidence_kind == "INERT_SYNTHETIC"
                   else "CONDITIONAL_COMMAND_OVERLAP") if positive else "UNPROVEN",
        "evidence_kind": evidence_kind,
        "terms": terms,
        "common_start_upper_ns": start_upper,
        "common_end_lower_ns": end_lower,
        "common_duration_lower_ns": bound,
        "meaning": ("Positive only under independently verified qualifications; not runtime acceptance."
                    if positive else "No sufficient positive bound; actual overlap or absence remains undecided."),
    }
