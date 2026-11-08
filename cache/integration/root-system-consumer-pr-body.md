Native startup could start reconciliation sources without resuming every sealed SYSTEM actor. It also constructed an Engine with a fresh journal facade instead of the same journal captured by its native OMS.

Bind SYSTEM to the original OMS journal and await each original actor recovery before starting any source or VenueStart. Retain the existing shielded startup task, reject replaced recovery methods, and recheck actor ownership and lifetime after awaits. The original recovery algorithm and its no-resend behavior are unchanged.

This continues the existing E17 consumer branch, with ordinary development dependencies on PR156 and PR157. It is a draft: complete default registry/account/scope/PAPER composition and phase acceptance remain open.

Validation:
- Ruff, formatting and strict mypy pass for both changed modules; original product module inverse and all existing test code AST are qualified.
- Current default pre-gate is GREEN (static, 159 affected paths). Two actual Linux cases PASS (6.06s, clean source d58fb5e26, zero skips/deselections and no remaining test container): each recovers two real Engine/OMS/Writer actors over the original empty journal before an explicitly refused VenueStart. These use a genuine custom actor factory; the production execution_inputs constructor keyword is source-qualified, not complete default-factory acceptance.
- Existing SYSTEM 1,332-case and E17 ten-case receipts are retained for their original scopes. Five cancellation, replaced-call, owner-swap and missing-actor controls also PASS on acfa25262; the strengthened exact cancellation oracle passes separately on 67ec4ad16. Seven distinct current cases are qualified across retained receipts (2 + 4 unchanged + 1 corrected), with bounded independent source/test reviews closed. Current full affected/integrated gates, actual production factory/healthy Source composition, ARM and release/deployment remain open.
