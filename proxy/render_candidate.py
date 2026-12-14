"""Render a local Caddy candidate from a complete, structured rule proposal."""

import ipaddress
import json
from pathlib import Path
import re
import sys
import time


SOCKET = "unix//run/lureproxy/admin.sock"
IDENTIFIER = re.compile(r"[a-zA-Z0-9_-]{1,64}")
LITERAL_PATH = re.compile(r"/[a-zA-Z0-9._~/-]{0,511}")


def require_fields(value, fields, label):
    if not isinstance(value, dict) or value.keys() != fields:
        raise ValueError(f"{label} requires these fields: {', '.join(sorted(fields))}")


def render_candidate(proposal, now):
    require_fields(proposal, {"base_version", "author", "reason", "rules"}, "proposal")
    version = proposal["base_version"]
    if type(version) is not int or version < 0:
        raise ValueError("base_version must be a nonnegative integer")
    for field, limit in (("author", 128), ("reason", 512)):
        value = proposal[field]
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise ValueError(f"{field} must contain between 1 and {limit} characters")
    rules = proposal["rules"]
    if not isinstance(rules, list):
        raise ValueError("rules must be an array")

    identifiers = set()
    blocks = []
    for rule in rules:
        require_fields(rule, {"id", "path", "ip", "except_ips", "expires_at"}, "rule")
        rule_id = rule["id"]
        if not isinstance(rule_id, str) or not IDENTIFIER.fullmatch(rule_id):
            raise ValueError("invalid rule id")
        if rule_id in identifiers:
            raise ValueError(f"duplicate rule id: {rule_id}")
        identifiers.add(rule_id)

        path = rule["path"]
        if not isinstance(path, str) or not LITERAL_PATH.fullmatch(path):
            raise ValueError(f"{rule_id}: path must be a literal URL path")
        if not isinstance(rule["ip"], str) or "%" in rule["ip"]:
            raise ValueError(f"{rule_id}: ip must be an unscoped IP address")
        address = ipaddress.ip_address(rule["ip"])
        exceptions = rule["except_ips"]
        if not isinstance(exceptions, list) or any(
            not isinstance(item, str) or "%" in item for item in exceptions
        ):
            raise ValueError(f"{rule_id}: except_ips must be an array of addresses or networks")
        networks = [ipaddress.ip_network(item) for item in exceptions]
        expires_at = rule["expires_at"]
        if type(expires_at) is not int or not now < expires_at <= 253402300799:
            raise ValueError(f"{rule_id}: expires_at must be a future Unix timestamp in seconds")

        blocks.extend([
            f"\t@rule_{rule_id} {{",
            f"\t\tremote_ip {address}",
        ])
        if networks:
            blocks.append("\t\tnot remote_ip " + " ".join(map(str, networks)))
        blocks.extend([
            f"\t\texpression `{{path}} == '{path}' && int({{time.now.unix}}) < {expires_at}`",
            "\t}",
            f"\thandle @rule_{rule_id} {{",
            f"\t\tlog_append rule_id {rule_id}",
            "\t\trespond 403",
            "\t}",
            "",
        ])

    template = Path(__file__).with_name("Caddyfile").read_text(encoding="utf-8")
    admin = "\tadmin off\n"
    anchor = "\timport /etc/caddy/decoy-routes.caddy\n"
    if template.count(admin) != 1 or template.count(anchor) != 1:
        raise ValueError("unexpected Caddyfile template")
    template = template.replace(admin, f"\tadmin {SOCKET}\n", 1)
    return template.replace(anchor, "\n".join(blocks) + ("\n" if blocks else "") + anchor, 1)


if __name__ == "__main__":
    try:
        sys.stdout.write(render_candidate(json.load(sys.stdin), int(time.time())))
    except (ValueError, OSError) as error:
        sys.exit(f"Cannot render candidate: {error}")
