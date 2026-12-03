import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { parseJson, PayloadRefused, PortalReadClient, PortalStream, PaperAccountController, paperPageQuery, decodePaperAccount, decodePaperAccountPayload, paperAccountMarkup } from "../.build/contracts.mjs";

const waitSource = readFileSync(new URL("../../../tests/support/journal_wait.py", import.meta.url), "utf8");
const wait = /FUNCTIONAL_JOURNAL_WAIT_MS:\s*Final\s*=\s*([0-9_]+)/.exec(waitSource);
assert.notEqual(wait, null);
const WAIT_MS = Number(wait[1].replaceAll("_", ""));
// One bounded original Python public-codec producer, not a Store or runtime authority.
const root = fileURLToPath(new URL("../../../", import.meta.url));
const native = JSON.parse(execFileSync("python3", [fileURLToPath(new URL("paper_native_fixture.py", import.meta.url))], {
  cwd: root, env: { ...process.env, PYTHONPATH: fileURLToPath(new URL("../../../src", import.meta.url)) },
  encoding: "utf8", timeout: WAIT_MS, maxBuffer: 4 * 262_144,
}));
const policy = { clientDeadMs: WAIT_MS, reconnectDelaysMs: [WAIT_MS] }; // Functional test resources only.
const scope = (await decodePaperAccount(parseJson(native.scopes), { kind: "SCOPES" })).scopes[0];
const jsonResponse = (body, status = 200) => new Response(body, { status, headers: { "content-type": "application/json" } });
const turn = () => new Promise(resolve => setImmediate(resolve));
function deferred() { let resolve; const promise = new Promise(done => { resolve = done; }); return { promise, resolve }; }
function observations() {
  let value;
  const waiters = [];
  return {
    publish(next) { value = next; for (const waiter of [...waiters]) if (waiter.matches(next)) { waiters.splice(waiters.indexOf(waiter), 1); waiter.resolve(next); } },
    when(matches) { if (value !== undefined && matches(value)) return Promise.resolve(value); return new Promise(resolve => waiters.push({ matches, resolve })); },
  };
}
function browserScope(fetcher) {
  const document = new EventTarget(); document.hidden = false;
  const window = new EventTarget(), navigator = { onLine: true };
  const prior = new Map();
  for (const [name, value] of Object.entries({ document, window, navigator, fetch: fetcher })) {
    prior.set(name, Object.getOwnPropertyDescriptor(globalThis, name));
    Object.defineProperty(globalThis, name, { configurable: true, writable: true, value });
  }
  return { document, window, navigator, restore() { for (const [name, descriptor] of prior) { if (descriptor === undefined) delete globalThis[name]; else Object.defineProperty(globalThis, name, descriptor); } } };
}
function fixture(readPage = async index => jsonResponse(native.pages[index])) {
  const pages = [], streams = [], queued = [];
  const streamWaiters = [];
  const transport = async (input, init) => {
    const path = String(input);
    if (path.startsWith("/api/v1/stream?")) {
      let sender, terminal = false;
      const body = new ReadableStream({ start(controller) { sender = controller; }, cancel() { terminal = true; } });
      const channel = { path, signal: init.signal,
        send(name) { assert.equal(terminal, false); sender.enqueue(new TextEncoder().encode(native.frames[name])); },
      };
      init.signal.addEventListener("abort", () => { if (!terminal) { terminal = true; sender.error(new DOMException("Aborted", "AbortError")); } }, { once: true });
      streams.push(channel); queued.push(channel);
      streamWaiters.shift()?.(queued.shift());
      return new Response(body, { headers: { "content-type": "text/event-stream" } });
    }
    if (path === "/api/v2/paper/accounts/scopes") return jsonResponse(native.scopes);
    const url = new URL(path, "https://portal.invalid");
    assert.equal(url.pathname, "/api/v2/paper/accounts/snapshot");
    assert.equal(url.searchParams.get("venue_id"), scope.venue_id);
    assert.equal(url.searchParams.get("segment"), scope.segment);
    assert.equal(url.searchParams.get("limit"), "64");
    const after = url.searchParams.get("after_sequence"), index = ["0", "22", "44"].indexOf(after);
    assert.notEqual(index, -1);
    assert.equal(url.searchParams.get("expected_cut_sha256"), index === 0 ? null : native.cut_sha256);
    pages.push({ after, signal: init.signal });
    return readPage(index, pages.length, init);
  };
  const browser = browserScope(transport);
  const client = new PortalReadClient(WAIT_MS, { now: () => performance.now(), fetch: transport });
  return { pages, streams, browser, client, nextStream() { return queued.length ? Promise.resolve(queued.shift()) : new Promise(resolve => streamWaiters.push(resolve)); } };
}
async function readyController(value, observation, automatic = true) {
  const owner = new PaperAccountController(value.client, automatic ? policy : null, next => observation.publish(next));
  if (automatic) { owner.start(); await observation.when(state => state.status === "unread"); }
  else { owner.start(); await owner.discover(); }
  return owner;
}

test("original selected PAPER wire keeps unbounded native time and exact cut identity", async () => {
  const originalEnvelope = JSON.parse(native.pages[0]);
  assert.ok(originalEnvelope.body_base64url.length > 4096); // Original 22-fill page exceeds json.text's generic default.
  const page = await decodePaperAccount(parseJson(native.pages[0]), paperPageQuery(scope, 0n, 64, null));
  const oversized = parseJson(native.pages[0]); oversized.body_base64url = "A".repeat(262_145);
  await assert.rejects(decodePaperAccount(oversized, paperPageQuery(scope, 0n, 64, null)), PayloadRefused);
  assert.equal(page.kind, "page");
  assert.equal(page.frame.cut.financial_as_of_utc_ns, 10n ** 30n);
  assert.equal(page.frame.fills[0].event_time_ms, 10n ** 25n + 1n);
  assert.equal(page.cutSha256, native.cut_sha256);
  assert.throws(() => parseJson("9223372036854775808"), PayloadRefused);
  assert.equal(parseJson("9223372036854775808", "paper-native"), 9223372036854775808n);
  assert.throws(() => paperPageQuery(scope, 9223372036854775808n, 64, null), PayloadRefused);
  const body = parseJson(Buffer.from(JSON.parse(native.pages[0]).body_base64url, "base64url").toString("utf8"), "paper-native");
  for (const change of [data => { data.cut.financial_source.event_id = "opaque"; }, data => { data.cut.scope_head.sequence = 0; }, data => { data.cut.scope_head.revision = 0; }, data => { data.cut.audit_database = "core.db"; }, data => { data.cut.financial_as_of_utc_ns = -1; }]) {
    const changed = structuredClone(body); change(changed);
    assert.throws(() => decodePaperAccountPayload(changed), PayloadRefused);
  }
});

test("the one PAPER read lane preserves parent transport configuration and independent cancellation", { timeout: WAIT_MS }, async () => {
  const releases = [], entered = deferred();
  const client = new PortalReadClient(WAIT_MS, { now: () => 0, fetch: (_input, init) => new Promise(resolve => {
    releases.push({ resolve, signal: init.signal }); if (releases.length === 2) entered.resolve();
  }) });
  const lane = client.newReadLane();
  const parent = client.paperAccount({ kind: "SCOPES" });
  const child = lane.paperAccount({ kind: "SCOPES" });
  const cancelled = assert.rejects(child, error => error.code === "CANCELLED");
  try {
    await entered.promise;
    lane.cancel();
    assert.equal(releases[0].signal.aborted, false);
    releases[0].resolve(jsonResponse(native.scopes)); releases[1].resolve(jsonResponse(native.scopes));
    assert.equal((await parent).value.scopes[0].book, "PAPER");
    await cancelled;
  } finally { for (const release of releases) release.resolve(jsonResponse(native.scopes)); client.cancel(); lane.cancel(); }
});

test("original public-codec account snapshot precedes read, all pages drain, last64 rows retain native arrival order", { timeout: WAIT_MS }, async () => {
  const value = fixture(), observation = observations(); let owner;
  try {
    owner = await readyController(value, observation);
    owner.select(scope);
    const stream = await value.nextStream();
    const url = new URL(stream.path, "https://portal.invalid");
    assert.equal(url.searchParams.get("topics"), "account");
    assert.equal(url.searchParams.get("paper_venue_id"), scope.venue_id);
    assert.equal(url.searchParams.get("paper_segment"), scope.segment);
    assert.equal(value.pages.length, 0);
    stream.send("hello"); await turn(); assert.equal(value.pages.length, 0);
    stream.send("snapshot");
    const state = await observation.when(state => state.status === "ready");
    assert.deepEqual(value.pages.map(page => page.after), ["0", "22", "44"]);
    assert.equal(state.frame.after_sequence, 44n); assert.equal(state.frame.next_sequence, 67n);
    assert.equal(state.frame.fills.length, 23); // Original last frame was never replaced by a fabricated aggregate.
    assert.equal(state.history.fills.length, 64); assert.equal(state.history.fills[0].trade_id, "trade-3");
    assert.equal(state.history.fills.at(-1).trade_id, "trade-4"); assert.equal(state.history.omitted.fills, true);
    assert.equal(state.history.fills.filter(row => row.trade_id === "trade-4").length, 1);
    assert.equal(state.history.fills.at(-1).source.sequence, 67n);
    assert.equal(state.history.fills.at(-1).event_time_ms, 1n); // Native update order, not UTC order.
    const markup = paperAccountMarkup(state.frame, state.history, true);
    assert.match(markup, /Earlier rows were omitted/); assert.match(markup, /current-stale/); assert.match(markup, /current state is unknown/);
    stream.send("dirty"); await observation.when(state => state.status === "ready" && value.pages.length === 6);
    stream.send("heartbeat"); await turn(); assert.equal(value.pages.length, 6);
  } finally { owner?.stop(); await turn(); value.browser.restore(); }
});

test("dirty during the original read coalesces into a later fresh-cut read, not a missed update", { timeout: WAIT_MS }, async () => {
  const entered = deferred(), release = deferred();
  const value = fixture(async (index, call) => { if (call === 1) { entered.resolve(); await release.promise; } return jsonResponse(native.pages[index]); });
  const observation = observations(); let owner;
  try {
    owner = await readyController(value, observation); owner.select(scope);
    const stream = await value.nextStream(); stream.send("hello"); stream.send("snapshot"); await entered.promise;
    stream.send("dirty"); release.resolve();
    await observation.when(state => state.status === "ready" && value.pages.length === 6);
    assert.deepEqual(value.pages.map(page => page.after), ["0", "22", "44", "0", "22", "44"]);
  } finally { release.resolve(); owner?.stop(); await turn(); value.browser.restore(); }
});

test("original cursor409 keeps the retained original page unknown and never silently retries", { timeout: WAIT_MS }, async () => {
  let refuse = true;
  const value = fixture(async index => index === 1 && refuse ? jsonResponse(native.changed, 409) : jsonResponse(native.pages[index]));
  const observation = observations(); let owner;
  try {
    owner = await readyController(value, observation); owner.select(scope);
    const stream = await value.nextStream(); stream.send("hello"); stream.send("snapshot");
    const failed = await observation.when(state => state.error === "PAGE_CHANGED");
    assert.equal(failed.frame.next_sequence, 22n); assert.equal(failed.status, "failed");
    await turn(); assert.equal(value.pages.length, 2);
    refuse = false; owner.refresh(); await observation.when(state => state.status === "ready");
    assert.deepEqual(value.pages.map(page => page.after), ["0", "22", "0", "22", "44"]);
  } finally { owner?.stop(); await turn(); value.browser.restore(); }
});

for (const malformed of ["foreign", "unknown_field"]) test(`original stream codec DATA ${malformed} cannot bind to selected PAPER scope`, { timeout: WAIT_MS }, async () => {
  const value = fixture(), observation = observations(); let owner;
  try {
    owner = await readyController(value, observation); owner.select(scope);
    const stream = await value.nextStream(); stream.send("hello"); stream.send(malformed);
    const state = await observation.when(state => state.error === "INVALID_RESPONSE");
    assert.equal(state.status, "failed"); await turn(); assert.equal(stream.signal.aborted, true); assert.equal(value.pages.length, 0);
  } finally { owner?.stop(); await turn(); value.browser.restore(); }
});

test("disconnect and actual new stream epoch retain last frame until a new native account snapshot", { timeout: WAIT_MS }, async () => {
  const value = fixture(), observation = observations(); let owner;
  try {
    owner = await readyController(value, observation); owner.select(scope);
    const stream = await value.nextStream(); stream.send("hello"); stream.send("snapshot");
    const original = await observation.when(state => state.status === "ready");
    value.browser.navigator.onLine = false; value.browser.window.dispatchEvent(new Event("offline"));
    assert.equal(owner.state.status, "disconnected"); assert.equal(owner.state.frame, original.frame);
    value.browser.navigator.onLine = true; value.browser.window.dispatchEvent(new Event("online"));
    const next = await value.nextStream(); next.send("restart_hello"); await turn(); assert.equal(value.pages.length, 3);
    next.send("restart_snapshot"); const current = await observation.when(state => state.status === "ready" && value.pages.length === 6);
    assert.notEqual(current.frame, original.frame); assert.equal(current.frame.cut.source_sequence, 67n);
  } finally { owner?.stop(); await turn(); value.browser.restore(); }
});

test("resync reconnects the same PortalStream and requires a new account snapshot", { timeout: WAIT_MS }, async () => {
  const value = fixture(), observation = observations(); let owner;
  try {
    owner = await readyController(value, observation); owner.select(scope);
    const stream = await value.nextStream(); stream.send("hello"); stream.send("snapshot");
    await observation.when(state => state.status === "ready"); stream.send("resync");
    const next = await value.nextStream(); assert.equal(stream.signal.aborted, true);
    next.send("restart_hello"); await turn(); assert.equal(value.pages.length, 3);
    next.send("restart_snapshot"); await observation.when(state => state.status === "ready" && value.pages.length === 6);
    assert.equal(value.streams.length, 2);
  } finally { owner?.stop(); await turn(); value.browser.restore(); }
});

test("missing qualified policy stays unavailable; manual actual scope reads and cancel do not invent defaults", { timeout: WAIT_MS }, async () => {
  const entered = deferred(), release = deferred();
  const value = fixture(async (index, call) => { if (call === 1) { entered.resolve(); await release.promise; } return jsonResponse(native.pages[index]); });
  const observation = observations(); let owner;
  try {
    owner = new PaperAccountController(value.client, null, state => observation.publish(state)); owner.start();
    assert.equal(owner.state.status, "unavailable"); assert.equal(owner.state.automatic, false); assert.equal(value.pages.length, 0); assert.equal(value.streams.length, 0);
    await owner.discover(); assert.throws(() => owner.select({ book: "PAPER", venue_id: "BYBIT", segment: "BYBIT_LINEAR" }), PayloadRefused);
    owner.select(scope); await entered.promise; owner.select(null); release.resolve(); await turn();
    assert.equal(owner.state.selected, null); assert.equal(owner.state.frame, null); assert.equal(owner.state.status, "unread");
    owner.select(scope); await observation.when(state => state.status === "ready"); assert.equal(value.streams.length, 0);
  } finally { release.resolve(); owner?.stop(); await turn(); value.browser.restore(); }
});

test("original client absolute deadline cannot publish a late native PAPER read", { timeout: WAIT_MS }, async () => {
  let now = 0;
  const client = new PortalReadClient(WAIT_MS, { now: () => now, fetch: async () => { now = WAIT_MS; return jsonResponse(native.scopes); } });
  try { await assert.rejects(client.paperAccount({ kind: "SCOPES" }), error => error.code === "DEADLINE"); }
  finally { client.cancel(); }
});


test("the mounted account controller refuses a second tab stream without retiring its foreign owner", { timeout: WAIT_MS }, async () => {
  const value = fixture(), observation = observations(); let owner, foreign;
  try {
    foreign = new PortalStream({ topics: ["account"], policy, onFrame() {}, onState() {} }); foreign.start();
    const original = await value.nextStream();
    owner = await readyController(value, observation); owner.select(scope);
    assert.equal(owner.state.error, "INVALID_RESPONSE"); assert.equal(owner.state.status, "failed");
    assert.equal(value.streams.length, 1); assert.equal(original.signal.aborted, false); assert.equal(value.pages.length, 0);
    owner.stop(); assert.equal(original.signal.aborted, false);
  } finally { owner?.stop(); foreign?.stop(); await turn(); value.browser.restore(); }
});


test("suspended manual PAPER lane cannot retry or publish until an explicit foreground read", { timeout: WAIT_MS }, async () => {
  const entered = deferred(), release = deferred();
  const value = fixture(async (index, call) => { if (call === 1) { entered.resolve(); await release.promise; } return jsonResponse(native.pages[index]); });
  const observation = observations(); let owner, readyPublications = 0;
  try {
    owner = new PaperAccountController(value.client, null, state => { if (state.status === "ready") readyPublications += 1; observation.publish(state); });
    owner.start(); await owner.discover(); owner.select(scope); await entered.promise;
    value.browser.document.hidden = true; owner.suspend();
    assert.equal(value.pages[0].signal.aborted, true);
    release.resolve(); await turn(); await turn();
    assert.equal(value.pages.length, 1); assert.equal(readyPublications, 0);
    assert.equal(owner.state.status, "disconnected"); assert.equal(owner.state.frame, null);
    owner.refresh(); await turn(); assert.equal(value.pages.length, 1); // Explicit read is still refused while hidden.
    value.browser.document.hidden = false; await turn();
    assert.equal(value.pages.length, 1); assert.equal(readyPublications, 0); // Visibility alone never resumes manual reads.
    owner.refresh(); await observation.when(state => state.status === "ready");
    assert.deepEqual(value.pages.map(page => page.after), ["0", "0", "22", "44"]);
    assert.equal(readyPublications, 1); assert.equal(value.streams.length, 0);
  } finally { release.resolve(); owner?.stop(); await turn(); value.browser.restore(); }
});
