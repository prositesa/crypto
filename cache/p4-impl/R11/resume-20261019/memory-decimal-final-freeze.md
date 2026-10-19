# Canonical typed Decimal memory-copy repair

Frozen source b477a586a7d4f130de9a655bf9519028edb1a24495feed752c934a874c708afd and test f35228c7c8679259059b3cc4c1c6ae97bd00a54303a348644418d9f829fd5b4c for parent focused Linux verification. No other tracked source changed.

The clone now sends warning-validated model_dump through existing public canonical_json before unchanged model_validate_json and raw structural/type/extra/key checks. A typed Decimal exponent/negative zero becomes its existing canonical decimal text. Forged exponent strings still fail; ExactDecimal grammar and legacy record producers are unchanged.

Three genuine new before-fix cases actually failed at the clone: zero, actual pool1E-8 and validated canonical-identical negative zero. The after run has11 PASS in5.30s: all6new cases and5existing strict-copy negatives. First Ruff composite-assert warning is preserved; final Ruff/format pass. Strict mypy2 passed before assertion-only split; exact-final Linux statics belong to parent. No full Windows module or standalone diagnostic repeated.

SEPARATE UNFIXED DEBT: evaluate2639 universally multiplies cap.unit_use by native q in utilization metadata. OPEN_POSITIONS unit_use means one added instrument. Thus1held instrument+q5 falsely reports used6/headroom0 while the actual countgate uses2. The regression's countzero is an observed typed source value, NOT proof countmetadata is correct or pool cash is exactlyzero. The real pool1E-8 case is independent. A future count repair must separately revise the zero-origin fixture, e.g genuine poolzero at modeled available1000.25; no count/test repair is made now.

Historical cash diagnostic remains overallpartial at old5e and immutable. It concretely observed modeled750 admission-budget gap0.1749; equality publication then failed the clone. New tests recover that publication path, but no cash-sidecar/schema, durable/app/dispatch/LIVE or actual-exchange claim is added.
