# Security assessment
**Release decision.** The development branch is available for Ministry staging review. Local defensive verification covers the application and its storage. Deployment approval requires the hosting configuration and an independent Ministry security and data-protection review.

| Area | Implemented control | Verification or remaining check |
| --- | --- | --- |
| Staff identity | Individual accounts, salted scrypt with N=131072, r=8, p=1, interactive bootstrap, deactivation and session revocation | Authenticated access, rejected anonymous access and distinct staff roles exercised. Confirm Ministry account ownership and access review. |
| Sessions and requests | Random server-side sessions stored by digest, HTTP-only strict same-site cookies, HTTPS secure cookie, idle and absolute expiry, origin and anti-forgery checks, login throttling and bounded password-hash concurrency | Missing token, incorrect origin and disallowed staff operations rejected in the local suite. Verify TLS, host routing and per-client limiting at the Ministry edge. |
| Drafts and withdrawal | Independent draft and live revisions, private preview, live-file reference check on every public request, explicit static-file allowlist | Anonymous access to a new draft, its PDF file, stable link and private preview denied. Unpublishing made the public item unavailable. An authorised staff account could preview it before release. |
| Stored content | Parameterised database writes, typed fields, escaped public markup, validated web links, fixed editor fields and narrow dashboard CSP | Local structured editing, role checks and conflicts exercised. Staff cannot edit site code or the approval attribution in the dashboard. |
| Uploads | Size and pixel limits, server-side type validation, image re-encoding, bounded PDF inspection, active features and attachments refused, optional cover conversion with timeout | Unsupported files and mismatched content rejected. PDF and image round trips, duplicate file detection, real browser rendering and downloading exercised. The historical static documents are retained in their original form. |
| Data and recovery | SQLite transactions, immutable historical revisions, protected file aliases, private backups with session invalidation and media verification | Recovery from a separate backup directory served working files and staff accounts. Verify approved encryption, off-host storage, retention and monitoring with Ministry IT. |
| Dependency review | Runtime Python dependencies pinned and advisory results recorded. Public PDF reader uses local PDF.js 3.11.174 with isEvalSupported explicitly false on both loading paths, following Mozilla's documented mitigation. | The 17 pinned Python packages returned no active advisories in the recorded PyPI check. The inherited PDF.js release predates the upstream fix. Review replacement with a supported PDF.js build, operating-system packages, Poppler and container image before production approval. |

## Scope and readiness
The acceptance suite checked HTTP access boundaries, private uploads, stale revisions, permissions, recovery and expected failures. The native service was exercised on loopback. A separate runner built the container, checked Nginx over TLS, verified HSTS and staff route protection, and validated a persistent backup after container recreation. Independent review of the actual host, production load, backups off the host and physical-device behaviour remain Ministry staging checks. Source links embedded in the original public repository may lead to third-party providers. Publishing or withdrawing material controls the repository's copies. It cannot revoke existing downloads, previously public offline copies or third-party originals.

The service collects staff account and audit information. Ministry staff should record the responsible owner, access policy, retention, permitted publication sources and incident procedure under their Data Protection Act governance. Patient case records are outside the system's purpose. Credentials, backup files and live databases belong outside the release and Git.

## References
- [Mozilla PDF.js security advisory and mitigation](https://github.com/mozilla/pdf.js/security/advisories/GHSA-wgrm-67xf-hhpq)
- [OWASP password storage guidance](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
- [Jamaica Office of the Information Commissioner](https://oic.gov.jm/)
- [Dependency evidence](python-advisories.json) and [acceptance results](acceptance.json)
