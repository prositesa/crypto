# P17-06 iOS trust of a private CA with an IP SAN

- Plan line(s): .cache/p17-design/PLAN.md :1307, :1882; AMENDMENT 3 FN17/FN34 (:1938, :1950)
- Plan text: :1307 "His phone pairing test (UNVERIFIED trust of a private CA on iOS) is recorded at FN35."
- Question: Will an iPhone trust a portal certificate issued by our private CA for an IP address, and what must the certificates carry?
- Answer: Apple documents that a root installed by a profile is NOT trusted for TLS until the user turns it on in Settings > General > About > Certificate Trust Settings. Apple's iOS 13+ rules for TLS server certificates: the name must be in the SAN (CommonName not used), EKU id-kp-serverAuth required, validity at most 825 days, SHA-2 signatures, RSA keys at least 2048 bits (ECDSA P-256 is not restricted by that rule). The 398-day limit does not apply to certificates from user-added roots. Apple does not document IP-address SANs or nameConstraints explicitly.
- Sources (official; accessed 2026-10-23):
  - https://support.apple.com/en-us/102390
    Quote: "that certificate isn't automatically trusted for SSL"
  - https://support.apple.com/en-us/103769
    Quote: "TLS server certificates must contain an ExtendedKeyUsage (EKU) extension containing the id-kp-serverAuth OID."
  - https://support.apple.com/en-us/102028
    Quote: "This change will not affect certificates issued from user-added or administrator-added Root CAs."
- Date: 2026-10-23
- Verdict: NOT WEB-VERIFIABLE (the IP-SAN and nameConstraints acceptance needs his iPhone pairing test at FN35; Apple's certificate rules are VERIFIED, see the evidence file)
- What it changes in the plan: FN34's step "install the new safe-box root certificate" must include its second half: Settings > General > About > Certificate Trust Settings > turn on full trust (installing the profile alone does not trust it for TLS). The portal leaf (FN17, SI9 tls.portal_leaf) must carry SAN IP:172.31.0.2 (plus 172.31.2.2 where used), EKU serverAuth, a SHA-256 signature and validity 365 days (within 825). The 20-year root is not limited by these rules. The critical nameConstraints root is part of the FN35 phone test.
