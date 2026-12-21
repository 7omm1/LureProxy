# Image analysis for v0.1.0

[Español](analisis-imagenes.md)

## v0.1.0 status and maintenance

The [CI run for published commit `36a72ea`](https://github.com/7omm1/LureProxy/actions/runs/50823526547) passed functional tests and both image scans at the HIGH/CRITICAL threshold, and generated their SBOMs. This is a result of that run, not a guarantee against later advisories. The history below explains the investigation leading to the current build.

When updating Caddy, review the custom changes and pinned dependencies in `proxy/caddy-build/go.mod` and `go.sum`, check availability of the pinned Alpine packages, and rebuild both images. Then rerun functional tests, including reload and recovery, generate SBOMs, and scan the final images. Pinned versions need ongoing maintenance; reverting to the official image requires the same checks.

Run [49438070429](https://github.com/7omm1/LureProxy/actions/runs/49438070429) passed proxy and panel tests, but Trivy detected high-severity vulnerabilities in both images. The results identify affected components; they do not establish that every attack path is reachable. Findings should not be suppressed before assessing their scope.

## Example origin Python

The original `python:3.13-alpine` image contains `pip` and bundled dependencies, including `pip._vendor.msgpack` and `pip._vendor.urllib3`. The example origin imports the standard-library `http.server` and does not install packages. Their presence identifies part of the surface to review; it does not establish that they can be invoked through the server.

One candidate solution was to build a runtime image without `pip` or its libraries, scan the resulting image, and repeat integration tests. The `setuptools` finding and other results also needed checking rather than assuming all would disappear when `pip` was removed.

## Caddy

The official `2.11.9-alpine` image was the latest release checked during this review. The report identifies Alpine packages and Go libraries. System package updates can address BusyBox and OpenSSL findings; Go modules are compiled into Caddy and cannot be fixed by updating Alpine packages.

[CVE-2026-116591](https://access.redhat.com/security/cve/cve-2026-116591) concerns decompression of untrusted Zstandard input, and a fixed library version exists. [CVE-2026-116587](https://github.com/advisories/GHSA-mgcc-cww5-fp2q) affects RSA JWK processing: the detected v3 branch has no published fix, while v4 does. The basic configuration uses internal TLS and does not configure a JWK authentication endpoint; that alone does not rule out every path to the affected dependency in Caddy.

Before considering an exception, determine which module includes each library and whether it accepts the relevant untrusted data in all supported configurations, including the publisher. Options include waiting for an updated official image or maintaining a reviewed, reproducible custom build. Changes require rescanning the final image and repeating functional tests. At that stage, CI failed until the issue was resolved or a justified exception documented.

For Caddy 2.11.9, `go mod why -m` for standard modules shows this v3 chain: `caddypki` → `github.com/smallstep/certificates/authority` → `go.step.sm/crypto/jose` → `github.com/go-jose/go-jose/v3`. Caddy also includes v4, but that does not automatically replace v3. Internal TLS depends on the PKI infrastructure, so removing that module requires testing a working alternative. This chain alone does not prove an external request can supply a JWK to the affected function.

The custom proxy image updates BusyBox and OpenSSL; a subsequent local scan left three Go library findings. The custom origin image removes `pip` and passed its [CI scan](https://github.com/7omm1/LureProxy/actions/runs/49440053916). Panel and integration tests also passed in that run; the proxy scan still failed.

A custom Caddy 2.11.9 build pins `klauspost/compress` to 1.20.2 and `golang.org/x/net` to 0.62.0. The image passed reload, rollback, recovery, and origin compatibility tests. Trivy reported one remaining high finding: CVE-2026-116587 in `go-jose/v3`. Maintaining a custom build requires repeating dependency checks and tests when Caddy is updated.

To eliminate that last finding, the build used `go.step.sm/crypto` 0.96.0 and a pinned `smallstep/certificates` commit after 0.30.2 that adapts its calls to `go-jose/v4`. Updating only `crypto` failed to compile because of an API incompatibility. That combination compiled, passed reload and compatibility tests, and had no high or critical findings in the local Trivy scan. The commit was subsequently replaced with the stable `smallstep/certificates` 0.31.0 release, which includes it; this also changes transitive dependencies pinned in `go.mod` and `go.sum`. CI for the published commit passed with that version, as noted above.
