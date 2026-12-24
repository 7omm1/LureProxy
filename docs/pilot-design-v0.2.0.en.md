# v0.2.0 public pilot design

[Español](diseno-piloto-v0.2.0.md)

This design remains to be implemented and verified; it is not a deployment guide for the current version. The [scope](scope-v0.2.0.en.md) defines exit criteria, while the [prototype threat model](threat-model.en.md) describes what exists today. Do not expose the current configuration to the Internet.

## Initial topology

```text
Internet ── TCP 80/443 ──> proxy on Linux server ── private network ──> owned origin
                                   │
                                   └── Docker logs ──> collector ──> SQLite
                                                                        │
operator ── SSH or private VPN ──> loopback panel ───────────────────────┘
```

The pilot supports one domain and an operator-managed HTTP origin on a private Docker network on the same host. The origin publishes no host ports. The proxy can reach that network and the Internet for certificates; the origin does not need access to the proxy's public network. The Docker network is not a boundary against the host administrator or other processes with Docker access. CDNs, other proxies in front of LureProxy, and external origins are outside this initial topology and may be designed and verified later.

The public proxy will receive HTTP for validation and HTTPS redirection, and HTTPS for the site. The domain must point to the server and the operator must permit necessary ports in their firewall and hosting provider. Public certificates will use automatic renewal and protected persistent storage; issuance, renewal, and recovery must be tested before the pilot, rather than assuming open ports suffice. The proxy will forward ordinary routes to the origin and serve explicitly selected decoys, without automatically blocking visitors.

The panel and any management API will listen on loopback or be confined to an operator-managed private channel. Remote access will use SSH local forwarding or an operator-managed VPN; panel authentication remains required. Compose will publish no management ports, and the public proxy will expose no administrative routes. SSH, VPN, host, and credential security remain the operator's responsibility. The collector and panel will not be dependencies for serving requests.

Proxy logs will remain in Docker and the collector will read them from the host. SQLite, secrets, backups, certificate data, and administrative state must be kept in private paths with least-privilege permissions. Docker socket access is highly privileged: it will not be given to the panel or public services; the collector's effective permissions must be documented. The experimental blocking publisher is outside the pilot workflow.

## Outstanding risks and tests

| Risk or failure | Planned control and required evidence |
| --- | --- |
| Direct origin or panel access | Do not publish their ports; inspect Compose and firewall and test externally over IPv4 and IPv6 where enabled. Check that the application offers no alternate path to the origin. |
| DNS, TLS, or renewal failure | Verify resolution and HTTPS with the domain name and a trusted CA; exercise renewal and recovery in an appropriate test environment, record results, and alert before expiry. |
| Forged IP or headers | In the direct topology, record the connection IP and do not trust incoming headers for attribution. Test forged headers and document what the origin receives; review configuration before supporting intermediary proxies. |
| Data exposure | Test that queries, headers, and bodies do not appear in logs; paths and addresses may contain sensitive data. Establish retention and deletion for logs, SQLite, and backups, permissions, and backup recovery. |
| Resource exhaustion or event loss | Define limits and alerts for proxy, host, logs, and database; measure behavior under load, full disk, and collector failure, including events lost to rotation. Local limits cannot guarantee protection from volumetric DDoS. |
| Site interruption or false positive | Check decoys do not collide with legitimate paths and that the site's sessions, forms, uploads, and WebSockets work. No automatic blocking. Test return to the origin and account for DNS propagation and certificates. |
| Management or Docker compromise | Verify externally that panel and API do not respond; check local authentication and permissions. Restrict SSH/VPN, secrets, and the Docker socket; record trust dependencies and review privileges before the pilot. |
| Vulnerable dependencies or failed update | Audit dependencies and scan images at the release commit; document updates, backups, and rollback and test them on an isolated installation. |

A focused security review, end-to-end tests on a clean server, and an authorized pilot are required before real traffic. Public deployment, resource controls, renewal, and recovery in this topology have not yet been verified.
