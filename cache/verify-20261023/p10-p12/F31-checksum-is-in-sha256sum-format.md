# F31 .CHECKSUM is in sha256sum format

| Field | Value |
|---|---|
| Verdict | VERIFIED |
| Plan line(s) | P12 PLAN:1504, 617 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Is each archive .CHECKSUM a sha256sum line?

## Answer

Yes: each zip has a .CHECKSUM beside it, verified with `sha256sum -c <file>.zip.CHECKSUM`.

## Sources (official only, unless labelled)

1. https://github.com/binance/binance-public-data
   - Quote (words: 19): "Each zip file has a .CHECKSUM file together in the same folder to verify data integrity. sha256sum -c BNBUSDT-1m-2021-01.zip.CHECKSUM"
   - Accessed: 2026-10-23

## What it changes in the plan

None; BT5 can parse the sha256sum line format.
