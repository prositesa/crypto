# Original P12 publication read: proposal for owner review

This is a cache-only DTO/API offer against the released original carrier
`3b91fb3113940db9968ff01277e4675fe6a177f6`. No source, schema, writer, runtime,
workflow, sealed packet or native acceptance is changed. P12 must review this
contract before its future isolated source implementation. Root owns forwarding
and cross-chat composition; the offer itself grants no source ownership.

## L0 surface

The exact unapplied model text is `lab_read.dto.py.txt`. Public names are
`LabPublicationRead`, `LabPublicationRecord`, and `LabPublicationV1`.
Imports are only typing/Pydantic, original `MAX_FRAME_BYTES`, and native
`RiskBook`. There is no LabModel, JobSpec, RunEntry, TrialDelivery, LabRecord,
FinancialRecord, Store, AuditHead, parser of financial JSON, arithmetic engine,
or reserialized original class in L0. Local aliases express primitive transport
bounds; they are not replacement original record schemas.

The query contains batch/trial and flat cut sequence/hash only. Its cut is
untrusted DATA until the native owner verifies the original Core prefix. Source
allocations and immutable deadline are trusted native call arguments, not
browser-supplied authority or fields on this query. The response has no
readiness/completeness/eligibility flag. Nullable fields have no default: null
is an explicit source fact, not a missing field silently replaced by a value.

The160-character reference bound is the actual original lab_vocab.Ref bound.
Integer coordinates follow SQLite/original signed-i64 nonnegative domains.
Text's MAX_FRAME_BYTES character bound only refuses an individual field which
cannot fit the original frame. It is not a UTF8/source-byte allocation and is
not proof that an entire response fits. The original native Core encoder must
apply the actual unchanged262144-byte final payload bound after all JSON string
escaping and wrapper/query overhead. No second wire grammar or new verb/route
is proposed here.

## Original source facts

`LabRepository.ingest` stores exact canonical `entry_json`, `result_json`, and
`record_json`. At681-683 it deliberately stores outcome_json=NULL for completed
TrialDelivery. Failed/aborted outcomes store their actual canonical envelope.
The raw response must preserve this null. It must not serialize a reconstructed
TrialDelivery into a new outcome_json value.

No raw RunSeal object/JSON is persisted. The original RunEntry stores its
seal_sha256; completed origin decoding rebuilds/verifies the seal from the
original persisted records using original RunSeal.build. Expose only that
stored seal hash and the exact raw record_json texts. Do not invent seal_json
or call a newly serialized seal an original stored document.

Book is the actual decoded `origin.entry.job.context.book`, which is required
by original ResultContext. It is never a fallback to AuditContext's BACKTEST.
Context/provenance remains complete in exact entry_json. The optional
registration provenance fields come directly from original
RegisteredBatch.source.kind/ref/document_json/sha256. Source absent means all
four are null; source present is validated by the original RegisteredBatch /
RegistrationSource decoder. Do not rebuild context_json or clone that schema.
No current population, metrics, financial result, report, eligibility, seal,
deadline or source version is recalculated for display. Original RunSeal.build
remains the existing integrity check, not an export reconstruction engine.

## Proposed native API

```python
def read_publication(
    self,
    batch_id: str,
    trial_ref: str,
    *,
    through_audit: AuditHead,
    max_source_bytes: int,
    max_records: int,
    deadline_ns: int,
) -> LabPublicationV1 | None: ...

def read_publication_pending(
    self,
    writer: WriterConnection,
    batch_id: str,
    trial_ref: str,
    *,
    through_audit: AuditHead,
    max_source_bytes: int,
    max_records: int,
    deadline_ns: int,
) -> LabPublicationV1 | None: ...
```

The public native port takes the original L1 AuditHead. A later original Core
adapter maps validated flat query coordinates to `AuditHead('core.db',seq,hash)`
and still verifies them; constructing this object does not grant a prefix.

`read_publication` schedules one existing original owner.call read operation,
with an actual remaining caller wait bound through its existing wait_timeout_ms
argument. The deadline is checked before queue/start, in every budget/decoder
checkpoint and before reply. Integer conversion of remaining wait units does
not renew the original monotonic deadline. No second reader, Store, worker,
transaction, lock over I/O, busy retry or new source exists.

The private common body takes the actual owned writer and one combined check:
original repository budget, physical writer.check_read_budget and the original
owner.clock monotonic deadline. Use the existing writer.read_budget when no
lease is active. Retain an existing caller's physical lease rather than nesting
or replacing it; the original caller must pass the same immutable request
deadline (or an earlier allocation deadline). The pending port checks
owner.audit_connection_is_owned(writer), borrows the same body, and never
re-enters owner.call. This SELECT-only read needs no new FULL transaction.
An existing caller FULL transaction/lease remains intact. Original WriterThread
_work's existing FULL synchronous-mode protection is preserved; it is distinct
from demanding transaction_active merely to read a publication.

P12 can retain the current origin_for_pending FULL requirement for its original
write/gate use. It must not copy that unrelated requirement onto this read-only
pending port. Read outside FULL uses the existing owner read job and physical
read budget, not a manufactured write or an opened transaction.

Return None only when no LAB_INGESTED row is visible for this batch at the
verified cut, matching original ingest_at_cut visibility semantics. Once
visible, malformed/ambiguous/mismatched origin, insufficient source allocation,
expired deadline or invalid audit prefix raises the original specific error;
none becomes an empty/complete publication.

## Required ordering and byte accounting

1. Validate primitive request/native allocation values. Validate original
   AuditHead with _validate_ingest_cut and _require_ingest_cut under the same
   owner/read lease. Original audit verification/cancellation remains intact.
2. First use the indexed lab_ingest batch identity to select only original
   ingest/audit coordinates with `ing.audit_seq <= through_audit.sequence`.
   No batch/result/outcome/record text or decoder runs for a future ingest.
   Validate original action LAB_INGESTED, input_ref=batch_id, core.db and audit
   payload identity/digest as original ingest_at_cut does.
3. For visible source only, query byte lengths using CAST(text AS BLOB).
   Charge one cumulative allocation initialized from the independent caller
   max_source_bytes, covering materialized batch, selected audit payload,
   entry, nullable outcome, result and original record bodies. Batch JSON is
   charged although used only for original validation/job/provenance, not
   returned. Nullable outcomes contribute zero bytes; use COALESCE in sums.
4. Every text SELECT uses CASE with the current remaining allocation BEFORE
   Python materialization. Recheck returned byte length against preflight
   metadata using original _origin_text. len(data) confirms a declared length;
   it never creates or enlarges max_source_bytes.
5. Use original RegisteredBatch/RunEntry/FailedTrial/parse_record/RunSeal
   decoding and original job/trial/seal matching. Read record lengths/counts
   with the existing increasing sequence cursor, finite page limit and
   check_budget before SQL/each row. Debit across pages and materializations,
   preserving the independent max_records allocation and advancing the cursor.
6. Retain raw SQL strings before original decoding. Do not generate export
   strings by model_dump/canonical_bytes of the decoded originals. Convert the
   stored UTF8 bytes back to their exact original text without normalization.
7. The original Core owner separately admits the actual encoded final reply,
   including escaping of raw JSON strings. Source-budget success does not mean
   frame success. If the publication cannot fit, refuse it explicitly rather
   than truncate, slim a result, drop records, compress unknown facts or widen
   the frame. A metadata-only future API would need its own explicit scope.

## Minimal factoring requested from P12

Keep one original origin decoding body. Add an optional internal raw capture
alongside _origin_read: original batch/entry/outcome text and each original
(sequence,record_json) before parse_record. _origin_row may retain raw entry
alongside its already decoded RunEntry; _origin_records may optionally collect
the same raw text it is already checking/decoding. Existing origin_for and
origin_for_pending return their existing native LabTrialOrigin unchanged.
Do not call origin_for from an owned operation, duplicate financial decoding,
or use outcome.canonical_bytes to recreate a missing stored envelope.

Similarly factor ingest_at_cut's existing operation into a private same-handle
body so the new publication read can reuse action/payload/receipt checks without
nested owner.call. The released optional bounded ingest_at_cut argument can
perform metadata-first length/CASE checks and retain original result_json while
still invoking original IngestResult.from_bytes for validation. Existing API
callers/receipt types and ingest/write behavior remain unchanged. The new read
always passes the independently admitted source allocation; optional legacy
compatibility must not silently omit its limit.

This is a proposal for the original owner, not an assertion that those factoring
hunks already exist at3b91. Only `store/repos/lab.py`, NEW `trader_domain/lab_read.py`
and their direct tests are in this proposed future implementation scope. No
Store schema, migrations, producer, financial model, CoreServer, HTTP or frontend
change is included. P12's released original dependency closure must be supplied
by content/ordinary history; copying lab.py alone into root would not work.
