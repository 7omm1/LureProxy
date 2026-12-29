# Decision 0002: publishing and rolling back blocks

[Español](0002-publicacion-bloqueos.md)

Each rule change is published as a complete Caddy configuration. A local publisher is the only process allowed to reload it, using a Unix socket in a private directory accessible only to Caddy and the publisher. The panel submits structured rule proposals and has no access to the socket directory. Caddy's administrative interface remains disabled in phase 0 Compose. [Caddy API](https://caddyserver.com/docs/api)

## Application

1. The publisher serializes operations and records the proposed version, author, reason and base version. It rejects proposals based on a stale version.
2. It generates the entire configuration from a fixed template, validates addresses, paths, exceptions and expiration times, then invokes `caddy validate`. Each rule must specify both the path and observed address; exceptions are evaluated first.
3. It saves the candidate and previous configuration, then applies the new one with `caddy reload` over the socket. If Caddy rejects it, the previous version continues serving. If the response is lost, it checks the active configuration before retrying.
4. It checks a blocked path and an allowed path before confirming the active version. If either check fails, it reloads the previous version and records the outcome and the version actually active. [Caddy commands](https://caddyserver.com/docs/command-line)

The publisher must ensure every candidate preserves exactly the intended socket. In Caddy 2.10.2, a candidate omitting the socket changed the administration endpoint to its default before Caddy rejected the remaining configuration. Reload operations have a timeout.

`python3 proxy/render_candidate.py` reads a complete JSON proposal on standard input with `base_version`, `author`, `reason`, and `rules`. Each rule includes `id`, literal `path`, connection `ip`, `except_ips` (addresses or CIDR networks), and `expires_at` in Unix seconds. An empty `rules` list generates the base configuration with the private socket. The command writes the candidate Caddyfile to standard output. The publisher compares the active version and records the proposal.

## Simulation against stored accesses

Before publishing a direct proposal, measure its rules against all retained events for a site:

```bash
python3 proxy/simulate.py --database "$event_db" --site local < propuesta.json
```

Simulation validates the proposal like the renderer and compares the stored literal path and connection IP, applying exceptions. It treats currently valid proposed rules as if applied today to historical data. In the JSON output, `matched` counts matches and `previously_successful` counts those originally returning HTTP 2xx or 3xx. Each request contributes once to the total; per-rule counts can overlap.

SQLite is opened read-only and the command works while the proxy is stopped. Results depend on retained events and the IP observed by Caddy. Publication separately checks the base version and HTTP behavior.

For a proposal saved in the panel, use **Simular propuesta** on its identifier page and specify the event site. The panel runs the same simulator with Python 3 and shows totals and a per-rule breakdown. To review it through the CLI, add `--submission ID` and use the publisher's `LUREPROXY_PUBLISH_STATE`.

## Rollback and expiration

Rollback publishes a new version containing rules from the selected version that are still valid. After a failure, the publisher reconciles pending changes with the active configuration before accepting proposals. Proxy startup must restore the last confirmed configuration and exclude expired rules. Before enabling temporary blocks, verify that they also expire while the panel or publisher is stopped.

Caddy evaluates `int({time.now.unix}) < expiration` on each request. The publisher generates expiration as an integer in Unix seconds. At that instant the rule stops matching without a reload. [Caddy CEL expressions](https://caddyserver.com/docs/caddyfile/matchers#expression) · [Time placeholders](https://caddyserver.com/docs/conventions#placeholders)

The first block uses the connection address. If Docker groups connections under its gateway IP, that signal is limited to observation. Denials are logged with the rule identifier and status `403`, respecting access-log filtering.

## Local publisher

The experimental publisher serializes operations using a file lock. It stores each proposal and adapted configuration, validates the candidate with Caddy, and reloads through the private socket. HTTP checks run from the container. On failure it reloads the confirmed version. If an operation was left pending, the next attempt reloads the confirmed version before checking the base version. Proxy startup reads the same `current` pointer in the state directory.

If reload fails, the publisher requests `GET /config/` through the same Unix socket and compares the active JSON to the requested configuration. If they match, it runs the HTTP checks before confirming. If they differ or the request fails, it attempts to restore the confirmed version. If restoration cannot be verified either, the attempt remains pending for recovery on the next run. [Caddy configuration API](https://caddyserver.com/docs/api#get-configpath)

The optional overlay uses a private state directory per project. For an isolated test, create one with `mktemp -d` and retain its `LUREPROXY_PUBLISH_STATE` value when publishing and recreating the container. The first proposal uses `base_version: 0`. Test rules must match the connection IP of the probe inside the container.

The host needs `setfacl` and POSIX ACL support. Reserve GID 10001 for the proxy. Run `--prepare-state` as the publisher before first startup and when upgrading an existing state directory. Use a dedicated directory. Preparation replaces its access ACL and removes its default ACL. The proxy group can traverse the state and snapshot directories and read the confirmed Caddy configuration.

```bash
export LUREPROXY_PUBLISH_STATE=$(mktemp -d)
export COMPOSE_PROJECT_NAME=lureproxy-publisher-local
export LUREPROXY_PORT=18443
python3 proxy/publish.py --prepare-state
docker compose -f compose.yaml -f proxy/publisher.compose.yaml up -d
python3 proxy/publish.py --compose-file compose.yaml \
  --compose-file proxy/publisher.compose.yaml --allow-path / \
  --block-path /reload-check < propuesta.json
```

To restore a confirmed version, use `--rollback-to N` and submit JSON containing `base_version`, `author`, and `reason`. `base_version` is the expected active version. The operation regenerates the candidate with still-valid historical rules, performs the same HTTP checks and stores the source number in `rollback_to`. Version `0` restores the base configuration without rules. Use `--block-path` if valid rules remain.

`bash tests/reload.sh` checks reloads, stale proposal rejection, rollback after failed HTTP checks, and recovery of a pending operation. It also checks exact paths, exceptions, expiration and recovery of the confirmed version after recreating a container following an unconfirmed reload. It covers manual rollback before and after expiration and simulates lost responses before and after reload.

The same test uses the [legitimate request set](../../tests/legitimate-requests.json) while the temporary `/reload-check` rule is active. From the same connection IP, the control path must return `403` before and after the set. Legitimate requests must receive their expected statuses and, where applicable, origin or decoy content.

The panel's **Reglas** tab reads `current`, `pending`, and history from the same `LUREPROXY_PUBLISH_STATE`. To propose a change, submit the complete rule set as a JSON array. To request rollback, select the version to restore. The panel saves the request in `requests/<id>.json` with the authenticated author and the confirmed version shown in the form. The request remains available for review.

**Solicitudes guardadas** shows up to 30 recent entries with author, reason, base version and operation type. Open an identifier to inspect proposed rules or the requested rollback version. Publication attempts retaining the identifier link to the same detail.

From the publisher's Compose project, inspect the file by identifier and process it with `--submission`. This example blocks `/reload-check` and allows `/`:

```bash
read -r request_id
cat "$LUREPROXY_PUBLISH_STATE/requests/$request_id.json"
python3 proxy/publish.py --compose-file compose.yaml \
  --compose-file proxy/publisher.compose.yaml --allow-path / \
  --block-path /reload-check --submission "$request_id"
```

For a request without valid rules, omit `--block-path` and use `--allow-path` to check the path that must remain accessible. The publisher checks the base version again and records the request identifier with the result if it attempts a reload.
