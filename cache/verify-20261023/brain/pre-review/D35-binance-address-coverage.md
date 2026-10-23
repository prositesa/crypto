# D35 Binance address coverage of the DNS address list

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 241-245, 254, 1491
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **CONTRADICTED**

## Question

Do the five Binance names in BR2 cover Binance's endpoints?

## Answer

No. Binance's official docs name more hosts: Spot REST also api-gcp.binance.com, api1-api4.binance.com and the market-data host data-api.binance.vision; spot streams stream.binance.com; the USD-M futures WebSocket API ws-fapi.binance.com. MikroTik itself warns that CDN-served names can resolve differently per query, so a list built from names can miss addresses. Whether the resolved IPs cover all Binance CDN addresses cannot be checked on the web.

## Corrected fact

BR2's five names are incomplete per Binance's official endpoint lists; a DNS-name list can also miss CDN addresses (MikroTik).

## Sources (accessed 2026-10-23)

- https://developers.binance.com/docs/binance-spot-api-docs/rest-api/general-api-information
  - quote: "https://api-gcp.binance.com https://api1.binance.com ... https://api4.binance.com ... https://data-api.binance.vision"
- https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-api-general-info
  - quote: "wss://ws-fapi.binance.com/ws-fapi/v1"
- https://developers.binance.com/docs/binance-spot-api-docs/web-socket-streams
  - quote: "wss://stream.binance.com:9443"
- https://manual.mikrotik.com/docs/firewall-and-quality-of-service/firewall/address-lists/
  - quote: "Names served by CDNs or by round-robin DNS can return different addresses on each query"

## Plan impact

BR2 (lines 241-245): add address-list entries for api-gcp.binance.com, api1.binance.com, api2.binance.com, api3.binance.com, api4.binance.com, data-api.binance.vision, stream.binance.com and ws-fapi.binance.com. Line 254: cite the MikroTik CDN warning; the real control stays "no brain code has any Binance host" (an egress allow-list would be stronger than this deny-list).
