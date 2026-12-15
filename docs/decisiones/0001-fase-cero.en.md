# Decision 0001: local, observation-only phase 0

[Español](0001-fase-cero.md)

## Context

The first stage must verify that Caddy routes HTTPS to the origin, decoys do not depend on it, and logs exclude queries and sensitive headers.

## Decision

Use Caddy as a proxy and an isolated example origin in Docker Compose. Expose the proxy only on localhost and disable Caddy's administrative API. Keep decoys in observation mode without blocking visitors; reserve Laravel and SQLite for a later stage.

## Consequences

This version is not a WAF and is not ready for the Internet. Standard Caddy requires an additional solution for rate limiting. The observed IP may belong to the immediate gateway or proxy. The basic integration test passed locally and in GitHub Actions; it does not replace outstanding security and operational tests.
