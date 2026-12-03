import { flag, integer, list, nullable, object, oneOf, PayloadRefused, text, MAX_FRAME_BYTES } from "./json";
import type { Json } from "./json";

export const LIBRARY_RESOURCES = ["cards", "methods"] as const;
export const LIBRARY_VERDICTS = ["ADOPT", "ALREADY PLANNED", "STRATEGY-LAB CANDIDATE", "REJECT", "KNOWLEDGE ONLY"] as const;
export type LibraryResource = typeof LIBRARY_RESOURCES[number];
export type LibraryVerdict = typeof LIBRARY_VERDICTS[number];
export interface LibraryFilters {
  readonly id: string | null; readonly q: string; readonly batch: bigint | null;
  readonly kind: string | null; readonly verdict: LibraryVerdict | null;
  readonly evidence_quality: string | null; readonly document: string | null;
  readonly family: string | null; readonly subfamily: string | null;
}
export interface LibraryCursor {
  readonly version: string; readonly resource: LibraryResource;
  readonly filters: LibraryFilters; readonly after_id: string;
}
export interface LibraryContinuation { readonly cursor: LibraryCursor; readonly token: string }
export interface LibraryQuery {
  readonly resource: LibraryResource; readonly version: string | null;
  readonly filters: LibraryFilters; readonly cursor: LibraryCursor | null; readonly limit: number;
}
interface RuntimeCitations { readonly status: "MISSING"; readonly discussion_ids: null; readonly trial_ids: null }
interface CanonLinks {
  readonly batch: bigint; readonly title: string; readonly batch_verdict: LibraryVerdict;
  readonly home: string | null; readonly also_cited_in: readonly string[];
  readonly moved_by: readonly { readonly from: string; readonly to: string; readonly reason: string }[];
  readonly not_rule_reason: string | null;
}
export interface LibraryCard {
  readonly rowType: "card"; readonly id: string; readonly batch: bigint;
  readonly source: { readonly document: string; readonly pages: string };
  readonly kind: string; readonly title: string; readonly summary_en: string; readonly use: string;
  readonly verdict: LibraryVerdict; readonly evidence_quality: string; readonly warnings: readonly string[];
  readonly test_rule: string | null; readonly canon: CanonLinks;
  readonly canon_details_json: string; readonly details_json: string; readonly runtime_citations: RuntimeCitations;
}
export interface LibraryMethodSource {
  readonly batch: bigint; readonly id: string; readonly batch_verdict: string; readonly pages: string;
  readonly evidence: string | null; readonly role: string; readonly card: boolean; readonly primary_home: boolean;
  readonly item: boolean | null; readonly note: string | null;
}
export interface LibraryMethod {
  readonly rowType: "method"; readonly canonical_id: string; readonly name: string;
  readonly family: string; readonly subfamily: string; readonly kind: string; readonly side: string;
  readonly brain_card: string; readonly sources: readonly LibraryMethodSource[];
  readonly verdict: LibraryVerdict; readonly verdict_reason: string;
  readonly evidence_quality: { readonly grade: string; readonly note: string };
  readonly details_json: string; readonly runtime_citations: RuntimeCitations;
}
export interface LibraryPage {
  readonly kind: "page"; readonly request: LibraryQuery; readonly version: string;
  readonly resource: LibraryResource; readonly filters: LibraryFilters; readonly content_language: "en";
  readonly total: bigint; readonly rows: readonly (LibraryCard | LibraryMethod)[];
  readonly next: LibraryContinuation | null;
}
export interface LibraryRefused { readonly kind: "refused"; readonly code: "BAD_REQUEST" | "CURSOR_CHANGED" | "LIMIT" | "UNAVAILABLE" }
export class LibraryRequestLimitError extends Error { constructor() { super("LIBRARY_REQUEST_LIMIT"); } }
const FILTER_KEYS = ["id", "q", "batch", "kind", "verdict", "evidence_quality", "document", "family", "subfamily"] as const;
const EMPTY_FILTERS: LibraryFilters = { id: null, q: "", batch: null, kind: null, verdict: null, evidence_quality: null, document: null, family: null, subfamily: null };
const fail = (): never => { throw new PayloadRefused(); };
const nativeText = (v: Json | undefined): string => { const s = text(v, MAX_FRAME_BYTES); return s.length ? s : fail(); };
const optionalText = (v: Json | undefined): string | null => nullable(v, value => text(value, MAX_FRAME_BYTES));
function sha(value: Json | undefined): string { const s = text(value); return s.length === 64 && /^[0-9a-f]+$/.test(s) ? s : fail(); }
function positive(value: Json | undefined): bigint { const n = integer(value); return n > 0n ? n : fail(); }
function filters(value: Json | undefined): LibraryFilters {
  const f = object(value, FILTER_KEYS);
  return Object.freeze({ id: optionalText(f.id), q: text(f.q, MAX_FRAME_BYTES), batch: nullable(f.batch, positive), kind: optionalText(f.kind), verdict: nullable(f.verdict, v => oneOf(v, LIBRARY_VERDICTS)), evidence_quality: optionalText(f.evidence_quality), document: optionalText(f.document), family: optionalText(f.family), subfamily: optionalText(f.subfamily) });
}
function filterWire(f: LibraryFilters): Json { return { id: f.id, q: f.q, batch: f.batch, kind: f.kind, verdict: f.verdict, evidence_quality: f.evidence_quality, document: f.document, family: f.family, subfamily: f.subfamily }; }
export function libraryFilters(fields: Partial<LibraryFilters> = {}): LibraryFilters {
  if (Object.keys(fields).some(k => !(FILTER_KEYS as readonly string[]).includes(k))) fail();
  return filters({ ...EMPTY_FILTERS, ...fields });
}
function cursor(value: Json | undefined): LibraryCursor {
  const c = object(value, ["version", "resource", "filters", "after_id"]);
  return Object.freeze({ version: sha(c.version), resource: oneOf(c.resource, LIBRARY_RESOURCES), filters: filters(c.filters), after_id: nativeText(c.after_id) });
}
function cursorWire(c: LibraryCursor): Json { return { version: c.version, resource: c.resource, filters: filterWire(c.filters), after_id: c.after_id }; }
/** Original canonical JSON for cursor DATA only: ASCII keys and exact integers. */
function canonical(value: Json): string {
  if (value === null) return "null";
  if (typeof value === "bigint") return value.toString();
  if (typeof value !== "object") return JSON.stringify(value).replace(/[\u007f-\uffff]/g, ch => "\\u" + ch.charCodeAt(0).toString(16).padStart(4, "0"));
  if (Array.isArray(value)) return "[" + value.map(canonical).join(",") + "]";
  return "{" + Object.keys(value).sort().map(k => canonical(k) + ":" + canonical(value[k]!)).join(",") + "}";
}
export function libraryCursorToken(c: LibraryCursor): string {
  return btoa(canonical(cursorWire(c))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
function sameFilters(a: LibraryFilters, b: LibraryFilters): boolean { return canonical(filterWire(a)) === canonical(filterWire(b)); }
export function libraryQuery(resource: LibraryResource = "cards", fields: LibraryFilters = libraryFilters(), limit = 64, version: string | null = null, after: LibraryCursor | null = null): LibraryQuery {
  const selected = oneOf(resource, LIBRARY_RESOURCES), f = libraryFilters(fields), c = after === null ? null : cursor(cursorWire(after));
  if (!Number.isSafeInteger(limit) || limit < 1 || limit > 128) fail();
  const v = version === null ? null : sha(version);
  if (selected === "cards" ? f.family !== null || f.subfamily !== null : f.batch !== null || f.document !== null) fail();
  if (c !== null && (c.resource !== selected || !sameFilters(c.filters, f) || (v !== null && v !== c.version))) fail();
  return Object.freeze({ resource: selected, version: v, filters: f, cursor: c, limit });
}
/** A static citation is selected in the actual captured publication. */
export function libraryReferenceQuery(page: LibraryPage, resource: LibraryResource, id: string, batch: bigint | null = null, limit = 64): LibraryQuery {
  return libraryQuery(resource, libraryFilters({ id: nativeText(id), batch }), limit, page.version);
}
/** Historical navigation remains in the publication that supplied the visible page. */
export function libraryHistoryQuery(page: LibraryPage, previous: LibraryQuery): LibraryQuery {
  const bound = libraryQuery(previous.resource, previous.filters, previous.limit, previous.version, previous.cursor);
  if (bound.resource !== page.resource || !sameFilters(bound.filters, page.filters) || (bound.version !== null && bound.version !== page.version)) fail();
  return libraryQuery(bound.resource, bound.filters, bound.limit, page.version, bound.cursor);
}
/** Only an explicit fresh-catalogue action drops the previous publication/cursor. */
export function libraryFreshQuery(query: LibraryQuery): LibraryQuery {
  const bound = libraryQuery(query.resource, query.filters, query.limit, query.version, query.cursor);
  return libraryQuery(bound.resource, bound.filters, bound.limit);
}
export function libraryPath(query: LibraryQuery): string {
  const q = libraryQuery(query.resource, query.filters, query.limit, query.version, query.cursor);
  const params = new URLSearchParams({ limit: String(q.limit) });
  if (q.version !== null) params.set("version", q.version);
  if (q.cursor !== null) params.set("cursor", libraryCursorToken(q.cursor));
  else for (const key of FILTER_KEYS) {
    const value = q.filters[key];
    if (value !== null && !(key === "q" && value === "")) params.set(key, String(value));
  }
  const path = `/api/v2/library/${q.resource}?${params}`;
  // Original server h11 incomplete-event cap remains 8192. The target alone
  // must fit it; actual headers may still cause the original server to refuse.
  if (new TextEncoder().encode(path).length >= 8192) throw new LibraryRequestLimitError();
  return path;
}
function citations(value: Json | undefined): RuntimeCitations {
  const c = object(value, ["status", "discussion_ids", "trial_ids"]);
  if (c.status !== "MISSING" || c.discussion_ids !== null || c.trial_ids !== null) fail();
  return { status: "MISSING", discussion_ids: null, trial_ids: null };
}
function canon(value: Json | undefined): CanonLinks {
  const c = object(value, ["batch", "title", "batch_verdict", "home", "also_cited_in", "moved_by", "not_rule_reason"]);
  const home = nullable(c.home, nativeText), reason = nullable(c.not_rule_reason, nativeText);
  if (home === null && reason === null) fail();
  return { batch: positive(c.batch), title: nativeText(c.title), batch_verdict: oneOf(c.batch_verdict, LIBRARY_VERDICTS), home, also_cited_in: list(c.also_cited_in, MAX_FRAME_BYTES).map(nativeText), moved_by: list(c.moved_by, MAX_FRAME_BYTES).map(v => { const m = object(v, ["from", "to", "reason"]); return { from: nativeText(m.from), to: nativeText(m.to), reason: nativeText(m.reason) }; }), not_rule_reason: reason };
}
function card(value: Json): LibraryCard {
  const r = object(value, ["id", "batch", "source", "kind", "title", "summary_en", "use", "verdict", "evidence_quality", "warnings", "test_rule", "canon", "canon_details_json", "runtime_citations", "details_json"]);
  const s = object(r.source, ["document", "pages"]), links = canon(r.canon);
  const result: LibraryCard = { rowType: "card", id: nativeText(r.id), batch: positive(r.batch), source: { document: nativeText(s.document), pages: nativeText(s.pages) }, kind: nativeText(r.kind), title: nativeText(r.title), summary_en: nativeText(r.summary_en), use: nativeText(r.use), verdict: oneOf(r.verdict, LIBRARY_VERDICTS), evidence_quality: nativeText(r.evidence_quality), warnings: list(r.warnings, MAX_FRAME_BYTES).map(v => text(v, MAX_FRAME_BYTES)), test_rule: optionalText(r.test_rule), canon: links, canon_details_json: text(r.canon_details_json, MAX_FRAME_BYTES), details_json: text(r.details_json, MAX_FRAME_BYTES), runtime_citations: citations(r.runtime_citations) };
  if (links.batch !== result.batch || links.title !== result.title || links.batch_verdict !== result.verdict) fail();
  return result;
}
function method(value: Json): LibraryMethod {
  const r = object(value, ["canonical_id", "name", "family", "subfamily", "kind", "side", "brain_card", "sources", "verdict", "verdict_reason", "evidence_quality", "runtime_citations", "details_json"]);
  const evidence = object(r.evidence_quality, ["grade", "note"]);
  return { rowType: "method", canonical_id: nativeText(r.canonical_id), name: nativeText(r.name), family: nativeText(r.family), subfamily: nativeText(r.subfamily), kind: nativeText(r.kind), side: nativeText(r.side), brain_card: nativeText(r.brain_card), sources: list(r.sources, MAX_FRAME_BYTES).map(v => {
    const s = object(v, ["batch", "id", "batch_verdict", "pages", "evidence", "role", "card", "primary_home", "item", "note"]);
    return { batch: positive(s.batch), id: nativeText(s.id), batch_verdict: nativeText(s.batch_verdict), pages: nativeText(s.pages), evidence: optionalText(s.evidence), role: text(s.role, MAX_FRAME_BYTES), card: flag(s.card), primary_home: flag(s.primary_home), item: nullable(s.item, flag), note: optionalText(s.note) };
  }), verdict: oneOf(r.verdict, LIBRARY_VERDICTS), verdict_reason: text(r.verdict_reason, MAX_FRAME_BYTES), evidence_quality: { grade: nativeText(evidence.grade), note: text(evidence.note, MAX_FRAME_BYTES) }, details_json: text(r.details_json, MAX_FRAME_BYTES), runtime_citations: citations(r.runtime_citations) };
}
export function libraryRowId(row: LibraryCard | LibraryMethod): string { return row.rowType === "card" ? row.id : row.canonical_id; }
function compareId(a: string, b: string): number {
  const left = [...a], right = [...b];
  for (let i = 0; i < Math.min(left.length, right.length); i++) { const delta = left[i]!.codePointAt(0)! - right[i]!.codePointAt(0)!; if (delta) return delta; }
  return left.length - right.length;
}
function matchesFilters(row: LibraryCard | LibraryMethod, f: LibraryFilters): boolean {
  const values = { id: libraryRowId(row), batch: row.rowType === "card" ? row.batch : null, kind: row.kind, verdict: row.verdict, evidence_quality: row.rowType === "card" ? row.evidence_quality : row.evidence_quality.grade, document: row.rowType === "card" ? row.source.document : null, family: row.rowType === "method" ? row.family : null, subfamily: row.rowType === "method" ? row.subfamily : null };
  return (Object.keys(values) as (keyof typeof values)[]).every(key => f[key] === null || f[key] === values[key]);
}
export function decodeLibrary(value: Json, query: LibraryQuery): LibraryPage | LibraryRefused {
  const request = libraryQuery(query.resource, query.filters, query.limit, query.version, query.cursor);
  const envelope = object(value, ["projection"], ["code", "version", "resource", "filters", "content_language", "total", "rows", "next_cursor"]);
  if (envelope.projection !== "private-library/v1") fail();
  if (Object.hasOwn(envelope, "code")) { object(envelope, ["projection", "code"]); return { kind: "refused", code: oneOf(envelope.code, ["BAD_REQUEST", "CURSOR_CHANGED", "LIMIT", "UNAVAILABLE"] as const) }; }
  object(envelope, ["projection", "version", "resource", "filters", "content_language", "total", "rows", "next_cursor"]);
  const version = sha(envelope.version), resource = oneOf(envelope.resource, LIBRARY_RESOURCES), f = filters(envelope.filters);
  if (resource !== request.resource || !sameFilters(f, request.filters) || envelope.content_language !== "en" || (request.version !== null && request.version !== version) || (request.cursor !== null && request.cursor.version !== version)) fail();
  const rows = list(envelope.rows, request.limit).map(v => resource === "cards" ? card(v) : method(v));
  let previous = request.cursor?.after_id ?? null;
  for (const row of rows) { const id = libraryRowId(row); if (!matchesFilters(row, f) || (previous !== null && compareId(previous, id) >= 0)) fail(); previous = id; }
  const total = integer(envelope.total), next = envelope.next_cursor === null ? null : cursor(envelope.next_cursor);
  if (total < BigInt(rows.length) || (request.cursor === null && next === null && total !== BigInt(rows.length))) fail();
  if (next !== null && (rows.length !== request.limit || total <= BigInt(rows.length) || next.version !== version || next.resource !== resource || !sameFilters(next.filters, f) || next.after_id !== previous)) fail();
  return { kind: "page", request, version, resource, filters: f, content_language: "en", total, rows, next: next === null ? null : { cursor: next, token: libraryCursorToken(next) } };
}
