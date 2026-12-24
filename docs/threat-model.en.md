# Threat model — phase 0

[Español](threat-model.md)

For the proposed public pilot's outstanding risks and controls, see the [v0.2.0 design](pilot-design-v0.2.0.en.md).

LureProxy is a local prototype, not a production WAF. Assets include origin availability, logs, the SQLite database, and configuration. The main trust boundaries are client/proxy, proxy/origin, and operator/panel. The panel requires authentication and local access; the database and publisher state require host protection.

| Risk | Mitigation and limits |
| --- | --- |
| Forged IP headers | The connection IP is logged; behind a CDN this is the CDN's IP. The proxy removes `Forwarded` and `X-Real-IP` and Caddy replaces incoming `X-Forwarded-For`, `X-Forwarded-Host`, and `X-Forwarded-Proto` when no trusted proxy is configured. Other identity headers can still reach the origin: do not trust them without a separately verified policy. |
| Direct origin access | The origin has no published port and uses an internal network. Services with access to the host or Docker network are outside this boundary. |
| Credentials in logs | The request object and response headers are removed; only the method, observed IP and path without query are added. Do not put secrets in path segments: they may be logged. |
| Legitimate visitors reaching decoys | Observation only; a single visit neither blocks a visitor nor proves intent. |
| Resource exhaustion from traffic or logs | Docker rotates proxy logs by size; this does not limit other files or mitigate traffic exhaustion. Use only on localhost and monitor disk space. This does not protect against DDoS. |
| Caddy administration API access | Disabled in the basic configuration. The optional publisher uses a private Unix socket; protect its state directory and restrict host access. |
| Dependency vulnerabilities | CI audits Composer and scans images built from digest-pinned bases. High or critical findings fail the check; pinned images require explicit updates. |

Do not expose this prototype to the Internet: traffic limits and production security validation are still missing. Optional SQLite retention and size-based log rotation have different limits; neither alone guarantees time-based retention of all events.
