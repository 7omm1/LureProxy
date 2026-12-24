# Experimental ACME staging configuration

`compose.acme-staging.yaml` and `proxy/Caddyfile.acme-staging` prepare a test configuration for a domain and Let's Encrypt's staging CA. They are not a public deployment guide. Staging certificates are not publicly trusted, and this project has not yet validated issuance, renewal, recovery, or its public security controls.

The overlay is used together with `compose.private-origin.yaml` and preserves its loopback-only HTTPS binding; it adds an HTTP port also bound to loopback. **Those bindings prevent an external ACME challenge from reaching Caddy by themselves.** An actual ACME staging exercise requires a separately designed, authorized test environment with a domain controlled by the operator, reachable validation ports, and appropriate firewall and origin isolation. Do not forward ports or direct real traffic to this configuration yet.

For an offline configuration check, build `lureproxy-caddy:local` first with `docker compose build proxy`, then run `bash tests/acme-staging.sh`. The check adapts and validates the Caddyfile in a container with networking disabled and checks the merged Compose configuration. It does not contact the staging CA or prove that a certificate can be issued or renewed. The environment values are configuration inputs and must come from a trusted operator.
