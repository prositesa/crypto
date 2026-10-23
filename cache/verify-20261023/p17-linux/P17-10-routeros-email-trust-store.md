# P17-10 The trust store behind /tool/e-mail certificate-verification=yes

- Plan line(s): .cache/p17-design/PLAN.md :1570 (certificate part), :1862
- Plan text: :1570 "certificate-verification yes if RS0 shows the trust store holds the CA (else yes-without-crl; UNVERIFIED)"
- Question: Which certificates does /tool/e-mail certificate-verification use in RouterOS 7.24, and is a CA import needed?
- Answer: certificate-verification (yes | yes-without-crl | no; default no) validates the chain from the local certificate store; yes-without-crl skips the CRL check. RouterOS 7.24 also has /certificate/settings builtin-trust-store (default "default"), whose current defaults include email: the RouterOS-provided root CAs (/certificate/builtin) are used for e-mail unless he changed that setting. CRL download defaults to no; whether "yes" fails without a CRL is not documented.
- Sources (official; accessed 2026-10-23):
  - https://manual.mikrotik.com/docs/7.24/system-information-and-utilities/e-mail/
    Quote: "Enables trust chain validation from the local certificate store."
  - https://manual.mikrotik.com/docs/7.24/authentication-authorization-accounting/certificates/
    Quote: "The current defaults: fetch mqtt email netwatch container lora dns www reverse-proxy"
- Date: 2026-10-23
- Verdict: VERIFIED (mechanism; the presence of the smtp.gmail.com root in /certificate/builtin is a router read in RS0)
- What it changes in the plan: RS0 becomes concrete: /certificate/settings print (builtin-trust-store covers email) and /certificate/builtin print for the root of smtp.gmail.com's chain; no CA import is expected. A test send with "yes" decides between yes and yes-without-crl, as the plan says.
