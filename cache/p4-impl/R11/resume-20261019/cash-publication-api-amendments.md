# Cash publication API amendments

This additive root-adopted note refines the unchanged cash contract8ba8bc13 /9c9b6526; original bytes are preserved.

V requires `collateral_usd_price: Fraction`, not Decimal. Existing verifier conversion `_Check._usd(pool.asset,Fraction(1))` is already the exact selected-original rational, and the context producer can pass Fraction(original Decimal I) losslessly. All other amount arguments remain required Decimal, last remains required-but-nullable and every original Binance freshness/branch rule stays. No new default, formula, index selection, rounding or source authority is added. The independent V helper must not call E. Public Fraction input must be strictly positive/canonical and revalidate original numerator/denominator before normalization.

Raw native pool shortfall maps to existing INSUFFICIENT_MARGIN, not LIMIT_MARGIN_BUDGET. Financial projection change is nonexecutable SOURCE_CHANGED/unsupported epoch data for future bounded recollection/refusal; do not mislabel it a RiskCode or a v2-replayed rejection. Final application association/engine enforcement remains unimplemented. No code/test execution is authorized by this note.
