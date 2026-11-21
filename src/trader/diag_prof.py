"""DIAG (temporary, never merged): bounded cProfile tops and wall-time laps."""

import cProfile
import io
import pstats
import sys
import time

_COUNTS: dict[str, int] = {}
CALLERS = (
    "_encode_financial_full",
    "_encode_transition_full",
    "_codec_data",
    "risk_records.py:140",
    "paper.py:[0-9]+[(]_sync[)]",
    "_native_flat_history_bytes",
    "capture_source",
    "copy_financial_inputs",
    "venue.py:[0-9]+[(]_install[)]",
    "decode_transition",
    "_decode_financial_full",
    "paper_ports.py:[0-9]+[(]_canonical_model",
    "stage_a.py:[0-9]+[(]_bars",
    "canonical_json.py:[0-9]+[(]canonical_bytes",
)


def now() -> int:
    return time.perf_counter_ns()


def lap(label: str, t0: int, limit: int = 16) -> int:
    n = _COUNTS.get("T" + label, 0)
    _COUNTS["T" + label] = n + 1
    t1 = time.perf_counter_ns()
    if n < limit:
        sys.stderr.write(f"DIAGT {label}#{n} ms={(t1 - t0) / 1e6:.1f}\n")
    return t1


def start(label: str, limit: int = 3, at: int | None = None) -> object:
    n = _COUNTS.get(label, 0)
    _COUNTS[label] = n + 1
    if n >= limit or (at is not None and n != at):
        return None
    prof: cProfile.Profile | None = cProfile.Profile()
    try:
        prof.enable()
    except ValueError:
        prof = None
    return (label, n, prof, time.perf_counter_ns())


def stop(token: object) -> None:
    if token is None:
        return
    label, n, prof, t0 = token  # type: ignore[misc]
    ms = (time.perf_counter_ns() - t0) / 1e6
    body: list[str] = []
    if prof is not None:
        prof.disable()
        out = io.StringIO()
        pstats.Stats(prof, stream=out).sort_stats("cumulative").print_stats("/work/src/", 32)
        body = [
            ln[:210]
            for ln in out.getvalue().splitlines()
            if "/work/src/" in ln or "function calls" in ln
        ]
        out = io.StringIO()
        pstats.Stats(prof, stream=out).sort_stats("tottime").print_stats(14)
        body.append("-- tottime --")
        body += [ln[:210] for ln in out.getvalue().splitlines()[-16:] if ln.strip()]
        for pat in CALLERS:
            out = io.StringIO()
            pstats.Stats(prof, stream=out).sort_stats("cumulative").print_callers(pat)
            body.append("-- callers " + pat + " --")
            body += [
                ln[:230].replace("/work/src/", "")
                for ln in out.getvalue().splitlines()
                if "/work/src/" in ln or "->" in ln or "<-" in ln
            ][:24]
    sys.stderr.write(
        f"DIAGP {label}#{n} ms={ms:.1f} prof={prof is not None}\n" + "\n".join(body) + "\n"
    )
