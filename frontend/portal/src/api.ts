import { exchangeSymbol, MAX_FRAME_BYTES, parseJson, PayloadRefused } from "./json";
import { decodeDiscussions, decodeMarketDetail, decodeMarketPage } from "./protocol";
import type { DiscussionPage, MarketDetail, MarketPage } from "./protocol";
import { readTiming } from "./freshness";
import type { TimedRead } from "./freshness";
import type { IntegerMode, Json } from "./json";
import { accountPath, decodeAccount } from "./account";
import type { AccountContinuation, AccountPage, AccountQuery } from "./account";
import { decodeLearning, learningPath } from "./learning";
import type { LearningPage, LearningQuery } from "./learning";
import { decodeRecovery, recoveryPath } from "./recovery";
import type { RecoveryPage, RecoveryQuery } from "./recovery";
import { decodeSystemStatus, systemStatusPath } from "./system_status";
import type { SystemStatusKind, SystemStatusSnapshot } from "./system_status";
import { decodeLibrary, libraryPath, libraryQuery, LibraryRequestLimitError } from "./library";
import type { LibraryPage, LibraryQuery } from "./library";
import { decodePromotion, promotionPath, promotionQuery, PromotionRequestLimitError } from "./promotion";
import type { PromotionPage, PromotionQuery } from "./promotion";

import { decodePaperAccount, paperAccountPath } from "./paper_account_transport";
import type { PaperReadQuery, PaperReadPage, PaperScopesPage } from "./paper_account_transport";

export type ReadError = "UNAVAILABLE" | "AUTH_REQUIRED" | "PAGE_CHANGED" | "INVALID_RESPONSE" | "DEADLINE" | "CANCELLED" | "BAD_REQUEST" | "LIMIT";
export class PortalReadError extends Error {
  constructor(readonly code: ReadError) { super(code); }
}

/** Only existing supplier-owned read routes. Cookies remain HttpOnly custody. */
export class PortalReadClient {
  private active: AbortController | null = null;
  constructor(
    private readonly requestDeadlineMs: number,
    private readonly transport: { now: () => number; fetch: typeof fetch } = {
      now: () => performance.now(), fetch: (input, init) => fetch(input, init),
    },
  ) {
    if (!Number.isSafeInteger(requestDeadlineMs) || requestDeadlineMs <= 0 || requestDeadlineMs > 2_147_483_647) throw new PayloadRefused();
  }
  cancel(): void { this.active?.abort(); this.active = null; }

  /** Separate cancellation lane with the SAME configured deadline, transport and browser custody. */
  newReadLane(): PortalReadClient { return new PortalReadClient(this.requestDeadlineMs, this.transport); }

  async decisions(): Promise<TimedRead<DiscussionPage>> {
    return this.get("/api/v1/decisions?limit=64", decodeDiscussions, false, "discussion-native");
  }
  async markets(after: string | null = null, revision: bigint | null = null): Promise<TimedRead<MarketPage>> {
    const query = new URLSearchParams({ limit: "64" });
    if (after !== null) {
      exchangeSymbol(after);
      if (revision === null) throw new PayloadRefused();
      query.set("after", after); query.set("revision", revision.toString());
    }
    return this.get(`/api/v1/market/symbols?${query}`, decodeMarketPage);
  }
  async detail(symbol: string): Promise<TimedRead<MarketDetail | null>> {
    exchangeSymbol(symbol);
    const query = new URLSearchParams({ symbol });
    return this.get(`/api/v1/market/snapshot?${query}`, value => decodeMarketDetail(value, symbol));
  }

  async account(query: AccountQuery, continuation: AccountContinuation | null = null): Promise<TimedRead<AccountPage>> {
    return this.get(accountPath(query, continuation), async (value, status) => {
      const decoded = await decodeAccount(value, query, continuation);
      if (decoded.kind === "page") {
        if (status !== 200) throw new PayloadRefused();
        return decoded;
      }
      const expected = decoded.detail === "CURSOR_CHANGED" ? 409 : decoded.code === "PEER_REFUSED" ? 403 : decoded.code === "LIMIT" ? 413 : decoded.code === "BAD_REQUEST" ? 400 : 503;
      if (status !== expected) throw new PayloadRefused();
      throw new PortalReadError(status === 409 ? "PAGE_CHANGED" : status === 413 ? "LIMIT" : status === 400 ? "BAD_REQUEST" : "UNAVAILABLE");
    }, true);
  }

  async learning(query: LearningQuery): Promise<TimedRead<LearningPage>> {
    return this.get(learningPath(query), (value, status) => {
      const decoded = decodeLearning(value, query);
      if (decoded.kind === "page") {
        if (status !== 200) throw new PayloadRefused();
        return decoded;
      }
      const expected = decoded.code === "PEER_REFUSED" ? 403 : decoded.code === "LIMIT" ? 413 : decoded.code === "BAD_REQUEST" ? 400 : 503;
      if (status !== expected) throw new PayloadRefused();
      throw new PortalReadError(status === 413 ? "LIMIT" : status === 400 ? "BAD_REQUEST" : "UNAVAILABLE");
    }, true);
  }

  async recovery(query: RecoveryQuery): Promise<TimedRead<RecoveryPage>> {
    return this.get(recoveryPath(query), async (value, status) => {
      const decoded = await decodeRecovery(value, query);
      if (decoded.kind === "page") {
        if (status !== 200) throw new PayloadRefused();
        return decoded;
      }
      const expected = decoded.detail === "CURSOR_CHANGED" ? 409 : decoded.code === "PEER_REFUSED" ? 403 : decoded.code === "LIMIT" ? 413 : decoded.code === "BAD_REQUEST" ? 400 : 503;
      if (status !== expected) throw new PayloadRefused();
      throw new PortalReadError(status === 409 ? "PAGE_CHANGED" : status === 413 ? "LIMIT" : status === 400 ? "BAD_REQUEST" : "UNAVAILABLE");
    }, true, "recovery-native");
  }

  async systemStatus(kind: SystemStatusKind): Promise<TimedRead<SystemStatusSnapshot>> {
    return this.get(systemStatusPath(kind), (value, status) => {
      const decoded = decodeSystemStatus(value, kind);
      if (decoded.kind !== "refused") {
        if (status !== 200) throw new PayloadRefused();
        return decoded;
      }
      const expected = decoded.code === "PEER_REFUSED" ? 403 : decoded.code === "LIMIT" ? 413 : decoded.code === "BAD_REQUEST" ? 400 : 503;
      if (status !== expected) throw new PayloadRefused();
      throw new PortalReadError(status === 413 ? "LIMIT" : status === 400 ? "BAD_REQUEST" : "UNAVAILABLE");
    }, true, "status-native");
  }

  async library(query: LibraryQuery): Promise<TimedRead<LibraryPage>> {
    const request = libraryQuery(query.resource, query.filters, query.limit, query.version, query.cursor);
    let path: string;
    try { path = libraryPath(request); }
    catch (error) { if (error instanceof LibraryRequestLimitError) throw new PortalReadError("LIMIT"); throw error; }
    return this.get(path, (value, status) => {
      const decoded = decodeLibrary(value, request);
      if (decoded.kind === "page") {
        if (status !== 200) throw new PayloadRefused();
        return decoded;
      }
      const expected = decoded.code === "CURSOR_CHANGED" ? 409 : decoded.code === "LIMIT" ? 413 : decoded.code === "BAD_REQUEST" ? 400 : 503;
      if (status !== expected) throw new PayloadRefused();
      throw new PortalReadError(status === 409 ? "PAGE_CHANGED" : status === 413 ? "LIMIT" : status === 400 ? "BAD_REQUEST" : "UNAVAILABLE");
    }, true);
  }

  async promotion(query: PromotionQuery): Promise<TimedRead<PromotionPage>> {
    const request = promotionQuery(query.limit, query.cursor);
    let path: string;
    try { path = promotionPath(request); }
    catch (error) { if (error instanceof PromotionRequestLimitError) throw new PortalReadError("LIMIT"); throw error; }
    return this.get(path, (value, status) => {
      const decoded = decodePromotion(value, request);
      if (decoded.kind === "page") {
        if (status !== 200) throw new PayloadRefused();
        return decoded;
      }
      const expected = decoded.detail === "CURSOR_CHANGED" ? 409 : decoded.code === "PEER_REFUSED" ? 403 : decoded.code === "LIMIT" ? 413 : decoded.code === "BAD_REQUEST" ? 400 : 503;
      if (status !== expected) throw new PayloadRefused();
      throw new PortalReadError(status === 409 ? "PAGE_CHANGED" : status === 413 ? "LIMIT" : status === 400 ? "BAD_REQUEST" : "UNAVAILABLE");
    }, true);
  }

  async paperAccount(query: PaperReadQuery): Promise<TimedRead<PaperReadPage | PaperScopesPage>> {
    return this.get(paperAccountPath(query), async (value, status) => {
      const decoded = await decodePaperAccount(value, query);
      if (decoded.kind !== "refused") {
        if (status !== 200) throw new PayloadRefused();
        return decoded;
      }
      const expected = decoded.code === "CURSOR_CHANGED" ? 409 : decoded.code === "PEER_REFUSED" ? 403 : decoded.code === "LIMIT" ? 413 : decoded.code === "BAD_REQUEST" ? 400 : 503;
      if (status !== expected) throw new PayloadRefused();
      throw new PortalReadError(status === 409 ? "PAGE_CHANGED" : status === 413 ? "LIMIT" : status === 400 ? "BAD_REQUEST" : "UNAVAILABLE");
    }, true);
  }

  private async get<T>(path: string, decode: (value: Json, status: number) => T | Promise<T>, accountErrors = false, integerMode: IntegerMode = "int64"): Promise<TimedRead<T>> {
    this.cancel();
    const startedMonoMs = this.transport.now();
    const controller = new AbortController();
    this.active = controller;
    const current = () => {
      if (controller.signal.aborted || this.active !== controller) throw new PortalReadError("CANCELLED");
    };
    let deadline = false;
    const timeout = setTimeout(() => { deadline = true; controller.abort(); }, this.requestDeadlineMs);
    let reader: ReadableStreamDefaultReader<Uint8Array> | null = null;
    try {
      const response = await this.transport.fetch(path, {
        method: "GET", credentials: "same-origin", cache: "no-store", redirect: "error",
        referrerPolicy: "no-referrer", headers: { Accept: "application/json" }, signal: controller.signal,
      });
      current();
      if (response.status === 401 || response.status === 403) throw new PortalReadError("AUTH_REQUIRED");
      if (response.status === 409 && !accountErrors) throw new PortalReadError("PAGE_CHANGED");
      if (response.status !== 200 && (!accountErrors || ![400, 409, 413, 503].includes(response.status))) throw new PortalReadError("UNAVAILABLE");
      if (response.headers.get("content-type")?.split(";", 1)[0] !== "application/json" || response.body === null) throw new PayloadRefused();
      const length = response.headers.get("content-length");
      if (length !== null && (!/^(0|[1-9][0-9]*)$/.test(length) || BigInt(length) > BigInt(MAX_FRAME_BYTES))) throw new PayloadRefused();
      reader = response.body.getReader();
      const decoder = new TextDecoder("utf-8", { fatal: true });
      let bytes = 0, body = "";
      while (true) {
        const chunk = await reader.read();
        current();
        if (chunk.done) break;
        bytes += chunk.value.byteLength;
        if (bytes > MAX_FRAME_BYTES) throw new PayloadRefused();
        body += decoder.decode(chunk.value, { stream: true });
      }
      body += decoder.decode();
      const value = await decode(parseJson(body, integerMode), response.status);
      current();
      const receivedMonoMs = this.transport.now();
      if (receivedMonoMs - startedMonoMs >= this.requestDeadlineMs) throw new PortalReadError("DEADLINE");
      return { value, timing: readTiming(startedMonoMs, receivedMonoMs) };
    } catch (error) {
      if (deadline) throw new PortalReadError("DEADLINE");
      if (controller.signal.aborted || this.active !== controller) throw new PortalReadError("CANCELLED");
      if (error instanceof PortalReadError) throw error;
      throw new PortalReadError(error instanceof PayloadRefused ? "INVALID_RESPONSE" : "UNAVAILABLE");
    } finally {
      clearTimeout(timeout);
      controller.abort();
      if (reader !== null) {
        try { await reader.cancel(); } catch { /* Fixed read state is retained; no payload logging. */ }
        reader.releaseLock();
      }
      if (this.active === controller) this.active = null;
    }
  }
}
