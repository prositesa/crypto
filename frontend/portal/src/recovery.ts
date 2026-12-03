import { count, exchangeSymbol, integer, object, parseJson, PayloadRefused } from "./json";
import type { Json, ObjectValue } from "./json";
import type { PromotionHistory } from "./promotion";

interface Rule {
  readonly ref?: string; readonly any?: readonly Rule[]; readonly values?: readonly (string | number)[];
  readonly type?: string; readonly fields?: Readonly<Record<string, Rule>>; readonly items?: Rule;
  readonly ge?: string; readonly gt?: string; readonly le?: string; readonly min?: number; readonly max?: number; readonly pattern?: string;
}
// Validation metadata derived from the actual native models, not the opaque serialization schema.
// src/trader_domain/portal_recovery_wire.py: 3265e265f2797626d702c99c0409d97197df091370022af650bd7ee715f8c488
// src/trader_domain/recovery_record.py: 534a50316dbda358bc3e6375bb77a11677dd2fea8201145637e024d52e20cc39
// src/trader_domain/power_evidence.py: 202a4a738c1043f765f69ecb8004265a90e5524f8b38a7c6d22af60aeb74f343
// src/trader_domain/outage_model.py: 97db1358ad2ca25f6792956611416df2788186dab36d0fc69bb4a9cafb59969a
// src/trader_domain/venue_models.py: 7ab1bda649c5b3625e3b21ed08b2c71243bae9bd066434bb5898f8ed9333f353
// src/trader_domain/canonical_json.py: f4e5109d6e6227e8ccf7413b0cead39f0d07d9c87def73b58acd9f1b80b13138
const RULES: Readonly<Record<string, Rule>> = {
  "BootClass": {"values":["PROCESS_RESTART","HOST_REBOOT"]},
  "ContractFamily": {"values":["CRYPTO_PERPETUAL","QUARTERLY_DELIVERY","TRADIFI_PERPETUAL","COIN_M_PERPETUAL","COIN_M_DELIVERY","UNKNOWN"]},
  "ContractVenue": {"values":["USD_M","COIN_M","BYBIT_LINEAR","OKX_SWAP","KRAKEN_PF"]},
  "InstrumentKey": {"type":"object","fields":{"segment":{"ref":"ContractVenue"},"symbol":{"type":"symbol"}}},
  "MarginType": {"values":["ISOLATED","CROSSED","UNKNOWN"]},
  "OutageEvent": {"type":"object","fields":{"kind":{"ref":"OutageEventKind"},"fact":{"any":[{"ref":"VenueFill"},{"ref":"VenueIncome"}]}}},
  "OutageEventKind": {"values":["FILL","STOP_HIT","TAKE_PROFIT","TRAILING","FUNDING","LIQUIDATION","ADL","DELIVERY_SETTLEMENT","EXTERNAL_CLOSE"]},
  "OutageRecord": {"type":"object","fields":{"boot_class":{"ref":"BootClass"},"window":{"ref":"OutageWindow"},"nvme_wait_ms":{"any":[{"type":"integer","ge":"0"},{"type":"null"}]},"container_start_ms":{"any":[{"type":"integer","ge":"0"},{"type":"null"}]},"recovered_ms":{"any":[{"type":"integer","ge":"0"},{"type":"null"}]},"protected_ms":{"any":[{"type":"integer","ge":"0"},{"type":"null"}]},"gap_events":{"any":[{"type":"array","items":{"ref":"OutageEvent"}},{"type":"null"}]},"positions_before":{"any":[{"type":"array","items":{"ref":"PositionState"}},{"type":"null"}]},"positions_after":{"any":[{"type":"array","items":{"ref":"PositionState"}},{"type":"null"}]}}},
  "OutageWindow": {"type":"object","fields":{"start_ms":{"type":"integer","ge":"0"},"end_ms":{"type":"integer","ge":"0"},"precision_s":{"type":"integer","ge":"1"}}},
  "Ownership": {"values":["OWN","FOREIGN","EXCHANGE_LIQUIDATION","EXCHANGE_ADL","EXCHANGE_SETTLEMENT"]},
  "PositionState": {"type":"object","fields":{"position":{"ref":"VenuePosition"},"protection":{"ref":"ProtectionState"},"verified_at_ms":{"any":[{"type":"integer","ge":"0"},{"type":"null"}]}}},
  "PowerStartEvidence": {"type":"object","fields":{"restart":{"ref":"RestartEvidence"},"crashes_in_hour":{"any":[{"type":"integer","ge":"0"},{"type":"null"}]},"unknown":{"type":"array","items":{"ref":"PowerUnknown"}}}},
  "PowerUnknown": {"values":["ALIVE_REFUSED","ALIVE_UNREADABLE","CLOCK_JUMP","OUTAGE_WINDOW_REFUSED","CRASH_LOG_REFUSED","CRASH_LOG_FILE_REFUSED","START_NOT_RECORDED"]},
  "ProtectionState": {"values":["VERIFIED","PENDING","MISSING","UNKNOWN"]},
  "QuantityUnit": {"values":["BASE","CONTRACT_INVERSE","CONTRACT_LINEAR"]},
  "RecoveryAuditCutV2": {"type":"object","fields":{"audit_sequence":{"type":"integer","ge":"0","le":"9223372036854775807"},"row_hash":{"type":"string","pattern":"^[0-9a-f]{64}$"},"outbox_sequence":{"type":"integer","ge":"0","le":"9223372036854775807"}}},
  "RecoveryCursorV2": {"type":"object","fields":{"cut":{"ref":"RecoveryAuditCutV2"},"after_outbox_sequence":{"type":"integer","le":"9223372036854775807","gt":"0"},"after_audit_sequence":{"type":"integer","le":"9223372036854775807","gt":"0"}}},
  "RecoveryObservation": {"type":"object","fields":{"recovery_id":{"type":"string"},"power":{"any":[{"ref":"PowerStartEvidence"},{"type":"null"}]},"outage":{"any":[{"ref":"OutageRecord"},{"type":"null"}]},"publication_id":{"any":[{"type":"string"},{"type":"null"}]},"v":{"values":[1]}}},
  "RecoveryObservationRowV2": {"type":"object","fields":{"outbox_sequence":{"type":"integer","le":"9223372036854775807","gt":"0"},"event_id":{"type":"string","pattern":"^[0-9a-f]{64}$"},"audit_sequence":{"type":"integer","le":"9223372036854775807","gt":"0"},"audit_row_hash":{"type":"string","pattern":"^[0-9a-f]{64}$"},"audit_utc_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"outbox_utc_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"payload_sha256":{"type":"string","pattern":"^[0-9a-f]{64}$"},"observation":{"ref":"RecoveryObservation"}}},
  "RecoveryQueryV2": {"type":"object","fields":{"limit":{"type":"integer","ge":"1","le":"64"},"cursor":{"any":[{"ref":"RecoveryCursorV2"},{"type":"null"}]}}},
  "RestartEvidence": {"type":"object","fields":{"boot_class":{"any":[{"ref":"BootClass"},{"type":"null"}]},"window":{"any":[{"ref":"OutageWindow"},{"type":"null"}]}}},
  "RiskBook": {"values":["BACKTEST","SIMULATION","PAPER","LIVE"]},
  "Side": {"values":["BUY","SELL","UNKNOWN"]},
  "VenueFill": {"type":"object","fields":{"scope":{"ref":"VenueScope"},"key":{"ref":"InstrumentKey"},"trade_id":{"type":"string"},"order_id":{"type":"string"},"client_id":{"any":[{"type":"string"},{"type":"null"}]},"side":{"ref":"Side"},"quantity":{"type":"decimal","gt":"0"},"price":{"type":"decimal","gt":"0"},"commission":{"any":[{"type":"decimal"},{"type":"null"}]},"commission_asset":{"any":[{"type":"string"},{"type":"null"}]},"realized_pnl":{"any":[{"type":"decimal"},{"type":"null"}]},"event_time_ms":{"type":"integer","ge":"0"},"ownership":{"ref":"Ownership"}}},
  "VenueId": {"values":["BINANCE","BYBIT","OKX","KRAKEN"]},
  "VenueIncome": {"type":"object","fields":{"scope":{"ref":"VenueScope"},"key":{"any":[{"ref":"InstrumentKey"},{"type":"null"}]},"transaction_id":{"type":"string"},"income_type":{"type":"string"},"asset":{"type":"string"},"amount":{"type":"decimal"},"event_time_ms":{"type":"integer","ge":"0"}}},
  "VenuePosition": {"type":"object","fields":{"scope":{"ref":"VenueScope"},"key":{"ref":"InstrumentKey"},"family":{"ref":"ContractFamily"},"signed_quantity":{"type":"decimal"},"qty_unit":{"ref":"QuantityUnit"},"entry_price":{"any":[{"type":"decimal","ge":"0"},{"type":"null"}]},"mark_price":{"any":[{"type":"decimal","gt":"0"},{"type":"null"}]},"liquidation_price":{"any":[{"type":"decimal","ge":"0"},{"type":"null"}]},"leverage":{"any":[{"type":"integer","ge":"1"},{"type":"null"}]},"margin_type":{"ref":"MarginType"},"margin_asset":{"type":"string"},"unrealized_pnl":{"any":[{"type":"decimal"},{"type":"null"}]},"update_time_ms":{"any":[{"type":"integer","ge":"0"},{"type":"null"}]}}},
  "VenueScope": {"type":"object","fields":{"book":{"ref":"RiskBook"},"venue_id":{"ref":"VenueId"},"segment":{"ref":"ContractVenue"}}},
  "RecoveryReadReplyV2": {"type":"object","fields":{"v":{"values":[2]},"request_id":{"type":"string","pattern":"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$"},"verb":{"values":["recovery.observations"]},"book":{"values":["PAPER"]},"query":{"ref":"RecoveryQueryV2"},"as_of_utc_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"cut":{"ref":"RecoveryAuditCutV2"},"rows":{"type":"array","items":{"ref":"RecoveryObservationRowV2"},"max":64},"next_cursor":{"any":[{"ref":"RecoveryCursorV2"},{"type":"null"}]}}},
};


const fail = (): never => { throw new PayloadRefused(); };
const record = (v: Json | undefined): ObjectValue => v !== null && typeof v === "object" && !Array.isArray(v) ? v : fail();
const string = (v: Json | undefined): string => typeof v === "string" ? v : fail();
const array = (v: Json | undefined): Json[] => Array.isArray(v) ? v : fail();
function nativeInteger(v: Json | undefined): bigint {
  if (typeof v === "bigint") return v;
  if (typeof v !== "number" || !Number.isSafeInteger(v)) return fail();
  return BigInt(v);
}
function same(a: Json | undefined, b: Json | undefined): boolean {
  if ((typeof a === "bigint" || typeof a === "number") && (typeof b === "bigint" || typeof b === "number")) return nativeInteger(a) === nativeInteger(b);
  if (a === b) return true;
  if (Array.isArray(a) && Array.isArray(b)) return a.length === b.length && a.every((v, i) => same(v, b[i]));
  if (a !== null && b !== null && typeof a === "object" && typeof b === "object" && !Array.isArray(a) && !Array.isArray(b)) {
    const keys = Object.keys(a);
    return keys.length === Object.keys(b).length && keys.every(k => Object.hasOwn(b, k) && same(a[k], b[k]));
  }
  return false;
}
/** Original canonical_json Decimal bounds; retain text without financial arithmetic. */
function money(v: Json | undefined, rule: Rule): void {
  const s = string(v);
  if (!/^-?(?:0|[1-9][0-9]*)(?:\.[0-9]*[1-9])?$/.test(s) || s === "-0") fail();
  if (s !== "0") {
    const plain = s.replace(/^-/, ""), [whole, fraction = ""] = plain.split(".");
    const significant = (whole! + fraction).replace(/^0+/, "");
    const adjusted = whole !== "0" ? whole!.length - 1 : -fraction.search(/[1-9]/) - 1;
    if (significant.length > 40 || Math.abs(adjusted) > 30) fail();
  }
  if ((rule.ge === "0" && s.startsWith("-")) || (rule.gt === "0" && (s === "0" || s.startsWith("-")))) fail();
}
function validate(v: Json | undefined, rule: Rule): void {
  if (rule.ref !== undefined) {
    validate(v, RULES[rule.ref]!);
    if (v !== null && typeof v === "object" && !Array.isArray(v)) relations(rule.ref, v);
    return;
  }
  if (rule.any !== undefined) {
    for (const branch of rule.any) {
      try { validate(v, branch); return; } catch (error) { if (!(error instanceof PayloadRefused)) throw error; }
    }
    return fail();
  }
  if (rule.values !== undefined) {
    if (!rule.values.some(x => typeof x === "number" ? (typeof v === "number" || typeof v === "bigint") && nativeInteger(v) === BigInt(x) : v === x)) fail();
    return;
  }
  switch (rule.type) {
    case "null": if (v !== null) fail(); break;
    case "integer": {
      const n = nativeInteger(v);
      if ((rule.ge !== undefined && n < BigInt(rule.ge)) || (rule.gt !== undefined && n <= BigInt(rule.gt)) || (rule.le !== undefined && n > BigInt(rule.le))) fail();
      break;
    }
    case "string": {
      const s = string(v);
      if (s.length === 0 || s.includes("\0") || (rule.pattern !== undefined && new RegExp(rule.pattern).exec(s)?.[0] !== s)) fail();
      break;
    }
    case "symbol": exchangeSymbol(v); break;
    case "decimal": money(v, rule); break;
    case "array": {
      const a = array(v);
      if ((rule.max !== undefined && a.length > rule.max) || (rule.min !== undefined && a.length < rule.min)) fail();
      a.forEach(x => validate(x, rule.items!)); break;
    }
    case "object": {
      // Original codecs emit every dataclass default and refuse discarded/extra fields.
      const fields = rule.fields!, o = object(v, Object.keys(fields));
      for (const [k, r] of Object.entries(fields)) validate(o[k], r);
      break;
    }
    default: fail();
  }
}
const SEGMENT_VENUE: Readonly<Record<string, string>> = { USD_M: "BINANCE", COIN_M: "BINANCE", BYBIT_LINEAR: "BYBIT", OKX_SWAP: "OKX", KRAKEN_PF: "KRAKEN" };
const UNIT: Readonly<Record<string, string>> = { USD_M: "BASE", COIN_M: "CONTRACT_INVERSE", BYBIT_LINEAR: "BASE", OKX_SWAP: "CONTRACT_LINEAR", KRAKEN_PF: "BASE" };
const FILL_OWNERS: Readonly<Record<string, readonly string[]>> = {
  FILL: ["OWN", "FOREIGN"], STOP_HIT: ["OWN"], TAKE_PROFIT: ["OWN"], TRAILING: ["OWN"],
  LIQUIDATION: ["EXCHANGE_LIQUIDATION"], ADL: ["EXCHANGE_ADL"], DELIVERY_SETTLEMENT: ["EXCHANGE_SETTLEMENT"], EXTERNAL_CLOSE: ["FOREIGN"],
};
const REASONS = ["ALIVE_REFUSED", "ALIVE_UNREADABLE", "CLOCK_JUMP", "OUTAGE_WINDOW_REFUSED", "CRASH_LOG_REFUSED", "CRASH_LOG_FILE_REFUSED"] as const;
function relations(name: string, o: ObjectValue): void {
  if (name === "OutageWindow") {
    if (nativeInteger(o.end_ms) <= nativeInteger(o.start_ms)) fail();
  } else if (name === "RestartEvidence") {
    if ((o.boot_class === null) !== (o.window === null)) fail();
  } else if (name === "PowerStartEvidence") {
    const reasons = array(o.unknown).map(string), indexes = reasons.map(v => REASONS.indexOf(v as typeof REASONS[number]));
    if (indexes.some((v, i) => v < 0 || (i > 0 && v <= indexes[i - 1]!))) fail();
    const groups = [indexes.filter(v => v < 2), indexes.filter(v => v >= 2 && v < 4), indexes.filter(v => v >= 4)];
    if (groups.some(g => g.length > 1) || (groups[0]!.length > 0 && groups[1]!.length > 0)) fail();
    if (indexes.some(v => v < 4) && record(o.restart).boot_class !== null) fail();
    if ((groups[2]!.length > 0) !== (o.crashes_in_hour === null)) fail();
  } else if (name === "VenueScope") {
    if (SEGMENT_VENUE[string(o.segment)] !== o.venue_id) fail();
  } else if (["VenueFill", "VenuePosition", "VenueIncome"].includes(name)) {
    if (o.key !== null && record(o.key).segment !== record(o.scope).segment) fail();
    if (name === "VenuePosition" && UNIT[string(record(o.scope).segment)] !== o.qty_unit) fail();
  } else if (name === "OutageEvent") {
    const fact = record(o.fact), kind = string(o.kind);
    if (Object.hasOwn(fact, "trade_id")) {
      if (!FILL_OWNERS[kind]?.includes(string(fact.ownership))) fail();
    } else if (kind !== "FUNDING" && kind !== "DELIVERY_SETTLEMENT") fail();
  } else if (name === "PositionState") {
    const p = record(o.position);
    if (p.signed_quantity === "0" || (p.entry_price !== null && (p.entry_price === "0" || string(p.entry_price).startsWith("-")))) fail();
    if ((o.protection === "VERIFIED") !== (o.verified_at_ms !== null)) fail();
  } else if (name === "OutageRecord") {
    const w = record(o.window), start = nativeInteger(w.start_ms), end = nativeInteger(w.end_ms);
    if (o.container_start_ms !== null && (nativeInteger(o.container_start_ms) < start || nativeInteger(o.container_start_ms) > end)) fail();
    for (const key of ["protected_ms", "recovered_ms"]) if (o[key] !== null && nativeInteger(o[key]) < end) fail();
    if (o.recovered_ms !== null && o.protected_ms !== null && nativeInteger(o.recovered_ms) < nativeInteger(o.protected_ms)) fail();
    if (o.gap_events !== null) {
      let previous: bigint | null = null;
      const seen = new Set<string>();
      for (const value of array(o.gap_events)) {
        const f = record(record(value).fact), time = nativeInteger(f.event_time_ms);
        if ((previous !== null && time < previous) || (o.recovered_ms !== null && time > nativeInteger(o.recovered_ms) + 500n)) fail();
        const identity = Object.hasOwn(f, "trade_id") ? ["TRADE", f.scope, f.key, f.trade_id] : ["INCOME", f.scope, f.key, f.income_type, f.transaction_id];
        const key = canonical(identity as Json);
        if (seen.has(key)) fail(); seen.add(key); previous = time;
      }
    }
    for (const key of ["positions_before", "positions_after"]) {
      if (o[key] === null) continue;
      const seen = new Set<string>();
      for (const value of array(o[key])) {
        const row = record(value), p = record(row.position), identity = canonical([p.scope!, p.key!]);
        if (seen.has(identity)) fail(); seen.add(identity);
        if (key === "positions_after" && row.verified_at_ms !== null) {
          const at = nativeInteger(row.verified_at_ms);
          if (at < end || (o.recovered_ms !== null && at > nativeInteger(o.recovered_ms))) fail();
        }
      }
    }
  } else if (name === "RecoveryObservation") {
    if (o.outage !== null) {
      if (o.power === null) fail();
      const restart = record(record(o.power).restart), outage = record(o.outage);
      if (restart.boot_class === null || restart.boot_class !== outage.boot_class || !same(restart.window, outage.window)) fail();
    }
  } else if (name === "RecoveryAuditCutV2") {
    if (integer(o.audit_sequence) === 0n && (o.row_hash !== "0".repeat(64) || integer(o.outbox_sequence) !== 0n)) fail();
  } else if (name === "RecoveryCursorV2") {
    const c = record(o.cut);
    if (integer(o.after_outbox_sequence) > integer(c.outbox_sequence) || integer(o.after_audit_sequence) > integer(c.audit_sequence)) fail();
  }
}
/** Only original canonical native bytes are hashed; IDs remain opaque and unchanged. */
function canonical(v: Json): string {
  if (typeof v === "bigint") return v.toString();
  if (v === null || typeof v === "boolean" || typeof v === "number") return JSON.stringify(v);
  if (typeof v === "string") return JSON.stringify(v).replace(/[\u007f-\uffff]/g, c => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"));
  if (Array.isArray(v)) return "[" + v.map(canonical).join(",") + "]";
  return "{" + Object.keys(v).sort().map(k => canonical(k) + ":" + canonical(v[k]!)).join(",") + "}";
}
async function sha256(v: Json): Promise<string> {
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(canonical(v)));
  return [...new Uint8Array(bytes)].map(b => b.toString(16).padStart(2, "0")).join("");
}
export interface RecoveryCut { readonly audit_sequence: bigint; readonly row_hash: string; readonly outbox_sequence: bigint }
export interface RecoveryCursor { readonly cut: RecoveryCut; readonly after_outbox_sequence: bigint; readonly after_audit_sequence: bigint }
export interface RecoveryContinuation { readonly token: string; readonly cursor: RecoveryCursor }
export interface RecoveryQuery { readonly limit: number; readonly continuation: RecoveryContinuation | null }
export interface RecoveryRow {
  readonly outboxSequence: bigint; readonly auditSequence: bigint; readonly eventId: string; readonly observation: ObjectValue; readonly source: ObjectValue;
}
export interface RecoveryPage {
  readonly kind: "page"; readonly query: RecoveryQuery; readonly requestId: string; readonly asOfUtcNs: bigint;
  readonly cut: RecoveryCut; readonly rows: readonly RecoveryRow[]; readonly next: RecoveryContinuation | null;
}
export interface RecoveryRefused { readonly kind: "refused"; readonly code: string; readonly detail: string }
function cut(v: Json | undefined): RecoveryCut {
  validate(v, { ref: "RecoveryAuditCutV2" }); const o = record(v);
  return { audit_sequence: integer(o.audit_sequence), row_hash: string(o.row_hash), outbox_sequence: integer(o.outbox_sequence) };
}
function cursor(v: Json | undefined): RecoveryCursor {
  validate(v, { ref: "RecoveryCursorV2" }); const o = record(v);
  return { cut: cut(o.cut), after_outbox_sequence: integer(o.after_outbox_sequence), after_audit_sequence: integer(o.after_audit_sequence) };
}
function tokenCursor(token: string): RecoveryCursor {
  if (token.length === 0 || token.length > 65_536 || !/^[A-Za-z0-9_-]+$/.test(token)) fail();
  let decoded: string;
  try { decoded = atob(token.replace(/-/g, "+").replace(/_/g, "/")); } catch { return fail(); }
  const result = cursor(parseJson(decoded));
  const encoded = btoa(canonical(result as unknown as Json)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  if (encoded !== token) fail();
  return result;
}
export function recoveryQuery(limit = 64, continuation: RecoveryContinuation | null = null): RecoveryQuery {
  if (!Number.isSafeInteger(limit) || limit < 1 || limit > 64) fail();
  if (continuation !== null && !same(tokenCursor(continuation.token) as unknown as Json, continuation.cursor as unknown as Json)) fail();
  return { limit, continuation };
}
export function recoveryPath(query: RecoveryQuery): string {
  const q = recoveryQuery(query.limit, query.continuation), params = new URLSearchParams({ limit: q.limit.toString() });
  if (q.continuation !== null) params.set("cursor", q.continuation.token);
  if (new TextEncoder().encode(params.toString()).length > 65_536) fail();
  return "/api/v2/recovery/observations?" + params;
}
export async function decodeRecovery(value: Json, expected: RecoveryQuery): Promise<RecoveryPage | RecoveryRefused> {
  const q = recoveryQuery(expected.limit, expected.continuation), envelope = object(value, ["projection", "data", "next_cursor"]);
  if (envelope.projection !== "private-recovery/v2") fail();
  const data = record(envelope.data);
  if (data.verb === "refused") {
    object(data, ["v", "request_id", "verb", "request_verb", "book", "code", "detail"]);
    const codes: Readonly<Record<string, string>> = { SOURCE_UNAVAILABLE: "UNAVAILABLE", CURSOR_CHANGED: "UNAVAILABLE", LIMIT: "LIMIT", PEER_REFUSED: "PEER_REFUSED", BAD_REQUEST: "BAD_REQUEST" };
    if (nativeInteger(data.v) !== 2n || data.request_verb !== "recovery.observations" || data.book !== "PAPER" || codes[string(data.detail)] !== data.code || envelope.next_cursor !== null ||
      (data.request_id !== null && !/^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/.test(string(data.request_id)))) fail();
    return { kind: "refused", code: string(data.code), detail: string(data.detail) };
  }
  validate(data, RULES.RecoveryReadReplyV2!);
  const returnedQuery = record(data.query), requested = returnedQuery.cursor === null ? null : cursor(returnedQuery.cursor), sourceCut = cut(data.cut);
  if (count(returnedQuery.limit, 64) !== q.limit || !same(requested as unknown as Json, q.continuation?.cursor as unknown as Json ?? null) ||
      (requested !== null && !same(sourceCut as unknown as Json, requested.cut as unknown as Json))) fail();
  const rows: RecoveryRow[] = [];
  let previous = requested?.after_outbox_sequence ?? 0n;
  for (const value of array(data.rows)) {
    const row = record(value), outbox = integer(row.outbox_sequence), audit = integer(row.audit_sequence);
    if (outbox <= previous || outbox > sourceCut.outbox_sequence || audit > sourceCut.audit_sequence || await sha256(row.observation!) !== row.payload_sha256) fail();
    rows.push({ outboxSequence: outbox, auditSequence: audit, eventId: string(row.event_id), observation: record(row.observation), source: row });
    previous = outbox;
  }
  if (rows.length > q.limit) fail();
  const nextCursor = data.next_cursor === null ? null : cursor(data.next_cursor), token = envelope.next_cursor === null ? null : string(envelope.next_cursor);
  if ((nextCursor === null) !== (token === null)) fail();
  if (nextCursor !== null && token !== null) {
    const last = rows.at(-1);
    if (last === undefined || !same(nextCursor.cut as unknown as Json, sourceCut as unknown as Json) ||
        nextCursor.after_outbox_sequence !== last.outboxSequence || nextCursor.after_audit_sequence !== last.auditSequence ||
        !same(tokenCursor(token) as unknown as Json, nextCursor as unknown as Json)) fail();
  }
  return { kind: "page", query: q, requestId: string(data.request_id), asOfUtcNs: integer(data.as_of_utc_ns), cut: sourceCut, rows,
    next: nextCursor === null || token === null ? null : { token, cursor: nextCursor } };
}


/** The existing pure retention reducer is shared; the native dual-cut codec above is unchanged. */
export type RecoveryHistory<T> = PromotionHistory<T>;
export { promotionHistoryAppend as recoveryHistoryAppend } from "./promotion";
export function recoveryHistoryPrevious<T>(history: RecoveryHistory<T>): RecoveryHistory<T> {
  return history.index > 0 ? { ...history, index: history.index - 1 } : history;
}
