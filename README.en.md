# LureProxy — local prototype

LureProxy is a local traffic-observation prototype using Caddy, a sample origin, decoy routes, a Python event collector, SQLite, and an optional Laravel panel. It is not ready for Internet exposure or production use. The [Spanish README](README.md) contains the full operating instructions.

## Run locally

Install Docker and Docker Compose, then run:

```bash
cp .env.example .env
docker compose up -d
```

The proxy listens on `127.0.0.1:8443` and serves `/admin-old`, `/backup.zip`, and `/.env` as decoys. Other paths reach the sample origin, which does not publish a port. Caddy uses a local certificate authority; follow the [certificate verification instructions](README.md#verificar-https-local) before using HTTPS clients. Stop the instance with `docker compose down`.

The images are built from digest-pinned base images. The Caddy build includes pinned dependency updates; one PKI dependency currently uses a pinned commit before an official stable release. See the [image security investigation](docs/analisis-imagenes.md) for the trade-offs and upgrade work.

## Events and panel

The collector reads Docker logs into SQLite and can run periodically. Logs contain the connection IP, method and path without the query string; they exclude request headers, cookies and bodies. A path may itself contain sensitive information, and the observed IP may be a proxy or Docker gateway. Docker log rotation is size-based, so events can be lost before collection. Retention in SQLite is optional.

The optional local panel requires PHP 8.4.1 or later with `pdo_sqlite` and Composer. It provides authenticated local access, filters, exports and rule publication requests. The [Spanish README](README.md#importación-local-de-eventos) explains collection, backup, retention and panel setup. Blocking changes are reviewed and processed through the local publisher; see the [publication decision](docs/decisiones/0002-publicacion-bloqueos.md).

## Tests and limitations

Run the Python unit tests and the local integration tests as described in [CONTRIBUTING.md](CONTRIBUTING.md). CI also audits PHP dependencies, generates image inventories and scans images for vulnerabilities.

LureProxy does not yet provide production-grade rate limiting or public deployment protection. It is not a volumetric DDoS mitigation service. Do not place it in front of a real site until isolation, TLS, retention and security testing are addressed. See the [threat model](docs/threat-model.md) and [project plan](docs/plan.md).

## License

LureProxy is licensed under the [Apache License 2.0](LICENSE).
