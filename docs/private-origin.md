# Experimental private origin connection

This configuration is an intermediate local test for the [public pilot](pilot-design-v0.2.0.en.md). It is not ready for Internet exposure or real traffic: it uses a localhost certificate and has not passed the pilot's security, operational, or public TLS checks.

`compose.private-origin.yaml` connects the proxy to an existing Docker network and a separately managed HTTP origin. It publishes only the proxy's HTTPS port on `127.0.0.1`. The operator must ensure the origin network is private, the origin does not publish a port, and no other exposed path reaches it. Docker network membership alone does not protect against the host administrator or anyone with Docker access.

The proxy removes incoming `Forwarded` and `X-Real-IP` headers before sending requests to the origin. Caddy replaces incoming `X-Forwarded-For`, `X-Forwarded-Host`, and `X-Forwarded-Proto` when no trusted proxy is configured. Other headers, including vendor-specific identity headers, may reach the origin unchanged: configure the application not to trust them without a verified policy. Removing these two headers can affect applications that rely on them; check compatibility before any pilot.

For an isolated demonstration using the example origin, run `bash tests/private-origin.sh`. The test creates and removes its own network, containers, and proxy volumes. Docker Compose, Python, and curl are required.

Use the private base by itself for loopback testing. Both pilot profiles mount the reviewed `proxy/decoy-routes.caddy` directly, ignore the demo’s `LUREPROXY_DECOY_ROUTES` override and reject the publisher mount. The optional `compose.public.yaml` overlay replaces loopback with TCP 80 and 443 on all interfaces, selects production ACME and separates certificate storage by project and domain. Keep ingress closed pending the [operator checks](release-v0.3.0.md) (Spanish). Never combine it with the demo or staging overlay.

The private and public profiles budget 1 CPU, 256 MiB of memory, and 128 process or thread slots for the proxy. Use Docker Compose 2.24.4 or later for the public overlay. Both profiles use a 2 s origin dial timeout, a 5 s wait for response headers after sending the request, and 15 s timeouts for individual reads from and writes to the HTTP origin. The client-facing write and idle timeouts are both 30 s.

The request-body budget is 1 MiB. Caddy rejects requests declaring a larger body with HTTP 413. For bodies of unknown size, the cap applies when a handler reads the body. Static decoys serve files without processing the body. Legitimate large uploads and slow responses can fail under these budgets. Container memory exhaustion can trigger a restart.

### Pilot identity and existing volumes

The private base, public overlay and ACME test use the `pilot` build target (`lureproxy-pilot:local`). Caddy runs as UID and GID 10001 with all Linux capabilities dropped. The container network namespace allows unprivileged binds starting at port 80. Keep the mounted Caddyfile, startup script, route file and decoy files readable by this user and their mounts read-only.

Fresh named volumes inherit private directories (`0700`) for this identity. **Before upgrading an existing pilot**, stop its proxy and back up both volumes with their ownership and permissions. Keep the same Compose project, files and domain throughout. For the private base, run the following commands from the repository root. For a public installation, append `-f compose.public.yaml` to the Compose array before running the commands and keep ingress closed.

```bash
compose=(docker compose -f compose.private-origin.yaml)
"${compose[@]}" stop proxy
"${compose[@]}" build proxy
"${compose[@]}" run --rm --no-deps --user 0:0 --cap-add CHOWN \
  --cap-add DAC_OVERRIDE --cap-add FOWNER --entrypoint /bin/sh proxy -ec '
  for dir in /data/caddy /config/caddy; do
    test ! -L "$dir"
    mkdir -p "$dir"
    chmod 700 "$dir"
    chown -R 10001:10001 "$dir"
  done'
"${compose[@]}" up -d --wait proxy
```

Confirm the original certificate chain still validates and repeat the topology check below. To roll back, stop the proxy, restore the original volumes from backup and start the previous image with its matching Compose files.

### Pilot traffic limits

Rebuild the custom Caddy image when upgrading. In `proxy/Caddyfile.private-origin` and `proxy/Caddyfile.public`, `pilot_connections 128` limits each TCP listener to 128 accepted connections, including idle sockets and TLS handshakes. Additional connections wait in the operating system backlog and may time out. The profiles use HTTP/1.1 and HTTP/2.

`pilot_limits 200 100 32` replenishes a bucket at 200 requests per second, holds up to 100 tokens and allows 32 active requests. The HTTPS site shares this budget across clients, decoys and origin routes, including concurrent HTTP/2 streams. The public HTTP redirect has its own budget. Rejected requests receive HTTP 429 and `Retry-After: 1`. HTTPS access logs identify `pilot-rate` or `pilot-concurrency`. The panel counts these as blocks and excludes upstream 429 responses without a rule ID.

These are initial test settings. A single busy client can consume the shared budget. Tune the three positive integer arguments with representative traffic and repeat `bash tests/private-origin.sh` to check rejection and recovery. Restarting the proxy resets the buckets.

### Running the pilot

For local testing with a separately managed origin, set `LUREPROXY_ORIGIN_NETWORK` to its existing Docker network name and `LUREPROXY_UPSTREAM` to its network hostname and HTTP port (for example, `app:8000`), then use `docker compose -f compose.private-origin.yaml up -d --build`. Before starting Caddy, the Compose configuration validates that the upstream is an ASCII Docker hostname and port from 1 to 65535. URLs, IP addresses, and Caddyfile syntax are rejected. Use only a trusted network and configuration; validation does not establish that the hostname points to the correct origin. Follow the README's local CA verification steps with `docker compose -f compose.private-origin.yaml` in place of `docker compose`. Stop this proxy with `docker compose -f compose.private-origin.yaml down`; the external network and origin remain separately managed.

Check the selected Docker topology with `python3 proxy/check_private_origin.py --network NETWORK_NAME --proxy PROXY_CONTAINER --origin ORIGIN_CONTAINER`. It requires an internal network with only the running proxy and origin, at least one other network for the proxy, and no additional networks or published ports for the origin. It checks the upstream alias and runs `getent ahosts` inside the proxy to verify that all returned addresses belong to the selected origin. Docker inspection and execution require privileged access. This is a point-in-time check of Docker metadata and name resolution, not proof of external isolation: it does not inspect firewalls, other paths to the application, host processes, the proxy's active Caddy configuration, or HTTP connectivity. Check those independently, including from outside the host, before any public pilot.

The same command checks Docker's configured user (`10001:10001`), unprivileged mode, all capabilities dropped with none added, read-only root filesystem, `no-new-privileges`, and `net.ipv4.ip_unprivileged_port_start=80`. It requires the exact pilot limits of 1 CPU, 256 MiB and 128 tasks. Custom limits also fail this check. Repeat it after each recreation. On failure, keep ingress closed and review the reported settings against the pilot Compose files. Docker metadata alone cannot attest to the running process identity or mounted file permissions.

To collect logs and observe a separately managed container, use `python3 events/collect.py --database /path/to/events.sqlite --site local --compose-file compose.private-origin.yaml --origin-container CONTAINER_NAME_OR_ID`. Reuse the same Compose project name, network and upstream environment variables as the proxy. The collector needs access to Docker, which grants elevated privileges. The observed container must be the one serving the configured upstream; update the argument if it is replaced. Its Docker running state does not establish HTTP reachability or application health. A missing container or failed inspection is reported as unknown and raises `service_state_unavailable` when alerts are enabled; add `--interval 15 --alert-cooldown 300` for periodic collection and alerts.

To also check the application through the local proxy, add `--http-check-url https://localhost:8443/health --http-ca-file /private/path/caddy-root.crt`. Choose an application health path that returns HTTP 200 and is not a decoy. The collector connects to IPv4 loopback regardless of the URL hostname and verifies the TLS certificate for that hostname; it does not follow redirects and reports `http_check_failed` for non-200 responses or connection and TLS failures. For the public overlay, the URL hostname must match the certificate and virtual host; this feature does not verify public DNS or external reachability. It records the result separately from Docker state and shows it in the panel. This is a check of the chosen path through the proxy, not proof that every application function works; health requests also appear in access logs. The URL must use HTTPS and an ASCII hostname without credentials, query, or fragment. Omitting `--http-ca-file` uses system trust. Removing the check option removes its stored status on the next observation.

Public certificate issuance and renewal, remote management, recovery and end-to-end isolation still need validation on the target host.

### Optional VoluntMatch rehearsal

From the LureProxy root, run `bash tests/voluntmatch.sh ../voluntmatch-public` with Bash 4+, Git, tar, Docker Compose, curl, Python 3 and a local `php:8.5-cli` image. Use a trusted checkout with Composer dependencies installed for its committed lockfile. The test archives selected paths from HEAD and copies the local vendor directory. It leaves the checkout's environment, database and runtime caches behind. Use `LUREPROXY_TEST_PORT` to change the default loopback port 19443.

The temporary PHP development server uses fresh SQLite migrations, file sessions and in-memory mail. The test checks six public routes, three decoys and Docker settings twice. It saves an anonymous contact form session locally, verifies that an independent session has a different CSRF token and reuses the first cookie after recreating only the proxy. HTTPS must still validate against the original local CA. The script removes its temporary project, volumes, origin, network and files on exit. It builds the shared local pilot image. Run it separately from other pilot builds.

### Measure interruptions during proxy replacement

Run `LUREPROXY_TEST_RECREATE=1 bash tests/private-origin.sh` on a local Docker host. After the rollback checks, the disposable pilot replaces its proxy three more times, then performs three configuration reloads with a temporary Caddyfile. Each trial samples for at least five seconds. The example origin sends 64 KiB, waits three seconds and sends a four-byte marker. The client reads the first KiB before triggering Compose and verifies the entire remaining body afterwards. A truncated response fails the test.

Each JSON line reports the operation, stream integrity, successful and failed HTTPS probes, longest gap between successful probe completions and elapsed time to the first successful probe started after Compose exited with the expected configuration. Probes use fresh HTTP/1.1 connections, the original CA, a 500 ms socket timeout and a 50 ms pause between attempts. The interval includes sampling and request latency. It cannot establish exact downtime. Treat failures as evidence of a service interruption even if the original stream finishes. Schedule a maintenance window for single-proxy replacements.

For the reload trials the harness changes a test-only response header in a disposable bind mount. It validates the file inside the container, sends [SIGUSR1 to Caddy](https://caddyserver.com/docs/command-line#signals) and checks the new header over HTTPS. The container ID must stay unchanged with zero restarts. The pilot starts with `caddy run --config`, without `--resume` or administrative API changes. The API stays disabled.

This experiment covers a configuration change only. Image upgrades, environment variables and Docker resource changes still require replacement. The temporary file is written in place because replacing a bind-mounted file by rename can leave the container reading the old inode. Do not use this test fixture as a production deployment script. The measurements do not establish continuity of limiter state, HTTP/2 streams or long-lived sessions.
