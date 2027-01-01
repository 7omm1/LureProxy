# LureProxy plan

[Español](plan.md)

## Next step · Safe Caddy reloads

Automate `SIGUSR1` reloads in the private pilot with the admin API disabled. All 252 requests succeeded during reloads in the [local comparison](seguimiento.en.md#caddy-reload-versus-recreation). Recovery from a failed change remains untested.

- [ ] Save the last verified configuration and run `caddy validate` on the candidate before applying it.
- [ ] Verify that an invalid candidate leaves the active file untouched and sends no signal.
- [ ] After reload, confirm the expected change, origin response and all three decoys over HTTPS without a container restart.
- [ ] Simulate a valid change that fails these checks. Automatically restore and reload the previous configuration, verify recovery and alert the operator if rollback fails.
- [ ] Measure whether connection, rate and concurrency limits hold during reload under active traffic. Check whether the burst budget resets and record results in [Progress](seguimiento.en.md).

## Following milestone · Clean installation

Rehearse a clean v0.3.0 Docker Compose installation on a Linux test host with a single origin and ingress closed. A copy of VoluntMatch with fictional data is the candidate origin. Record the tested commit, procedure, and results in [Progress](seguimiento.en.md).

The rehearsal should verify HTTPS and all three decoys, external origin isolation over IPv4 and IPv6, TLS state persistence after proxy recreation, and operator rollback. Public CA issuance follows in a controlled window as described in the [v0.3.0 notes](release-v0.3.0.md).

## Problem

The aim is to place LureProxy in front of a small site and observe automated traffic without changing the application. A visit to a path the site never offered, such as `/admin-old`, should show when it happened, the address observed by the proxy, and related requests. If a rule later blocks traffic, the operator must understand why and be able to revert it from the panel.

The first installation targets one site on Linux with Docker Compose, locally and with fictional data. Multi-site operation and service to third parties come later.

## Design

Caddy receives HTTPS requests, serves static decoys on selected paths, and forwards other requests to the origin. Before enabling a decoy, verify the path is free and provide a way to disable it. Decoys use fictional content isolated from real accounts, forms, and databases.

Caddy writes JSON access logs; a Python collector stores events in SQLite. A private Laravel and Blade panel reads the database. Caddy must keep serving requests if the panel or collector stops. Panel access requires authentication and a local connection.

The planned event queue must be bounded, as must tracked addresses and disk use, with discarded events counted. Caddy, Laravel and SQLite suffice for the first test site. Redis, Octane, and a Go or Rust decision service remain options if needed.

## Panel

The first panel should show recent activity and service status, with event filters for date, path, address, rule and action. Events should explain what happened and record UTC time, site, observed IP, path without query, method and HTTP status; rules should also include reason and action. A useful user agent may be stored in truncated form.

An IP can belong to an organization, VPN or shared connection. Keep the connection IP separate from an address attributed by a CDN or proxy; accept `Forwarded` or `X-Forwarded-For` only from an explicitly trusted previous hop. A decoy visit warrants review but is not sufficient evidence for a block.

Later, the panel should edit origins, trusted proxies, decoys, exclusions and retention; record who changed what; and expose events and status through an authenticated API or CSV/JSON export. Administrative access will be local or over a private network.

## From observation to blocking

Group requests by IP and time window to inspect patterns, then simulate a rule against known traffic before activation. Limits should support path, address and window settings and exceptions for shared networks. Start IPv6 by address and assess grouping by prefix.

The [pilot](private-origin.md) accepts 128 connections per TCP listener. All HTTPS clients share an initial budget of 200 requests per second, a burst of 100 and 32 concurrent requests. Exceeding the rate or concurrency budget returns `429` and logs the reason. Tune these values with representative traffic. The [publication decision](decisiones/0002-publicacion-bloqueos.en.md) defines validation, application and rollback of versioned rules over a private socket. Deny rules return `403`.

## Data and security

Log only what is needed to understand events; exclude cookies, credentials, tokens, queries and bodies by default. Bound sizes, escape panel values and neutralize spreadsheet formulas in CSV. Evaluate a configurable starting retention of 30 days and a deletion process covering backups. Before serving third parties, seek advice on applicable privacy and retention obligations, including Peru's Law 29733 and its regulations where relevant.

The origin, database and processor should have no published ports in Compose. Restrict external origins through a firewall or private network. Keep the panel on localhost initially; before remote access, test TLS, MFA, CSRF protection, authentication limits, permissions and auditing.

The proxy uses a read-only root filesystem and reduced Linux capabilities. Base images are pinned by digest; CI generates an SBOM, audits panel dependencies and scans the images. Maintaining and updating those references, reviewing the other components' permissions and repeating the scans remain necessary. Keep secrets and persistent data outside the repository. See the [threat model](threat-model.en.md). Link saturation and volumetric DDoS mitigation are outside the initial scope.

## Work order

1. **Phase 0 · Local prototype.** Verify HTTPS forwarding, independent decoys, origin isolation and expected logs. See [tracking](seguimiento.en.md) for current results and gaps.
2. **Phase 1 · One site.** Prepare a clean Compose installation with three to five configurable decoys, processor, SQLite and private panel. Test sessions, WebSockets and uploads with a test site. Start rules in observation; enable blocks after simulation, application and rollback are verified there.
3. **Phase 2 · Operations.** Add auditing, rate-limited alerts, export, retention and metrics. Test restore, restart, load and isolation. Document TLS, updates and backups.
4. **Phase 3 · Multiple sites.** If justified, design accounts, per-site permissions, customer isolation, PostgreSQL and domain provisioning. Before accepting third parties, test cross-account isolation and prepare incident response. Billing depends on whether a managed service is offered.

A test-site installation should cover domain and origin configuration, starting Compose, HTTPS and private panel access, realistic application traffic and observation. A tested route back to the origin is required before changing DNS or enabling blocks.

## Measurements before release

Compare the direct origin, Caddy without rules, and Caddy with decoys and logs. Record hardware, versions, TLS, topology, duration, concurrency, request rate and route mix. Measure p50, p95 and p99 latency, throughput, errors, resource usage and lost events. Local load can be generated with `wrk` or k6. Also test stopping the processor and filling the queue.

Initial goals are less than 20 ms added p95 latency, site availability with panel and processor stopped, and zero blocks against a versioned set of legitimate requests. Secrets in logs, unauthorized administrative access, broken legitimate traffic, or failed rollback must be resolved before v0.1.0.

The selected license is Apache 2.0 and the support scope and private contact address are stated in the security policy. Confirm the mailbox is monitored before making the repository public; once public, enable GitHub private vulnerability reporting. Review of the name and brand remains open; a domain availability check is a snapshot and does not reserve it. Spanish and English READMEs, demonstration, contribution guide and security policy must reflect what was tested for the release. Version 0.1.0 is being prepared as a local testing prototype, not for production or Internet exposure.

## Later ideas

Possible later work includes incident-management integrations, shared rules and reputation signals. Evaluate canaries before use because previewers and scanners can trigger them. TLS fingerprints and challenges need privacy, accessibility and false-positive testing. Deliberately slow responses are outside the MVP because of the cost they can impose on the proxy itself.
