import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { parseJson, PayloadRefused, decodeDiscussions, decodeFrame, advance, emptyStream, PortalReadClient, decodeMarketPage, decodeMarketDetail, readTiming, transportBoundMs, displayAgeMs, freshnessStatus, expiryDelayMs, PortalStream } from "../.build/contracts.mjs";
import { accountQuery, accountQueryHash, accountPath, decodeAccount, accountObservationAgeMs } from "../.build/contracts.mjs";
import { exchangeSymbol, text } from "../.build/contracts.mjs";
import { learningQuery, learningPath, decodeLearning } from "../.build/contracts.mjs";
import { learningSourceMarkup } from "../.build/contracts.mjs";
import { recoveryHistoryAppend, recoveryHistoryPrevious, recoveryNavigationMarkup, recoveryQuery, recoveryPath, decodeRecovery, recoverySourceMarkup } from "../.build/contracts.mjs";
import { latestDiscussion, discussionMarkup } from "../.build/contracts.mjs";
import { systemStatusPath, decodeSystemStatus, systemStatusMarkup, systemStatusPanelMarkup } from "../.build/contracts.mjs";
import { libraryQuery, libraryFilters, libraryFreshQuery, libraryHistoryQuery, libraryReferenceQuery, libraryPath, libraryCursorToken, decodeLibrary, LibraryRequestLimitError, libraryMarkup, libraryPanelMarkup } from "../.build/contracts.mjs";

import { promotionHistoryAppend, promotionNavigationMarkup, promotionQuery, promotionPath, promotionCursorToken, promotionPinnedQuery, decodePromotion, PromotionRequestLimitError, promotionMarkup, promotionPanelMarkup } from "../.build/contracts.mjs";

const journalWaitSource = readFileSync(new URL("../../../tests/support/journal_wait.py", import.meta.url), "utf8");
const journalWait = /FUNCTIONAL_JOURNAL_WAIT_MS:\s*Final\s*=\s*([0-9_]+)/.exec(journalWaitSource);
assert.notEqual(journalWait, null);
const FUNCTIONAL_JOURNAL_WAIT_MS = Number(journalWait[1].replaceAll("_", ""));

test("original int64 nanoseconds retain their exact value", () => {
  assert.equal(parseJson('{"at_utc_ns":9007199254740993}').at_utc_ns, 9007199254740993n);
});
test("duplicate keys are refused at every depth", () => {
  for (const source of ['{"v":1,"v":1}', '{"a":{"x":0,"x":1}}', '{"__proto__":{},"__proto__":{}}']) assert.throws(() => parseJson(source), PayloadRefused);
});
test("JSON numbers cannot smuggle financial binary floats or overflow", () => {
  for (const source of ["1.5", "1e4", "NaN", "Infinity", "9223372036854775808", "-0", "01", "[1,]", '{"x":1,}']) assert.throws(() => parseJson(source), PayloadRefused);
  assert.equal(parseJson('"1.5"'), "1.5");
});
test("null, false and a known zero remain distinct", () => {
  assert.deepEqual(parseJson('[null,false,0]'), [null, false, 0]);
});
test("payload and nesting bounds refuse before consumer rendering", () => {
  assert.throws(() => parseJson('"' + "x".repeat(262_144) + '"'), PayloadRefused);
  assert.throws(() => parseJson("[".repeat(34) + "0" + "]".repeat(34)), PayloadRefused);
  assert.throws(() => parseJson('"\\ud800"'), PayloadRefused);
});
const encode = value => JSON.stringify(value);
const hello = () => decodeFrame(encode({ v: 1, kind: "hello", topic: "stream", seq: 7, as_of_ms: 0, epoch: "sourceA", topics: ["account"] }));
const snapshot = seq => decodeFrame(encode({ v: 1, kind: "snapshot", topic: "account", seq, as_of_ms: 0, rows: [] }));
const delta = seq => decodeFrame(encode({ v: 1, kind: "delta", topic: "account", seq, as_of_ms: 0, rows: [[["id", "owned-row"]]] }));

test("first frame must be hello and event id binds original epoch and sequence", () => {
  assert.throws(() => advance(emptyStream(), snapshot(7), "sourceA.7"), PayloadRefused);
  assert.throws(() => advance(emptyStream(), hello(), "sourceB.7"), PayloadRefused);
  const state = advance(emptyStream(), hello(), "sourceA.7");
  assert.equal(state.epoch, "sourceA"); assert.equal(state.seq, 7n); assert.equal(state.ready.size, 0);
});
test("fresh snapshot precedes every delta, including after a resync", () => {
  let state = advance(emptyStream(), hello(), "sourceA.7");
  assert.throws(() => advance(state, delta(8), "sourceA.8"), PayloadRefused);
  state = advance(state, snapshot(8), "sourceA.8");
  state = advance(state, delta(9), "sourceA.9");
  assert.ok(state.ready.has("account"));
  const resync = decodeFrame(encode({ v: 1, kind: "resync", topic: "account", seq: 10, as_of_ms: 0, reason: "SOURCE_RESTARTED" }));
  state = advance(state, resync, "sourceA.10");
  assert.equal(state.ready.size, 0);
  assert.throws(() => advance(state, delta(11), "sourceA.11"), PayloadRefused);
});
test("duplicate, skipped, reversed and second hello frames cannot advance a stream", () => {
  const state = advance(emptyStream(), hello(), "sourceA.7");
  for (const seq of [6, 7, 9]) assert.throws(() => advance(state, snapshot(seq), `sourceA.${seq}`), PayloadRefused);
  assert.throws(() => advance(state, hello(), "sourceA.7"), PayloadRefused);
});
test("stream rows have unique fields and reject unknown wire keys", () => {
  assert.throws(() => decodeFrame(encode({ v: 1, kind: "snapshot", topic: "account", seq: 8, as_of_ms: 0, rows: [[["balance", "1"], ["balance", "2"]]] })), PayloadRefused);
  assert.throws(() => decodeFrame(encode({ v: 1, kind: "heartbeat", topic: "stream", seq: 8, as_of_ms: 0, extra: true })), PayloadRefused);
});
test("a new epoch starts with no ready topic from the old connection", () => {
  let old = advance(emptyStream(), hello(), "sourceA.7");
  old = advance(old, snapshot(8), "sourceA.8");
  const restarted = decodeFrame(encode({ v: 1, kind: "hello", topic: "stream", seq: 1, as_of_ms: 0, epoch: "sourceB", topics: ["account"] }));
  const state = advance(emptyStream(), restarted, "sourceB.1");
  assert.equal(old.ready.size, 1); assert.equal(state.ready.size, 0);
});
function discussionEnvelope() {
  return { projection: "private-discussion/v1", view: {
    source_entry_count: 1, source_tip_hash: "a".repeat(64), total: 1, rows: [{
      episode_id: "epi_" + "0".repeat(26), cycle_id: "cyc_" + "0".repeat(26), symbol: "BTCUSDT", pack_ref: "pk_" + "0".repeat(16), opening: null,
      decision: { source_record_hash: "b".repeat(64), at_utc_ns: 1, version: 2, decision_id: "dec_" + "0".repeat(26), mode: null, book: "PAPER", published: null, episode_opened_record_hash: null, final_call_record_hash: null,
        outcome: { pack_ref: "pk_" + "0".repeat(16), symbol: "BTCUSDT", kind: "NO_DECISION", action: null, source: null, reason: "AI_UNAVAILABLE", final: null, votes: [], blocking: [], relieved_by: null },
      },
    }],
  } };
}
test("a valid empty journal is distinct from an unavailable or inconsistent journal", () => {
  const value = { projection: "private-discussion/v1", view: { source_entry_count: 0, source_tip_hash: "a".repeat(64), total: 0, rows: [] } };
  assert.equal(decodeDiscussions(parseJson(encode(value))).rows.length, 0);
  value.view.total = 1;
  assert.throws(() => decodeDiscussions(parseJson(encode(value))), PayloadRefused);
});
test("PAPER legacy NO_DECISION stays PAPER and never becomes a filled trade", () => {
  const view = decodeDiscussions(parseJson(encode(discussionEnvelope())));
  assert.equal(view.rows[0].book, "PAPER");
  assert.equal(view.rows[0].kind, "NO_DECISION");
  assert.equal(view.rows[0].action, null);
  assert.equal(view.rows[0].source, null);
});
test("scope mismatch, fabricated publication and a LIVE legacy book are refused", () => {
  const scope = discussionEnvelope(); scope.view.rows[0].decision.outcome.symbol = "ETHUSDT";
  const publication = discussionEnvelope(); publication.view.rows[0].decision.published = true;
  const live = discussionEnvelope(); live.view.rows[0].decision.book = "LIVE";
  for (const value of [scope, publication, live]) assert.throws(() => decodeDiscussions(parseJson(encode(value))), PayloadRefused);
});

// Source monotonic readings and browser readings deliberately have unrelated origins.
function marketSource({ verdictNs = 18_000_000_000, markNs = 19_999_000_000 } = {}) {
  const record = {
    symbol: "BTCUSDT", pair: "BTCUSDT", venue: "USD_M", contract_type_raw: "PERPETUAL",
    status_raw: "TRADING", underlying_raw: "COIN", base_asset: "BTC", quote_asset: "USDT", margin_asset: "USDT",
    tick_size: "0.1", step_size: "0.001", min_price: "0", max_price: "0", contract_size: null,
    delivery_ms: null, onboard_ms: null, percent_price_up: null, percent_price_down: null,
    min_notional: null, contract_value: null,
  };
  const mark = { symbol: "BTCUSDT", mark: "16", index: "16", next_funding_ms: 28_800_000,
    event_ms: 0, source: "STREAM", estimated_settle: null, funding_rate: "0", venue_tag: null };
  return {
    record,
    snapshot: { record, top: null, top_received_mono_ns: null, top_throttled: false, mark,
      mark_received_mono_ns: markNs, session: null, session_received_mono_ns: null,
      book_state: "EMPTY", book_last_update_id: null },
    verdict: { symbol: "BTCUSDT", family: "CRYPTO_PERPETUAL", session_group: "NONE", state: "FRESH", own_state: "FRESH",
      excluded: false, provisional: false, inputs: [], reasons: [], gate_open: false, ntc_codes: [],
      as_of_mono_ns: verdictNs, book_judged: false },
    ticker24h: null,
  };
}
function marketReply(options) {
  return { v: 1, request_id: "http", verb: "trade.universe", page: {
    as_of_mono_ns: 20_000_000_000, revision: 1, rows: [marketSource(options)], next_after: null,
  } };
}
function detailReply() {
  const bar = (open, closed) => ({ symbol: "BTCUSDT", timeframe: "1m", kind: "TRADE", source: "STREAM",
    open_time_ms: open, close_time_ms: open + 59_999, open: "16", high: "17", low: "15", close: "16",
    volume: "1", quote_volume: "16", trades: 1, taker_buy_volume: "0", taker_buy_quote_volume: "0", closed });
  return { v: 1, request_id: "http", verb: "trade.detail", symbol: "BTCUSDT", detail: {
    as_of_mono_ns: 20_000_000_000, selection: "SELECTED", ...marketSource(),
    open_interest: null, book: null, book_verified_mono_ns: null,
    closed_candles: [bar(0, true)], forming_candle: bar(60_000, false),
    candle_observed_mono_ns: 18_000_000_000, forming_received_mono_ns: 19_000_000_000, recent_trades: [],
  } };
}
test("an HTTP read retains request start through complete body/decode instead of starting age at publication", async () => {
  let browserNow = 300;
  const client = new PortalReadClient(5_000, {
    now: () => browserNow,
    fetch: async input => {
      assert.equal(input, "/api/v1/market/symbols?limit=64");
      const body = new ReadableStream({ start(controller) {
        browserNow = 3_700;
        controller.enqueue(new TextEncoder().encode(encode(marketReply())));
        controller.close();
      } });
      return new Response(body, { status: 200, headers: { "content-type": "application/json" } });
    },
  });
  const read = await client.markets();
  assert.deepEqual(read.timing, { startedMonoMs: 300, receivedMonoMs: 3_700 });
  assert.equal(read.value.rows[0].mark.value, "16");
  // Independent publication is 100 ms after receipt; a later label tick cannot
  // discard the 3,400 ms already spent inside the request.
  const age = displayAgeMs(read.value.rows[0].mark.sourceAgeMs, read.timing, 3_800, true);
  assert.equal(age, 3_501n);
  assert.equal(freshnessStatus(age), "stale");
});
test("the original verdict age survives a fast HTTP read and cannot present an old FRESH verdict as current", () => {
  const page = decodeMarketPage(parseJson(encode(marketReply({ verdictNs: 15_500_000_000 }))));
  assert.equal(page.rows[0].quality, "FRESH");
  assert.equal(page.rows[0].qualityAgeMs, 4_500n);
  assert.equal(displayAgeMs(page.rows[0].qualityAgeMs, readTiming(200, 205), 210, true), 4_510n);
  assert.equal(freshnessStatus(displayAgeMs(page.rows[0].qualityAgeMs, readTiming(200, 205), 210, true)), "stale");
});
test("fractional source, HTTP and publication intervals round conservatively at the existing stale boundary", () => {
  const page = decodeMarketPage(parseJson(encode(marketReply({ markNs: 17_002_000_000 }))));
  const timing = readTiming(100.25, 100.5);
  assert.equal(transportBoundMs(timing), 1n);
  const age = displayAgeMs(page.rows[0].mark.sourceAgeMs, timing, 100.75, true);
  assert.equal(age, 3_000n);
  assert.equal(freshnessStatus(age), "stale");
  const fractionalSource = decodeMarketPage(parseJson(encode(marketReply({ markNs: 19_999_999_999 }))));
  assert.equal(fractionalSource.rows[0].mark.sourceAgeMs, 1n);
});
test("forming candles age from their own receipt while closed history remains explicitly historical", () => {
  const detail = decodeMarketDetail(parseJson(encode(detailReply())), "BTCUSDT");
  assert.equal(detail.candleAgeMs, 1_000n);
  assert.equal(detail.candles[0].closed, true);
  assert.equal(detail.candles[1].closed, false);
  const timing = readTiming(40, 45);
  assert.equal(freshnessStatus(displayAgeMs(detail.candleAgeMs, timing, 50, true)), "fresh");
  assert.equal(freshnessStatus(displayAgeMs(detail.candleAgeMs, timing, 2_040, true)), "stale");
  assert.equal(freshnessStatus(displayAgeMs(detail.candleAgeMs, timing, 50, false)), "unknown");
  assert.equal(freshnessStatus(displayAgeMs(detail.candleAgeMs, timing, 8_000, true)), "stale");
  assert.equal(detail.candles[0].close, "16");
  assert.equal(detail.candles[0].closed, true);
});
test("a disconnect or regressed browser clock is UNKNOWN; reconnect does not refresh the source receipt", () => {
  const timing = readTiming(7, 10);
  assert.equal(displayAgeMs(1n, timing, 9, true), null);
  assert.equal(displayAgeMs(1n, timing, 11, false), null);
  assert.equal(freshnessStatus(displayAgeMs(1n, timing, 4_000, true)), "stale");
  assert.equal(expiryDelayMs(2_999n), 1);
  assert.equal(expiryDelayMs(3_000n), null);
  assert.equal(expiryDelayMs(null), null);
});

function deferred() {
  let resolve;
  const promise = new Promise(done => { resolve = done; });
  return { promise, resolve: () => resolve() };
}
const eventLoopTurn = () => new Promise(resolve => setImmediate(resolve));
function browserScope(fetcher) {
  const document = new EventTarget(); document.hidden = false;
  const window = new EventTarget();
  const values = { document, window, navigator: { onLine: true }, fetch: fetcher };
  const prior = new Map();
  for (const [name, value] of Object.entries(values)) {
    prior.set(name, Object.getOwnPropertyDescriptor(globalThis, name));
    Object.defineProperty(globalThis, name, { configurable: true, writable: true, value });
  }
  return { document, window, restore() {
    for (const [name, descriptor] of prior) {
      if (descriptor === undefined) delete globalThis[name];
      else Object.defineProperty(globalThis, name, descriptor);
    }
  } };
}
function streamEvent(frame, epoch = "sourceA") {
  return `id: ${epoch}.${frame.seq}\ndata: ${encode(frame)}\n\n`;
}
const streamHello = () => ({ v: 1, kind: "hello", topic: "stream", seq: 7, as_of_ms: 0, epoch: "sourceA", topics: ["account"] });
const streamSnapshot = () => ({ v: 1, kind: "snapshot", topic: "account", seq: 8, as_of_ms: 0, rows: [[["id", "original-snapshot"]]] });
const streamPolicy = { clientDeadMs: FUNCTIONAL_JOURNAL_WAIT_MS, reconnectDelaysMs: [FUNCTIONAL_JOURNAL_WAIT_MS] };

test("onFrame stop prevents connected and all later frames already buffered in the same chunk", { timeout: FUNCTIONAL_JOURNAL_WAIT_MS }, async () => {
  const cancelled = deferred(), frames = [], states = [];
  let signal;
  const body = new ReadableStream({
    start(controller) { controller.enqueue(new TextEncoder().encode(streamEvent(streamHello()) + streamEvent(streamSnapshot()))); },
    cancel() { cancelled.resolve(); },
  });
  const browser = browserScope(async (_input, init) => {
    signal = init.signal;
    return new Response(body, { headers: { "content-type": "text/event-stream" } });
  });
  const stream = new PortalStream({ topics: ["account"], policy: streamPolicy,
    onFrame(frame) { frames.push(frame.kind); stream.stop(); }, onState(state) { states.push(state); },
  });
  try {
    stream.start();
    await cancelled.promise;
    await eventLoopTurn();
    assert.deepEqual(frames, ["hello"]);
    assert.deepEqual(states, ["connecting", "stopped"]);
    assert.equal(signal.aborted, true);
    assert.equal(body.locked, false);
  } finally {
    stream.stop();
    await eventLoopTurn();
    browser.restore();
  }
});

test("a late buffered read from the old generation cannot publish into a restarted connection", { timeout: FUNCTIONAL_JOURNAL_WAIT_MS }, async () => {
  const oldConnected = deferred(), newConnected = deferred(), oldCancelled = deferred();
  const frames = [], states = [], bodies = [];
  let oldController, calls = 0, connectedCount = 0;
  const browser = browserScope(async (_input, init) => {
    const index = ++calls;
    const body = new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode(streamEvent(streamHello())));
        if (index === 1) oldController = controller;
        else init.signal.addEventListener("abort", () => { try { controller.close(); } catch { /* Already cancelled by the test's owner. */ } }, { once: true });
      },
      cancel() { if (index === 1) oldCancelled.resolve(); },
    });
    bodies.push(body);
    return new Response(body, { headers: { "content-type": "text/event-stream" } });
  });
  const stream = new PortalStream({ topics: ["account"], policy: streamPolicy,
    onFrame(frame) { frames.push(frame.kind); },
    onState(state) {
      states.push(state);
      if (state === "connected") {
        connectedCount += 1;
        if (connectedCount === 1) oldConnected.resolve();
        if (connectedCount === 2) newConnected.resolve();
      }
    },
  });
  try {
    stream.start();
    await oldConnected.promise;
    stream.stop(); stream.start();
    await newConnected.promise;
    // Same epoch/next sequence is valid DATA. The original connection identity,
    // rather than the payload's coincidentally valid seq, must reject this read.
    oldController.enqueue(new TextEncoder().encode(streamEvent(streamSnapshot())));
    await oldCancelled.promise;
    await eventLoopTurn();
    assert.deepEqual(frames, ["hello", "hello"]);
    assert.equal(connectedCount, 2);
    assert.equal(states.at(-1), "connected");
    assert.equal(bodies[0].locked, false);
  } finally {
    stream.stop();
    try { oldController?.close(); } catch { /* The deliberately abort-insensitive fixture was already cancelled. */ }
    await eventLoopTurn();
    browser.restore();
  }
  assert.equal(bodies[1].locked, false);
});

// Account fixture DATA follows the actual portal_account_wire.py field sets.
// Synthetic amounts below are contract inputs only; no fixture enters the UI bundle.
function wire(value, sorted = false) {
  if (typeof value === "bigint") return value.toString();
  if (value === null || typeof value !== "object") return JSON.stringify(value);
  if (Array.isArray(value)) return `[${value.map(item => wire(item, sorted)).join(",")}]`;
  const entries = Object.entries(value);
  if (sorted) entries.sort(([a], [b]) => a < b ? -1 : a > b ? 1 : 0);
  return `{${entries.map(([key, item]) => `${JSON.stringify(key)}:${wire(item, sorted)}`).join(",")}}`;
}
function nativeQuery(q, cursor = null) {
  return { v: 2, request_id: "http-account", verb: `account.${q.kind}`, book: "LIVE", venue_id: q.venue, from_ms: q.fromMs, to_ms: q.toMs, limit: q.limit, cursor };
}
function nativeQueryHash(q) {
  const { request_id: _request, cursor: _cursor, ...projection } = nativeQuery(q);
  return createHash("sha256").update(wire(projection, true)).digest("hex");
}
function accountFixture(q, { requested = null, next = null, venue = "BINANCE", segment = "USD_M", missing = [] } = {}) {
  const common = { book: "LIVE", venue_id: venue, venue: segment, observed_utc_ns: 9007199254740993n };
  const observations = {
    balances: { ...common, row_kind: "balance", snapshot_id: "native-snapshot", margin_asset: "XBT", wallet_balance: "9007199254740993.123456789", available_balance: null, unrealized_pnl: "0", exchange_time_ms: null, maker_fee: null, taker_fee: "0.0004", fee_tier: null },
    income: { ...common, row_kind: "income", income_id: "native-income", symbol: null, transaction_id: "native-transaction", income_type: "FUNDING_FEE", asset: "USDC", amount: "-0.00000001", event_time_ms: q.fromMs },
    fills: { ...common, row_kind: "fill", symbol: "BTC-USDT-SWAP", trade_id: "raw-trade", order_id: "raw-order", client_id: null, side: "BUY", qty: "0.01", price: "9007199254740993.1", commission: "0", commission_asset: "USDT", realized_pnl: "0.001", realized_pnl_asset: null, event_time_ms: q.fromMs, ownership: "UNMANAGED" },
    orders: { ...common, row_kind: "order", client_id: "raw-client", intent_id: "raw-intent", symbol: "PF_XBTUSD", order_id: null, algo_id: "raw-algo", kind: "CONDITIONAL", side: null, order_type: "STOP_MARKET", tif: null, qty: null, price: null, trigger: "99.1", reduce_only: true, close_position: null, state: "OBSERVED", cum_qty: "0", average_price: null, origin: "HUMAN", last_exchange_T: null },
  };
  return { projection: "private-account/v2", data: { v: 2, request_id: "http-account", verb: `account.${q.kind}`, query: nativeQuery(q, requested), as_of_utc_ns: 9007199256740994n, cut: { sequence: 100, row_hash: "a".repeat(64) }, rows: [observations[q.kind]], missing_venues: missing, next_cursor: next }, next_cursor: next === null ? null : Buffer.from(wire(next, true)).toString("base64url") };
}
function originalCursor(q, after = 90) {
  return { cut: { sequence: 100, row_hash: "a".repeat(64) }, query_sha256: nativeQueryHash(q), after_audit_seq: after, after_key: q.kind === "fills" ? ["LIVE", "BINANCE", "BTCUSDT", "raw-trade"] : ["native-row"] };
}
test("account query hash matches the native canonical field set, with exact int64 dates", async () => {
  const q = accountQuery("fills", "OKX", 9007199254740993n, 9007199254741993n);
  assert.equal(await accountQueryHash(q), nativeQueryHash(q));
  const url = new URL(accountPath(q), "https://portal.invalid");
  assert.equal(url.pathname, "/api/v2/account/fills");
  assert.equal(url.searchParams.get("from_ms"), "9007199254740993");
  assert.equal(url.searchParams.get("limit"), "64");
  assert.throws(() => accountQuery("income", null, 10n, 10n), PayloadRefused);
  assert.throws(() => accountQuery("orders", null, 0n, 1n), PayloadRefused);
});
test("all four native LIVE shapes preserve decimal strings, original assets and nullable fields", async () => {
  for (const kind of ["balances", "income", "fills", "orders"]) {
    const events = kind === "income" || kind === "fills";
    const q = accountQuery(kind, null, events ? 10n : null, events ? 1000n : null);
    const source = accountFixture(q);
    const page = await decodeAccount(parseJson(wire(source)), q);
    assert.equal(page.kind, "page");
    assert.equal(page.rows[0].observedUtcNs, 9007199254740993n);
    assert.equal(page.asOfUtcNs, 9007199256740994n);
    assert.equal(page.rows[0].fields["wallet_balance"], source.data.rows[0].wallet_balance);
    for (const [name, value] of Object.entries(source.data.rows[0])) {
      if (!["book", "row_kind", "venue_id", "venue", "observed_utc_ns"].includes(name)) {
        assert.equal(page.rows[0].fields[name], typeof value === "number" ? BigInt(value) : value);
      }
    }
    if (kind === "balances") { assert.equal(page.rows[0].fields.margin_asset, "XBT"); assert.equal(page.rows[0].fields.available_balance, null); }
    if (kind === "fills") assert.equal(page.rows[0].fields.realized_pnl_asset, null);
    if (kind === "orders") { assert.equal(page.rows[0].fields.close_position, null); assert.equal(page.rows[0].fields.reduce_only, true); }
  }
});
test("account replies reject wrong query, book, native segment, extra fields and event-window escape", async () => {
  const q = accountQuery("income", "BINANCE", 10n, 1000n);
  const cases = [];
  for (const mutate of [
    value => { value.data.query.venue_id = "OKX"; },
    value => { value.data.query.limit = 32; },
    value => { value.data.query.from_ms = 11; },
    value => { value.data.query.book = "PAPER"; },
    value => { value.data.rows[0].venue = "OKX_SWAP"; },
    value => { value.data.rows[0].event_time_ms = 1000; },
    value => { value.data.rows[0].amount = 1.5; },
    value => { value.data.rows[0].health = "READY"; },
    value => { value.data.request_id = "other-request"; },
  ]) { const value = accountFixture(q); mutate(value); cases.push(value); }
  for (const source of cases) await assert.rejects(async () => decodeAccount(parseJson(wire(source)), q), PayloadRefused);
});
test("native amount text rejects exponent, noncanonical zero/trailing zero and fabricated known-null asset", async () => {
  const q = accountQuery("balances", null);
  for (const amount of ["1e9", "0.10", "-0", "NaN", "01", "1."]) {
    const source = accountFixture(q); source.data.rows[0].wallet_balance = amount;
    await assert.rejects(decodeAccount(parseJson(wire(source)), q), PayloadRefused);
  }
  const fills = accountQuery("fills", null, 10n, 1000n), source = accountFixture(fills);
  source.data.rows[0].realized_pnl_asset = "USDT";
  await assert.rejects(decodeAccount(parseJson(wire(source)), fills), PayloadRefused);
});
test("the original cursor token is forwarded unchanged and reply binds its full query and original cut", async () => {
  const q = accountQuery("fills", null, 10n, 1000n);
  const firstCursor = originalCursor(q), first = accountFixture(q, { next: firstCursor });
  const page = await decodeAccount(parseJson(wire(first)), q);
  assert.equal(page.next.token, first.next_cursor);
  assert.equal(new URL(accountPath(q, page.next), "https://portal.invalid").searchParams.get("cursor"), first.next_cursor);
  const second = accountFixture(q, { requested: firstCursor, next: originalCursor(q, 80) });
  assert.equal((await decodeAccount(parseJson(wire(second)), q, page.next)).next.cursor.afterSequence, 80n);
  for (const mutate of [
    value => { value.data.cut.row_hash = "b".repeat(64); },
    value => { value.data.query.cursor.query_sha256 = "b".repeat(64); },
    value => { value.data.next_cursor.after_audit_seq = 90; },
    value => { value.data.next_cursor.query_sha256 = "c".repeat(64); },
  ]) {
    const source = structuredClone(second); mutate(source);
    await assert.rejects(decodeAccount(parseJson(wire(source)), q, page.next), PayloadRefused);
  }
  await assert.rejects(decodeAccount(parseJson(wire(second)), accountQuery("fills", "OKX", 10n, 1000n), page.next), PayloadRefused);
});
test("unknown sources and empty observations never turn into known zeros or a healthy account", async () => {
  const q = accountQuery("balances", null);
  const source = accountFixture(q, { missing: ["OKX", "KRAKEN"] });
  source.data.rows = [];
  const page = await decodeAccount(parseJson(wire(source)), q);
  assert.deepEqual(page.rows, []);
  assert.deepEqual(page.missingVenues, ["OKX", "KRAKEN"]);
  assert.equal(Object.hasOwn(page, "total"), false);
  source.data.missing_venues = ["OKX", "OKX"];
  await assert.rejects(decodeAccount(parseJson(wire(source)), q), PayloadRefused);
});
test("Store observation ages include source age plus whole RTT/local elapsed, and disconnect is unknown", async () => {
  const q = accountQuery("balances", null), page = await decodeAccount(parseJson(wire(accountFixture(q))), q);
  const timing = readTiming(17, 117.2);
  assert.equal(accountObservationAgeMs(page, page.rows[0], timing, 117.5, true), 105n);
  assert.equal(accountObservationAgeMs(page, page.rows[0], timing, 117.5, false), null);
  assert.equal(accountObservationAgeMs(page, page.rows[0], timing, 116, true), null);
  const future = { ...page.rows[0], observedUtcNs: page.asOfUtcNs + 1n };
  assert.equal(accountObservationAgeMs(page, future, timing, 117.5, true), null);
  assert.equal(freshnessStatus(accountObservationAgeMs(page, page.rows[0], timing, 3117.5, true)), "stale");
});
test("native cursor-changed/source-unavailable envelopes retain truthful HTTP failure states", async () => {
  const q = accountQuery("balances", null);
  for (const [status, detail, expected] of [[409, "CURSOR_CHANGED", "PAGE_CHANGED"], [503, "SOURCE_UNAVAILABLE", "UNAVAILABLE"], [413, "LIMIT", "LIMIT"]]) {
    const source = { projection: "private-account/v2", data: { v: 2, request_id: "http-account", verb: "refused", code: detail === "LIMIT" ? "LIMIT" : "UNAVAILABLE", detail }, next_cursor: null };
    const client = new PortalReadClient(5_000, { now: () => 10, fetch: async () => new Response(wire(source), { status, headers: { "content-type": "application/json" } }) });
    await assert.rejects(client.account(q), error => error.code === expected);
  }
});
test("a cancelled buffered account response cannot publish after a newer read", { timeout: FUNCTIONAL_JOURNAL_WAIT_MS }, async () => {
  const q = accountQuery("balances", null), source = accountFixture(q);
  const started = deferred(); let first, calls = 0;
  const client = new PortalReadClient(5_000, { now: () => 10, fetch: async () => {
    calls += 1;
    if (calls !== 1) return new Response(wire(source), { headers: { "content-type": "application/json" } });
    return new Response(new ReadableStream({ start(controller) { first = controller; }, pull() { started.resolve(); } }), { headers: { "content-type": "application/json" } });
  } });
  const old = client.account(q);
  const cancelled = assert.rejects(old, error => error.code === "CANCELLED");
  await started.promise;
  const current = await client.account(q);
  assert.equal(current.value.rows[0].fields.wallet_balance, "9007199254740993.123456789");
  first.enqueue(new TextEncoder().encode(wire(source))); first.close();
  await cancelled;
  assert.equal(calls, 2);
  client.cancel();
});

test("a legal native Unicode cursor over 4096 characters survives initial read, forwarding and continuation", async () => {
  const q = accountQuery("fills", "BINANCE", 10n, 1000n);
  const original = originalCursor(q);
  original.after_key = ["LIVE", "BINANCE", "币".repeat(64), "成".repeat(512)];
  // canonical_json is ASCII: native non-ASCII scalars are escaped before Base64.
  const nativeToken = value => Buffer.from(wire(value, true).replace(/[\u007f-\uffff]/g, character => `\\u${character.charCodeAt(0).toString(16).padStart(4, "0")}`)).toString("base64url");
  const first = accountFixture(q, { next: original });
  first.data.rows[0].symbol = original.after_key[2]; first.data.rows[0].trade_id = original.after_key[3];
  first.next_cursor = nativeToken(original);
  assert.ok(first.next_cursor.length > 4096 && first.next_cursor.length < 65536);
  const later = { ...original, after_audit_seq: 80 };
  const second = accountFixture(q, { requested: original, next: later });
  second.data.rows[0].symbol = original.after_key[2]; second.data.rows[0].trade_id = original.after_key[3];
  second.next_cursor = nativeToken(later);
  const requests = [];
  const client = new PortalReadClient(5_000, { now: () => 10, fetch: async input => {
    requests.push(new URL(input, "https://portal.invalid"));
    return new Response(wire(requests.length === 1 ? first : second), { headers: { "content-type": "application/json" } });
  } });
  const page = (await client.account(q)).value;
  assert.equal(page.next.token, first.next_cursor);
  const continuation = (await client.account(q, page.next)).value;
  assert.equal(requests[1].searchParams.get("cursor"), first.next_cursor);
  assert.deepEqual(continuation.cut, page.cut);
  assert.equal(continuation.next.cursor.queryHash, page.next.cursor.queryHash);
  assert.equal(continuation.rows[0].fields.trade_id, "成".repeat(512));
  const long = "x".repeat(4097);
  assert.equal(parseJson(JSON.stringify(long)), long);
  assert.throws(() => text(long), PayloadRefused); // Ordinary field default remains 4096.
  assert.equal(parseJson(JSON.stringify("x".repeat(65537))).length, 65537); // Native learning rationales can exceed the account-token bound.
  assert.throws(() => text("x".repeat(65537)), PayloadRefused);
});
test("the two-row 250/500ms age arithmetic requires a second scheduling pass before the parent tick", async () => {
  // This pure control proves the independent inputs/delays, not React effect rearming.
  // The actual effect/mutant case is specified in account-expiry-browser.md and is UNRUN.
  const q = accountQuery("balances", null), page = await decodeAccount(parseJson(wire(accountFixture(q))), q);
  const timing = readTiming(1000, 1000);
  const rows = [{ ...page.rows[0], observedUtcNs: page.asOfUtcNs - 2_750_000_000n }, { ...page.rows[0], observedUtcNs: page.asOfUtcNs - 2_500_000_000n }];
  const delays = now => rows.map(row => expiryDelayMs(accountObservationAgeMs(page, row, timing, now, true)));
  assert.deepEqual(delays(1000), [250, 500]);
  assert.deepEqual(delays(1250), [null, 250]);
  assert.deepEqual(delays(1500), [null, null]);
});
test("native Chinese market symbols survive universe, detail and pagination while discussions keep original PackSymbol", async () => {
  const symbol = "币安人生USDT";
  const replace = value => JSON.parse(encode(value).replaceAll('"BTCUSDT"', JSON.stringify(symbol)).replaceAll('"BTC"', '"币安人生"'));
  const initial = replace(marketReply()); initial.page.next_after = symbol;
  const detail = replace(detailReply());
  assert.equal(decodeMarketPage(parseJson(encode(initial))).rows[0].symbol, symbol);
  assert.equal(decodeMarketPage(parseJson(encode(initial))).nextAfter, symbol);
  assert.equal(decodeMarketDetail(parseJson(encode(detail)), symbol).symbol, symbol);
  assert.throws(() => decodeDiscussions(parseJson(encode(replace(discussionEnvelope())))), PayloadRefused);
  const requests = [];
  const client = new PortalReadClient(5_000, { now: () => 1, fetch: async input => {
    const url = new URL(input, "https://portal.invalid"); requests.push(url);
    const source = url.pathname.endsWith("snapshot") ? detail : url.searchParams.has("after") ? { ...initial, page: { ...initial.page, rows: [], next_after: null } } : initial;
    return new Response(encode(source), { headers: { "content-type": "application/json" } });
  } });
  const page = (await client.markets()).value;
  assert.equal((await client.markets(page.nextAfter, page.revision)).value.rows.length, 0);
  assert.equal((await client.detail(symbol)).value.symbol, symbol);
  assert.equal(requests[1].searchParams.get("after"), symbol);
  assert.equal(requests[2].searchParams.get("symbol"), symbol);
  assert.equal(exchangeSymbol("😀".repeat(64)), "😀".repeat(64));
  for (const invalid of ["btcusdt", "币安人生usdt", "ABC DEF", "AB\u0000", "AB\u200b", "A".repeat(65), "\ue000", "\u2028"]) {
    assert.throws(() => exchangeSymbol(invalid), PayloadRefused);
    await assert.rejects(client.detail(invalid), PayloadRefused);
  }
});

// Authored from portal_learning_wire.py and its original L0 model constructors.
// These are consumer codec controls; they establish neither native production nor Store joins.
const learningAudit = (sequence = 1) => ({ sequence, row_hash: "a".repeat(64), utc_ns: 100, database_name: "core.db" });
function learningRun(id = "1".repeat(64)) {
  return {
    run_id: id, revision: 1, proposal_id: null, lineage_id: "lineage-a", variant_ref: "variant-a", stage: "S0", status: "WAITING", before_sha256: null,
    stage_state: { prereg_hash: "a".repeat(64), policy_hash: "b".repeat(64), variant_ref: "variant-a", stage: "S0", m_state: null, entered_ns: 100, window_end_ns: null, evidence_digests: [] },
    audit: learningAudit(), preregistration: { schema_version: 1, lineage_id: "lineage-a", scope: { lineage_id: "lineage-a", family: "CRYPTO_PERPETUAL", regime_bucket: "UNKNOWN" }, before: "1E-8", after: "2E-8", policy_hash: "b".repeat(64), proposer: { kind: "CODE", provider: null, model: null, cli_version: null, episode_ref: null, actor_ref: "original-code" }, variants: ["variant-a"], pairing_key: { kind: "STUDY", ref: "original-study" }, book: "PAPER", registered_ns: 100, window_open_ns: 101 },
    prereg_sha256: "a".repeat(64), policy_sha256: "b".repeat(64), entry_sha256: null, operation_id: null, result_sha256: null,
    input_refs: [{ input_id: "input-a", source_event_id: null, source_sha256: null, original_refs: null, audit: learningAudit() }], evidence_refs: null,
    epoch: { lineage_id: "lineage-a", start_ns: 100, end_ns: 200, budget: { alpha: "1E-8", tests: 0, discoveries: 0 }, pending_run_id: null }, epoch_key: "epoch-a", epoch_revision: 1, epoch_audit: learningAudit(),
    window_close_ns: null, pending_actions: null, probation: null, rollback: null, admission: null, original_reason_codes: [], missing_reasons: ["BACKTEST_RESULT_UNAVAILABLE"], autopsy_ref: null, autopsy_reason: "EXACT_AUTOPSY_JOIN_UNAVAILABLE",
  };
}
function learningFixture(query = learningQuery(), runs = [learningRun()]) {
  return { projection: "private-learning/v2", data: {
    v: 2, request_id: "http-learning", verb: "learn.status", query: { after_run_id: query.afterRunId, gate_audit_highwater: query.gateAuditHighwater, limit: query.limit },
    page: { runs, next_cursor: runs.at(-1)?.run_id ?? query.afterRunId, has_more: false, scanned_count: runs.length, gate_audit_highwater: query.gateAuditHighwater ?? 1,
      captured_core_utc_ns: 9007199254740993n, adaptation_current: null, adaptation_current_pointer_audit: null, adaptation_current_control_event_audit: null, missing_reasons: [], source_payload_bytes: 4096, row_payload_budget_bytes: 262144, page_payload_budget_bytes: 1048576 },
  } };
}
const learningDecode = (source, query = learningQuery()) => decodeLearning(parseJson(wire(source)), query);
function currentEvent(kind = "GENESIS", rationale = "original rationale") {
  const body = { event_id: "chg_" + "0".repeat(26), sequence: 1, kind, control: { freeze: "HOLD", baseline_set_id: null, safe_holds: [], pins: [] }, ...(kind === "GENESIS" ? { manifest_hash: "c".repeat(64), after_config_version: 1 } : { command: { command_id: "original-human-command", rationale, target_set_id: null, confirmation_ref: null, change_ref: null } }) };
  return kind === "GENESIS" ? body : { ...body, authorization_audit_seq: 2, human_request: { event: structuredClone(body), target_set_id: null } };
}
function withCurrent(source, event = currentEvent()) {
  source.data.page.adaptation_current = { manifest: null, config_version: 1, event_sequence: 1, event_json: event, rule_versions: [] };
  source.data.page.adaptation_current_pointer_audit = learningAudit(9);
  source.data.page.adaptation_current_control_event_audit = learningAudit(10);
  return source;
}
test("learning retains original metadata, scientific Decimal text, null and the exact unavailable Autopsy join", () => {
  const page = learningDecode(withCurrent(learningFixture()));
  assert.equal(page.capturedCoreUtcNs, 9007199254740993n);
  assert.equal(page.runs[0].preregistration.before, "1E-8");
  assert.equal(page.runs[0].epoch.budget.alpha, "1E-8");
  assert.equal(page.runs[0].stage_state.m_state, null);
  assert.equal(page.runs[0].evidence_refs, null);
  assert.equal(page.runs[0].autopsy_ref, null);
  assert.equal(page.runs[0].autopsy_reason, "EXACT_AUTOPSY_JOIN_UNAVAILABLE");
  assert.equal(page.gateAuditHighwater, 1n);
  assert.equal(page.source.adaptation_current_pointer_audit.sequence, 9); // Current observations can be newer than the historical cut.
  assert.equal(page.adaptationCurrent.event_json.manifest_hash, "c".repeat(64));
  assert.equal(Object.hasOwn(page, "ready"), false);
});
test("learning continuation forwards the native run cursor/cut/limit exactly and rejects cross-query facts", async () => {
  const q = learningQuery("", null, 1), first = learningFixture(q); first.data.page.has_more = true;
  const requests = [];
  const nextQuery = learningQuery("1".repeat(64), 1n, 1), second = learningFixture(nextQuery, [learningRun("2".repeat(64))]);
  const client = new PortalReadClient(5_000, { now: () => 10, fetch: async input => {
    requests.push(new URL(input, "https://portal.invalid"));
    return new Response(wire(requests.length === 1 ? first : second), { headers: { "content-type": "application/json" } });
  } });
  const initial = (await client.learning(q)).value;
  const next = (await client.learning(learningQuery(initial.nextCursor, initial.gateAuditHighwater, initial.query.limit))).value;
  assert.equal(next.runs[0].run_id, "2".repeat(64));
  assert.deepEqual([...requests[1].searchParams], [["limit", "1"], ["after_run_id", initial.nextCursor], ["gate_audit_highwater", "1"]]);
  assert.equal(learningPath(nextQuery), requests[1].pathname + requests[1].search);
  for (const bad of [learningQuery("1".repeat(64), 2n, 1), learningQuery("1".repeat(64), 1n, 2)]) assert.throws(() => learningDecode(second, bad), PayloadRefused);
  assert.throws(() => learningQuery("1".repeat(64)), PayloadRefused);
  for (const limit of [0, 65, 1.5, "1"]) assert.throws(() => learningQuery("", null, limit), PayloadRefused);
});
test("learning refuses unknown/nested fields, missing original metadata, changed cuts and non-progressing pages", () => {
  const changes = [
    s => { s.data.page.runs[0].unknown = true; },
    s => { s.data.page.runs[0].preregistration.proposer.unknown = true; },
    s => { delete s.data.page.runs[0].autopsy_reason; },
    s => { s.data.page.runs[0].autopsy_reason = "AVAILABLE"; },
    s => { s.data.page.runs[0].audit.sequence = 2; },
    s => { s.data.page.runs[0].input_refs[0].audit.sequence = 2; },
    s => { s.data.page.runs[0].epoch_audit.sequence = 2; },
    s => { s.data.page.runs[0].run_id = "INVALID"; },
    s => { s.data.page.runs[0].preregistration.policy_hash = "INVALID"; },
    s => { s.data.page.runs[0].preregistration.policy_hash += "\n"; },
    s => { s.data.page.runs[0].preregistration.before = 1; },
    s => { s.data.page.runs[0].preregistration.before = "NaN"; },
    s => { s.data.page.runs[0].preregistration.before = "1E-31"; },
    s => { s.data.page.runs[0].preregistration.before = "1.0000000000000000000000000000000000000000"; },
    s => { s.data.page.runs[0].stage_state.evidence_digests = ["a".repeat(64)]; },
    s => { s.data.page.scanned_count = 0; },
    s => { s.data.page.next_cursor = "2".repeat(64); },
    s => { s.data.page.runs.push(structuredClone(s.data.page.runs[0])); s.data.page.scanned_count = 2; },
    s => { s.data.page.source_payload_bytes = 1048577; },
  ];
  for (const change of changes) { const source = learningFixture(); change(source); assert.throws(() => learningDecode(source), PayloadRefused); }
  const empty = learningFixture(learningQuery(), []); empty.data.page.has_more = true;
  assert.throws(() => learningDecode(empty), PayloadRefused);
});
test("current learning event shapes retain the exact HUMAN authorization/request join", () => {
  assert.equal(learningDecode(withCurrent(learningFixture(), currentEvent("FREEZE"))).adaptationCurrent.event_json.authorization_audit_seq, 2);
  for (const change of [
    e => { delete e.authorization_audit_seq; },
    e => { e.human_request.event.command.rationale = "different request"; },
    e => { e.operation_id = "extra"; },
    e => { e.command = null; },
    e => { e.control.safe_holds = ["z", "a"]; },
  ]) {
    const event = currentEvent("FREEZE"); change(event);
    assert.throws(() => learningDecode(withCurrent(learningFixture(), event)), PayloadRefused);
  }
  const event = currentEvent(); event.authorization_audit_seq = 2; event.human_request = null;
  assert.throws(() => learningDecode(withCurrent(learningFixture(), event)), PayloadRefused);
});
test("native learning rationales above the former 65536 parser bound and finite scientific measurements remain lossless", () => {
  const rationale = "original-" + "r".repeat(65_537);
  const source = withCurrent(learningFixture(), currentEvent("FREEZE", rationale));
  const rollback = { change_ref: "original-change", policy_hash: "d".repeat(64), rows: Array.from({ length: 10 }, (_, index) => ({ trigger: `RB${index + 1}`, status: "NOT_APPLICABLE", action: "NONE", scope: "NONE", measured: index === 0 ? [["original finite measurement", "1E+9999"], ["unmeasured", null]] : [] })), component_action: "NONE", rollback_refs: [], revert_refs: [], pause_clock: false, raise_cost_model: false, missing: [], suspended: [] };
  source.data.page.runs[0].rollback = rollback;
  assert.ok(Buffer.byteLength(wire(source)) < 262_144);
  const page = learningDecode(source);
  assert.equal(page.adaptationCurrent.event_json.command.rationale, rationale);
  assert.equal(page.adaptationCurrent.event_json.human_request.event.command.rationale, rationale);
  assert.equal(page.runs[0].rollback.rows[0].measured[0][1], "1E+9999");
  assert.equal(page.runs[0].rollback.rows[0].measured[1][1], null);
  assert.throws(() => text(rationale), PayloadRefused); // Ordinary/native/account field limits were not widened.
  source.data.page.runs[0].rollback.rows[0].measured[0][1] = "Infinity";
  assert.throws(() => learningDecode(source), PayloadRefused);
});
test("the actual learning renderer strips hostile RefChange old/new while retaining exact numeric text and raw refs", () => {
  // Original RefChange.old/new are Ref (1..160 codepoints), not Decimal fields.
  const reference = { kind: "REF", slot: "ROUTING", lineage_id: null, old: "old-ref\u202e\u200b\u0007", new: '<script>alert("x")</script>\u2066\u200d\u0085' };
  const original = structuredClone(reference), markup = learningSourceMarkup(reference);
  assert.equal(/[\u202e\u200b\u0007\u2066\u200d\u0085]/u.test(markup), false);
  assert.ok(markup.includes('>old-ref</bdi>'));
  assert.ok(markup.includes('&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;'));
  assert.equal(markup.includes('<script>'), false); // React text escaping stays active.
  assert.deepEqual(reference, original); // Only rendered display text is stripped.
  const amounts = learningSourceMarkup({ old: "1E-8", new: "-9007199254740993.123456789", measured: [["native measurement", "1E+9999"]] });
  for (const exact of ["1E-8", "-9007199254740993.123456789", "1E+9999"]) assert.ok(amounts.includes(`>${exact}</bdi>`));
});
test("learning LIMIT is explicit and never causes an automatic retry or local truncation", async () => {
  let calls = 0;
  const refusal = { projection: "private-learning/v2", data: { v: 2, request_id: "http-learning", verb: "refused", code: "LIMIT", detail: "LIMIT" } };
  const client = new PortalReadClient(5_000, { now: () => 10, fetch: async () => { calls += 1; return new Response(wire(refusal), { status: 413, headers: { "content-type": "application/json" } }); } });
  await assert.rejects(client.learning(learningQuery()), error => error.code === "LIMIT");
  assert.equal(calls, 1);
});
test("cancelled learning reads cannot publish late bytes and share the original request lifetime", { timeout: FUNCTIONAL_JOURNAL_WAIT_MS }, async () => {
  const query = learningQuery(), source = learningFixture(query), started = deferred(); let first, calls = 0;
  const client = new PortalReadClient(5_000, { now: () => 10, fetch: async () => {
    calls += 1;
    if (calls !== 1) return new Response(wire(source), { headers: { "content-type": "application/json" } });
    return new Response(new ReadableStream({ start(controller) { first = controller; }, pull() { started.resolve(); } }), { headers: { "content-type": "application/json" } });
  } });
  const old = client.learning(query), cancelled = assert.rejects(old, error => error.code === "CANCELLED");
  await started.promise;
  const current = await client.learning(query);
  assert.equal(current.value.runs[0].run_id, "1".repeat(64));
  first.enqueue(new TextEncoder().encode(wire(source))); first.close(); await cancelled;
  assert.equal(displayAgeMs(0n, current.timing, 11.5, true), 2n);
  assert.equal(displayAgeMs(0n, current.timing, 11.5, false), null);
  assert.equal(current.value.runs[0].status, "WAITING"); // Local elapsed never reclassifies historical runs.
  assert.equal(calls, 2);
});

// Independent DATA follows the original recovery wire golden and _known native fixture.
// It is test input only; no financial fixture is shipped as a portal producer.
const RECOVERY_LARGE = 2n ** 80n + 17n;
const recoveryCut = () => ({ audit_sequence: 2n, row_hash: "a".repeat(64), outbox_sequence: 4n });
const nativeAscii = value => wire(value, true).replace(/[\u0080-\uffff]/g, c => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"));
const recoveryToken = cursor => Buffer.from(nativeAscii(cursor), "ascii").toString("base64url");
function recoveryObservation({ empty = false, unread = false } = {}) {
  if (unread) return { recovery_id: "unread", power: null, outage: null, publication_id: null, v: 1 };
  const window = { start_ms: RECOVERY_LARGE, end_ms: RECOVERY_LARGE + 1000n, precision_s: 10 };
  return {
    recovery_id: "opaque recovery", publication_id: "opaque publication", v: 1,
    power: { restart: { boot_class: "PROCESS_RESTART", window: structuredClone(window) }, crashes_in_hour: 2n ** 75n + 3n, unknown: [] },
    outage: { boot_class: "PROCESS_RESTART", window, nvme_wait_ms: null, container_start_ms: null,
      recovered_ms: RECOVERY_LARGE + 1100n, protected_ms: RECOVERY_LARGE + 1000n,
      gap_events: empty ? [] : [{ kind: "FUNDING", fact: { scope: { book: "PAPER", venue_id: "BINANCE", segment: "USD_M" }, key: null,
        transaction_id: "funding-opaque", income_type: "FUNDING_FEE", asset: "USDC", amount: "-0.000000000000000001", event_time_ms: RECOVERY_LARGE + 1001n } }],
      positions_before: null, positions_after: [] },
  };
}
function recoveryRow(observation = recoveryObservation(), outbox = 1, audit = 1) {
  return { outbox_sequence: outbox, event_id: "b".repeat(64), audit_sequence: audit, audit_row_hash: "c".repeat(64), audit_utc_ns: 90, outbox_utc_ns: 91,
    payload_sha256: createHash("sha256").update(nativeAscii(observation)).digest("hex"), observation };
}
function recoveryFixture(query = recoveryQuery(), { rows = [recoveryRow()], cut = recoveryCut(), next = null } = {}) {
  return { projection: "private-recovery/v2", data: { v: 2, request_id: "http-recovery", verb: "recovery.observations", book: "PAPER",
    query: { limit: query.limit, cursor: query.continuation?.cursor ?? null }, as_of_utc_ns: 9007199254740993n,
    cut, rows, next_cursor: next }, next_cursor: next === null ? null : recoveryToken(next) };
}
function recoveryRehash(source) {
  for (const row of source.data.rows) row.payload_sha256 = createHash("sha256").update(nativeAscii(row.observation)).digest("hex");
  return source;
}
const recoveryDecode = (source, query = recoveryQuery()) => decodeRecovery(parseJson(wire(source), "recovery-native"), query);
test("recovery-only integer parsing preserves native large counts while default int64 and malformed-token guards remain closed", async () => {
  const source = recoveryFixture();
  assert.throws(() => parseJson(wire(source)), PayloadRefused);
  const page = await recoveryDecode(source);
  assert.equal(page.rows[0].observation.outage.window.start_ms, 2n ** 80n + 17n);
  assert.equal(page.rows[0].observation.power.crashes_in_hour, 2n ** 75n + 3n);
  assert.equal(page.rows[0].observation.outage.gap_events[0].fact.amount, "-0.000000000000000001");
  assert.equal(page.asOfUtcNs, 9007199254740993n);
  assert.equal(parseJson("9223372036854775807"), 9223372036854775807n);
  for (const source of ["9223372036854775808", "-9223372036854775809"]) assert.throws(() => parseJson(source), PayloadRefused);
  for (const source of ["1.5", "1e4", "-0", "01", '{"v":1,"v":2}', "[".repeat(33) + "0" + "]".repeat(33)]) assert.throws(() => parseJson(source, "recovery-native"), PayloadRefused);
  assert.throws(() => parseJson("0", "other"), PayloadRefused);
});
test("recovery outer references retain int64 bounds even with native integers enabled", async () => {
  for (const change of [
    s => { s.data.as_of_utc_ns = 2n ** 63n; }, s => { s.data.cut.outbox_sequence = 2n ** 63n; },
    s => { s.data.cut.audit_sequence = 2n ** 63n; }, s => { s.data.rows[0].audit_utc_ns = 2n ** 63n; },
    s => { s.data.rows[0].outbox_utc_ns = -1n; }, s => { s.data.rows[0].audit_sequence = 2n ** 63n; },
    s => { s.data.rows[0].outbox_sequence = 2n ** 63n; },
  ]) { const source = recoveryFixture(); change(source); await assert.rejects(recoveryDecode(source), PayloadRefused); }
});
test("recovery retains opaque Unicode IDs and distinct null versus known empty facts without a producer identity fence", async () => {
  const original = recoveryObservation(); original.recovery_id = "opaque\u202e\u200b😀 recovery " + "ر".repeat(4097); original.publication_id = "different publication ID";
  const source = recoveryFixture(recoveryQuery(), { rows: [recoveryRow(original, 1, 2), recoveryRow(recoveryObservation({ empty: true }), 2, 1), recoveryRow(recoveryObservation({ unread: true }), 3, 1)] });
  const page = await recoveryDecode(source);
  assert.equal(page.rows[0].observation.recovery_id, original.recovery_id);
  assert.notEqual(page.rows[0].eventId, page.rows[0].observation.publication_id);
  assert.equal(page.rows[1].observation.outage.positions_before, null);
  assert.deepEqual(page.rows[1].observation.outage.positions_after, []);
  assert.deepEqual(page.rows[1].observation.outage.gap_events, []);
  assert.equal(page.rows[2].observation.power, null);
  assert.equal(page.rows[2].observation.outage, null);
  assert.equal(page.rows[2].observation.publication_id, null);
  // The original wire permits repeated opaque IDs/event hashes and non-increasing audit/UTC values.
  assert.equal(page.rows[0].eventId, page.rows[1].eventId);
  assert.equal(page.rows[0].auditSequence, 2n); assert.equal(page.rows[1].auditSequence, 1n);
});
test("native DEL-bearing recovery IDs hash with original ASCII escapes, remain raw, and are stripped only for display", async () => {
  // Explicit original canonical bytes; SHA independently calculated with Python stdlib hashlib.
  // Neither the subject encoder nor the generic fixture encoder supplies this oracle.
  const canonical = '{"outage":null,"power":null,"publication_id":"publication\\u007fID","recovery_id":"native\\u007fID","v":1}';
  const expectedHash = "e51fffb7a61474e3692cc956f4db5bd6324db5a399bfd78b236873b7b095369f";
  assert.equal(createHash("sha256").update(canonical, "ascii").digest("hex"), expectedHash);
  const observation = { recovery_id: "native\u007fID", power: null, outage: null, publication_id: "publication\u007fID", v: 1 };
  const row = { outbox_sequence: 1, event_id: "b".repeat(64), audit_sequence: 1, audit_row_hash: "c".repeat(64), audit_utc_ns: 90, outbox_utc_ns: 91, payload_sha256: expectedHash, observation };
  const page = await recoveryDecode(recoveryFixture(recoveryQuery(), { rows: [row] }));
  assert.equal(page.rows[0].observation.recovery_id, "native\u007fID");
  assert.equal(page.rows[0].observation.publication_id, "publication\u007fID");
  const markup = recoverySourceMarkup(page.rows[0].observation);
  assert.equal(markup.includes("\u007f"), false);
  assert.ok(markup.includes(">nativeID</bdi>")); assert.ok(markup.includes(">publicationID</bdi>"));
  assert.equal(page.rows[0].observation.recovery_id, observation.recovery_id);
});
test("recovery continuation preserves the original dual cut and opaque token while allowing an explicit smaller page size", async () => {
  const q = recoveryQuery(2), native = { cut: recoveryCut(), after_outbox_sequence: 2n, after_audit_sequence: 1n };
  const initial = recoveryFixture(q, { rows: [recoveryRow(recoveryObservation(), 1, 2), recoveryRow(recoveryObservation(), 2, 1)], next: native });
  const first = await recoveryDecode(initial, q), nextQuery = recoveryQuery(1, first.next);
  const second = recoveryFixture(nextQuery, { rows: [recoveryRow(recoveryObservation({ unread: true }), 3, 2)] });
  const requests = [], client = new PortalReadClient(5_000, { now: () => 10, fetch: async input => {
    requests.push(new URL(input, "https://portal.invalid")); return new Response(wire(second), { headers: { "content-type": "application/json" } });
  } });
  const next = (await client.recovery(nextQuery)).value;
  assert.equal(next.rows[0].outboxSequence, 3n);
  assert.deepEqual([...requests[0].searchParams], [["limit", "1"], ["cursor", initial.next_cursor]]);
  assert.equal(recoveryPath(nextQuery), requests[0].pathname + requests[0].search);
  assert.deepEqual(next.cut, first.cut);
  for (const change of [
    s => { s.data.cut.row_hash = "d".repeat(64); }, s => { s.data.query.cursor.after_audit_sequence = 2n; },
    s => { s.data.query.limit = 2; }, s => { s.data.rows[0].outbox_sequence = 2; },
  ]) { const source = structuredClone(second); change(source); await assert.rejects(recoveryDecode(source, nextQuery), PayloadRefused); }
  for (const token of [initial.next_cursor + "=", initial.next_cursor + "A", Buffer.from(wire(native)).toString("base64url")]) {
    assert.throws(() => recoveryQuery(1, { token, cursor: native }), PayloadRefused);
  }
  for (const limit of [0, 65, 1.5, "1"]) assert.throws(() => recoveryQuery(limit), PayloadRefused);
});
test("recovery closed fields, original defaults, payload hashes and cursor progress are independently validated", async () => {
  for (const change of [
    s => { s.extra = true; }, s => { s.data.extra = true; }, s => { s.data.rows[0].observation.extra = true; },
    s => { delete s.data.rows[0].observation.publication_id; }, s => { delete s.data.rows[0].observation.outage.nvme_wait_ms; },
    s => { s.data.rows[0].observation.v = 2; }, s => { s.data.rows[0].observation.recovery_id = ""; },
    s => { s.data.rows[0].observation.recovery_id = "nul\0id"; }, s => { s.data.book = "LIVE"; },
    s => { s.data.rows[0].event_id = "b".repeat(64) + "\n"; }, s => { s.data.rows[0].audit_sequence = 3; },
    s => { s.data.rows.push(structuredClone(s.data.rows[0])); },
    s => { s.data.next_cursor = { cut: s.data.cut, after_outbox_sequence: 2, after_audit_sequence: 1 }; s.next_cursor = recoveryToken(s.data.next_cursor); },
    s => { s.next_cursor = "unpaired"; },
  ]) { const source = recoveryFixture(); change(source); recoveryRehash(source); await assert.rejects(recoveryDecode(source), PayloadRefused); }
  const changedHash = recoveryFixture(); changedHash.data.rows[0].payload_sha256 = "0".repeat(64);
  await assert.rejects(recoveryDecode(changedHash), PayloadRefused);
  const empty = recoveryFixture(recoveryQuery(), { rows: [], cut: { audit_sequence: 0, row_hash: "0".repeat(64), outbox_sequence: 0 } });
  assert.equal((await recoveryDecode(empty)).next, null);
  empty.data.cut.outbox_sequence = 1; await assert.rejects(recoveryDecode(empty), PayloadRefused);
});
test("recovery preserves canonical Decimal strings and inherited native power/outage constraints", async () => {
  const money = s => s.data.rows[0].observation.outage.gap_events[0].fact;
  for (const amount of [1, "1.0", "-0", "+1", "1e-18", "NaN", "0.0000000000000000000000000000001", "10000000000000000000000000000000", "1.1234567890123456789012345678901234567891"]) {
    const source = recoveryFixture(); money(source).amount = amount; recoveryRehash(source);
    await assert.rejects(recoveryDecode(source), PayloadRefused);
  }
  for (const change of [
    o => { o.power.restart.window = null; }, o => { o.power.crashes_in_hour = null; },
    o => { o.power.unknown = ["START_NOT_RECORDED"]; }, o => { o.power.unknown = ["ALIVE_REFUSED"]; },
    o => { o.power.unknown = ["CRASH_LOG_REFUSED", "CRASH_LOG_FILE_REFUSED"]; o.power.crashes_in_hour = null; },
    o => { o.power.crashes_in_hour = -1; }, o => { o.outage.window.end_ms = o.outage.window.start_ms; },
    o => { o.outage.window.precision_s = 0; }, o => { o.outage.boot_class = "HOST_REBOOT"; },
    o => { o.outage.protected_ms = RECOVERY_LARGE; }, o => { o.outage.container_start_ms = RECOVERY_LARGE - 1n; },
    o => { o.outage.gap_events[0].fact.event_time_ms = RECOVERY_LARGE + 1601n; },
    o => { o.outage.gap_events.push(structuredClone(o.outage.gap_events[0])); },
    o => { o.outage.gap_events[0].kind = "LIQUIDATION"; },
    o => { o.outage.gap_events[0].fact.scope.segment = "BYBIT_LINEAR"; },
  ]) { const source = recoveryFixture(); change(source.data.rows[0].observation); recoveryRehash(source); await assert.rejects(recoveryDecode(source), PayloadRefused); }
  const knownUnknown = recoveryObservation({ unread: true }); knownUnknown.power = { restart: { boot_class: null, window: null }, crashes_in_hour: null, unknown: ["CRASH_LOG_REFUSED"] };
  const page = await recoveryDecode(recoveryFixture(recoveryQuery(), { rows: [recoveryRow(knownUnknown)] }));
  assert.equal(page.rows[0].observation.power.crashes_in_hour, null);
  assert.deepEqual(page.rows[0].observation.power.unknown, ["CRASH_LOG_REFUSED"]);
});
test("the recovery renderer strips only display source text and retains escaped inert markup, exact money and native large integers", async () => {
  const source = recoveryFixture(); source.data.rows[0].observation.recovery_id = 'opaque\u202e\u200b<script>alert("x")</script>\u0007'; recoveryRehash(source);
  const page = await recoveryDecode(source), observation = page.rows[0].observation, original = structuredClone(observation), markup = recoverySourceMarkup(observation);
  assert.equal(/[\u202e\u200b\u0007]/u.test(markup), false);
  assert.equal(markup.includes("<script>"), false); assert.ok(markup.includes("&lt;script&gt;"));
  assert.ok(markup.includes(">-0.000000000000000001</bdi>"));
  assert.ok(markup.includes(">1208925819614629174706193</bdi>"));
  assert.deepEqual(observation, original);
});
test("recovery statuses are typed, consistent, and never trigger automatic retry", async () => {
  for (const [detail, code, status, expected] of [
    ["SOURCE_UNAVAILABLE", "UNAVAILABLE", 503, "UNAVAILABLE"], ["CURSOR_CHANGED", "UNAVAILABLE", 409, "PAGE_CHANGED"],
    ["LIMIT", "LIMIT", 413, "LIMIT"], ["BAD_REQUEST", "BAD_REQUEST", 400, "BAD_REQUEST"], ["PEER_REFUSED", "PEER_REFUSED", 403, "AUTH_REQUIRED"],
  ]) {
    let calls = 0;
    const source = { projection: "private-recovery/v2", data: { v: 2, request_id: "http-recovery", verb: "refused", request_verb: "recovery.observations", book: "PAPER", code, detail }, next_cursor: null };
    const client = new PortalReadClient(5_000, { now: () => 10, fetch: async () => { calls += 1; return new Response(wire(source), { status, headers: { "content-type": "application/json" } }); } });
    await assert.rejects(client.recovery(recoveryQuery()), e => e.code === expected); assert.equal(calls, 1);
    source.data.code = "REFUSED"; await assert.rejects(recoveryDecode(source), PayloadRefused);
  }
  const source = recoveryFixture();
  const client = new PortalReadClient(5_000, { now: () => 10, fetch: async () => new Response(wire(source), { status: 503, headers: { "content-type": "application/json" } }) });
  await assert.rejects(client.recovery(recoveryQuery()), e => e.code === "INVALID_RESPONSE");
});
test("late recovery body bytes cannot publish after cancellation/new generation and local elapsed never changes historical facts", { timeout: FUNCTIONAL_JOURNAL_WAIT_MS }, async () => {
  const source = recoveryFixture(), started = deferred(); let first, calls = 0;
  const client = new PortalReadClient(5_000, { now: () => 10, fetch: async () => {
    calls += 1;
    if (calls !== 1) return new Response(wire(source), { headers: { "content-type": "application/json" } });
    return new Response(new ReadableStream({ start(c) { first = c; }, pull() { started.resolve(); } }), { headers: { "content-type": "application/json" } });
  } });
  const old = client.recovery(recoveryQuery()), cancelled = assert.rejects(old, e => e.code === "CANCELLED");
  await started.promise;
  const current = await client.recovery(recoveryQuery());
  first.enqueue(new TextEncoder().encode(wire(source))); first.close(); await cancelled;
  assert.equal(current.value.rows[0].observation.outage.window.start_ms, RECOVERY_LARGE);
  assert.equal(displayAgeMs(0n, current.timing, 11.5, true), 2n);
  assert.equal(displayAgeMs(0n, current.timing, 11.5, false), null);
  assert.equal(current.value.rows[0].observation.outage.boot_class, "PROCESS_RESTART");
  assert.equal(calls, 2);
});
test("the original recovery request deadline includes complete body receipt and native payload hash validation", async () => {
  let now = 1;
  const client = new PortalReadClient(5_000, { now: () => now, fetch: async () => new Response(new ReadableStream({ start(c) {
    now = 5001; c.enqueue(new TextEncoder().encode(wire(recoveryFixture()))); c.close();
  } }), { headers: { "content-type": "application/json" } }) });
  await assert.rejects(client.recovery(recoveryQuery()), e => e.code === "DEADLINE");
});
test("cancellation during actual async recovery SHA validation cannot publish over a newer read", { timeout: FUNCTIONAL_JOURNAL_WAIT_MS }, async () => {
  const subtle = crypto.subtle, own = Object.getOwnPropertyDescriptor(subtle, "digest"), original = subtle.digest;
  const started = deferred(), release = deferred(); let calls = 0;
  const client = new PortalReadClient(5_000, { now: () => 10, fetch: async () => new Response(wire(recoveryFixture()), { headers: { "content-type": "application/json" } }) });
  Object.defineProperty(subtle, "digest", { configurable: true, value: async function (...args) {
    const value = await original.apply(this, args); // Genuine WebCrypto result; only publication is held.
    if (++calls === 1) { started.resolve(); await release.promise; }
    return value;
  } });
  let old, rejected;
  try {
    old = client.recovery(recoveryQuery()); rejected = assert.rejects(old, e => e.code === "CANCELLED");
    await started.promise;
    const current = await client.recovery(recoveryQuery());
    release.resolve(); await rejected;
    assert.equal(current.value.rows[0].observation.outage.window.start_ms, RECOVERY_LARGE);
    assert.equal(calls, 2);
  } finally {
    release.resolve(); client.cancel();
    if (rejected !== undefined) await rejected;
    if (own === undefined) delete subtle.digest; else Object.defineProperty(subtle, "digest", own);
  }
});

// Timed-discussion DATA follows supplier9ea45 original DTOs and constructor constraints.
// No fixture is a timed producer, source-adoption proof or current execution permission.
function discussionTimingFixture() {
  return { observation: {
    source: "BINANCE", host_utc_ns: 1_700_000_000_123_000_000n, monotonic_ns: -(2n ** 80n + 17n),
    selected_sample: { offset_ns: -1_000_000, rtt_ns: 2, uncertainty_ns: 1, anchor_utc_ns: -(2n ** 80n + 17n), anchor_mono_ns: 2n ** 80n + 17n, server_time_ms: 1_700_000_000_122n },
    estimate: { state: "NO_TRADE", reasons: ["OFFSET_ALARM"], offset_ns: -1_000_000, uncertainty_ns: 1, rtt_ns: 2, sample_age_ns: 2n ** 80n + 17n, samples_usable: 2n ** 80n + 3n, samples_held: 0 },
  }, exchange_ms: 1_700_000_000_122n, unavailable_reason: null };
}
function discussionV3Fixture({ openingOnly = false, origin = true } = {}) {
  const source = discussionEnvelope(), row = source.view.rows[0];
  const paper = { book: "PAPER", settings_generation: 1, settings_record_hash: "d".repeat(64), settings_sha256: "e".repeat(64) };
  row.opening = { source_record_hash: "f".repeat(64), at_utc_ns: 1_700_000_000_124_000_000n, opened: discussionTimingFixture(),
    deadline: { deadline_utc_ns: 1_700_000_005_123_000_000n, deadline_exch_ms: 1_700_000_005_122n, origin: discussionTimingFixture() }, started_record_hash: "1".repeat(64), candidate_record_hash: "2".repeat(64), ...(origin ? { final_origin: structuredClone(paper) } : {}) };
  if (openingOnly) { row.decision = null; return source; }
  Object.assign(row.decision, { version: 3, mode: "EARLY", book: null, published: discussionTimingFixture(), episode_opened_record_hash: row.opening.source_record_hash, final_call_record_hash: null, ...(origin ? { final_origin: structuredClone(paper) } : {}) });
  return source;
}
const discussionDecode = source => decodeDiscussions(parseJson(wire(source), "discussion-native"));
function discussionVote(index, final = false) {
  const id = index.toString(2).padStart(26, "0");
  return { role: final ? "FINAL" : "RISK", provider: "claude_cli", account_id: "acc_" + "0".repeat(26), request_id: "req_" + id,
    stance: final ? null : "HOLD", objection_level: final ? null : "BLOCKING", structured_sha256: "3".repeat(64) };
}
function discussionDecided(source, advisors = 1) {
  const decision = source.view.rows[0].decision;
  Object.assign(decision.outcome, { kind: "DECIDED", action: "NO_TRADE", source: "SYSTEM", reason: null, final: discussionVote(advisors + 1, true),
    votes: Array.from({ length: advisors }, (_, i) => discussionVote(i + 1)), blocking: Array.from({ length: advisors }, (_, i) => discussionVote(i + 1).request_id), relieved_by: null });
  if (decision.version === 3) decision.final_call_record_hash = "4".repeat(64);
  return source;
}
test("timed discussions preserve valid v1/v2 legacy meanings and keep all absent timing facts unknown", () => {
  for (const [version, mode, book, expected] of [[1, "EARLY", null, "HYPOTHETICAL"], [2, null, "PAPER", "PAPER"], [2, null, "SIMULATION", "SIMULATION"]]) {
    const source = discussionEnvelope(); Object.assign(source.view.rows[0].decision, { version, mode, book });
    const row = discussionDecode(source).rows[0];
    assert.equal(row.version, version); assert.equal(row.book, expected); assert.equal(row.opening, null);
    assert.equal(row.published, null); assert.equal(row.finalOrigin, null); assert.equal(row.finalCallRecordHash, null);
  }
});
test("actual V3 opening/publication/deadline and historical PAPER origin remain separate with native large signed clock DATA", () => {
  const source = discussionV3Fixture(), before = structuredClone(source), row = discussionDecode(source).rows[0];
  assert.equal(row.version, 3); assert.equal(row.book, null);
  assert.equal(row.finalOrigin.book, "PAPER"); assert.equal(row.finalOrigin.settings_generation, 1n);
  assert.equal(row.opening.opened.observation.monotonic_ns, -(2n ** 80n + 17n));
  assert.equal(row.opening.opened.observation.selected_sample.anchor_utc_ns, -(2n ** 80n + 17n));
  assert.equal(row.opening.opened.observation.selected_sample.anchor_mono_ns, 2n ** 80n + 17n);
  assert.equal(row.published.observation.estimate.samples_usable, 2n ** 80n + 3n);
  assert.equal(row.published.observation.estimate.state, "NO_TRADE"); // Original correction can remain usable under a historical alarm.
  assert.equal(row.published.exchange_ms, 1_700_000_000_122n);
  assert.equal(row.opening.deadline.deadline_utc_ns, 1_700_000_005_123_000_000n);
  assert.equal(row.opening.deadline.deadline_exch_ms, 1_700_000_005_122n);
  assert.equal(row.episodeOpenedRecordHash, row.opening.source_record_hash);
  assert.equal(row.opening.started_record_hash, "1".repeat(64)); assert.equal(row.opening.candidate_record_hash, "2".repeat(64));
  assert.deepEqual(source, before);
  assert.throws(() => parseJson(wire(source)), PayloadRefused); // Default int64 remains unchanged.
  assert.equal(Object.hasOwn(row, "candidate_horizon_s"), false); assert.equal(Object.hasOwn(row, "max_hold_min"), false);
});
test("V3 opening-only and explicit missing timing do not manufacture a decision, exchange time, or PAPER selection", () => {
  const source = discussionV3Fixture({ openingOnly: true, origin: false });
  source.view.rows[0].opening.opened = { observation: null, exchange_ms: null, unavailable_reason: "SOURCE_UNAVAILABLE" };
  const row = discussionDecode(source).rows[0];
  assert.equal(row.kind, null); assert.equal(row.decisionId, null); assert.equal(row.version, null); assert.equal(row.recordedUtcNs, null);
  assert.equal(row.finalOrigin, null); assert.equal(row.opening.opened.observation, null);
  const markup = discussionMarkup(discussionDecode(source));
  assert.ok(markup.includes("Recorded opening")); assert.ok(markup.includes("SOURCE_UNAVAILABLE"));
  assert.equal(markup.includes("Recorded PAPER selection"), false);
  const unknownOffset = discussionV3Fixture();
  unknownOffset.view.rows[0].decision.published.observation.estimate.offset_ns = null;
  unknownOffset.view.rows[0].decision.published.exchange_ms = null;
  unknownOffset.view.rows[0].decision.published.unavailable_reason = "OFFSET_UNAVAILABLE";
  assert.equal(discussionDecode(unknownOffset).rows[0].published.observation.source, "BINANCE");
  assert.equal(discussionDecode(unknownOffset).rows[0].published.exchange_ms, null);
});
test("timed discussion joins, original version fields, closed shapes, nullable defaults and PAPER settings references reject incompatible DATA", () => {
  for (const change of [
    r => { r.decision.version = 4; }, r => { r.decision.mode = null; }, r => { r.decision.book = "PAPER"; },
    r => { r.decision.published = null; }, r => { r.decision.episode_opened_record_hash = null; },
    r => { r.decision.episode_opened_record_hash = "0".repeat(64); }, r => { r.opening = null; },
    r => { r.decision.final_origin.settings_generation = 2; }, r => { delete r.decision.final_origin; },
    r => { r.opening.final_origin = null; r.decision.final_origin = null; },
    r => { r.opening.final_origin.settings_record_hash = "0".repeat(64); r.decision.final_origin.settings_record_hash = "0".repeat(64); },
    r => { r.opening.final_origin.book = "LIVE"; r.decision.final_origin.book = "LIVE"; },
    r => { r.opening.final_origin.settings_generation = 0; }, r => { r.opening.final_origin.settings_generation = 2n ** 63n; },
    r => { r.opening.candidate_horizon_s = 120; }, r => { r.decision.outcome.max_hold_min = 10; },
    r => { delete r.opening.started_record_hash; }, r => { delete r.decision.published.observation.selected_sample; },
    r => { r.opening.source_record_hash += "\n"; r.decision.episode_opened_record_hash += "\n"; },
    r => { r.decision.outcome.symbol = "ETHUSDT"; }, r => { r.decision.outcome.pack_ref = "pk_" + "1".repeat(16); },
  ]) { const source = discussionV3Fixture(); change(source.view.rows[0]); assert.throws(() => discussionDecode(source), PayloadRefused); }
  const legacy = discussionEnvelope(); legacy.view.rows[0].decision.final_origin = discussionV3Fixture().view.rows[0].opening.final_origin;
  assert.throws(() => discussionDecode(legacy), PayloadRefused);
  const missingOrigin = discussionDecode(discussionV3Fixture({ origin: false })).rows[0];
  assert.equal(missingOrigin.finalOrigin, null); assert.equal(missingOrigin.book, null);
});
test("timed clock DATA retains original native bounds and correction invariants without a new current clock policy", () => {
  for (const change of [
    r => { r.opening.at_utc_ns = 2n ** 63n; }, r => { r.decision.at_utc_ns = -1; }, r => { r.decision.version = true; },
    r => { r.opening.deadline.deadline_exch_ms = 2n ** 63n; }, r => { r.decision.published.exchange_ms = 2n ** 63n; },
    r => { r.decision.published.observation.selected_sample.rtt_ns = -1; },
    r => { r.decision.published.observation.selected_sample.anchor_mono_ns = -1; },
    r => { r.decision.published.observation.selected_sample.server_time_ms = 0; },
    r => { r.decision.published.observation.estimate.sample_age_ns = -1; },
    r => { r.decision.published.observation.estimate.samples_held = -1; },
    r => { r.decision.published.observation.estimate.state = "UNKNOWN"; },
    r => { r.decision.published.observation.estimate.reasons = ["NOT_ORIGINAL"]; },
    r => { r.decision.published.unavailable_reason = "OFFSET_UNAVAILABLE"; },
    r => { r.decision.published.exchange_ms += 1n; },
    r => { r.opening.deadline.origin = { observation: null, exchange_ms: null, unavailable_reason: "SOURCE_UNAVAILABLE" }; },
  ]) { const source = discussionV3Fixture(); change(source.view.rows[0]); assert.throws(() => discussionDecode(source), PayloadRefused); }
  const source = discussionV3Fixture(), observed = source.view.rows[0].decision.published.observation;
  observed.host_utc_ns = -(2n ** 80n); observed.estimate.offset_ns = 2n ** 80n + 1_700_000_000_122_000_000n;
  source.view.rows[0].opening.deadline.deadline_utc_ns = 0; source.view.rows[0].opening.deadline.deadline_exch_ms = 0;
  const row = discussionDecode(source).rows[0];
  assert.equal(row.published.observation.host_utc_ns, -(2n ** 80n));
  assert.equal(row.published.exchange_ms, 1_700_000_000_122n);
  assert.equal(row.opening.deadline.deadline_utc_ns, 0n); // Original pair is retained, never renewed or inferred from a horizon.
});
test("valid >128 vote/blocking arrays retain every original structured reference under the native frame bound", () => {
  const source = discussionDecided(discussionV3Fixture(), 129);
  assert.ok(Buffer.byteLength(wire(source)) < 262_144);
  const row = discussionDecode(source).rows[0];
  assert.equal(row.votes.length, 130); assert.equal(row.blocking.length, 129);
  assert.equal(row.votes[128].requestId, discussionVote(129).request_id);
  assert.equal(row.votes[129].role, "FINAL"); assert.equal(row.votes[129].structuredHash, "3".repeat(64));
  assert.equal(row.finalCallRecordHash, "4".repeat(64));
  const noFinalCall = structuredClone(source); noFinalCall.view.rows[0].decision.final_call_record_hash = null;
  assert.throws(() => discussionDecode(noFinalCall), PayloadRefused);
  const noDecisionCall = discussionV3Fixture(); noDecisionCall.view.rows[0].decision.final_call_record_hash = "4".repeat(64);
  assert.equal(discussionDecode(noDecisionCall).rows[0].finalCallRecordHash, "4".repeat(64));
  source.view.rows[0].decision.outcome.votes[0].stance = "ABSTAIN";
  assert.throws(() => discussionDecode(source), PayloadRefused);
  assert.throws(() => parseJson('"' + "x".repeat(262_144) + '"', "discussion-native"), PayloadRefused);
});
test("discussion source order and actual latest card remain physical when UTC reverses or the last row has no recorded answers", () => {
  const source = discussionDecided(discussionV3Fixture()), later = discussionV3Fixture({ openingOnly: true }).view.rows[0];
  source.view.rows[0].decision.at_utc_ns = 200;
  later.episode_id = "epi_" + "1".repeat(26); later.symbol = "ETHUSDT"; later.opening.at_utc_ns = 100;
  source.view.rows.push(later); source.view.total = 2; source.view.source_entry_count = 2;
  const page = discussionDecode(source);
  assert.deepEqual(page.rows.map(r => r.symbol), ["BTCUSDT", "ETHUSDT"]);
  assert.equal(latestDiscussion(page).symbol, "ETHUSDT");
  const desk = discussionMarkup(page, "en", true);
  assert.ok(desk.includes("ETHUSDT")); assert.equal(desk.includes("BTCUSDT"), false);
  assert.ok(desk.includes("Recorded opening")); assert.ok(desk.includes("No recorded answers"));
  const list = discussionMarkup(page);
  assert.ok(list.indexOf("BTCUSDT") < list.indexOf("ETHUSDT"));
});
test("actual timed discussion rendering labels PAPER selection historically and preserves original references and trusted formatted text", () => {
  const page = discussionDecode(discussionDecided(discussionV3Fixture())), markup = discussionMarkup(page), ar = discussionMarkup(page, "ar");
  assert.ok(markup.includes("Recorded PAPER selection")); assert.ok(markup.includes("Historical PAPER selection"));
  assert.ok(markup.includes("Exchange opening time")); assert.ok(markup.includes("Exchange publication time")); assert.ok(markup.includes("Original deadline"));
  for (const ref of ["f".repeat(64), "1".repeat(64), "2".repeat(64), "4".repeat(64), "d".repeat(64), "e".repeat(64)]) assert.ok(markup.includes(ref));
  assert.ok(markup.includes("1208925819614629174706193"));
  assert.ok(ar.includes("اختيار PAPER مسجل")); assert.ok(ar.includes("افتتاح مسجل"));
  assert.equal(page.rows[0].book, null); assert.equal(markup.includes("candidate_horizon"), false); assert.equal(markup.includes("max_hold"), false);
});
test("actual React discussion source details keep the advisor votes and separate nullable FINAL field distinct", () => {
  const page = discussionDecode(discussionDecided(discussionV3Fixture(), 1)), markup = discussionMarkup(page);
  const field = name => `<dt><bdi dir="ltr">${name}</bdi></dt>`;
  const finalAt = markup.indexOf(field("final")), votesAt = markup.indexOf(field("votes")), blockingAt = markup.indexOf(field("blocking"));
  assert.ok(finalAt >= 0 && votesAt > finalAt && blockingAt > votesAt);
  const final = markup.slice(finalAt, votesAt), advisors = markup.slice(votesAt, blockingAt);
  assert.ok(final.includes(">FINAL</bdi>")); assert.equal(final.includes(">RISK</bdi>"), false);
  assert.ok(final.includes(discussionVote(2, true).request_id));
  assert.ok(advisors.includes(">RISK</bdi>")); assert.equal(advisors.includes(">FINAL</bdi>"), false);
  assert.ok(advisors.includes(discussionVote(1).request_id)); assert.equal(advisors.includes(discussionVote(2, true).request_id), false);
  assert.equal((advisors.match(/<li>/g) ?? []).length, 1);
  assert.deepEqual(page.rows[0].votes.map(v => v.role), ["RISK", "FINAL"]); // Combined seats remain unchanged.
  const noFinal = discussionMarkup(discussionDecode(discussionV3Fixture()));
  assert.ok(noFinal.includes(`${field("final")}<dd><bdi dir="ltr">null</bdi></dd>`));
});
test("the original decisions GET keeps V3 lossless and refuses late buffered publication after a newer read", { timeout: FUNCTIONAL_JOURNAL_WAIT_MS }, async () => {
  const source = discussionV3Fixture(), started = deferred(), requests = []; let first;
  const client = new PortalReadClient(5_000, { now: () => 10, fetch: async input => {
    requests.push(String(input));
    if (requests.length !== 1) return new Response(wire(source), { headers: { "content-type": "application/json" } });
    return new Response(new ReadableStream({ start(c) { first = c; }, pull() { started.resolve(); } }), { headers: { "content-type": "application/json" } });
  } });
  const old = client.decisions(), refused = assert.rejects(old, e => e.code === "CANCELLED");
  await started.promise;
  const current = await client.decisions(); first.enqueue(new TextEncoder().encode(wire(source))); first.close(); await refused;
  assert.deepEqual(requests, ["/api/v1/decisions?limit=64", "/api/v1/decisions?limit=64"]);
  assert.equal(current.value.rows[0].opening.opened.observation.selected_sample.anchor_utc_ns, -(2n ** 80n + 17n));
  assert.equal(current.value.rows[0].opening.deadline.deadline_exch_ms, 1_700_000_005_122n);
});

// Original admin_wire ReadReply rows and portal_status_http exact ordered projections.
function systemRiskRow({ scope = "AGGREGATE", venue = null, ...changes } = {}) {
  return Object.entries({ book: "LIVE", scope, venue_id: venue, durable: true, status: "UNRESTORED", day_latched: false, trip_count: 0, last_observed_ns: 2n ** 80n + 17n, ...changes });
}
function systemStatusFixture(kind = "live", { rows = null, asOf = 101 } = {}) {
  return { projection: "private-system-status/v1", data: { v: 1, request_id: "status-read", verb: kind + ".status", as_of_utc_ns: asOf,
    rows: rows ?? (kind === "live" ? [[["live_authorized", false], ["stop_live_this_process", true], ["emergency_this_process", false]]] : [systemRiskRow()]) } };
}
const systemDecode = (source, kind = "live") => decodeSystemStatus(parseJson(wire(source), "status-native"), kind);
test("original system status projections retain independent process flags and unbounded native risk coordinates without cross-clock arithmetic", () => {
  const live = systemDecode(systemStatusFixture()), risk = systemDecode(systemStatusFixture("risk", { rows: [systemRiskRow({ trip_count: 2n ** 81n + 3n })], asOf: 102 }), "risk");
  assert.deepEqual(live.flags, { live_authorized: false, stop_live_this_process: true, emergency_this_process: false });
  assert.equal(live.asOfUtcNs, 101n); assert.equal(risk.asOfUtcNs, 102n);
  assert.equal(risk.rows[0].last_observed_ns, 2n ** 80n + 17n); assert.equal(risk.rows[0].trip_count, 2n ** 81n + 3n);
  assert.equal(risk.rows[0].venue_id, null); assert.equal(risk.rows[0].day_latched, false);
  assert.throws(() => parseJson(wire(systemStatusFixture("risk"))), PayloadRefused);
  assert.equal(Object.hasOwn(risk.rows[0], "age"), false); assert.equal(Object.hasOwn(live, "ready"), false);
  const flags = systemStatusFixture(); flags.data.rows[0] = [["live_authorized", true], ["stop_live_this_process", true], ["emergency_this_process", true]];
  assert.deepEqual(systemDecode(flags).flags, { live_authorized: true, stop_live_this_process: true, emergency_this_process: true }); // No new boolean permission policy.
});
test("native risk source order, partial venue scope, false flags and known zero remain distinct from empty unavailable data", () => {
  const source = systemStatusFixture("risk", { rows: [systemRiskRow({ scope: "VENUE", venue: "BYBIT", durable: false, status: "RESTORED", last_observed_ns: 0 }), systemRiskRow({ status: "FRESH" })] });
  const page = systemDecode(source, "risk");
  assert.deepEqual(page.rows.map(r => r.scope), ["VENUE", "AGGREGATE"]); assert.equal(page.rows[0].venue_id, "BYBIT");
  assert.equal(page.rows[0].durable, false); assert.equal(page.rows[0].trip_count, 0n); assert.equal(page.rows[0].last_observed_ns, 0n);
  source.data.rows.pop(); assert.equal(systemDecode(source, "risk").rows.length, 1); // No aggregate/all-venues requirement.
  source.data.rows = []; assert.throws(() => systemDecode(source, "risk"), PayloadRefused);
});
test("system native success field sets and ordered row pairs refuse extra, missing, swapped, duplicate and incorrectly typed facts", () => {
  for (const change of [
    s => { s.extra = true; }, s => { s.projection = "private-system-status/v2"; }, s => { s.data.extra = true; },
    s => { s.data.v = true; }, s => { s.data.v = 2; }, s => { s.data.request_id = null; }, s => { s.data.request_id += "\n"; },
    s => { s.data.verb = "risk.status"; }, s => { s.data.as_of_utc_ns = 2n ** 63n; }, s => { s.data.as_of_utc_ns = null; },
    s => { s.data.rows = []; }, s => { s.data.rows.push(structuredClone(s.data.rows[0])); },
    s => { s.data.rows[0].pop(); }, s => { s.data.rows[0].push(["ready", true]); },
    s => { s.data.rows[0].reverse(); }, s => { s.data.rows[0][0][1] = 1; }, s => { s.data.rows[0][0][1] = null; },
    s => { s.data.rows[0][1][0] = "live_authorized"; }, s => { s.data.rows[0][0].push(false); },
    s => { s.data.rows[0] = Object.fromEntries(s.data.rows[0]); },
  ]) { const source = systemStatusFixture(); change(source); assert.throws(() => systemDecode(source), PayloadRefused); }
  for (const row of [
    systemRiskRow({ book: "PAPER" }), systemRiskRow({ scope: "GLOBAL" }), systemRiskRow({ venue: "BINANCE" }),
    systemRiskRow({ scope: "VENUE" }), systemRiskRow({ scope: "VENUE", venue: "OTHER" }), systemRiskRow({ durable: 1 }),
    systemRiskRow({ status: "UNKNOWN" }), systemRiskRow({ day_latched: null }), systemRiskRow({ trip_count: -1 }), systemRiskRow({ last_observed_ns: -1 }),
    systemRiskRow({ trip_count: "1" }), systemRiskRow({ last_observed_ns: true }),
  ]) assert.throws(() => systemDecode(systemStatusFixture("risk", { rows: [row] }), "risk"), PayloadRefused);
  const duplicate = systemStatusFixture("risk", { rows: [systemRiskRow(), systemRiskRow()] });
  assert.throws(() => systemDecode(duplicate, "risk"), PayloadRefused);
});
test("system refusals retain their exact original model/code/status and never turn absence into empty success or trigger retry", async () => {
  for (const [code, status, expected] of [["UNAVAILABLE", 503, "UNAVAILABLE"], ["PEER_REFUSED", 403, "AUTH_REQUIRED"], ["LIMIT", 413, "LIMIT"], ["BAD_REQUEST", 400, "BAD_REQUEST"], ["EDIT_ON_SAFE_BOX_PAGE", 503, "UNAVAILABLE"], ["CONDITION_HOLDS", 503, "UNAVAILABLE"], ["AUDIT_FAILED", 503, "UNAVAILABLE"], ["REFUSED", 503, "UNAVAILABLE"]]) {
    const source = { projection: "private-system-status/v1", data: { v: 1, request_id: "status-read", verb: "refused", code } };
    assert.equal(systemDecode(source).kind, "refused");
    let calls = 0;
    const client = new PortalReadClient(5_000, { now: () => 10, fetch: async () => { calls += 1; return new Response(wire(source), { status, headers: { "content-type": "application/json" } }); } });
    await assert.rejects(client.systemStatus("live"), e => e.code === expected); assert.equal(calls, 1);
    source.data.rows = []; assert.throws(() => systemDecode(source), PayloadRefused);
  }
  const source = { projection: "private-system-status/v1", data: { v: 1, request_id: "status-read", verb: "refused", code: "RATE_CAPPED" } };
  assert.throws(() => systemDecode(source), PayloadRefused);
  source.data.code = "UNAVAILABLE"; source.data.request_id = null; assert.throws(() => systemDecode(source), PayloadRefused); // Original HTTP binding needs its actual nonnull request ID.
  const client = new PortalReadClient(5_000, { now: () => 10, fetch: async () => new Response(wire(systemStatusFixture()), { status: 503, headers: { "content-type": "application/json" } }) });
  await assert.rejects(client.systemStatus("live"), e => e.code === "INVALID_RESPONSE");
});
test("actual system React render keeps source labels scoped and raw observation coordinates solely inside details", () => {
  const live = systemDecode(systemStatusFixture()), risk = systemDecode(systemStatusFixture("risk"), "risk");
  const liveMarkup = systemStatusMarkup(live), riskMarkup = systemStatusMarkup(risk), offline = systemStatusMarkup(risk, "en", true), ar = systemStatusMarkup(risk, "ar");
  assert.ok(liveMarkup.includes("Authorization flag for this process")); assert.ok(liveMarkup.includes("Stop-LIVE flag for this process"));
  assert.ok(riskMarkup.includes("Recorded state")); assert.ok(riskMarkup.includes("LIVE aggregate")); assert.ok(riskMarkup.includes("UNRESTORED"));
  assert.ok(riskMarkup.includes("Read time (UTC)")); assert.ok(riskMarkup.indexOf("1208925819614629174706193") > riskMarkup.indexOf("<details"));
  assert.equal(riskMarkup.slice(0, riskMarkup.indexOf("<details")).includes("last_observed_ns"), false);
  assert.ok(offline.includes("current state is unknown")); assert.ok(offline.includes("UNRESTORED"));
  assert.ok(ar.includes("الحالة المسجلة")); assert.equal(riskMarkup.includes("monotonic"), false); assert.equal(riskMarkup.includes("GO LIVE"), false);
  assert.equal(liveMarkup.includes("<button"), false); assert.equal(riskMarkup.includes("<button"), false);
});
test("actual system panel initially renders manual read controls and unavailable facts without invented authority", () => {
  let calls = 0;
  const client = new PortalReadClient(5_000, { now: () => 10, fetch: async () => { calls += 1; throw new Error("manual read required"); } });
  const markup = systemStatusPanelMarkup(client), offline = systemStatusPanelMarkup(client, "en", false);
  assert.ok(markup.includes("Read process flags")); assert.ok(markup.includes("Read risk scopes"));
  assert.ok(markup.includes("independent reads")); assert.ok(markup.includes("neither trading permission nor overall system health"));
  assert.ok(markup.includes("neither financial limits nor current position protection")); assert.ok(markup.includes("These data have not been read yet"));
  assert.equal(markup.includes("UNRESTORED"), false); assert.equal(markup.includes("GO LIVE"), false);
  assert.equal(calls, 0); // Render-phase transport only; mounted React effects/browser controls remain UNRUN.
  assert.equal((offline.match(/disabled=""/g) ?? []).length, 2);
});
test("system reads use only the two original queryless GET paths and independent sequential captures", async () => {
  const requests = [], client = new PortalReadClient(5_000, { now: () => 10, fetch: async input => {
    requests.push(String(input)); const kind = String(input).endsWith("/risk") ? "risk" : "live";
    return new Response(wire(systemStatusFixture(kind, { asOf: kind === "live" ? 101 : 202 })), { headers: { "content-type": "application/json" } });
  } });
  const live = await client.systemStatus("live"), risk = await client.systemStatus("risk");
  assert.deepEqual(requests, ["/api/v2/system/live", "/api/v2/system/risk"]);
  assert.equal(live.value.asOfUtcNs, 101n); assert.equal(risk.value.asOfUtcNs, 202n);
  assert.equal(systemStatusPath("risk"), requests[1]);
  for (const bad of ["live?ready=true", "risk?book=PAPER", "guard", null]) assert.throws(() => systemStatusPath(bad), PayloadRefused);
});
test("the original one-inflight client cancels a late system read before a newer independent status snapshot publishes", { timeout: FUNCTIONAL_JOURNAL_WAIT_MS }, async () => {
  const source = systemStatusFixture(), started = deferred(); let first, calls = 0;
  const client = new PortalReadClient(5_000, { now: () => 10, fetch: async () => {
    calls += 1;
    if (calls !== 1) return new Response(wire(systemStatusFixture("risk")), { headers: { "content-type": "application/json" } });
    return new Response(new ReadableStream({ start(c) { first = c; }, pull() { started.resolve(); } }), { headers: { "content-type": "application/json" } });
  } });
  const old = client.systemStatus("live"), rejected = assert.rejects(old, e => e.code === "CANCELLED"); await started.promise;
  const current = await client.systemStatus("risk"); first.enqueue(new TextEncoder().encode(wire(source))); first.close(); await rejected;
  assert.equal(current.value.kind, "risk"); assert.equal(current.value.rows[0].last_observed_ns, 2n ** 80n + 17n); assert.equal(calls, 2);
});

// Original portal_library.LibraryPage metadata. No private publication is bundled in JS.
const libraryVersion = "a".repeat(64);
function libraryCardFixture(id = "card-a", changes = {}) {
  const summary = "Full original English summary, Ω 0.15 R.";
  return { id, batch: 1, source: { document: "Original document", pages: "pp.2, 4–6" }, kind: "principle", title: "Original title", summary_en: summary, use: "knowledge", verdict: "KNOWLEDGE ONLY", evidence_quality: "weak", warnings: ["Original warning"], test_rule: null,
    canon: { batch: 1, title: "Original title", batch_verdict: "KNOWLEDGE ONLY", home: "M-A", also_cited_in: ["M-B"], moved_by: [], not_rule_reason: null },
    runtime_citations: { status: "MISSING", discussion_ids: null, trial_ids: null },
    details_json: '{"id":' + JSON.stringify(id) + ',"summary_en":' + JSON.stringify(summary) + ',"original_integer":1208925819614629174706193,"nullable":null,"flag":false}', canon_details_json: '{"home":"M-A","also_cited_in":["M-B"]}', ...changes };
}
function libraryMethodFixture() {
  return { canonical_id: "M-A", name: "Original method", family: "original-family", subfamily: "original-subfamily", kind: "research", side: "both", brain_card: "Complete English method summary.", sources: [{ batch: 1, id: "card-a", batch_verdict: "ADOPT (protocol)", pages: "p.9", evidence: null, role: "original protocol", card: true, primary_home: true, item: false, note: null }], verdict: "ADOPT", verdict_reason: "Original editorial reason.", evidence_quality: { grade: "strong", note: "Original qualification." }, runtime_citations: { status: "MISSING", discussion_ids: null, trial_ids: null }, details_json: '{"canonical_id":"M-A","definition":{"live_path":"Original prose, not permission"},"lab":null}' };
}
function libraryFixture(query = libraryQuery(), { rows = null, total = null, next = null, version = libraryVersion } = {}) {
  const selected = rows ?? (query.resource === "cards" ? [libraryCardFixture()] : [libraryMethodFixture()]);
  return { projection: "private-library/v1", version, resource: query.resource, filters: { ...query.filters }, content_language: "en", total: total ?? selected.length, rows: selected, next_cursor: next };
}
const libraryDecode = (source, query = libraryQuery()) => decodeLibrary(parseJson(wire(source)), query);

test("library metadata retains full source prose, pages, nullable qualifiers and original large integer detail text", () => {
  const source = libraryFixture(), card = libraryDecode(source).rows[0];
  assert.equal(card.summary_en, source.rows[0].summary_en); assert.equal(card.source.pages, "pp.2, 4–6");
  assert.deepEqual(card.warnings, ["Original warning"]); assert.equal(card.details_json, source.rows[0].details_json);
  assert.ok(card.details_json.includes("1208925819614629174706193")); assert.equal(card.canon_details_json, source.rows[0].canon_details_json);
  assert.equal(card.runtime_citations.status, "MISSING"); assert.equal(card.runtime_citations.discussion_ids, null); assert.equal(card.runtime_citations.trial_ids, null);
  const method = libraryDecode(libraryFixture(libraryQuery("methods")), libraryQuery("methods")).rows[0];
  assert.equal(method.sources[0].batch_verdict, "ADOPT (protocol)"); assert.equal(method.sources[0].evidence, null); assert.equal(method.sources[0].item, false);
  assert.equal(method.brain_card, "Complete English method summary."); assert.equal(method.verdict, "ADOPT"); // Editorial DATA only.
});

test("library cursor canonical bytes match original ASCII JSON for Unicode filters and preserve scope when page size reduces", () => {
  const filters = libraryFilters({ q: "Ω" }), query = libraryQuery("cards", filters, 2);
  const native = { version: libraryVersion, resource: "cards", filters, after_id: "card-b" };
  const golden = '{"after_id":"card-b","filters":{"batch":null,"document":null,"evidence_quality":null,"family":null,"id":null,"kind":null,"q":"\\u03a9","subfamily":null,"verdict":null},"resource":"cards","version":"' + libraryVersion + '"}';
  assert.equal(libraryCursorToken(native), Buffer.from(golden, "ascii").toString("base64url"));
  const first = libraryDecode(libraryFixture(query, { rows: [libraryCardFixture("card-a"), libraryCardFixture("card-b")], total: 3, next: native }), query);
  const reduced = libraryQuery("cards", first.filters, 1, first.version, first.next.cursor), path = new URL(libraryPath(reduced), "https://portal.invalid");
  assert.equal(path.pathname, "/api/v2/library/cards"); assert.equal(path.searchParams.get("limit"), "1"); assert.equal(path.searchParams.get("q"), null);
  assert.equal(path.searchParams.get("cursor"), first.next.token); assert.equal(path.searchParams.get("version"), libraryVersion);
  const last = libraryDecode(libraryFixture(reduced, { rows: [libraryCardFixture("card-c")], total: 3 }), reduced);
  assert.equal(last.rows[0].id, "card-c"); assert.equal(last.next, null);
  assert.throws(() => libraryQuery("methods", filters, 1, libraryVersion, native), PayloadRefused);
  assert.throws(() => libraryQuery("cards", libraryFilters({ q: "different" }), 1, libraryVersion, native), PayloadRefused);
});

test("captured library references retain their publication until a separate explicit current-catalogue read", async () => {
  const captured = libraryDecode(libraryFixture()), bound = libraryReferenceQuery(captured, "methods", "M-A", null, 8);
  assert.equal(bound.version, libraryVersion); assert.equal(bound.filters.id, "M-A"); assert.equal(bound.cursor, null);
  assert.equal(new URL(libraryPath(bound), "https://portal.invalid").searchParams.get("version"), libraryVersion);
  const reduced = libraryQuery(bound.resource, bound.filters, 1, bound.version);
  assert.equal(reduced.version, libraryVersion);
  const newer = "b".repeat(64), requests = [];
  const client = new PortalReadClient(5_000, { now: () => 10, fetch: async input => {
    const path = new URL(String(input), "https://portal.invalid"); requests.push(path);
    if (path.searchParams.has("version")) return new Response(wire({ projection: "private-library/v1", code: "CURSOR_CHANGED" }), { status: 409, headers: { "content-type": "application/json" } });
    return new Response(wire(libraryFixture(libraryFreshQuery(reduced), { version: newer })), { headers: { "content-type": "application/json" } });
  } });
  await assert.rejects(client.library(reduced), error => error.code === "PAGE_CHANGED");
  assert.equal(requests.length, 1); assert.equal(requests[0].searchParams.get("version"), libraryVersion);
  assert.throws(() => libraryDecode(libraryFixture(reduced, { version: newer }), reduced), PayloadRefused);
  const fresh = libraryFreshQuery(reduced);
  assert.equal(fresh.version, null); assert.equal(fresh.cursor, null); assert.equal(fresh.filters.id, "M-A");
  const current = await client.library(fresh);
  assert.equal(current.value.version, newer); assert.equal(requests.length, 2); assert.equal(requests[1].searchParams.has("version"), false);
  const card = libraryReferenceQuery(current.value, "cards", "card-a", 1n, 1);
  assert.equal(card.version, newer); assert.equal(card.filters.batch, 1n); assert.equal(card.filters.id, "card-a");
});

test("Previous retains the captured publication when the first request had no version", async () => {
  const initial = libraryQuery("cards", libraryFilters(), 1);
  const next = { version: libraryVersion, resource: "cards", filters: initial.filters, after_id: "card-a" };
  const first = libraryDecode(libraryFixture(initial, { total: 2, next }), initial);
  const following = libraryQuery("cards", first.filters, 1, first.version, first.next.cursor);
  const second = libraryDecode(libraryFixture(following, { rows: [libraryCardFixture("card-b")], total: 2 }), following);
  const previous = libraryHistoryQuery(second, first.request);
  assert.equal(first.request.version, null); assert.equal(previous.version, libraryVersion);
  assert.equal(previous.cursor, null); assert.equal(previous.limit, initial.limit);
  assert.deepEqual(previous.filters, initial.filters);
  let calls = 0;
  const client = new PortalReadClient(5_000, { now: () => 10, fetch: async input => {
    calls++; assert.equal(new URL(String(input), "https://portal.invalid").searchParams.get("version"), libraryVersion);
    return new Response(wire({ projection: "private-library/v1", code: "CURSOR_CHANGED" }), { status: 409, headers: { "content-type": "application/json" } });
  } });
  await assert.rejects(client.library(previous), error => error.code === "PAGE_CHANGED");
  assert.equal(calls, 1);
  assert.throws(() => libraryDecode(libraryFixture(previous, { version: "b".repeat(64) }), previous), PayloadRefused);
  assert.throws(() => libraryHistoryQuery(second, libraryQuery("cards", initial.filters, 1, "b".repeat(64))), PayloadRefused);
  assert.throws(() => libraryHistoryQuery(second, libraryQuery("methods")), PayloadRefused);
  assert.throws(() => libraryHistoryQuery(second, libraryQuery("cards", libraryFilters({ id: "other" }))), PayloadRefused);
});

test("library success binding rejects foreign version, family, filters, order, size and fabricated runtime citation facts", () => {
  const query = libraryQuery("cards", libraryFilters({ id: "card-a" }), 1, libraryVersion);
  for (const change of [
    s => { s.projection = "private-learning/v2"; }, s => { s.extra = true; }, s => { s.version = "b".repeat(64); }, s => { s.resource = "methods"; }, s => { s.filters.id = "card-b"; },
    s => { s.content_language = "ar"; }, s => { s.rows[0].id = "card-b"; }, s => { s.rows[0].ready = true; }, s => { s.rows[0].batch = true; },
    s => { s.rows[0].runtime_citations.discussion_ids = ["discussion-1"]; }, s => { s.rows[0].runtime_citations.status = "AVAILABLE"; }, s => { s.rows.push(structuredClone(s.rows[0])); },
    s => { s.rows[0].canon.title = "unbound"; }, s => { s.total = 0; }, s => { delete s.rows[0].details_json; }, s => { s.rows = [libraryMethodFixture()]; },
  ]) { const source = libraryFixture(query); change(source); assert.throws(() => libraryDecode(source, query), PayloadRefused); }
  const two = libraryQuery("cards", libraryFilters(), 2), source = libraryFixture(two, { rows: [libraryCardFixture("b"), libraryCardFixture("a")] });
  assert.throws(() => libraryDecode(source, two), PayloadRefused);
});

test("a library continuation must identify its actual last row and the unchanged published snapshot", () => {
  const query = libraryQuery("cards", libraryFilters(), 1), next = { version: libraryVersion, resource: "cards", filters: query.filters, after_id: "card-a" };
  for (const change of [s => { s.next_cursor.after_id = "other"; }, s => { s.next_cursor.version = "b".repeat(64); }, s => { s.next_cursor.filters.q = "foreign"; }, s => { s.next_cursor.limit = 1; }, s => { s.next_cursor.resource = "methods"; }]) {
    const source = libraryFixture(query, { total: 2, next: structuredClone(next) }); change(source); assert.throws(() => libraryDecode(source, query), PayloadRefused);
  }
  const cursor = libraryDecode(libraryFixture(query, { total: 2, next }), query).next.cursor;
  const later = libraryQuery("cards", query.filters, 1, libraryVersion, cursor);
  assert.throws(() => libraryDecode(libraryFixture(later), later), PayloadRefused); // Repeated last ID cannot publish as the next page.
});

test("library reads accept known empty only in their exact scope and never fabricate absent cards", () => {
  const query = libraryQuery("cards", libraryFilters({ id: "unknown" }));
  const page = libraryDecode(libraryFixture(query, { rows: [], total: 0 }), query);
  assert.equal(page.total, 0n); assert.deepEqual(page.rows, []); assert.equal(page.next, null);
  for (const invalid of [0, 129, true, 1.5]) assert.throws(() => libraryQuery("cards", libraryFilters(), invalid), PayloadRefused);
  assert.throws(() => libraryFilters({ verdict: "READY" }), PayloadRefused);
  assert.throws(() => libraryQuery("cards", libraryFilters({ family: "method-only" })), PayloadRefused);
});

test("library fixed refusals require the corresponding HTTP status and never become a successful empty page", async () => {
  for (const [code, status, expected] of [["CURSOR_CHANGED", 409, "PAGE_CHANGED"], ["LIMIT", 413, "LIMIT"], ["BAD_REQUEST", 400, "BAD_REQUEST"], ["UNAVAILABLE", 503, "UNAVAILABLE"]]) {
    let calls = 0; const client = new PortalReadClient(5_000, { now: () => 10, fetch: async () => { calls++; return new Response(wire({ projection: "private-library/v1", code }), { status, headers: { "content-type": "application/json" } }); } });
    await assert.rejects(client.library(libraryQuery()), e => e.code === expected); assert.equal(calls, 1);
    const wrong = new PortalReadClient(5_000, { now: () => 10, fetch: async () => new Response(wire({ projection: "private-library/v1", code }), { status: 200, headers: { "content-type": "application/json" } }) });
    await assert.rejects(wrong.library(libraryQuery()), e => e.code === "INVALID_RESPONSE");
  }
  const auth = new PortalReadClient(5_000, { now: () => 10, fetch: async () => new Response(null, { status: 403 }) });
  await assert.rejects(auth.library(libraryQuery()), e => e.code === "AUTH_REQUIRED");
});

test("library requests preserve the original h11 bound and never issue an automatic smaller retry", async () => {
  const large = libraryQuery("cards", libraryFilters({ q: "x".repeat(8192) }));
  assert.throws(() => libraryPath(large), LibraryRequestLimitError);
  let calls = 0; const client = new PortalReadClient(5_000, { now: () => 10, fetch: async () => { calls++; throw Error("unexpected request"); } });
  await assert.rejects(client.library(large), e => e.code === "LIMIT"); assert.equal(calls, 0);
  const oversized = libraryFixture(); oversized.rows[0].summary_en = "x".repeat(262144);
  const body = new PortalReadClient(5_000, { now: () => 10, fetch: async () => { calls++; return new Response(wire(oversized), { headers: { "content-type": "application/json" } }); } });
  await assert.rejects(body.library(libraryQuery()), e => e.code === "INVALID_RESPONSE"); assert.equal(calls, 1);
});

test("the actual library GET captures its request before awaits and uses original one-inflight cancellation cleanup", { timeout: FUNCTIONAL_JOURNAL_WAIT_MS }, async () => {
  const started = deferred(), requests = []; let buffered;
  const mutable = { ...libraryQuery(), filters: { ...libraryFilters() } };
  const client = new PortalReadClient(5_000, { now: () => 10, fetch: async (input, init) => {
    requests.push(String(input)); assert.equal(init.method, "GET"); assert.equal(init.credentials, "same-origin"); assert.equal(init.cache, "no-store");
    if (requests.length > 1) return new Response(wire(libraryFixture()), { headers: { "content-type": "application/json" } });
    return new Response(new ReadableStream({ start(c) { buffered = c; }, pull() { started.resolve(); } }), { headers: { "content-type": "application/json" } });
  } });
  const old = client.library(mutable), rejected = assert.rejects(old, e => e.code === "CANCELLED"); await started.promise;
  mutable.resource = "methods"; mutable.filters.id = "foreign";
  const current = await client.library(libraryQuery()); buffered.enqueue(new TextEncoder().encode(wire(libraryFixture()))); buffered.close(); await rejected;
  assert.equal(current.value.resource, "cards"); assert.equal(current.value.filters.id, null); assert.deepEqual(requests, ["/api/v2/library/cards?limit=64", "/api/v2/library/cards?limit=64"]);
});

test("actual library React rendering labels English content, preserves static links and keeps runtime citations explicitly missing", () => {
  const rawId = 'card-<script>inert()</script>', source = libraryFixture(); source.rows[0] = libraryCardFixture(rawId, { summary_en: '<img src=x onerror="inert()">\u202eOriginal English' });
  const page = libraryDecode(source), markup = libraryMarkup(page), ar = libraryMarkup(page, "ar"), offline = libraryMarkup(page, "en", true);
  assert.ok(markup.includes("Original source content in English")); assert.ok(ar.includes("محتوى المصدر الأصلي بالإنجليزية"));
  assert.ok(markup.includes("Original editorial verdict")); assert.ok(markup.includes("pp.2, 4–6")); assert.ok(markup.includes("Original warning"));
  assert.ok(markup.includes('data-library-reference="M-A"')); assert.ok(markup.includes('data-library-reference="M-B"')); assert.ok(markup.includes('href="#library"'));
  assert.ok(markup.includes("Runtime discussion and trial citations are unavailable")); assert.ok(markup.includes("discussion_ids")); assert.ok(markup.includes(">null</dd>"));
  assert.ok(markup.includes("1208925819614629174706193")); assert.ok(markup.includes(libraryVersion)); assert.ok(offline.includes("Retained snapshot"));
  assert.equal(markup.includes("<script>"), false); assert.equal(markup.includes("<img "), false); assert.ok(markup.includes("&lt;script&gt;"));
  assert.equal(markup.includes("GO LIVE"), false); assert.equal(markup.includes("discussion-1"), false);
});

test("library initial React controls are manual, Arabic-capable and remain disabled offline without transport effects", () => {
  let calls = 0; const client = new PortalReadClient(5_000, { now: () => 10, fetch: async () => { calls++; throw Error("manual read required"); } });
  const markup = libraryPanelMarkup(client), ar = libraryPanelMarkup(client, "ar"), offline = libraryPanelMarkup(client, "en", false);
  assert.ok(markup.includes("Read from beginning")); assert.ok(markup.includes("Read current catalogue")); assert.ok(markup.includes('value="8"')); assert.ok(markup.includes("Cards")); assert.ok(markup.includes("Canonical methods"));
  assert.ok(markup.includes("The library has not been read yet")); assert.ok(ar.includes("لم تُقرأ المكتبة بعد"));
  assert.equal(calls, 0); assert.ok((offline.match(/disabled=""/g) ?? []).length >= 4); // Mounted effects and user interactions remain browser controls.
});


// Catalogue fixtures exercise the closed transport; they attest no native registrar or issuer.
const promotionCut = { database_name: "core.db", sequence: 7, row_hash: "a".repeat(64) };
const promotionAfter = { registration_audit_sequence: 3, version_id: "strategy-A@v1.0#12345678" };
function promotionCanonical(value) {
  return wire(value, true).replace(/[\u007f-\uffff]/g, part => "\\u" + part.charCodeAt(0).toString(16).padStart(4, "0"));
}
function promotionNative(changes = {}) {
  return { cut: promotionCut, items: [{ registration: { strategy_version_id: promotionAfter.version_id, origin_stage: "LAB" }, snapshot: { state: null, revision: 0 }, latest_primary_assessment: null, state_origin: null, origins: [], data: { large: 1208925819614629174706193n, cost: "-0.0000000000000000000001", absent: null } }], next_after: promotionAfter, has_more: false, ...changes };
}
function promotionFixture(query = promotionQuery(), native = promotionNative(), nativeText = promotionCanonical(native)) {
  return { v: 2, request_id: "http-promotion", verb: "promotion.catalogue", query: { ...query }, page_base64url: Buffer.from(nativeText, "utf8").toString("base64url") };
}
const promotionDecode = (source, query = promotionQuery()) => decodePromotion(parseJson(wire(source)), query);

test("promotion retains exact native page bytes, nullable cold state and native integer/Decimal text without current-stage inference", () => {
  const native = promotionNative(), expected = promotionCanonical(native), page = promotionDecode(promotionFixture());
  assert.equal(page.nativeText, expected); assert.equal(page.items[0].snapshot.state, null);
  assert.equal(page.items[0].registration.origin_stage, "LAB"); assert.equal(page.items[0].data.large, 1208925819614629174706193n);
  assert.equal(page.items[0].data.cost, "-0.0000000000000000000001"); assert.equal(page.items[0].data.absent, null);
  assert.equal(page.next, null); // Original final next_after is nonnull, but has_more is false.
  assert.equal(Object.hasOwn(page, "stage"), false); assert.equal(Object.hasOwn(page, "approved"), false);
  assert.equal(parseJson("1208925819614629174706193", "promotion-native"), 1208925819614629174706193n);
  assert.throws(() => parseJson("1208925819614629174706193"), PayloadRefused);
  assert.throws(() => parseJson("1", "promotion-unknown"), PayloadRefused);
});

test("promotion cursor matches original Python canonical cut/after bytes and permits a pinned-cut first page", () => {
  const golden = '{"after":{"registration_audit_sequence":3,"version_id":"strategy-A@v1.0#12345678"},"cut":{"database_name":"core.db","row_hash":"' + "a".repeat(64) + '","sequence":7}}';
  const expected = Buffer.from(golden, "ascii").toString("base64url");
  assert.equal(promotionCursorToken(promotionCut, promotionAfter), expected);
  const pinned = promotionCursorToken(promotionCut, null), firstQuery = promotionQuery(8, pinned);
  assert.equal(Buffer.from(pinned, "base64url").toString("ascii"), '{"after":null,"cut":{"database_name":"core.db","row_hash":"' + "a".repeat(64) + '","sequence":7}}');
  const first = promotionDecode(promotionFixture(firstQuery), firstQuery);
  assert.equal(first.query.cursor, pinned); assert.equal(first.next, null);
  assert.equal(new URL(promotionPath(firstQuery), "https://portal.invalid").searchParams.get("cursor"), pinned);
});

test("promotion Next and same-page refresh retain their native cut while an explicit beginning alone drops it", () => {
  const query = promotionQuery(1), page = promotionDecode(promotionFixture(query, promotionNative({ has_more: true })), query);
  assert.equal(page.next, promotionCursorToken(promotionCut, promotionAfter));
  const reduced = promotionQuery(1, page.next), refresh = promotionPinnedQuery(page);
  assert.equal(refresh.cursor, promotionCursorToken(promotionCut, null));
  const following = promotionDecode(promotionFixture(reduced, promotionNative({ next_after: { ...promotionAfter, registration_audit_sequence: 4 } })), reduced);
  assert.equal(following.next, null); assert.equal(promotionPinnedQuery(following).cursor, reduced.cursor);
  assert.equal(promotionQuery(1).cursor, null);
  assert.throws(() => promotionDecode(promotionFixture(reduced, promotionNative({ has_more: true })), reduced), PayloadRefused); // No-progress continuation.
  assert.throws(() => promotionDecode(promotionFixture(reduced, promotionNative({ cut: { ...promotionCut, row_hash: "b".repeat(64) } })), reduced), PayloadRefused);
  assert.throws(() => promotionDecode(promotionFixture(query, promotionNative({ items: [], has_more: true })), query), PayloadRefused);
});

test("promotion retains at most64 snapshots but manual page65 and later keep the native continuation", async () => {
  let history = { snapshots: [], index: 0, omitted: 0n }, requested = promotionQuery(1), calls = 0;
  const historyCut = { ...promotionCut, sequence: 1000 };
  const client = new PortalReadClient(5_000, { now: () => 10, fetch: async input => {
    const request = new URL(String(input), "https://portal.invalid");
    assert.equal(request.searchParams.get("cursor"), requested.cursor);
    calls++;
    const after = { registration_audit_sequence: calls + 3, version_id: `strategy-page-${calls}@v1.0#12345678` };
    const native = promotionNative({ cut: historyCut, next_after: after, has_more: true });
    native.items[0].registration.strategy_version_id = after.version_id;
    return new Response(wire(promotionFixture(requested, native)), { headers: { "content-type": "application/json" } });
  } });
  for (let page = 1; page <= 65; page++) {
    const result = await client.promotion(requested);
    history = promotionHistoryAppend(history, result); // The panel's actual state transition.
    assert.ok(history.snapshots.length <= 64);
    assert.notEqual(result.value.next, null);
    requested = promotionQuery(1, result.value.next);
  }
  assert.equal(calls, 65); assert.equal(history.snapshots.length, 64); assert.equal(history.index, 63); assert.equal(history.omitted, 1n);
  assert.equal(history.snapshots[0].value.items[0].registration.strategy_version_id, "strategy-page-2@v1.0#12345678");
  assert.equal(history.snapshots[63].value.items[0].registration.strategy_version_id, "strategy-page-65@v1.0#12345678");
  const markup = promotionNavigationMarkup(history);
  assert.ok(markup.includes('<button>Next page</button>')); assert.ok(markup.includes('>65</bdi>'));
  assert.ok(markup.includes('Older snapshots no longer retained locally:')); assert.ok(markup.includes('>1</bdi>'));
  const result = await client.promotion(requested);
  history = promotionHistoryAppend(history, result);
  assert.equal(calls, 66); assert.equal(history.snapshots.length, 64); assert.equal(history.omitted, 2n);
  assert.equal(history.snapshots[63].value.items[0].registration.strategy_version_id, "strategy-page-66@v1.0#12345678");
  assert.equal(result.value.cut.row_hash, promotionCut.row_hash);
});

test("promotion native page and cursor UTF8 BOM bytes are refused rather than consumed", () => {
  const query = promotionQuery(), source = promotionFixture(query), canonical = Buffer.from(source.page_base64url, "base64url");
  const bomPage = { ...source, page_base64url: Buffer.concat([Buffer.from([0xef, 0xbb, 0xbf]), canonical]).toString("base64url") };
  assert.throws(() => promotionDecode(bomPage, query), PayloadRefused);
  const cursor = promotionCursorToken(promotionCut, null), cursorBytes = Buffer.from(cursor, "base64url");
  const bomCursor = Buffer.concat([Buffer.from([0xef, 0xbb, 0xbf]), cursorBytes]).toString("base64url");
  assert.throws(() => promotionQuery(8, bomCursor), PayloadRefused);
  assert.equal(promotionDecode(source, query).nativeText, canonical.toString("utf8"));
  assert.equal(promotionQuery(8, cursor).cursor, cursor);
});

test("promotion native canonical ordering uses Python code points for astral keys", () => {
  const query = promotionQuery(), source = '{"cut":{},"has_more":false,"items":[{"\\ue000":"bmp","\\ud800\\udc00":"astral"}],"next_after":null}';
  const page = promotionDecode(promotionFixture(query, null, source), query);
  assert.equal(page.nativeText, source); assert.equal(page.items[0]["\ue000"], "bmp"); assert.equal(page.items[0]["\u{10000}"], "astral");
});

test("promotion refuses foreign family/query, extra fields, malformed native documents and noncanonical base64", () => {
  for (const change of [
    value => { value.v = 1; }, value => { value.v = true; }, value => { value.verb = "learn.status"; }, value => { value.extra = true; },
    value => { value.query.limit = 7; }, value => { value.query.extra = true; }, value => { value.query.cursor = promotionCursorToken(promotionCut, null); },
    value => { value.request_id = "space is not a request id"; }, value => { value.page_base64url += "="; },
    value => { value.page_base64url = Buffer.from([0xc3, 0x28]).toString("base64url"); },
    value => { value.page_base64url = Buffer.from('{"cut":{},"cut":{},"has_more":false,"items":[],"next_after":null}').toString("base64url"); },
    value => { value.page_base64url = Buffer.from('{ "cut":{},"has_more":false,"items":[],"next_after":null}').toString("base64url"); },
  ]) { const source = promotionFixture(); change(source); assert.throws(() => promotionDecode(source), PayloadRefused); }
  for (const native of [promotionNative({ extra: true }), promotionNative({ items: [null] }), promotionNative({ has_more: 1 }), promotionNative({ cut: null }), promotionNative({ next_after: [] })]) assert.throws(() => promotionDecode(promotionFixture(promotionQuery(), native)), PayloadRefused);
  for (const cursor of ["", "===", Buffer.from('{"after":[],"cut":{}}').toString("base64url"), Buffer.from('{"after":null,"cut":{},"extra":0}').toString("base64url")]) assert.throws(() => promotionQuery(8, cursor), PayloadRefused);
  for (const limit of [0, 65, true, 1.5]) assert.throws(() => promotionQuery(limit), PayloadRefused);
});

test("promotion retains whole frame and original h11 request bounds without automatic smaller requests", async () => {
  const oversized = promotionFixture(promotionQuery(), promotionNative({ items: [{ text: "x".repeat(200_000) }] }));
  assert.throws(() => promotionDecode(oversized), PayloadRefused);
  const largeCursor = promotionCursorToken({}, { opaque: "x".repeat(8192) }), query = promotionQuery(8, largeCursor);
  assert.throws(() => promotionPath(query), PromotionRequestLimitError);
  let calls = 0;
  const client = new PortalReadClient(5_000, { now: () => 10, fetch: async () => { calls++; throw Error("unexpected request"); } });
  await assert.rejects(client.promotion(query), error => error.code === "LIMIT"); assert.equal(calls, 0);
});

test("promotion typed refusals require their own HTTP status and do not turn into known empty reads", async () => {
  for (const [detail, code, status, expected] of [["SOURCE_UNAVAILABLE", "UNAVAILABLE", 503, "UNAVAILABLE"], ["CURSOR_CHANGED", "UNAVAILABLE", 409, "PAGE_CHANGED"], ["LIMIT", "LIMIT", 413, "LIMIT"], ["BAD_REQUEST", "BAD_REQUEST", 400, "BAD_REQUEST"]]) {
    const source = { v: 2, request_id: null, verb: "refused", request_verb: "promotion.catalogue", detail, code };
    let calls = 0;
    const client = new PortalReadClient(5_000, { now: () => 10, fetch: async () => { calls++; return new Response(wire(source), { status, headers: { "content-type": "application/json" } }); } });
    await assert.rejects(client.promotion(promotionQuery()), error => error.code === expected); assert.equal(calls, 1);
    const incorrect = new PortalReadClient(5_000, { now: () => 10, fetch: async () => new Response(wire(source), { headers: { "content-type": "application/json" } }) });
    await assert.rejects(incorrect.promotion(promotionQuery()), error => error.code === "INVALID_RESPONSE");
    assert.throws(() => promotionDecode({ ...source, request_verb: "recovery.observations" }), PayloadRefused);
  }
  const peer = new PortalReadClient(5_000, { now: () => 10, fetch: async () => new Response(null, { status: 403 }) });
  await assert.rejects(peer.promotion(promotionQuery()), error => error.code === "AUTH_REQUIRED");
  const wrong = { v: 2, request_id: null, verb: "refused", request_verb: "promotion.catalogue", detail: "CURSOR_CHANGED", code: "LIMIT" };
  assert.throws(() => promotionDecode(wrong), PayloadRefused);
});

test("promotion known-empty pages remain original empty DATA with their exact cut", () => {
  const page = promotionDecode(promotionFixture(promotionQuery(), promotionNative({ items: [], next_after: null })));
  assert.equal(page.items.length, 0); assert.deepEqual(page.cut, parseJson(wire(promotionCut), "promotion-native")); assert.equal(page.next, null);
});

test("promotion GET captures its immutable query and retires a superseded read through the original client", { timeout: FUNCTIONAL_JOURNAL_WAIT_MS }, async () => {
  const started = deferred(), requests = []; let buffered;
  const mutable = { ...promotionQuery() };
  const client = new PortalReadClient(5_000, { now: () => 10, fetch: async (input, init) => {
    requests.push(String(input)); assert.equal(init.method, "GET"); assert.equal(init.credentials, "same-origin"); assert.equal(init.cache, "no-store");
    if (requests.length > 1) return new Response(wire(promotionFixture()), { headers: { "content-type": "application/json" } });
    return new Response(new ReadableStream({ start(controller) { buffered = controller; }, pull() { started.resolve(); } }), { headers: { "content-type": "application/json" } });
  } });
  const old = client.promotion(mutable), rejected = assert.rejects(old, error => error.code === "CANCELLED"); await started.promise;
  mutable.limit = 1; mutable.cursor = promotionCursorToken(promotionCut, null);
  const current = await client.promotion(promotionQuery()); buffered.enqueue(new TextEncoder().encode(wire(promotionFixture()))); buffered.close(); await rejected;
  assert.equal(current.value.query.limit, 8); assert.equal(current.value.query.cursor, null);
  assert.deepEqual(requests, ["/api/v2/promotion/catalogue?limit=8", "/api/v2/promotion/catalogue?limit=8"]);
});

test("promotion React source view keeps cold nulls, full native text and inert markup in retained snapshots", () => {
  const native = promotionNative(), hostile = '<img src=x onerror="inert()"><script>inert()</script>\u202e';
  native.items[0].registration.strategy_version_id = hostile;
  const page = promotionDecode(promotionFixture(promotionQuery(), native)), markup = promotionMarkup(page), retained = promotionMarkup(page, "en", true);
  assert.ok(markup.includes("Original audit cut")); assert.ok(markup.includes("Original record details")); assert.ok(markup.includes("Complete original page data"));
  assert.ok(markup.includes("1208925819614629174706193")); assert.ok(markup.includes("-0.0000000000000000000001")); assert.ok(markup.includes("null"));
  assert.ok(markup.includes("origin_stage")); assert.ok(markup.includes("state_origin")); assert.equal(Object.hasOwn(page, "stage"), false);
  assert.equal(markup.includes("<img "), false); assert.equal(markup.includes("<script>"), false); assert.ok(markup.includes("&lt;img"));
  assert.ok(retained.includes("Retained snapshot")); assert.equal(markup.includes("GO LIVE"), false);
});

test("promotion initial controls require manual reads, preserve Arabic and stay disabled offline", () => {
  let calls = 0; const client = new PortalReadClient(5_000, { now: () => 10, fetch: async () => { calls++; throw Error("manual read required"); } });
  const markup = promotionPanelMarkup(client), ar = promotionPanelMarkup(client, "ar"), offline = promotionPanelMarkup(client, "en", false);
  assert.ok(markup.includes('class="promotion-panel"')); assert.equal(markup.includes('class="learning-panel"'), false);
  assert.ok(markup.includes('value="8"')); assert.ok(markup.includes("Read a new beginning")); assert.ok(markup.includes("Refresh page at the same cut"));
  assert.ok(markup.includes("The promotion catalogue has not been read yet")); assert.ok(ar.includes("لم يُقرأ كتالوج الترقيات بعد"));
  assert.equal(calls, 0); assert.ok((offline.match(/disabled=""/g) ?? []).length >= 2); // Mounted interactions remain browser controls.
});


test("recovery retains64 snapshots while manual65th and66th reads continue the same original dual cut", async () => {
  let history = { snapshots: [], index: 0, omitted: 0n }, requested = recoveryQuery(1), calls = 0;
  const sourceCut = { audit_sequence: 1000, row_hash: "a".repeat(64), outbox_sequence: 1000 };
  const client = new PortalReadClient(5_000, { now: () => 10, fetch: async input => {
    const request = new URL(String(input), "https://portal.invalid");
    assert.equal(request.searchParams.get("cursor"), requested.continuation?.token ?? null);
    calls++;
    const next = { cut: sourceCut, after_outbox_sequence: calls, after_audit_sequence: calls };
    const source = recoveryFixture(requested, { rows: [recoveryRow(recoveryObservation({ unread: true }), calls, calls)], cut: sourceCut, next });
    return new Response(wire(source), { headers: { "content-type": "application/json" } });
  } });
  for (let page = 1; page <= 65; page++) {
    const result = await client.recovery(requested);
    history = recoveryHistoryAppend(history, result); // The RecoveryPanel's actual shared transition.
    assert.ok(history.snapshots.length <= 64); assert.notEqual(result.value.next, null);
    requested = recoveryQuery(1, result.value.next);
  }
  assert.equal(calls, 65); assert.equal(history.snapshots.length, 64); assert.equal(history.index, 63); assert.equal(history.omitted, 1n);
  assert.equal(history.snapshots[0].value.rows[0].outboxSequence, 2n); assert.equal(history.snapshots[63].value.rows[0].outboxSequence, 65n);
  const markup = recoveryNavigationMarkup(history);
  assert.ok(markup.includes('<button>Next page</button>')); assert.ok(markup.includes('>65</bdi>'));
  assert.ok(markup.includes('Older snapshots no longer retained locally:')); assert.ok(markup.includes('>1</bdi>'));
  const result = await client.recovery(requested);
  history = recoveryHistoryAppend(history, result);
  assert.equal(calls, 66); assert.equal(history.snapshots.length, 64); assert.equal(history.omitted, 2n);
  assert.equal(history.snapshots[63].value.rows[0].outboxSequence, 66n);
  assert.ok(history.snapshots.every(snapshot => snapshot.value.cut.audit_sequence === 1000n && snapshot.value.cut.outbox_sequence === 1000n && snapshot.value.cut.row_hash === sourceCut.row_hash));
  for (let step = 0; step < 64; step++) history = recoveryHistoryPrevious(history); // Actual Previous transition, no request.
  assert.equal(calls, 66); assert.equal(history.index, 0); assert.equal(history.omitted, 2n);
  assert.equal(history.snapshots[0].value.rows[0].outboxSequence, 3n);
  const oldest = recoveryNavigationMarkup(history);
  assert.ok(oldest.includes('<button disabled="">Previous snapshot</button>'));
  assert.ok(oldest.includes('<button>Next page</button>')); assert.ok(oldest.includes('>3</bdi>'));
  assert.ok(oldest.includes('Older snapshots no longer retained locally:')); assert.ok(oldest.includes('>2</bdi>'));
});
