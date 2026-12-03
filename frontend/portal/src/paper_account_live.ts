/** One PAPER scope subscription and its original READ lane; never a financial producer. */
import { PortalReadClient, PortalReadError } from "./api";
import type { ReadError } from "./api";
import { integer, PayloadRefused } from "./json";
import type { Json } from "./json";
import { paperPageQuery, paperScope } from "./paper_account_transport";
import type { PaperScope } from "./paper_account_transport";
import type { PaperAccountFrame, PaperOrderView, PaperFillView, PaperResultView } from "./paper_account";
import { PortalStream } from "./stream";
import type { StreamFrame, StreamPolicy } from "./stream";

export interface PaperHistory {
  readonly orders: readonly PaperOrderView[];
  readonly fills: readonly PaperFillView[];
  readonly results: readonly PaperResultView[];
  readonly omitted: Readonly<{ orders: boolean; fills: boolean; results: boolean }>;
}
export interface PaperLiveState {
  readonly scopes: readonly PaperScope[];
  readonly selected: PaperScope | null;
  readonly frame: PaperAccountFrame | null;
  readonly history: PaperHistory | null;
  readonly status: "unread" | "loading" | "ready" | "unavailable" | "disconnected" | "failed";
  readonly error: ReadError | null;
  readonly automatic: boolean;
}
export const paperScopeKey = (scope: PaperScope): string => `${scope.venue_id}:${scope.segment}`;
/** Closed metadata from the SAME account stream. This generation is transport DATA only. */
export function paperAccountDirty(frame: StreamFrame, scope: PaperScope): bigint {
  if (frame.topic !== "account" || frame.kind !== "snapshot" && frame.kind !== "delta" || frame.rows.length !== 1) throw new PayloadRefused();
  const row = frame.rows[0]!;
  if (row.size !== 4 || row.get("book") !== "PAPER" || row.get("venue_id") !== scope.venue_id || row.get("segment") !== scope.segment || !row.has("generation")) throw new PayloadRefused();
  return integer(row.get("generation"));
}
const emptyHistory = (): PaperHistory => ({ orders: [], fills: [], results: [], omitted: { orders: false, fills: false, results: false } });
function windowRows<T>(previous: readonly T[], incoming: readonly T[], key: (row: T) => string): { rows: readonly T[]; omitted: boolean } {
  const rows = [...previous];
  let omitted = false;
  for (const row of incoming) {
    const index = rows.findIndex(old => key(old) === key(row));
    if (index >= 0) rows.splice(index, 1);
    rows.push(row);
    if (rows.length > 64) { rows.shift(); omitted = true; }
  }
  return { rows, omitted };
}
/** Only original row objects are retained, in arrival order; no UTC sort or money arithmetic. */
export function paperHistoryAppend(history: PaperHistory, frame: PaperAccountFrame): PaperHistory {
  const orders = windowRows(history.orders, frame.orders, row => JSON.stringify([row.key, row.kind, row.order_id]));
  const fills = windowRows(history.fills, frame.fills, row => JSON.stringify([row.key, row.trade_id]));
  const results = windowRows(history.results, frame.results, row => `${row.source.sequence}:${row.source.event_id}`);
  return { orders: orders.rows, fills: fills.rows, results: results.rows, omitted: {
    orders: history.omitted.orders || orders.omitted, fills: history.omitted.fills || fills.omitted, results: history.omitted.results || results.omitted,
  } };
}

export class PaperAccountController {
  private value: PaperLiveState;
  private stream: PortalStream | null = null;
  private session = 0;
  private dirty = 0;
  private pumping: number | null = null;
  private attemptedDirty = -1;
  private subscribed = false;
  private sourceGeneration: bigint | null = null;
  private stopped = false;
  private suspended = false;

  constructor(private readonly client: PortalReadClient, private readonly policy: StreamPolicy | null, private readonly publish: (state: PaperLiveState) => void) {
    this.value = { scopes: [], selected: null, frame: null, history: null, status: "unavailable", error: null, automatic: policy !== null };
  }
  get state(): PaperLiveState { return this.value; }
  private update(change: Partial<PaperLiveState>): void { this.value = { ...this.value, ...change }; this.publish(this.value); }
  start(): void { if (this.policy !== null && !this.stopped) void this.discover(); else this.update({ status: "unavailable" }); }
  stop(): void { this.stopped = true; this.stopScope(); }
  private stopScope(): void {
    this.session += 1; this.subscribed = false; this.sourceGeneration = null;
    this.client.cancel();
    const stream = this.stream; this.stream = null; stream?.stop();
  }
  /** An explicit user read also works while automatic policy is genuinely unavailable. */
  async discover(): Promise<void> {
    if (this.stopped) return;
    this.stopScope();
    const session = this.session;
    this.update({ status: "loading", error: null });
    try {
      const read = await this.client.paperAccount({ kind: "SCOPES" });
      if (this.stopped || session !== this.session) return;
      if (read.value.kind !== "scopes") throw new PayloadRefused();
      this.update({ scopes: read.value.scopes, selected: null, status: "unread" });
    } catch (error) { if (!this.stopped && session === this.session) this.failed(error); }
  }
  select(scope: PaperScope | null): void {
    if (this.stopped) return;
    let selected: PaperScope | null = null;
    if (scope !== null) {
      const key = paperScopeKey(paperScope(scope as unknown as Json));
      selected = this.value.scopes.find(item => paperScopeKey(item) === key) ?? null;
      if (selected === null) throw new PayloadRefused();
    }
    this.stopScope();
    this.update({ selected, status: selected === null ? "unread" : "loading", error: null });
    if (selected === null) return;
    if (this.policy === null) { this.manualRead(); return; }
    const session = this.session;
    try {
    const stream = new PortalStream({ topics: ["account"], paperScope: selected, policy: this.policy,
      onFrame: frame => {
        if (this.stopped || session !== this.session) return;
        if (frame.kind === "hello") { this.invalidate(); return; }
        if (frame.topic !== "account") return; // Heartbeats never refresh financial facts.
        if (frame.kind === "resync") {
          this.invalidate();
          stream.stop(); stream.start();
          return;
        }
        try {
          const generation = paperAccountDirty(frame, selected);
          if (frame.kind === "delta" && (this.sourceGeneration === null || generation <= this.sourceGeneration)) throw new PayloadRefused();
          this.sourceGeneration = generation;
          if (frame.kind === "snapshot") this.suspended = false;
          this.subscribed = true;
          this.requestRead();
        } catch (error) { this.update({ status: "failed", error: "INVALID_RESPONSE" }); throw error; }
      },
      onState: state => {
        if (this.stopped || session !== this.session || state === "connected") return;
        this.invalidate();
      },
    });
    this.stream = stream;
    stream.start();
    } catch (error) {
      const stream = this.stream; this.stream = null; stream?.stop();
      this.failed(error);
    }
  }
  private invalidate(): void {
    this.subscribed = false; this.sourceGeneration = null; this.dirty += 1;
    this.client.cancel();
    this.update({ status: this.value.error === "INVALID_RESPONSE" ? "failed" : "disconnected" });
  }
  suspend(): void { if (!this.stopped) { this.suspended = true; this.invalidate(); } }
  private manualRead(): void {
    // Readmission is an explicit foreground user read, never a cancelled pump's retry.
    if (document.hidden || !navigator.onLine) { this.suspend(); return; }
    this.suspended = false;
    this.requestRead();
  }
  refresh(): void {
    if (this.stopped || this.value.selected === null) return;
    if (this.policy === null) { this.manualRead(); return; }
    // Automatic admission returns only with a new original account snapshot.
    if (!this.subscribed || this.suspended) { this.update({ status: "disconnected" }); return; }
    this.requestRead();
  }
  private requestRead(): void {
    this.dirty += 1;
    this.update({ status: "loading", error: null });
    this.pump();
  }
  private pump(): void {
    if (this.pumping === this.session) return;
    const session = this.session;
    this.pumping = session;
    void this.drain(session).finally(() => {
      if (this.pumping !== session) return;
      this.pumping = null;
      // A dirty event may arrive after ready publication but before this final microtask.
      if (this.current(session) && this.dirty !== this.attemptedDirty) this.pump();
    });
  }
  private current(session: number): boolean {
    return !this.stopped && !this.suspended && !document.hidden && navigator.onLine && session === this.session && this.value.selected !== null && (this.policy === null || this.subscribed);
  }
  private failed(error: unknown): void {
    this.update({ status: "failed", error: error instanceof PortalReadError ? error.code : "INVALID_RESPONSE" });
  }
  private async drain(session: number): Promise<void> {
    while (this.current(session)) {
      const dirty = this.dirty, scope = this.value.selected!;
      this.attemptedDirty = dirty;
      let after = 0n, cut: string | null = null, history = emptyHistory();
      try {
        while (this.current(session)) {
          const requestedAfter = after;
          const read = await this.client.paperAccount(paperPageQuery(scope, after, 64, cut));
          if (!this.current(session)) return;
          if (read.value.kind !== "page") throw new PayloadRefused();
          const page = read.value;
          if (page.frame.after_sequence !== requestedAfter || page.frame.next_sequence < requestedAfter || page.frame.has_more && page.frame.next_sequence <= requestedAfter) throw new PayloadRefused();
          if (cut !== null && page.cutSha256 !== cut) throw new PayloadRefused();
          cut = page.cutSha256;
          history = paperHistoryAppend(history, page.frame);
          this.update({ frame: page.frame, history, status: "loading" });
          after = page.frame.next_sequence;
          if (!page.frame.has_more) break;
        }
        if (!this.current(session)) return;
        if (dirty === this.dirty) { this.update({ status: "ready", error: null }); return; }
        // An original dirty notification during the read requires a new fresh cut.
      } catch (error) {
        if (!this.current(session)) return;
        this.failed(error);
        if (dirty === this.dirty) return; // No automatic retry of an unchanged failed read.
      }
    }
  }
}
