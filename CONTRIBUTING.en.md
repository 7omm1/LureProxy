# Contributing to LureProxy

[Español](CONTRIBUTING.md)

Thank you for helping improve LureProxy. It is a local prototype: read the [project plan](docs/plan.en.md) and [threat model](docs/threat-model.en.md) before proposing deployment or security changes.

Describe problems and reproduction steps in an issue. For code changes, open a pull request explaining the behavior, relevant decisions, and tests performed. Keep changes focused and update documentation when usage or limitations change.

Do not include credentials, personal data, or real logs in issues, tests, or examples. Follow the [security policy](SECURITY.en.md) for vulnerabilities and avoid publishing exploitable details before coordinating a fix.

## Checks

Proxy tests require Docker Compose, Python 3, and curl. The panel also requires PHP 8.4.1 or later with `pdo_sqlite` and Composer. From the repository root:

```bash
python3 -m unittest discover -s tests -p 'test_*.py'
./tests/smoke.sh
bash tests/origin-compat.sh
./tests/log-rotation.sh
bash tests/reload.sh
composer install --working-dir=panel
php tests/panel.php
```

Integration tests create temporary Compose projects and require Docker engine access. GitHub Actions also audits PHP dependencies and scans images. See the [README](README.en.md) for setup.

Accepted contributions are distributed under the [Apache License 2.0](LICENSE).
