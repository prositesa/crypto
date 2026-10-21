# PAPER fee-model proposal v2: mandatory native positive boundary

Status: CACHE ONLY, UNADOPTED, NOT IMPLEMENTED/TESTED. Read with preserved
`paper-fee-model-semantics-proposal-01a15df5-v1.md`. All v1 source semantics,
specification rationale, exact optional-field/codec/old-hash rules and open
questions remain unless explicitly replaced below. This v2 REPLACES v1's
conditional "novel model-based positive" repository predicate. Root disposition
is still required before claiming code; no user risk decision is invented.

## Closed v1 omission bypass

v1's store rule was insufficient: a native PAPER/SIMULATION world could omit both
optional model operands and supply fresh legacy FeeRates, so the rule would
never inspect an actually CLOSED/UNAVAILABLE configuration. A good rule cannot
be conditional on a caller choosing to reveal its own source semantics.

Proposed minimal v2 rule:

1. Preserve EXACT existing duplicate-first request/content recovery. It returns
   the original historical receipt before any source/time read, including when
   the source is now closed. No renewal or new dispatch authority follows.
2. Reuse the existing executable-positive definition in
   `memory_store._check_context`: risk-increasing, decision not REJECTED,
   dry_run=False, with the existing validated entry OR protection approval.
   Widening protection is covered even without a new entry cash reservation.
3. For EVERY such novel positive on a PAPER/SIMULATION book whose ACTUAL captured
   `base.books[book].virtual` is the existing private `_OwnedVirtual`, require:
   BOTH explicit model policy operands; the actual fixed registered owner; the
   original native registration/load/genesis association; and the same actual
   `_ConfigActive`/activation with matching selection/T and all consumed rates.
   Do not allow fallback to the legacy fee-age branch on that owned world.
4. This deliberately also closes a generic flat `_OwnedVirtual` genesis without
   a genuine active native config. Merely initializing virtual capital is not a
   configured fee source. That historical fixture behavior must be migrated or
   expected to refuse; do not grandfather it through a product bypass.
5. A present model declaration on a generic/non-native world also refuses:
   no matching actual `_OwnedVirtual`/registered native owner/active config means
   no native configured-model publication. A fabricated/equal activation or
   selection, matching rates, hash, stamp or public DTO cannot replace that.
6. Existing raw generic fixture worlds with `virtual=None` AND model absent keep
   their legacy mathematical/repository behavior. All old pure domain
   evaluation/replay with model absent also remains byte/behavior compatible.
   These generic legacy facts still provide no native source/ENTRY authority.

This is a change to the native-positive/source boundary, not a claim that every
old generic-genesis positive commit remains accepted. Its scope must be named
in the actual claim and meaningful fixture migration.

## Why no enrollment flag or ACTIVE-only native detection

Do not define native ownership as "currently ACTIVE" or
`owner._registered_in(root)` alone: an actual source loss/closure could then
become a generic fallback and evade the rule. Do not introduce an
`enrolled=True` token, second owner or public completion constructor.

Using only existing `owner._load is None` as generic detection is also fragile:
`_register_native` sets `_binding_started` under the publication lock before
its later root swap. A source-binding attempt can therefore start while a
previous root pointer is unchanged. An enrollment heuristic would need another
bounded final association check and more state semantics. v2 instead uses the
unambiguous actual `_OwnedVirtual` world boundary and closes unsupported generic
genesis positives. It adds no numeric threshold or authority flag.

## Actual association, not type/equality

All heavy copy/codec/replay/validation occurs outside the existing root lock.
From the actual base root and its actual fixed owner retain:

- actual repository/book/fixed-owner identity;
- actual private native load/registration and original native invocation/genesis;
- exact `_ConfigActive` leaf and actual `PaperConfigActivation` references;
- model selection/T from that retained activation, compared with the decoded
  context's finite canonical model record and the complete actual rate table;
- the held native helper/operation identities needed to prevent a substituted
  accessor or a callback-copy from donating a positive association.

Do not get these through a second public capture that might observe another
root, and do not compare only `_ConfigActive` type or equal public fields.
Revalidate final held operation/owner associations after all off-lock callbacks
and allocations. Under the existing final publication lock check only bounded
native identities and the existing `latest_root is base_root` CAS; do not invoke
a graph copier, loader, arbitrary callback, clock refresh or network source.

A genuine close/registration/config/financial/source publication before CAS
must retain the winner and refuse the tentative new positive. It cannot rebase
around a same-stamp change or A-B-A. No new commit route or optional source-aware
flag is added; every qualifying native positive uses the same mandatory path.

The per-book fixed owner can supply the existing FeeSource `fee_rates(key)` by
reading its actual active configuration. Its native collector must derive
policy selection/T and every keyed model FeeRates row from the same private
captured association. Public rows/selection remain historical; they are not
the final source check. Unsupported keys/books/configuration and rate1 values
stay unavailable without clamping, retiming or loader reactivation.

## Unchanged minimal/history cases

- Valid reductions retain their original own-object path and never need fee
  configuration, full H1/state/history/market/guard or model-positive evidence.
- Rejected audit records may retain declared historical model facts but gain no
  positive source custody from them. Do not prevent honest rejection logging by
  demanding an ACTIVE source for a rejection.
- Non-executable dry-run previews and pure replay remain historical math. Their
  injected provider cannot become a native collector or final admission source.
- An exact duplicate after close returns its original receipt, selection/T and
  validity coordinates, never a refreshed model. A new request cannot reuse the
  old historical declaration to reopen the closed source.

No claim is made that a fee-only boundary implements the other69/18P source,
temporal, working-state, common-ledger, final-clock, durability or dispatch
requirements. Their missing support stays explicit and must not be certified by
this model record.

## Unchanged exact API/compatibility summary

FeeRates/RiskInputs/GatePolicy wire fields stay unchanged. Append only existing
`PaperFeeSelection|None` plus original effective-T optional pair to the tail of
EvaluationPolicy. The actual replay `_Policy` gains one optional
`paper_fee_model: JsonObject|None`, default None and excluded when None. Its
three members are `basis=LOCAL_CONFIG_EFFECT`, finite existing selection record,
and original `effective_at_utc_ns`. No new DTO class or positive bool/token.

Legacy age-based branch with model absent is unchanged; None maximum stays
closed. Model branch's source/time/rate/table/book semantics and proposed
max-age-None/no-mixing restriction are as v1 and need root disposition.
Conditional policy-hash key and new-field-only omission preserve all old policy,
FeeRates/input and v1/v2 context graphs/hashes when model is absent. Full actual
activation remains native private; its public serialization is not invented.

## Actual scope and fixture debt

Proposed existing production paths remain: L0 paper_config finite existing-record
codec, risk_evaluate, risk_verify, risk_replay; application paper_config and
memory_store. Review actual native virtual_account composition guards before
claiming any necessary narrow edit there. Do not modify the separate preview
engine provider contract. No source/test edit is authorized by this document.

Native positive fixture inventory is being independently reviewed in parallel.
Current native StageA reservation-coverage setup, for example, commits existing
legacy `_unit` contexts into a genuinely owned native world. Such helpers must
use the ACTUAL factory configuration selection/T and source-produced rates once
this boundary lands. Updating them must preserve the original reservation/root
assertions; it cannot donate a fake model, bypass the new guard, suppress the
check or relax old legacy wire/hash compatibility.

Required meaningful negatives include native omission of BOTH pair members with
fresh legacy rates; CLOSED/UNAVAILABLE/generic-genesis native-positive cases;
present model on generic world; cross-book/foreign owner/equal public activation;
entry and widening protection; actual close/same-stamp/ABA source winners; exact
duplicate after close; authentic minimal reductions and rejected audit records.
No tests, imports, product execution or tracked edits were made for this v2.
