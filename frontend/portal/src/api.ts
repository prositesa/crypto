import { MAX_FRAME_BYTES, parseJson, PayloadRefused } from "./json";
import { decodeDiscussions, decodeMarketDetail, decodeMarketPage } from "./protocol";
import type { DiscussionPage, MarketDetail, MarketPage } from "./protocol";
import { readTiming } from "./freshness";
import type { TimedRead } from "./freshness";
import type { Json } from "./json";

export type ReadError = "UNAVAILABLE" | "AUTH_REQUIRED" | "PAGE_CHANGED" | "INVALID_RESPONSE" | "DEADLINE";
export class PortalReadError extends Error {
  constructor(readonly code: ReadError) { super(code); }
}

/** Only the three existing supplier-owned read routes. Cookies remain HttpOnly custody. */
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

  async decisions(): Promise<TimedRead<DiscussionPage>> {
    return this.get("/api/v1/decisions?limit=64", decodeDiscussions);
  }
  async markets(after: string | null = null, revision: bigint | null = null): Promise<TimedRead<MarketPage>> {
    const query = new URLSearchParams({ limit: "64" });
    if (after !== null) {
      if (!/^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}$/.test(after) || revision === null) throw new PayloadRefused();
      query.set("after", after); query.set("revision", revision.toString());
    }
    return this.get(`/api/v1/market/symbols?${query}`, decodeMarketPage);
  }
  async detail(symbol: string): Promise<TimedRead<MarketDetail | null>> {
    if (!/^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}$/.test(symbol)) throw new PayloadRefused();
    const query = new URLSearchParams({ symbol });
    return this.get(`/api/v1/market/snapshot?${query}`, value => decodeMarketDetail(value, symbol));
  }

  private async get<T>(path: string, decode: (value: Json) => T): Promise<TimedRead<T>> {
    this.cancel();
    const startedMonoMs = this.transport.now();
    const controller = new AbortController();
    this.active = controller;
    let deadline = false;
    const timeout = setTimeout(() => { deadline = true; controller.abort(); }, this.requestDeadlineMs);
    let reader: ReadableStreamDefaultReader<Uint8Array> | null = null;
    try {
      const response = await this.transport.fetch(path, {
        method: "GET", credentials: "same-origin", cache: "no-store", redirect: "error",
        referrerPolicy: "no-referrer", headers: { Accept: "application/json" }, signal: controller.signal,
      });
      if (response.status === 401 || response.status === 403) throw new PortalReadError("AUTH_REQUIRED");
      if (response.status === 409) throw new PortalReadError("PAGE_CHANGED");
      if (response.status !== 200) throw new PortalReadError("UNAVAILABLE");
      if (response.headers.get("content-type")?.split(";", 1)[0] !== "application/json" || response.body === null) throw new PayloadRefused();
      const length = response.headers.get("content-length");
      if (length !== null && (!/^(0|[1-9][0-9]*)$/.test(length) || BigInt(length) > BigInt(MAX_FRAME_BYTES))) throw new PayloadRefused();
      reader = response.body.getReader();
      const decoder = new TextDecoder("utf-8", { fatal: true });
      let bytes = 0, body = "";
      while (true) {
        const chunk = await reader.read();
        if (chunk.done) break;
        bytes += chunk.value.byteLength;
        if (bytes > MAX_FRAME_BYTES) throw new PayloadRefused();
        body += decoder.decode(chunk.value, { stream: true });
      }
      body += decoder.decode();
      const value = decode(parseJson(body));
      const receivedMonoMs = this.transport.now();
      if (receivedMonoMs - startedMonoMs >= this.requestDeadlineMs) throw new PortalReadError("DEADLINE");
      return { value, timing: readTiming(startedMonoMs, receivedMonoMs) };
    } catch (error) {
      if (deadline) throw new PortalReadError("DEADLINE");
      if (controller.signal.aborted) throw error;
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
