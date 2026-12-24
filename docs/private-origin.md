# Experimental private origin connection

This configuration is an intermediate local test for the [public pilot](pilot-design-v0.2.0.en.md). It is not ready for Internet exposure or real traffic: it uses a localhost certificate and has not passed the pilot's security, operational, or public TLS checks.

`compose.private-origin.yaml` connects the proxy to an existing Docker network and a separately managed HTTP origin. It publishes only the proxy's HTTPS port on `127.0.0.1`. The operator must ensure the origin network is private, the origin does not publish a port, and no other exposed path reaches it. Docker network membership alone does not protect against the host administrator or anyone with Docker access.

For an isolated demonstration using the example origin, run `bash tests/private-origin.sh`. The test creates and removes its own network, containers, and proxy volumes. Docker Compose, Python, and curl are required.

For local testing with a separately managed origin, set `LUREPROXY_ORIGIN_NETWORK` to its existing Docker network name and `LUREPROXY_UPSTREAM` to its network hostname and HTTP port (for example, `app:8000`), then use `docker compose -f compose.private-origin.yaml up -d --build`. Use only a trusted network and configuration: Caddy interprets the upstream value as configuration input. Follow the README's local CA verification steps with `docker compose -f compose.private-origin.yaml` in place of `docker compose`. Stop this proxy with `docker compose -f compose.private-origin.yaml down`; the external network and origin remain separately managed.

The current collector expects the default Compose project's `origin` service for health checks. This proxy-only configuration does not provide that service, so collector health reporting is not yet supported for it. Public certificates, remote management, resource controls, recovery, and end-to-end validation remain outstanding.
