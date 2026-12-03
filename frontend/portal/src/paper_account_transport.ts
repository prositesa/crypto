/** PAPER READ envelope only. The selected public frame remains the original producer shape. */
import { count, equal, list, matching, object, parseJson, PayloadRefused, text, MAX_FRAME_BYTES } from "./json";
import type { Json } from "./json";
import { decodePaperAccountPayload } from "./paper_account";
import type { PaperAccountFrame, PaperAccountReadCut } from "./paper_account";

export const PAPER_SEGMENTS = { USD_M: "BINANCE", COIN_M: "BINANCE", BYBIT_LINEAR: "BYBIT", OKX_SWAP: "OKX", KRAKEN_PF: "KRAKEN" } as const;
export interface PaperScope { readonly book: "PAPER"; readonly venue_id: string; readonly segment: keyof typeof PAPER_SEGMENTS }
export interface PaperPageQuery { readonly kind: "PAGE"; readonly scope: PaperScope; readonly after_sequence: bigint; readonly limit: number; readonly expected_cut_sha256: string | null }
export interface PaperScopesQuery { readonly kind: "SCOPES" }
export type PaperReadQuery = PaperPageQuery | PaperScopesQuery;
export interface PaperScopesPage { readonly kind: "scopes"; readonly scopes: readonly PaperScope[] }
export interface PaperReadPage { readonly kind: "page"; readonly frame: PaperAccountFrame; readonly cutSha256: string }
export interface PaperReadRefused { readonly kind: "refused"; readonly code: "BAD_REQUEST" | "CURSOR_CHANGED" | "LIMIT" | "SOURCE_UNAVAILABLE" | "PEER_REFUSED" }
const fail = (): never => { throw new PayloadRefused(); };
const SHA = /^[0-9a-f]{64}$/;
function sql63(value: bigint): bigint { return typeof value === "bigint" && value >= 0n && value <= 9_223_372_036_854_775_807n ? value : fail(); }
function compareKeys(a: string, b: string): number {
  const left = [...a], right = [...b];
  for (let i = 0; i < Math.min(left.length, right.length); i++) {
    const delta = left[i]!.codePointAt(0)! - right[i]!.codePointAt(0)!;
    if (delta) return delta;
  }
  return left.length - right.length;
}
/** Same native canonical_json representation; this never rounds or computes financial amounts. */
function canonical(value: Json): string {
  if (typeof value === "bigint") return value.toString();
  if (typeof value === "number") { if (!Number.isSafeInteger(value) || Object.is(value, -0)) fail(); return value.toString(); }
  if (value === null || typeof value === "boolean") return JSON.stringify(value);
  if (typeof value === "string") return JSON.stringify(value).replace(/[\u007f-\uffff]/g, part => "\\u" + part.charCodeAt(0).toString(16).padStart(4, "0"));
  if (Array.isArray(value)) return "[" + value.map(canonical).join(",") + "]";
  return "{" + Object.keys(value).sort(compareKeys).map(key => canonical(key) + ":" + canonical(value[key]!)).join(",") + "}";
}
async function digest(bytes: Uint8Array<ArrayBuffer>): Promise<string> {
  return [...new Uint8Array(await crypto.subtle.digest("SHA-256", bytes))].map(value => value.toString(16).padStart(2, "0")).join("");
}
async function documentHash(value: Json): Promise<string> { return digest(new TextEncoder().encode(canonical(value))); }
export function paperScope(value: Json): PaperScope {
  const row = object(value, ["book", "venue_id", "segment"]);
  equal(row.book, "PAPER");
  if (typeof row.segment !== "string" || !Object.hasOwn(PAPER_SEGMENTS, row.segment)) return fail();
  const segment = row.segment as keyof typeof PAPER_SEGMENTS;
  equal(row.venue_id, PAPER_SEGMENTS[segment]);
  return { book: "PAPER", venue_id: PAPER_SEGMENTS[segment], segment };
}
export function paperPageQuery(scope: PaperScope, after: bigint, limit: number, cutSha256: string | null): PaperPageQuery {
  const native = paperScope(scope as unknown as Json);
  sql63(after);
  if (!Number.isSafeInteger(limit) || limit < 1 || limit > 64) return fail();
  if (cutSha256 !== null) matching(cutSha256, SHA);
  return { kind: "PAGE", scope: native, after_sequence: after, limit, expected_cut_sha256: cutSha256 };
}
function checkedQuery(query: PaperReadQuery): PaperReadQuery {
  if (query.kind === "SCOPES") { object(query as unknown as Json, ["kind"]); return { kind: "SCOPES" }; }
  object(query as unknown as Json, ["kind", "scope", "after_sequence", "limit", "expected_cut_sha256"]);
  return paperPageQuery(query.scope, query.after_sequence, query.limit, query.expected_cut_sha256);
}
export function paperAccountPath(query: PaperReadQuery): string {
  const native = checkedQuery(query);
  if (native.kind === "SCOPES") return "/api/v2/paper/accounts/scopes";
  const params = new URLSearchParams({ venue_id: native.scope.venue_id, segment: native.scope.segment, after_sequence: native.after_sequence.toString(), limit: native.limit.toString() });
  if (native.expected_cut_sha256 !== null) params.set("expected_cut_sha256", native.expected_cut_sha256);
  return `/api/v2/paper/accounts/snapshot?${params}`;
}
/** EXACT original PaperAccountReadCut.source_identity(): ACK/as-of metadata is excluded. */
export async function paperCutSha256(cut: PaperAccountReadCut): Promise<string> {
  return documentHash([cut.venue_id, cut.segment, cut.source_sequence, cut.financial_revision, cut.financial_sha256, cut.scope_head as unknown as Json, cut.financial_source as unknown as Json, cut.coverage_complete]);
}
function bodyDocument(value: Json | undefined): { bytes: Uint8Array<ArrayBuffer>; value: Json } {
  const token = text(value, MAX_FRAME_BYTES);
  if (!/^[A-Za-z0-9_-]+$/.test(token)) return fail();
  let binary: string;
  try { binary = atob(token.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat(-token.length & 3)); }
  catch { return fail(); }
  if (btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "") !== token) return fail();
  const bytes = Uint8Array.from(binary, part => part.charCodeAt(0));
  let source: string;
  try { source = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes); }
  catch { return fail(); }
  const decoded = parseJson(source, "paper-native");
  if (canonical(decoded) !== source) return fail();
  return { bytes, value: decoded };
}
export async function decodePaperAccount(value: Json, requested: PaperReadQuery): Promise<PaperScopesPage | PaperReadPage | PaperReadRefused> {
  const query = checkedQuery(requested);
  const row = object(value, ["v", "request_id", "verb", "book", "query_sha256"], ["query", "cut_sha256", "body_base64url", "body_sha256", "code"]);
  equal(count(row.v, 2), 2); equal(row.book, "PAPER");
  matching(row.request_id, /^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/);
  const expectedQuerySha = await documentHash({ v: 2, verb: "account.snapshot", book: "PAPER", query: query as unknown as Json });
  equal(row.query_sha256, expectedQuerySha);
  if (new TextEncoder().encode(canonical(value)).byteLength > MAX_FRAME_BYTES) return fail();
  if (row.verb === "refused") {
    object(value, ["v", "request_id", "verb", "book", "query_sha256", "code"]);
    if (row.code !== "BAD_REQUEST" && row.code !== "CURSOR_CHANGED" && row.code !== "LIMIT" && row.code !== "SOURCE_UNAVAILABLE" && row.code !== "PEER_REFUSED") return fail();
    return { kind: "refused", code: row.code };
  }
  object(value, ["v", "request_id", "verb", "book", "query", "query_sha256", "cut_sha256", "body_base64url", "body_sha256"]);
  equal(row.verb, "account.snapshot");
  if (canonical(row.query!) !== canonical(query as unknown as Json)) return fail();
  const body = bodyDocument(row.body_base64url);
  equal(matching(row.body_sha256, SHA), await digest(body.bytes));
  if (query.kind === "SCOPES") {
    equal(row.cut_sha256, null);
    const native = object(body.value, ["schema", "book", "scopes"]);
    equal(native.schema, "paper.account.scopes.v1"); equal(native.book, "PAPER");
    const scopes = list(native.scopes, 5).map(paperScope);
    if (new Set(scopes.map(scope => `${scope.venue_id}:${scope.segment}`)).size !== scopes.length) return fail();
    return { kind: "scopes", scopes };
  }
  const cutSha256 = matching(row.cut_sha256, SHA);
  if (query.expected_cut_sha256 !== null) equal(cutSha256, query.expected_cut_sha256);
  const frame = decodePaperAccountPayload(body.value);
  equal(frame.cut.venue_id, query.scope.venue_id); equal(frame.cut.segment, query.scope.segment);
  equal(frame.after_sequence, query.after_sequence);
  equal(cutSha256, await paperCutSha256(frame.cut));
  return { kind: "page", frame, cutSha256 };
}
