/** P17 portal_stream.py v1. No account or financial projection is inferred from generic rows. */
import { equal, integer, list, matching, object, oneOf, parseJson, PayloadRefused, text } from "./json";
import type { Json } from "./json";
import { paperScope } from "./paper_account_transport";
import type { PaperScope } from "./paper_account_transport";

export const DATA_TOPICS = ["account", "orders", "fills", "positions", "risk", "notify", "marks", "book"] as const;
export type DataTopic = typeof DATA_TOPICS[number];
export type Scalar = string | bigint | number | boolean | null;
export type Row = ReadonlyMap<string, Scalar>;
interface Common { seq: bigint; asOfMs: bigint }
export type StreamFrame =
  | Common & { kind: "hello"; topic: "stream"; epoch: string; topics: readonly DataTopic[] }
  | Common & { kind: "heartbeat"; topic: "stream" }
  | Common & { kind: "snapshot" | "delta"; topic: DataTopic; rows: readonly Row[] }
  | Common & { kind: "resync"; topic: DataTopic; reason: "OVERFLOW" | "SOURCE_RESTARTED" | "UNAVAILABLE" };

export function decodeFrame(data: string): StreamFrame {
  const raw = parseJson(data);
  const initial = object(raw, ["v", "kind", "topic", "seq", "as_of_ms"], ["epoch", "topics", "rows", "reason"]);
  equal(initial.v, 1);
  const kind = oneOf(initial.kind, ["hello", "heartbeat", "snapshot", "delta", "resync"] as const);
  const common = { seq: integer(initial.seq), asOfMs: integer(initial.as_of_ms) };
  if (kind === "hello") {
    const value = object(raw, ["v", "kind", "topic", "seq", "as_of_ms", "epoch", "topics"]);
    equal(value.topic, "stream");
    const topics = list(value.topics, DATA_TOPICS.length).map(value => oneOf(value, DATA_TOPICS));
    if (topics.length === 0 || new Set(topics).size !== topics.length) throw new PayloadRefused();
    return { ...common, kind, topic: "stream", epoch: matching(value.epoch, /^[A-Za-z0-9]{1,32}$/), topics };
  }
  if (kind === "heartbeat") {
    object(raw, ["v", "kind", "topic", "seq", "as_of_ms"]); equal(initial.topic, "stream");
    return { ...common, kind, topic: "stream" };
  }
  const topic = oneOf(initial.topic, DATA_TOPICS);
  if (kind === "resync") {
    const value = object(raw, ["v", "kind", "topic", "seq", "as_of_ms", "reason"]);
    return { ...common, kind, topic, reason: oneOf(value.reason, ["OVERFLOW", "SOURCE_RESTARTED", "UNAVAILABLE"] as const) };
  }
  const value = object(raw, ["v", "kind", "topic", "seq", "as_of_ms", "rows"]);
  const rows = list(value.rows, 500).map(value => {
    const result = new Map<string, Scalar>();
    const pairs = list(value, 64);
    if (pairs.length === 0) throw new PayloadRefused();
    for (const pair of pairs) {
      const entry = list(pair, 2);
      if (entry.length !== 2) throw new PayloadRefused();
      const key = matching(entry[0], /^[a-z][a-z0-9_]{0,63}$/);
      const scalar: Json | undefined = entry[1];
      if (result.has(key) || scalar === undefined || typeof scalar === "object" && scalar !== null) throw new PayloadRefused();
      if (typeof scalar === "string") text(scalar, 512);
      result.set(key, scalar);
    }
    return result;
  });
  if (kind === "delta" && rows.length === 0) throw new PayloadRefused();
  return { ...common, kind, topic, rows };
}

export interface StreamState {
  epoch: string | null;
  seq: bigint | null;
  topics: readonly DataTopic[];
  ready: ReadonlySet<DataTopic>;
  lastEventId: string | null;
}
export function emptyStream(): StreamState {
  return { epoch: null, seq: null, topics: [], ready: new Set(), lastEventId: null };
}

/** Snapshot/delta content is decoded by the topic's original producer adapter before rendering. */
export function advance(state: StreamState, frame: StreamFrame, eventId: string): StreamState {
  const id = matching(eventId, /^[A-Za-z0-9]{1,32}\.(?:0|[1-9][0-9]{0,18})$/);
  if (frame.kind === "hello") {
    if (state.seq !== null || id !== `${frame.epoch}.${frame.seq}`) throw new PayloadRefused();
    return { epoch: frame.epoch, seq: frame.seq, topics: frame.topics, ready: new Set(), lastEventId: id };
  }
  if (state.seq === null || frame.seq !== state.seq + 1n || id !== `${state.epoch}.${frame.seq}`) throw new PayloadRefused();
  const ready = new Set(state.ready);
  if (frame.topic !== "stream") {
    if (!state.topics.includes(frame.topic)) throw new PayloadRefused();
    if (frame.kind === "resync") ready.delete(frame.topic);
    else if (frame.kind === "snapshot") ready.add(frame.topic);
    else if (!ready.has(frame.topic)) throw new PayloadRefused();
  }
  return { ...state, seq: frame.seq, ready, lastEventId: id };
}

export interface StreamPolicy {
  /** Values are supplied by the qualified server configuration, never calibrated here. */
  clientDeadMs: number;
  reconnectDelaysMs: readonly number[];
}
export interface StreamOptions {
  topics: readonly DataTopic[];
  policy: StreamPolicy;
  readonly paperScope?: PaperScope;
  onFrame: (frame: StreamFrame, state: StreamState) => void;
  onState: (state: "connecting" | "connected" | "disconnected" | "hidden" | "stopped") => void;
}
export interface StreamFailure {
  readonly generation: number;
  readonly code: "STREAM_REFUSED" | "STREAM_FAILED" | "CLEANUP_FAILED";
}

let active: PortalStream | null = null;

export class PortalStream {
  private state = emptyStream();
  private readonly paperScope: PaperScope | undefined;
  private controller: AbortController | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private deadTimer: ReturnType<typeof setTimeout> | null = null;
  private stopped = true;
  private attempt = 0;
  private generation = 0;
  private resumeId: string | null = null;
  private failures: StreamFailure[] = [];

  /** Fixed, bounded failure facts remain readable even when cancellation already stopped the UI. */
  get failureHistory(): readonly StreamFailure[] { return this.failures.slice(); }

  private failed(generation: number, code: StreamFailure["code"]): void {
    this.failures = [...this.failures.slice(-7), { generation, code }];
  }

  constructor(private readonly options: StreamOptions) {
    this.paperScope = options.paperScope === undefined ? undefined : paperScope(options.paperScope as unknown as Json);
    if (options.topics.length === 0 || options.topics.length > DATA_TOPICS.length ||
        new Set(options.topics).size !== options.topics.length || options.topics.some(value => !DATA_TOPICS.includes(value)) ||
        !Number.isSafeInteger(options.policy.clientDeadMs) || options.policy.clientDeadMs <= 0 || options.policy.clientDeadMs > 2_147_483_647 ||
        options.policy.reconnectDelaysMs.length === 0 || options.policy.reconnectDelaysMs.length > 8 ||
        options.policy.reconnectDelaysMs.some(value => !Number.isSafeInteger(value) || value <= 0 || value > 2_147_483_647)) throw new PayloadRefused();
  }

  start(): void {
    if (!this.stopped) return;
    if (active !== null && active !== this) throw new PayloadRefused();
    active = this;
    this.stopped = false;
    document.addEventListener("visibilitychange", this.visibility);
    window.addEventListener("offline", this.visibility);
    window.addEventListener("online", this.visibility);
    this.visibility();
  }

  stop(): void {
    this.stopped = true;
    this.closeConnection();
    document.removeEventListener("visibilitychange", this.visibility);
    window.removeEventListener("offline", this.visibility);
    window.removeEventListener("online", this.visibility);
    if (active === this) active = null;
    this.options.onState("stopped");
  }

  private visibility = (): void => {
    if (this.stopped) return;
    this.closeConnection();
    if (document.hidden) this.options.onState("hidden");
    else if (!navigator.onLine) this.options.onState("disconnected");
    else void this.connect();
  };

  private current(generation: number, controller: AbortController): boolean {
    return generation === this.generation && this.controller === controller &&
      !this.stopped && !controller.signal.aborted && !document.hidden && navigator.onLine;
  }

  private closeConnection(): void {
    this.generation += 1;
    this.controller?.abort(); this.controller = null;
    if (this.reconnectTimer !== null) clearTimeout(this.reconnectTimer);
    if (this.deadTimer !== null) clearTimeout(this.deadTimer);
    this.reconnectTimer = this.deadTimer = null;
    this.state = emptyStream();
  }

  private armDeadline(controller: AbortController): void {
    if (this.deadTimer !== null) clearTimeout(this.deadTimer);
    this.deadTimer = setTimeout(() => controller.abort(), this.options.policy.clientDeadMs);
  }

  private async connect(): Promise<void> {
    if (this.stopped || document.hidden || !navigator.onLine) return;
    const generation = ++this.generation;
    const controller = new AbortController();
    this.controller = controller;
    this.state = emptyStream();
    let reader: ReadableStreamDefaultReader<Uint8Array> | null = null;
    try {
      this.options.onState("connecting");
      if (!this.current(generation, controller)) return;
      this.armDeadline(controller);
      const headers: Record<string, string> = { Accept: "text/event-stream" };
      if (this.resumeId !== null) headers["Last-Event-ID"] = this.resumeId;
      const query = new URLSearchParams({ topics: this.options.topics.join(",") });
      if (this.paperScope !== undefined) {
        query.set("paper_venue_id", this.paperScope.venue_id);
        query.set("paper_segment", this.paperScope.segment);
      }
      const response = await fetch(`/api/v1/stream?${query}`, {
        method: "GET", headers, credentials: "same-origin", cache: "no-store",
        redirect: "error", referrerPolicy: "no-referrer", signal: controller.signal,
      });
      if (response.body !== null) reader = response.body.getReader();
      if (!this.current(generation, controller)) return;
      if (response.status !== 200 || response.headers.get("content-type")?.split(";", 1)[0] !== "text/event-stream" || reader === null) throw new PayloadRefused();
      const decoder = new TextDecoder("utf-8", { fatal: true });
      let buffer = "", data = "", eventId = "";
      let eventBytes = 0;
      const receive = (line: string): boolean => {
        if (!this.current(generation, controller)) return false;
        if (line === "") {
          if (data !== "") {
            const frame = decodeFrame(data.slice(0, -1));
            const next = advance(this.state, frame, eventId);
            if (frame.kind === "hello" && (next.topics.length !== this.options.topics.length ||
                next.topics.some(topic => !this.options.topics.includes(topic)))) throw new PayloadRefused();
            if (!this.current(generation, controller)) return false;
            this.state = next; this.resumeId = next.lastEventId;
            this.armDeadline(controller);
            this.attempt = 0;
            this.options.onFrame(frame, next);
            if (!this.current(generation, controller)) return false;
            this.options.onState("connected");
            if (!this.current(generation, controller)) return false;
          }
          data = ""; eventId = ""; eventBytes = 0;
          return true;
        }
        eventBytes += new TextEncoder().encode(line).length;
        if (eventBytes > 262_144) throw new PayloadRefused();
        if (line.startsWith(":")) return true;
        const colon = line.indexOf(":");
        const field = colon < 0 ? line : line.slice(0, colon);
        const value = colon < 0 ? "" : line.slice(colon + 1).replace(/^ /, "");
        if (field === "data") data += `${value}\n`;
        else if (field === "id") {
          if (eventId !== "") throw new PayloadRefused();
          eventId = value;
        } else if (field !== "event" && field !== "retry") throw new PayloadRefused();
        return true;
      };
      while (this.current(generation, controller)) {
        const chunk = await reader.read();
        if (!this.current(generation, controller)) return;
        if (chunk.done) break;
        buffer += decoder.decode(chunk.value, { stream: true });
        if (buffer.length > 262_144) throw new PayloadRefused();
        let lineEnd = buffer.indexOf("\n");
        while (lineEnd >= 0) {
          if (!this.current(generation, controller)) return;
          const line = buffer.slice(0, lineEnd).replace(/\r$/, "");
          buffer = buffer.slice(lineEnd + 1);
          if (!receive(line)) return;
          lineEnd = buffer.indexOf("\n");
        }
      }
      decoder.decode();
    } catch (error) {
      if (!(controller.signal.aborted && error instanceof DOMException && error.name === "AbortError")) {
        this.failed(generation, error instanceof PayloadRefused ? "STREAM_REFUSED" : "STREAM_FAILED");
      }
    } finally {
      controller.abort();
      if (reader !== null) {
        let cleanupTimer: ReturnType<typeof setTimeout> | undefined;
        try {
          await Promise.race([
            reader.cancel(),
            new Promise<never>((_resolve, reject) => {
              cleanupTimer = setTimeout(() => reject(new Error("STREAM_CLEANUP_DEADLINE")), this.options.policy.clientDeadMs);
            }),
          ]);
        } catch {
          this.failed(generation, "CLEANUP_FAILED");
        } finally {
          if (cleanupTimer !== undefined) clearTimeout(cleanupTimer);
          try { reader.releaseLock(); } catch { this.failed(generation, "CLEANUP_FAILED"); }
        }
      }
      if (generation === this.generation && this.controller === controller) {
        if (this.deadTimer !== null) clearTimeout(this.deadTimer);
        this.deadTimer = null; this.controller = null; this.state = emptyStream();
        if (!this.stopped && !document.hidden) {
          try { this.options.onState("disconnected"); }
          catch { this.failed(generation, "STREAM_FAILED"); return; }
          if (generation !== this.generation || this.stopped || document.hidden || !navigator.onLine) return;
          const delays = this.options.policy.reconnectDelaysMs;
          const delay = delays[Math.min(this.attempt++, delays.length - 1)]!;
          this.reconnectTimer = setTimeout(() => {
            if (generation !== this.generation || this.stopped || document.hidden || !navigator.onLine) return;
            this.reconnectTimer = null;
            void this.connect();
          }, delay);
        }
      }
    }
  }
}
