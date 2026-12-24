# LureProxy v0.2.0 exposure audit and hardening plan

**Decision — keep public traffic off the deployment for now.** The reviewed files publish HTTP and HTTPS on host loopback only. Changing the bind address alone would leave the client without a trusted production TLS configuration or an enforced check that all traffic goes through LureProxy.

This static review covers `compose.yaml`, `compose.private-origin.yaml`, `compose.acme-staging.yaml` and files under `proxy/`. The five items below are release risks for a public pilot. Actual VPS reachability, DNS, firewall rules, effective container identities, the client application and panel security remain unverified. No tests or services were run.

## Five critical exposure risks

### 1. Networking — clients could bypass the proxy or reach the wrong origin

The demo keeps its example origin on an internal network with no published port (`compose.yaml:29–52`). The client configuration joins an existing Docker network whose isolation Compose does not enforce (`compose.private-origin.yaml:18–42`). The entrypoint checks hostname and port syntax, then starts Caddy (`proxy/validate-start.sh:26–51`). It cannot establish that the hostname resolves only to the intended container or that the origin has no other public path.

A published origin port or old public endpoint would let traffic skip all proxy controls. A wrong destination could receive client requests over plain HTTP. The separate checker covers internal networking, port bindings and alias uniqueness on the selected network. It explicitly leaves external reachability unverified (`proxy/check_private_origin.py:53–106`).

### 2. TLS — no reviewed profile serves a publicly trusted client hostname

Both regular Caddyfiles serve `https://localhost` with `tls internal` and disable automatic redirects (`proxy/Caddyfile:1–15`, `proxy/Caddyfile.private-origin:1–15`). The domain variant selects the Let's Encrypt staging CA (`proxy/Caddyfile.acme-staging:1–13`). Visitors would encounter a hostname or trust failure. The default host bindings are loopback TCP 8443 and, with staging, 8080. Public ACME challenges cannot reach those listeners directly without additional forwarding (`compose.private-origin.yaml:20–21`, `compose.acme-staging.yaml:3–8`).

The staging Caddyfile also requires `LUREPROXY_UPSTREAM` for routing. The staging overlay supplies only the domain. The private-origin configuration supplies and validates the upstream. Pairing staging with the demo alone omits that setting.

### 3. Availability — parallel requests can exhaust the VPS or client application

The private profile caps headers at 32 KiB, sets 5 s header and 15 s body read deadlines, and limits bodies to 1 MiB in the upstream handler. Decoy routes have their own handler (`proxy/Caddyfile.private-origin:5–10,30–39`, `proxy/decoy-routes.caddy:1–7`). These controls still allow many small simultaneous requests. No explicit request-rate or concurrency budget, upstream response-header deadline, or container CPU, memory or PID ceiling is configured. A slow backend can tie up proxy resources and affect other workloads on the VPS. The 1 MiB cap may also break legitimate client uploads.

### 4. Permissions — a proxy compromise could affect persistent TLS state

The proxy has a read-only root filesystem, drops all capabilities except `NET_BIND_SERVICE`, and prevents privilege escalation. Neither the final image definition nor Compose explicitly selects a non-root user. The effective UID depends on the base image. The named volumes at `/data` and `/config` remain writable across restarts (`proxy/Dockerfile:8–14`, `compose.private-origin.yaml:8–12,22–33`). Excessive host or volume permissions could expose certificate keys or allow persistent state changes. Read-only route mounts still depend on trusted host-side writers.

### 5. Panel and publisher — publishing can replace the client configuration

No panel service or public admin listener appears in scope. The Caddyfiles set `admin off`. The optional publisher enables a private Unix socket and starts from saved JSON when present (`proxy/publisher.compose.yaml:3–19`). The panel's authentication and authorization cannot be assessed here.

The renderer always reads the demo `Caddyfile`, which targets `localhost` and `origin:8000` (`proxy/render_candidate.py:77–83`, `proxy/Caddyfile:14–15,40`). First publication can reload this base before candidate checks. Probes use localhost with certificate verification disabled (`proxy/publish.py:58–63,131–139,158–175`). A publication or restart could therefore replace the client hostname, TLS policy and upstream, causing an outage or misrouting traffic. A successful local probe would provide no assurance for the client domain.

## Minimum changes in impact order

Assume one client hostname, Caddy terminating TLS directly on the VPS, and one origin on the same Docker host. Keep local defaults intact. If the origin is remote, require authenticated, encrypted transport before extending the pilot beyond this topology.

| Order | Change | Evidence required before client traffic |
| --- | --- | --- |
| P0 · 1 | Use `compose.private-origin.yaml` as the standalone base. Keep the demo, panel and publisher overlay out of the pilot. Keep `admin off` and deploy reviewed static routes only. | The effective configuration contains the intended site and upstream, no publisher state or admin socket, and no public management route. A restart preserves the same configuration. |
| P0 · 2 | Give the origin a dedicated internal network shared only with the proxy. Remove origin port publications and old public ingress. Keep the proxy edge network separate. Run the existing topology checker after startup with public ingress closed. Stop rollout on failure. | The checker passes, the upstream resolves uniquely to the intended container from the proxy, and an independent external check confirms no direct origin access over IPv4 or IPv6. |
| P0 · 3 | Add an opt-in public overlay and domain Caddyfile using the validated domain and upstream. Use production ACME with persistent, site-specific storage separate from staging. Publish only proxy TCP 80 for ACME and redirects and TCP 443 for HTTPS. Restrict VPS management to trusted access. | DNS points to the intended VPS on every advertised address. From outside, HTTP redirects to the correct hostname, HTTPS passes normal hostname and chain checks, and the expected client page and decoy are distinct. Confirm certificate persistence after restart and monitor renewal. |
| P1 · 4 | Before admitting client traffic, set CPU, memory and PID budgets with host headroom. Bound upstream response-header waits and concurrent work. Set explicit idle and write deadlines appropriate to the site. Apply rate and connection limits at an available ingress layer covering both handlers. | Establish thresholds from VPS capacity and client traffic. Confirm allowed uploads and slow legitimate responses work. Under controlled excess traffic, requests are shed predictably and the origin and VPS stay responsive. |
| P1 · 5 | Pin a dedicated non-root UID/GID. Provision private writable data and config volumes for that identity. Keep route files operator-owned and read-only in the container. Drop the remaining capability if the selected listener ports permit it. | Verify the runtime UID and capabilities, successful startup and certificate writes, and denial of writes to routes and unrelated host paths. Restrict access to key backups and logs containing IPs and paths. |

**Release and rollback.** Complete all five checks in a restricted rollout before moving client traffic. Record the last working ingress configuration and DNS values. Monitor TLS errors, upstream failures, latency and resource saturation during cutover. If routing, trust or isolation fails, close pilot ingress and restore the previous approved endpoint. Never publish the origin as a fallback.

**Deferred beyond the pilot.** Reconsider panel publication only after reviewing panel access controls, separating the submission queue from trusted snapshots and Docker privileges, rendering from the selected site template, and verifying the real hostname, certificate and upstream on publish and rollback.
