# What static.okx.com answers for a trade-file key it does not hold (2026-11-27 ~14:18 UTC)

Measured for venues N1 (the OKX ETag re-check): is a removed file answered 404 or 403?

- **Access:** laptop, keyless, User-Agent `history-check/1.0`, 3 requests 1.2 s apart.
- **Script:** `../okx-tools/probe_missing.py`; answers (headers, first 4 KiB of the body) in
  `answers.json`.

| request | status | notes |
|---|---|---|
| HEAD .../monthly/203001/BTC-USDT-SWAP-trades-2030-01.zip?v=1001 (month not published) | **404** | `content-type: application/xml`, `content-length: 79`, `server: Tengine`, `x-cache: Error from cloudfront`, an `etag` (503EFE67...896E, the MD5 of the error body) and a Last-Modified of 2023-12-18 |
| HEAD .../monthly/202201/ZZQX-USDT-SWAP-trades-2022-01.zip?v=1001 (family that never existed) | **404** | the same headers (same `x-oss-request-id`: CloudFront serves one cached error, `age` about 7.5 days) |
| GET of the first URL | **404** | body `<?xml version="1.0" encoding="UTF-8"?><Error><Code>NoSuchKey</Code></Error>` (Aliyun OSS behind Tengine and CloudFront) |

So a key OKX does not hold answers **404 NoSuchKey**, not 403. venues.py now treats a 404 HEAD in
the re-check as definitive (key recorded, gone past, never counted toward the unanswered streak)
and keeps 403 an unanswered HEAD (the module's rate-limit/refusal status, RETRY_STATUSES). The 404
also carries an ETag header, so the re-check must never read an ETag off a non-200 answer (it does
not: only a 200 returns an ETag).

Not measured: the answer for a key that existed and was later removed (no removed key is known);
the probe shows the CDN's answer for an absent key in both a published month and an unpublished one.
