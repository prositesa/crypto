# Reservation factory independent review

Prepared requirements only; author source and tests pending. R11 remains incomplete.

The adopted contract `2fcd3f01dcd6395f245a13ae851a4e257ca3741119ae826e0409fb54b91d3314` / `9bb8862b1b7aca929f9a9af6a6a5e8ef1f5cc3767d0e8591640c5f84d096543c` and existing money/native-spec/verdict models were read. No source/test edits, product imports, tests, Docker, Git, sync or router calls occurred.

Review will require all three unchanged explicit anchors through public v2 replay; actual non-dry entry-only mapping from freshly decoded originals; exact native q/CS/CV and existing upward initial-margin rule; original declared stop rather than attached rounded stop; correct enum/TTL/ID/trade/scope binding; and full regenerated-spec equality at the memory consumer. Genuine positives and direct non-schema negatives are required.

The adopted margin is native initial margin. Opening cash, entry fees and true joint-cap acceptance remain separate unresolved integration debt. No durable/source-auth/dispatch/settlement or full R11 claim is made.

## Coherent candidate read

All115 source lines at `f5e121d46441c366fc2c3e0e623f6af8e1270588a670e1a3ef931e6452e67f9a` and all472 test lines at `be19c1aa8d897745bde56df3112369f1e34a49fe3213b0e66722cf6833c2f5fa` were read. No concrete source blocker was found. Existing public v2 verification and independent anchors are reused, and the contract-linear conversion explicitly treats price1 as a unit identity, with no fabricated market sample. Tests include native Fraction/upward-margin oracles and a complete synthetic own OKX account.

One test specificity gap was sent to author/root before run: non-entry parametrization currently checks only `approval is None`; assert actual protection payload, dry flag and rejection kind individually so an accidental generic refusal cannot mask the intended categories. Full-spec memory-consumer equality and actual final receipts remain pending.
