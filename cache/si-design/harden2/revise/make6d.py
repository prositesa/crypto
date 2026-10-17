import sys
kr=open('kr-design/PLAN.md',encoding='utf-8').read().split('\n')
start=next(i for i,l in enumerate(kr) if l.startswith('Host: futures.kraken.com:443 only'))
end=next(i for i,l in enumerate(kr) if l.startswith('### 6.4 Router changes'))
body=kr[start:end]
while body and body[-1].strip()=='': body.pop()
txt='\n'.join(body)
reps=[
("stopPrice = the declared stop, no limitPrice, role gps.",
 "stopPrice = S*_pos (4.5 B1), or the declared stop when they are equal or S*_pos is unknown (R2: QR2-09), no limitPrice, role gps."),
("re-reads at 30, 60, 120 and 240 s, then at the normal 900 s,",
 "re-reads every 30 s for 2 minutes, then every 60 s until 1,800 s, then at the normal 900 s (R2: PC2-30),"),
("PASS only when L == {FIXED_IP/32} AND the legacy allowedCidrBlock is null or equals FIXED_IP/32.",
 "PASS only when L is non-empty and every entry is r/32 for an r in RELAY_IPS (today {FIXED_IP}; 4.5, R2: PC2-29) AND the legacy allowedCidrBlock is null or one of those."),
("Action: the B2 ioc, reduce-only, role gfd, largest F_next first, until the sum fits.",
 "Action: the trim of 4.5 B3 (the smallest quantity that restores the fit, largest F_next first; R2: QR2-07), each trim the B2 ioc, reduce-only, role gfd. B3 is never S1 (4.5 attribution)."),
("Action: si B4; the new stop is the B1 stp form at S'; if the mark is already through S', the B1 ioc. B4 never adds margin and never sends KR-W4.",
 "Action: si B4, measured beyond S*_pos and never when S*_pos is at or beyond the entry (R2: QR2-07); the new stop is the B1 stp form at S'; if the mark is already through S', the B1 ioc. B4 never adds margin and never sends KR-W4. A B4 firing at the leverage G7 admitted is GUARD_MODEL_DRIFT, never S1 of core (4.5 attribution)."),
("Fallback when that placement fails: never mkt; the B2 collar ioc on the whole position (role gfl), re-priced once on outsidePriceCollar; any quantity left is uncovered and B1 (b) fires for it at once.",
 "Fallback when that placement fails: never mkt; first one read of the open orders, and an own VALID_STOP at or tighter than S*_pos covering the whole quantity is adopted (MOVE_NOT_APPLIED, no close); otherwise the B2 collar ioc on the whole position (role gfl), re-priced once on outsidePriceCollar; any quantity left is uncovered and B1 (b) fires for it at once. RS-KR, B1 and B4 hold the per-position lock of 4.5 B1 (R2: QR2-08)."),
("- W for Kraken uses the linear formula with f_v = F_V (0.0010) and a = A (0.002).",
 "- W for Kraken uses the linear formula with f_v = F_V (0.0010) and a = A (0.002).\n- G6K (R2: ATK2-02, QR2-12; 4.5): the guard's own fee measurement from feeCalculationInfo.percentageFee of its GET /api/history/v3/executions (history pool); while the newest measured rate of an sbox-signed fill exceeds F_V, Kraken RISK_INCREASING is refused GUARD.FEE_ABOVE_CEILING (race) with one URGENT e-mail; before the first sample and while refused, only the DRILL book at venue minimum size is signed."),
]
for a,b in reps:
    n=txt.count(a)
    if n!=1: print("MISSING/MULTI",n,a[:60]); sys.exit(1)
    txt=txt.replace(a,b)
head=("### 6.D KRAKEN ROWS (kr-design [J], inserted 2026-10-17 by SAFE BOX round 2; fills U10; KR15 builds it, SI4 writes the signer to it)\n\n"
"This is kr-design's hand-off [J] (.cache/kr-design/PLAN.md, \"[J] Hand-off to .cache/si-design/PLAN.md\"), copied with its notes for the SAFE BOX reviser applied to the other sections of this plan. Where 6.D and any other text of this plan disagree on Kraken, 6.D wins. \"si\" below means this plan. Round-2 changes to the copied text are marked R2 and are handed back to kr-design in 6.C (KR hand-off).\n\n")
open('si-design/harden2/revise/6d.md','w',encoding='utf-8').write(head+txt+'\n')
print("ok",len(txt))
