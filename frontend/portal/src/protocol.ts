import {
  count, decimal, equal, exchangeSymbol, flag, integer, list, nullable, object,
  oneOf, PayloadRefused, text,
} from "./json";
import type { Json } from "./json";
import { discussionField, discussionFinalOrigin, discussionOpening, discussionTiming, sameDiscussionOrigin } from "./discussion_timing";
import type { DiscussionFinalOrigin, DiscussionOpening, DiscussionTiming } from "./discussion_timing";

const SHA256 = /^[0-9a-f]{64}$/;
const ID = "[0-9A-HJKMNP-TV-Z]{26}";
const PACK = /^pk_[0-9a-f]{16}$/;
const providers = ["claude_cli", "codex_cli", "agy_cli", "ollama", "anthropic_api", "openai_api", "gemini_api", "grok_cli", "copilot_cli", "kimi_cli", "vibe_cli"] as const;
type ExactDecimal = string;

export interface BrainVote {
  role: "BULL" | "BEAR" | "RISK" | "FINAL";
  provider: string;
  stance: string | null;
  objection: string | null;
  accountId: string;
  requestId: string;
  structuredHash: string;
}
export interface Discussion {
  episodeId: string;
  cycleId: string;
  symbol: string;
  packRef: string;
  decisionId: string | null;
  recordedUtcNs: bigint | null;
  book: "PAPER" | "SIMULATION" | "HYPOTHETICAL" | null;
  kind: "DECIDED" | "NO_DECISION" | null;
  action: string | null;
  reason: string | null;
  source: string | null;
  votes: readonly BrainVote[];
  advisorVotes: readonly BrainVote[];
  finalVote: BrainVote | null;
  version: 1 | 2 | 3 | null;
  sourceRecordHash: string | null;
  opening: DiscussionOpening | null;
  published: DiscussionTiming | null;
  episodeOpenedRecordHash: string | null;
  finalCallRecordHash: string | null;
  finalOrigin: DiscussionFinalOrigin | null;
  blocking: readonly string[];
  relievedBy: string | null;
}
export interface DiscussionPage {
  sourceEntryCount: bigint;
  sourceTipHash: string;
  total: bigint;
  rows: readonly Discussion[];
}

function vote(value: Json | undefined): BrainVote {
  const row = object(value, ["role", "provider", "account_id", "request_id", "stance", "objection_level", "structured_sha256"]);
  const role = oneOf(row.role, ["BULL", "BEAR", "RISK", "FINAL"] as const);
  const provider = oneOf(row.provider, providers);
  const accountId = discussionField(row.account_id, new RegExp(`^acc_${ID}$`));
  const requestId = discussionField(row.request_id, new RegExp(`^req_${ID}$`));
  const structuredHash = discussionField(row.structured_sha256, SHA256);
  const stance = nullable(row.stance, value => oneOf(value, ["LONG", "SHORT", "HOLD", "NO_TRADE"] as const));
  const objection = nullable(row.objection_level, value => oneOf(value, ["NONE", "MINOR", "MATERIAL", "BLOCKING"] as const));
  if ((role === "FINAL") !== (stance === null && objection === null) ||
      (role !== "FINAL" && (stance === null || objection === null))) throw new PayloadRefused();
  return { role, provider, stance, objection, accountId, requestId, structuredHash };
}

/** Exact browser envelope of P7 GET /api/v1/decisions. No invented opening/publication facts. */
export function decodeDiscussions(value: Json): DiscussionPage {
  const envelope = object(value, ["projection", "view"]);
  equal(envelope.projection, "private-discussion/v1");
  const view = object(envelope.view, ["source_entry_count", "source_tip_hash", "rows", "total"]);
  const sourceEntryCount = integer(view.source_entry_count);
  const sourceTipHash = discussionField(view.source_tip_hash, SHA256);
  const total = integer(view.total);
  const seen = new Set<string>();
  const rows = list(view.rows, 128).map(value => {
    const row = object(value, ["episode_id", "cycle_id", "symbol", "pack_ref", "opening", "decision"]);
    const episodeId = discussionField(row.episode_id, new RegExp(`^epi_${ID}$`));
    const cycleId = discussionField(row.cycle_id, new RegExp(`^cyc_${ID}$`));
    if (seen.has(episodeId)) throw new PayloadRefused();
    seen.add(episodeId);
    // Original brain_pack.PackSymbol is narrower than the market exchange symbol.
    const symbol = discussionField(row.symbol, /^[A-Z0-9]{2,32}$/);
    const packRef = discussionField(row.pack_ref, PACK);
    const opening = nullable(row.opening, discussionOpening);
    const result: Discussion = {
      episodeId, cycleId, symbol, packRef, decisionId: null, recordedUtcNs: null,
      book: null, kind: null, action: null, reason: null, source: null, votes: [],
      advisorVotes: [], finalVote: null,
      version: null, sourceRecordHash: null, opening, published: null,
      episodeOpenedRecordHash: null, finalCallRecordHash: null, finalOrigin: opening?.final_origin ?? null,
      blocking: [], relievedBy: null,
    };
    if (row.decision === null) return result;
    const decision = object(row.decision, ["source_record_hash", "at_utc_ns", "version", "decision_id", "mode", "book", "outcome", "published", "episode_opened_record_hash", "final_call_record_hash"], ["final_origin"]);
    result.sourceRecordHash = discussionField(decision.source_record_hash, SHA256);
    const version = count(decision.version, 3);
    if (version !== 1 && version !== 2 && version !== 3) throw new PayloadRefused();
    result.version = version;
    result.recordedUtcNs = integer(decision.at_utc_ns);
    result.decisionId = discussionField(decision.decision_id, new RegExp(`^dec_${ID}$`));
    result.finalOrigin = discussionFinalOrigin(decision.final_origin);
    if (version === 3) {
      equal(decision.mode, "EARLY"); equal(decision.book, null);
      result.published = discussionTiming(decision.published);
      result.episodeOpenedRecordHash = discussionField(decision.episode_opened_record_hash, SHA256);
      result.finalCallRecordHash = nullable(decision.final_call_record_hash, v => discussionField(v, SHA256));
    } else {
      for (const field of ["published", "episode_opened_record_hash", "final_call_record_hash"]) equal(decision[field], null);
      if (result.finalOrigin !== null) throw new PayloadRefused();
    }
    if (version === 1) {
      equal(decision.mode, "EARLY"); equal(decision.book, null); result.book = "HYPOTHETICAL";
    } else if (version === 2) {
      equal(decision.mode, null); result.book = oneOf(decision.book, ["PAPER", "SIMULATION"] as const);
    }
    if (result.episodeOpenedRecordHash !== (opening?.source_record_hash ?? null) || !sameDiscussionOrigin(result.finalOrigin, opening?.final_origin ?? null)) throw new PayloadRefused();
    const outcome = object(decision.outcome, ["pack_ref", "symbol", "kind", "action", "source", "reason", "final", "votes", "blocking", "relieved_by"]);
    equal(outcome.pack_ref, packRef); equal(outcome.symbol, symbol);
    result.kind = oneOf(outcome.kind, ["DECIDED", "NO_DECISION"] as const);
    result.action = nullable(outcome.action, value => oneOf(value, ["ENTER_LONG", "ENTER_SHORT", "NO_TRADE"] as const));
    result.source = nullable(outcome.source, value => oneOf(value, ["FINAL", "SYSTEM"] as const));
    result.reason = nullable(outcome.reason, value => oneOf(value, ["AI_UNAVAILABLE", "MALFORMED_AI_RESPONSE", "LATE", "STALE_MOVED"] as const));
    const final = nullable(outcome.final, vote);
    // Original tuple fields have no row-count cap. The shared parser/HTTP frame
    // bounds their allocation; do not drop valid counted votes at an invented128.
    if (!Array.isArray(outcome.votes) || !Array.isArray(outcome.blocking)) throw new PayloadRefused();
    const votes = outcome.votes.map(vote);
    const blocking = outcome.blocking.map(value => discussionField(value, new RegExp(`^req_${ID}$`)));
    const relieved = nullable(outcome.relieved_by, value => discussionField(value, new RegExp(`^req_${ID}$`)));
    if ((final !== null && final.role !== "FINAL") || votes.some(value => value.role === "FINAL") ||
        (version === 3 && final !== null && result.finalCallRecordHash === null)) throw new PayloadRefused();
    if (result.kind === "NO_DECISION") {
      if (result.action !== null || result.source !== null || final !== null || result.reason === null ||
          votes.length > 0 || blocking.length > 0 || relieved !== null) throw new PayloadRefused();
    } else if (result.action === null || result.source === null || final === null || result.reason !== null ||
      ((blocking.length > 0 && relieved === null) !== (result.source === "SYSTEM")) ||
      (result.source === "SYSTEM" && result.action !== "NO_TRADE")) throw new PayloadRefused();
    result.votes = final === null ? votes : [...votes, final];
    result.advisorVotes = votes; result.finalVote = final;
    result.blocking = blocking; result.relievedBy = relieved;
    return result;
  });
  if (BigInt(rows.length) > total || total > sourceEntryCount || (rows.length === 0 && total !== 0n)) throw new PayloadRefused();
  return { sourceEntryCount, sourceTipHash, total, rows };
}

/** Source order is physical increasing order, regardless of movement in UTC. */
export function latestDiscussion(page: DiscussionPage | null): Discussion | undefined { return page?.rows.at(-1); }

export interface MarketObservation {
  value: ExactDecimal;
  sourceAgeMs: bigint;
}
export interface MarketRow {
  symbol: string;
  venue: string;
  quote: string;
  quality: string;
  qualityAgeMs: bigint;
  reasons: readonly string[];
  mark: MarketObservation | null;
  last: MarketObservation | null;
  change: ExactDecimal | null;
  volume: ExactDecimal | null;
  funding: ExactDecimal | null;
  nextFundingMs: bigint | null;
}
export interface MarketPage {
  revision: bigint;
  asOfMonoNs: bigint;
  rows: readonly MarketRow[];
  nextAfter: string | null;
}
export interface ChartCandle {
  openMs: bigint;
  closeMs: bigint;
  open: ExactDecimal;
  high: ExactDecimal;
  low: ExactDecimal;
  close: ExactDecimal;
  volume: ExactDecimal;
  closed: boolean;
}
export interface MarketDetail {
  symbol: string;
  row: MarketRow;
  selection: string;
  candles: readonly ChartCandle[];
  candleAgeMs: bigint | null;
}

function receiptAge(value: Json | undefined, now: bigint): bigint {
  const receipt = integer(value);
  if (receipt > now) throw new PayloadRefused();
  return (now - receipt + 999_999n) / 1_000_000n;
}
function matchingSymbol(value: Json | undefined, symbol: string): void { equal(value, symbol); }

function marketRow(value: Json | undefined, now: bigint): MarketRow | null {
  const row = object(value, ["record", "snapshot", "verdict", "ticker24h"]);
  const record = object(row.record, ["symbol", "pair", "venue", "contract_type_raw", "status_raw", "underlying_raw", "base_asset", "quote_asset", "margin_asset", "tick_size", "step_size", "min_price", "max_price", "contract_size", "delivery_ms", "onboard_ms", "percent_price_up", "percent_price_down", "min_notional", "contract_value"]);
  const symbol = exchangeSymbol(record.symbol);
  const venue = oneOf(record.venue, ["USD_M", "COIN_M", "BYBIT_LINEAR", "OKX_SWAP", "KRAKEN_PF"] as const);
  const quote = text(record.quote_asset, 32);
  const margin = text(record.margin_asset, 32);
  for (const field of ["pair", "base_asset", "contract_type_raw", "status_raw", "underlying_raw"]) text(record[field], 128);
  for (const field of ["tick_size", "step_size", "min_price", "max_price"]) decimal(record[field]);
  for (const field of ["contract_size", "percent_price_up", "percent_price_down", "min_notional", "contract_value"]) nullable(record[field], decimal);
  for (const field of ["delivery_ms", "onboard_ms"]) nullable(record[field], integer);
  const verdict = object(row.verdict, ["symbol", "family", "session_group", "state", "own_state", "excluded", "provisional", "inputs", "reasons", "gate_open", "ntc_codes", "as_of_mono_ns", "book_judged"]);
  matchingSymbol(verdict.symbol, symbol);
  const family = text(verdict.family, 64);
  const quality = oneOf(verdict.state, ["FRESH", "QUIET", "LAGGING", "STALE", "GAP", "DESYNC", "CROSSED", "INVALID", "DISCONNECTED", "UNKNOWN"] as const);
  text(verdict.own_state, 64); text(verdict.session_group, 64);
  for (const field of ["excluded", "provisional", "gate_open", "book_judged"]) flag(verdict[field]);
  const qualityAgeMs = receiptAge(verdict.as_of_mono_ns, now);
  list(verdict.inputs, 64); list(verdict.reasons, 128);
  const reasons = list(verdict.ntc_codes, 128).map(value => text(value, 128));
  const result: MarketRow = { symbol, venue, quote, quality, qualityAgeMs, reasons, mark: null, last: null, change: null, volume: null, funding: null, nextFundingMs: null };
  const snapshot = object(row.snapshot, ["record", "top", "top_received_mono_ns", "top_throttled", "mark", "mark_received_mono_ns", "session", "session_received_mono_ns", "book_state", "book_last_update_id"]);
  const snapshotRecord = object(snapshot.record, Object.keys(record));
  matchingSymbol(snapshotRecord.symbol, symbol); equal(snapshotRecord.venue, venue);
  flag(snapshot.top_throttled); text(snapshot.book_state, 64); nullable(snapshot.book_last_update_id, integer);
  for (const [part, reading] of [["top", "top_received_mono_ns"], ["mark", "mark_received_mono_ns"], ["session", "session_received_mono_ns"]] as const) {
    if ((snapshot[part] === null) !== (snapshot[reading] === null)) throw new PayloadRefused();
    if (snapshot[reading] !== null) receiptAge(snapshot[reading], now);
  }
  if (snapshot.mark !== null) {
    const mark = object(snapshot.mark, ["symbol", "mark", "index", "next_funding_ms", "event_ms", "source", "estimated_settle", "funding_rate", "venue_tag"]);
    matchingSymbol(mark.symbol, symbol);
    result.mark = { value: decimal(mark.mark), sourceAgeMs: receiptAge(snapshot.mark_received_mono_ns, now) };
    decimal(mark.index); integer(mark.event_ms); oneOf(mark.source, ["REST", "STREAM"] as const);
    nullable(mark.estimated_settle, decimal); nullable(mark.venue_tag, integer);
    result.funding = nullable(mark.funding_rate, decimal);
    result.nextFundingMs = integer(mark.next_funding_ms);
  }
  if (row.ticker24h !== null) {
    const observed = object(row.ticker24h, ["ticker", "received_mono_ns", "source", "connection", "generation"]);
    const ticker = object(observed.ticker, ["symbol", "event_ms", "price_change", "price_change_percent", "weighted_average_price", "last_price", "last_quantity", "open_price", "high_price", "low_price", "volume", "counter_volume", "open_time_ms", "close_time_ms", "first_trade_id", "last_trade_id", "trade_count", "pair", "venue_tag", "venue", "volume_unit"]);
    matchingSymbol(ticker.symbol, symbol); equal(ticker.venue, venue);
    for (const field of ["price_change", "weighted_average_price", "last_quantity", "open_price", "high_price", "low_price", "volume"]) decimal(ticker[field]);
    for (const field of ["open_time_ms", "close_time_ms", "first_trade_id", "last_trade_id", "trade_count"]) integer(ticker[field]);
    nullable(ticker.event_ms, integer); nullable(ticker.venue_tag, integer); nullable(ticker.pair, value => text(value, 128));
    equal(ticker.volume_unit, "BASE_QUOTE");
    result.last = { value: decimal(ticker.last_price), sourceAgeMs: receiptAge(observed.received_mono_ns, now) };
    result.change = decimal(ticker.price_change_percent); result.volume = decimal(ticker.counter_volume);
    oneOf(observed.source, ["REST", "STREAM"] as const); nullable(observed.connection, value => text(value, 256)); nullable(observed.generation, integer);
  }
  // The approved current UI scope excludes inverse, dated and non-USDT/USDC products.
  return venue !== "COIN_M" && family === "CRYPTO_PERPETUAL" &&
    ["USDT", "USDC"].includes(quote) && ["USDT", "USDC"].includes(margin) ? result : null;
}

/** P6 source-owned market universe envelope; monotonic ages stay in the source clock domain. */
export function decodeMarketPage(value: Json): MarketPage {
  const reply = object(value, ["v", "request_id", "verb", "page"]);
  equal(reply.v, 1); equal(reply.request_id, "http"); equal(reply.verb, "trade.universe");
  const page = object(reply.page, ["as_of_mono_ns", "revision", "rows", "next_after"]);
  const asOfMonoNs = integer(page.as_of_mono_ns);
  const revision = integer(page.revision);
  const rows: MarketRow[] = [];
  const seen = new Set<string>();
  for (const raw of list(page.rows, 64)) {
    const row = marketRow(raw, asOfMonoNs);
    if (row !== null) {
      if (seen.has(row.symbol)) throw new PayloadRefused();
      seen.add(row.symbol); rows.push(row);
    }
  }
  return { asOfMonoNs, revision, rows, nextAfter: nullable(page.next_after, exchangeSymbol) };
}

function candle(value: Json, symbol: string, closed: boolean): ChartCandle {
  const bar = object(value, ["symbol", "timeframe", "kind", "source", "open_time_ms", "close_time_ms", "open", "high", "low", "close", "volume", "quote_volume", "trades", "taker_buy_volume", "taker_buy_quote_volume", "closed"]);
  matchingSymbol(bar.symbol, symbol); equal(bar.timeframe, "1m"); equal(bar.kind, "TRADE"); equal(bar.closed, closed);
  text(bar.source, 64); integer(bar.trades);
  for (const field of ["quote_volume", "taker_buy_volume", "taker_buy_quote_volume"]) decimal(bar[field]);
  const openMs = integer(bar.open_time_ms), closeMs = integer(bar.close_time_ms);
  if (openMs % 60_000n !== 0n || closeMs !== openMs + 59_999n) throw new PayloadRefused();
  return { openMs, closeMs, open: decimal(bar.open), high: decimal(bar.high), low: decimal(bar.low), close: decimal(bar.close), volume: decimal(bar.volume), closed };
}

export function decodeMarketDetail(value: Json, symbol: string): MarketDetail | null {
  exchangeSymbol(symbol);
  const reply = object(value, ["v", "request_id", "verb", "symbol", "detail"]);
  equal(reply.v, 1); equal(reply.request_id, "http"); equal(reply.verb, "trade.detail"); equal(reply.symbol, symbol);
  if (reply.detail === null) return null;
  const detail = object(reply.detail, ["as_of_mono_ns", "selection", "record", "snapshot", "verdict", "ticker24h", "open_interest", "book", "book_verified_mono_ns", "closed_candles", "forming_candle", "candle_observed_mono_ns", "forming_received_mono_ns", "recent_trades"]);
  const now = integer(detail.as_of_mono_ns);
  const row = marketRow({ record: detail.record!, snapshot: detail.snapshot!, verdict: detail.verdict!, ticker24h: detail.ticker24h! }, now);
  if (row === null || row.symbol !== symbol) throw new PayloadRefused();
  const selection = oneOf(detail.selection, ["SELECTED", "CAPACITY", "NOT_SELECTED"] as const);
  for (const field of ["book_verified_mono_ns", "candle_observed_mono_ns", "forming_received_mono_ns"]) nullable(detail[field], value => receiptAge(value, now));
  list(detail.recent_trades, 50);
  const candles = list(detail.closed_candles, 120).map(value => candle(value, symbol, true));
  if (detail.forming_candle !== null) candles.push(candle(detail.forming_candle!, symbol, false));
  if (candles.some((bar, index) => index > 0 && bar.openMs <= candles[index - 1]!.openMs)) throw new PayloadRefused();
  const candleAgeMs = nullable(detail.forming_candle === null ? detail.candle_observed_mono_ns : detail.forming_received_mono_ns, value => receiptAge(value, now));
  return { symbol, row, selection, candles, candleAgeMs };
}
