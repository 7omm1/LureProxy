# LureProxy progress

[Español](seguimiento.md)

## Project status

The local demo for [v0.3.0 in preparation](release-v0.3.0.md) (Spanish) uses Docker Compose. The custom Caddy 2.11.9 build listens on `127.0.0.1`, forwards to an example origin, and serves three decoys: `/admin-old`, `/backup.zip`, and `/.env`. The local panel displays accesses and the block publisher is tested separately. Version references in each measurement describe the test when recorded.

## Caddy reload versus recreation

On January 1, 2027, the [local comparison](private-origin.md#measure-interruptions-during-proxy-replacement) at `e580b59` sampled each trial for at least five seconds. All six downloads completed. Recreation failed 188 of 258 new requests. All 252 probes succeeded across three SIGUSR1 reloads. Each changed the test header without a restart. The admin API remained disabled. Sampling may miss brief interruptions. Image upgrades still require a maintenance window.

| Operation | Successes | Failures | Longest gap (ms) | Confirmation (ms) |
| --- | ---: | ---: | ---: | ---: |
| recreate | 20 | 63 | 3892.7 | 4444.1 |
| recreate | 22 | 61 | 3805.0 | 4415.1 |
| recreate | 28 | 64 | 3459.1 | 4314.9 |
| reload | 84 | 0 | 63.7 | 184.6 |
| reload | 84 | 0 | 63.3 | 193.1 |
| reload | 84 | 0 | 64.3 | 193.9 |

## Requests during proxy recreation

On January 1, 2027, `LUREPROXY_TEST_RECREATE=1 bash tests/private-origin.sh` ran the [a5f15ef rehearsal](private-origin.md#measure-interruptions-during-proxy-replacement). The local origin delayed the final four bytes by three seconds. All three in-flight responses arrived intact. Each replacement passed Docker checks and HTTPS validation with the original CA.

| Trial | Failed new requests | Longest gap between successes (ms) | HTTPS confirmed after Compose (ms) |
| --- | ---: | ---: | ---: |
| 1 | 63 | 3404.1 | 4255.4 |
| 2 | 72 | 3869.3 | 4650.1 |
| 3 | 70 | 4245.4 | 4661.9 |

The last column measures elapsed time from the start of recreation. Gaps include latency and 50 ms pauses between requests. Schedule a maintenance window for single-proxy replacements. Representative traffic remains untested.

## VoluntMatch session continuity

On January 1, 2027, the [local rehearsal](private-origin.md#optional-voluntmatch-rehearsal) added in `7564094` passed on LureProxy `ccce639` with VoluntMatch `e594671`. Before and after recreating only the proxy, six public routes returned 200, three decoys served their content and Docker checks passed. HTTPS validated with the original CA. Reusing the anonymous /contacto cookie recovered the same CSRF token. An independent session received a different token. The origin stayed up. A clean host rehearsal and external verification remain pending.

## Pilot container verification

On January 1, 2027, all 31 Python tests and `bash tests/private-origin.sh` passed at `0c09311`. The [pilot checker](private-origin.md) verified Docker user, privileges, read-only root filesystem, unprivileged port threshold and CPU, memory and task limits before and after configuration rollback. The local example origin rehearsal leaves external IPv4 and IPv6 isolation unverified.

## Local pilot configuration rollback

On January 1, 2027, `bash tests/private-origin.sh` (`7b2efc8`) passed with the example origin. Reduced limits yielded four 429 responses in SQLite, two each for rate and concurrency. Removing the override and recreating the proxy produced a different container ID and restored the original Caddyfile byte for byte. Docker topology checks passed. HTTPS requests to the origin and all three decoys validated against the initial local CA. Full deployment rollback on a clean host, external IPv4 and IPv6 isolation, and public certificate issuance remain unverified.

## VoluntMatch on the private Docker network

On December 28, 2026 (Peru), LureProxy `3aba262` ran with the [private origin profile](private-origin.md), Caddy 2.11.9 and a temporary copy of `voluntmatch-public` at `e594671`. The PHP 8.5.14 development server used a freshly migrated SQLite database, a test account and in-memory mail. Only the proxy published a port, on `127.0.0.1:19443`. The Docker topology and upstream resolution checks passed before and after a proxy restart. HTTPS still validated against the original local CA after restart. External IPv4 and IPv6 isolation and public certificate issuance remain unverified.

All six public routes below returned 200. Login opened an authenticated session, the admin dashboard returned 200 and it redirected after logout. The session cookie had `Secure`, `HttpOnly` and `SameSite=Lax`. The contact form accepted the CSRF token and displayed confirmation. All three decoys served their static page. A 1 MiB plus one byte POST returned 413. The test email, password, form message and CSRF token were absent from the captured proxy logs.

From the proxy's network namespace, a client alternated direct HTTP and proxied HTTPS, opening a fresh connection per request. Each series used six warm-up requests followed by 120 sequential GETs cycling through `/`, `/login`, `/contacto`, `/politica-privacidad`, `/oportunidades` and `/ongs`. All returned 200.

| Route to VoluntMatch | p50 (ms) | p95 (ms) | p99 (ms) |
| --- | ---: | ---: | ---: |
| Direct HTTP | 10.536 | 22.121 | 34.664 |
| LureProxy HTTPS | 13.959 | 28.745 | 35.631 |

The 6.624 ms p95 difference includes TLS. The highest readings across three proxy samples were 7.03% CPU and 22 MiB of memory. This short, sequential run measures local latency only. The collector was paused after backing up 19 events. Collection resumed from the restored copy and imported all 126 proxied requests, including warm-up. A second pass added zero rows.

## Checks performed

- **Verification of commit `7edd13a`.** The [CI run](https://github.com/7omm1/LureProxy/actions/runs/49446204394) succeeded, including the tests and scans configured in the workflow. On December 17, 2026, the Python unit tests and the smoke, origin compatibility, log rotation, reload with rollback and panel tests also passed locally. The `pdo_sqlite` extension was installed but disabled; it was enabled for the PHP command without changing the system configuration.

- **Proxy permissions.** The Caddy container has a read-only root filesystem, drops Linux capabilities except the one needed to bind privileged ports, and prevents gaining additional privileges. The publisher mounts its temporary directory in memory. Integration, origin compatibility, reload, rollback and restart recovery tests passed locally with this configuration.
- **Proxy and decoys.** HTTPS reaches the origin. When it stops, decoys still work and origin requests return `502`; access recovers when it restarts. `POST` to a decoy returns `405`. The first integration test version also passed in [GitHub Actions on December 13, 2026](https://github.com/7omm1/LureProxy/actions/runs/49069809208).
- **Local TLS.** Integration checks the chain and `localhost` name using Caddy's internal CA public certificate. The publisher test uses the same root certificate before and after recreating the proxy while retaining `caddy_data`.
- **Isolation.** The origin is on the internal `backend` network without a published port. An `edge`-only container could reach the proxy; the origin name was absent from that network's DNS and its internal IPv4 address did not accept a connection from there.
- **Logs.** JSON accesses contain connection IP, method, path without query and status. Tests search logs for example cookies, tokens, query values and bodies, verify that a test `X-Forwarded-For` does not replace the observed IP, and check that full request data and response headers are omitted.
- **Rotation.** Docker uses a 10 MB threshold and retains up to three files. At a 4 KB threshold, the recent event remained and the previous marker rotated out. Repeated at the usual threshold with 12,600 long synthetic paths, the three files totaled 25.8 MB, 21.6 MB and 27.3 MB at the end of each batch.
- **Headers.** Caddy has a 32 KiB budget. Automated tests confirm an 8 KiB header reaches the origin over HTTP/1.1 and HTTP/2, and a 64 KiB header receives `431` over HTTP/1.1. In a separate local check, Caddy advertised 33,088 bytes in `SETTINGS_MAX_HEADER_LIST_SIZE` and closed HTTP/2 with `GOAWAY` and `PROTOCOL_ERROR` after five 8 KiB headers.
- **Read time and body.** Local HTTP/1.1 tests confirm closure of incomplete headers or body with the configured 5 s and 15 s timeouts. For a `POST` with `Content-Length`, the origin accepts exactly 1 MiB and the proxy returns `413` for one byte more.
- **SQLite events.** The Python importer reads Caddy accesses and avoids duplicates on repeated reads. The periodic collector stores each site's last successful checkpoint. Compose tests confirm a new run resumes without duplicates.
- **SQLite retention.** Importer and collector accept an optional per-site window in days, using access UTC time. Unit tests cover the exact boundary, replay and site isolation. Compose integration verifies pruning an expired event and resuming collection after restart.
- **Local panel.** Laravel and Blade show up to 100 recent SQLite accesses, filtered by date, site, path, IP, rule and action. The panel shows the collector's last observed Caddy and origin states and distinguishes successful, failed and overdue captures. Tests check authentication, localhost-only access and HTML path escaping.

## Retention measurement

`python3 tests/measure-log-retention.py` uses an isolated Compose project with the usual 10 MB threshold and up to three files. Its five-minute batch targets 400 HTTPS requests per second with 12 connections. The synthetic mix is 80% `GET` and 5% `POST` to the origin, and 15% decoy accesses. The window runs from the oldest to newest access visible through `docker logs` at the end.

On December 13, 2026, on Linux x86-64 with an Intel Core i5-13420H, Caddy 2.10.2 and Docker Compose 5.8.1, **120,000 requests in 300 s** completed at 400/s without errors. Docker retained **88,635 accesses** over **221.59 s**, from 19:47:11.741 to 19:50:53.331 UTC. The initial marker rotated out; the files occupied **28,244,986 bytes**. This window applies to that synthetic rate and mix.

Recovery was also tested after stopping the collector for three batches. With the accelerated 4 KB threshold, Caddy served 603 requests and the collector recovered the 35 still retained by Docker. At 10 MB, Caddy served 12,603 requests with long test paths and markers; the collector recovered 3,209 and 9,394 had already rotated out. Both variants retained previously imported events and a second read made no duplicates. Counts depend on rate and log size.

## Local performance

On December 13, 2026, Peru time, `python3 tests/measure-proxy-performance.py --seconds 6 --rate 200 --workers 12` ran on Linux x86-64 with an Intel Core i5-13420H, Caddy 2.10.2 and Docker Compose 5.8.1. Each configuration completed 1,200 requests, about 200/s, with no errors. The mix was 80% reads, 5% writes to the origin and 15% decoy paths. Only the full configuration served those three paths as decoys.

| Configuration | p50 (ms) | p95 (ms) | p99 (ms) |
| --- | ---: | ---: | ---: |
| Direct origin HTTP | 2.492 | 3.165 | 3.479 |
| Basic Caddy HTTPS | 3.918 | 4.862 | 6.656 |
| LureProxy HTTPS with decoys and logs | 3.707 | 5.023 | 7.209 |

The LureProxy/direct-origin p95 difference was 1.858 ms. This includes protocol and connection-behavior differences. Docker retained all 1,200 LureProxy accesses.

The comparison was repeated on the same machine with `--seconds 30 --rate 200 --workers 12 --sample-resources`. Each configuration completed 6,000 requests without errors and Docker retained all 6,000 LureProxy accesses. p95 was 3.453 ms for direct origin, 4.759 ms for basic Caddy and 4.960 ms for LureProxy.

| Batch | Container | Samples | Mean CPU | Maximum observed CPU | Maximum observed memory |
| --- | --- | ---: | ---: | ---: | ---: |
| Direct origin | Origin | 15 | 30.66% | 35.83% | 13.81 MiB |
| Basic Caddy | Origin | 10 | 31.07% | 34.26% | 13.31 MiB |
| Basic Caddy | Proxy | 10 | 43.09% | 48.62% | 25.34 MiB |
| LureProxy | Origin | 10 | 27.62% | 31.40% | 13.38 MiB |
| LureProxy | Proxy | 10 | 44.40% | 50.70% | 26.92 MiB |

Maxima are `docker stats` samples during load. Performance still needs checking with the final test site.

On December 14, 2026 the six-second synthetic batch was repeated at `--rate 200 --workers 12`, after updating the images and custom Caddy build. On Linux x86-64 with 12 logical CPUs and Docker Compose 5.8.1, each configuration completed 1,200 requests without errors. p95 was 2.772 ms for HTTP origin, 4.187 ms for basic Caddy HTTPS, and 4.382 ms for LureProxy HTTPS; LureProxy p99 was 11.355 ms. The 1.610 ms p95 difference versus origin includes protocol and connection differences. Docker retained all 1,200 accesses. This short batch does not replace a VoluntMatch test or resource measurement.

## What is next

The first phase 1 compatibility test passed with a synthetic origin isolated in Compose. It checks session cookie preservation and attributes, intact multipart binary delivery, `413` for uploads over 1 MiB, and WebSocket message exchange. Repeat with `bash tests/origin-compat.sh`.

The chosen phase 1 site is [VoluntMatch](https://vmatch-demo.up.railway.app/). In a local copy of `voluntmatch-public` (`e594671`), PHP and Caddy 2.10.2 ran on loopback with a freshly migrated SQLite database and local CA. Home, login, contact, privacy, opportunities and NGO directory returned `200` through the proxy. The contact form accepted CSRF and test data, redirected, and displayed confirmation. The session cookie retained `Secure`, `HttpOnly` and `SameSite=Lax`. The proxy returned `413` for a multipart upload over 1 MiB and served all three decoys. The later measurement and search for upload and WebSocket flows are below.

On December 14 the test was repeated with the current LureProxy image and the same VoluntMatch revision extracted to a temporary directory, with fresh SQLite and simulated mail. PHP 8.5 ran its development server on loopback; Caddy ran in a host-networked container to reach it, with a verified local CA. The public demo returned HTTP 200; this test sent it no load or forms. In the copy, `/`, `/login`, `/contacto`, `/politica-privacidad`, `/oportunidades`, and `/ongs` returned 200 through the proxy. The local form accepted CSRF and returned 302 followed by confirmation on the next read.

An exploratory comparison made 120 sequential GET requests per configuration across those six paths, opening a connection per request. Direct HTTP origin p50/p95/p99 were 8.385/18.015/22.056 ms; HTTPS proxy with certificate verification was 12.124/21.395/27.097 ms. There were no HTTP errors and the p95 difference was 3.380 ms. This includes TLS negotiation and uses an empty database and single-process development server; it is neither production capacity nor a load test. A search of this revision's routes, controllers and views did not identify explicit upload or WebSocket flows; it was not an exhaustive audit. Independent synthetic tests of both remain in `tests/origin-compat.sh`.

The same test checks three custom decoy paths and that removed paths return to the origin. The initial list is `proxy/decoy-routes.caddy`; installations can select another file with `LUREPROXY_DECOY_ROUTES`.

A blocking proposal can be simulated against saved site accesses. The report counts matching requests and those that previously succeeded or redirected. Automated tests cover overlapping rules, exceptions and site separation. [Decision 0002](decisiones/0002-publicacion-bloqueos.en.md#simulation-against-stored-accesses) has the command.

The access view groups by site and connection IP in 5, 15 or 60 minute UTC windows, counting requests and blocks. Panel tests verify window changes at nanosecond precision and filter application. Filtered accesses and groups can be downloaded as CSV or JSON; tests cover local authentication, exports beyond the view limit and CSV formula neutralization.

The backup/restore CLI preserves events, checkpoints and collector state in a separate SQLite database. Unit tests restore a copy made with WAL active and check committed transactions are included, pending ones excluded and existing destinations respected. Compose tests resume the collector from the restored database without duplicates.

The collector stores counts from the last successful capture per site. The panel displays them with the latest observation even if the latter failed. Older databases show counts after the next successful capture. The collector can emit local JSON alerts with a persistent per-site rate limit; unit tests cover interval expiry, site separation and recovery, while Compose tests stop and start the origin to check warning, duplicate suppression and recovery.

[Decision 0002](decisiones/0002-publicacion-bloqueos.en.md) defines reload through a private Unix socket. A local test applied `403` to a test path, retained the rule when invalid configuration was rejected, and restored `200` on return to the base. Another rule returned `200` after expiration without reloading because Caddy evaluates time on every request.

The reload suite checks the [versioned legitimate request set](../tests/legitimate-requests.json) with an active rule, including a JSON submission, query paths, paths similar to the blocked path, origin paths and all three decoys. The same-IP block control runs before and after the set. The panel accepts proposals and rollback requests; an operator reviews each saved request and processes it with the publisher CLI, using the same validation and HTTP checks as a direct proposal.

The project began as GhostShield and is now named LureProxy in the repository and configuration. On December 13, 2026, Peru time, [Verisign RDAP for `lureproxy.com`](https://rdap.verisign.com/com/v1/domain/lureproxy.com) returned HTTP 404 and [Namecheap](https://www.namecheap.com/domains/registration/results/?domain=lureproxy.com) showed it available for USD 12.08 per year.

The preliminary search of active Peruvian trademarks in classes 9 and 42 found no exact matches for “LUREPROXY” or “LURE PROXY”. Similarity views showed 118 and 200 results, including “LUREC” in class 42. Similar marks and other intended countries still need review. [Indecopi trademark search](https://pi.indecopi.gob.pe/buscatumarca/)
