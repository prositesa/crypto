from pathlib import Path

p = Path(__file__).resolve().parent.parent.parent / "PLAN.md"
t = p.read_text(encoding="utf-8")
reps = [
    ("- reads the bundle with SF-1 into its own scratch, re-classifies those bytes in its classify child and checks the cert signature;",
     "- reads the bundle with SF-1 into its own scratch, re-classifies those bytes in its classify child and checks the cert signature. The classifier also needs the BASE release bytes; sbgk takes them from its own retained copy of the last activated bundle (for the GO LIVE baseline, from the bundle the lead installs) (PLAT-06);"),
    ("  - FN17: a NEW private CA is generated inside sbox at SI9",
     "  - FN17 (portal peer matrix): the core.sock peer matrix drops venue.key.*, venue.account.confirm_change, venue.disconnect and venue.trading.set ON (P5 AMENDMENT 5 E17).\n  - FN17 (TLS): a NEW private CA is generated inside sbox at SI9"),
    ("  - FN35 runs together with SI28.",
     "  - FN35 runs together with SI28.\n  - The 80% and 90% disk alarms are re-based on the readme :169 reserve, since the storage governor now also governs the CIJ, the shadow outputs, the SI logs and the coder transcripts (si-design 4.16)."),
    ("- Usage is logged per session: Claude's total_cost_usd as a client-side estimate, token counts for the others.",
     "- Usage is logged per session: Claude's total_cost_usd as a client-side estimate, token counts for the others.\n- If one coder's sign-in expires, SI continues with the other coders and only a digest line is sent. If no coder is left, SI pauses (no trading effect) and one e-mail is sent. Every brain re-sign-in alert for a vendor also covers that vendor's workshop sign-in, so it is one visit (ADV-13)."),
    ("  - the FN18 seccomp profile \"ai\" applies to coders, testrun, the shadow twins and the mutation workers.",
     "  - the FN18 seccomp profile \"ai\" applies to coders, testrun, the shadow twins and the mutation workers;\n  - the caps measured in SI10 and SI21 ship as the policy.toml defaults, because loosening a policy value later is his Save (PLAT-11)."),
]
for a, b in reps:
    n = t.count(a)
    assert n == 1, (a[:80], n)
    t = t.replace(a, b)
p.write_text(t, encoding="utf-8")
print("ok", len(reps))
