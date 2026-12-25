<h1><img src="assets/lureproxy-logo.jpeg" alt="" width="52" align="center"> LureProxy</h1>

[Español](README.es.md)

LureProxy is a local traffic-observation prototype using Caddy, a sample origin, decoy routes, a Python event collector, SQLite, and an optional Laravel panel. It is not ready for Internet exposure or production use.

**[Preparing v0.3.0](docs/release-v0.3.0.md) (Spanish).** The demo remains on loopback. The experimental single-origin pilot has an optional public overlay that publishes TCP 80 and 443 on all interfaces. Keep ingress closed pending the operator checks.

## Run locally

Install Docker and Docker Compose, then run:

```bash
cp .env.example .env
docker compose up -d
```

The proxy listens on `127.0.0.1:8443` and serves `/admin-old`, `/backup.zip`, and `/.env` as decoys. Other paths reach the sample origin, which does not publish a port. Caddy uses a local certificate authority; follow the HTTPS instructions below before using clients. Stop the instance with `docker compose down`.

The images are built from digest-pinned base images and include version-pinned Alpine security updates. Those package versions must remain available in the Alpine repositories for the images to build. The Caddy build includes pinned dependency updates. See the [image security investigation](docs/analisis-imagenes.en.md) for the trade-offs and upgrade work.

## Events and panel

The collector reads Docker logs into SQLite and can run periodically. Logs contain the connection IP, method and path without the query string; they exclude request headers, cookies and bodies. A path may itself contain sensitive information, and the observed IP may be a proxy or Docker gateway. Docker log rotation is size-based, so events can be lost before collection. Retention in SQLite is optional.

The optional local panel requires PHP 8.4.1 or later with `pdo_sqlite` and Composer. It provides authenticated local access, filters, exports and rule publication requests. The panel opens in English; use the language links to select Spanish or English. A browser cookie remembers the selection for one year. Blocking changes are reviewed and processed through the local publisher; see the [publication decision](docs/decisiones/0002-publicacion-bloqueos.en.md).

## Tests and limitations

Run the Python unit tests and the local integration tests as described in [CONTRIBUTING.md](CONTRIBUTING.md). CI also audits PHP dependencies, generates image inventories and scans images for vulnerabilities.

LureProxy does not yet provide production-grade rate limiting or public deployment protection. It is not a volumetric DDoS mitigation service. Do not place it in front of a real site until isolation, TLS, retention and security testing are addressed. See the [threat model](docs/threat-model.en.md) and [project plan](docs/plan.en.md).

## Local HTTPS and decoy configuration

Caddy issues the localhost certificate from its internal CA. Copy the public root certificate to verify the chain and hostname with curl; this limits trust to these commands:

```bash
ca_dir=$(mktemp -d)
for attempt in {1..20}; do
  if docker compose exec -T proxy cat /data/caddy/pki/authorities/local/root.crt > "$ca_dir/caddy-root.crt" 2>/dev/null; then break; fi
  sleep 1
done
curl --fail --cacert "$ca_dir/caddy-root.crt" https://localhost:8443/
curl --fail --cacert "$ca_dir/caddy-root.crt" https://localhost:8443/admin-old
docker compose logs proxy
```

The `caddy_data` volume preserves the CA through restarts and recreation. `docker compose down -v` removes it; copy the newly generated root after restarting.

To customize decoys, copy `proxy/decoy-routes.caddy` and change the literal paths in `@decoy path`. First verify that the origin does not use them; removing a path returns it to the origin.

```bash
LUREPROXY_DECOY_ROUTES=./mis-senuelos.caddy docker compose up -d --force-recreate proxy
```

Store the variable in `.env` to reuse it. If the publisher already has a confirmed version, the proxy starts with it; the new list takes effect when the next publication using that routes file is confirmed.

## Integration tests and measurements

```bash
./tests/smoke.sh
./tests/log-rotation.sh
```

Both require Python 3 and curl as well as Docker Compose. The rotation test uses a reduced threshold and three batches of 200 local requests with up to eight concurrent connections, checking file counts and sizes and that recent records remain while older markers rotate out. Use `./tests/log-rotation.sh --default-limit` for 12,600 requests with long synthetic paths at the normal 10 MB threshold. Both variants capture initially, stop the collector for the batches and resume it, reporting served, recovered and rotated-out accesses.

`python3 tests/measure-log-retention.py` uses an isolated local project, five minutes of synthetic traffic, and measures the interval from oldest to newest retained access. It reports actual rate, errors, file sizes and initial-marker retention; adjust `--seconds`, `--rate`, and `--workers`.

`python3 tests/measure-proxy-performance.py` compares direct HTTP origin, basic Caddy HTTPS and LureProxy HTTPS with the same synthetic mix. It reports p50/p95/p99 of successful requests, rate, errors and accesses retained in the final batch. Adjust `--seconds`, `--rate`, `--workers` and `--port`. The test alone publishes an origin loopback port. Add `--sample-resources` and a longer batch such as `--seconds 30` for sampled average/maximum CPU and maximum observed memory, sample counts and sampling errors.

## Event collection, retention and backup

With the proxy running, import Docker's retained accesses using the same database and site identifier for repeated reads:

```bash
event_db=$(mktemp -d)/events.sqlite
docker compose logs --timestamps --no-log-prefix --no-color proxy |
  python3 events/import_logs.py --database "$event_db" --site local
python3 events/collect.py --database "$event_db" --site local --interval 15
```

The importer reports inserted, duplicate, ignored and discarded lines and records Docker UTC time, site, connection IP, method, path without query, status and rule ID when present. Without `--interval`, the collector reads once; otherwise it saves a successful checkpoint per site and rereads a short overlap on restart. Logs rotated out before capture are lost.

Each log capture has a 60-second deadline and a 64 MiB limit in a local temporary file, so sufficient temporary disk space is required. If Docker fails or either limit is exceeded, the capture is discarded, the failure is recorded, and periodic collection retries at the next interval. If retained logs exceed the limit, reduce their volume or rotation window, or increase the limit with `--max-snapshot-mib 128` (1–1024 MiB). Reserve enough temporary disk space for the chosen limit.

Optional `--retention-days 30` on either command retains 30 days for the site: each read deletes older rows and skips expired events that reappear. JSON reports `pruned` and `expired`. Use the same policy in every writer for that site; when stopped, cleanup resumes on the next read. SQLite may reuse freed database space.

Use 30 days as a starting point for SQLite retention and adjust it to your storage and history needs. Docker's `max-size: 10m` and `max-file: 3` keep up to three proxy log files and give a time window that varies with traffic. Measure that window under expected peak load and keep the collection interval and outages well below it. SQLite retention applies to captured events. Once Docker removes a rotated file, the collector cannot recover events it missed.

Make a consistent backup while collection runs, to a new file in an existing directory; restore it to another new path:

```bash
python3 events/backup.py "$event_db" /private/path/events-backup.sqlite
python3 events/backup.py /private/path/events-backup.sqlite /private/path/events-restored.sqlite
```

The command copies events, checkpoints and collector state, checks SQLite integrity and publishes with `0600` permissions. Apply retention to backups too. Stop the old collector and restart with the restored `--database`, same `--site` and retention policy; restart the panel with that path in `LUREPROXY_PANEL_DATABASE`. Collection resumes from the backup checkpoint and may recover later logs Docker still holds.

## Start the local panel

After importing events, use the absolute path of that SQLite database. The panel uses Laravel and Blade and requires Composer and PHP 8.4.1 or later with `pdo_sqlite`:

```bash
composer install --working-dir=panel
export LUREPROXY_PANEL_DATABASE="$event_db"
read -r -s -p 'Local panel password (at least 24 characters): ' LUREPROXY_PANEL_PASSWORD
printf '\n'
export LUREPROXY_PANEL_PASSWORD
php -S 127.0.0.1:8090 -t panel/public
```

Open `http://127.0.0.1:8090` and sign in as `lureproxy`. Filter accesses by UTC day, site, path, connection IP, rule and action. The panel groups accesses and blocks by site, connection IP and UTC window start in 5, 15 or 60 minute windows, applying the same filters. A blank date uses the current UTC day. Both views show 100 results per page; navigation preserves filters. New or deleted events can shift results between pages while browsing.

CSV and JSON downloads include up to 10,000 matching rows across display pages. Grouping uses up to the 50,000 most recent matching events on the selected UTC day. The panel warns when grouping reaches that limit, and downloads return `X-LureProxy-Truncated: 1` when the export omits rows or grouping reaches its input limit. Narrow the filters to get complete results. CSV prefixes cells that might be interpreted as formulas with an apostrophe; use JSON for original text values.

With the collector running, the panel shows the latest Caddy and origin observations in Compose and capture status. UTC timestamps indicate sampling time; periodic capture is marked overdue after two intervals plus five seconds. HTTP availability is checked separately. It shows imported, duplicate, ignored and invalid counts from the last successful site capture and, with retention, deleted and expired counts. A later failure updates collector status but retains the last successful counts.

Add `--alert-cooldown 300` to a periodic collector for local JSON alerts to standard error (`type: collection_alert`) when capture fails, a service stops or Docker cannot report its state. Warnings are limited to one per site per 300 seconds across restarts with the same database; recovery is reported when all enabled checks pass after an open warning.

Add `--min-free-mib 1024` to sample available space on the database and temporary-file filesystems after each capture. The panel shows both values and the threshold. With alerts enabled, a value below the threshold reports `storage_low`; an unavailable measurement reports `storage_state_unavailable`. These are point-in-time samples, not a reservation or disk quota. Monitor Docker's log storage and backups separately, particularly if they are on other filesystems. A full filesystem can prevent the collector from recording status or alerts in SQLite; use independent host monitoring as well.

The **Rules** tab shows the confirmed version, rule validity and 30 recent publication attempts. Start the panel with the publisher's `LUREPROXY_PUBLISH_STATE` to inspect history and submit proposals or rollback requests. The returned identifier lets an operator review and process the request via CLI. [Decision 0002](docs/decisiones/0002-publicacion-bloqueos.en.md) explains the procedure.

## Detailed limits

The proxy sets a 32 KiB request-header budget. Integration tests check that an 8 KiB header reaches the origin over HTTP/1.1 and HTTP/2 and a 64 KiB header receives HTTP 431 over HTTP/1.1; the test requires curl with HTTP/2 support.

Caddy uses 5 s header and 15 s body read timeouts. Requests forwarded to the origin have a 1 MiB body limit. HTTP/1.1 tests check closure of incomplete reads and `413` for a body one byte over 1 MiB with `Content-Length`. Docker's rotation is size-based and the observed IP can be the Docker gateway.

## Documentation

See the [index](docs/indice.en.md), [project plan](docs/plan.en.md), [progress](docs/seguimiento.en.md), [threat model](docs/threat-model.en.md), and [image security analysis](docs/analisis-imagenes.en.md).

## License

LureProxy is licensed under the [Apache License 2.0](LICENSE).
