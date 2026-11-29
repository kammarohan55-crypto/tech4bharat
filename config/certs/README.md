# Public CA certificates

`globalsign_gcc_r46_ov_tls_ca_2025.pem`: the public **GlobalSign GCC R46 OV TLS CA 2025** intermediate certificate.

- **Why:** Karnataka government servers (`*.karnataka.gov.in`, e.g. the Horticulture Department office list) send their own certificate without this intermediate. Browsers and Windows fetch it themselves; Python (certifi) cannot.
- **Where it came from:** downloaded on 29 Nov 2026 from the address named in the servers' own certificate (Authority Information Access): `http://secure.globalsign.com/cacert/gsgccr46ovtlsca2025.crt`. It is issued by GlobalSign Root R46, which certifi already trusts.
- **What it does:** `maaru.http.PoliteClient(extra_ca=...)` adds it to certifi's trust store only to complete the chain. Verification stays on; nothing is skipped.
- **Check:** `openssl x509 -in globalsign_gcc_r46_ov_tls_ca_2025.pem -noout -subject -issuer -enddate -fingerprint -sha256`
