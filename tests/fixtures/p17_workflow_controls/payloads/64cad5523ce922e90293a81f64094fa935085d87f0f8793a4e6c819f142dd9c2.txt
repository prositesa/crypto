/** Read-only framing of the native catalogue page; its nested source models stay native. */
import { count, flag, list, object, parseJson, PayloadRefused, MAX_FRAME_BYTES } from "./json";
import type { Json, ObjectValue } from "./json";

export interface PromotionQuery { readonly limit: number; readonly cursor: string | null }
export interface PromotionPage {
  readonly kind: "page"; readonly query: PromotionQuery; readonly requestId: string;
  readonly nativeText: string; readonly source: ObjectValue; readonly cut: ObjectValue;
  readonly items: readonly ObjectValue[]; readonly next: string | null;
}
/** Local retention only: native pagination is not capped by this history window. */
export interface PromotionHistory<T> { readonly snapshots: readonly T[]; readonly index: number; readonly omitted: bigint }
export function promotionHistoryAppend<T>(history: PromotionHistory<T>, snapshot: T): PromotionHistory<T> {
  const traversed = [...history.snapshots.slice(0, history.index + 1), snapshot];
  const evicted = Math.max(0, traversed.length - 64), snapshots = traversed.slice(evicted);
  return { snapshots, index: snapshots.length - 1, omitted: history.omitted + BigInt(evicted) };
}
export interface PromotionRefused { readonly kind: "refused"; readonly code: string; readonly detail: string }
export class PromotionRequestLimitError extends Error { constructor() { super("PROMOTION_REQUEST_LIMIT"); } }
const fail = (): never => { throw new PayloadRefused(); };
function record(value: Json | undefined): ObjectValue {
  return value !== null && typeof value === "object" && !Array.isArray(value) ? value : fail();
}
function nativeString(value: Json | undefined): string { return typeof value === "string" ? value : fail(); }
function requestId(value: Json | undefined): string {
  const result = nativeString(value);
  if (!/^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/.test(result)) fail();
  return result;
}
function compareKeys(a: string, b: string): number {
  const left = [...a], right = [...b];
  for (let i = 0; i < Math.min(left.length, right.length); i++) {
    const delta = left[i]!.codePointAt(0)! - right[i]!.codePointAt(0)!;
    if (delta) return delta;
  }
  return left.length - right.length;
}
/** Original canonical_json: code-point key order, ASCII strings and integer text. */
function canonical(value: Json): string {
  if (typeof value === "bigint") return value.toString();
  if (typeof value === "number") { if (!Number.isSafeInteger(value) || Object.is(value, -0)) fail(); return value.toString(); }
  if (value === null || typeof value === "boolean") return JSON.stringify(value);
  if (typeof value === "string") return JSON.stringify(value).replace(/[\u007f-\uffff]/g, part => "\\u" + part.charCodeAt(0).toString(16).padStart(4, "0"));
  if (Array.isArray(value)) return "[" + value.map(canonical).join(",") + "]";
  return "{" + Object.keys(value).sort(compareKeys).map(key => canonical(key) + ":" + canonical(value[key]!)).join(",") + "}";
}
function encoded(source: string): string { return btoa(source).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""); }
function document(token: string): { text: string; value: Json } {
  if (typeof token !== "string" || token.length === 0 || token.length > MAX_FRAME_BYTES || !/^[A-Za-z0-9_-]+$/.test(token)) fail();
  let binary: string, source: string;
  try {
    binary = atob(token.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat(-token.length & 3));
    if (binary.length > MAX_FRAME_BYTES || encoded(binary) !== token) return fail();
    source = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(Uint8Array.from(binary, part => part.charCodeAt(0)));
  } catch { return fail(); }
  const value = parseJson(source, "promotion-native");
  if (canonical(value) !== source) fail();
  return { text: source, value };
}
function cursorDocument(token: string): ObjectValue {
  const value = object(document(token).value, ["cut", "after"]);
  record(value.cut);
  if (value.after !== null) record(value.after);
  return value;
}
export function promotionCursorToken(cut: ObjectValue, after: ObjectValue | null): string {
  const token = encoded(canonical({ cut: record(cut), after: after === null ? null : record(after) }));
  cursorDocument(token);
  return token;
}
export function promotionQuery(limit = 8, cursor: string | null = null): PromotionQuery {
  if (!Number.isSafeInteger(limit) || limit < 1 || limit > 64) fail();
  if (cursor !== null) cursorDocument(cursor);
  return Object.freeze({ limit, cursor });
}
export function promotionPath(query: PromotionQuery): string {
  const selected = promotionQuery(query.limit, query.cursor), params = new URLSearchParams({ limit: selected.limit.toString() });
  if (selected.cursor !== null) params.set("cursor", selected.cursor);
  const path = "/api/v2/promotion/catalogue?" + params;
  // The original h11 request target bound is unchanged; the body has its own frame bound.
  if (new TextEncoder().encode(path).length >= 8192) throw new PromotionRequestLimitError();
  return path;
}
/** Refresh the same historical first/continuation page; only an explicit beginning drops the cut. */
export function promotionPinnedQuery(page: PromotionPage, limit = page.query.limit): PromotionQuery {
  const after = page.query.cursor === null ? null : cursorDocument(page.query.cursor).after;
  return promotionQuery(limit, promotionCursorToken(page.cut, after === null ? null : record(after)));
}
/** Exact canonical item text is displayed as escaped source, without financial reserialization. */
export function promotionSourceText(value: Json): string { return canonical(value); }
export function decodePromotion(value: Json, expected: PromotionQuery): PromotionPage | PromotionRefused {
  const query = promotionQuery(expected.limit, expected.cursor), envelope = record(value);
  if (new TextEncoder().encode(canonical(value)).length > MAX_FRAME_BYTES || count(envelope.v, 2) !== 2) fail();
  if (envelope.verb === "refused") {
    object(envelope, ["v", "request_id", "verb", "request_verb", "code", "detail"]);
    const codes: Readonly<Record<string, string>> = { SOURCE_UNAVAILABLE: "UNAVAILABLE", CURSOR_CHANGED: "UNAVAILABLE", LIMIT: "LIMIT", PEER_REFUSED: "PEER_REFUSED", BAD_REQUEST: "BAD_REQUEST" };
    const code = nativeString(envelope.code), detail = nativeString(envelope.detail);
    if (envelope.request_verb !== "promotion.catalogue" || !Object.hasOwn(codes, detail) || codes[detail] !== code) fail();
    if (envelope.request_id !== null) requestId(envelope.request_id);
    return { kind: "refused", code, detail };
  }
  object(envelope, ["v", "request_id", "verb", "query", "page_base64url"]);
  if (envelope.verb !== "promotion.catalogue") fail();
  const returned = object(envelope.query, ["limit", "cursor"]);
  if (count(returned.limit, 64) !== query.limit || returned.cursor !== query.cursor) fail();
  const native = document(nativeString(envelope.page_base64url));
  const source = object(native.value, ["cut", "items", "next_after", "has_more"]), cut = record(source.cut);
  const items = list(source.items, query.limit).map(record), hasMore = flag(source.has_more);
  const after = source.next_after === null ? null : record(source.next_after);
  const requested = query.cursor === null ? null : cursorDocument(query.cursor);
  if (requested !== null && canonical(requested.cut!) !== canonical(cut)) fail();
  if (hasMore && (items.length === 0 || after === null || (requested !== null && canonical(requested.after!) === canonical(after)))) fail();
  const next = hasMore && after !== null ? promotionCursorToken(cut, after) : null;
  return { kind: "page", query, requestId: requestId(envelope.request_id), nativeText: native.text, source, cut, items, next };
}
