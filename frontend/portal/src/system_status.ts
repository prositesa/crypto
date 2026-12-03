import { flag, integer, list, object, oneOf, PayloadRefused, text } from "./json";
import type { Json, ObjectValue } from "./json";

// Original portal_status_http.py over admin_wire.ReadReply/RefusedReply.
// Process flags and native LIVE publication metadata confer no action authority.
export type SystemStatusKind = "live" | "risk";
export interface SystemLiveFlags {
  readonly live_authorized: boolean;
  readonly stop_live_this_process: boolean;
  readonly emergency_this_process: boolean;
}
export interface SystemRiskRow {
  readonly book: "LIVE"; readonly scope: "AGGREGATE" | "VENUE";
  readonly venue_id: "BINANCE" | "BYBIT" | "OKX" | "KRAKEN" | null;
  readonly durable: boolean; readonly status: "FRESH" | "RESTORED" | "UNRESTORED";
  readonly day_latched: boolean; readonly trip_count: bigint; readonly last_observed_ns: bigint;
}
interface StatusRead { readonly requestId: string; readonly asOfUtcNs: bigint }
export interface SystemLiveSnapshot extends StatusRead { readonly kind: "live"; readonly flags: SystemLiveFlags }
export interface SystemRiskSnapshot extends StatusRead { readonly kind: "risk"; readonly rows: readonly SystemRiskRow[] }
export type SystemStatusSnapshot = SystemLiveSnapshot | SystemRiskSnapshot;
export interface SystemStatusRefused {
  readonly kind: "refused";
  readonly code: "BAD_REQUEST" | "PEER_REFUSED" | "UNAVAILABLE" | "LIMIT" | "EDIT_ON_SAFE_BOX_PAGE" | "CONDITION_HOLDS" | "AUDIT_FAILED" | "REFUSED";
}
const LIVE_FIELDS = ["live_authorized", "stop_live_this_process", "emergency_this_process"] as const;
const RISK_FIELDS = ["book", "scope", "venue_id", "durable", "status", "day_latched", "trip_count", "last_observed_ns"] as const;
const fail = (): never => { throw new PayloadRefused(); };
function requestId(value: Json | undefined): string {
  const result = text(value);
  if (/^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/.exec(result)?.[0] !== result) fail();
  return result;
}
function nativeNonnegative(value: Json | undefined): bigint {
  if (typeof value !== "bigint" && (typeof value !== "number" || !Number.isSafeInteger(value))) return fail();
  const result = BigInt(value); if (result < 0n) fail(); return result;
}
function orderedRow(value: Json, fields: readonly string[]): ObjectValue {
  const pairs = list(value, fields.length); if (pairs.length !== fields.length) fail();
  const result: ObjectValue = Object.create(null);
  pairs.forEach((value, i) => {
    const pair = list(value, 2);
    if (pair.length !== 2 || pair[0] !== fields[i]) fail();
    result[fields[i]!] = pair[1]!;
  });
  return result;
}
export function systemStatusPath(kind: SystemStatusKind): string {
  return "/api/v2/system/" + oneOf(kind, ["live", "risk"] as const);
}
export function decodeSystemStatus(value: Json, kind: SystemStatusKind): SystemStatusSnapshot | SystemStatusRefused {
  systemStatusPath(kind);
  const envelope = object(value, ["projection", "data"]);
  if (envelope.projection !== "private-system-status/v1") fail();
  const data = object(envelope.data, ["v", "request_id", "verb"], ["code", "as_of_utc_ns", "rows"]);
  if (integer(data.v) !== 1n) fail();
  // Original HTTP request/response binding requires the actual nonnull identity,
  // including typed refusals (the generic native refusal model is broader).
  const identity = requestId(data.request_id);
  if (data.verb === "refused") {
    object(data, ["v", "request_id", "verb", "code"]);
    return { kind: "refused", code: oneOf(data.code, ["BAD_REQUEST", "PEER_REFUSED", "UNAVAILABLE", "LIMIT", "EDIT_ON_SAFE_BOX_PAGE", "CONDITION_HOLDS", "AUDIT_FAILED", "REFUSED"] as const) };
  }
  object(data, ["v", "request_id", "verb", "as_of_utc_ns", "rows"]);
  if (data.verb !== kind + ".status") fail();
  const asOfUtcNs = integer(data.as_of_utc_ns), rows = list(data.rows, 500);
  if (kind === "live") {
    if (rows.length !== 1) fail();
    const row = orderedRow(rows[0]!, LIVE_FIELDS);
    return { kind, requestId: identity, asOfUtcNs, flags: { live_authorized: flag(row.live_authorized), stop_live_this_process: flag(row.stop_live_this_process), emergency_this_process: flag(row.emergency_this_process) } };
  }
  if (rows.length === 0) fail();
  const seen = new Set<string>();
  const result = rows.map(value => {
    const row = orderedRow(value, RISK_FIELDS);
    if (row.book !== "LIVE") fail();
    const scope = oneOf(row.scope, ["AGGREGATE", "VENUE"] as const);
    const venue = row.venue_id === null ? null : oneOf(row.venue_id, ["BINANCE", "BYBIT", "OKX", "KRAKEN"] as const);
    if ((scope === "AGGREGATE") !== (venue === null)) fail();
    const key = scope + ":" + venue;
    if (seen.has(key)) fail(); seen.add(key);
    return { book: "LIVE" as const, scope, venue_id: venue, durable: flag(row.durable), status: oneOf(row.status, ["FRESH", "RESTORED", "UNRESTORED"] as const), day_latched: flag(row.day_latched), trip_count: nativeNonnegative(row.trip_count), last_observed_ns: nativeNonnegative(row.last_observed_ns) };
  });
  return { kind: "risk", requestId: identity, asOfUtcNs, rows: result };
}
