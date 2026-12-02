import { count, equal, flag, integer, list, matching, nullable, object, oneOf, PayloadRefused, text } from "./json";
import type { Json } from "./json";
import { displayAgeMs } from "./freshness";
import type { ReadTiming } from "./freshness";

export const ACCOUNT_VENUES = ["BINANCE", "BYBIT", "OKX", "KRAKEN"] as const;
export const ACCOUNT_KINDS = ["balances", "income", "fills", "orders"] as const;
export type AccountVenue = typeof ACCOUNT_VENUES[number];
export type AccountKind = typeof ACCOUNT_KINDS[number];
export type AccountVerb = `account.${AccountKind}`;
export interface AccountQuery {
  readonly kind: AccountKind;
  readonly venue: AccountVenue | null;
  readonly fromMs: bigint | null;
  readonly toMs: bigint | null;
  readonly limit: number;
}
export interface AccountCut { readonly sequence: bigint; readonly rowHash: string }
export interface AccountCursor {
  readonly cut: AccountCut; readonly queryHash: string;
  readonly afterSequence: bigint; readonly afterKey: readonly string[];
}
export interface AccountContinuation { readonly token: string; readonly cursor: AccountCursor }
export type AccountCell = string | bigint | boolean | null;
export interface AccountRow {
  readonly kind: "balance" | "income" | "fill" | "order";
  readonly venue: AccountVenue;
  readonly segment: string;
  readonly observedUtcNs: bigint;
  readonly fields: Readonly<Record<string, AccountCell>>;
  readonly identity: string;
}
export interface AccountPage {
  readonly kind: "page";
  readonly query: AccountQuery;
  readonly requestId: string;
  readonly asOfUtcNs: bigint;
  readonly cut: AccountCut;
  readonly rows: readonly AccountRow[];
  readonly missingVenues: readonly AccountVenue[];
  readonly next: AccountContinuation | null;
}
export interface AccountRefused {
  readonly kind: "refused";
  readonly code: string;
  readonly detail: "PEER_REFUSED" | "SOURCE_UNAVAILABLE" | "CURSOR_CHANGED" | "BAD_REQUEST" | "LIMIT";
}
const SHA = /^[0-9a-f]{64}$/;
const REQUEST_ID = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/;
const SEGMENT_VENUE = { USD_M: "BINANCE", COIN_M: "BINANCE", BYBIT_LINEAR: "BYBIT", OKX_SWAP: "OKX", KRAKEN_PF: "KRAKEN" } as const;
const COMMON = ["row_kind", "book", "venue_id", "venue", "observed_utc_ns"] as const;
const FIELDS = {
  balance: ["snapshot_id", "margin_asset", "wallet_balance", "available_balance", "unrealized_pnl", "exchange_time_ms", "maker_fee", "taker_fee", "fee_tier"],
  income: ["income_id", "symbol", "transaction_id", "income_type", "asset", "amount", "event_time_ms"],
  fill: ["symbol", "trade_id", "order_id", "client_id", "side", "qty", "price", "commission", "commission_asset", "realized_pnl", "realized_pnl_asset", "event_time_ms", "ownership"],
  order: ["client_id", "intent_id", "symbol", "order_id", "algo_id", "kind", "side", "order_type", "tif", "qty", "price", "trigger", "reduce_only", "close_position", "state", "cum_qty", "average_price", "origin", "last_exchange_T"],
} as const;
const ROW_KIND = { balances: "balance", income: "income", fills: "fill", orders: "order" } as const;

function nativeText(value: Json | undefined): string {
  if (typeof value !== "string" || [...value].length === 0 || [...value].length > 512) throw new PayloadRefused();
  return value;
}
function amount(value: Json | undefined): string {
  const result = text(value, 1024);
  // Exactly contract_family.decimal_text: no exponent/trailing fraction zero/-0.
  if (!/^-?(?:0|[1-9][0-9]*)(?:\.[0-9]*[1-9])?$/.test(result) || result === "-0") throw new PayloadRefused();
  return result;
}
function cut(value: Json | undefined): AccountCut {
  const source = object(value, ["sequence", "row_hash"]);
  const result = { sequence: integer(source.sequence), rowHash: matching(source.row_hash, SHA) };
  if (result.sequence === 0n && result.rowHash !== "0".repeat(64)) throw new PayloadRefused();
  return result;
}
function cursor(value: Json | undefined): AccountCursor {
  const source = object(value, ["cut", "query_sha256", "after_audit_seq", "after_key"]);
  const result = { cut: cut(source.cut), queryHash: matching(source.query_sha256, SHA), afterSequence: integer(source.after_audit_seq), afterKey: list(source.after_key, 4).map(nativeText) };
  if (result.afterSequence === 0n || result.afterSequence > result.cut.sequence || result.afterKey.length === 0) throw new PayloadRefused();
  return result;
}
function sameCut(a: AccountCut, b: AccountCut): boolean { return a.sequence === b.sequence && a.rowHash === b.rowHash; }
function sameCursor(a: AccountCursor, b: AccountCursor): boolean {
  return sameCut(a.cut, b.cut) && a.queryHash === b.queryHash && a.afterSequence === b.afterSequence &&
    a.afterKey.length === b.afterKey.length && a.afterKey.every((key, index) => key === b.afterKey[index]);
}
function compareText(a: string, b: string): number {
  const left = [...a], right = [...b];
  for (let index = 0; index < Math.min(left.length, right.length); index += 1) {
    const difference = left[index]!.codePointAt(0)! - right[index]!.codePointAt(0)!;
    if (difference !== 0) return difference;
  }
  return left.length - right.length;
}
function before(a: AccountCursor, b: AccountCursor): boolean {
  if (a.afterSequence !== b.afterSequence) return a.afterSequence < b.afterSequence;
  for (let index = 0; index < Math.min(a.afterKey.length, b.afterKey.length); index += 1) {
    const difference = compareText(a.afterKey[index]!, b.afterKey[index]!);
    if (difference !== 0) return difference < 0;
  }
  return a.afterKey.length < b.afterKey.length;
}
export function accountQuery(kind: AccountKind, venue: AccountVenue | null, fromMs: bigint | null = null, toMs: bigint | null = null, limit = 64): AccountQuery {
  oneOf(kind, ACCOUNT_KINDS);
  if (venue !== null) oneOf(venue, ACCOUNT_VENUES);
  if (!Number.isSafeInteger(limit) || limit < 1 || limit > 64) throw new PayloadRefused();
  if (fromMs !== null) integer(fromMs);
  if (toMs !== null) integer(toMs);
  if (kind === "income" || kind === "fills") {
    if (fromMs === null || toMs === null || fromMs >= toMs) throw new PayloadRefused();
  } else if (fromMs !== null || toMs !== null) throw new PayloadRefused();
  return { kind, venue, fromMs, toMs, limit };
}
/** Same native canonical query; this hashes scope, never manufactures a cursor token. */
export async function accountQueryHash(query: AccountQuery): Promise<string> {
  const q = accountQuery(query.kind, query.venue, query.fromMs, query.toMs, query.limit);
  const source = `{"book":"LIVE","from_ms":${q.fromMs?.toString() ?? "null"},"limit":${q.limit},"to_ms":${q.toMs?.toString() ?? "null"},"v":2,"venue_id":${JSON.stringify(q.venue)},"verb":"account.${q.kind}"}`;
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(source));
  return [...new Uint8Array(hash)].map(byte => byte.toString(16).padStart(2, "0")).join("");
}
function opaqueToken(value: Json | undefined): string {
  const token = text(value, 65_536);
  if (!/^[A-Za-z0-9_-]+$/.test(token)) throw new PayloadRefused();
  return token;
}
export function accountPath(query: AccountQuery, continuation: AccountContinuation | null = null): string {
  const q = accountQuery(query.kind, query.venue, query.fromMs, query.toMs, query.limit);
  const params = new URLSearchParams({ limit: q.limit.toString() });
  if (q.venue !== null) params.set("venue_id", q.venue);
  if (q.fromMs !== null) params.set("from_ms", q.fromMs.toString());
  if (q.toMs !== null) params.set("to_ms", q.toMs.toString());
  if (continuation !== null) params.set("cursor", opaqueToken(continuation.token));
  if (new TextEncoder().encode(params.toString()).length > 65_536) throw new PayloadRefused();
  return `/api/v2/account/${q.kind}?${params}`;
}
function row(value: Json, kind: AccountKind): AccountRow {
  const expected = ROW_KIND[kind];
  const source = object(value, [...COMMON, ...FIELDS[expected]]);
  equal(source.row_kind, expected); equal(source.book, "LIVE");
  const venue = oneOf(source.venue_id, ACCOUNT_VENUES);
  const segment = oneOf(source.venue, ["USD_M", "COIN_M", "BYBIT_LINEAR", "OKX_SWAP", "KRAKEN_PF"] as const);
  if (SEGMENT_VENUE[segment] !== venue) throw new PayloadRefused();
  const fields: Record<string, AccountCell> = Object.create(null);
  const read = (name: string, decode: (value: Json | undefined) => AccountCell, optional = false) => {
    fields[name] = optional ? nullable(source[name], decode) : decode(source[name]);
  };
  if (expected === "balance") {
    for (const name of ["snapshot_id", "margin_asset"]) read(name, nativeText);
    read("wallet_balance", amount);
    for (const name of ["available_balance", "unrealized_pnl", "maker_fee", "taker_fee"]) read(name, amount, true);
    for (const name of ["exchange_time_ms", "fee_tier"]) read(name, integer, true);
  } else if (expected === "income") {
    for (const name of ["income_id", "transaction_id", "income_type", "asset"]) read(name, nativeText);
    read("symbol", nativeText, true); read("amount", amount); read("event_time_ms", integer);
  } else if (expected === "fill") {
    for (const name of ["symbol", "trade_id", "order_id", "side", "ownership"]) read(name, nativeText);
    read("client_id", nativeText, true);
    for (const name of ["qty", "price"]) read(name, amount);
    for (const name of ["commission", "realized_pnl"]) read(name, amount, true);
    read("commission_asset", nativeText, true); equal(source.realized_pnl_asset, null);
    fields.realized_pnl_asset = null; read("event_time_ms", integer);
  } else {
    for (const name of ["client_id", "intent_id", "symbol", "kind", "state", "origin"]) read(name, nativeText);
    for (const name of ["order_id", "algo_id", "side", "order_type", "tif"]) read(name, nativeText, true);
    for (const name of ["qty", "price", "trigger", "average_price"]) read(name, amount, true);
    read("cum_qty", amount); read("reduce_only", flag); read("close_position", flag, true);
    read("last_exchange_T", integer, true);
  }
  const ids = expected === "balance" ? [fields.snapshot_id, fields.margin_asset] : expected === "income" ? [fields.income_id] : expected === "fill" ? [fields.symbol, fields.trade_id, fields.order_id] : [fields.client_id];
  return { kind: expected, venue, segment, observedUtcNs: integer(source.observed_utc_ns), fields, identity: JSON.stringify([expected, venue, segment, ...ids]) };
}
export async function decodeAccount(value: Json, expected: AccountQuery, continuation: AccountContinuation | null = null): Promise<AccountPage | AccountRefused> {
  const envelope = object(value, ["projection", "data", "next_cursor"]);
  equal(envelope.projection, "private-account/v2");
  const data = object(envelope.data, ["v", "request_id", "verb"], ["code", "detail", "query", "as_of_utc_ns", "cut", "rows", "missing_venues", "next_cursor"]);
  equal(data.v, 2);
  if (data.verb === "refused") {
    object(data, ["v", "request_id", "verb", "code", "detail"]);
    nullable(data.request_id, value => matching(value, REQUEST_ID)); equal(envelope.next_cursor, null);
    return { kind: "refused", code: oneOf(data.code, ["BAD_REQUEST", "PEER_REFUSED", "UNAVAILABLE", "LIMIT", "EDIT_ON_SAFE_BOX_PAGE", "CONDITION_HOLDS", "AUDIT_FAILED", "REFUSED", "RATE_CAPPED"] as const), detail: oneOf(data.detail, ["PEER_REFUSED", "SOURCE_UNAVAILABLE", "CURSOR_CHANGED", "BAD_REQUEST", "LIMIT"] as const) };
  }
  object(data, ["v", "request_id", "verb", "query", "as_of_utc_ns", "cut", "rows", "missing_venues", "next_cursor"]);
  const q = accountQuery(expected.kind, expected.venue, expected.fromMs, expected.toMs, expected.limit);
  equal(data.verb, `account.${q.kind}`);
  const requestId = matching(data.request_id, REQUEST_ID);
  const query = object(data.query, ["v", "request_id", "verb", "book", "venue_id", "from_ms", "to_ms", "limit", "cursor"]);
  equal(query.v, 2); equal(query.book, "LIVE"); equal(query.request_id, requestId); equal(query.verb, `account.${q.kind}`);
  equal(query.venue_id, q.venue);
  if (nullable(query.from_ms, integer) !== q.fromMs || nullable(query.to_ms, integer) !== q.toMs || count(query.limit, 64) !== q.limit) throw new PayloadRefused();
  const queryHash = await accountQueryHash(q);
  const requestedCursor = nullable(query.cursor, cursor);
  if ((requestedCursor === null) !== (continuation === null) ||
      (requestedCursor !== null && continuation !== null && (!sameCursor(requestedCursor, continuation.cursor) || requestedCursor.queryHash !== queryHash))) throw new PayloadRefused();
  const sourceCut = cut(data.cut);
  if (requestedCursor !== null && !sameCut(sourceCut, requestedCursor.cut)) throw new PayloadRefused();
  const rows = list(data.rows, q.limit).map(value => row(value, q.kind));
  const missingVenues = list(data.missing_venues, ACCOUNT_VENUES.length).map(value => oneOf(value, ACCOUNT_VENUES));
  if (new Set(missingVenues).size !== missingVenues.length || (q.kind !== "balances" && missingVenues.length > 0) ||
      missingVenues.some(venue => q.venue !== null && venue !== q.venue) ||
      rows.some(row => (q.venue !== null && row.venue !== q.venue) || missingVenues.includes(row.venue)) ||
      new Set(rows.map(row => row.identity)).size !== rows.length) throw new PayloadRefused();
  if (q.kind === "income" || q.kind === "fills") {
    for (const row of rows) {
      const event = row.fields.event_time_ms;
      if (typeof event !== "bigint" || q.fromMs === null || q.toMs === null || event < q.fromMs || event >= q.toMs) throw new PayloadRefused();
    }
  }
  const nextCursor = nullable(data.next_cursor, cursor);
  const token = nullable(envelope.next_cursor, opaqueToken);
  const keyLength = q.kind === "fills" ? 4 : 1;
  if ((nextCursor === null) !== (token === null) ||
      (requestedCursor !== null && requestedCursor.afterKey.length !== keyLength) ||
      (nextCursor !== null && (!rows.length || !sameCut(nextCursor.cut, sourceCut) || nextCursor.queryHash !== queryHash ||
        nextCursor.afterKey.length !== keyLength || (requestedCursor !== null && !before(nextCursor, requestedCursor))))) throw new PayloadRefused();
  return { kind: "page", query: q, requestId, asOfUtcNs: integer(data.as_of_utc_ns), cut: sourceCut, rows, missingVenues, next: nextCursor === null || token === null ? null : { token, cursor: nextCursor } };
}
/** This is age of a Store observation, never venue freshness or a health verdict. */
export function accountObservationAgeMs(page: AccountPage, row: AccountRow, timing: ReadTiming | null, nowMonoMs: number, available: boolean): bigint | null {
  const sourceAge = row.observedUtcNs > page.asOfUtcNs ? null : (page.asOfUtcNs - row.observedUtcNs + 999_999n) / 1_000_000n;
  return displayAgeMs(sourceAge, timing, nowMonoMs, available);
}
