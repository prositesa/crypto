/** The selected public PaperAccountFrame.payload only; no FinancialCut or execution authority.
 * Supplier: trader_domain/paper_account_read.py, SHA256 335ed9ad749ca71c17003347589acb760f4998f766e089dfbea4a7a9017dc72c.
 * The connection owner must bind its request, scope, original cut and lifetime separately.
 * Pass losslessly parsed Json. This module never fetches, retries, orders rows or computes money.
 */
import { equal, flag, list, matching, MAX_FRAME_BYTES, nullable, object, oneOf, PayloadRefused, text } from "./json";
import type { Json } from "./json";

export type PaperAmountView =
  | { readonly value: string; readonly status: "KNOWN" }
  | { readonly value: null; readonly status: "UNKNOWN" | "SCALAR_UNAVAILABLE" };
export interface PaperAccountSourceRef {
  readonly sequence: bigint; readonly event_id: string; readonly kind: string;
  readonly audit_sequence: bigint; readonly audit_sha256: string; readonly payload_sha256: string;
  readonly revision: bigint | null; readonly transition_sha256: string | null;
}
export interface PaperAccountReadCut {
  readonly venue_id: string; readonly segment: string; readonly source_sequence: bigint;
  readonly financial_revision: bigint | null; readonly financial_sha256: string | null;
  readonly financial_as_of_utc_ns: bigint | null;
  readonly scope_head: PaperAccountSourceRef | null; readonly financial_source: PaperAccountSourceRef | null;
  readonly coverage_complete: boolean; readonly audit_database: string;
  readonly audit_sequence: bigint; readonly audit_sha256: string;
}
export interface PaperBalanceView {
  readonly venue_id: string; readonly segment: string; readonly pool_id: string; readonly asset: string;
  readonly wallet: PaperAmountView; readonly available_cash: PaperAmountView; readonly margin: PaperAmountView;
  readonly realized_pnl: PaperAmountView; readonly unrealized_pnl: PaperAmountView;
  readonly commissions: PaperAmountView; readonly funding: PaperAmountView;
}
export interface PaperPositionView {
  readonly key: string; readonly quantity_unit: string; readonly signed_quantity: PaperAmountView;
  readonly entry_price: PaperAmountView; readonly stored_mark: PaperAmountView;
  readonly stored_mark_utc_ns: bigint | null; readonly leverage: bigint; readonly source: PaperAccountSourceRef;
}
export interface PaperOrderView {
  readonly key: string; readonly kind: "ORDER" | "ALGO"; readonly order_id: string;
  readonly client_id: string | null; readonly side: string; readonly quantity_unit: string | null;
  readonly margin_asset: string | null; readonly order_type: string; readonly status: string;
  readonly quantity: PaperAmountView; readonly executed_quantity: PaperAmountView;
  readonly price: PaperAmountView; readonly trigger_price: PaperAmountView;
  readonly update_time_ms: bigint | null; readonly source: PaperAccountSourceRef;
}
export interface PaperFillView {
  readonly key: string; readonly trade_id: string; readonly order_id: string; readonly client_id: string | null;
  readonly side: string; readonly quantity_unit: string | null; readonly quantity: PaperAmountView;
  readonly price: PaperAmountView; readonly commission: PaperAmountView; readonly commission_asset: string | null;
  readonly realized_pnl: PaperAmountView; readonly realized_pnl_asset: string | null;
  readonly event_time_ms: bigint; readonly gap_replay: boolean; readonly source: PaperAccountSourceRef;
}
export interface PaperGapView {
  readonly key: string; readonly saved_event_id: string; readonly saved_sequence: bigint;
  readonly saved_revision: bigint; readonly processed_utc_ns: bigint; readonly restart_utc_ns: bigint;
}
export interface PaperResultView {
  readonly source: PaperAccountSourceRef; readonly from_utc_ns: bigint; readonly through_utc_ns: bigint;
  readonly quality: string; readonly coverage_complete: boolean; readonly unreplayed_gaps: readonly PaperGapView[];
}
export interface PaperAccountFrame {
  readonly schema: "paper.account.page.v1"; readonly book: "PAPER"; readonly cut: PaperAccountReadCut;
  readonly initialized: boolean; readonly after_sequence: bigint; readonly next_sequence: bigint;
  readonly has_more: boolean; readonly balances: readonly PaperBalanceView[]; readonly positions: readonly PaperPositionView[];
  readonly orders: readonly PaperOrderView[]; readonly fills: readonly PaperFillView[]; readonly results: readonly PaperResultView[];
  readonly source_bytes: bigint; readonly source_budget_basis: "ORIGINAL_REPLAY_PAYLOAD_PREFIX";
}

const SHA256 = /^[0-9a-f]{64}$/;
const refuse = (): never => { throw new PayloadRefused(); };
const nativeText = (value: Json | undefined): string => text(value, MAX_FRAME_BYTES);
/** Native integer coordinates stay exact; no invented field-specific SQL ceiling. */
function nativeInteger(value: Json | undefined): bigint {
  if (typeof value === "bigint") return value >= 0n ? value : refuse();
  if (typeof value === "number" && Number.isSafeInteger(value) && value >= 0 && !Object.is(value, -0)) return BigInt(value);
  return refuse();
}
function positiveInteger(value: Json | undefined): bigint { const result = nativeInteger(value); return result > 0n ? result : refuse(); }
function sha256(value: Json | undefined): string { return matching(value, SHA256); }
/** Exact paper_money.paper_decimal_text representation: finite Core400, existing 1024-character field. */
function money(value: Json | undefined): string {
  const result = text(value, 1024);
  if (!/^-?(?:0|[1-9][0-9]*)(?:\.[0-9]*[1-9])?$/.test(result) || result === "-0") return refuse();
  const coefficient = result.replace(/^-/, "").replace(".", "").replace(/^0+/, "").replace(/0+$/, "");
  if (coefficient.length > 400) return refuse();
  return result;
}
function amount(value: Json | undefined): PaperAmountView {
  const row = object(value, ["value", "status"]);
  const status = oneOf(row.status, ["KNOWN", "UNKNOWN", "SCALAR_UNAVAILABLE"] as const);
  if (status === "KNOWN") return { status, value: money(row.value) };
  equal(row.value, null);
  return { status, value: null };
}
function sourceRef(value: Json | undefined): PaperAccountSourceRef {
  const row = object(value, ["sequence", "event_id", "kind", "audit_sequence", "audit_sha256", "payload_sha256", "revision", "transition_sha256"]);
  return { sequence: positiveInteger(row.sequence), event_id: sha256(row.event_id), kind: nativeText(row.kind),
    audit_sequence: positiveInteger(row.audit_sequence), audit_sha256: sha256(row.audit_sha256), payload_sha256: sha256(row.payload_sha256),
    revision: nullable(row.revision, positiveInteger), transition_sha256: nullable(row.transition_sha256, sha256) };
}
function readCut(value: Json | undefined): PaperAccountReadCut {
  const row = object(value, ["venue_id", "segment", "source_sequence", "financial_revision", "financial_sha256", "financial_as_of_utc_ns", "scope_head", "financial_source", "coverage_complete", "audit_database", "audit_sequence", "audit_sha256"]);
  equal(row.audit_database, "paper.db");
  return { venue_id: nativeText(row.venue_id), segment: nativeText(row.segment), source_sequence: nativeInteger(row.source_sequence),
    financial_revision: nullable(row.financial_revision, nativeInteger), financial_sha256: nullable(row.financial_sha256, sha256),
    financial_as_of_utc_ns: nullable(row.financial_as_of_utc_ns, nativeInteger),
    scope_head: nullable(row.scope_head, sourceRef), financial_source: nullable(row.financial_source, sourceRef),
    coverage_complete: flag(row.coverage_complete), audit_database: nativeText(row.audit_database),
    audit_sequence: nativeInteger(row.audit_sequence), audit_sha256: sha256(row.audit_sha256) };
}
function balance(value: Json): PaperBalanceView {
  const row = object(value, ["venue_id", "segment", "pool_id", "asset", "wallet", "available_cash", "margin", "realized_pnl", "unrealized_pnl", "commissions", "funding"]);
  return { venue_id: nativeText(row.venue_id), segment: nativeText(row.segment), pool_id: nativeText(row.pool_id), asset: nativeText(row.asset),
    wallet: amount(row.wallet), available_cash: amount(row.available_cash), margin: amount(row.margin),
    realized_pnl: amount(row.realized_pnl), unrealized_pnl: amount(row.unrealized_pnl), commissions: amount(row.commissions), funding: amount(row.funding) };
}
function position(value: Json): PaperPositionView {
  const row = object(value, ["key", "quantity_unit", "signed_quantity", "entry_price", "stored_mark", "stored_mark_utc_ns", "leverage", "source"]);
  return { key: nativeText(row.key), quantity_unit: nativeText(row.quantity_unit), signed_quantity: amount(row.signed_quantity),
    entry_price: amount(row.entry_price), stored_mark: amount(row.stored_mark),
    stored_mark_utc_ns: nullable(row.stored_mark_utc_ns, nativeInteger), leverage: nativeInteger(row.leverage), source: sourceRef(row.source) };
}
function order(value: Json): PaperOrderView {
  const row = object(value, ["key", "kind", "order_id", "client_id", "side", "quantity_unit", "margin_asset", "order_type", "status", "quantity", "executed_quantity", "price", "trigger_price", "update_time_ms", "source"]);
  return { key: nativeText(row.key), kind: oneOf(row.kind, ["ORDER", "ALGO"] as const), order_id: nativeText(row.order_id),
    client_id: nullable(row.client_id, nativeText), side: nativeText(row.side), quantity_unit: nullable(row.quantity_unit, nativeText),
    margin_asset: nullable(row.margin_asset, nativeText), order_type: nativeText(row.order_type), status: nativeText(row.status),
    quantity: amount(row.quantity), executed_quantity: amount(row.executed_quantity), price: amount(row.price), trigger_price: amount(row.trigger_price),
    update_time_ms: nullable(row.update_time_ms, nativeInteger), source: sourceRef(row.source) };
}
function fill(value: Json): PaperFillView {
  const row = object(value, ["key", "trade_id", "order_id", "client_id", "side", "quantity_unit", "quantity", "price", "commission", "commission_asset", "realized_pnl", "realized_pnl_asset", "event_time_ms", "gap_replay", "source"]);
  return { key: nativeText(row.key), trade_id: nativeText(row.trade_id), order_id: nativeText(row.order_id), client_id: nullable(row.client_id, nativeText),
    side: nativeText(row.side), quantity_unit: nullable(row.quantity_unit, nativeText), quantity: amount(row.quantity), price: amount(row.price),
    commission: amount(row.commission), commission_asset: nullable(row.commission_asset, nativeText), realized_pnl: amount(row.realized_pnl),
    realized_pnl_asset: nullable(row.realized_pnl_asset, nativeText), event_time_ms: nativeInteger(row.event_time_ms), gap_replay: flag(row.gap_replay), source: sourceRef(row.source) };
}
function gap(value: Json): PaperGapView {
  const row = object(value, ["key", "saved_event_id", "saved_sequence", "saved_revision", "processed_utc_ns", "restart_utc_ns"]);
  return { key: nativeText(row.key), saved_event_id: nativeText(row.saved_event_id), saved_sequence: nativeInteger(row.saved_sequence),
    saved_revision: nativeInteger(row.saved_revision), processed_utc_ns: nativeInteger(row.processed_utc_ns), restart_utc_ns: nativeInteger(row.restart_utc_ns) };
}
function result(value: Json): PaperResultView {
  const row = object(value, ["source", "from_utc_ns", "through_utc_ns", "quality", "coverage_complete", "unreplayed_gaps"]);
  return { source: sourceRef(row.source), from_utc_ns: nativeInteger(row.from_utc_ns), through_utc_ns: nativeInteger(row.through_utc_ns),
    quality: nativeText(row.quality), coverage_complete: flag(row.coverage_complete), unreplayed_gaps: list(row.unreplayed_gaps, MAX_FRAME_BYTES).map(gap) };
}
/** The original parser/admission owns the frame byte bound; a list cannot contain more elements than admitted bytes. */
export function decodePaperAccountPayload(value: Json): PaperAccountFrame {
  const row = object(value, ["schema", "book", "cut", "initialized", "after_sequence", "next_sequence", "has_more", "balances", "positions", "orders", "fills", "results", "source_bytes", "source_budget_basis"]);
  equal(row.schema, "paper.account.page.v1"); equal(row.book, "PAPER"); equal(row.source_budget_basis, "ORIGINAL_REPLAY_PAYLOAD_PREFIX");
  const cut = readCut(row.cut), after = nativeInteger(row.after_sequence), next = nativeInteger(row.next_sequence);
  if (next < after) return refuse();
  const balances = list(row.balances, MAX_FRAME_BYTES).map(balance);
  if (balances.some(entry => entry.venue_id !== cut.venue_id || entry.segment !== cut.segment)) return refuse();
  return { schema: "paper.account.page.v1", book: "PAPER", cut, initialized: flag(row.initialized), after_sequence: after, next_sequence: next,
    has_more: flag(row.has_more), balances, positions: list(row.positions, MAX_FRAME_BYTES).map(position),
    orders: list(row.orders, MAX_FRAME_BYTES).map(order), fills: list(row.fills, MAX_FRAME_BYTES).map(fill), results: list(row.results, MAX_FRAME_BYTES).map(result),
    source_bytes: nativeInteger(row.source_bytes), source_budget_basis: "ORIGINAL_REPLAY_PAYLOAD_PREFIX" };
}
