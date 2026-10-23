"""Shared helpers for the RC-FT and EX-T outcome tables (loaded by build_tables.py, given as h.scen)."""

from __future__ import annotations

VER, LIVE, UNV = "VERIFIED", "VERIFIED_LIVE", "UNVERIFIED"

# Configuration keys the expected outcomes use, with the plan text that sets the value.
KEYS = {
    "protect.verify_deadline_ms": (5000, "protect.verify_deadline_ms 5000 (C-02)", None),
    "exec.settle_window_ms": (5000, "exec.settle_window_ms 5000", None),
    "exec.recv_window_write_ms": (3000, "exec.recv_window_write_ms (3000, le exec.recv_window_ms)", None),
    "exec.acceptance_margin_ms": (1000, "exec.acceptance_margin_ms (1000)", 1295),
    "exec.indeterminate.recheck_ms": (1000, "exec.indeterminate.recheck_ms 1000", None),
    "exec.retry.entry_attempts": (0, "exec.retry.entry_attempts 0;", None),
    "exec.retry.reduce_only_attempts": (3, "exec.retry.reduce_only_attempts 3;", None),
    "exec.retry.backoff_ms": ([200, 400, 800], "exec.retry.backoff_ms [200, 400, 800];", None),
    "exec.fault.unknown_trip_count": (3, "exec.fault.unknown_trip_count 3 (new);", None),
    "exec.journal.db_timeout_ms": (500, "exec.journal.db_timeout_ms 500", None),
    "exec.ejournal.prealloc_mb": (16, "exec.ejournal.prealloc_mb 16", None),
    "protect.trigger_stall_ms": (3000, "protect.trigger_stall_ms 3000;", None),
    "protect.backstop.breach_hold_s": (5, "protect.backstop.breach_hold_s 5;", None),
    "protect.replace.max_gap_ms": (2000, "protect.replace.max_gap_ms 2000;", None),
    "recon.max_resolve_s": (120, "recon.max_resolve_s 120;", None),
    "recon.stable_reads_required": (2, "recon.stable_reads_required 2;", None),
    "recon.flat_reads": (2, "recon.flat_reads 2;", None),
    "recon.absent.quarantine_s": (60, "recon.absent.quarantine_s 60;", None),
    "recon.absent.recheck_s": (10, "recon.absent.recheck_s 10;", None),
    "recon.poll_s.positions": (30, "recon.poll_s.positions 30;", None),
    "recon.poll_s.algo_orders": (30, "recon.poll_s.algo_orders 30;", None),
    "recon.poll_s.coinm_algo": (10, "recon.poll_s.coinm_algo 10 (new)", None),
    "recon.net.recover_hold_s": (30, "recon.net.recover_hold_s 30;", None),
    "recon.tol.balance_fraction": ("0.0005", "recon.tol.balance_fraction 0.0005;", None),
    "recon.tol.balance_min_units": ("0.01", "recon.tol.balance_min_units \"0.01\";", None),
    "stream.user.silence_s": (200, "stream.user.silence_s 200", 1362),
    "time.offset_alarm_ms": (500, "time.offset_alarm_ms 500", None),
    "exec.entry.gtx_ttl_s": (900, "exec.entry.gtx_ttl_s 900", 1106),
}

KINDS = {"LOG", "STATE", "EVENT", "REPORT", "TIMING", "ORDER", "STATIC"}


def make(h, table_ref: str):
    """Return (rows, sc) where sc(...) appends one scenario row."""
    P = h.P
    rows: list[dict] = []

    def sc(rid: str, *, title: str, gate: str, owners=(), mandatory=False, injected=None, variants=(),
           expected=(), plan=(), bx=(), wire=(), keys=(), switches=(), amend=(), void=(), status=VER, why=None,
           depends=(), extra_assert=(), notes=(), open_items=()):
        exp = []
        for i, item in enumerate(expected, 1):
            kind, _, text = item.partition(": ")
            if kind not in KINDS:
                raise ValueError(f"{rid}: bad kind {kind!r} in {item!r}")
            exp.append({"id": f"{rid}.e{i}", "kind": kind, "assert": text})
        if gate in ("VOID", "P6", "P19") and status == VER:
            status = "NOT_APPLICABLE"
        cells = h.DOCCELLS(table_ref, rid)
        key_rows = []
        for k in keys:
            value, anchor, near = KEYS[k]
            key_rows.append({"key": k, "value": value, "plan": P(anchor, near)})
        rows.append({
            "id": rid,
            "title": title,
            "gate": gate,
            "owners": list(owners),
            "mandatory": mandatory,
            "injected": injected,
            "variants": [{"id": f"{rid}.v{i}", "text": v} for i, v in enumerate(variants, 1)],
            "expected": exp,
            "switch_variants": list(switches) or "ALL (every scenario runs under every switch variant, RC-A01)",
            "always_assert": "RC-U01..RC-U08" if gate == "P5" else None,
            "extra_assert": list(extra_assert),
            "keys": key_rows,
            "wire_facts": list(wire),
            "bx": [h.BX(b) for b in bx],
            "amendments": list(amend),
            "void": list(void),
            "open_items": list(open_items),
            "fact_status": status,
            "unverified": why,
            "depends_unverified": list(depends),
            "notes": list(notes),
            "doc": [h.DOCROW(table_ref, rid)],
            "doc_text": {"fault": cells[1] if len(cells) > 1 else None, "expected": cells[2] if len(cells) > 2 else None},
            "plan": list(plan),
        })

    return rows, sc


def amendment(h, name: str, anchor: str, effect: str, near: int | None = None) -> dict:
    return {"amendment": name, "plan": h.P(anchor, near), "effect": effect}


def void(text: str, reason: str) -> dict:
    return {"doc_part": text, "reason": reason}
