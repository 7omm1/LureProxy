# v0.2.0 scope: supervised public pilot

[Español](alcance-v0.2.0.md)

The goal is to enable an administrator familiar with Docker Compose to install LureProxy on their own Linux server in front of their own site and observe traffic using decoy routes. The pilot covers one site and one responsible operator. Release depends on completing and verifying the criteria below; this describes future work, not current capabilities.

The published v0.1.0 remains limited to local tests. The current configuration must not be exposed to the Internet. The pilot does not promise comprehensive protection, attack prevention, or guaranteed availability.

## Acceptance criteria

1. **Deployment:** document and test on a clean server the domain, DNS, public ports, trusted TLS certificates and renewal, and origin connection. The origin must be inaccessible directly from the Internet through a private network or equivalent controls; verify this externally. Document DNS and certificate requirements and troubleshooting.
2. **Administration:** keep the panel and management API off the Internet, accessible only locally or over an operator-managed private network. Verify external access is blocked and check authentication, permissions, and protection of host state and secrets. A public administrative interface and built-in MFA are outside this pilot.
3. **Legitimate traffic:** test a representative origin with sessions, forms, uploads, and WebSockets where used; verify that chosen decoy paths do not belong to the site. Validate HTTPS, renewal, restarts, and compatibility before routing real traffic.
4. **Security and resources:** update the threat model for the chosen topology, review isolation and privileges, establish operational resource limits and alerts, and test exhaustion and recovery. Document attacks the product does not mitigate, including volumetric DDoS. Audit dependencies and images and resolve relevant findings before the pilot.
5. **Data:** define and document retention and deletion for SQLite, logs, and backups; restrict access and permissions. Avoid logging queries, headers, bodies, and secrets, and explain that paths and IP addresses can contain sensitive data. The operator must assess applicable privacy obligations.
6. **Observation and rules:** start in observation mode without automatic blocking. Keep experimental blocking out of the pilot workflow until simulation, human review, duration, and rollback are validated with representative traffic. Do not attribute intent to a decoy visit.
7. **Operations and recovery:** document monitoring, alerts, updates, backups, and restoration. Test origin availability with the panel and collector stopped; measure and communicate event loss. Test removing the proxy and returning to the origin, including DNS and certificates where applicable, before receiving real traffic.
8. **Release validation:** record topology, versions, commands, and reproducible results for functional, load, security, and recovery tests. Run CI and a clean installation on the final commit. Perform a focused security review and resolve issues that prevent the pilot before tagging the release.

## Work order

First design the public topology and update the threat model. Then implement deployment, private administrative access, and operational controls; next run integration and recovery tests in an isolated environment. Only after the criteria pass should an authorized, supervised pilot take place and the release be prepared with its limits and results.

Managed service, multiple customers or sites, a publicly exposed panel, volumetric DDoS mitigation, and any guarantee of detecting or blocking every attack are outside scope. General production use requires a later assessment based on pilot results.
