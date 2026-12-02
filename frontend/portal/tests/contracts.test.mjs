import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parseJson, PayloadRefused, decodeDiscussions, decodeFrame, advance, emptyStream, PortalReadClient, decodeMarketPage, decodeMarketDetail, readTiming, transportBoundMs, displayAgeMs, freshnessStatus, expiryDelayMs, PortalStream } from "../.build/contracts.mjs";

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
